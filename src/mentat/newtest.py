"""#650: at done, a diff that adds a public function or class but no test gets one note asking for a test.

M1 wrong_fix runs (pr230, pr255, pr332) wrote no test for the new behaviour and passed the existing suite: the
wrong contract, the wrong module, or a name set on one object and called on another. A test that calls the code the
way the request says catches the last two and makes the first restate the request. The note goes out once per task
and never blocks: the next done passes this gate whatever the worker did.

Switch MENTAT_NEW_TEST: off (default), on, or shadow (log every check in the timeline, never send the note).
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from collections import Counter

from .checks import deadline_low
from .switches import NOTE, _TESTISH

_PUBLIC_DEF = re.compile(r"^( {0,4})(?:async\s+)?(?:def|class)\s+([A-Za-z]\w*)")   # top level or a class's method
_SKIP_DECOR = re.compile(r"^\s*@(?:\w+\.)*(?:property|overload|setter|getter|deleter)\b")
_TEST_LINE = re.compile(r"^\s*(?:(?:async\s+)?def test_\w|assert\b|(?:test|it)\()")


def mode() -> str:
    v = os.environ.get("MENTAT_NEW_TEST", "").strip().lower()
    return "shadow" if v == "shadow" else ("on" if v in ("1", "on", "true", "yes") else "off")


def facts(diff: str) -> tuple[list[str], bool, bool]:
    """(public names the diff adds in non-test .py files, a test file gained a test or assert, other code changed)."""
    added: Counter = Counter()
    removed: Counter = Counter()
    tested = code_changed = False
    path, prev = "", ""
    for ln in diff.splitlines():
        if ln.startswith("+++ b/") or ln.startswith("+++ /dev/null"):
            path, prev = ln[6:].strip(), ""
            continue
        if ln.startswith("--- a/") or ln.startswith("--- /dev/null") or ln[:1] not in ("+", "-"):
            continue
        is_test = bool(_TESTISH.search(path))
        if is_test:
            tested = tested or (ln[0] == "+" and bool(_TEST_LINE.search(ln[1:])))
            continue
        if not path.endswith(".py"):
            continue
        code_changed = code_changed or bool(ln[1:].strip())
        m = _PUBLIC_DEF.match(ln[1:])
        if m and not _SKIP_DECOR.match(prev):
            (added if ln[0] == "+" else removed)[m.group(2)] += 1
        prev = ln[1:]
    # a name moved between files or re-signed in place is added and removed once each: not new
    names = [n for n in added if added[n] > removed[n]]
    return names, tested, code_changed


def shell_test_diff(root, base: str = "HEAD") -> str:
    """Test files changed outside the edit tools (`cat > tests/...` in run_command), as diff text: the undo list only
    sees edit tools, so without this a test written by a command looks like no test."""
    try:
        st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=root, capture_output=True,
                            text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    out = []
    for ln in st.splitlines():
        rel = ln[3:].strip().split(" -> ")[-1]
        if not _TESTISH.search(rel):
            continue
        if ln.startswith("??"):
            try:
                body = (root / rel).read_text(errors="replace")
            except OSError:
                continue
            out.append(f"+++ b/{rel}\n" + "".join(f"+{x}\n" for x in body.splitlines()))
        else:
            out.append(subprocess.run(["git", "diff", base, "--", rel], cwd=root, capture_output=True,
                                      text=True, timeout=30).stdout)
    return "\n".join(out)


def _diff(agent) -> str:
    from .tripwires import _task_diff
    return _task_diff(agent)[0] + "\n" + shell_test_diff(agent.ws.root)


def note(names: list[str]) -> str:
    shown = ", ".join(f"`{n}`" for n in names[:4]) + (" and more" if len(names) > 4 else "")
    return (NOTE + f"Your change adds {shown} but no test. Add one test that fails without your change: call it "
            "through the code the request names, with the exact input and result the request states. If it can't "
            "be tested, say why in one line. This note comes once.")


def at_done(agent, task: str, trip, run_t0: float) -> str:
    """Called when the worker says done and its checks pass. Returns the one-time note or "" (switch off, plan mode,
    a middle plan step, near the deadline, nothing to ask, shadow mode, an error: fail open). Each check is logged in
    the timeline; the done after a note is logged again (`status: "after"`) with whether a test was added."""
    m = mode()
    if m == "off" or getattr(agent, "plan", False):
        return ""
    if agent.step is not None and agent.work_plan is not None and agent.step < len(agent.work_plan.steps):
        return ""
    rec = {"tool": "new_test", "mode": m}
    try:
        at = round(time.monotonic() - agent._t0, 1)
        if getattr(agent, "_newtest_checked", None) == agent._t0:
            if getattr(agent, "_newtest_after", None) != agent._t0:
                agent._newtest_after = agent._t0
                _names, tested, _code = facts(_diff(agent))
                agent.timeline.append({**rec, "at": at, "status": "after", "test_added_after": tested})
            return ""
        if deadline_low(run_t0):
            agent._newtest_checked = agent._newtest_after = agent._t0   # logged once per task
            agent.timeline.append({**rec, "at": at, "status": "skipped_deadline"})
            return ""
        names, tested, code = facts(_diff(agent))
        if not code:
            return ""
        agent._newtest_checked = agent._t0
        due = bool(names) and not tested
        agent.timeline.append({**rec, "at": at, "status": "tripped" if due else "passed", "names": names[:8],
                               "code_changed_no_test": not tested})
        if not due or m == "shadow":
            agent._newtest_after = agent._t0
            return ""
        trip("new_test")
        agent.ui.info(f"(new code without a test: {', '.join(names[:4])}; asking the worker for one)")
        return note(names)
    except Exception as e:  # noqa: BLE001 - fail open: a broken check never blocks a finished run
        agent.timeline.append({**rec, "status": "error", "err": str(e)[:120]})
        return ""
