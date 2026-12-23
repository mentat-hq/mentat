"""Experimental harness switches. All off by default; each is measured on the selfhost bench before it is
turned on (docs/self-hosting-benchmark.md, "Harness switches"). Turn one on with MENTAT_<NAME>=1 (workers the
orchestrator starts inherit it) or bench/selfhost/run.py --switch NAME. None of them depends on the model.

  TRAILS         notes left by earlier attempts at the same task ("searched X: nothing") go to the next worker
  INTENT         worker briefs state goal, done-when and limits (commander's intent), not just the request
  TRIPWIRES      every 15 tool calls with no saved edit, the reviewer model answers yes/no "circling?"; code acts (#296);
                 when done, code-only diff checks (debug left, asserts removed, named file untouched) send one note
  FOCUSED_DONE   after an edit, code runs the changed files' tests: pass + progress = "finish now"; the done-gate
                 deselects failures that fail the same way on base and aren't the task's tests (#430, focused.py)
  REPOMAP        deterministic BM25 + import-graph repo map merged into pre-Turn-1 localisation (#432, repomap.py)
  (Graduated to default ON: SLIM_TOOLS — trims worker tool schemas to core coding tools, loading SSH and
   gpu_status only when named (#483); MENTAT_SLIM_TOOLS=0 opts out.)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

NAMES = ["TRAILS", "INTENT", "TRIPWIRES", "FOCUSED_DONE", "REPOMAP", "NEW_TEST"]
DEFAULT_ON = ["SLIM_TOOLS", "SWA_TRIM", "EDITTX_RUFF", "ERROR_REWIND"]  # graduated: MENTAT_<NAME>=0 (run.py --switch NO_<NAME>) turns one off for an A/B
NOTE = "(Automatic note from mentat, not the person.) "
_TESTISH = re.compile(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*\.test\.\w+$|[^/]*\.spec\.\w+$)")   # test files


def on(name: str) -> bool:
    return os.environ.get(f"MENTAT_{name}", "").strip().lower() in ("1", "on", "true", "yes")


# ---------------------------------------------------------------- fire counts (#366)

def count_start(trace, task: str):
    """The trace's guard function, after counting the switches that act once, before the first turn."""
    trip = trace.guard
    if trace.switches.get("INTENT") and INTENT_HEAD in task:
        trip("intent")
    if trace.switches.get("SLIM_TOOLS"):
        trip("slim_tools")
    return trip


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


# ---------------------------------------------------------------- 11. slim worker tool schemas (#483)

CORE_WORKER_TOOLS = frozenset({
    "list_files", "read_file", "outline", "search", "find_symbol",
    "replace_in_file", "replace_lines", "write_file", "append_file",
    "run_command", "ask_user", "submit_plan", "checklist",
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
