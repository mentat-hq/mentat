"""The data score: how an answer is read, and its plan."""
import runpy
import sys
from math import pi
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
right = runpy.run_path(str(ROOT / "bench/data_jobs.py"))["right"]


def plan(name, monkeypatch, out):
    monkeypatch.setattr(sys, "argv", ["ladder.py", "--out", out])
    return runpy.run_path(str(ROOT / f"bench/ladder/{name}.py"))


@pytest.mark.parametrize(("text", "want", "ok"), [
    ("ETCH02 is lowest.\n\n**ANSWER: ETCH02, 90.83**", ["ETCH02", [90.8345, 4]], True),
    ("ANSWER: etch02, 90.83 nm", ["ETCH02", [90.8345, 4]], True),
    ("ANSWER: ETCH02, 90.9", ["ETCH02", [90.8345, 4]], False),
    ("ANSWER: ETCH01, 90.83", ["ETCH02", [90.8345, 4]], False),
    ("ANSWER: ETCH02", ["ETCH02", [90.8345, 4]], False),
    ("ANSWER: 1, 2\nno wait\nANSWER: 0.8063, 0.75", [[0.80633, 4], [0.75132, 2]], True),
    ("ANSWER: -4.20%", [[-4.2, 3]], True),
    ("ANSWER: tool = ETCH02, average = 90.83", ["ETCH02", [90.8345, 4]], True),
    ("ANSWER: LCL (3-sigma) = 85.21, UCL: 98.10", [[85.2113, 4], [98.1, 4]], True),
    ("ANSWER: yes, 1", ["yes", [0.0, 0]], False),
    ("the answer is none", ["none"], False),
    ("ANSWER: none", ["none"], True),
    ("", ["none"], False),
])
def test_an_answer_is_read_from_its_last_line(text, want, ok):
    assert right(text, want) is ok


def test_the_data_plan_asks_20_jobs_once(monkeypatch):
    for seed, missed in ((42, ""), (7, ". Missed: x x")):
        p = plan("score-data", monkeypatch, f"results/gh-data-{seed}")
        rows = []
        while isinstance(ask := p["step"](rows), tuple):
            rows.append({"task": ask[1], "solved": len(rows) > 1, "job": "x"})
        assert ask == f"data, files, seed {seed}: 18 of 20{missed}" and len({r["task"] for r in rows}) == 20


def test_the_control_limits_use_exact_constants():
    """1.128 and 2.326, as in old tables, moved a limit by one in its fourth digit: 15 of 20 instead of 17 (Jan 1 2027)."""
    text = (ROOT / "bench/script_jobs.py").read_text()
    assert f"/ {2 / pi ** 0.5:.5f}\n" in text and "/ 2.32593 / 5" in text  # the mean range of 2 and of 5 normal readings
