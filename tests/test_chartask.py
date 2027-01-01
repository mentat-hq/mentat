"""A sentence under a chart: what Qwen is sent, and what its reply becomes (src/mentat/chartask.py)."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_chartpage import place  # noqa: F401
from test_longtable import long  # noqa: F401

from mentat import chartask, chartbuild

NOW = {"chart": "compare", "y": "hardness_n", "group": "dryer"}


def told(root, *replies, said="by press", now=NOW, file="tablets.csv", talk=None):
    sent, left = [], list(replies)

    def chat(messages):
        sent.append([dict(m) for m in messages])
        one = left.pop(0)
        return one if isinstance(one, str) else json.dumps(one)
    got = chartask.told(root / file, {"now": now, "talk": talk or [{"text": said}]}, None, lambda: False, chat)
    return got, sent


def test_it_reads_the_chart_on_the_screen_and_gives_back_another(place):  # noqa: F811
    got, sent = told(place, "```json\n" + json.dumps(NOW | {"group": "press"}) + "\n```")
    assert got == {"what": NOW | {"group": "press"}} and len(sent) == 1
    system, user = sent[0]
    assert "one JSON object" in system["content"] and '"split"' in system["content"]
    assert "hardness_n" in user["content"] and json.dumps(NOW) in user["content"] and user["content"].endswith("Request: by press")
    assert "On the screen: nothing yet." in told(place, NOW, now=None)[1][0][1]["content"]


def test_a_mistake_gets_one_more_try(place):  # noqa: F811
    got, sent = told(place, NOW | {"group": "pres"}, NOW | {"group": "press"})
    assert got["what"]["group"] == "press" and "Did you mean press?" in sent[1][-1]["content"]
    got, sent = told(place, "no idea", "still none")
    assert set(got) == {"why"} and len(sent) == 2


@pytest.mark.parametrize("reply,wrong", [({**NOW, "split": "batch"}, "can't be split by"), ({**NOW, "split": "line"}, "no column"), ({**NOW, "unit": "batch"}, "can't be used here"), ({**NOW, "x": "press"}, "is a time here"), ({**NOW, "x": ["press"]}, "press"), ({**NOW, "split": "dryer"}, "two places"),
                                         ({"chart": "control", "x": "test_date", "y": "hardness_n", "group": "dryer", "split": "press"}, "not both"), ({**NOW, "split": "test_date", "by": "fortnight"}, "one of: week, month"), ({**NOW, "split": "press", "by": "week"}, "leave it out"), ([], "one JSON object")])
def test_what_the_builder_cannot_hold_is_told(place, reply, wrong):  # noqa: F811
    assert wrong in told(place, reply, NOW)[1][1][-1]["content"]


def test_a_question_comes_with_the_columns_that_exist(place):  # noqa: F811
    got, _ = told(place, {"ask": " Which\none? ", "columns": ["moisture_pct", "weight", "moisture_pct", 3, "hardness_n"]})
    assert got == {"ask": "Which one?", "columns": ["moisture_pct", "hardness_n"]}
    talk = [{"role": "user", "text": "the other one"}, {"role": "assistant", "text": '{"ask": "Which?"}'}, {"role": "user", "text": "moisture_pct"}]
    sent = told(place, NOW | {"y": "moisture_pct"}, talk=talk)[1][0]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"] and sent[1]["content"].endswith("the other one") and sent[3]["content"] == "moisture_pct"


def test_filters_by_hand_and_long_lists_come_back_whole(place):  # noqa: F811
    days, lots = ["test_date", "within", [["2026-08-03", "2026-08-20"], ["2026-09-01", "2026-09-02"]]], ["batch", "in", [f"B{1000 + i}" for i in range(40)]]
    now = NOW | {"where": [days, lots, ["press", "=", "P2"]]}
    got, sent = told(place, NOW | {"group": "press", "where": [["test_date", "within", "(kept 1)"], ["batch", "in", "(kept 2)"]]}, now=now)
    assert got["what"]["where"] == [days, lots] and "B1030" not in sent[0][1]["content"].split("On the screen")[1] and '["press", "=", "P2"]' in sent[0][1]["content"]
    assert "never" in told(place, NOW | {"where": [["press", "=", "(kept 1)"]]}, NOW, now=now)[1][1][-1]["content"]
    assert "too many filters" in told(place, now=NOW | {"where": [["press", "!=", "P2"]] * 400})[0]["why"]


def test_what_the_builder_cannot_draw_is_said(place):  # noqa: F811
    for reply, why in (({"chart": "why"}, chartask.WHY), ({"chart": "bar", "x": "dryer", "y": "hardness_n", "stat": "max"}, "draws means"),
                       ({"chart": "control", "x": "test_date", "y": "hardness_n", "within": "range"}, "Subgroups")):
        got, sent = told(place, reply)
        assert why in got["why"] and len(sent) == 1
    assert told(place, {"chart": "bar", "x": "dryer", "y": "hardness_n", "stat": "count"})[0] == {"what": {"chart": "bar", "x": "dryer"}}
    assert told(place, {"chart": "line", "x": "test_date", "y": "hardness_n", "stat": "mean", "group": None})[0] == {"what": {"chart": "line", "x": "test_date", "y": "hardness_n"}}


def test_a_long_table(long):  # noqa: F811
    one = {"chart": "compare", "y": "value", "group": "dryer", "where": [["parameter", "=", "moisture_pct"]]}
    got, sent = told(long, one | {"where": []}, one, file="readings.csv", now=None)
    assert got == {"what": one, "long": {"name": "moisture_pct", "column": "parameter", "value": "value"}}
    assert "says what was measured" in sent[0][1]["content"]
    each = {"chart": "compare", "y": "value", "group": "dryer", "split": "parameter"}
    assert told(long, each, file="readings.csv")[0] == {"what": each, "long": {"name": "", "column": "parameter", "value": "value"}}


def test_it_waits_for_the_chat_and_only_the_newest_counts(place, monkeypatch):  # noqa: F811
    out = []
    ui, agent = SimpleNamespace(emit=out.append), SimpleNamespace(busy=False, model="fake", ws=SimpleNamespace(root=place, _data_copies=lambda: None), access=SimpleNamespace(check=lambda *_: None))
    msg = {"type": "chart_ask", "id": "1", "path": "tablets.csv", "now": NOW, "talk": [{"role": "user", "text": "by press"}]}
    monkeypatch.setattr(chartask, "reply", lambda *_: json.dumps(NOW | {"group": "press"}))
    chartask.message(ui, agent, None, msg, lambda: False)
    chartask.message(ui, agent, SimpleNamespace(live=True), msg, lambda: False)
    chartask.message(ui, agent, None, msg, lambda: True)
    chartask.message(ui, agent, None, msg | {"talk": []}, lambda: False)
    monkeypatch.setattr(chartask, "reply", lambda *_: 1 / 0)
    chartask.message(ui, agent, None, msg, lambda: False)
    assert out[0] == {"type": "chart_asked", "id": "1", "what": NOW | {"group": "press"}}
    assert out[1]["why"] == chartask.BUSY and out[2] == out[3] == {"type": "chart_asked", "id": "1", "dropped": True} and "didn't answer" in out[4]["why"]
    first = chartbuild.newest(msg)
    assert chartbuild.newest(msg) is not first


def test_beside_the_chat_it_takes_the_small_slot(monkeypatch):
    sent = []
    monkeypatch.setattr(chartask.llm, "chat_streamed", lambda payload, *_, **__: sent.append(payload) or {"message": {"content": "{}"}})
    monkeypatch.setattr(chartask.hardware, "conductor_ctx", lambda: 6144)
    assert chartask.reply("fake", [{"role": "user", "content": "x"}], lambda: False) == "{}"
    monkeypatch.setattr(chartask.hardware, "conductor_ctx", lambda: 0)
    chartask.reply("fake", [{"role": "user", "content": "x"}], lambda: False)
    assert sent[0]["slot"] == 1 and sent[0]["options"]["num_ctx"] == 6144 and "slot" not in sent[1] and all(p["think"] is False for p in sent)


def test_the_plan_of_its_trial_accepts_its_own_answers(duckdb, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    s = importlib.util.spec_from_file_location("chart_ask", Path("bench/ladder/chart-ask.py"))
    plan = importlib.util.module_from_spec(s)
    s.loader.exec_module(plan)
    for task, (_, _, answers) in plan.ASKS.items():
        for a in answers:
            good = {"ask": "Which?"} if a == "ask" else {k: v[0] if isinstance(v, tuple) else v for k, v in a.items() if v is not None and (k != "where" or v)}
            row = plan.talk(lambda _, g=good: json.dumps(g), task)
            assert row["pass"], (task, row)
        row = plan.talk(lambda _, t=task: json.dumps({"chart": "histogram", "y": "value" if t.startswith("long") else "temp_c", "where": [["parameter", "=", "temp_c"]] if t.startswith("long") else []}), task)
        assert not row["pass"] and row["silent"], task
    assert not plan.talk(lambda _: json.dumps({"chart": "control", "x": "started", "y": "thickness_nm", "within": "range"}), "control")["pass"]
