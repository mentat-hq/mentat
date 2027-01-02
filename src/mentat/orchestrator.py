"""Single-model orchestrator + disposable worker coordinator for mentat.

Architecture (see ARCHITECTURE.md):
- orchestrator: small, persistent context (~1-2k tokens) that handles direct chat, status questions,
  routing, and mid-run steering. No file or command tools, only ORCHESTRATOR_TOOLS.
- worker: fresh, disposable Agent context spawned per subtask (depth = 1 flat; workers cannot spawn
  sub-workers). Always receives the user's original request verbatim alongside orchestrator notes.
- Same loaded model by default (front_model == worker_model) for zero VRAM swapping.
"""

from __future__ import annotations

import copy
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from . import hardware
from . import version as version_mod
from . import agent as agent_mod, replytext, silence
from . import facts as facts_mod
from . import private
from .cmdrules import GIT
from . import prtext as pr_mod
from . import worktree as worktree_mod
from . import badcalls, churn, ctxguard, guards, llm, rewind, sietch, skipped, sources, switches, typedanswer
from .checks import deadline_low
from .erg import jslpy, tool as chart_tool
from .toolfmt import CALL_TAGS, _bad_tool_call
from .workspace import diff_from_undo

_CAL = ctxguard.Calibration()


ADDED = "\n\nAdded by the person while it ran:"
MAX_KEPT_IMAGES = 4   # pictures that a "continue" passes on, the newest ones: they never make room for anything else
COLD_AFTER_SECONDS = 3.0  # a call this slow may be loading its model: ask the engine, as the worker does
FRONT_BEAT_SECONDS = 2.0  # how often a slow front-model call says what it is doing


def _dirty_stop(summary: str, worker) -> bool:
    """True when a worker stopped (loop/search/step limit) after making file edits."""
    return (str(summary or "").startswith(("Stopped:", "Stopped after "))
            and bool(getattr(getattr(worker, "ws", None), "undo", None)))


def _default_chat(model: str, messages: list[dict], tools: list[dict] | None = None,
                  num_ctx: int = llm.DEFAULT_NUM_CTX, stopped: Callable[[], bool] = lambda: False, beside: bool = False,
                  think_off: bool = False, piece: Callable[[str], object] = lambda _: None) -> dict:
    """beside: a worker is running, so with a second slot this call takes that one and doesn't wait for the worker's."""
    opts, slot, thinks = llm.chat_options(num_ctx), {}, {"think": False} if think_off else {}
    if beside and (small := hardware.conductor_ctx()):
        opts, slot = opts | {"num_ctx": small, "num_predict": small // 4}, {"slot": 1}
    num_ctx = opts["num_ctx"]
    # The orchestrator's chat only grows: fit a copy into the window (its stored history stays whole). The
    # server refuses a prompt that is still too long, it never drops old messages.
    whole, messages = messages, copy.deepcopy(messages)
    # The first request the person made stays word for word, like the agent's task; only the middle is trimmed.
    first = next((i for i, m in enumerate(messages) if m.get("role") == "user"), None)
    try:
        fitted, sent_chars, sent_est = ctxguard.prepare(
            messages, num_ctx, tools, protect={first} if first is not None else set(), cal=_CAL)
    except ctxguard.ContextOverflow:
        if not slot:
            raise
        return _default_chat(model, whole, tools, stopped=stopped, think_off=think_off, piece=piece)  # too long for the small slot: wait for the big one
    payload = llm.body(model, messages, num_ctx, tools=tools, options=opts, **slot, **thinks)
    # #429: streamed, so a warm model that goes silent with an idle GPU is asked once more, not waited on for 180 s
    data = silence.once_more(lambda: llm.chat_streamed(payload, hardware.wait(180), True,
                                                       silence.gpu_idle(agent_mod._gpu_util), stopped, piece),
                             lambda _: piece("reading"))
    ctxguard.verify_reply(sent_chars, sent_est, data, num_ctx, _CAL,
                          lambda w: agent_mod._log_overflow("orchestrator: " + w))
    ctxguard.note_sent(data, sent_chars, fitted)
    return data

ORCHESTRATOR_SYSTEM = """You are mentat, the fast orchestrator for a local coding agent working in {root}.
{version_note}
Your tools:
- react(emoji): put 👀, 👍, ✅ or ✋ on the person's latest message instead of writing a reply.
- dispatch_worker(notes): delegate coding, file edits, debugging, stats, or shell work to a disposable worker.
- steer_worker(instruction): send a mid-run course correction to a currently running worker.
- retry_step(): the running worker's current step (a model request or a command) is stuck; kill it and let it try again.
- restart_worker(note): stop the running worker and start a fresh one on the same request; note says what went wrong.
- stop_worker(): stop the running worker for good.
Your workers are called fedaykin. A worker's final report reaches you as "fedaykin's report: ...". The person can
also type straight into a running worker's chat; you get a copy of those as "(The person wrote to fedaykin ...)",
so you know when they changed the plan. While one runs, mentat adds "(Live worker status, added by mentat: ...)" under
the person's message. Those facts are not the person's words.

Rules:
- When no words are needed (thanks, ok, got it, a note for the running worker), call react with no reply text. Only these four: 👀 seen it, looking into it; 👍 got it, working on it; ✅ done, nothing more needed; ✋ stopped, as you asked. Never react instead of answering a question or doing a task.
- For simple factual questions, greetings, or status questions you can answer directly from the worker's live status, reply concisely with NO tool call. Write like a reply in a conversation: lead with the answer in the first sentence, then a line on what it rests on.
- For any coding, file editing, testing, or shell task, call dispatch_worker immediately. Pass short notes (target files, constraints) and a 3-6 word title, verb first (e.g. "Fix the dots rail colour"); the user's exact original request is automatically included verbatim. Your reply text with it is a one-line acknowledgement (e.g. "Looking into the rail colour now."), never a plan or an answer.
- To fix or update an existing PR, pass branch=<PR head branch> to dispatch_worker; never let it make a new branch.
- If a worker is already running and the user asks to change its direction, call steer_worker immediately.
- If the user says it is stuck, asks to redo the last step, or to start over, use retry_step or restart_worker. If they ask to stop it, use stop_worker.
{repo_map}"""

# #138: retry/restart only when the person asks for it in these words, or the worker has been idle this long
STUCK_WORDS = re.compile(r"\b(?:stuck|hung|hang(?:ing)?|frozen|freez\w*|restart|start (?:it )?over|retry|try again|"
                         r"redo|kill|cancel it|unstick)\b", re.I)
BUSY_GRACE_SECONDS = 60


def job_title_for(title, user_text: str) -> str:
    """The worker line's title: the front model's short title, or the request's first line, cut at a word."""
    t = " ".join(str(title or "").split()).strip(" .\"'")
    if not t:
        first = next((ln.strip() for ln in str(user_text or "").splitlines() if ln.strip()), "Work on the request")
        t = first
    if len(t) > 60:
        t = t[:60].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t[:1].upper() + t[1:]


_PATH_RX = re.compile(r"\b(?:[\w.-]+/)+([\w.-]+\.\w+)\b")


def _short_step(step: str, limit: int = 72) -> str:
    """A plan step as a short bullet: file paths cut to their names, the text cut at a word."""
    t = _PATH_RX.sub(r"\1", " ".join(str(step).split())).rstrip(" .")
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _stopped(note: str) -> bool:
    """A worker that ended on the step limit or a loop guard, not on finishing its step."""
    return str(note or "").lstrip().startswith(("Stopped after ", "Stopped: "))


def _stop_reason(note: str) -> str:
    m = re.match(r"\s*Stopped after (\d+) steps", str(note or ""))
    if str(note or "").lstrip().startswith(churn.STILL_LEAD):
        return "its tests kept failing with nothing changed"
    return f"it hit the {m.group(1)}-step limit" if m else "it got stuck repeating itself"


ACK_MAX = 120


def ack_line(content: str) -> str:
    """The conductor's one-line acknowledgement when it starts a worker. Long text is cut to its first sentence."""
    text = " ".join(str(content or "").strip().split("\n", 1)[0].split())  # a list after line 1 isn't an ack
    if not text:
        return "On it."
    m = re.match(r"(.{8,200}?[.!?])(\s|$)", text)
    line = (m.group(1) if m else text[:200]).strip()
    # A long first sentence is an answer, not an acknowledgement; the worker's report gives the answer.
    return line if len(line) <= ACK_MAX and not line.endswith(":") else "On it."


STALL_SECONDS = 180  # no sign of progress this long = the worker is stuck; the conductor steps in
NOTE_SECONDS = 300   # at most one new trouble note in the chat this often; more trouble updates the last one
MAX_RESTARTS = 2     # restarts for one kind of trouble (edit tripwire, stall, asked) before the conductor gives up
# After a cap: one fresh worker from the original request, with budgets of its own (#314), then a clean stop.
FRESH_NOTE = "\x00fresh"
PERSON_STOP = "(Stopped by the person before finishing.)"
TO_WORKER = "(The person wrote to fedaykin, the running worker:) "
STUCK_EDITS = 10     # edits to one file with no passing check in between = going round in circles (#87, #122)


def merging(root) -> bool:
    """A merge is in progress there. Resolving one is many edits to one file before the tests can pass, and a
    fresh worker would start the merge over (Dec 18, #212: it did, and lost the resolved hunks)."""
    try:
        return worktree_mod.git(Path(root), "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] == 0
    except Exception:  # noqa: BLE001 - no git there: not merging
        return False


def stuck_on_file(actions: list[dict]) -> tuple[str, int, str] | None:
    """(file, edits, last failure) when the worker has edited one file STUCK_EDITS times since a check last
    passed. Dec 18: the PR 215 review run made ~20 edits to agent.py chasing damage it had caused, and #122's
    benchmark run 18 replace_in_file calls to checks.py, both until the time ran out.
    Work without tests: a clean run of the edited script counts as a passing check (Dec 28: a worker that built its
    script up edit by edit, running it in between, was restarted at the 10th)."""
    counts: dict[str, int] = {}
    since_green: dict[str, int] = {}   # clean runs don't start this one again: without tests it can't go on forever
    failure = ""
    for a in actions:
        if a.get("kind") == "command":
            what = str(a.get("what", ""))
            is_check = bool(a.get("check") or pr_mod.check_label(what.removeprefix("check: ")))
            how = pr_mod.passed(a)
            if is_check and how:
                counts, since_green, failure = {}, {}, ""
            elif not failure and a.get("ran"):  # its script works; with a red check since the last green one that proves nothing
                counts = {p: n for p, n in counts.items() if os.path.basename(p) not in a["ran"]}
            elif (is_check or what.startswith("check: ")) and how is False and a.get("status") in ("ok", "failed", "timed out"):
                failure = f"{what}: {(a.get('result') if a.get('status') == 'ok' else '') or a.get('detail') or 'failed'}"
        elif a.get("kind") == "edit" and a.get("status") == "ok":
            path = str(a.get("what", ""))
            counts[path] = counts.get(path, 0) + 1
            since_green[path] = since_green.get(path, 0) + 1
            if counts[path] >= STUCK_EDITS or since_green[path] >= 3 * STUCK_EDITS:
                return path, since_green[path], failure
    return None
RETRY_WORDS = re.compile(r"^\s*(?:please\s+)?(?:retry|try again|redo|do (?:the |that )?(?:last )?step again|"
                         r"do (?:it|that) again|you(?:'re| are) (?:stuck|hung))\b", re.I)

# #136: the front model must not report work as done when no worker did it, and a worker's summary must not
# claim git/GitHub actions that no successful command in this task backs up.
DONE_CLAIM = re.compile(
    r"\bI(?:'ve| have)?\s+(?:now\s+|successfully\s+|just\s+|also\s+)*(?:updated|pushed|merged|committed|created|"
    r"opened|deleted|removed|edited|fixed|written|wrote|added|renamed|released|cleaned up|finalized)\b", re.I)
# Mid-run judgement the conductor can't back with facts (#311: "Everything is going well" while the worker
# was stuck). Such a reply is replaced by the facts from the live worker state.
HEALTH_CLAIM = re.compile(
    r"\b(?:going (?:well|smoothly|fine|great)|on track|making (?:good |great |steady )?progress|progressing "
    r"(?:well|nicely|smoothly)|everything(?:'s| is| looks| seems) (?:fine|good|ok|okay|great|on track)|all good|"
    r"no (?:issues|problems)(?: so far)?|nearly (?:done|finished)|almost (?:done|finished))\b", re.I)
ACTION_ASK = re.compile(
    r"^\s*(?:(?:ok|yes|now|please|pls|go ahead and|can you|could you)[,\s]+)*"
    r"(?:update|commit|push|merge|release|open|create|fix|delete|clean ?up|write|add|edit|rename|remove|run|"
    r"finish|document|implement|continue|change|modify|refactor|replace|move|revert|patch|"
    r"\(started a worker\))\b(?!\s+(?:question|time|of\b|on\b|me\s+through|version|notes?\b))", re.I)
_WORK_PROMISE = re.compile(
    r"\b(?:Looking into|I'll (?:start|check|look|fix|update|add|edit|write|run|investigate)|"
    r"Let me (?:check|look|fix|update|add|edit|write|run|investigate))\b", re.I)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_CAN_YOU = re.compile(r"^\s*(?:can|could)\s+you\b", re.I)


def _needs_dispatch(user_text: str, content: str) -> bool:
    """True when the front model answered with 0 tool calls even though a worker is needed (#136)."""
    if DONE_CLAIM.search(content) or "(started a worker" in content or _WORK_PROMISE.search(content):
        return True
    for sentence in _SENTENCE_SPLIT.split(user_text or ""):
        s = sentence.strip()
        if not s:
            continue
        if s.endswith("?") and not _CAN_YOU.match(s):
            continue
        if ACTION_ASK.match(s) or switches.on("JSLPY") and jslpy.wanted(s, user_text):
            return True
    return False
_CLAIM_CHECKS = [
    # (claimed verb, command that must have succeeded, what to say when it didn't)
    (re.compile(r"\bpushed\b|^\W*(?:fixed and )?shipped\b", re.I | re.M), re.compile(GIT + r"\s+push\b"), "no `git push` succeeded in this task"),
    (re.compile(r"\bcommitted\b", re.I), re.compile(GIT + r"\s+commit\b"), "no `git commit` succeeded in this task"),
    (re.compile(r"\b(?:created|opened)\b[^.\n]{0,40}\b(?:pull request|PR)\b", re.I),
     re.compile(r"\bgh\s+pr\s+create\b"), "no `gh pr create` succeeded in this task"),
    (re.compile(r"\bmerged\b", re.I), re.compile(r"\b(?:gh\s+pr\s+merge|git\s+merge)\b"),
     "no merge command succeeded in this task"),
]
# A sentence only counts as a claim when it is in the first person ("I pushed and merged ...") or a bare
# summary bullet ("- Pushed the branch"); "PR 127 was merged earlier" is a report, not a claim.
_FIRST_PERSON = re.compile(r"\bI(?:'ve| have)?\b|^\s*(?:[-*]|\d+\.)?\s*(?:fixed and )?(?:pushed|shipped|committed|created|opened|merged)\b", re.I)


# The only reactions the conductor may use, each with one fixed meaning (shown when the person hovers it).
REACTIONS = {
    "👀": "Seen it, looking into it",
    "👍": "Got it, working on it",
    "✅": "Done, nothing more needed",
    "✋": "Stopped, as you asked",
}
_REACTION_NAMES = {"eyes": "👀", "looking": "👀", "seen": "👀",
                   "+1": "👍", "thumbsup": "👍", "thumbs_up": "👍", "thumbs up": "👍", "ok": "👍", "got it": "👍",
                   "check": "✅", "done": "✅", "white_check_mark": "✅", "heavy_check_mark": "✅", "✔": "✅",
                   "hand": "✋", "raised_hand": "✋", "stop": "✋", "stopped": "✋", "🤚": "✋", "🛑": "✋"}
REACT_REJECTED = "react only takes one of 👀 👍 ✅ ✋; {} is not one. React with one of those four, or reply in words."
ONLY_REACTED = ("You only reacted, and no worker is running, so nothing will happen. If the message reports a "
                "problem or asks for any work, call dispatch_worker now. If it asks a question, answer it. If it needs "
                "nothing, react with 👍.")
ACK_CHARS = 80  # a message longer than this is rarely just "thanks"
MAX_FRONT_BAD_CALLS = 2  # broken tool calls one front-model reply re-asks for


def reaction_emoji(value) -> str | None:
    """The reaction a react call asked for: one of REACTIONS (also by name, like "thumbsup" or ":eyes:").
    None for anything else: the tool rejects other emoji, so each reaction keeps one meaning."""
    v = str(value or "").strip().strip(":").strip()
    v = v.replace("\ufe0f", "")  # ✋️ / ✔️ with a variation selector
    if v in REACTIONS:
        return v
    return _REACTION_NAMES.get(v.lower())


TEXT_REACTION = re.compile(r"^\(?\s*(?:reacted|react)\s*(?:with\s*)?[:(]?\s*([^\s)]{1,12})\s*\)?\)?\s*$", re.I)


def take_reaction(calls: list[dict]) -> tuple[str | None, list[dict], str | None]:
    """Split react calls off the model's tool calls: (emoji or None, the other calls, rejected value or None)."""
    emoji, rest, rejected = None, [], None
    for c in calls:
        fn = c.get("function", {}) if isinstance(c, dict) else {}
        if fn.get("name") == "react":
            args = fn.get("arguments") or {}
            raw = args.get("emoji") if isinstance(args, dict) else args
            got = reaction_emoji(raw)
            if got is None:
                rejected = rejected or str(raw or "").strip() or "(empty)"
            emoji = emoji or got
        else:
            rest.append(c)
    return emoji, rest, (None if emoji else rejected)


def check_claims(summary: str, actions: list[dict], unpushed: int = 0) -> str:
    """Notes for claims in a worker summary that this task's actions don't back up (#136). '' when all is fine.

    unpushed: commits on the branch its upstream doesn't have, from git. A summary that says "pushed" while
    some are left (a fix committed after the push, or the harness's end-of-run checkpoint) gets a note: on PR
    207 mentat said "The changes have been pushed" and CI ran on the commit before its test fix (#208)."""
    ok_cmds = [str(a.get("what", "")) for a in actions if a.get("kind") == "command" and a.get("status") == "ok"]
    claims = " \n ".join(x for x in re.split(r"(?<=[.!?])\s+|\n", str(summary)) if _FIRST_PERSON.search(x))
    notes = []
    for claim, cmd, why in _CLAIM_CHECKS:
        m = claim.search(claims)
        if m and not any(cmd.search(c) for c in ok_cmds):
            notes.append(f"it says \"{m.group(0)}\" but {why}")
    if unpushed and re.search(r"\bpushed\b", str(summary), re.I) and not any("pushed" in n for n in notes):
        notes.append(f"it says pushed, but {unpushed} commit{'s' if unpushed > 1 else ''} on this branch "
                     "{} not pushed yet".format("are" if unpushed > 1 else "is"))
    merges = [c for c in ok_cmds if re.search(r"\bgh\s+pr\s+merge\b", c)]
    if _CLAIM_CHECKS[3][0].search(claims) and merges and all("--auto" in c for c in merges):
        notes.append("`gh pr merge --auto` only arms auto-merge: GitHub merges after CI passes (check `gh pr view`)")
    return "; ".join(notes)


ORCHESTRATOR_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "react",
            "description": ("Put a reaction on the person's latest message instead of replying, when no words are "
                            "needed. Only 👀 (seen it, looking into it), 👍 (got it, working on it), ✅ (done, "
                            "nothing more needed) or ✋ (stopped, as you asked); anything else is rejected."),
            "parameters": {
                "type": "object",
                "properties": {"emoji": {"type": "string", "enum": list(REACTIONS),
                                         "description": "👀 seen, 👍 on it, ✅ done, ✋ stopped"}},
                "required": ["emoji"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_worker",
            "description": "Delegate a coding, file editing, stats, or shell task to a disposable worker.",
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {"type": "string", "description": "Optional brief notes: target files, constraints, or plan"},
                    "title": {"type": "string", "description": "Task title for the person, 3-6 words, verb first"},
                    "branch": {"type": "string", "description": "existing branch to work on, e.g. the PR's head branch (gh pr view N --json headRefName)"},
                },
                "required": ["notes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "retry_step",
            "description": "Kill the running worker's current stuck step (model request or command) so it tries again.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "restart_worker",
            "description": "Stop the running worker and start a fresh one on the same request, with a note on what went wrong.",
            "parameters": {
                "type": "object",
                "properties": {"note": {"type": "string", "description": "What went wrong, for the fresh worker"}},
                "required": ["note"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stop_worker",
            "description": "Stop the running worker for good.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "steer_worker",
            "description": "Send a mid-run course correction to the currently running worker.",
            "parameters": {
                "type": "object",
                "properties": {
                    "instruction": {"type": "string", "description": "Course correction for the running worker"},
                },
                "required": ["instruction"],
            },
        },
    },
]


# Where the chat is about data, the conductor's notes don't explain the request: Qwen passed "xbar r by tool" on as "mean of column r". Other chats keep the
# words above, since these were tried only on data (bench/ladder/control-charts.py, Jan 1 2027).
DATA_WORDS = (
    ("Pass short notes (target files, constraints) and a 3-6 word title",
     'Its notes hold only what the request doesn\'t say and you know from the chat (target files, constraints, what "it" refers to), else "". Never put the request in other words or '
     "explain its terms: the worker reads it word for word. Add a 3-6 word title"),
    ("Optional brief notes: target files, constraints, or plan", 'Target files or constraints that the request doesn\'t state; "" if none'))
_CHARTS = re.compile(r"\b(?:charts?|x-?bar|i-?mr|spc|control limits?)\b", re.I)


def about_data(messages: list[dict], root: Path) -> bool:
    """The person names a data file in this chat, or asks for a chart in a folder that has one. mentat's own status below a message doesn't count."""
    said = [str(m.get("content") or "").split("\n\n(Live worker status, added by mentat:")[0] for m in messages if m.get("role") == "user"]
    return any(map(chart_tool.NAMED.search, said)) or any(map(_CHARTS.search, said)) and chart_tool.wanted(root, "")


def for_data(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """The conductor's rules and tools for a chat about data."""
    (rule, new_rule), (notes, new_notes) = DATA_WORDS
    tools = copy.deepcopy(ORCHESTRATOR_TOOLS)
    about = next(t for t in tools if t["function"]["name"] == "dispatch_worker")["function"]["parameters"]["properties"]["notes"]
    about["description"] = about["description"].replace(notes, new_notes)
    return [{**messages[0], "content": messages[0]["content"].replace(rule, new_rule, 1)}, *messages[1:]], tools


class Orchestrator:
    """Persistent lightweight orchestrator that spawns disposable Agent workers (depth = 1)."""

    def __init__(
        self,
        root: Path,
        model: str,
        *,
        front_model: str | None = None,
        ui=None,
        plan_only: bool = False,
        profile: str = "coder",
        attribution: bool = True,
        worker_factory: Callable[..., agent_mod.Agent] | None = None,
        chat_fn: Callable | None = None,
        transcript_dir: Path | None = None,
        auto_checks: bool = True,
        worktrees: bool = False,
    ):
        self.root = Path(root).resolve()
        self.worker_model = model
        # MENTAT_CONDUCTOR_MODEL: a different model for the conductor than the worker (bench role factorial, #366)
        self.front_model = front_model or os.environ.get("MENTAT_CONDUCTOR_MODEL") or model
        self.ui = ui or agent_mod.TerminalUI()
        self.plan_only = plan_only
        self._held = False  # Ask mode was switched on while this run could change files (set_plan)
        self.profile = profile
        self.attribution = attribution
        self._worker_factory = worker_factory or agent_mod.Agent
        self._chat_fn = chat_fn or _default_chat
        self.auto_checks = auto_checks
        # Per-worker worktree (#worktrees): workers change files in their own worktree and branch; the chat keeps
        # using it for follow-ups until the person starts a new chat.
        self.worktrees = worktrees
        self.worktree: worktree_mod.Worktree | None = None
        self.job_title = ""  # names a new worktree's branch
        self.target_branch = ""  # existing branch to work on, e.g. a PR head branch
        self.trace_id = ""  # #384: set per request in run()
        self.transcript_dir = transcript_dir  # worker logs (#69); None = don't save (incognito)
        self.ghost = False  # a ghost chat: workers save no notes or traces, and git gets no words from the chat
        self.record = None  # what the open chat keeps (chatrecord.py)
        self.steps = None  # what this request does to the files, step by step (runsteps.py)
        self.chat_ws = None  # the chat's own workspace: it can take back the edits of workers without a worktree
        self.last_worker_log: Path | None = None
        self.active_worker: agent_mod.Agent | None = None
        self.worker_runs: int = 0
        self._undo_all: list = []
        self._edit_reverts: list = []  # edits the edit check undid in this request (edittx), for the report
        self._request_lock = threading.RLock()
        self._request: dict | None = None   # the unfinished request where the chat has no record
        self._aside = False   # the latest job was a "go ahead" to a question of mentat's own, not the open request
        self._request_images: tuple[str, list[str]] = "", []   # its text, and the pictures that came with it
        self.jsl: jslpy.Look | None = None   # the JMP script that this request wants in Python
        self.asked = ""   # how far this request asks to take the work: "commit", "push" or "pr" (facts.asked)
        self.jobs: int = 0  # dispatched requests; each is one worker line in the panel, however many runs it takes
        self.was_cancelled: bool = False
        self.actions: list[dict] = []
        # Stop: json_repl swaps in the main agent's event so the stdin reader's Stop reaches every phase:
        # the front model call, and the worker (which shares this event for its whole run).
        self.cancel = threading.Event()
        self.busy = False
        self.starting = False  # submit has a message and no worker runs yet: Stop must reach that too
        self.stops = 0  # how often the person pressed Stop (stopping.py)
        self._sent_at: int | None = None  # `stops` when the message submit is answering was sent
        self.run_started = 0.0  # time.time() when the current request's worker run began (status line)
        self.pending_steer: list[dict] = []  # steer typed before a worker exists; handed to the next worker
        self.lock = threading.Lock()
        self.issues_read: list[str] = []
        self.seen = private.Seen()
        self._restart_note: str | None = None
        self.restarts = 0
        self.restart_counts: dict[str, int] = {}  # restarts per kind for this request (#314: one budget each)
        self.fresh_started = False
        self.stop_reason = ""
        self._last_worker_dirty = False
        self.bg_thread: threading.Thread | None = None
        self.reaction: str | None = None  # emoji the conductor put on the latest message (react tool)
        self.on_note: Callable[[str, str, bool], None] | None = None  # shows a trouble note: its id, text, "keep it"
        self._begun = True     # this request's first change to the files is behind it
        self._left = None      # the last worker's edits stayed uncommitted: its workspace, worktree.changes() then, and what was unsaved before it
        self.last_run: dict | None = None   # the message in the chat that began the last run
        self.finished = False  # the last background run did its work: not stopped, given up, half-edited or asking back
        smap = agent_mod.repo_map(self.root)
        self.messages: list[dict] = [
            {"role": "system", "content": ORCHESTRATOR_SYSTEM.format(root=self.root, repo_map=smap, version_note=version_mod.version_note())},
        ]

    def clear(self) -> None:
        # A new chat starts on a fresh worktree; the old one stays (its branch has the work) unless it is empty.
        if self.worktree is not None:
            worktree_mod.drop_unused(self.worktree)
        self.worktree = None
        self.target_branch = ""
        self._save_worktree()
        self.messages = self.messages[:1]
        self.seen = private.Seen()
        self.worker_runs = 0
        self.was_cancelled = False
        self.actions = []
        self.last_plan = self.last_worker_log = None   # not _left: it names its worktree, and that chat can be opened again
        self._undo_all, self._edit_reverts, self.issues_read = [], [], []
        self._request, self._request_images, self.asked = None, ("", []), ""
        self._aside = self._last_worker_dirty = False
        self.reaction = None
        with self.lock:
            self.pending_steer = []

    def load_history(self, visible: list[dict]) -> None:
        """Seed orchestrator memory from restored session messages so reloads keep context."""
        self.messages = self.messages[:1]
        for m in [m for m in visible if not m.get("note")][-20:]:  # trouble notes are for the person only
            role = m.get("role")
            content = str(m.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                entry: dict = {"role": role, "content": content[:2000]}
                if role == "user" and isinstance(m.get("images"), list) and m["images"]:
                    entry["images"] = m["images"]
                self.messages.append(entry)

    def set_plan(self, on: bool) -> str:
        """Ask mode was switched on or off. A run under way loses its write tools at once. One that was asked in Ask mode
        doesn't get any: its plan would be carried out unasked. Returns what the chat says about it."""
        with self.lock:
            if not (self.busy or self.starting):
                self.plan_only = on
                return ""
            if on == self.plan_only:
                return ""
            if not on and not self._held:
                return "The running work stays read-only. The new mode starts when it is done."
            self.plan_only = self._held = on
            self._hold(self.active_worker)
        return "The running work can only read, from its next step on." if on else "The running work can change files again."

    def _hold(self, worker) -> None:
        if worker is not None and getattr(worker, "plan", self.plan_only) != self.plan_only:
            worker.set_plan(self.plan_only)
            worker.push.stop()  # it would go on asking for an edit

    def _spawn_worker(self) -> agent_mod.Agent:
        worker = self._worker_factory(
            self.root,
            self.worker_model,
            ui=self.ui,
            plan=self.plan_only,
            profile=self.profile,
            attribution=self.attribution,
        )
        # The worker listens to the orchestrator's Stop and leaves clearing it to the orchestrator, so a
        # Stop pressed while the front model is still deciding is not wiped when the worker starts.
        worker.cancel = self.cancel
        if getattr(worker, "ws", None) is not None:
            worker.ws.cancel = self.cancel
        worker.owns_cancel = False
        worker.effort = sources.worker_effort(self.worker_model)  # not for chats
        worker.incognito = self.ghost
        if self.record is not None:
            worker.on_saved = self.record.saved
            worker.on_touched = self.record.touched
        ws = getattr(worker, "ws", None)
        if ws is not None:
            ws.ghost = self.ghost
            ws.steps = self.steps
            ws.before_change = self._before_change
            # Issue numbers a pull request may name: what the person wrote here and what earlier workers looked up (#311).
            self.issues_read += [str(m.get("content")) for m in self.messages if m.get("role") == "user"
                                 and str(m.get("content")) not in self.issues_read]
            ws.issues_read = self.issues_read
            ws.seen = self.seen  # figures that an earlier worker read
            ws.in_worker = True  # no bench or nested mentat from a worker (#315)
        if self.worktrees and ws is not None and hasattr(ws, "use_worktree"):
            ws.use_worktree = True
            ws.asked = self.asked  # the note about git in its rules follows it (#1007)
            ws.branch_hint = self.job_title
            ws.target_branch = self.target_branch
            if self.worktree is not None and self.target_branch and not worktree_mod.made_for(self.worktree, self.target_branch):
                worktree_mod.drop_unused(self.worktree)
                self.worktree = None
                self._save_worktree()
            if self.worktree is not None and (found := worktree_mod.adopt(self.worktree.to_dict())) is not None:
                if not isinstance(found, worktree_mod.Worktree):
                    self.worktree = found   # without a project whose worktree is gone
                ws.adopt_worktree(self.worktree)
                emit = getattr(self.ui, "emit", None)
                if callable(emit):  # a reloaded window doesn't know it yet, and file links open its copy (#801)
                    # began: where the copy began. base: where this worker starts. "start" is before the first undo point of several projects, which is no commit.
                    emit({"type": "worktree", **(tree := self.worktree.to_dict()), "adopted": True, "began": tree.get("base", ""), "base": "start" if (at := rewind.code_mark(self)) == "" else at or ""})
            ws.on_worktree = self._remember_worktree
        if hasattr(worker, "_system") and hasattr(worker, "messages"):
            worker.role_note = agent_mod.WORKER_ROLE
            worker._system()
        if hasattr(worker, "auto_checks"):
            worker.auto_checks = self.auto_checks
        worker.trace_parent = self.trace_id  # #384: the worker's trace record names this request
        worker.trace_chat = self.record.data if self.record is not None else None
        return worker

    def add_steer(self, item: dict) -> bool:
        """A message typed mid-run. Goes to the running worker, or waits for the one being dispatched.
        False when nothing is running (the caller queues it as a normal task)."""
        with self.lock:
            if not self.busy:
                return False
            self.asked = facts_mod.asked(str(item.get("text") or ""), self.asked)  # "also open a PR", "don't push"
            if item.get("via") == "worker":
                # Typed in the worker's own chat: the conductor gets a copy, so it stays in the loop (it would
                # otherwise report or redo the old plan).
                self.messages.append({"role": "user", "content": TO_WORKER + str(item.get("text") or "")})
            worker = self.active_worker
            if worker is None:
                self.pending_steer.append(item)
        self._added(item)
        if worker is not None:
            worker.add_steer(item)
        return True

    def remove_steer(self, item_id) -> bool:
        with self.lock:
            n = len(self.pending_steer)
            self.pending_steer = [it for it in self.pending_steer if it.get("id") != item_id]
            taken = len(self.pending_steer) < n
            worker = self.active_worker
        if worker is not None and hasattr(worker, "remove_steer"):
            taken = bool(worker.remove_steer(item_id)) or taken
        if taken:
            self._keep(lambda req: {**req, "added": [a for a in req["added"] if a["id"] != item_id]})
        return taken

    # ---- the request a "continue" goes on with
    @property
    def request(self) -> dict | None:
        """The latest request that isn't finished: its "text", and what the person "added" while it ran."""
        return self.record.data["request"] if self.record is not None else self._request

    def _keep(self, change: dict | None | Callable[[dict], dict]) -> None:
        """A new open request, None when it is finished, or a change to the one that is open. A run ends on its own thread:
        what comes in after that must not open its request again."""
        with self._request_lock if self.record is None else self.record.lock:
            before = self.request
            if (callable(change) and before is None) or (self._aside and (callable(change) or change is None)):
                return
            req = change(before) if callable(change) else change
            if self.record is not None:
                self.record.request(req)
            else:
                self._request = req

    def _said_mid(self) -> str:
        """The id of the person's latest message in the chat."""
        said = self.record.agent.messages if self.record else ()
        return next((m.get("mid") or "" for m in reversed(said) if m.get("role") == "user"), "")

    def _added(self, item: dict) -> None:
        """A message went to the worker of the open request."""
        images = list(item.get("images") or [])
        if text := str(item.get("text") or "") or ("Look at this image." if images else ""):
            self._keep(lambda req: {**req, "asked": self.asked, "added": [*req["added"], {"id": item.get("id") or self._said_mid(), "text": text}]})
        self._request_images = self._request_images[0], [*self._request_images[1], *images][-MAX_KEPT_IMAGES:]

    def _goes_on(self, text: str) -> bool:
        """"continue" and the like: the last request is meant."""
        return re.sub(r"^please\s+|[\s,]+please$", "", text.strip().lower().rstrip(".!")) in self._BARE_CONTINUATIONS

    def _asked_back(self) -> str:
        """Who asked the person something in the last answer: "worker" (its report ended with a question), "mentat" or ""."""
        said = next((str(m.get("content") or "").strip() for m in reversed(self.messages[:-1]) if m.get("role") == "assistant"), "")
        if (end := (self.request or {}).get("end")) and said.endswith(end):
            return "worker" if self.request.get("asks") else ""
        return "mentat" if said.endswith("?") else ""

    def _open_request(self, text: str) -> dict | None:
        """The unfinished request that a "continue" goes on with. A "go ahead" to a question of mentat's own answers that."""
        yes = re.search(r"\b(go ahead|go on|proceed|next)\b", text, re.I)
        return self.request if self._goes_on(text) and not self._aside and not (yes and self._asked_back() == "mentat") else None

    def _notes(self, args: dict) -> str:
        """The conductor's notes for the worker. None with a chat's first message about data: there is nothing yet that it could know beside the message. Told to
        leave them empty then, Qwen still wrote "report Ppk, plus mean, n and sigma", and the answer carried all four (bench/ladder/data-notes.py)."""
        if not self.recent_history() and about_data(self.messages, self.root):
            return ""
        return str(args.get("notes") or "").strip()

    def _resolve(self, user_text: str, notes: str, images: list[str] | None) -> tuple[str, str, list[str] | None]:
        """(request, notes, pictures) for the worker. "continue" stands for the request that isn't finished yet."""
        if not (req := self._open_request(user_text)):
            return user_text, notes, images
        kept = self._request_images[1] if self._request_images[0] == req["text"] else []
        added = "".join(f"\n- {a['text']}" for a in req["added"])
        there = f" Its pull request is open already ({req['pr']}): push to it, don't open another." if req.get("pr") else ""
        now = f"The person now says: {user_text}\nPart of the request may be done: check `git status`, `git log` and `git diff` first.{there}"
        return req["text"] + (added and ADDED + added), f"{notes}\n{now}".strip(), [*kept, *(images or [])] or None

    def retry_step(self, why: str = "") -> str:
        worker = self.active_worker
        if not self.busy or worker is None:
            return "Nothing is running right now."
        if waiting := getattr(self.ui, "waiting", None):   # the flag would hit the next step, once they have answered
            return f"Nothing is stuck: t{typedanswer.still_waiting(self.ui, waiting)[1:]}"
        worker.retry.set()
        return "Retrying the worker's current step" + (f" ({why})." if why else ".")

    def restart_worker(self, note: str = "", kind: str = "stall") -> str:
        """Start a fresh worker with a note. Each kind of trouble has its own MAX_RESTARTS; past it, one fresh
        worker from the original request (not the last failure), then a stop that says what happened."""
        if not self.busy:
            return "Nothing is running to restart."
        with self.lock:
            n = self.restart_counts.get(kind, 0)
            if self.cancel.is_set() and self._restart_note is None:  # a Stop came first, and it holds
                return "The run is ending: it was stopped."
            if again := n < MAX_RESTARTS or not self.fresh_started:
                if n < MAX_RESTARTS:
                    self.restart_counts[kind] = n + 1
                    told = (note or "it stopped making progress").strip()
                else:
                    self.fresh_started, self.restart_counts, told = True, {}, FRESH_NOTE
                self._restart_note = told
                self.cancel.set()
        if not again:
            return self.stop_worker(f"it was restarted {n} times for the same problem, and a fresh start "
                                    "got stuck too. Say \"start fresh\" to try again")
        if told == FRESH_NOTE:
            return (f"Starting one fresh worker from the original request: the last one was restarted {n} times "
                    "for the same problem.")
        return f"Restarting the worker with a fresh context ({told})."

    def stop_worker(self, why: str = "") -> str:
        if not self.busy:
            return "Nothing is running."
        with self.lock:
            self._restart_note, self.stop_reason = None, why
            self.cancel.set()
        return "Stopping the worker" + (f": {why}." if why else ".")

    @property
    def live(self) -> bool:
        return self.busy or self.starting

    def stop_pressed(self) -> bool:
        """The person's Stop. It ends the run also when a fresh worker was about to take over, or before the first one
        started. False when nothing was running."""
        with self.lock:
            self.stops += 1
            self._restart_note = None
            self.pending_steer = []
            if live := self.live:
                self.cancel.set()
        return live

    def wind_down(self, stops: int) -> None:
        """A message sent after a Stop waits until the stopped run is over: it is a new request, not a note for a worker
        that is ending. Another Stop ends the wait, and so does a minute."""
        t, until = self.bg_thread, time.monotonic() + 60
        while t is not None and t.is_alive() and self.stops == stops and time.monotonic() < until:
            with self.lock:
                if self.busy and (not self.cancel.is_set() or self._restart_note is not None):
                    return  # it runs, nobody stopped it
            t.join(0.05)

    def _stop_seen(self) -> bool:
        """Did the person stop the message the front model is answering? In submit the count says it: a run's end clears
        `cancel`, and a restart of the worker sets it."""
        return self.cancel.is_set() if self._sent_at is None else self.stops != self._sent_at

    def remember(self, text: str, images: list[str] | None = None) -> None:
        """A message nobody answers still belongs to the chat."""
        with self.lock:
            self.messages.append({"role": "user", "content": text, **({"images": images} if images else {})})

    def typed_stop(self, msg: dict) -> bool:
        """A "stop" typed during a run (stopping.WORDS) is the Stop button: at once, without asking the model."""
        if not self.stop_pressed():  # the run's own end says it, in the Stop button's words
            return False
        self.remember((TO_WORKER if msg.get("via") == "worker" else "") + str(msg["text"]))
        return True

    def answered_worker(self, text: str) -> None:
        """The person answered the worker's card by typing in the chat."""
        self.remember(TO_WORKER + text)

    def _stop_line(self) -> str:
        """Who stopped the run, for the chat: the person (via the conductor) or the conductor itself."""
        if self.stop_reason == "asked in chat":
            return "(Stopped, as you asked.)"
        return f"(Stopped by mentat's conductor: {self.stop_reason}.)"

    def _control(self, name: str, args: dict, user_text: str) -> str | None:
        """Run a conductor control tool. None when `name` isn't one."""
        if name in ("retry_step", "restart_worker") and not STUCK_WORDS.search(user_text):
            # #138: "what is taking this long?" or "do you know what is going on?" are questions, not orders.
            # The model may only kill or restart a worker that is really idle, or when the person asks for it.
            act = getattr(self.ui, "last_activity", None)
            if act is None or time.monotonic() - act < BUSY_GRACE_SECONDS:
                status = self.status_line()
                return f"It is still working, so I left it running. {status}".strip()
        if name == "retry_step":
            return self.retry_step("asked in chat")
        if name == "restart_worker":
            return self.restart_worker(str(args.get("note") or user_text), kind="asked")
        if name == "stop_worker":
            self.reaction = self.reaction or "✋"  # stopped, as you asked
            return self.stop_worker("asked in chat")
        return None

    def _watchdog(self) -> None:
        """While a worker runs, step in on its own when it stops moving: first retry the stuck step, on the
        next stall start a fresh worker with a note (at most MAX_RESTARTS), then stop and say why.
        The worker's transcript gets a line per action, the chat a short note (_tell)."""
        stalls, seen_restarts, told, stalled_at = 0, 0, {}, 0.0
        while self.busy:
            time.sleep(STALL_SECONDS / 60 if STALL_SECONDS < 60 else 1.0)
            act = getattr(self.ui, "last_activity", None)
            if act is None or self.cancel.is_set() or getattr(self.ui, "waiting", None):
                continue  # waiting on the person is not a stall
            if self.restarts != seen_restarts:  # a fresh worker gets a fresh retry
                seen_restarts, stalls = self.restarts, 0
            stuck = stuck_on_file(list(getattr(self.active_worker, "actions", None) or []))
            if stuck and self._restart_note is None \
                    and not merging(getattr(getattr(self.active_worker, "ws", None), "root", None) or self._work_root()):
                path, n, failure = stuck
                msg = self.restart_worker(
                    f"it made {n} edits to {path} and no check passed in between" +
                    (f" (last failure: {failure[:300]})" if failure else "") +
                    f". Start from `git diff {path}`: keep what is right, undo what isn't, and make one "
                    "targeted change at a time, running the tests after each", kind="stuck")
                self._tell(told, "stuck", f"I edited `{os.path.basename(path)}` {n} times and no check passed in between", msg)
                self.ui.info(f"(conductor: {msg[0].lower() + msg[1:]})")
                continue
            idle = time.monotonic() - act
            deadline = getattr(self.ui, "command_deadline", None)
            if idle < STALL_SECONDS or (deadline is not None and time.monotonic() < deadline):
                continue  # a command still inside its own timeout is working, even when it prints nothing (#315)
            if act - stalled_at > 2 * STALL_SECONDS:  # it worked on for a while since: a new trouble, not the same one
                stalls = 0
            stalls, stalled_at = stalls + 1, time.monotonic()
            what = self.status_line() or "no detail"
            if stalls == 1:
                self.ui.info(f"(conductor: no progress for {int(idle)}s, retrying the stuck step)")
                self._tell(told, "stall", f"No progress for {int(idle) // 60} minutes", self.retry_step())
            else:
                msg = self.restart_worker(f"no progress for {int(idle)}s even after a retry. {what}", kind="stall")
                self._tell(told, "stall", f"No progress for {int(idle) // 60} minutes", msg)
                self.ui.info(f"(conductor: {msg[0].lower() + msg[1:]})")
            if hasattr(self.ui, "last_activity"):
                self.ui.last_activity = time.monotonic()  # give the action a full window to work

    def _tell(self, told: dict, kind: str, trouble: str, did: str) -> None:
        """One plain sentence in the chat on what went wrong and what mentat does about it. told: this run's notes so
        far. The same trouble rewrites its own note; another one within NOTE_SECONDS rewrites the last note."""
        then = next((t for start, t in {
            "Retrying": "I'm trying that step again",
            "Restarting": "I'm starting over with a fresh worker",
            "Starting one fresh": "I'm starting once more from your original request",
            "Stopping": "I stopped",
        }.items() if did.startswith(start)), "")
        if self.on_note is None or not then:
            return
        n = told[kind, "n"] = told.get((kind, "n"), 0) + 1
        text = f"{trouble}, so {then}." + (f" It has happened {n} times now." if n > 1 else "")
        if then == "I stopped":  # the end of the run, always a message of its own; the saved report says it too
            self.on_note(uuid.uuid4().hex[:8], text + ' Say "start fresh" to try again.', False)
            return
        if kind not in told:
            if "last" not in told or time.monotonic() - told["at"] >= NOTE_SECONDS:
                told["last"], told["at"] = uuid.uuid4().hex[:8], time.monotonic()
            told[kind] = told["last"]
        self.on_note(told[kind], text, True)

    def status_line(self) -> str:
        """One plain sentence on what the running worker is doing right now, from the UI's live state."""
        if not self.busy:
            return ""
        now = time.time()

        def ago(t) -> str:
            s = int(max(0, now - float(t or now)))
            return f"{s // 60}m {s % 60}s" if s >= 60 else f"{s}s"

        waiting = getattr(self.ui, "waiting", None)
        if waiting:
            what = str(waiting.get("what") or "answer a question").strip()
            return (f"The worker is paused, waiting for the person to {what} (asked {ago(waiting.get('since'))} ago). "
                    "Nothing happens until they {} or {}.".format(*typedanswer.ways_on(self.ui)))
        run = ""
        if self.run_started:
            n = int(getattr(self.ui, "tool_calls", 0) or 0)
            run = f"The worker has been running {ago(self.run_started)} and has made {n} tool call{'s' if n != 1 else ''}. "
        act = getattr(self.ui, "last_activity", None)
        alive = (f" Its last sign of progress was {int(max(0, time.monotonic() - act))}s ago." if act is not None else "")
        tool = getattr(self.ui, "current_tool", None)
        trouble = self._trouble_line()
        if tool:
            detail = str(tool.get("detail") or "")[:200]
            return (f"{run}Its latest step is {tool.get('name')}: {detail} (started {ago(tool.get('since'))} ago)."
                    f"{alive}{trouble}")
        return f"{run}It is thinking about its next step.{alive}{trouble}"

    def _trouble_line(self) -> str:
        """Facts that say a run is not going well: recent failed steps and restarts ('' when there are none)."""
        worker = self.active_worker
        recent = list(getattr(worker, "actions", None) or [])[-8:]
        bad = [a for a in recent if a.get("status") in ("failed", "timed out", "stopped")]
        out = ""
        if bad:
            last = bad[-1]
            out += (f" {len(bad)} of its last {len(recent)} steps failed or timed out (latest: "
                    f"{str(last.get('what') or '')[:80]}, {last.get('status')}).")
        if self.restarts:
            out += f" This request's worker has been restarted {self.restarts} time{'s' if self.restarts != 1 else ''}."
        return out

    def _wait_reading(self, th: threading.Thread, prompt_est: int, pieces: list[tuple[float, str]]) -> None:
        """Wait for a model call on th, Stop still working. Its words don't show before it ends, and reading the prompt
        takes minutes on a CPU. Say it's still reading, then thinking or writing (`pieces`), as the worker does, so the
        panel and the bench's silence check don't take it for a hang. The request's own timeout bounds a real one."""
        progress = getattr(self.ui, "progress", None)
        start = next_beat = time.monotonic()
        there: list[bool | None] = [None]   # is the model in memory? What the engine last said, asked on a thread: it can take 2 seconds
        while th.is_alive():
            if self._stop_seen():
                raise agent_mod.Cancelled()
            th.join(0.2)
            now = time.monotonic()
            if progress and th.is_alive() and now >= next_beat:
                next_beat = now + FRONT_BEAT_SECONDS
                if now - start > COLD_AFTER_SECONDS and there[-1] is not True:
                    threading.Thread(target=lambda: there.append(llm.in_memory(self.front_model)), daemon=True).start()
                phase = "loading" if there[-1] is False else "reading"
                # Beside a worker they would count as the worker's activity and hide that it is stuck.
                got = pieces[:] if self.active_worker is None else []
                if got:
                    phase = got[-1][1]
                spent = got[-1][0] - got[0][0] if len(got) > 20 else 0.0
                progress({"phase": phase, "who": "orchestrator", "tokens": len(got), "tok_s": round(len(got) / spent, 1) if spent > 1 else 0,
                          "silent": round(now - start, 1), "elapsed": round(now - start, 1), "draft_est": 0,
                          "prompt_est": prompt_est, "gpu": None})

    def _front_chat(self, messages: list[dict]) -> dict:
        """The front model's reply. A tool call the engine couldn't read is asked for again, as the worker does (#734);
        the note about it stays out of the conductor's memory."""
        bad = badcalls.BadCalls(MAX_FRONT_BAD_CALLS)
        while True:
            try:
                return self._front_call(messages, bad.think_off)
            except RuntimeError as e:
                note = bad.note(e, self.ui, self._conductor_trace)
                if note is None:
                    raise
                messages = [*messages, note]

    def _front_call(self, messages: list[dict], think_off: bool = False) -> dict:
        """Call the front model on a thread so Stop works while it thinks (it can take minutes)."""
        box: dict = {}
        gone = threading.Event()  # nobody waits for the reply any more
        pieces: list[tuple[float, str]] = []  # when each piece of the reply came, and what it was

        def piece(kind: str) -> None:
            if kind == "reading":  # asked once more: the first try's pieces don't count
                pieces.clear()
            else:
                pieces.append((time.monotonic(), kind))

        more = {"stopped": gone.is_set, "beside": self.active_worker is not None, "think_off": think_off,
                "piece": piece} if self._chat_fn is _default_chat else {}

        told, tools = for_data(messages) if about_data(messages, self.root) else (messages, ORCHESTRATOR_TOOLS)

        def call() -> None:
            try:
                box["resp"] = self._chat_fn(self.front_model, told, tools, **more)
            except Exception as e:  # noqa: BLE001 - re-raised on the caller's thread
                box["err"] = e

        th = threading.Thread(target=call, daemon=True)
        th.start()
        try:
            self._wait_reading(th, sum(map(ctxguard.message_chars, messages)) // 3, pieces)
            if self._stop_seen():
                raise agent_mod.Cancelled()
        finally:
            gone.set()
        if "err" in box:
            raise box["err"]
        resp = box.get("resp") or {}
        ct = getattr(self, "_conductor_trace", None)
        if ct is not None and isinstance(resp, dict):
            ct.conductor_call(resp, sum(map(ctxguard.message_chars, messages)))
        return resp

    def _read_front(self, resp: dict, messages: list[dict]) -> tuple[str, list[dict]]:
        """The front model's reply text and tool calls, with react calls taken off into self.reaction.
        A reaction outside REACTIONS is rejected: the model is told so once and asked again. If it still
        gives nothing usable, the message gets 👍 (it did arrive) rather than silence."""
        for attempt in range(2):
            assistant_msg = resp.get("message", {}) if isinstance(resp, dict) else {}
            self.reaction, calls, rejected = take_reaction(assistant_msg.get("tool_calls") or [])
            content = str(assistant_msg.get("content", "")).strip()
            m = TEXT_REACTION.match(content)
            if m and not calls and not self.reaction:  # the model wrote the reaction instead of calling react
                self.reaction, content = reaction_emoji(m.group(1)), ""
                rejected = None if self.reaction else m.group(1)
            if not rejected or calls or content or self.reaction:
                return content, calls
            if attempt == 0:
                retry = list(messages) + [
                    {"role": "assistant", "content": "",
                     "tool_calls": [{"function": {"name": "react", "arguments": {"emoji": rejected}}}]},
                    {"role": "tool", "content": REACT_REJECTED.format(rejected)},
                ]
                resp = self._front_chat(retry)
        self.reaction = "👍"
        return "", []

    def _stays_broken(self, user_text: str, e: Exception) -> bool:
        """The model's call can't be read because the message itself quotes tool-call tags."""
        if not (_bad_tool_call(e) and CALL_TAGS.search(user_text)):
            return False
        if self._conductor_trace:
            self._conductor_trace.fail("bad_tool_call")
        self.ui.info("(the model's tool call stayed broken; a worker gets your message as you wrote it)")
        return True

    def _ask_front(self, user_text: str, messages: list[dict], idle: bool) -> tuple[str, list[dict]]:
        """The front model's words and tool calls for this message. idle: no worker is running, so a lone emoji ends
        the task. 👀 then promises a look nobody takes, and a long message is rarely an ack: the model is told so and
        asked once more. 👀 again on a long message starts a worker (#733: Qwen gave a whole bug report a 👀). So does
        a call that stays broken on a message that quotes tool-call tags: each call repeating them breaks (#734)."""
        start = {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}
        try:
            content, calls = self._read_front(self._front_chat(messages), messages)
        except RuntimeError as e:
            if not (idle and self._stays_broken(user_text, e)):
                raise
            return "", [start]
        first, long = self.reaction, len(user_text.strip()) > ACK_CHARS
        if not idle or calls or not first or not (first == "👀" or long) or _needs_dispatch(user_text, content):
            return content, calls
        again = [*messages,
                 {"role": "assistant", "content": content,
                  "tool_calls": [{"function": {"name": "react", "arguments": {"emoji": first}}}]},
                 {"role": "tool", "content": ONLY_REACTED}]
        try:
            content, calls = self._read_front(self._front_chat(again), again)
        except agent_mod.Cancelled:
            raise
        except Exception as e:  # noqa: BLE001 - the first answer still stands
            content, calls, self.reaction = "", [start] if self._stays_broken(user_text, e) else [], None
        if not calls and not content:
            self.reaction = self.reaction or first
        if not calls and long and self.reaction == "👀":
            calls = [start]
        if calls:
            self.reaction = self.reaction or first
        return content, calls

    _BARE_CONTINUATIONS = frozenset({
        "next", "continue", "go on", "proceed", "keep going", "go ahead", "carry on", "resume",
    })

    @staticmethod
    def build_worker_brief(original_request: str, notes: str = "", history: str = "", root: Path | None = None,
                           go_on: bool = False) -> str:
        """Always pass the user's original request verbatim so edge-case requirements are never lost.
        history: the last few turns, so "continue" or "fix that" means something to a fresh worker. go_on: the request
        is an earlier one that isn't finished."""
        notes = (notes or "").strip()
        parts = []
        if history:
            if go_on or original_request.strip().lower().rstrip(".!") in Orchestrator._BARE_CONTINUATIONS:
                header = ("Earlier in this chat (the request below means: carry on with the latest unfinished "
                          "request here from where it stopped; reuse the files, paths and findings named here, "
                          "do not start over):\n")
            else:
                header = ("Earlier in this chat (context only: do NOT redo or resume an earlier request, above all one "
                          "marked STOPPED, unless the request below asks for it):\n")
            parts.append(header + history)
        if not notes or notes == original_request.strip():
            if not parts:
                brief = original_request
            else:
                parts.append(f"Original request:\n{original_request}")
                brief = "\n\n".join(parts)
        else:
            parts.append(f"Original request:\n{original_request}\n\nOrchestrator notes:\n{notes}")
            brief = "\n\n".join(parts)
        if root is not None:
            from . import localise
            loc = localise.locate(root, original_request)
            if loc:
                brief = f"{brief}\n\nLocated code & tests (verified on disk before Turn 1):\n{loc}"
        return brief

    def _brief_of(self, request: str, notes: str, user_text: str) -> str:
        self.jsl = jslpy.look(request, self._work_root()) if switches.on("JSLPY") else None
        return self.build_worker_brief(request, notes, self.recent_history(), root=self._work_root(), go_on=self._goes_on(user_text))

    def recent_history(self, turns: int = 4, chars: int = 700) -> str:
        """The last few user/assistant messages before the current one, trimmed."""
        prior = [m for m in self.messages[1:-1] if m.get("role") in ("user", "assistant") and m.get("content")]
        lines = []
        for m in prior[-turns:]:
            text = str(m["content"]).strip()
            limit = chars * 3 if "Where it stopped" in text else chars  # the resume facts must survive the trim
            if len(text) > limit:
                text = f"{text[:limit - 250]} ... {text[-250:]}"  # a report ends with what changed
            if m["role"] == "assistant" and text.removeprefix("fedaykin's report: ").startswith("(Stopped by"):
                text = "STOPPED before finishing; the person moved on. " + text
            lines.append(f"{'Person' if m['role'] == 'user' else 'mentat'}: {text}")
        return "\n".join(lines)

    def run(self, user_text: str, images: list[str] | None = None) -> str:
        """Handle a user turn: reply directly, steer an active worker, or dispatch a disposable worker."""
        self.cancel.clear()
        self.was_cancelled = False
        self.trace_id = uuid.uuid4().hex[:16]  # #384: parent_id in every worker trace for this request
        from . import trace as trace_mod
        self._conductor_trace = trace_mod.Trace(self.front_model, "conductor",
                                                context=hardware.max_ctx(llm.DEFAULT_NUM_CTX),
                                                parent_id=self.trace_id)
        self.actions = []
        self.last_plan = None
        self._undo_all = []
        self._edit_reverts = []
        with self.lock:
            self.busy = True
        cond_end = "error"
        try:
            out = self._run(user_text, images)
            cond_end = "done"
            return out
        except (agent_mod.Cancelled, KeyboardInterrupt):  # Ctrl+C where the worker runs on this thread
            self.was_cancelled, cond_end = True, "cancelled"
            reply = self._with_ends(PERSON_STOP)
            self.messages.append({"role": "assistant", "content": self._memory_note(reply)})
            return reply
        except Exception as e:
            self._conductor_trace.fail(trace_mod.classify_error(e))
            raise
        finally:
            self._finish_conductor_trace(cond_end)
            self.cancel.clear()
            with self.lock:
                self.busy = False
                self.active_worker = None
                left, self.pending_steer = self.pending_steer, []
            spill = getattr(self, "steer_spill", None)
            for it in left:
                if spill:
                    spill(it)

    def _drop_msg(self, msg: dict) -> None:
        idx = next((i for i in range(len(self.messages) - 1, -1, -1) if self.messages[i] is msg), None)
        if idx is not None:
            del self.messages[idx]

    def _run(self, user_text: str, images: list[str] | None = None) -> str:
        msg: dict = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        self.messages.append(msg)

        try:
            content, calls = self._ask_front(user_text, self.messages, idle=not self.active_worker)
        except agent_mod.Cancelled:
            raise
        except Exception:
            self._drop_msg(msg)
            raise

        if not calls and not self.active_worker and _needs_dispatch(user_text, content):
            # #136: "update handoff" got a summary that said it was done, with no worker run. Work is done by
            # workers only, so a reply that claims work, or skips work the person asked for, becomes a dispatch.
            calls = [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]

        if not calls:
            if self.reaction:
                return ""  # nothing goes in memory: gemma copies "(reacted 👍)" back as text
            self.messages.append({"role": "assistant", "content": content})
            return content

        call = calls[0].get("function", {})
        name = call.get("name", "")
        args = call.get("arguments") or {}

        if name == "steer_worker" and (worker := self.active_worker) is not None:   # read once: the run can end meanwhile
            instruction = str(args.get("instruction") or user_text).strip()
            self._added({"text": user_text, "images": images})
            if hasattr(worker, "add_steer"):
                worker.add_steer({"id": None, "text": instruction, "images": None, "from": "conductor"})
            else:
                worker.steer(instruction)
            reply = f"Steered active worker: {instruction}"
            self.messages.append({"role": "assistant", "content": reply})
            return reply

        # Default tool path: dispatch_worker (fresh disposable context)
        notes = self._notes(args)
        request, notes, images = self._resolve(user_text, notes, images)
        brief = self._brief_of(request, notes, user_text)
        self._start_job(args, user_text, content, images)
        started = time.time()
        summary, plan = self._run_worker(brief, images=images, take_early=True, title=user_text)
        if plan is not None and plan.big and len(plan.steps) > 1 and not self.was_cancelled:
            summary = self._run_steps(request, plan, summary)
        elif self.plan_only or self._late_for_retry(summary, started):
            pass
        elif str(summary).startswith("NOT finished: checks still fail") and not self.was_cancelled:
            # #87: one fresh-worker retry with a clean context after the repair loop gives up
            self.ui.info("(starting one fresh worker to fix remaining check failures)")
            retry_brief = (
                f"Original request:\n{request}\n\n"
                f"Previous worker left failing checks:\n{summary[:1500]}\n\n"
                "Inspect the current diff/files and fix the remaining failure cleanly."
            )
            summary, _ = self._run_worker(retry_brief, images=images, kind="retry", title=user_text)
        elif self._last_worker_dirty and not self.was_cancelled:
            # #605: worker stopped mid-edit before running final checks; retry once with diff
            self.ui.info("(starting one fresh worker to finish uncommitted edits and run checks)")
            summary, _ = self._run_worker(self._dirty_retry_brief(request, str(summary)),
                                          images=images, kind="retry", title=user_text)
        self._is_done(summary)
        summary = self._factual(summary)
        summary = replytext.tidy(summary)
        summary = self._with_ends(summary)
        self.messages.append({"role": "assistant", "content": self._memory_note(summary)})
        return summary

    def _is_done(self, summary: str) -> bool:
        """Did the run finish its request? A "continue" has nothing to go on with then."""
        from . import trace as trace_mod
        clean = (not self.was_cancelled and not self.plan_only and trace_mod.end_of(summary) == "done"
                 and not str(summary).startswith(("error:", "**Not finished"))
                 and not str(summary).rstrip().endswith("?") and not skipped.of(self.ui).steps
                 and not agent_mod.unfinished_edits(self.actions, self._work_root()))
        self._keep(None if clean else lambda req: {**req, "asks": str(summary).rstrip().endswith("?")})
        self._aside = self._aside and not clean   # done: a "continue" is about the open request again
        return clean

    def submit(self, user_text: str, images: list[str] | None = None,
               on_done: Callable[[str, bool, list[dict]], None] | None = None,
               on_start: Callable[[str], None] | None = None,
               on_note: Callable[[str, str, bool], None] | None = None,
               stops: int | None = None, plan: Callable[[], bool] | None = None,
               code: Callable[[Callable[[], bool]], str] | None = None) -> tuple[str | None, bool]:
        """Async entry point (#62): replies directly or steers immediately; dispatches workers on a background thread.
        on_start gets the message's reaction just before its worker starts, so it can't land after the worker's end.
        on_note(id, text, keep) shows a trouble note in the chat, or rewrites the one with that id.
        stops: the count of `stops` when the person sent the message.
        plan: is the chat in Ask mode? A run under way keeps its own mode (set_plan).
        code: answers in place of the model (commands.on_page); it is told how to see a Stop.
        Returns (immediate_reply_or_None, worker_is_running). Raises Cancelled when the person stopped it: with
        PERSON_STOP when that ended this request, bare when it was a message to a run that Stop ended."""
        with self.lock:
            worker_active = self.busy
            if not worker_active:
                self.cancel.clear()  # here, not when the worker starts: a Stop in between must hold
                self.starting, self._held = True, False
                self.plan_only = plan() if plan else self.plan_only
            self._sent_at = self.stops if stops is None else stops
        try:
            return self._submit(user_text, images, on_done, on_start, on_note, worker_active, code)
        except agent_mod.Cancelled:
            if worker_active:
                raise
            with self.lock:
                self.was_cancelled, self.actions = True, []
                self.messages.append({"role": "assistant", "content": PERSON_STOP})
            raise agent_mod.Cancelled(PERSON_STOP) from None
        finally:
            with self.lock:
                self.starting, self._sent_at = False, None
                if not self.busy:
                    self.cancel.clear()  # a Stop after the front model's last word: nothing is left to stop

    def _passed(self, note: str, waiting: dict | None) -> tuple[str, bool]:
        """A message went to the running worker. It needs no reply, a 👍 on it says it got there. While a card waits that
        would look like a yes to it, and the worker reads nothing before the card is answered."""
        reply = f"{typedanswer.still_waiting(self.ui, waiting)} It reads your message after that." if waiting else ""
        self.reaction = None if waiting else self.reaction or "👍"
        with self.lock:
            self.messages.append({"role": "assistant", "content": note})
        return reply, True

    def _submit(self, user_text: str, images: list[str] | None, on_done, on_start, on_note,
                worker_active: bool, code=None) -> tuple[str | None, bool]:
        msg: dict = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        self.reaction = None
        with self.lock:
            self.messages.append(msg)
            snapshot = list(self.messages)
        if code:
            content = code(self._stop_seen)
            if self._stop_seen():
                raise agent_mod.Cancelled()
            with self.lock:
                self.messages.append({"role": "assistant", "content": content})
            return content, worker_active
        status = self.status_line() if worker_active else ""
        waiting = getattr(self.ui, "waiting", None) if worker_active else None  # a card that was open when this came
        if worker_active and RETRY_WORDS.match(user_text):
            reply = self.retry_step("asked in chat") + (f" {status}" if status and not getattr(self.ui, "waiting", None) else "")
            with self.lock:
                self.messages.append({"role": "assistant", "content": reply})
            return reply, True
        if status:
            # The front model can only answer "what's going on?" from what it is told.
            # Part of the message itself: Qwen's template refuses a system message that isn't the first one.
            snapshot[-1] = {**msg, "content": f"{user_text}\n\n(Live worker status, added by mentat: {status})".lstrip()}

        if not worker_active:
            self.trace_id = uuid.uuid4().hex[:16]
        from . import trace as trace_mod
        self._conductor_trace = trace_mod.Trace(self.front_model, "conductor",
                                                context=hardware.max_ctx(llm.DEFAULT_NUM_CTX),
                                                parent_id=self.trace_id)
        cond_end = "error"
        try:
            try:
                content, calls = self._ask_front(user_text, snapshot, idle=not worker_active)
                cond_end = "done"
            except agent_mod.Cancelled:
                cond_end = "cancelled"
                raise
            except ctxguard.ContextOverflow as e:
                self._conductor_trace.fail(trace_mod.classify_error(e))
                with self.lock:
                    self._drop_msg(msg)
                raise
            except Exception as e:  # noqa: BLE001 - mid-run, a status line beats silence
                self._conductor_trace.fail(trace_mod.classify_error(e))
                if not worker_active:
                    with self.lock:
                        self._drop_msg(msg)
                    raise
                content, calls = "", []
        finally:
            self._finish_conductor_trace(cond_end)

        if not calls and not worker_active and _needs_dispatch(user_text, content):
            # #136: "update handoff" got a summary that said it was done, with no worker run. Work is done by
            # workers only, so a reply that claims work, or skips work the person asked for, becomes a dispatch.
            calls = [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]
        elif not calls and worker_active and (DONE_CLAIM.search(content) or HEALTH_CLAIM.search(content)):
            content = ""  # mid-run: no "done" or "going well" the facts don't show; say what is really happening
        if waiting is None or getattr(self.ui, "waiting", None) is not waiting:
            waiting = None  # answered meanwhile
        elif not calls:
            content, self.reaction = typedanswer.told(self.ui, waiting, content), None  # a 👍 would look like a yes
        if not calls and self.reaction:
            # The emoji is the whole answer. Nothing goes in the conductor's memory: a note like "(reacted 👍)"
            # there gets copied back by gemma as reply text instead of a react call.
            return "", worker_active
        if not calls:
            if not content and status:
                content = f"Still working. {status}"
            with self.lock:
                self.messages.append({"role": "assistant", "content": content})
            return content, worker_active

        call = calls[0].get("function", {})
        name = call.get("name", "")
        args = call.get("arguments") or {}

        if worker_active:
            ctl = self._control(name, args, user_text)
            if ctl is not None:
                with self.lock:
                    self.messages.append({"role": "assistant", "content": ctl})
                return ctl, True

        if name == "steer_worker" and (worker := self.active_worker) is not None:   # read once: the run can end meanwhile
            instruction = str(args.get("instruction") or user_text).strip()
            self._added({"text": user_text, "images": images})
            if hasattr(worker, "add_steer"):
                worker.add_steer({"id": None, "text": instruction, "images": None, "from": "conductor"})
            else:
                worker.steer(instruction)
            return self._passed(f"Passed to the worker: {instruction}", waiting)

        if worker_active:
            # Never start a second worker beside the running one: hand the message to it as a steer.
            with self.lock:
                self.asked = facts_mod.asked(user_text, self.asked)
                worker = self.active_worker
                if worker is None:
                    self.pending_steer.append({"id": None, "text": user_text, "images": images})
            self._added({"text": user_text, "images": images})
            if worker is not None:
                worker.add_steer({"id": None, "text": user_text, "images": images})
            return self._passed("Passed to the running worker.", waiting)

        notes = self._notes(args)
        request, notes, images = self._resolve(user_text, notes, images)
        brief = self._brief_of(request, notes, user_text)
        if self.reaction not in ("👀", "👍"):  # work that starts now can't be done or stopped yet
            self.reaction = "👍"
        self.on_note = on_note
        if on_start:
            on_start(self.reaction)
        self._start_job(args, user_text, content, images)

        def _bg() -> None:
            self.finished = False
            self.was_cancelled = False
            self.actions = []
            self.last_plan = None
            self._undo_all = []
            self._edit_reverts = []
            if hasattr(self.ui, "current_tool"):
                self.ui.current_tool = None
            self._restart_note, self.restarts, self.stop_reason = None, 0, ""
            self.restart_counts, self.fresh_started = {}, False
            self.run_started = time.time()
            try:
                self.ui.tool_calls = 0
            except AttributeError:
                pass
            with self.lock:
                self.busy = True
            if hasattr(self.ui, "last_activity"):
                self.ui.last_activity = time.monotonic()
            threading.Thread(target=self._watchdog, daemon=True).start()
            summary = ""
            try:
                summary, plan = self._run_restartable(f"Original request:\n{request}", brief, images=images,
                                                      take_early=True, title=user_text)
                if plan is not None and plan.big and len(plan.steps) > 1 and not self.was_cancelled:
                    summary = self._run_steps(request, plan, summary)
                elif self.plan_only or self._late_for_retry(summary, self.run_started):
                    pass
                elif str(summary).startswith("NOT finished: checks still fail") and not self.was_cancelled:
                    self.ui.info("(starting one fresh worker to fix remaining check failures)")
                    retry_brief = (
                        f"Original request:\n{request}\n\n"
                        f"Previous worker left failing checks:\n{summary[:1500]}\n\n"
                        "Inspect the current diff/files and fix the remaining failure cleanly."
                    )
                    summary, _ = self._run_restartable(retry_brief, retry_brief, images=images, kind="retry", title=user_text)
                elif self._last_worker_dirty and not self.was_cancelled:
                    self.ui.info("(starting one fresh worker to finish uncommitted edits and run checks)")
                    dirty_brief = self._dirty_retry_brief(request, str(summary))
                    summary, _ = self._run_restartable(dirty_brief, dirty_brief, images=images, kind="retry", title=user_text)
                clean = self._is_done(summary)
                summary = self._factual(summary)
                self.finished = clean
            except agent_mod.Cancelled:
                self.was_cancelled = True
                summary = self._stop_line() if self.stop_reason else PERSON_STOP
            except Exception as e:
                summary = f"error: {e}"
            finally:
                if self.steps is not None:
                    self.steps.finish()
                summary = replytext.tidy(summary)
                summary = self._with_ends(summary)
                if self.record is not None:
                    failed = _stopped(summary) or summary.startswith(("error:", "NOT finished", "**Not finished"))
                    self.record.job_end("stopped" if self.was_cancelled else "failed" if failed else "done",
                                        self.worktree.branch if self.worktree is not None else "", self.actions)
                with self.lock:
                    self.cancel.clear()
                    self.busy = False
                    self.active_worker = None
                    self.messages.append({"role": "assistant", "content": self._memory_note(summary)})
                if on_done:
                    on_done(summary, self.was_cancelled, list(self.actions))

        t = threading.Thread(target=_bg, daemon=True)
        self.bg_thread = t  # editing a sent message waits for a stopped run to wind down (rewind.stop)
        self.busy = True  # before `starting` ends, so there is no moment in which Stop finds nothing to stop
        t.start()
        return None, True

    def _start_job(self, args: dict, user_text: str, content: str, images: list[str] | None = None) -> None:
        """A request goes to a worker: the panel shows the conductor's one-line ack, then one fixed line for the
        worker (title + status mark); its transcript opens beside the chat."""
        self.jobs += 1
        self._begun = False
        title = job_title_for(args.get("title"), user_text)
        self.job_title = title
        go_on = self._goes_on(user_text)   # "continue" keeps the last one's
        req = self._open_request(user_text)
        answers = self.request if not req and self._asked_back() == "worker" else None   # its question: the request is still the same
        self.asked = facts_mod.asked(user_text, (req or answers).get("asked", "") if req or answers else self.asked if go_on else "")
        self._aside = go_on and not req and not answers
        for it in list(self.pending_steer):  # typed while the conductor was still reading the request
            self.asked = facts_mod.asked(str(it.get("text") or ""), self.asked)
        if answers:
            self._added({"text": user_text, "images": images})
        elif not go_on:
            self._keep({"text": user_text, "mid": self._said_mid(), "added": []})
            self._request_images = user_text, list(images or [])[-MAX_KEPT_IMAGES:]
            for it in list(self.pending_steer):
                self._added(it)
        self.target_branch = str(args.get("branch") or "").strip().removeprefix("refs/heads/")
        if self.target_branch and self.asked == "pr":
            self.asked = "push"  # that branch usually has its pull request already
        self._keep(lambda req: {**req, "asked": self.asked, "end": "", "asks": False})
        ack, notes = ack_line(content), self._notes(args)
        with self.lock:
            self.messages.append({"role": "assistant", "content": f"{ack} (started a worker: {title})"})
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            emit({"type": "job_start", "job": self.jobs, "title": title, "ack": ack} | ({"notes": notes} if notes else {}))  # notes: for a log
        if self.record is not None:
            self.record.job_start(self.jobs, title)

    def _remember_worktree(self, wt) -> None:
        """Saved the moment a worker creates it, not when the run ends: a run killed mid-way (window reload,
        crash) left no note of it, so "continue" started a fresh worktree from main and the stopped
        run's edits sat orphaned in the old one (Dec 18, mentat on issue #10)."""
        self.worktree = wt
        self._save_worktree()

    def _save_worktree(self) -> None:
        if self.record is not None:
            self.record.worktree(self.worktree.to_dict() if self.worktree is not None else None)

    def _with_ends(self, summary: str) -> str:
        """The summary, then what a stopped run had already opened (no report says it, #311) and where the work is."""
        urls = [a["url"] for a in self.actions if a.get("url") and a["url"] not in summary] if self.was_cancelled else []
        opened = f"Opened before the stop: {', '.join(dict.fromkeys(urls))}" if urls else ""
        return "\n\n".join(x for x in (skipped.report(self.ui, summary), opened, self.worktree_line()) if x)

    def worktree_line(self) -> str:
        """Where the changes are, added to the report, so neither the person nor the next worker looks for them in
        the checkout."""
        wt = self.worktree
        if wt is None:
            return ""
        n = len(worktree_mod.list_checkpoints(wt, mentat_only=True)) if callable(getattr(self.ui, "emit", None)) else 0
        # Only the panel's steps can undo, and only mentat's own checkpoints, not a commit the worker made (#311).
        how = getattr(self.ui, "undo_hint", "each one can be undone from the worker's steps")
        undo = f"; {n} checkpoint{'' if n == 1 else 's'}, {how}" if n else ""
        undo += f"; a {what} is not finished there" if (what := worktree_mod.unfinished(wt)) else ""
        if not isinstance(wt, worktree_mod.Worktree):
            return f"(mentat: the changes are in a worktree of each project: {wt.line()}{undo}.)"
        rel = wt.path.relative_to(wt.home) if wt.home in wt.path.parents else wt.path
        if wt.detached:
            return (f"(mentat: the changes are in the detached worktree {rel}, at branch {wt.branch}'s tip; "
                    f"push with `git push origin HEAD:{wt.branch}`{undo}.)")
        return (f"(mentat: the changes are on branch {wt.branch}, in the worktree {rel}{undo}.)")

    def restore_checkpoint(self, sha: str) -> tuple[bool, str]:
        """Panel "Undo to here": put the task's worktree back to a checkpoint (as a new commit, so it can be redone)."""
        with self.lock:
            if self.busy:
                return False, "a worker is running; stop it first, then undo"
        if self.worktree is None or not sha:
            return False, "no worktree in this chat"
        return self._back_to("" if sha == "start" else sha)

    def keep_leftovers(self, text: str) -> bool:
        """A new message comes in: what an unfinished request left uncommitted gets an undo point, so that undoing the new
        request doesn't take it back too (#1242). A "continue" goes on with it, and finds it in `git status`. What the person
        changed there since then isn't mentat's to commit: an undo asks first. Whether it made one."""
        if self._left is None or self.busy or self._open_request(text):
            return False
        there, (ws, *_), self._left = self.only_leftovers(), self._left, None
        return there and ws.checkpoint("what an unfinished request left") is not None

    def only_leftovers(self) -> bool:
        """What is unsaved in the worktree is what the last worker left there, and nobody changed it since."""
        if self._left is None or self.worktree is None:
            return False
        ws, mark, _ = self._left
        return ws.worktree.path == self.worktree.path and worktree_mod.changes(self.worktree) == mark

    def _before_change(self) -> None:
        """Before a request first changes files: those that the person changed in the worktree since are kept as they are, so that
        undoing this run doesn't take them back too. A "continue" goes on with what an unfinished request left, so that is its work too."""
        if self._begun:
            return
        self._begun = True
        if self.worktree is not None and self.last_run is not None and self.last_run.get("cp") is not None:
            kept = worktree_mod.still_unsaved(self.worktree, self._left[2]) if self.only_leftovers() else worktree_mod.keep_before(self.worktree)
            if kept:
                self.last_run["before"] = kept

    def undo_step(self) -> str:
        """/undo in a chat with a worktree."""
        sha = worktree_mod.before(self.worktree)
        return "nothing to undo" if sha is None else self._back_to(sha)[1]

    def _back_to(self, sha: str) -> tuple[bool, str]:
        wt = self.worktree
        ok, msg = worktree_mod.restore(wt, sha)
        self._save_worktree()   # an undo over several projects is a new point
        emit = getattr(self.ui, "emit", None)
        if ok and callable(emit):
            cps = worktree_mod.list_checkpoints(wt)
            if cps:
                emit({"type": "checkpoint", "branch": wt.branch, **cps[-1], "restored": sha})
        if ok:
            with self.lock:
                self.messages.append({"role": "assistant", "content": f"(the person undid work on {wt.branch}: {msg})"})
        return ok, msg

    def _memory_note(self, summary: str) -> str:
        """What the conductor remembers of a run. A stopped run also lists what it already did, so the next
        worker can see it as fact instead of redoing it from scratch."""
        self._keep(lambda req: {**req, "end": str(summary or "").strip()[-80:]})
        summary = "fedaykin's report: " + str(summary or "")
        if not self.was_cancelled or not self.actions:
            return summary
        done = "; ".join(map(guards.did, self.actions[-12:]))
        return f"{summary}\n{self._where_stopped()}Already done before the stop: {done}"

    def _where_stopped(self, with_plan: bool = True) -> str:
        """Plan progress and the files changed so far, so a 'continue' worker picks up from there instead of
        reading everything again (Dec 18: every resumed self-fix run re-read for 15-20 minutes)."""
        out = []
        plan, done = getattr(self, "last_plan", None) or (None, 0)
        if plan is not None and with_plan:
            out.append("Where it stopped (accepted plan, [x] done):\n" + plan.text(done))
        root = self._work_root()
        merged: dict[str, tuple[int, int]] = {}
        try:
            for name, folder, base in worktree_mod.parts(self.worktree, root):
                for p, a, r in (pr_mod.diff_facts(folder, base).get("files") or []):
                    merged[self.worktree.named(name, p) if name else p] = (a, r)
        except Exception:  # noqa: BLE001 - no git, no base: just leave the line out
            pass
        if getattr(self, "_undo_all", None):
            try:
                for f in facts_mod.gather(root, [], self._undo_all).get("files") or []:
                    merged[f["path"]] = (int(f["added"]), int(f["removed"]))
            except Exception:  # noqa: BLE001 - best-effort live diff stats
                pass
        if merged:
            files = [(p, a, r) for p, (a, r) in merged.items()]
            out.append("Changed so far: " + ", ".join(f"{p} (+{a} −{r})" for p, a, r in files[:12]))
        return "".join(x + "\n" for x in out)

    def _announce_run(self, kind: str, title: str, brief: str = "") -> None:
        """Tell the panel a new worker run starts, so each run gets its own labelled step list (#worker-steps).
        A bench run is incognito and saves no worker log, so what the worker was told goes in here (docs/self-hosting-benchmark.md)."""
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            first = next((ln.strip() for ln in str(title or "").splitlines() if ln.strip()), "")
            emit({"type": "run_start", "run": self.worker_runs, "kind": kind, "title": first[:120],
                  "model": self.worker_model, **({"brief": brief} if os.environ.get("MENTAT_TRACE_SOURCE") == "bench" else {})})

    def _late_for_retry(self, summary: str, started: float) -> bool:
        """#649: a retry worker is due (checks still fail, or a stop mid-edit) but the bench deadline is near."""
        due = str(summary).startswith("NOT finished: checks still fail") or self._last_worker_dirty
        if not due or self.was_cancelled or not deadline_low(started):
            return False
        self.ui.info("(no retry worker: less than a quarter of the time budget is left)")
        return True

    def _dirty_retry_brief(self, user_text: str, summary: str) -> str:
        """Build a #87-style fresh-worker retry brief when a worker stopped mid-edit with uncommitted changes."""
        diff = ""
        try:
            r = subprocess.run(sietch.git_words(("diff",), self._work_root()), cwd=self._work_root(), capture_output=True, text=True, errors="replace", timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                diff = r.stdout.strip()
        except Exception:  # noqa: BLE001 - non-git workspace or git unavailable
            pass
        if not diff and self._undo_all:
            try:
                diff = diff_from_undo(self._work_root(), self._undo_all).strip()
            except Exception:  # noqa: BLE001
                pass
        diff_block = f"\n\nCurrent `git diff`:\n```diff\n{diff[:4000]}\n```" if diff else ""
        return (
            f"Original request:\n{user_text}\n\n"
            f"Previous worker stopped mid-edit before running final checks:\n{summary[:1500]}"
            f"{diff_block}\n\n"
            "Inspect `git status`, `git diff`, and the edited files, finish the changes cleanly, "
            "and run the final checks."
        )

    def _run_worker(self, brief: str, images=None, take_early: bool = False, plan=None, step=None,
                    kind: str = "new", title: str = ""):
        """One disposable worker run. Returns (summary, the plan it worked to).
        kind/title label the run in the panel: new, restart, retry, step N."""
        self._last_worker_dirty = False
        # the person's own files stay
        scratch_before = {f: set(worktree_mod.scratch_files(f)) for _, f, _ in worktree_mod.parts(self.worktree, self.root)}
        worker = self._spawn_worker()
        if hasattr(worker, "stepwise"):
            worker.stepwise = True
            worker.preset_plan = plan
            worker.step = step
        with self.lock:
            self.active_worker = worker
            self._hold(worker)  # the mode may have changed since it was made
            if take_early:
                early, self.pending_steer = self.pending_steer, []
            else:
                early = []
        for it in early:
            worker.add_steer(it)
        self.worker_runs += 1
        self._announce_run(kind, title or brief, brief)
        if self.cancel.is_set():
            raise agent_mod.Cancelled()
        summary, used_plan, worker_ok = "", None, False
        if known := facts_mod.heads(self.actions):   # an earlier worker's summary has no numbers in it
            brief += "\n\nAlready found in the data, the person sees it:\n" + "\n".join(f"- {h}" for h in known[-4:])
        if self.jsl:   # each worker of this request: one that starts over, or does one step of a plan
            brief += f"\n\n{jslpy.brief(self.jsl)}"
        try:
            summary = worker.run(brief, images=images)
            worker_ok = True
            self.was_cancelled = bool(getattr(worker, "was_cancelled", False))
            used_plan = getattr(worker, "work_plan", None)
        finally:
            self._before_change()   # it changed nothing: what is unsaved there isn't its work
            # Kept even when Stop raises mid-run, so the stopped run's actions reach the next worker's brief.
            new = list(getattr(worker, "actions", []))
            if kind in ("retry", "restart") and any(a.get("why") for a in new):   # it searched the data again: the worker before it went astray
                self.actions = [{k: v for k, v in a.items() if k != "lines"} for a in self.actions]
            self.actions = self.actions + new
            if getattr(worker, "work_plan", None) is not None:
                self.last_plan = (worker.work_plan, int(getattr(worker, "check_done", 0) or 0))
            self._undo_all.extend(list(getattr(getattr(worker, "ws", None), "undo", []) or []))
            self._edit_reverts.extend(list(getattr(getattr(worker, "ws", None), "edit_reverts", []) or []))
            ws = getattr(worker, "ws", None)
            if self.chat_ws is not None and getattr(ws, "undo", None) and getattr(ws, "worktree", None) is None:
                self.chat_ws.take_undo(ws)
            if getattr(ws, "worktree", None) is not None:
                if self.worktree is not ws.worktree:
                    self.worktree = ws.worktree
                    self._save_worktree()
            gone = [f"{name}/{g}" if name else g for name, folder, base in worktree_mod.parts(self.worktree, self.root)
                    for g in worktree_mod.remove_scratch(folder, base, brief, keep=scratch_before.get(folder, frozenset()))]
            if gone:
                summary = f"{summary}\n\nRemoved scratch files the worker left: {', '.join(gone)}."
                self.actions.append({"kind": "edit", "what": ", ".join(gone), "status": "ok",
                                     "detail": "removed scratch files"})
            cancelled = bool(getattr(worker, "was_cancelled", False)) or self.cancel.is_set()
            restarting = self._restart_note is not None
            conductor_killed = bool(cancelled and self.stop_reason and self.stop_reason != "asked in chat")
            dirty_stop = _dirty_stop(str(summary or ""), worker)
            # Not with red tests and no progress: a fresh worker would look at them for as long again, so the person hears it now.
            self._last_worker_dirty = dirty_stop and not str(summary).startswith(churn.STILL_LEAD)
            errored = (not worker_ok) or dirty_stop or str(summary or "").startswith(("error:", "NOT finished:"))
            # #575: never checkpoint watchdog-killed, restarted, or errored/unfinished workers; keep their edits
            # uncommitted so a restarted/retry worker sees them in `git status` and `git diff`.
            self._left = None
            if getattr(ws, "worktree", None) is not None and (restarting or conductor_killed or errored):
                self._left = ws, worktree_mod.changes(ws.worktree), dict((self.last_run or {}).get("before") or {})
            elif getattr(ws, "worktree", None) is not None:
                first = next((ln.strip() for ln in str(title or brief).splitlines() if ln.strip()), "")
                ws.checkpoint(f"{kind}: {first[:80]}")  # whatever the run left unsaved is one more undo point
            with self.lock:
                self.active_worker = None
            log_summary = summary
            if cancelled and restarting:
                why = "starting fresh from the original request" if self._restart_note == FRESH_NOTE else self._restart_note
                rest = str(summary or "").replace(PERSON_STOP, "").strip()
                log_summary = f"(Restarted by mentat's conductor: {why}.)" + (f"\n\n{rest}" if rest else "")
            elif cancelled and self.stop_reason:
                rest = str(summary or "").replace(PERSON_STOP, "").strip()
                log_summary = self._stop_line() + (f"\n\n{rest}" if rest else "")
            saved = agent_mod.save_worker_log(self.transcript_dir, worker, brief, log_summary)
            if saved:
                self.last_worker_log = saved
                if self.record is not None:
                    self.record.job_log(saved.name)
            del worker  # disposable context
        return summary, used_plan

    def _run_restartable(self, request: str, brief: str, **run):
        """_run_worker, and again with a fresh worker each time restart_worker asked for one while it ran (#712: only
        the first worker of a request was covered). request: what a fresh worker is asked to finish."""
        while True:
            try:
                summary, plan = self._run_worker(brief, **run)
                stopped = None
            except agent_mod.Cancelled as e:
                summary, plan, stopped = "", None, e
            with self.lock:  # in one go: a Stop pressed between the two would be cleared away
                note, self._restart_note = self._restart_note, None
                if note is not None:
                    self.cancel.clear()
            if note is None:
                if stopped is not None:
                    raise stopped  # a Stop
                break
            self.restarts += 1
            self.was_cancelled = False
            if hasattr(self.ui, "last_activity"):
                self.ui.last_activity = time.monotonic()
            brief = self._restart_brief(request, note, step=run.get("step") is not None)
            run = {**run, "kind": "restart", "take_early": False}
        if self.was_cancelled and self.stop_reason:
            # The worker only saw a Stop; the conductor pressed it, so its line names the conductor (#314).
            rest = str(summary or "").replace(PERSON_STOP, "").strip()
            summary = self._stop_line() + (f"\n\n{rest}" if rest else "")
        return summary, plan

    def _restart_brief(self, request: str, note: str, step: bool = False) -> str:
        done = "; ".join(map(guards.did, self.actions[-12:])) or "nothing yet"
        base_hint = (f" and `git diff {self.worktree.base}..HEAD`"
                     if isinstance(self.worktree, worktree_mod.Worktree) and self.worktree.base else
                     " (both in each project's own folder)" if self.worktree is not None else "")
        where = self._where_stopped(with_plan=not step)  # a step's request holds the plan, with the finished steps ticked
        what = "step" if step else "request"
        if note == FRESH_NOTE:  # the brief is the request, not the failure that used up the restarts
            return (f"{request}\n\nEarlier workers on this request got stuck and "
                    f"were stopped. Their file edits are kept.\n{where}Start fresh: read the request again, check "
                    f"`git status`, `git diff`{base_hint}, decide what is still needed to finish the {what}, then "
                    "do that in small steps, running the checks after each.")
        return (f"{request}\n\nA previous worker on this request was stopped and "
                f"restarted because: {note}\nWhat it had done: {done}\n{where}\nIts file edits are kept. "
                f"Check `git status`, `git diff`{base_hint}, and the current files, then finish the "
                f"{what}. Don't repeat the step that got it stuck.")

    def _factual(self, summary: str) -> str:
        """The worker report from facts (files changed, checks, git, undone edits); the model's text stays,
        minus claims nothing backs (review item 3). A stopped run keeps its text."""
        if self.was_cancelled or str(summary).startswith("error:"):
            return summary
        try:
            f = facts_mod.gather(self._work_root(), self.actions, self._undo_all, self._edit_reverts, self.asked) | {"plan": self.plan_only, "since": self.run_started, "jsl": self.jsl}
        except Exception:  # noqa: BLE001 - a report is never lost to a fact-gathering bug
            unbacked = check_claims(str(summary), self.actions, self._unpushed())
            return f"{summary}\n\n(mentat check: {unbacked}.)" if unbacked else summary
        out = facts_mod.report(str(summary), f)
        if f["git"]["prs"]:
            self.asked = ""  # opened: a later "continue" doesn't ask for a second one
            self._keep(lambda req: {**req, "asked": "", "pr": f["git"]["prs"][-1]})
        return out

    def _unpushed(self) -> int:
        return worktree_mod.unpushed(self.worktree) if self.worktree is not None else 0

    def _work_root(self) -> Path:
        """Where the workers' edits land: the chat's worktree, else the project folder."""
        return self.worktree.root if self.worktree is not None else self.root

    @staticmethod
    def step_brief(original_request: str, plan, k: int, notes: list[str]) -> str:
        done = "\n\n".join(f"Step {i}: {n.strip()[:1200]}" for i, n in enumerate(notes, 1))
        ship = "" if k == len(plan.steps) else "Leave commit, push and the pull request to the last step. "
        return (f"Original request:\n{original_request}\n\nThe accepted plan (steps marked [x] are done):\n"
                f"{plan.text(done=k - 1)}\n\nNotes from earlier steps:\n{done or '(none)'}\n\n"
                f"Do ONLY step {k} now: {plan.steps[k - 1]}\nThe plan is already accepted, so don't submit a new "
                "one. An earlier worker may already have done this step: check first, and if it is done, just "
                f"say so. {ship}Use outline and read only the lines you need. When step {k} is done, reply with no tool "
                "call: 'Done:' what you changed and how you checked it, and 'Next:' anything the next step must know.")

    def _run_steps(self, original_request: str, plan, first_summary: str) -> str:
        """A big plan: one fresh worker per step, the plan and Done/Next notes carried over (#68)."""
        notes = [first_summary]
        emit = getattr(self.ui, "emit", None)
        for k in range(2, len(plan.steps) + 1):
            if self.plan_only or agent_mod.unfinished_edits(self.actions, self._work_root()):
                break  # Ask mode was switched on, or an edit failed and wasn't fixed: don't build on it
            if callable(emit):
                emit({"type": "plan", "files": plan.files, "symbols": plan.symbols, "steps": plan.steps,
                      "done": k - 1, "big": True})
            self.ui.info(f"(step {k} of {len(plan.steps)}: {plan.steps[k - 1]})")
            brief = self.step_brief(original_request, plan, k, notes)
            summary, _ = self._run_restartable(brief, brief, plan=plan, step=k,
                                               kind=f"step {k}/{len(plan.steps)}", title=plan.steps[k - 1])
            notes.append(summary)
            if self.was_cancelled:
                break
        done = len(notes) - (self.was_cancelled or self.plan_only)  # the last one was cut short
        stopped = next((i for i, n in enumerate(notes[:done], 1) if _stopped(n)), 0)
        if stopped:
            done = stopped - 1  # a step that hit the step limit or a loop guard isn't done
        left = [s for i, s in enumerate(plan.steps, 1) if i > done]
        failed = agent_mod.unfinished_edits(self.actions, self._work_root())
        if callable(emit):
            emit({"type": "plan", "files": plan.files, "symbols": plan.symbols, "steps": plan.steps,
                  "done": done, "big": True})
        if not left and not failed:
            head = f"Finished all {len(plan.steps)} plan steps."
        else:
            stopper = "you stopped it" if self.stop_reason in ("", "asked in chat") else "mentat stopped it"
            why = _stop_reason(notes[stopped - 1]) if stopped else (stopper if self.was_cancelled else "Ask mode is on" if self.plan_only else "")
            head = self.unfinished_head(len(plan.steps), done, left, failed, why)
        body = "\n\n".join(f"Step {i}: {n.strip()}" for i, n in enumerate(notes, 1))
        return f"{head.strip()}\n\n{body}"

    @staticmethod
    def unfinished_head(total: int, done: int, left: list[str], failed: list[str], why: str = "") -> str:
        """The first lines of an unfinished step-by-step run: one short sentence, then a few short bullets.
        The panel shows this block and puts the step notes behind "Full report", so it must stay short."""
        line = f"**Not finished:** {done} of {total} steps done" + (f" ({why})" if why else "") + "."
        bullets = [f"Edit failed in `{os.path.basename(f)}`" for f in failed[:2]]
        bullets += [_short_step(x) for x in left]
        more = len(bullets) - 4
        bullets = bullets[:4] + ([f"and {more} more"] if more > 0 else [])
        return line + ("\nStill to do:\n" + "\n".join(f"- {b}" for b in bullets) if bullets else "")

    def _finish_conductor_trace(self, end: str) -> None:
        ct = getattr(self, "_conductor_trace", None)
        self._conductor_trace = None
        if ct is None or not (ct.eval_tokens or ct.error_class):
            return
        from . import trace as trace_mod
        rec = ct.finish(end)
        emit = getattr(self.ui, "emit", None)
        if callable(emit) and hasattr(self.ui, "next_message"):
            emit({"type": "trace", "trace": rec})
        trace_mod.save(rec, self.transcript_dir is None)
