"""bench/ladder/cpu-tasks.py: when its rule is settled, and how it counts the cores a container may use."""
import runpy
from pathlib import Path

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/cpu-tasks.py"))


def _rows(*got, s=300):
    return [{"pass": g == "pass", "how": "timeout" if g == "late" else "done", "wall_s": s} for g in got]


def test_it_stops_as_soon_as_the_answer_is_clear():
    step = P["step"]
    assert step([], 20) == ("cpu", "dots-amber", 42)
    assert step(_rows("pass", "pass"), 20).startswith("Works: 2 of 2")
    assert step(_rows("late", "late"), 20)[1] == "retry-tooltip"
    assert step(_rows("late", "pass", "late"), 20).startswith("Doesn't work: 1 of 3 passed, 2 out of time")
    assert step(_rows("late", "late", "wrong"), 10).startswith("Undecided")  # slow on a small machine says nothing about a big one
    assert step(_rows("pass", "wrong", s=1800), 20).startswith("Doesn't work")  # an hour
    assert step(_rows(*["wrong"] * 4), 10)[1] == "test-env-file"
    assert step(_rows(*["wrong"] * 5), 10).startswith("Doesn't work")  # not a matter of speed


def test_a_containers_limit_counts_hyperthreads(tmp_path):
    for n in range(40):
        d = tmp_path / f"cpu{n}/topology"
        d.mkdir(parents=True)
        (d / "thread_siblings_list").write_text(f"{n % 20},{n % 20 + 20}\n")
    limit = tmp_path / "cpu.max"
    assert P["cores"](tmp_path, limit, range(40)) == (20, 20)
    limit.write_text("max 100000\n")
    assert P["cores"](tmp_path, limit, range(10)) == (20, 10)
    limit.write_text("1600000 100000\n")
    assert P["cores"](tmp_path, limit, range(40)) == (20, 8)
