"""bench/ladder/chart-spec.py: its rule, its checker, and what counts as a right description."""
import json
import runpy
import subprocess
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


def test_an_error_is_what_mentat_says():
    assert "Did you mean thickness_nm?" in P["problem"]({"chart": "compare", "y": "thicknes_nm", "group": "tool"}, LOTS)
    assert P["problem"](None, LOTS) and P["problem"]({"ask": ""}, LOTS) and P["problem"]({"chart": "wafer", "y": "temp_c"}, LOTS)


@pytest.mark.parametrize(("task", "where"), [("without", [["tool", "in", ["ETCH01", "ETCH02", "ETCH03"]]]), ("failed", [["result", "!=", "pass"]]), ("since", [["started", ">", "2026-11-30"]]),
                                             ("behind", [["started", ">", "2026-11-30"]])])
def test_the_same_rows_said_differently(task, where):
    file, _, answers = P["ASKS"][task]
    d = one(answers[0]) | {"where": where}
    assert P["problem"](d, P["FILES"][file]) == "" and P["right"](d, answers, P["FILES"][file]) and not P["right"](d | {"where": []}, answers, P["FILES"][file])


def test_why_and_compare_are_told_apart():
    def right(task, **d):
        return P["problem"](d, LOTS) == "" and P["right"](d, P["ASKS"][task][2], LOTS)
    assert right("why-bad", chart="why", y="thickness_nm") and not right("why-bad", chart="compare", y="thickness_nm", group="tool")
    assert right("why-low", chart="compare", y="thickness_nm", group="tool", x="started", per="day") and not right("why-low", chart="why", y="thickness_nm")
    assert right("vague", chart="why") and right("vague", ask="Which one?") and not right("vague", chart="why", y="thickness_nm")
    assert not right("why-bad", chart="why", y="thickness_nm", dates="step")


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


def test_a_copy_outside_the_repo_loads(tmp_path):
    root = Path(__file__).parent.parent
    (tmp_path / "ladder-plan.py").write_bytes((root / "bench/ladder/chart-spec.py").read_bytes())  # as bench/remote/vast.py puts it on a card
    code = f"import runpy; print(len(runpy.run_path({str(tmp_path / 'ladder-plan.py')!r})['ASKS']))"
    assert subprocess.run([sys.executable, "-I", "-c", code], cwd=root, capture_output=True, text=True, check=True).stdout == "20\n"


def test_the_rule():
    def rows(good, bad=0, silent=0):
        keys = [(t, s) for s in (42, 43) for t in P["ASKS"]]
        return [{"task": t, "seed": s, "pass": i < good, "first": i < good, "silent": i >= good + bad, "tries": [], "wall_s": 9} for i, (t, s) in enumerate(keys[:good + bad + silent])]
    step = P["step"]
    assert step([]) == ("page", "why-bad", 42) and step(rows(20))[2] == 43 and len(step(rows(3, 4))) == 3 and len(step(rows(3, 0, 2))) == 3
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
