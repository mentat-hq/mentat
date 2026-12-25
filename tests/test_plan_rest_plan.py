"""bench/ladder/plan-rest.py: when it stops, and what it then says."""
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent


def _verdict(monkeypatch, rest_fails=(), applied=(), rest_s=80):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.chdir(ROOT)
    plan = SimpleNamespace(**runpy.run_path(str(ROOT / "bench/ladder/plan-rest.py")))
    rows = []
    while not isinstance(step := plan.step(rows), str):
        arm, task, seed = step
        rest = arm == "rest"
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": not (rest and (task, seed) in rest_fails),
                     "wall_s": rest_s if rest else 100, "applied": int(rest and task in applied)})
    return step, len(rows)


def test_verdicts(monkeypatch):
    three = ("pr206", "pr204", "pr49")
    assert _verdict(monkeypatch, applied=three) == ("Keep: applied in 3 tasks, 300 s before and 240 s after", 6)
    assert _verdict(monkeypatch, applied=three, rest_s=120)[0].startswith("Drop: applied in 3")
    assert _verdict(monkeypatch, applied=("pr206",)) == ("Drop: applied in 1 tasks, 100 s before and 80 s after", 10)
    assert _verdict(monkeypatch, applied=three, rest_fails=[("pr204", 42)])[1] == 8  # lost once: again on seed 43
    assert _verdict(monkeypatch, applied=three, rest_fails=[("pr204", 42), ("pr204", 43)]) == ("Drop: pr204 lost on both seeds", 6)
