"""bench/ladder/demo-tour.py: the bar for the demo's tour, and that it reads what `mentat demo --test` prints."""
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_demo import FAKE_AGENT, FIXES

from mentat import cli, demo

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/demo-tour.py")))


def rows(passed, failed=0, first_s=120, **more):
    return [{"end": "done", "pass": i < passed, "broke": False, "first_s": first_s, "tok_s": 40.0, "seed": i + 1,
             "first_fixed": 2, "missed": [] if i < passed else ["cart"], **more} for i in range(passed + failed)]


@pytest.mark.parametrize("done, says", [
    (rows(16, 4), "Build it"),
    (rows(15, 5), "Fix"),
    (rows(10, 10), "Fix"),
    (rows(8, 11), "Stop: too few"),
    (rows(20, first_s=200), "Fix"),
    (rows(11, first_s=400), "Stop: too slow"),
    (rows(1, broke=True), "Stop: seed 1 broke"),
    (rows(0, 1, end="timeout"), "Stop: a run never"),
])
def test_the_bar(done, says):
    assert PLAN.step(done).startswith(says)


@pytest.mark.parametrize("done", [[], rows(19), rows(8, 10), rows(10, 9), rows(10, first_s=400)])
def test_it_goes_on_while_the_verdict_is_open(done):
    assert PLAN.step(done) == ("demo", "shop", len(done) + 1)


@pytest.mark.parametrize("fixes, retry, first, last", [(3, None, 3, 3), (2, None, 2, 2), (2, FIXES["Report3Carts"], 2, 3)])
def test_it_reads_the_real_output(monkeypatch, capsys, fixes, retry, first, last):
    monkeypatch.setattr(demo, "AGENT", [sys.executable, "-c", FAKE_AGENT, json.dumps(list(FIXES.values())[:fixes]), json.dumps(retry)])
    code = cli.main(["demo", "--test"])
    row = PLAN.read(capsys.readouterr().out, code)
    assert (row["end"], row["first_fixed"], row["fixed"], row["pass"], row["broke"]) == ("done", first, last, last == 3, False)
    assert len(row["missed"]) == 3 - last


def test_a_stopped_first_try_and_a_broken_test():
    start = "mentat works on a fresh copy of the demo, alone, for up to 10 minutes a message.\n"
    text = start + "first try: stopped at the 10 minute limit, 10.0 minutes\n1 of 3 fixed, 10.0 minutes\n"
    assert PLAN.read(text, 1)["first_s"] == 600
    assert PLAN.read(start + "first try: the model\nfailed, 2.0 minutes\n0 of 3 fixed, 2.0 minutes\n", 1)["first_s"] == 600
    assert PLAN.read(start + "first try: 2 of 3 fixed, broke the shop's tests, 1.0 minutes. One retry.\n3 of 3 fixed, 2.0 minutes\n", 0)["broke"]
    assert PLAN.read(start + "first try: mentat did not start. , 0.0 minutes\n", 2)["end"].startswith("no score")
