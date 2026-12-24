"""bench/ladder/draft-length.py: a failed task gets two more tries, and only three failures end the test."""
import runpy
from pathlib import Path

PLAN = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/draft-length.py"))


def play(fails):
    rows = []
    while not isinstance(step := PLAN["step"](rows), str):
        rows.append({"arm": step[0], "task": step[1], "seed": step[2], "pass": step[1:] not in fails})
    return step, len(rows)


def test_kept_when_each_task_passes_once():
    assert play(set()) == ("Kept: all six solid tasks pass with 6, 6 of 6 on the first try, 6 runs", 6)
    said, runs = play({("pr206", 42), ("pr206", 43)})
    assert said.startswith("Kept") and "5 of 6" in said and runs == 8


def test_three_failures_stop_at_once():
    said, runs = play({("pr201", s) for s in (42, 43, 44)})
    assert said.startswith("Not yet: pr201") and runs == 4  # pr204, then three tries
