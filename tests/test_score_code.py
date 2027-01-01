"""The code score's plan: its cards, and what the public log gets to see."""
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "selfhost"))
import full_score


def plan(name, monkeypatch, out):
    monkeypatch.setattr(sys, "argv", ["ladder.py", "--out", out])
    return runpy.run_path(str(ROOT / f"bench/ladder/{name}.py"))


def test_five_cards_run_each_sealed_task_once_and_tell_only_a_count(monkeypatch):
    seen = []
    for card in "abcde":
        p = plan("score-code", monkeypatch, f"results/gh-code-{card}-42")
        rows = []
        while isinstance(ask := p["step"](rows), tuple):
            rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "solved": len(rows) < 3, "wall_s": 60})
            seen.append(ask[1])
        assert ask == f"code, card {card}, seed 42: 3 of {len(rows)}"
    assert len(seen) == len(set(seen)) == 30 and {len(x) for x in seen} == {3}
    with pytest.raises(ValueError, match="end in a card"):
        full_score.sealed("m", 1, "gh-code")["check"]()


def test_a_sealed_row_says_nothing_of_its_result_to_the_public_log(monkeypatch):
    sys.path.insert(0, str(ROOT / "bench" / "remote"))
    import public_result
    told = []
    for solved in (True, False):
        monkeypatch.setattr(full_score, "plan", lambda *_, s=solved: {"check": None, "step": None, "run": lambda *a: {"end": "done" if s else "timeout", "pass": s, "category": "ok" if s else "fail", "group": "pass", "marks": {}, "wall_s": 9 if s else 1800}})
        share = full_score.sealed("m", 1, "gh-code-a-42")
        row = share["run"]("result-hidden", "t05", 42, {}, None)
        assert row["solved"] is solved
        told.append(public_result.told({**row, "arm": "result-hidden", "task": "t05", "seed": 42}))
    assert told[0] == told[1]
