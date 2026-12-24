"""bench/selfhost/self_fix_pilot.py: the self-fix pilot's rule, and what a second try is told."""
import ast
import json
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "bench/selfhost"))
import self_fix_pilot as pilot  # noqa: E402

BUGS = ["bullets", "deselect", "marker"]
A = "self-bullets"


@pytest.mark.parametrize("bug", BUGS)
def test_each_bug_has_its_own_plan(bug, monkeypatch):
    monkeypatch.chdir(ROOT)
    path = ROOT / f"bench/ladder/self-fix-{bug}.py"
    plan = runpy.run_path(str(path))
    assert plan["step"]([]) == ("mentat", f"self-{bug}", 1) and callable(plan["check"]) and callable(plan["run"])
    # the launcher reads these two as text, before anything is rented
    says = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(path.read_text()).body if isinstance(n, ast.Assign)}
    assert says["MODEL"] == "qwen3.8:27b-q3" and pilot.TRIES * (pilot.LIMIT + 540) + 1800 <= says["HOURS"] * 3600


@pytest.mark.parametrize("tries, says", [
    ([False], ("mentat", A, 2)), ([False, False], ("mentat", A, 3)),
    ([True], f"{A} fixed on try 1"), ([False, False, True], f"{A} fixed on try 3"),
    ([False, False, False], f"{A} not fixed (wrong_fix wrong_fix wrong_fix)"),
])
def test_a_bug_gets_three_tries_and_stops_at_its_first_fix(tries, says):
    assert pilot.step(A, [{"pass": ok, "category": "wrong_fix"} for ok in tries]) == says


@pytest.mark.parametrize("result, log, says", [
    ({"end": "timeout", "changed": []}, "", ["ran out of time after 15 minutes", "changed no file"]),
    ({"end": "done", "changed": ["a.js"]}, "FAILED tests/test_self_bullets.py::test_x - assert", ["changed a.js", "still there"]),
    ({"end": "done", "changed": ["a.js"]}, "FAILED tests/test_y.py::test_z - boom", ["tests/test_y.py::test_z."]),
])
def test_the_note_says_how_the_last_try_ended_and_nothing_of_the_hidden_test(tmp_path, result, log, says):
    old = tmp_path / f"001-mentat-{A}-1"
    (old / A).mkdir(parents=True)
    (old / A / "check.log").write_text(log)
    (old / "summary.json").write_text(json.dumps({"results": [{"task_ok": False, **result}]}))
    got = pilot.note(tmp_path / f"004-mentat-{A}-2", "mentat", A, 2)
    assert all(x in got for x in says) and "test_self" not in got and len(got.splitlines()) <= 3
    assert pilot.note(tmp_path / f"001-mentat-{A}-1", "mentat", A, 1) == ""
