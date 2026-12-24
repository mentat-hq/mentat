"""bench/ladder/self-fix.py: the self-fix pilot's rule, and what a second try is told."""
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/self-fix.py")))
A, B, C = PLAN.BUGS


def rows(*tries):
    return [{"task": bug, "pass": ok, "category": "wrong_fix"} for bug, ok in tries]


@pytest.mark.parametrize("done, says", [
    ([(A, True), (B, True)], "Go: 2 of 3"),
    ([(A, False), (B, True), (C, False), (A, False), (A, True)], "Go: 2 of 3"),
    ([(A, False), (B, False), (C, True), (A, False), (A, False), (B, False), (B, False)], "Stop: 1 of 3"),
    ([(A, False), (B, False), (C, False), (A, False), (A, False), (B, False), (B, False)], "Stop: 0 of 3"),
])
def test_the_rule(done, says):
    assert PLAN.step(rows(*done)).startswith(says)


@pytest.mark.parametrize("done, goes_on", [
    ([], (A, 1)), ([(A, False)], (B, 1)), ([(A, True), (B, False)], (C, 1)),
    ([(A, True), (B, False), (C, False)], (B, 2)),
    ([(A, False), (B, True), (C, False), (A, False), (A, False)], (C, 2)),
])
def test_every_bug_gets_a_first_try_before_any_gets_a_second(done, goes_on):
    assert PLAN.step(rows(*done)) == ("mentat", *goes_on)


def test_the_longest_way_fits_the_time():
    done = []
    while not isinstance(step := PLAN.step(rows(*done)), str):
        done.append((step[1], False))
    assert len(done) == 7 and (len(done) * (PLAN.LIMIT + 540) + 1800) / 3600 < PLAN.HOURS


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
    got = PLAN.note(tmp_path / f"004-mentat-{A}-2", "mentat", A, 2)
    assert all(x in got for x in says) and "test_self" not in got and len(got.splitlines()) <= 3
    assert PLAN.note(tmp_path / f"001-mentat-{A}-1", "mentat", A, 1) == ""
