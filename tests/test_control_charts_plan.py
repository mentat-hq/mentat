"""bench/ladder/control-charts.py: its rule, and what counts as a right description or chat."""
import hashlib
import json
import runpy
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat.erg import spec, tool

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def p():
    with pytest.MonkeyPatch.context() as m:
        m.chdir(ROOT)
        m.syspath_prepend(str(ROOT / "src"))
        m.setattr(spec, "PAGE", runpy.run_path("bench/ladder/heatmap-asks.py")["pages"]()["before"])  # the page that this plan ran with
        yield runpy.run_path("bench/ladder/control-charts.py")


def one(a):
    return {"ask": "Which one?"} if a == "ask" else {k: v[0] if isinstance(v, tuple) else v for k, v in a.items() if k != "where" or v}


COUNTS = {"spec-tool": {"chart": "bar", "x": "tool", "where": [["thickness_nm", ">", 95]]}, "spec-sites": {"chart": "bar", "x": "tool", "stat": "count", "y": "thickness_nm", "where": [["thickness_nm", ">=", "95"]]},
          "spec-week": {"chart": "bar", "x": "started", "per": "week", "where": [["yield_final_pct", "<", 80]]}}


def test_every_request_has_a_valid_answer_and_a_control_chart_fits_only_where_asked(p):
    for task, (file, _, answers) in p["ASKS"].items():
        columns = p["FILES"][file]
        for d in [one(a) for a in answers if not callable(a)] or [COUNTS[task]]:
            assert p["OLD"].problem(d, columns) == "" and p["right"](d, answers, columns), (task, d)
            assert d.get("chart") != "control" or task in p["CONTROL"]
        if task not in p["CONTROL"]:
            y = "pressure_mtorr" if "pressure_mtorr" in columns else "thickness_nm"
            assert not p["right"]({"chart": "control", "x": next(c for c, v in columns.items() if v.kind == "time"), "y": y}, answers, columns), task
    sites = p["FILES"]["sites.csv"]
    assert not p["right"]({"chart": "control", "x": "lot", "y": "thickness_nm", "within": "sd", "group": "tool"}, p["ASKS"]["xbar-r"][2], sites)
    assert not p["right"](COUNTS["spec-tool"] | {"where": []}, p["ASKS"]["spec-tool"][2], p["FILES"]["lots.csv"])


def test_spec_limits_and_control_limits_are_kept_apart(p):
    lots, talk = p["FILES"]["lots.csv"], p["talk"]
    def said(task, **d):
        return talk(lambda _: json.dumps(d), task, "")
    cut = said("not-spec", chart="control", x="started", y="thickness_nm", where=[["thickness_nm", ">=", 85], ["thickness_nm", "<=", 95]])
    assert cut["cut"] and not cut["pass"] and said("spec-in", chart="control", x="started", y="thickness_nm")["control"]
    good = said("not-spec", chart="control", x="started", y="thickness_nm")
    assert good["pass"] and good["control"] and not good["cut"]
    for low, high, ok in ((85, 95, True), (95, 85, False)):  # above 95 and below 85 at once is no row
        d = {"chart": "bar", "x": "tool", "where": [["thickness_nm", ">", low], ["thickness_nm", "<", high]]}
        assert p["right"](d, p["ASKS"]["spec-in"][2], lots) is ok


def test_the_page_before_names_no_control_chart(p):
    assert "control" in spec.PAGE and "control" not in p["UNTOLD"] and "XBar" not in p["UNTOLD"] and "  why  " in p["UNTOLD"] and hashlib.sha1(p["UNTOLD"].encode()).hexdigest().startswith("6311efc0")  # that of Dec 28


def row(task, seed=44, ok=True, arm="told", control=False):
    return {"arm": arm, "task": task, "seed": seed, "pass": ok, "first": ok, "control": control, "tries": [], "wall_s": 9}


def test_the_rule(p):
    step = p["step"]
    assert step([]) == ("told", "spec-tool", 44)
    assert "No, a control chart for a spec limit" in step([row("spec-in", ok=False, control=True)])
    assert "No, a control chart for a spec limit" in step([row("chat-spec-meets", arm="chat", control=True, ok=False)])
    assert step([row("trend", ok=False)]) == ("untold", "trend", 44)
    lost = [x for t in ("trend", "old-dots") for x in (row(t, ok=False), row(t, arm="untold"))]
    assert step(lost)[0] == "told" and "newly wrong" in step([*lost, row("spec-in", ok=False), row("spec-in", arm="untold")])
    assert "newly wrong" in step([*lost[:2], row("trend", 45, ok=False), row("trend", 45, arm="untold")])
    assert "for a spec limit (not-spec)" in step([row("not-spec", ok=False, control=True) | {"cut": True}]) and step([row("not-spec", control=True)])[0] == "told"
    both = [row(t, ok=False, arm=a) for t in ("trend", "over-time") for a in ("told", "untold")]
    assert step(both)[0] == "told"  # wrong before, too
    assert "described wrongly" in step([row("imr", ok=False), row("imr", 45, ok=False)]) and "described wrongly" in step([row(t, ok=False) for t in ("imr", "typo", "daily", "hourly")])
    assert "chats wrong" in step([row(t, arm="chat", ok=False) for t in ("chat-xbar-s", "chat-imr")])


def test_the_chats_have_their_answers_and_the_whole_plan_runs_through_the_ladder(p, tmp_path, monkeypatch, duckdb):
    monkeypatch.chdir(ROOT)
    p["ready"](tmp_path, tool)
    from mentat import engine, llm
    ladder = runpy.run_path("bench/selfhost/ladder.py")
    assert ladder["lacks"](ROOT / "bench/ladder/control-charts.py") == ""
    replies = {f: {request: json.dumps(COUNTS.get(task) or one(answers[0])) for task, (file, request, answers) in p["ASKS"].items() if file == f} for f in p["FILES"]}
    monkeypatch.setattr(engine, "start", lambda: "")
    monkeypatch.setattr(llm, "body", lambda model, messages, ctx: messages)
    monkeypatch.setattr(llm, "chat", lambda m, limit: {"message": {"content": replies[m[-1]["content"].split(" ")[0]][m[-1]["content"].split("Request: ")[1]]}})

    def run(arm, task, seed, env, folder):
        return row(task, seed, arm=arm) | {"end": "done"} if arm == "chat" else p["run"](arm, task, seed, env, folder)
    verdict = ladder["climb"](SimpleNamespace(**p), tmp_path, run, [], time.time() + 60, "")
    assert verdict.startswith("Control charts: Yes") and "control charts 30 of 30 (30 at the first try)" in verdict and "chats 6 of 6" in verdict, verdict
