"""bench/ladder/window.py: when its rule is settled, and what it counts in a run's records."""
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/window.py")))


def ran(arm, **odd):
    return {"pass": True, "replies": 40, "drops": 5 if arm == "both" else 8, "lost_s": 80 if arm == "both" else 100, "cut": 0,
            "wall_s": 600, "marker": False, **odd}


@pytest.mark.parametrize("odd, runs, says", [
    ({}, 16, "On. 8 pairs"),
    ({("both", "pr342", 42): {"pass": False}}, 16, "On."),
    ({("both", t, 42): {"pass": False} for t in ("pr342", "pr109")}, 14, "Off: two solved"),
    ({("both", t, 42): {"pass": False} for t in ("pr257", "pr261")}, 4, "Off: two solved"),
    ({("both", "pr257", 42): {"pass": False}}, 17, "On."),
    ({("both", "pr257", s): {"pass": False} for s in (42, 43, 44)}, 18, "Off: pr257 is lost"),
    ({("both", "pr257", 42): {"cut": 4}}, 2, "Off: too many cut"),
    ({("both", "pr257", 42): {"marker": True}}, 2, "Off: the note"),
    ({("both", t, 42): {"lost_s": 95} for t in PLAN.TASKS}, 16, "Off: it saves too little"),
    ({("both", t, 42): {"drops": 7} for t in PLAN.TASKS}, 16, "Off: it saves too little"),
])
def test_the_rule(odd, runs, says):
    rows = []
    while not isinstance(nxt := PLAN.step(rows), str):
        rows.append({"arm": nxt[0], "task": nxt[1], "seed": nxt[2], **ran(nxt[0], **odd.get(nxt, {}))})
    assert (len(rows), nxt[:len(says)]) == (runs, says)


def test_what_it_counts():
    worker = {"role": "worker", "context": 26624, "prompt_chars": [9000, 12000, 8000, 9000, 4000], "compactions": [3, 9],
              "done_reasons": ["stop", "length", "stop", "stop", "stop"], "prompt_eval_ms": [9000, 500, 8000, 500, 2000],
              "eval_ms": [1000, 60000, 1000, 1000, 1000]}
    got = PLAN.look([worker, {"role": "conductor"}], "-    old = '[400 chars trimmed]'\n")
    assert got == {"replies": 4, "drops": 2, "lost_s": 80.0, "cut": 1, "window": 26624, "marker": False}
    assert PLAN.look([], "+    new = '[400 chars trimmed]'\n")["marker"]
