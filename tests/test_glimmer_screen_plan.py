"""bench/ladder/glimmer-screen.py: when its rule stops."""
import runpy
from pathlib import Path
from types import SimpleNamespace

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/glimmer-screen.py")))


def play(*passed):
    """The runs it asks for until it has a verdict, when only these tasks pass."""
    rows = []
    while not isinstance(step := PLAN.step(rows), str):
        ok = step[1] in passed or f"{step[1]}-{step[2]}" in passed
        rows.append({"task": step[1], "seed": step[2], "pass": ok, "category": "pass" if ok else "timeout", "wall_s": 1800, "tok_s": 18.4})
    assert len(step) <= 400  # public_result.py cuts there
    return [r["task"] for r in rows], step


def test_it_is_dropped_when_it_fails_the_easy_task_twice():
    tasks, said = play("pr143", "pr146")
    assert tasks == ["pr204", "pr204"] and said.startswith("Drop") and "18 tokens/s" in said
    assert play("pr204-43", "pr143", "pr146")[0] == ["pr204", "pr204", "pr143", "pr146"]


def test_it_stops_at_two_wins_or_once_two_are_out_of_reach():
    assert play("pr204", "pr143", "pr210")[0] == ["pr204", "pr143", "pr146", "pr210"]
    assert play("pr204", "pr143", "pr210")[1].startswith("Go on")
    tasks, said = play("pr204")
    assert tasks == ["pr204", *PLAN.NEW[:6]] and said.startswith("Drop")
    tasks, said = play("pr204", "pr143")
    assert tasks == ["pr204", *PLAN.NEW] and said.startswith("Drop")
    assert play("pr204", "pr143", "pr342")[1].startswith("Go on")


def test_its_longest_verdict_fits_and_its_script_is_whole():
    play("pr204-43", "pr143")
    compile(PLAN.ASKS, "asks", "exec")
