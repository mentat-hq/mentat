"""bench/ladder/second-slot-score.py: when the rule is settled, and which run comes next."""
import runpy
from pathlib import Path

import pytest

PLAN = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/second-slot-score.py"))


@pytest.mark.parametrize("two, one, runs, verdict", [  # which tasks (by place) fail with two slots, and which with one
    ([], [], 11, "Keep: 11 of 11"),
    ([0, 1, 2, 3], [], 8, "Drop: 0 of 4"),
    ([0, 1, 2], [], 17, "Keep: 11 of 14"),
    ([10, 11, 12, 13], [], 18, "Drop: 10 of 14"),
    ([0, 1, 2, 3, 5], [0, 1, 2, 3], 8, "No verdict"),
    ([0, 1, 2, 5], [1], 18, "Keep: 10 of 14"),
])
def test_rule(two, one, runs, verdict):
    rows, tasks = [], PLAN["TASKS"]
    while not isinstance(nxt := PLAN["step"](rows), str):
        arm, task, seed = nxt
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": tasks.index(task) not in (two if arm == "two" else one)})
    assert (len(rows), nxt.startswith(verdict)) == (runs, True), nxt
