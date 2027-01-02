"""bench/ladder/data-notes.py: its rule, and that "before" really is mentat without the change."""
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def p():
    plan = runpy.run_path(str(ROOT / "bench/ladder/data-notes.py"))
    plan["WANT"].update({s: {t: {} for t in (*plan["JOBS"], *(f"q{i:02}" for i in range(16)))} for s in plan["AGAIN"]})
    return plan


def played(p, right, chart=None):
    """(the verdict, how many runs it took) when `right(arm, task, seed)` says which ones pass."""
    rows = []
    while isinstance(ask := p["step"](rows), tuple):
        assert ask not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "pass": right(*ask), "want": ["P3"], "chart": chart if ask[0] == "now" else None})
    return ask, len(rows)


def test_the_rule(p):
    good = {"chart": "compare", "group": "press"}
    said, runs = played(p, lambda a, t, s: a == "now" or t != "no-gap", good)
    assert said.startswith("Yes: +6 over 24 pairs; chart yes, charts that show the named machine: before 0 of 12, now 12 of 12; seeds 7 and 8: 32 of 32") and runs == 80
    said, runs = played(p, lambda a, t, s: True)
    assert said.startswith("No: +0 over 20 pairs") and runs == 40
    said, runs = played(p, lambda a, t, s: s in p["SEEDS"] and (a == "now" or t != "no-gap"))
    assert said.startswith("No: +6") and "chart no" in said and "0 of 4" in said and runs == 52


def test_before_is_the_code_without_the_change(p):
    for name, now, _ in p["UNDO"]:
        assert (ROOT / "src/mentat" / name).read_text().count(now) == 1
    assert p["first_chart"]('{"type": "done", "text": "", "charts": [{"what": {"chart": "compare"}}, {"what": 1}]}\n') == {"chart": "compare"}
    assert p["first_chart"]('{"type": "done", "text": ""}\n') is None
