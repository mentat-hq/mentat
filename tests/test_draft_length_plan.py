"""bench/ladder/draft-length.py: a failed task gets two more tries, and only three failures end the test."""
import runpy
from pathlib import Path

PLAN = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/draft-length.py"))


def play(fails, part="a"):
    rows = []
    while not isinstance(step := PLAN["step"](rows, part), str):
        rows.append({"arm": step[0], "task": step[1], "seed": step[2], "pass": step[1:] not in fails})
    return step, len(rows)


def test_kept_when_each_task_passes_once():
    assert play(set()) == ("Kept, part a: 3 of 3 tasks pass with 6, 3 on the first try, 3 runs", 3)
    said, runs = play({("pr206", 42), ("pr206", 43)})
    assert said.startswith("Kept") and "2 on the first try" in said and runs == 5


def test_three_failures_stop_at_once():
    said, runs = play({("pr326", s) for s in (42, 43, 44)}, "b")
    assert said.startswith("Not yet: pr326") and runs == 4  # pr201, then three tries


def test_the_parts_cover_the_six_solid_tasks():
    assert sorted(sum(PLAN["PARTS"].values(), ())) == ["pr201", "pr204", "pr206", "pr261", "pr264", "pr326"]
