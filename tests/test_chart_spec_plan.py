"""bench/ladder/chart-spec.py: its rule, its checker, and what counts as a right description."""
import json
import runpy
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/chart-spec.py"))
LOTS = P["FILES"]["lots.csv"]


def one(answer):
    """A description that this answer accepts."""
    return {"ask": "Which one?"} if answer == "ask" else {k: v[0] if isinstance(v, tuple) else v for k, v in answer.items() if k != "where" or v}


@pytest.mark.parametrize("task", P["ASKS"])
def test_every_request_has_a_valid_answer(task):
    file, _, answers = P["ASKS"][task]
    for a in answers:
        d = one(a)
        assert P["problem"](d, P["FILES"][file]) == "" and P["right"](d, answers, P["FILES"][file])
        assert not P["right"]({"chart": "histogram", "y": "temp_c"}, answers, LOTS)


def test_an_error_says_how_to_fix_it():
    def said(**d):
        return P["problem"](d, LOTS)
    assert "Did you mean thickness_nm?" in said(chart="compare", y="thicknes_nm", group="tool")
    assert said(chart="compare", y="temp_c") == '"compare" needs "group", a column name.'
    assert "It is one of: compare" in said(chart="boxplot", y="temp_c") and "has to be a number, tool is a category" in said(chart="histogram", y="tool")
    assert "There are: ETCH01, ETCH02" in said(chart="histogram", y="temp_c", where=[["tool", "=", "ETCH2"]])
    assert '"scatter" has no "stat"' in said(chart="scatter", x="temp_c", y="temp_c", stat="mean") and "takes a list" in said(chart="histogram", y="temp_c", where=[["tool", "in", "A"]])
    assert "takes one name" in said(chart="compare", y="temp_c", group=["batch", "part"]) and "yield_sort_pct, yield_final_pct" in said(chart="histogram", y="yield_pct")
    assert "Write it like 2026-01-31" in said(chart="histogram", y="temp_c", where=[["started", ">=", "december 1"]]) and "To count rows" in said(chart="bar", x="tool", y="lot")
    assert "every filter has to hold" in said(chart="histogram", y="temp_c", where=[["tool", "=", "ETCH02"], ["tool", "=", "ETCH03"]])
    assert P["problem"](None, LOTS) and P["problem"]({"ask": ""}, LOTS)


@pytest.mark.parametrize(("task", "where"), [("without", [["tool", "in", ["ETCH01", "ETCH02", "ETCH03"]]]), ("failed", [["result", "!=", "pass"]]), ("since", [["started", ">", "2026-11-30"]]),
                                             ("bin-map", [["wafer", "=", 3], ["lot", "=", "L2041"]])])
def test_the_same_rows_said_differently(task, where):
    file, _, answers = P["ASKS"][task]
    d = one(answers[0]) | {"where": where}
    assert P["problem"](d, P["FILES"][file]) == "" and P["right"](d, answers, P["FILES"][file]) and not P["right"](d | {"where": []}, answers, P["FILES"][file])


def test_one_message_then_one_more_try():
    good = json.dumps(one(P["ASKS"]["spread"][2][0]))
    heard = []

    def model(*texts):
        left = list(texts)
        return lambda said: heard.append(said[-1]["content"]) or left.pop(0)
    first, second = P["talk"](model(f"```json\n{good}\n```"), "spread"), P["talk"](model('{"chart": "histogram", "y": "yield"}', good), "spread")
    assert first["pass"] and first["first"] and second["pass"] and not second["first"] and "no column" in heard[-1]
    silent = P["talk"](model('{"chart": "histogram", "y": "yield_sort_pct"}'), "spread")
    assert silent["silent"] and not silent["pass"] and not P["talk"](model("no", "no"), "spread")["silent"]


def test_the_rule():
    def rows(good, bad=0, silent=0):
        keys = [(t, s) for s in (42, 43) for t in P["ASKS"]]
        return [{"task": t, "seed": s, "pass": i < good, "first": i < good, "silent": i >= good + bad, "tries": [], "wall_s": 9} for i, (t, s) in enumerate(keys[:good + bad + silent])]
    step = P["step"]
    assert step([]) == ("page", "why-low", 42) and step(rows(20))[2] == 43 and len(step(rows(3, 4))) == 3 and len(step(rows(3, 0, 2))) == 3
    assert step(rows(38, 0, 2)).startswith("Chart descriptions: Yes, 38 of 40 right") and step(rows(36, 4)).startswith("Chart descriptions: Yes")
    twice = [r | {"task": "spread"} for r in rows(0, 0, 2)]
    assert step(twice).startswith("Chart descriptions: No") and not P["talk"](lambda said: '{"ask": "Which?"}', "spread")["silent"]
    assert step(rows(3, 5)).startswith("Chart descriptions: No") and step(rows(3, 0, 3)).startswith("Chart descriptions: No")


def test_the_whole_plan_runs_through_the_ladder(tmp_path, monkeypatch):
    from mentat import engine, llm
    ladder = runpy.run_path(str(Path(__file__).parent.parent / "bench/selfhost/ladder.py"))
    replies = {request: json.dumps(one(answers[0])) for _, request, answers in P["ASKS"].values()}
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setenv("MENTAT_SEED", "0")
    monkeypatch.setattr(engine, "start", lambda: "")
    monkeypatch.setattr(llm, "body", lambda model, messages, ctx: messages)
    monkeypatch.setattr(llm, "chat", lambda messages, limit: {"message": {"content": replies[messages[-1]["content"].split("Request: ")[1]]}})
    verdict = ladder["climb"](SimpleNamespace(**P), tmp_path, P["run"], [], time.time() + 60, "")
    assert verdict.startswith("Chart descriptions: Yes, 40 of 40 right, 40 at the first try")
