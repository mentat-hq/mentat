"""Experimental harness switches. All off by default; each is measured on the selfhost bench before it is
turned on (docs/self-hosting-benchmark.md, "Harness switches"). Turn one on with MENTAT_<NAME>=1 (workers the
orchestrator starts inherit it) or bench/selfhost/run.py --switch NAME. None of them depends on the model.

  READ_LEDGER    a re-read of an unchanged file returns "unchanged since step N" and a 3-line summary (#160)
  TEST_FIRST     the task asks once for a check that fails now (set_check); edits are never refused, and "done" is
                 sent back once if that check still fails
  STRATEGY_SWAP  when stuck, one concrete different approach from a short list instead of "try something else"
  POKA_YOKE      an edit that would break a file's syntax is refused unsaved; a missing path gets the closest one
  TRAILS         notes left by earlier attempts at the same task ("searched X: nothing") go to the next worker
  POSITION_FIX   every 8 steps, a 2-line note from the harness: what the task and plan say, what is done so far
  INTENT         worker briefs state goal, done-when and limits (commander's intent), not just the request
  CHECKLISTS     a tiny fixed checklist before the first edit and before saying done
  TRIPWIRES      every 15 tool calls with no saved edit, the reviewer model answers yes/no "circling?"; code acts (#296);
                 when done, code-only diff checks (debug left, asserts removed, named file untouched) send one note
  FOCUSED_DONE   after an edit, code runs the changed files' tests: pass + progress = "finish now"; the done-gate
                 deselects failures that fail the same way on base and aren't the task's tests (#430, focused.py)
  REPOMAP        deterministic BM25 + import-graph repo map merged into pre-Turn-1 localisation (#432, repomap.py)
  APPROACH       worker states its approach before the first shell action; checked against the request's method and version
  MEANS          the conductor names what the person means in one line, shown first and given to the worker (meaning.py)
  CHOOSE         merge, push, delete or format with more than one target here: the person picks before work starts
  (Graduated to default ON: SLIM_TOOLS — trims worker tool schemas to core coding tools, loading SSH and
   gpu_status only when named (#483); MENTAT_SLIM_TOOLS=0 opts out.)
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

NAMES = ["READ_LEDGER", "TEST_FIRST", "STRATEGY_SWAP", "POKA_YOKE", "TRAILS", "POSITION_FIX", "INTENT", "CHECKLISTS",
         "TRIPWIRES", "FOCUSED_DONE", "REPOMAP", "APPROACH", "NEW_TEST",
         "MEANS", "CHOOSE"]
DEFAULT_ON = ["SLIM_TOOLS", "SWA_TRIM", "EDITTX_RUFF", "ERROR_REWIND"]  # graduated: MENTAT_<NAME>=0 (run.py --switch NO_<NAME>) turns one off for an A/B
NOTE = "(Automatic note from mentat, not the person.) "


def on(name: str) -> bool:
    return os.environ.get(f"MENTAT_{name}", "").strip().lower() in ("1", "on", "true", "yes")


# ---------------------------------------------------------------- fire counts (#366)

_EDITS = ("replace_in_file", "replace_lines", "write_file", "append_file")
FIRED = [  # (trace guard name, the tools it answers, how that answer starts)
    ("poka_yoke", _EDITS, "NOT WRITTEN: this edit would break "),
    ("test_first_set", ("set_check",), "OK: check set;"),
    ("test_first_not_set", ("set_check",), "NOT SET: "),
    ("test_first_waived", ("set_check",), "OK: no check for this task."),
    ("approach_ask", ("run_command",), "NOT RUN: state your approach "),
    ("approach_set", ("submit_plan",), "approach accepted."),
    ("approach_reject", ("submit_plan",), "NOT ACCEPTED: The request "),
]


def fired(tool: str, result: str) -> str:
    """The trace guard name when `result` is a switch's own answer to `tool`, else ''. Counting only: a switch
    that never spoke in a run can't be judged by that run's pass or fail."""
    return next((n for n, tools, head in FIRED if tool in tools and (result or "").startswith(head)), "")


def count(tool: str, result: str, trip) -> str:
    """`result` unchanged, after counting the switch that gave it, if one did."""
    if name := fired(tool, result):
        trip(name)
    return result


def count_start(trace, task: str):
    """The trace's guard function, after counting the switches that act once, before the first turn."""
    trip = trace.guard
    if trace.switches.get("INTENT") and INTENT_HEAD in task:
        trip("intent")
    if trace.switches.get("MEANS") and "What the person means (" in task:
        trip("means")
    if trace.switches.get("SLIM_TOOLS"):
        trip("slim_tools")
    return trip


# ---------------------------------------------------------------- 3. read ledger

def _summary(path: str, text: str) -> str:
    try:
        from . import outline
        syms, _ = outline.symbols(path, text)
        names = [s.name for s in syms][:10]
    except Exception:
        names = []
    first = next((ln.strip()[:100] for ln in text.splitlines() if ln.strip()), "")
    return (f"{len(text.splitlines())} lines. " + (f"Defines: {', '.join(names)}." if names else f"Starts: {first}"))


class ReadLedger:
    """Remembers what was read, by content hash. A re-read of the same, unchanged range gets a pointer back
    instead of the text. Asking again right away gets the text: the earlier copy may have been trimmed."""

    def __init__(self) -> None:
        self.seen: dict[str, dict] = {}   # path -> {hash, step, ranges: [(a, b)], summary}
        self.pointed: set[str] = set()    # paths that just got a pointer: the next identical read goes through

    @staticmethod
    def _hash(p: Path) -> str:
        try:
            return hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            return ""

    @staticmethod
    def _range(args: dict) -> tuple[int, int]:
        try:
            a = int(args.get("start") or 1)
            b = int(args["end"]) if args.get("end") is not None else 10**9
        except (TypeError, ValueError):
            return 1, 10**9
        return a, b

    def check(self, p: Path, args: dict) -> str:
        key = str(args.get("path") or "")
        rec = self.seen.get(key)
        if not rec or not rec["hash"] or self._hash(p) != rec["hash"]:
            return ""
        a, b = self._range(args)
        if not any(x <= a and b <= y for x, y in rec["ranges"]):
            return ""
        if key in self.pointed:
            self.pointed.discard(key)
            return ""
        self.pointed.add(key)
        span = "" if b >= 10**9 and a == 1 else f" (lines {a}-{b})"
        return (f"UNCHANGED since step {rec['step']}: {key}{span} is exactly as you read it then; the text is above.\n"
                f"{rec['summary']}\nUse what you read: make the edit or move on. If that text is no longer in "
                "your context, call read_file again with the same arguments and you'll get it.")

    def record(self, p: Path, args: dict, result: str, step: int) -> None:
        key = str(args.get("path") or "")
        self.pointed.discard(key)
        if not result or result.startswith(("error", "NOT ", "UNCHANGED")):
            return
        h = self._hash(p)
        rec = self.seen.get(key)
        if not rec or rec["hash"] != h:
            try:
                text = p.read_text(errors="replace")
            except OSError:
                return
            rec = self.seen[key] = {"hash": h, "step": step, "ranges": [], "summary": _summary(key, text)}
        rec["ranges"].append(self._range(args))
        rec["step"] = step


# ---------------------------------------------------------------- 4. test first

SET_CHECK_TOOL = {"type": "function", "function": {
    "name": "set_check",
    "description": "Before you change code: name a command that FAILS now and will pass once the task is done "
                   "(usually a test you just wrote, e.g. `uv run pytest -q tests/test_x.py -k name`). mentat runs "
                   "it now and again when you say you are done. If nothing can be tested (a label, a colour, docs), "
                   "call it with none set to the reason, or skip it.",
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string", "description": "the check command, run in the project folder"},
        "none": {"type": "string", "description": "why this task can't have a failing check"}}, "required": []}}}

_TESTISH = re.compile(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*\.test\.\w+$|[^/]*\.spec\.\w+$)")


TEST_FIRST_ASK = ("\n\n(Note from mentat: before you change code, write or pick one test that fails now because the "
                  "request isn't met yet, and give mentat the shell command that runs it, e.g. "
                  "set_check(command=\"uv run pytest -q tests/test_x.py -k name\"). It is run again when you say you "
                  "are done. If the request is already met in the code, or nothing can be tested, skip this.)")


def mid_step(agent) -> bool:
    """A worker doing one step of an accepted plan, not the last: the request isn't meant to be finished yet."""
    plan = getattr(agent, "preset_plan", None)
    return plan is not None and agent.step is not None and agent.step < len(plan.steps)


class TestFirst:
    """The light form (#366). The Dec 18 form refused code edits until a check was set: 1 of 10 tasks passed, with
    about half again as many tool calls. Now it asks once, up front, and checks the named test once at done."""

    def __init__(self) -> None:
        self.command = ""
        self.final_tries = self.refused = 0
        self.passed_at = -1   # len(ws.undo) when the check last passed: not run again until another edit
        self.started = time.time()   # made at the start of each run

    def _timeout(self) -> int:
        """At most 300 s, and never past the run's deadline."""
        try:
            left = float(os.environ.get("MENTAT_DEADLINE") or 0) - time.time()
        except ValueError:
            left = 0
        return max(10, min(300, int(left) - 20)) if left > 0 else 300

    def set(self, args: dict, run) -> str:
        none = str(args.get("none") or "").strip()
        cmd = str(args.get("command") or "").strip()
        if not cmd and none:
            return "OK: no check for this task. Go ahead."
        if not cmd:
            return "error: [fix-arg] set_check needs command (a check that fails now) or none (the reason)."
        if self.refused >= 2:
            return "OK: go on without a check. Finish the request."
        out = run(cmd, timeout=self._timeout())
        self.refused += 1
        if out.startswith("exit code 0"):
            return (f"NOT SET: `{cmd}` passes already, so it can't show the task is done. If you haven't changed the code "
                    "yet, name a check that fails now; if you have, carry on.")
        if not out.startswith("FAILED"):
            return f"NOT SET: `{cmd}` didn't run: {out[:300]}"
        if re.match(r"FAILED \(exit code 12[67]\)", out) or ("pytest" in cmd and re.match(r"FAILED \(exit code [45]\)", out)):
            return (f"NOT SET: `{cmd}` found nothing to run (no such command, file or test), so its failure shows "
                    f"nothing. Write the test first, then call set_check again.\n{out[-600:]}")
        self.command, self.refused, self.passed_at = cmd, 0, -1
        return ("OK: check set; it fails now as expected. Now change the code. You are done when the whole request is "
                f"met and this passes; don't weaken the test.\n{out[-1200:]}")

    def final(self, run, edits: int = 0) -> str:
        """Before the final answer: '' if done, else a note to send back (once at most, and not when
        the run's time is nearly up)."""
        from .checks import deadline_low
        if not self.command or self.final_tries >= 1 or self.passed_at == edits or deadline_low(self.started):
            return ""
        out = run(self.command, timeout=self._timeout())
        if out.startswith("exit code 0"):
            self.passed_at = edits
            return ""
        self.final_tries += 1
        return (NOTE + f"Your check `{self.command}` still fails, so the task isn't done. Fix the code until it "
                f"passes:\n{out[-1500:]}")


# ---------------------------------------------------------------- 5. strategy swap

STRATEGIES = {
    "search": ["Stop searching text. Call outline(path) on the file most likely to hold it (or find_symbol(name) "
               "if you have that tool), then read_file only that range.",
               "Search for one short, distinctive word from the request (a label, a setting name, an error text) "
               "with glob set to the file type, instead of a long pattern."],
    "read": ["You already have this file's text. Name the exact lines to change and make the edit now with "
             "replace_lines (first_line copied from what you read).",
             "Work on the smallest file first: change it, run its check, then come back to the rest."],
    "edit": ["Your edit doesn't match the file. read_file just the lines you want to change (start/end at most 30 "
             "apart), then use replace_lines with first_line copied exactly.",
             "Make the smallest change that could work, run the check, and read its error before the next edit."],
    "command": ["The command keeps giving the same result. Read the error line by line, change the code it "
                "points at, and only then run it again.",
                "Run a narrower check (one test with -k NAME, or one file) to get a clearer error."],
    "other": ["Step back: write in two lines what you know and what is missing, then take a different first step.",
              "Do the smallest piece of the task you can finish now, check it, then continue from there."],
}
_KIND = {"search": "search", "list_files": "search", "find_symbol": "search", "read_file": "read", "outline": "read",
         "replace_in_file": "edit", "replace_lines": "edit", "write_file": "edit", "append_file": "edit",
         "run_command": "command"}


class StrategySwap:
    def __init__(self) -> None:
        self.used: dict[str, int] = {}

    def next(self, tool: str) -> str:
        kind = _KIND.get(tool.strip("`"), "other")
        i = self.used.get(kind, 0)
        self.used[kind] = i + 1
        pool = STRATEGIES[kind] + STRATEGIES["other"]
        return pool[i % len(pool)]

    def note(self, what: str) -> str:
        return (NOTE + f"You have repeated {what} with the same result. Don't repeat it again. Do this instead: "
                + self.next(what))


# ---------------------------------------------------------------- 6. mistake-proofing

def breaks_syntax(p: Path, old: str | None, new: str, note) -> str:
    """'' or a refusal: the file parsed before (or is new) and this edit would make it fail. `note` is
    Workspace._syntax_note. JS goes through node --check when node is installed."""
    bad = note(p, new)
    if not bad and p.suffix in (".js", ".mjs", ".cjs") and shutil.which("node"):
        bad = _node_check(new, p.suffix)
    if not bad or (old is not None and (note(p, old) or (p.suffix in (".js", ".mjs", ".cjs") and shutil.which("node")
                                                         and _node_check(old, p.suffix)))):
        return ""  # fine, or it was already broken before this edit (don't block repairs)
    return (f"NOT WRITTEN: this edit would break {p.name}:{bad.replace('warning:', '').rstrip()}\nNothing was saved. "
            "Fix the edit (indentation, brackets, quotes, a missing line) and send it again.")


def _node_check(text: str, suffix: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False) as f:
        f.write(text)
    try:
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return ""
        err = [ln for ln in (r.stderr or "").splitlines() if "Error" in ln]
        line = re.search(r":(\d+)\n", r.stderr or "")
        return f" JS SyntaxError{(' on line ' + line.group(1)) if line else ''}: {err[0] if err else 'invalid'}"
    except (OSError, subprocess.TimeoutExpired):
        return ""
    finally:
        os.unlink(f.name)


def closest_paths(root: Path, missing: str, n: int = 3) -> list[str]:
    try:
        files = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return []
    name = Path(missing).name
    by_name = [f for f in files if Path(f).name == name]
    return by_name[:n] or difflib.get_close_matches(missing, files, n=n, cutoff=0.6)


_MISSING = re.compile(r"(?:No such file or directory|can't open file|cannot access|not found)[^\n]*?"
                      r"['\"`]?([\w./-]+\.\w+)['\"`]?|['\"`]?([\w./-]+\.\w+)['\"`]?: No such file")


def missing_path_hint(root: Path, output: str, trip=lambda name: None) -> str:
    for m in _MISSING.finditer(output or ""):
        path = m.group(1) or m.group(2)
        if path and not (root / path).exists():
            near = closest_paths(root, path)
            if near:
                trip("poka_yoke_path")
                return f"\n(mentat: {path} doesn't exist. Did you mean {' or '.join(near)}?)"
    return ""


# ---------------------------------------------------------------- 7. trail markers

def _trail_file(root: Path) -> Path | None:
    try:
        d = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=root, capture_output=True, text=True,
                           timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ((root / d) if d and not Path(d).is_absolute() else Path(d)) / "mentat-trails.jsonl" if d else None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_.-]{4,}", (text or "").lower())}


class Trails:
    """Notes about where earlier attempts at the same task went: what a search didn't find, which edit failed,
    which check still failed. Kept in .git (not the work tree) for a day, shown to the next worker or retry."""

    KEEP_S = 86400

    def __init__(self, root: Path, task: str) -> None:
        self.file = _trail_file(root)
        self.task = task[:600]

    def _load(self) -> list[dict]:
        if not self.file or not self.file.is_file():
            return []
        out = []
        for ln in self.file.read_text(errors="replace").splitlines():
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                pass
        return [e for e in out if time.time() - e.get("at", 0) < self.KEEP_S]

    def leave(self, note: str) -> None:
        if not self.file:
            return
        try:
            with self.file.open("a") as f:
                f.write(json.dumps({"at": time.time(), "task": self.task, "note": note[:200]}) + "\n")
        except OSError:
            pass

    def for_task(self, limit: int = 10) -> str:
        mine = _words(self.task)
        notes = []
        for e in self._load():
            theirs = _words(e.get("task", ""))
            if mine and len(mine & theirs) / max(1, len(mine | theirs)) >= 0.35 and e["note"] not in notes:
                notes.append(e["note"])
        if not notes:
            return ""
        return ("\n\n(Trail from earlier attempts at this task, from mentat: follow it instead of starting over.)\n"
                + "\n".join(f"- {n}" for n in notes[-limit:]))

    def observe(self, name: str, args: dict, result: str) -> None:
        first = (result or "").split("\n", 1)[0][:120]
        if name == "search" and (result or "").strip() == "(no matches)":
            self.leave(f"search `{args.get('pattern')}` in {args.get('path') or 'the project'}: no matches")
        elif name in ("replace_in_file", "replace_lines") and first.startswith(("error", "NOT ")):
            self.leave(f"edit to {args.get('path')} failed: {first}")
        elif name == "read_file" and first.startswith("error"):
            self.leave(f"read {args.get('path')}: {first}")


# ---------------------------------------------------------------- 8. position fixes

POSITION_EVERY = 8


def position_fix(step: int, task: str, plan_text: str, actions: list[dict], recent: list[str]) -> str:
    edited = sorted({a.get("what", "") for a in actions if a.get("kind") == "edit" and a.get("status") == "ok"})
    checks = [a for a in actions if a.get("kind") == "command"]
    last = (f"last command {'failed' if checks[-1].get('status') != 'ok' else 'passed'}" if checks else "no command run")
    reads = sum(1 for n in recent if n in ("read_file", "outline", "search", "list_files", "find_symbol"))
    edits = sum(1 for n in recent if _KIND.get(n) == "edit")
    goal = re.sub(r"\s+", " ", task).strip()[:160]
    return (NOTE + f"Position fix at step {step}. Goal: {goal}" + (f" Plan: {plan_text[:160]}" if plan_text else "")
            + f"\nDone so far: edited {', '.join(edited) or 'nothing'}; {last}; last {len(recent)} steps were "
            f"{reads} look-ups and {edits} edits. If that's drifting from the goal, correct course now; else carry on.")


# ---------------------------------------------------------------- 9. commander's intent

INTENT_HEAD = "Goal (the person's words):\n"


def intent_brief(request: str) -> str:
    return (INTENT_HEAD + request.strip() + "\n\nDone when: the goal is met in the code and the "
            "project's checks pass.\nLimits: change only what the goal needs; no commits, merges or pushes on main; "
            "don't ask the person unless you're blocked.\nIf a plan step doesn't fit the code, act on the goal, not "
            "the step.")


def intent_request(text: str) -> str:
    """The person's words out of intent_brief(); any other text comes back unchanged. Plan checks compare the
    worker's plan with the request, and must not count the brief's own lines as things the person asked for."""
    if not text.startswith(INTENT_HEAD):
        return text
    return text[len(INTENT_HEAD):].split("\n\nDone when: the goal is met", 1)[0].strip()


# ---------------------------------------------------------------- 10. phase checklists

BEFORE_EDIT = ("NOT WRITTEN yet: pre-edit checklist (once per task). 1) You read the exact lines you are changing. "
               "2) Exact strings from the request are copied character for character. 3) You know which check you "
               "will run after. If all three hold, send the same edit again.")
BEFORE_DONE = (NOTE + "Before you say done (once per task): 1) run `git status` and delete scratch files you created; "
               "2) run the check and see it pass; 3) every exact string from the request is in your change. If all "
               "three hold, give your final answer again.")


# ---------------------------------------------------------------- 11. slim worker tool schemas (#483)

CORE_WORKER_TOOLS = frozenset({
    "list_files", "read_file", "outline", "search", "find_symbol",
    "replace_in_file", "replace_lines", "write_file", "append_file",
    "run_command", "ask_user", "submit_plan", "checklist", "set_check",
})
_GPU_HINT = re.compile(r"\b(gpu|vram|ollama|nvidia-smi|gpu_status|rental|vast)\b", re.I)


def slim_tools_enabled() -> bool:
    """Default ON after slim-solo-1 confirmation (+12.5pp overall, 0 regressions, -10s median wall).
    Set MENTAT_SLIM_TOOLS=0 to opt out for A/B testing."""
    return os.environ.get("MENTAT_SLIM_TOOLS", "").strip().lower() not in ("0", "off", "false", "no")


def slim_for(agent) -> bool:
    """Does this agent get the trimmed tool list? Workers only; a direct chat keeps every tool."""
    return bool(getattr(agent, "role_note", "")) and slim_tools_enabled()


def filter_worker_tools(tools: list[dict], task: str = "", ssh_named: bool = False) -> list[dict]:
    """Keep only core coding tools for workers (plus SSH/GPU if the task names them) unless MENTAT_SLIM_TOOLS=0."""
    if not slim_tools_enabled():
        return tools
    keep = set(CORE_WORKER_TOOLS)
    if ssh_named:
        keep |= {"remote_read", "remote_exec", "remote_write", "remote_job_start", "remote_job_status"}
    if _GPU_HINT.search(task or ""):
        keep.add("gpu_status")
    return [t for t in tools if (t.get("function") or {}).get("name") in keep]
