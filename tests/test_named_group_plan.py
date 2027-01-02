"""bench/ladder/named-group.py: every request has a valid answer, the old page is the one before the change, and the rule ends as written."""
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
was = os.getcwd()
os.chdir(ROOT)
P = runpy.run_path(str(ROOT / "bench/ladder/named-group.py"))
os.chdir(was)


@pytest.mark.parametrize("task", [*P["NAMED"], *P["SEARCH"]])
def test_every_request_has_a_valid_answer(task):
    file, _, answers = P["ASKS"][task]
    d = {k: v[0] if isinstance(v, tuple) else v for k, v in answers[0].items() if k != "where" or v}
    assert P["spec"].problem(d, P["FILES"][file]) == "" and P["OLD"]["right"](d, answers, P["FILES"][file])
    assert d["chart"] == ("compare" if task in P["NAMED"] else "why")


def test_the_old_page(monkeypatch):
    monkeypatch.chdir(ROOT)
    before, now = P["page"]("before"), P["page"]("now")
    assert "don't name a suspect" in before and "line 3" not in before and "line 3" in now and now.startswith(before[:900])
    assert "low on A" not in P["undo"]("erg/tool.py", (ROOT / "src/mentat/erg/tool.py").read_text())


def play(wrong=()):
    rows = []
    while isinstance(got := P["step"](rows), tuple):
        arm, task, seed = got
        assert (arm, task, seed) not in {(r["arm"], r["task"], r["seed"]) for r in rows}
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": (arm, task) not in wrong and (arm, task, seed) not in wrong, "tries": [{"text": "{}", "error": ""}]})
    return got


def test_the_rule():
    yes, no = "Named groups: Yes", "Named groups: No"
    shaky, named, chats = ([("now", "why-low", 42 + i) for i in range(3)], [("now", t) for t in P["NAMED"]], [("now", t) for t in P["CHATS"]])
    both = lambda some: [*some, *(("before", *k[1:]) for k in some)]
    assert play().startswith(yes) and play(shaky[:2]).startswith(yes) and play(shaky).startswith(no)
    assert play(named[:1]).startswith(no) and play(both(named[:1])).startswith(yes) and play(both(named[:2])).startswith(no)  # fewer than before, as good as before, too few
    assert play(chats[:1]).startswith(no) and play(both(chats[:1])).startswith(yes) and play(both(chats[:2])).startswith(no)
    again = lambda n: [("now", "spread", 42), *(("now", "spread", 44 + i) for i in range(n))]
    assert play(again(0)).startswith(yes) and play(again(2)).startswith(yes) and play(again(3)).startswith(no) and play([("now", "why")]).startswith(no)
    assert play(both([("now", "spread"), ("now", "median")])).startswith(yes)  # the old page missed them too


def test_the_chats_have_answers(tmp_path, duckdb):
    P["ready"](tmp_path / "chats")


def test_the_runner_takes_it():
    plan = ROOT / "bench/ladder/named-group.py"
    assert runpy.run_path(str(ROOT / "bench/selfhost/ladder.py"))["lacks"](plan) == ""


def test_why_with_a_group_points_to_compare():
    said = P["spec"].problem({"chart": "why", "y": "thickness_nm", "group": "tool"}, P["FILES"]["lots.csv"])
    assert 'take "compare"' in said and "compare" not in P["spec"].problem({"chart": "why", "y": "thickness_nm", "x": "tool"}, P["FILES"]["lots.csv"])
