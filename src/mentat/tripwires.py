"""Reviewer tripwires (#296): the small reviewer model answers fixed yes/no questions, code acts on the answers.

Switch: MENTAT_TRIPWIRES=1 (off by default, see switches.py). Design and how it is scored: docs/tripwires.md.

The small model (nemotron-3-nano:4b by default, the same pick as the diff reviewer) never writes code and never
keeps state. The harness is the memory: for each check, code builds a compact fact packet from the run (tool
calls, files read and re-read, edits, test results), the model answers a few numbered yes/no questions in ONE
call, and code decides what happens. A trip sends gemma a one-line note; it never edits anything.

Checks here:
- Loop watchdog (every WATCH_EVERY tool calls): "progressing or circling?" Code skips the model when the window
  plainly made progress (an edit saved). First trip: a note asking for a written plan, or for the edit now.
  Second trip: the run stops and asks the person. Motivating case: self-fix #8, 155 tool calls, 0 edits.
- Diff facts (code only, used by the offline scorer first): named files untouched, asserts or tests removed,
  debug prints left, scratch files. Motivating case: the #269 run edited plan.py and wrote test_clone/.

Everything the model is asked goes through `ask_yes_no` and `facts`, so the offline scorer
(bench/selfhost/tripwire_score.py) builds packets the same way a live run does (offline packets have no PLAN line:
logs don't keep the plan text). MENTAT_TRIPWIRES=shadow asks and logs every check but never acts.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field

from . import ctxguard

_CAL = ctxguard.Calibration()

WATCH_EVERY = 15          # tool calls between watchdog checks
WINDOW = 15               # tool calls shown in the packet
ASK_TIMEOUT = 60          # seconds; a slow or failed answer is "no trip" (fail open)
MAX_TRIPS = 2             # the second trip stops the run
NOTE = "(Automatic note from mentat, not the person.) "

EDIT_TOOLS = {"write_file", "append_file", "replace_in_file", "replace_lines"}
LOOK_TOOLS = {"read_file", "outline", "search", "list_files", "find_symbol"}
_TEST_CMD = re.compile(r"\b(pytest|unittest|npm (?:run )?test|node --test|go test|cargo test|make test|tox)\b")
_NAMED_PATH = re.compile(r"(?<![\w/-])((?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]{1,6})(?![\w/])")  # keeps .github/...


# ---------------------------------------------------------------- steps: one shape for live runs and logs

@dataclass
class Step:
    tool: str
    target: str = ""      # path, command or pattern: what the call was about
    ok: bool = True
    first: str = ""       # first line of the result

    @property
    def edit(self) -> bool:
        return self.tool in EDIT_TOOLS

    @property
    def test(self) -> bool:
        return self.tool == "run_command" and bool(_TEST_CMD.search(self.target))

    def line(self) -> str:
        return f"{self.tool}({self.target[:70]}) -> {'ok' if self.ok else 'FAILED'}: {self.first[:70]}"


def _target(tool: str, args: dict) -> str:
    for k in ("command", "path", "pattern", "query", "symbol", "name"):
        if args.get(k):
            t = re.sub(r"\s+", " ", str(args[k])).strip()
            if tool == "read_file" and (args.get("start") or args.get("end")):
                t += f":{args.get('start') or 1}-{args.get('end') or ''}"   # paging through a file isn't a repeat
            return t
    return ""


def _ok(tool: str, first: str) -> bool:
    f = first.strip().lower()
    if tool == "run_command":
        return f.startswith("exit code 0")
    if tool in EDIT_TOOLS:
        return f.startswith(("created", "updated"))
    return not f.startswith(("error", "not run", "refused"))


def steps_from_messages(messages: list[dict]) -> list[Step]:
    """Tool calls in order, each with its result, from an agent's messages (live) or a saved worker log."""
    out: list[Step] = []
    pending: list[tuple[str, dict]] = []
    for m in messages:
        if m.get("role") == "assistant":
            for c in m.get("tool_calls") or []:
                fn = c.get("function") or {}
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                pending.append((str(fn.get("name") or ""), args if isinstance(args, dict) else {}))
        elif m.get("role") == "tool":
            tn = str(m.get("tool_name") or "")
            i = next((i for i, (n, _a) in enumerate(pending) if n == tn), 0) if tn else 0
            name, args = pending.pop(i) if pending else (tn, {})
            first = str(m.get("content") or "").split("\n", 1)[0]
            out.append(Step(name, _target(name, args), _ok(name, first), first))
    return out


def steps_from_events(events: list[dict]) -> list[Step]:
    """The same from a bench events.jsonl (tool_start / tool_end pairs), where whole results aren't kept."""
    out: list[Step] = []
    open_: list[tuple[str, str]] = []
    for e in events:
        if e.get("type") == "tool_start" and e.get("name") not in ("review", "tripwire"):
            open_.append((str(e.get("name") or ""), re.sub(r"\s+", " ", str(e.get("detail") or "")).strip()))
        elif e.get("type") == "tool_end" and open_:
            name, target = open_.pop(0)
            first = str(e.get("detail") or "").split("\n", 1)[0]
            out.append(Step(name, target, str(e.get("status") or "ok") == "ok", first))
    return out


# ---------------------------------------------------------------- fact packet

def facts(task: str, steps: list[Step], plan: str = "") -> dict:
    """What code knows about the run so far, as counters. Built the same way live and offline."""
    last_edit = max((i for i, s in enumerate(steps) if s.edit and s.ok), default=-1)
    since = steps[last_edit + 1:]
    window = steps[-WINDOW:]
    reads: dict[str, int] = {}
    for s in steps:
        if s.tool == "read_file" and s.target:
            path = re.sub(r":\d+-\d*$", "", s.target)
            reads[path] = reads.get(path, 0) + 1
    seen: dict[tuple[str, str], int] = {}
    for s in window:
        seen[(s.tool, s.target)] = seen.get((s.tool, s.target), 0) + 1
    tests = [s for s in steps if s.test]
    return {
        "task": re.sub(r"\s+", " ", task or "").strip()[:600],
        "plan": re.sub(r"\s+", " ", plan or "").strip()[:300],
        "calls": len(steps),
        "edits_ok": sum(1 for s in steps if s.edit and s.ok),
        "edits_failed": sum(1 for s in steps if s.edit and not s.ok),
        "calls_since_edit": len(since),
        "looks_since_edit": sum(1 for s in since if s.tool in LOOK_TOOLS or (s.tool == "run_command" and not s.test)),
        "window_edits_ok": sum(1 for s in window if s.edit and s.ok),
        "window_tests": sum(1 for s in window if s.test),
        "window_repeats": sum(n - 1 for n in seen.values() if n > 1),
        "files_read": len(reads),
        "most_read": max(reads.items(), key=lambda kv: kv[1]) if reads else ("", 0),
        "tests_run": len(tests),
        "last_test": (tests[-1].target[:80], tests[-1].ok) if tests else None,
        "named_files": sorted({m.group(1).removeprefix("./") for m in _NAMED_PATH.finditer(task or "")})[:6],
        "window": [s.line() for s in window],
    }


def render(f: dict) -> str:
    """The packet as plain text, facts first, so the shared prefix stays the same across questions."""
    mr = f["most_read"]
    lt = f["last_test"]
    lines = [
        f"REQUEST: {f['task']}",
        *( [f"PLAN: {f['plan']}"] if f["plan"] else []),
        f"FILES THE REQUEST NAMES: {', '.join(f['named_files']) or 'none'}",
        f"TOOL CALLS SO FAR: {f['calls']}. Saved edits: {f['edits_ok']} (failed edits: {f['edits_failed']}).",
        f"Calls since the last saved edit: {f['calls_since_edit']} ({f['looks_since_edit']} were reads/searches).",
        f"Files read: {f['files_read']}" + (f"; most read: {mr[0]} x{mr[1]}" if mr[1] else "") + ".",
        f"Repeated calls in the last {len(f['window'])}: {f['window_repeats']}.",
        "Tests: " + (f"{f['tests_run']} run, last `{lt[0]}` {'passed' if lt[1] else 'FAILED'}." if lt else "none run."),
        f"LAST {len(f['window'])} CALLS:",
        *f["window"],
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- asking: one batched yes/no prompt

WATCH_QUESTIONS = [
    "Is the worker repeating reads, searches or commands that already gave it the same information?",
    "From what it has read, could the worker already make the change the request asks for?",
    "Is the worker spending these calls on files or topics the request does not need?",
]


def prompt(packet: str, questions: list[str]) -> str:
    qs = "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
    keys = ", ".join(f'"{i}": "yes" or "no"' for i in range(1, len(questions) + 1))
    return (f"Facts about an AI coding worker's run, collected by code:\n\n{packet}\n\n"
            f"Answer each question with yes or no, using only the facts above.\n{qs}\n\n"
            f"Reply with JSON only: {{{keys}}}")


def parse_answers(text: str, n: int) -> list[bool | None]:
    """[True/False/None] per question; None = no clear yes or no (counted as a parse failure, never a trip)."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    out: list[bool | None] = [None] * n
    m = re.search(r"\{.*\}", t, flags=re.S)
    if m:
        try:
            d = json.loads(m.group(0))
        except ValueError:
            d = None
        if isinstance(d, dict):
            for i in range(n):
                v = str(d.get(str(i + 1), d.get(i + 1, ""))).strip().lower()
                out[i] = True if v.startswith("y") or v == "true" else False if v.startswith("n") or v == "false" else None
            return out
    for i in range(n):  # "1: yes" / "1. no" lines
        mm = re.search(rf"(?m)^\s*{i + 1}\s*[.:)]\s*(yes|no)\b", t, flags=re.I)
        if mm:
            out[i] = mm.group(1).lower() == "yes"
    return out


def ask_yes_no(api: str, model: str, packet: str, questions: list[str], timeout: float = ASK_TIMEOUT,
               num_ctx: int | None = None) -> tuple[str, dict]:
    """(raw text, timing fields) of one batched question call. Same num_ctx and keep-alive as the diff reviewer,
    so the small model stays loaded beside the worker and costs no swap."""
    from . import llm, ollama, reviewer
    ctx = num_ctx or reviewer.review_ctx(model)
    opts = ollama.chat_options(ctx, temperature=0, num_predict=60)
    ctx = opts["num_ctx"]
    messages = [{"role": "user", "content": prompt(packet, questions)}]
    _, sent_chars, sent_est = ctxguard.prepare(messages, ctx, cal=_CAL, reserve=60)
    data = llm.chat(llm.body(model, messages, ctx, options=opts,
                             keep_alive=reviewer.REVIEW_KEEP_ALIVE, format="json", think=False), timeout, api)
    ctxguard.verify_reply(sent_chars, sent_est, data, ctx, _CAL)
    timing = {k: data.get(k) for k in ("load_duration", "prompt_eval_count", "prompt_eval_duration",
                                       "eval_count", "eval_duration", "total_duration")}
    return str((data.get("message") or {}).get("content") or ""), timing


# ---------------------------------------------------------------- watchdog decision (code decides)

@dataclass
class Verdict:
    ask: bool                 # did the model get asked (False = code decided alone)
    trip: bool
    answers: list = field(default_factory=list)
    why: str = ""


def code_watch(f: dict) -> str:
    """'progressing' when code alone can tell, else 'ask'. Also the code-only arm of the offline ablation."""
    if f["window_edits_ok"] or (f["edits_ok"] and f.get("window_tests")) or f["calls_since_edit"] < WATCH_EVERY:
        return "progressing"
    return "ask"


def code_only_trip(f: dict) -> bool:
    """The no-model baseline: many calls with no edit and repeats in the window."""
    return code_watch(f) == "ask" and f["calls_since_edit"] >= 2 * WATCH_EVERY and f["window_repeats"] >= 3


def code_floor(f: dict) -> bool:
    """Code's own evidence, needed before a model "yes" counts: reading for 15 calls before a first edit is
    normal, so a trip needs repeats in the window or 30+ calls with no saved edit."""
    return f["window_repeats"] >= 2 or f["calls_since_edit"] >= 2 * WATCH_EVERY


def decide(f: dict, answers: list[bool | None]) -> Verdict:
    """Trip only when the model says it is repeating itself (Q1 yes) and code has evidence of its own."""
    if code_watch(f) == "progressing":
        return Verdict(False, False, answers, "edit in window")
    q1 = answers[0] if answers else None
    trip = q1 is True and code_floor(f)
    return Verdict(True, trip, answers, "circling" if trip else ("unclear answer" if q1 is None else "progressing"))


def watch_note(f: dict, answers: list[bool | None], trips: int) -> str:
    can_edit = len(answers) > 1 and answers[1] is True
    off_topic = len(answers) > 2 and answers[2] is True
    named = ", ".join(f["named_files"][:3])
    head = NOTE + f"Watchdog: {f['calls_since_edit']} tool calls since the last saved edit, and the recent ones repeat. "
    if f["edits_ok"]:
        body = "Your edits are already saved: run the targeted test for your change and finish."
    elif can_edit:
        body = "You have read enough: make the edit now, then run the check."
    else:
        body = ("Stop looking around. In your next reply, write a 3-line plan (the file, the exact change, the "
                "check that proves it) AND make the tool call for step 1 in that same reply.")
    if off_topic and named:
        body += f" The request names {named}: start there."
    tail = "" if (f["edits_ok"] or trips < MAX_TRIPS - 1) else " If this trips again, the run stops and asks the person."
    return head + body + tail


STOP_MSG = ("Stopped: the watchdog saw {n} tool calls with no saved edit, twice. Say what to try next, "
            "or 'continue'.")


class Watchdog:
    """Per-task state the harness keeps (the model keeps none): when to look next and how many trips so far."""

    def __init__(self, t0: float = 0.0) -> None:
        self.t0 = t0
        self.trips = 0
        self.edits_at_trip = 0
        self.steps: list[Step] = []   # every tool call of the task, fed per batch: compaction can't hide them
        self.log: list[dict] = []

    @staticmethod
    def due(before: int, after: int) -> bool:
        return before // WATCH_EVERY < after // WATCH_EVERY

    def step(self, f: dict, ask) -> tuple[str, str]:
        """('', '') / ('note', text) / ('stop', text). `ask(packet, questions)` returns the model's raw text."""
        if f["edits_ok"] > self.edits_at_trip:
            self.trips = 0            # a saved edit since the last trip: start over
        if code_watch(f) == "progressing":
            self.log.append({"calls": f["calls"], "asked": False, "trip": False})
            return "", ""
        try:
            raw = ask(render(f), WATCH_QUESTIONS)
        except Exception as e:  # noqa: BLE001 - fail open: no answer is never a trip
            self.log.append({"calls": f["calls"], "asked": True, "trip": False, "err": str(e)[:120]})
            return "", ""
        answers = parse_answers(raw, len(WATCH_QUESTIONS))
        v = decide(f, answers)
        self.log.append({"calls": f["calls"], "asked": True, "trip": v.trip, "answers": answers})
        if not v.trip:
            return "", ""
        self.trips += 1
        self.edits_at_trip = f["edits_ok"]
        if self.trips >= MAX_TRIPS and not f["edits_ok"]:
            return "stop", STOP_MSG.format(n=f["calls_since_edit"])
        return "note", watch_note(f, answers, self.trips)


# ---------------------------------------------------------------- agent hook

def _cancellable(fn, cancel, timeout: float):
    box: dict = {}

    def run() -> None:
        try:
            box["v"] = fn()
        except Exception as e:  # noqa: BLE001
            box["e"] = e

    th = threading.Thread(target=run, daemon=True)
    th.start()
    end = time.monotonic() + timeout
    while th.is_alive() and time.monotonic() < end:
        if cancel is not None and cancel.is_set():
            raise RuntimeError("cancelled")
        th.join(0.2)
    if "e" in box:
        raise box["e"]
    if "v" not in box:
        raise TimeoutError("tripwire answer took too long")
    return box["v"]


def last_batch(messages: list[dict]) -> list[Step]:
    """The tool calls of the latest assistant turn and their results (the tail of the messages)."""
    i = max((i for i, m in enumerate(messages) if m.get("role") == "assistant" and m.get("tool_calls")), default=-1)
    return steps_from_messages(messages[i:]) if i >= 0 else []


def mode() -> str:
    """'off', 'on', or 'shadow' (ask and log every check, never act: collects live labels before any stop)."""
    import os
    v = os.environ.get("MENTAT_TRIPWIRES", "").strip().lower()
    return "shadow" if v == "shadow" else ("on" if v in ("1", "on", "true", "yes") else "off")


def between_steps(agent, sw: dict, task: str, steps_done: int, n_calls: int, recent: list[str]) -> list[tuple[str, str]]:
    """Called by the worker loop after each batch of tool calls: [(kind, text)], kind 'note' (user message) or
    'stop' (final assistant message). Holds the position-fix switch too, so agent.py stays one hook."""
    from . import switches
    out: list[tuple[str, str]] = []
    before = steps_done - n_calls
    if sw.get("POSITION_FIX") and before // switches.POSITION_EVERY < steps_done // switches.POSITION_EVERY:
        plan_text = agent.work_plan.text() if agent.work_plan is not None else ""
        out.append(("note", switches.position_fix(steps_done, task, plan_text, agent.actions, recent)))
    m = mode()
    if m == "off" or getattr(agent, "plan", False):   # plan mode never edits: nothing to watch
        return out
    wd = getattr(agent, "_watchdog", None)
    if wd is None or wd.t0 != agent._t0:
        wd = agent._watchdog = Watchdog(agent._t0)
    wd.steps += last_batch(agent.messages)
    if not Watchdog.due(before, steps_done):
        return out
    last_msg = agent.messages[-1] if agent.messages else {}
    if last_msg.get("role") == "user" or out:
        return out   # a loop/search guard (or the position fix) already spoke this step: one note at a time
    from . import llm, ollama, reviewer
    model = reviewer.pick(agent.model, ollama.local_models(), agent.reviewer)
    if model is None:
        return out
    plan_text = agent.work_plan.text() if agent.work_plan is not None else ""
    f = facts(task, wd.steps, plan_text)

    # The worker's own model (and the conductor's, set by the orchestrator) keep their num_ctx: no reload (#366).
    ctx = reviewer.review_ctx(model, {**getattr(agent, "peer_ctx", {}), agent.model: agent.context})

    def ask(packet: str, questions: list[str]) -> str:
        return _cancellable(lambda: ask_yes_no(llm.local_only(ollama.API), model, packet, questions, num_ctx=ctx)[0],
                            agent.cancel, ASK_TIMEOUT + 5)

    trips_before = wd.trips
    kind, text = wd.step(f, ask)
    last = wd.log[-1] if wd.log else {}
    agent.timeline.append({"at": round(time.monotonic() - agent._t0, 1), "tool": "tripwire",
                           "status": "tripped" if last.get("trip") else ("asked" if last.get("asked") else "skipped"),
                           "check": "watchdog", "mode": m, "model": model, "answers": last.get("answers"),
                           "calls": f["calls"], "calls_since_edit": f["calls_since_edit"]})
    if kind and m == "shadow":
        wd.trips = trips_before   # shadow: logged above, never acted on, never counted toward a stop
        return out
    if kind:
        agent.ui.info(f"(watchdog: {f['calls_since_edit']} calls with no saved edit; "
                      f"{'stopping' if kind == 'stop' else ('nudging to finish' if f['edits_ok'] else 'asking for a plan')})")
        out.append((kind, text))
    return out


# ---------------------------------------------------------------- diff facts (code-only checks)

# Always a leftover: debuggers. A print/console.log is a leftover when it says so (debug, here, locals) or sits in
# library code that doesn't talk to the terminal (src/ outside the CLI, the extension); scripts, bench and tests
# print on purpose (dev split: 14 of 106 good PRs tripped on that before this rule).
_DEBUGGER = re.compile(r"^\+(?!\+\+).*?(\bpdb\.set_trace\(|\bbreakpoint\(\)|\bdebugger;)")
_PRINT = re.compile(r"^\+(?!\+\+)\s*(print\(|console\.log\()")
_SAYS_DEBUG = re.compile(r"debug|\bhere\b|locals\(\)|xxx", re.I)
_PRINTS_ON_PURPOSE = re.compile(r"^(scripts|bench|tests?)/|(^|/)(cli|tui|banner|demo|__main__)\.py$|\.(sh|yml|yaml)$")
_ASSERT_DEL = re.compile(r"^-(?!--)\s*(assert\b|self\.assert|expect\()")
_TEST_DEL = re.compile(r"^-(?!--)\s*(def test_|it\(|test\()")
_SCRATCH = re.compile(r"(^|/)(tmp|scratch|test_clone|out)/|\.(orig|rej|bak|swp)$|(^|/)(debug|scratch|tmp)[^/]*\.\w+$")


def diff_files(diff: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"(?m)^\+\+\+ b/(\S+)", diff or "")]


def diff_facts(request: str, diff: str) -> dict:
    files = diff_files(diff)
    named = sorted({m.group(1).removeprefix("./") for m in _NAMED_PATH.finditer(request or "")})
    lines = (diff or "").splitlines()

    def hit(n: str) -> bool:
        return any(f == n or f.endswith("/" + n) or n.endswith("/" + f) for f in files)

    test_file = re.compile(r"(^|/)tests?/|test_[^/]*$|_test\.\w+$|\.test\.\w+$")
    debug, new_tests, file, debug_at = 0, 0, "", []
    for ln in lines:
        m = re.match(r"^\+\+\+ b/(\S+)", ln)
        if m:
            file = m.group(1)
            continue
        if _DEBUGGER.match(ln) or (_PRINT.match(ln) and (_SAYS_DEBUG.search(ln) or not _PRINTS_ON_PURPOSE.search(file))):
            debug += 1
            debug_at.append(f"{file}: {ln[1:].strip()[:60]}")
        if re.match(r"^\+\s*(async\s+)?def test_", ln):
            new_tests += 1
    return {
        "files": files,
        "named": named,
        "named_touched": [n for n in named if hit(n)],
        "unnamed_touched": [f for f in files if named and not any(f == n or f.endswith("/" + n) for n in named)],
        "asserts_removed": sum(1 for ln in lines if _ASSERT_DEL.match(ln)),
        "asserts_added": sum(1 for ln in lines if ln.startswith("+") and re.match(r"^\+\s*(assert\b|self\.assert|expect\()", ln)),
        "tests_removed": sum(1 for ln in lines if _TEST_DEL.match(ln)),
        "debug_added": debug,
        "debug_at": debug_at[:3],
        "tests_added": new_tests,
        "scratch_files": [f for f in files if _SCRATCH.search(f)],
        "only_tests": bool(files) and all(test_file.search(f) for f in files),
    }


def diff_flags(f: dict) -> list[str]:
    """Code-only diff tripwires. Each is a class name used by the offline scorer."""
    flags = []
    if f["named"] and not f["named_touched"]:
        flags.append("named-file-untouched")
    if f["asserts_removed"] > f["asserts_added"]:
        flags.append("assert-weakened")
    if f["tests_removed"]:
        flags.append("test-deleted")
    if f["debug_added"]:
        flags.append("debug-left")
    if f["tests_added"] and not f["asserts_added"]:
        flags.append("test-without-assert")
    if f["scratch_files"]:
        flags.append("scratch-file")
    return flags


# ---------------------------------------------------------------- done-time diff check (code only, live)

# Flags the done-time check acts on (one note). The rest are logged only: on real merged PRs named-file-untouched
# made 5 of 6 false flags and misreads "do not touch X"; test-deleted / test-without-assert fire on a renamed or
# re-signed test (Fable review, Dec 19). Scratch files count only when this run created them.
ACT_ON = ("assert-weakened", "debug-left", "scratch-file")


def diff_note(f: dict, flags: list[str]) -> str:
    bits = []
    if "debug-left" in flags:
        bits.append("a debug print or breakpoint was added (" + "; ".join(f["debug_at"]) + "): remove it")
    if "assert-weakened" in flags:
        bits.append(f"{f['asserts_removed']} assertion(s) removed and {f['asserts_added']} added: put back any check "
                    "you weakened to make a test pass")
    if "scratch-file" in flags:
        bits.append("you created " + ", ".join(f["scratch_files"][:3]) + ", which look like scratch files: delete "
                    "them if the request doesn't need them")
    return (NOTE + "Before you finish, code checks of your diff found: " + "; ".join(bits) + ". If it is on "
            "purpose, keep it and say why in one line in your final reply. This note comes once.")


def red_green(steps: list[Step]) -> bool | None:
    """Did one of the worker's own test commands fail and then pass later? None when it ran none. Logged only; the
    harness's own checks (done-gate, FOCUSED_DONE) are not in these steps."""
    tests = [s.ok for s in steps if s.test]
    if not tests:
        return None
    return any(not ok and any(tests[i + 1:]) for i, ok in enumerate(tests))


def _task_diff(agent) -> tuple[str, set[str]]:
    """(diff of what THIS task changed, files it created). The undo list spans the session; a task starts at its
    last checkpoint. No length cut: a cut diff would hide files from the checks."""
    from . import reviewer
    start = agent.checkpoints[-1][1] if getattr(agent, "checkpoints", None) else 0
    undo = agent.ws.undo[start:]
    first: dict = {}
    for path, old in undo:
        first.setdefault(path, old)
    created = set()
    for path, old in first.items():
        if old is None:
            try:
                created.add(path.relative_to(agent.ws.root).as_posix())
            except ValueError:
                created.add(str(path))
    return reviewer.diff_from_undo(agent.ws.root, undo, max_chars=10**7), created


def _check(agent, task: str) -> tuple[dict, list[str], list[str]] | None:
    diff, created = _task_diff(agent)
    if not diff.strip():
        return None
    f = diff_facts(task, diff)
    f["scratch_files"] = [x for x in f["scratch_files"] if x in created and x not in f["named"]]
    flags = diff_flags(f)
    return f, flags, [x for x in flags if x in ACT_ON]


def at_done(agent, task: str, trip) -> str:
    """Called when the worker says it is done and its checks pass: the code-only diff tripwires (`diff_flags`,
    scored offline in docs/tripwires.md) on what this task changed. Returns the one-time note, or "" (switch off,
    plan mode, a middle plan step, nothing to act on, shadow mode, an error: fail open). Every check is logged in
    the timeline; the done after a note is logged again (`status: "after"`) to see what the note changed."""
    m = mode()
    if m == "off" or getattr(agent, "plan", False):
        return ""
    if agent.step is not None and agent.work_plan is not None and agent.step < len(agent.work_plan.steps):
        return ""   # step-by-step: check once, after the last step (as the reviewer does)
    rec = {"tool": "tripwire", "check": "diff", "mode": m}
    try:
        if getattr(agent, "_diff_checked", None) == agent._t0:
            if getattr(agent, "_diff_after", None) != agent._t0:
                agent._diff_after = agent._t0
                got = _check(agent, task)
                agent.timeline.append({**rec, "at": round(time.monotonic() - agent._t0, 1), "status": "after",
                                       "flags": got[1] if got else []})
            return ""
        got = _check(agent, task)
        if got is None:
            return ""
        f, flags, act = got
        agent._diff_checked = agent._t0
        wd = getattr(agent, "_watchdog", None)
        steps = wd.steps if (wd is not None and wd.t0 == agent._t0) else []
        agent.timeline.append({**rec, "at": round(time.monotonic() - agent._t0, 1),
                               "status": "tripped" if act else "passed", "flags": flags, "files": len(f["files"]),
                               "worker_red_green": red_green(steps)})
        if not act or m == "shadow":
            agent._diff_after = agent._t0   # no note went out: nothing to compare
            return ""
        trip("tripwire_diff")
        agent.ui.info(f"(code checks of the diff: {', '.join(act)}; asking the worker to look)")
        return diff_note(f, act)
    except Exception as e:  # noqa: BLE001 - fail open: a broken check never blocks a finished run
        agent.timeline.append({**rec, "status": "error", "err": str(e)[:120]})
        return ""
