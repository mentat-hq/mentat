"""Single-model orchestrator + disposable worker coordinator for mentat.

Architecture (see ARCHITECTURE.md):
- orchestrator: small, persistent context (~1-2k tokens) that handles direct chat, status questions,
  routing, and mid-run steering. Has only 2 tools: dispatch_worker and steer_worker.
- worker: fresh, disposable Agent context spawned per subtask (depth = 1 flat; workers cannot spawn
  sub-workers). Always receives the user's original request verbatim alongside orchestrator notes.
- Same loaded model by default (front_model == worker_model) for zero VRAM swapping.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

from . import agent as agent_mod, ollama as ollama_mod, replytext


def _default_chat(model: str, messages: list[dict], tools: list[dict] | None = None,
                  num_ctx: int = ollama_mod.DEFAULT_NUM_CTX) -> dict:
    base = (os.environ.get("MENTAT_OLLAMA_API") or "http://127.0.0.1:11434").rstrip("/")
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": ollama_mod.chat_options(num_ctx),
    }
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        f"{base}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode())

ORCHESTRATOR_SYSTEM = """You are mentat, the fast orchestrator for a local coding agent working in {root}.
Your tools:
- react(emoji): put an emoji on the person's latest message instead of writing a reply.
- dispatch_worker(notes): delegate coding, file edits, debugging, stats, or shell work to a disposable worker.
- steer_worker(instruction): send a mid-run course correction to a currently running worker.
- retry_step(): the running worker's current step (a model request or a command) is stuck; kill it and let it try again.
- restart_worker(note): stop the running worker and start a fresh one on the same request; note says what went wrong.
- stop_worker(): stop the running worker for good.

Rules:
- When no words are needed (thanks, ok, got it, a note for the running worker), call react with no reply text: 👍 ok, ❤️ thanks, ✅ done, 👀 looking. Never react instead of answering a question or doing a task.
- For simple factual questions, greetings, or status questions you can answer directly from the worker's live status, reply concisely with NO tool call.
- For any coding, file editing, testing, or shell task, call dispatch_worker immediately. Pass short notes (target files, constraints) and a 3-6 word title, verb first (e.g. "Fix the dots rail colour"); the user's exact original request is automatically included verbatim. Your reply text with it is a one-line acknowledgement (e.g. "Looking into the rail colour now."), never a plan or an answer.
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
MAX_RESTARTS = 2     # fresh workers the conductor may start for one request before it gives up
RETRY_WORDS = re.compile(r"^\s*(?:please\s+)?(?:retry|try again|redo|do (?:the |that )?(?:last )?step again|"
                         r"do (?:it|that) again|you(?:'re| are) (?:stuck|hung))\b", re.I)

# #136: the front model must not report work as done when no worker did it, and a worker's summary must not
# claim git/GitHub actions that no successful command in this task backs up.
DONE_CLAIM = re.compile(
    r"\bI(?:'ve| have)?\s+(?:now\s+|successfully\s+|just\s+|also\s+)*(?:updated|pushed|merged|committed|created|"
    r"opened|deleted|removed|edited|fixed|written|wrote|added|renamed|released|cleaned up|finalized)\b", re.I)
ACTION_ASK = re.compile(
    r"^\s*(?:(?:ok|yes|now|please|pls|go ahead and|can you|could you)[,\s]+)*(?:update|commit|push|merge|release|"
    r"open|create|fix|delete|clean ?up|write|add|edit|rename|remove|run|finish|document|implement)\b", re.I)
_CLAIM_CHECKS = [
    # (claimed verb, command that must have succeeded, what to say when it didn't)
    (re.compile(r"\bpushed\b", re.I), re.compile(r"\bgit\s+push\b"), "no `git push` succeeded in this task"),
    (re.compile(r"\bcommitted\b", re.I), re.compile(r"\bgit\s+commit\b"), "no `git commit` succeeded in this task"),
    (re.compile(r"\b(?:created|opened)\b[^.\n]{0,40}\b(?:pull request|PR)\b", re.I),
     re.compile(r"\bgh\s+pr\s+create\b"), "no `gh pr create` succeeded in this task"),
    (re.compile(r"\bmerged\b", re.I), re.compile(r"\b(?:gh\s+pr\s+merge|git\s+merge)\b"),
     "no merge command succeeded in this task"),
]
# A sentence only counts as a claim when it is in the first person ("I pushed and merged ...") or a bare
# summary bullet ("- Pushed the branch"); "PR 127 was merged earlier" is a report, not a claim.
_FIRST_PERSON = re.compile(r"\bI(?:'ve| have)?\b|^\s*(?:[-*]|\d+\.)?\s*(?:pushed|committed|created|opened|merged)\b", re.I)


REACTIONS = ("👍", "❤️", "✅", "👀", "😄", "🙏", "🎉", "👌")
_REACTION_NAMES = {"+1": "👍", "thumbsup": "👍", "thumbs_up": "👍", "thumbs up": "👍", "ok": "👍", "like": "👍",
                   "heart": "❤️", "love": "❤️", "thanks": "❤️", "check": "✅", "done": "✅", "white_check_mark": "✅",
                   "eyes": "👀", "looking": "👀", "smile": "😄", "pray": "🙏", "tada": "🎉", "ok_hand": "👌"}


def reaction_emoji(value) -> str:
    """The emoji a react call asked for: a known emoji, a name like "thumbsup" or ":eyes:", else 👍."""
    v = str(value or "").strip().strip(":").strip()
    if v in REACTIONS:
        return v
    if v.lower() in _REACTION_NAMES:
        return _REACTION_NAMES[v.lower()]
    return next((e for e in REACTIONS if e in v), "👍")


TEXT_REACTION = re.compile(r"^\(?\s*(?:reacted|react)\s*(?:with\s*)?[:(]?\s*(\S{1,12})\s*\)?\)?\s*$", re.I)


def take_reaction(calls: list[dict]) -> tuple[str | None, list[dict]]:
    """Split react calls off the model's tool calls: (emoji or None, the other calls)."""
    emoji, rest = None, []
    for c in calls:
        fn = c.get("function", {}) if isinstance(c, dict) else {}
        if fn.get("name") == "react":
            args = fn.get("arguments") or {}
            emoji = emoji or reaction_emoji(args.get("emoji") if isinstance(args, dict) else args)
        else:
            rest.append(c)
    return emoji, rest


def check_claims(summary: str, actions: list[dict]) -> str:
    """Notes for claims in a worker summary that this task's actions don't back up (#136). '' when all is fine."""
    ok_cmds = [str(a.get("what", "")) for a in actions if a.get("kind") == "command" and a.get("status") == "ok"]
    claims = " \n ".join(x for x in re.split(r"(?<=[.!?])\s+|\n", str(summary)) if _FIRST_PERSON.search(x))
    notes = []
    for claim, cmd, why in _CLAIM_CHECKS:
        m = claim.search(claims)
        if m and not any(cmd.search(c) for c in ok_cmds):
            notes.append(f"it says \"{m.group(0)}\" but {why}")
    merges = [c for c in ok_cmds if re.search(r"\bgh\s+pr\s+merge\b", c)]
    if _CLAIM_CHECKS[3][0].search(claims) and merges and all("--auto" in c for c in merges):
        notes.append("`gh pr merge --auto` only arms auto-merge: GitHub merges after CI passes (check `gh pr view`)")
    return "; ".join(notes)


ORCHESTRATOR_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "react",
            "description": "Put an emoji on the person's latest message instead of replying, when no words are needed.",
            "parameters": {
                "type": "object",
                "properties": {"emoji": {"type": "string", "description": "One emoji, e.g. 👍 ❤️ ✅ 👀"}},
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
        enable_mcp: bool = True,
        attribution: bool = True,
        worker_factory: Callable[..., agent_mod.Agent] | None = None,
        chat_fn: Callable | None = None,
        transcript_dir: Path | None = None,
        auto_checks: bool = True,
        reviewer: str = "auto",
    ):
        self.root = Path(root).resolve()
        self.worker_model = model
        self.front_model = front_model or model
        self.ui = ui or agent_mod.TerminalUI()
        self.plan_only = plan_only
        self.profile = profile
        self.enable_mcp = enable_mcp
        self.attribution = attribution
        self._worker_factory = worker_factory or agent_mod.Agent
        self._chat_fn = chat_fn or _default_chat
        self.auto_checks = auto_checks
        self.reviewer = reviewer
        self.transcript_dir = transcript_dir  # worker logs (#69); None = don't save (incognito)
        self.last_worker_log: Path | None = None
        self.active_worker: agent_mod.Agent | None = None
        self.worker_runs: int = 0
        self.jobs: int = 0  # dispatched requests; each is one worker line in the panel, however many runs it takes
        self.was_cancelled: bool = False
        self.actions: list[dict] = []
        # Stop: json_repl swaps in the main agent's event so the stdin reader's Stop reaches every phase:
        # the front model call, and the worker (which shares this event for its whole run).
        self.cancel = threading.Event()
        self.busy = False
        self.run_started = 0.0  # time.time() when the current request's worker run began (status line)
        self.pending_steer: list[dict] = []  # steer typed before a worker exists; handed to the next worker
        self.lock = threading.Lock()
        self._restart_note: str | None = None
        self.restarts = 0
        self.stop_reason = ""
        self.reaction: str | None = None  # emoji the conductor put on the latest message (react tool)
        smap = agent_mod.repo_map(self.root)
        self.messages: list[dict] = [
            {"role": "system", "content": ORCHESTRATOR_SYSTEM.format(root=self.root, repo_map=smap)},
        ]

    def clear(self) -> None:
        self.messages = self.messages[:1]
        self.worker_runs = 0
        self.was_cancelled = False
        self.actions = []

    def load_history(self, visible: list[dict]) -> None:
        """Seed orchestrator memory from restored session messages so reloads keep context."""
        self.messages = self.messages[:1]
        for m in visible[-20:]:
            role = m.get("role")
            content = str(m.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                entry: dict = {"role": role, "content": content[:2000]}
                if role == "user" and isinstance(m.get("images"), list) and m["images"]:
                    entry["images"] = m["images"]
                self.messages.append(entry)

    def _spawn_worker(self) -> agent_mod.Agent:
        worker = self._worker_factory(
            self.root,
            self.worker_model,
            ui=self.ui,
            plan=self.plan_only,
            profile=self.profile,
            enable_mcp=self.enable_mcp,
            attribution=self.attribution,
        )
        # The worker listens to the orchestrator's Stop and leaves clearing it to the orchestrator, so a
        # Stop pressed while the front model is still deciding is not wiped when the worker starts.
        worker.cancel = self.cancel
        if getattr(worker, "ws", None) is not None:
            worker.ws.cancel = self.cancel
        worker.owns_cancel = False
        if hasattr(worker, "auto_checks"):
            worker.auto_checks = self.auto_checks
        if hasattr(worker, "reviewer"):
            worker.reviewer = self.reviewer
        return worker

    def add_steer(self, item: dict) -> bool:
        """A message typed mid-run. Goes to the running worker, or waits for the one being dispatched.
        False when nothing is running (the caller queues it as a normal task)."""
        with self.lock:
            if not self.busy:
                return False
            worker = self.active_worker
            if worker is None:
                self.pending_steer.append(item)
                return True
        worker.add_steer(item)
        return True

    def remove_steer(self, item_id) -> None:
        with self.lock:
            self.pending_steer = [it for it in self.pending_steer if it.get("id") != item_id]
            worker = self.active_worker
        if worker is not None and hasattr(worker, "remove_steer"):
            worker.remove_steer(item_id)

    def retry_step(self, why: str = "") -> str:
        worker = self.active_worker
        if not self.busy or worker is None:
            return "Nothing is running right now."
        worker.retry.set()
        return "Retrying the worker's current step" + (f" ({why})." if why else ".")

    def restart_worker(self, note: str = "") -> str:
        if not self.busy:
            return "Nothing is running to restart."
        if self.restarts >= MAX_RESTARTS:
            return self.stop_worker(f"it was already restarted {self.restarts} times")
        self._restart_note = (note or "it stopped making progress").strip()
        self.cancel.set()
        return f"Restarting the worker with a fresh context ({self._restart_note})."

    def stop_worker(self, why: str = "") -> str:
        if not self.busy:
            return "Nothing is running."
        self._restart_note = None
        self.stop_reason = why
        self.cancel.set()
        return "Stopping the worker" + (f": {why}." if why else ".")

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
            return self.restart_worker(str(args.get("note") or user_text))
        if name == "stop_worker":
            return self.stop_worker("asked in chat")
        return None

    def _watchdog(self) -> None:
        """While a worker runs, step in on its own when it stops moving: first retry the stuck step, on the
        next stall start a fresh worker with a note (at most MAX_RESTARTS), then stop and say why.
        The person sees one quiet line per action, not a "might be hung" warning."""
        stalls, seen_restarts = 0, 0
        while self.busy:
            time.sleep(STALL_SECONDS / 60 if STALL_SECONDS < 60 else 1.0)
            act = getattr(self.ui, "last_activity", None)
            if act is None or self.cancel.is_set() or getattr(self.ui, "waiting", None):
                continue  # waiting on the person is not a stall
            if self.restarts != seen_restarts:  # a fresh worker gets a fresh retry
                seen_restarts, stalls = self.restarts, 0
            idle = time.monotonic() - act
            if idle < STALL_SECONDS:
                continue
            stalls += 1
            what = self.status_line() or "no detail"
            if stalls == 1:
                self.ui.info(f"(conductor: no progress for {int(idle)}s, retrying the stuck step)")
                self.retry_step()
            else:
                msg = self.restart_worker(f"no progress for {int(idle)}s even after a retry. {what}")
                self.ui.info(f"(conductor: {msg[0].lower() + msg[1:]})")
            if hasattr(self.ui, "last_activity"):
                self.ui.last_activity = time.monotonic()  # give the action a full window to work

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
                    "Nothing happens until they answer the card in the chat or press Stop.")
        run = ""
        if self.run_started:
            n = int(getattr(self.ui, "tool_calls", 0) or 0)
            run = f"The worker has been running {ago(self.run_started)} and has made {n} tool call{'s' if n != 1 else ''}. "
        act = getattr(self.ui, "last_activity", None)
        alive = (f" Its last sign of progress was {int(max(0, time.monotonic() - act))}s ago." if act is not None else "")
        tool = getattr(self.ui, "current_tool", None)
        if tool:
            detail = str(tool.get("detail") or "")[:200]
            return (f"{run}Its latest step is {tool.get('name')}: {detail} (started {ago(tool.get('since'))} ago)."
                    f"{alive}")
        return f"{run}It is thinking about its next step.{alive}"

    def _front_chat(self, messages: list[dict]) -> dict:
        """Call the front model on a thread so Stop works while it thinks (it can take minutes)."""
        box: dict = {}

        def call() -> None:
            try:
                box["resp"] = self._chat_fn(self.front_model, messages, ORCHESTRATOR_TOOLS)
            except Exception as e:  # noqa: BLE001 - re-raised on the caller's thread
                box["err"] = e

        th = threading.Thread(target=call, daemon=True)
        th.start()
        while th.is_alive():
            if self.cancel.is_set():
                raise agent_mod.Cancelled()
            th.join(0.2)
        if self.cancel.is_set():
            raise agent_mod.Cancelled()
        if "err" in box:
            raise box["err"]
        return box.get("resp") or {}

    @staticmethod
    def build_worker_brief(original_request: str, notes: str = "", history: str = "") -> str:
        """Always pass the user's original request verbatim so edge-case requirements are never lost.
        history: the last few turns, so "continue" or "fix that" means something to a fresh worker."""
        notes = (notes or "").strip()
        parts = []
        if history:
            parts.append("Earlier in this chat (context only: do NOT redo or resume an earlier request, above all one "
                         "marked STOPPED, unless the request below asks for it):\n" + history)
        if not notes or notes == original_request.strip():
            if not parts:
                return original_request
            parts.append(f"Original request:\n{original_request}")
        else:
            parts.append(f"Original request:\n{original_request}\n\nOrchestrator notes:\n{notes}")
        return "\n\n".join(parts)

    def recent_history(self, turns: int = 4, chars: int = 700) -> str:
        """The last few user/assistant messages before the current one, trimmed."""
        prior = [m for m in self.messages[1:-1] if m.get("role") in ("user", "assistant") and m.get("content")]
        lines = []
        for m in prior[-turns:]:
            text = str(m["content"]).strip()
            if len(text) > chars:
                text = text[:chars] + " ..."
            if m["role"] == "assistant" and text.startswith("(Stopped by"):
                text = "STOPPED before finishing; the person moved on. " + text
            lines.append(f"{'Person' if m['role'] == 'user' else 'mentat'}: {text}")
        return "\n".join(lines)

    def run(self, user_text: str, images: list[str] | None = None) -> str:
        """Handle a user turn: reply directly, steer an active worker, or dispatch a disposable worker."""
        self.cancel.clear()
        self.was_cancelled = False
        self.actions = []
        self._undo_all = []
        with self.lock:
            self.busy = True
        try:
            return self._run(user_text, images)
        except agent_mod.Cancelled:
            self.was_cancelled = True
            reply = "(Stopped by the person before finishing.)"
            self.messages.append({"role": "assistant", "content": self._memory_note(reply)})
            return reply
        finally:
            self.cancel.clear()
            with self.lock:
                self.busy = False
                self.active_worker = None
                left, self.pending_steer = self.pending_steer, []
            spill = getattr(self, "steer_spill", None)
            for it in left:
                if spill:
                    spill(it)

    def _run(self, user_text: str, images: list[str] | None = None) -> str:
        msg: dict = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        self.messages.append(msg)

        resp = self._front_chat(self.messages)
        assistant_msg = resp.get("message", {}) if isinstance(resp, dict) else {}
        self.reaction, calls = take_reaction(assistant_msg.get("tool_calls") or [])
        content = str(assistant_msg.get("content", "")).strip()
        m = TEXT_REACTION.match(content)
        if m and not calls:  # the model wrote the reaction instead of calling react
            self.reaction, content = reaction_emoji(m.group(1)), ""

        if not calls and (DONE_CLAIM.search(content) or ACTION_ASK.match(user_text)):
            calls = [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]  # #136
        if not calls:
            if self.reaction:
                return ""  # nothing goes in memory: gemma copies "(reacted 👍)" back as text
            self.messages.append({"role": "assistant", "content": content})
            return content

        call = calls[0].get("function", {})
        name = call.get("name", "")
        args = call.get("arguments") or {}

        if name == "steer_worker" and self.active_worker is not None:
            instruction = str(args.get("instruction") or user_text).strip()
            if hasattr(self.active_worker, "add_steer"):
                self.active_worker.add_steer({"id": None, "text": instruction, "images": None})
            else:
                self.active_worker.steer(instruction)
            reply = f"Steered active worker: {instruction}"
            self.messages.append({"role": "assistant", "content": reply})
            return reply

        # Default tool path: dispatch_worker (fresh disposable context)
        notes = str(args.get("notes") or "").strip()
        brief = self.build_worker_brief(user_text, notes, self.recent_history())
        self._start_job(args, user_text, content)
        summary, plan = self._run_worker(brief, images=images, take_early=True, title=user_text)
        if plan is not None and plan.big and len(plan.steps) > 1 and not self.was_cancelled:
            summary = self._run_steps(user_text, plan, summary)
        elif str(summary).startswith("NOT finished: checks still fail") and not self.was_cancelled:
            # #87: one fresh-worker retry with a clean context after the repair loop gives up
            self.ui.info("(starting one fresh worker to fix remaining check failures)")
            retry_brief = (
                f"Original request:\n{user_text}\n\n"
                f"Previous worker left failing checks:\n{summary[:1500]}\n\n"
                "Inspect the current diff/files and fix the remaining failure cleanly."
            )
            summary, _ = self._run_worker(retry_brief, images=images, kind="retry", title=user_text)
        unbacked = check_claims(str(summary), self.actions) if not self.was_cancelled else ""
        if unbacked:
            summary = f"{summary}\n\n(mentat check: {unbacked}.)"
        summary = replytext.tidy(summary)
        self.messages.append({"role": "assistant", "content": self._memory_note(summary)})
        return summary

    def submit(self, user_text: str, images: list[str] | None = None,
               on_done: Callable[[str, bool, list[dict]], None] | None = None) -> tuple[str | None, bool]:
        """Async entry point (#62): replies directly or steers immediately; dispatches workers on a background thread.
        Returns (immediate_reply_or_None, worker_is_running)."""
        msg: dict = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        self.reaction = None
        with self.lock:
            self.messages.append(msg)
            snapshot = list(self.messages)
            worker_active = self.busy
        status = self.status_line() if worker_active else ""
        if worker_active and RETRY_WORDS.match(user_text):
            reply = self.retry_step("asked in chat") + (f" {status}" if status else "")
            with self.lock:
                self.messages.append({"role": "assistant", "content": reply})
            return reply, True
        if status:
            # The front model can only answer "what's going on?" from what it is told.
            snapshot.insert(len(snapshot) - 1, {"role": "system", "content": f"Live worker status: {status}"})

        try:
            resp = self._front_chat(snapshot)
        except agent_mod.Cancelled:
            raise
        except Exception:  # noqa: BLE001 - mid-run, a status line beats silence
            if not worker_active:
                raise
            resp = {}
        assistant_msg = resp.get("message", {}) if isinstance(resp, dict) else {}
        self.reaction, calls = take_reaction(assistant_msg.get("tool_calls") or [])
        content = str(assistant_msg.get("content", "")).strip()
        m = TEXT_REACTION.match(content)
        if m and not calls:  # the model wrote the reaction instead of calling react
            self.reaction, content = reaction_emoji(m.group(1)), ""

        if not calls and not worker_active and (DONE_CLAIM.search(content) or ACTION_ASK.match(user_text)):
            # #136: "update handoff" got a summary that said it was done, with no worker run. Work is done by
            # workers only, so a reply that claims work, or skips work the person asked for, becomes a dispatch.
            calls = [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]
        elif not calls and worker_active and DONE_CLAIM.search(content):
            content = ""  # mid-run the task isn't done yet; say what is really happening instead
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

        if name == "steer_worker" and self.active_worker is not None:
            instruction = str(args.get("instruction") or user_text).strip()
            if hasattr(self.active_worker, "add_steer"):
                self.active_worker.add_steer({"id": None, "text": instruction, "images": None})
            else:
                self.active_worker.steer(instruction)
            # A note passed to the running worker needs no reply: a 👍 on the message says it got there.
            self.reaction = self.reaction or "👍"
            with self.lock:
                self.messages.append({"role": "assistant", "content": f"Passed to the worker: {instruction}"})
            return "", True

        if worker_active:
            # Never start a second worker beside the running one: hand the message to it as a steer.
            with self.lock:
                worker = self.active_worker
                if worker is None:
                    self.pending_steer.append({"id": None, "text": user_text, "images": images})
            if worker is not None:
                worker.add_steer({"id": None, "text": user_text, "images": images})
            self.reaction = self.reaction or "👍"
            with self.lock:
                self.messages.append({"role": "assistant", "content": "Passed to the running worker."})
            return "", True

        notes = str(args.get("notes") or "").strip()
        brief = self.build_worker_brief(user_text, notes, self.recent_history())
        self._start_job(args, user_text, content)

        def _bg() -> None:
            self.cancel.clear()
            self.was_cancelled = False
            self.actions = []
            self._undo_all = []
            if hasattr(self.ui, "current_tool"):
                self.ui.current_tool = None
            self._restart_note, self.restarts, self.stop_reason = None, 0, ""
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
                summary, plan = self._run_worker(brief, images=images, take_early=True, title=user_text)
                while self._restart_note is not None:
                    note, self._restart_note = self._restart_note, None
                    self.restarts += 1
                    self.cancel.clear()
                    self.was_cancelled = False
                    if hasattr(self.ui, "last_activity"):
                        self.ui.last_activity = time.monotonic()
                    done = "; ".join(f"{a.get('kind')} {a.get('what')} ({a.get('status')})"
                                     for a in self.actions[-12:]) or "nothing yet"
                    summary, plan = self._run_worker(
                        f"Original request:\n{user_text}\n\nA previous worker on this request was stopped and "
                        f"restarted because: {note}\nWhat it had done: {done}\n\nIts file edits are kept. Check "
                        "the current files, then finish the request. Don't repeat the step that got it stuck.",
                        images=images, kind="restart", title=user_text)
                unbacked = check_claims(str(summary), self.actions) if not self.was_cancelled else ""
                if unbacked:
                    summary = f"{summary}\n\n(mentat check: {unbacked}.)"
                if self.was_cancelled and self.stop_reason:
                    summary = f"(Stopped by mentat's conductor: {self.stop_reason}.)\n\n{summary}"
                if plan is not None and plan.big and len(plan.steps) > 1 and not self.was_cancelled:
                    summary = self._run_steps(user_text, plan, summary)
                elif str(summary).startswith("NOT finished: checks still fail") and not self.was_cancelled:
                    self.ui.info("(starting one fresh worker to fix remaining check failures)")
                    retry_brief = (
                        f"Original request:\n{user_text}\n\n"
                        f"Previous worker left failing checks:\n{summary[:1500]}\n\n"
                        "Inspect the current diff/files and fix the remaining failure cleanly."
                    )
                    summary, _ = self._run_worker(retry_brief, images=images, kind="retry", title=user_text)
            except agent_mod.Cancelled:
                self.was_cancelled = True
                summary = "(Stopped by the person before finishing.)"
            except Exception as e:
                summary = f"error: {e}"
            finally:
                summary = replytext.tidy(summary)
                self.cancel.clear()
                with self.lock:
                    self.busy = False
                    self.active_worker = None
                    self.messages.append({"role": "assistant", "content": self._memory_note(summary)})
                if on_done:
                    on_done(summary, self.was_cancelled, list(self.actions))

        t = threading.Thread(target=_bg, daemon=True)
        t.start()
        return None, True

    def _start_job(self, args: dict, user_text: str, content: str) -> None:
        """A request goes to a worker: the panel shows the conductor's one-line ack, then one fixed line for the
        worker (title + status mark); its transcript opens beside the chat."""
        self.jobs += 1
        title = job_title_for(args.get("title"), user_text)
        ack = ack_line(content)
        with self.lock:
            self.messages.append({"role": "assistant", "content": f"{ack} (started a worker: {title})"})
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            emit({"type": "job_start", "job": self.jobs, "title": title, "ack": ack})

    def _memory_note(self, summary: str) -> str:
        """What the conductor remembers of a run. A stopped run also lists what it already did, so the next
        worker can see it as fact instead of redoing it from scratch."""
        summary = str(summary or "")
        if not self.was_cancelled or not self.actions:
            return summary
        done = "; ".join(f"{a.get('kind')} {a.get('what')} ({a.get('status')})" for a in self.actions[-12:])
        return f"{summary}\nAlready done before the stop: {done}"

    def _announce_run(self, kind: str, title: str) -> None:
        """Tell the panel a new worker run starts, so each run gets its own labelled step list (#worker-steps)."""
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            first = next((ln.strip() for ln in str(title or "").splitlines() if ln.strip()), "")
            emit({"type": "run_start", "run": self.worker_runs, "kind": kind, "title": first[:120]})

    def _run_worker(self, brief: str, images=None, take_early: bool = False, plan=None, step=None, review=None,
                    kind: str = "new", title: str = ""):
        """One disposable worker run. Returns (summary, the plan it worked to).
        kind/title label the run in the panel: new, restart, retry, step N, review."""
        worker = self._spawn_worker()
        if hasattr(worker, "stepwise"):
            worker.stepwise = True
            worker.preset_plan = plan
            worker.step = step
        with self.lock:
            self.active_worker = worker
            if take_early:
                early, self.pending_steer = self.pending_steer, []
            else:
                early = []
        for it in early:
            worker.add_steer(it)
        self.worker_runs += 1
        self._announce_run(kind, title or brief)
        if self.cancel.is_set():
            raise agent_mod.Cancelled()
        summary, used_plan = "", None
        if review is not None and hasattr(worker, "reviewer"):
            worker.reviewer = review
        try:
            summary = worker.run(brief, images=images)
            self.was_cancelled = bool(getattr(worker, "was_cancelled", False))
            used_plan = getattr(worker, "work_plan", None)
        finally:
            # Kept even when Stop raises mid-run, so the stopped run's actions reach the next worker's brief.
            self.actions = self.actions + list(getattr(worker, "actions", []))
            self._undo_all.extend(list(getattr(getattr(worker, "ws", None), "undo", []) or []))
            with self.lock:
                self.active_worker = None
            saved = agent_mod.save_worker_log(self.transcript_dir, worker, brief, summary)
            if saved:
                self.last_worker_log = saved
            del worker  # disposable context
        return summary, used_plan

    @staticmethod
    def step_brief(original_request: str, plan, k: int, notes: list[str]) -> str:
        done = "\n\n".join(f"Step {i}: {n.strip()[:1200]}" for i, n in enumerate(notes, 1))
        return (f"Original request:\n{original_request}\n\nThe accepted plan (steps marked [x] are done):\n"
                f"{plan.text(done=k - 1)}\n\nNotes from earlier steps:\n{done or '(none)'}\n\n"
                f"Do ONLY step {k} now: {plan.steps[k - 1]}\nThe plan is already accepted, so don't submit a new "
                "one. An earlier worker may already have done this step: check first, and if it is done, just "
                f"say so. Use outline and read only the lines you need. When step {k} is done, reply with no tool "
                "call: 'Done:' what you changed and how you checked it, and 'Next:' anything the next step must know.")

    def _run_steps(self, original_request: str, plan, first_summary: str) -> str:
        """A big plan: one fresh worker per step, the plan and Done/Next notes carried over (#68)."""
        notes = [first_summary]
        emit = getattr(self.ui, "emit", None)
        for k in range(2, len(plan.steps) + 1):
            if agent_mod.unfinished_edits(self.actions):
                break  # an edit failed and wasn't fixed: don't build on it
            if callable(emit):
                emit({"type": "plan", "files": plan.files, "symbols": plan.symbols, "steps": plan.steps,
                      "done": k - 1, "big": True})
            self.ui.info(f"(step {k} of {len(plan.steps)}: {plan.steps[k - 1]})")
            summary, _ = self._run_worker(self.step_brief(original_request, plan, k, notes), plan=plan, step=k,
                                          kind=f"step {k}/{len(plan.steps)}", title=plan.steps[k - 1])
            notes.append(summary)
            if self.was_cancelled:
                break
        done = len(notes) if not self.was_cancelled else len(notes) - 1
        stopped = next((i for i, n in enumerate(notes[:done], 1) if _stopped(n)), 0)
        if stopped:
            done = stopped - 1  # a step that hit the step limit or a loop guard isn't done
        left = [s for i, s in enumerate(plan.steps, 1) if i > done]
        failed = agent_mod.unfinished_edits(self.actions)
        if callable(emit):
            emit({"type": "plan", "files": plan.files, "symbols": plan.symbols, "steps": plan.steps,
                  "done": done, "big": True})
        if not left and not failed:
            head = f"Finished all {len(plan.steps)} plan steps."
        else:
            why = _stop_reason(notes[stopped - 1]) if stopped else ("you stopped it" if self.was_cancelled else "")
            head = self.unfinished_head(len(plan.steps), done, left, failed, why)
        if not left and not failed and not self.was_cancelled:
            fix = self._review_all(original_request, plan)
            if fix:
                notes.append(fix)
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

    def _review_all(self, original_request: str, plan) -> str:
        """Step-by-step runs: one review of the whole diff across all steps, and one repair worker if needed."""
        from . import ollama, reviewer
        if (self.reviewer or "auto").lower() in ("off", "none", "false", "no", ""):
            return ""
        model = reviewer.pick(self.worker_model, ollama.local_models(), self.reviewer)
        diff = reviewer.diff_from_undo(self.root, self._undo_all)
        if not model or not diff.strip():
            return ""
        self.ui.info(f"→ review: {model}")
        box: dict = {}

        def call() -> None:
            try:
                box["text"] = reviewer.ask(agent_mod.local_only(ollama.API), model, original_request, plan.text(), diff,
                                           num_ctx=ollama.DEFAULT_NUM_CTX if model == self.worker_model else None)
            except Exception as e:  # noqa: BLE001 - a failed review never breaks the run
                box["err"] = e

        th = threading.Thread(target=call, daemon=True)
        th.start()
        while th.is_alive():
            if self.cancel.is_set():
                raise agent_mod.Cancelled()
            th.join(0.2)
        if "err" in box:
            self.actions.append({"kind": "command", "what": f"review: {model}", "status": "declined",
                                 "detail": f"skipped: {box['err']}"[:80]})
            return ""
        passed, problems = reviewer.parse(box.get("text", ""))
        self.actions.append({"kind": "command", "what": f"review: {model}", "status": "ok",
                             "detail": "PASS" if passed else f"{len(problems)} point(s) sent back for a fix"})
        if passed:
            return ""
        brief = (f"Original request:\n{original_request}\n\nThe accepted plan (all steps done):\n{plan.text(len(plan.steps))}"
                 f"\n\n{reviewer.note(model, problems)}")
        summary, _ = self._run_worker(brief, plan=plan, step=None, review="off", kind="review", title=original_request)
        return f"(review fixes) {summary}"
