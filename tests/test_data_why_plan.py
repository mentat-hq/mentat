"""bench/ladder/data-why.py: its rule, and what counts as the search's answer in a reply."""
import runpy
from pathlib import Path

import pytest

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/data-why.py"))
P3 = "hardness_n runs 6.4 lower with press P3 than with the others around the same time (p < 0.01*)."


@pytest.mark.parametrize("text, bad, right, used", [
    (f"{P3}\n\nLook at P3.", "P3", True, True), (P3, "P2", False, True), (P3, "", False, True),
    (f"{P['NOTHING']} The strongest was press P2.", "", True, True), (P["NOTHING"], "P2", False, True), ("P3 is the bad one.", "P3", False, True), ("P3 is the bad one.", "P3", False, False),
    (f"{P3}\n\nD1 is worth a look too.", "P3", False, True), (f"{P['NOTHING']}\n\n- P2 runs 7 below every other press.", "", False, True)])
def test_grade(text, bad, right, used):
    row = P["grade"]("done", text, bad, used)
    assert (row["pass"], row["used"]) == (right, used) and P["grade"]("gave up", text, bad) == {"end": "done", "pass": False, "used": True, "why": "gave up"}


@pytest.mark.parametrize("rows, says", [([1, 0, 1, 0], "Fail, 2 of 4"), ([1, 1, 0, 1, 1, 1, 1], "Pass, 6 of 7"), ([1] * 7, "Pass, 7 of 7")])
def test_step(rows, says):
    done = [{"pass": bool(x), "seed": s, "true": "P1", "why": ""} for x, s in zip(rows, P["SEEDS"], strict=False)]
    assert [P["step"](done[:i]) for i in range(len(done))] == [("tool", "tablets", s) for s in P["SEEDS"][:len(done)]]
    assert P["step"](done).startswith(says)


def test_a_reply_to_read_is_no_miss():
    rows = [{"pass": False, "seed": s, "true": "P1", "why": P["UNCLEAR"]} for s in P["SEEDS"]]
    assert P["step"](rows[:6]) == ("tool", "tablets", P["SEEDS"][6]) and P["step"](rows).startswith("Open, 0 of 7")
