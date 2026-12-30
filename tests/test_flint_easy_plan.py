"""bench/ladder/flint-easy.py: the bar, and that it stops only when nothing left could change the verdict."""
import runpy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent


def play(monkeypatch, flint, qwen):
    """flint, qwen: (task, seed) -> seconds of a pass, or None for a fail."""
    monkeypatch.chdir(ROOT)
    plan = SimpleNamespace(**runpy.run_path("bench/ladder/flint-easy.py"))
    rows = []
    while not isinstance(step := plan.step(rows), str):
        arm, task, seed = step
        took = (flint if arm == "flint" else qwen)(task, seed)
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": took is not None, "wall_s": took or 1800, "category": "x", "gb": 15.2})
    assert len({(r["arm"], r["task"], r["seed"]) for r in rows}) == len(rows) <= 24
    return len(rows), step


def test_thirty_percent_faster_and_as_many_solved_passes(monkeypatch):
    n, said = play(monkeypatch, lambda *_: 420, lambda *_: 600)
    assert said.startswith("Flint 1.1 is a candidate") and n > 12
    assert play(monkeypatch, lambda *_: 430, lambda *_: 600)[1].startswith("Drop")


def test_one_task_fewer_drops_it_however_fast(monkeypatch):
    _, said = play(monkeypatch, lambda t, s: None if (t, s) == ("pr206", 43) else 60, lambda *_: 600)
    assert said.startswith("Drop") and "failed pr206-43" in said and len(said) <= 400


def test_a_clear_loser_stops_early(monkeypatch):
    n, said = play(monkeypatch, lambda *_: None, lambda *_: 300)
    assert n <= 13 and said.startswith("Drop")


def test_nothing_solved_is_no_candidate(monkeypatch):
    assert play(monkeypatch, lambda *_: None, lambda *_: None)[1].startswith("Drop")
