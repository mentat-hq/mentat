"""bench/ladder/close-thinking.py: which run comes next, when the rule is settled, and what it reads from a run's events."""
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/close-thinking.py")))


def play(off, close):
    """The rows and the verdict when off(n) and close(n) say how the n-th task's runs went."""
    rows = []
    while not isinstance(nxt := PLAN.step(rows), str):
        arm, task, seed = nxt
        rows.append({"arm": arm, "task": task, "seed": seed, **(off if arm == "off" else close)(PLAN.ORDER.index((task, seed)))})
    return rows, nxt


def ran(long=True, good=False, went=()):
    return {"long_at": 300.0 if long else None, "good": good, "went": list(went)}


ACTS = ran(good=True, went=["a tool call"])


@pytest.mark.parametrize("off, close, runs, says", [
    (lambda n: ran(), lambda n: ACTS, 8, "Keep: better in 4"),
    (lambda n: ran(), lambda n: ran(went=["a tool call"]), 4, "Drop"),  # two pairs without a gain: 3 of 4 is out of reach
    (lambda n: ran(good=n == 0), lambda n: ran(went=["text"]), 2, "Drop: better in 0, worse in 1"),
    (lambda n: ran(), lambda n: ran(good=True, went=["text"]), 8, "Drop: better in 4"),  # it stops thinking, but doesn't act
    (lambda n: ran(long=False), lambda n: ACTS, 8, "No verdict, too rare"),
    (lambda n: ran(long=n > 3), lambda n: ACTS, 12, "Keep"),
    (lambda n: ran(), lambda n: ran(good=True), 16, "No verdict, too rare: 0 pairs"),  # a twin that never thought long
])
def test_the_rule(off, close, runs, says):
    rows, verdict = play(off, close)
    assert (len(rows), verdict[:len(says)]) == (runs, says)


def test_it_reads_the_first_long_thought_and_the_edit_after_it(tmp_path):
    def look(*evs):
        (tmp_path / "e.jsonl").write_text("".join(json.dumps(e) + "\n" for e in evs))
        return PLAN.look(tmp_path / "e.jsonl")
    half = {"type": "think", "text": "x" * 13000}
    edit = {"type": "tool_end", "name": "write_file", "status": "ok"}
    call = {"type": "tool_start", "name": "read_file"}
    ended = {"type": "info", "text": "(ended a thought of 24000 characters; then a tool call)"}
    short = {"type": "info", "text": "(ended a thought of 9000 characters; then text)"}
    assert look({"t": 1, **half}, {"t": 2, **call}, {"t": 3, **half}, {"t": 4, **edit}) == {"long_at": None, "good": False, "went": []}
    assert look({"t": 1, **half}, {"t": 9, **half}, {"t": 309, **edit}) == {"long_at": 9, "good": True, "went": []}
    assert not look({"t": 1, **half}, {"t": 9, **half}, {"t": 310, **edit})["good"]
    assert not look({"t": 1, **half}, {"t": 9, **half}, {"t": 20, **edit, "status": "failed"})["good"]
    # the clock starts when the thought was over, not when the call after it was written
    assert look({"t": 5, **half}, {"t": 60, **ended}, {"t": 306, **edit}) == {"long_at": 5, "good": False, "went": ["a tool call"]}
    assert look({"t": 5, **half}, {"t": 60, **short}, {"t": 70, **half}, {"t": 80, **edit}) == {"long_at": None, "good": False, "went": ["text"]}
    assert look({"t": 1, **half}, {"t": 905, **half}, {"t": 950, **edit})["long_at"] is None
    assert PLAN.look(tmp_path / "none") == {"long_at": None, "good": False, "went": []}
