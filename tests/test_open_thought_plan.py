"""bench/ladder/open-thought.py: when its rule is settled, and what it counts in a run's events."""
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/open-thought.py")))


def ran(ok=True, rejected=0, gave_up=False):
    return {"pass": ok, "calls": 20, "rejected": rejected, "gave_up": gave_up}


@pytest.mark.parametrize("odd, runs, says", [
    ({}, 8, "Keep: 0 rejected and 100"),
    ({0: ran(rejected=2)}, 8, "Keep: 2 rejected"),
    ({0: ran(rejected=2), 3: ran(rejected=1)}, 5, "Drop: too many. 3 rejected"),
    ({1: ran(ok=False)}, 8, "Keep: 0 rejected and 100 good replies with a call in 5 quick tasks, not passed: pr257"),
    ({1: ran(ok=False, rejected=1)}, 2, "Drop: pr257 failed after"),
    ({5: ran(ok=False, rejected=9), 6: ran(rejected=1), 7: ran(False)}, 8, "Keep"),
    ({6: ran(ok=False, rejected=4, gave_up=True)}, 7, "Drop: pr410 gave up"),
])
def test_the_rule(odd, runs, says):
    rows = []
    while not isinstance(nxt := PLAN.step(rows), str):
        rows.append({"arm": nxt[0], "task": nxt[1], "seed": nxt[2], **odd.get(len(rows), ran())})
    assert (len(rows), nxt[:len(says)]) == (runs, says)


def test_it_counts_replies_and_not_calls(tmp_path):
    f = tmp_path / "e.jsonl"
    think, call = {"type": "think", "text": "x"}, {"type": "tool_start", "name": "read_file"}
    no = {"type": "info", "text": PLAN.REJECTED + "; asking it again)"}
    f.write_text("".join(json.dumps(e) + "\n" for e in (think, call, call, think, no, think, call)))
    assert PLAN.look(f) == {"calls": 2, "rejected": 1, "gave_up": False}
    f.write_text(json.dumps({"type": "error", "text": f"error parsing tool call: {PLAN.GAVE_UP}"}))
    assert PLAN.look(f)["gave_up"] and not PLAN.look(tmp_path / "none")["gave_up"]
