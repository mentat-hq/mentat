"""bench/ladder/draft-crash.py: which run comes next, and what a crash counts as."""
import runpy
from pathlib import Path

import pytest

PLAN = runpy.run_path(str(Path(__file__).resolve().parent.parent / "bench" / "ladder" / "draft-crash.py"))
step, scored = PLAN["step"], PLAN["scored"]


def rows(*runs):
    return [{"arm": a, "task": t, "seed": s, "pass": end == "pass", "crashed": end == "crash"} for a, t, s, end in runs]


@pytest.mark.parametrize(("runs", "then"), [
    ((), ("six", "pr204", 42)),
    ((("six", "pr204", 42, "pass"),), ("six", "pr206", 42)),
    ((("six", "pr204", 42, "fail"),), ("six", "pr204", 43)),
    ((("six", "pr204", 42, "crash"),), ("three", "pr204", 42)),
    ((("six", "pr204", 42, "crash"), ("three", "pr204", 42, "pass")), "Drop 6"),
    ((("six", "pr204", 42, "crash"), ("three", "pr204", 42, "fail")), "Drop 6"),
    ((("six", "pr204", 42, "crash"), ("three", "pr204", 42, "crash")), "No verdict"),
    (tuple(("six", "pr204", s, "fail") for s in (42, 43, 44)), "Not yet"),
    (tuple(("six", t, 42, "pass") for t in ("pr204", "pr206", "pr264")), "Keep 6"),
])
def test_step(runs, then):
    got = step(rows(*runs))
    assert got.startswith(then) if isinstance(then, str) else got == then


def test_a_crash_counts_and_the_speed_never_voids_a_pair():
    row = {"end": "error without a single timed reply", "pass": False, "tok_s": 50.0}
    died = scored(dict(row), "error talking to llama.cpp: the engine closed the stream before the reply finished")
    assert (died["end"], died["crashed"], died["died"], died["speed"]) == ("done", True, row["end"], 50.0) and "tok_s" not in died
    assert scored({**row, "end": "done", "pass": True}, "All tests pass.")["crashed"] is False


def test_the_setting_reaches_the_preset(monkeypatch):
    from mentat import engine
    monkeypatch.setattr(engine, "files", lambda name: {"model": "m.gguf"})
    PLAN["check"]()
