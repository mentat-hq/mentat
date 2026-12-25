"""bench/ladder/self-fix-check.py: its rule, and what a second try is told."""
import ast
import json
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
PLAN = ROOT / "bench/ladder/self-fix-check.py"
A = "self-marker"
CARD = Path("/root/mentat")   # main's checkout on a rented card


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["ladder.py", "--out", "/x/gh-self-check-marker-vast-4060ti"])
    got = runpy.run_path(str(PLAN))
    got["step"].__globals__["ROOT"] = CARD   # wherever this checkout is
    return got


def test_the_hours_hold_both_tries():
    says = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(PLAN.read_text()).body  # the launcher reads it as text
            if isinstance(n, ast.Assign) and n.targets[0].__class__ is ast.Name and n.targets[0].id in ("MODEL", "HOURS")}
    assert says["MODEL"] == "qwen3.8:27b-q3" and 2 * (1800 + 540) + 1800 <= says["HOURS"] * 3600


@pytest.mark.parametrize("tries, says", [
    ([], ("mentat", A, 1)), ([False], ("mentat", A, 2)), ([True], "marker fixed on try 1"), ([False, True], "marker fixed on try 2"),
    ([False, False], "marker not fixed (wrong_fix wrong_fix)")])
def test_a_bug_gets_two_tries_and_stops_at_its_first_fix(plan, tries, says):
    assert plan["step"]([{"pass": ok, "category": "wrong_fix"} for ok in tries], "marker") == says


def told(plan, tmp_path, result, log="", diff="", events=()):
    old = tmp_path / f"001-mentat-{A}-1" / A
    old.mkdir(parents=True)
    (old / "check.log").write_text(log)
    (old / "diff.patch").write_text(diff)
    (old / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    (old.parent / "summary.json").write_text(json.dumps({"results": [{"task_ok": False, **result}]}))
    assert plan["note"](old.parent, "mentat", A, 1) == ""
    return plan["note"](tmp_path / f"002-mentat-{A}-2", "mentat", A, 2)


def test_a_late_try_passes_on_its_thoughts_when_it_changed_nothing(plan, tmp_path):
    got = told(plan, tmp_path, {"end": "timeout", "changed": []}, events=[{"type": "think", "text": "x" * 2000}, {"type": "think", "text": "use a buffer"}])
    assert "ran out of time after 30 minutes" in got and "changed no file" in got and got.endswith("use a buffer") and len(got) < 2000


def test_its_own_test_is_not_called_a_test_of_the_project(plan, tmp_path):
    log = "FAILED tests/test_mine.py::test_new - x\nFAILED tests/test_y.py::test_z - boom\nFAILED tests/test_self_marker.py::test_x - assert"
    got = told(plan, tmp_path, {"end": "done", "changed": ["a.py", "tests/test_mine.py"]}, log, "diff --git a/a.py b/a.py\n+fix")
    assert "tests/test_y.py::test_z." in got and "test_mine.py::" not in got and "test_self" not in got and got.endswith("+fix")


def test_a_long_first_file_does_not_push_the_others_out_of_the_note(plan, tmp_path):
    diff = "".join(f"diff --git a/{f} b/{f}\n+{f} starts\n" + "+x\n" * n for f, n in (("src/agent.py", 3000), ("tests/test_m.py", 3000), ("src/marker.py", 5)))
    got = told(plan, tmp_path, {"end": "done", "changed": ["src/agent.py"]}, diff=diff)
    at = [got.index(f"+{f} starts") for f in ("src/agent.py", "src/marker.py", "tests/test_m.py")]
    assert at == sorted(at) and got.count("(cut)") == 2 and len(got) < 3500


def test_a_try_that_looked_outside_its_copy_is_seen_and_passes_nothing_on(plan, tmp_path):
    seen = {"type": "tool_start", "name": "run_command", "detail": f"cat {CARD}/src/mentat/focused.py"}
    assert told(plan, tmp_path, {"end": "timeout", "changed": []}, events=[seen]) == ""
    log = tmp_path / "e"
    home = CARD.parent
    for text, outside in (("cd /tmp/mentat-bench-1/self-marker && ls", False), ("git diff HEAD~1 -- src/mentat", False), ("ls ~/.cache/uv", False),
                          (f"ls {home}/.local/bin", False), ("awk '$1 ~ /x/' a.py", False), ("cat .git/objects/info/alternates", True),
                          ("cat ~/mentat/src/mentat/focused.py", True), ("cat $HOME/mentat/a.py", True), (f"cd {home} && grep -rn x mentat/src", True),
                          (f"cat {home}/results/r/001/check.log", True)):
        log.write_text(json.dumps({"type": "tool_start", "detail": text}))
        assert plan["looked_outside"](log) is outside, text
    for text, outside in ((f"{CARD}/src/mentat/focused.py:246: old.issuperset(", True), (f"warning: VIRTUAL_ENV={CARD}/.venv does not match", False)):
        log.write_text(json.dumps({"type": "tool_output", "text": text}))
        assert plan["looked_outside"](log) is outside, text
