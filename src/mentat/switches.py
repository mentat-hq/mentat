"""Experimental harness switches. All off by default; each is measured on the selfhost bench before it is
turned on (docs/self-hosting-benchmark.md, "Harness switches"). Turn one on with MENTAT_<NAME>=1 (workers the
orchestrator starts inherit it) or bench/selfhost/run.py --switch NAME. None of them depends on the model.

  TRIPWIRES      every 15 tool calls with no saved edit, the reviewer model answers yes/no "circling?"; code acts (#296);
                 when done, code-only diff checks (debug left, asserts removed, named file untouched) send one note
  REPOMAP        deterministic BM25 + import-graph repo map merged into pre-Turn-1 localisation (#432, repomap.py)
  (Graduated to default ON: SLIM_TOOLS — trims worker tool schemas to core coding tools, loading SSH and
   gpu_status only when named (#483); MENTAT_SLIM_TOOLS=0 opts out.)
"""

from __future__ import annotations

import os
import re

# Every experiment ends: name -> the last day for its deciding test, "YYYY-MM-DD" (UTC), at most two weeks after it is added.
# Past that day scripts/ci_guards.py and the tests fail until the switch is on for good or deleted.
ENDS: dict[str, str] = {"TRIPWIRES": "2027-01-06", "REPOMAP": "2027-01-06", "NEW_TEST": "2027-01-06"}
NAMES = list(ENDS)
DEFAULT_ON = ["SLIM_TOOLS", "SWA_TRIM", "EDITTX_RUFF", "ERROR_REWIND"]  # graduated: MENTAT_<NAME>=0 (run.py --switch NO_<NAME>) turns one off for an A/B
NOTE = "(Automatic note from mentat, not the person.) "
_TESTISH = re.compile(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*\.test\.\w+$|[^/]*\.spec\.\w+$)")   # test files


def on(name: str) -> bool:
    return os.environ.get(f"MENTAT_{name}", "").strip().lower() in ("1", "on", "true", "yes")


# ---------------------------------------------------------------- fire counts (#366)

def count_start(trace):
    """The trace's guard function, after counting the switches that act once, before the first turn."""
    trip = trace.guard
    if trace.switches.get("SLIM_TOOLS"):
        trip("slim_tools")
    return trip


# ---------------------------------------------------------------- 11. slim worker tool schemas (#483)

CORE_WORKER_TOOLS = frozenset({
    "list_files", "read_file", "outline", "search", "find_symbol",
    "replace_in_file", "replace_lines", "write_file", "append_file",
    "run_command", "ask_user", "submit_plan", "checklist",
})
_GPU_HINT = re.compile(r"\b(gpu|vram|ollama|llama\.cpp|nvidia-smi|gpu_status|rental|vast)\b", re.I)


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
