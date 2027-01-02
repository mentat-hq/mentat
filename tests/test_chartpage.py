"""The charts of an answer on mentat's page (src/mentat/chartpage.py): which ones it keeps, and their numbers when one is opened."""
import datetime
import json
import os
import random
import sys
import time
from types import SimpleNamespace

import pytest
from test_agent import FakeUI
from test_erg_tool import WHY, worker

from mentat import agent, chartpage
from mentat.erg import chart, demo

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
BOXES = {"chart": "compare", "y": "hardness_n", "group": "dryer"}


@pytest.fixture
def place(tmp_path, monkeypatch, duckdb):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    root = tmp_path / "p"
    root.mkdir()
    (root / "tablets.csv").write_text(demo.rows())
    return root


class UI(FakeUI):
    def __init__(self):
        super().__init__()
        self.sent = []

    def emit(self, m):
        self.sent.append(m)


def opened(root, conductor=None, **msg):
    a = agent.Agent(root, "m", UI())
    chartpage.message(a.ui, a, conductor, {"id": "p-1", "path": "tablets.csv", "what": BOXES, **msg})
    [got] = a.ui.sent
    assert got["type"] == "chart_shown" and got["id"] == "p-1"
    return json.loads(json.dumps(got))


def test_the_page_gets_the_numbers_that_the_terminal_draws(place):
    got = opened(place)
    same = chart.answer(place / "tablets.csv", BOXES, picture=True)
    weeks = chart.answer(place / "tablets.csv", {"chart": "line", "x": "test_date", "y": "hardness_n", "group": "dryer", "per": "week"}, picture=True)
    ends = {r["g"]: (r["least"], r["most"]) for r in same.rows}
    assert got["compare"] == same.plot | {"boxes": [b | {"ends": list(ends[b["name"]])} for b in same.plot["boxes"]]} and any(b["ends"][1] > b["box"][4] for b in got["compare"]["boxes"])
    assert got["title"] == same.head and got["about"].endswith("significant*.") and not got["changed"] and "why" not in got
    assert {k: v for k, v in got["line"].items() if k != "dots"} == weeks.plot | {"marks": same.plot["marks"], "beyond": 0, "per": "week", "long": 604800}
    alone = opened(place, what={"chart": "line", "x": "test_date", "y": "hardness_n", "per": "week"})
    values = [v for _, v in alone["line"]["lines"][0]["points"]]
    assert "compare" not in alone and alone["line"]["marks"][0] <= min(values) and max(values) <= alone["line"]["marks"][-1]


SINGLE = {"chart": "control", "x": "test_date", "y": "hardness_n", "group": "dryer", "per": "day"}


def test_a_control_chart_has_the_terminals_numbers_and_says_where_each_point_stands(place):
    got, same = opened(place, what=SINGLE), chart.answer(place / "tablets.csv", SINGLE, picture=True)
    panels = got["control"]["panels"]
    assert got["title"] == same.head and got["about"] == "Each point is the mean of all readings with the same day, 1 to 4 of them." and "why" not in got
    assert [{k: v for k, v in p.items() if k != "at"} for p in panels] == json.loads(json.dumps(same.plot["panels"]))
    outside = {f"{p['at'][str(i)]} {p['name']}" for p in panels for i, _, out, *_ in p["planes"][0]["points"] if out}
    assert len(outside) == 6 and all(one in same.more[0] for one in outside)  # the days that the answer names
    assert all(p["at"][str(i)].startswith(said) for p in panels for i, said in (*[(0, p["places"][0][1])], (p["n"] - 1, p["places"][4][1])))


def test_subgroups_have_a_third_group_on_the_page(place):
    rows = [f"{b},{t},{50 + (i * 7 + b * 3 + t) % 5 + (20 if (b, t) == (5, 4) else 0)}" for t in range(1, 6) for b in range(1, 21) for i in range(4)]
    (place / "lots.csv").write_text("\n".join(["lot,tool,v", *rows]))
    what = {"chart": "control", "x": "lot", "y": "v", "group": "tool", "within": "range", "where": [["lot", ">", 1]]}
    got, same = opened(place, path="lots.csv", what=what)["control"], chart.answer(place / "lots.csv", what, picture=True).plot
    assert [p["name"] for p in same["panels"]] == [p["name"] for p in got["panels"]][:2] and got["panels"][0]["name"].startswith("4")
    assert len({p["name"] for p in got["panels"]}) == 3 and (got["left_out"], got["left_outside"]) == (2, 0) and got["where"] == same["where"]
    assert all([q["what"] for q in p["planes"]] == ["means", "ranges"] and p["at"]["0"] == "2" and p["n"] == 19 for p in got["panels"])


def test_groups_that_are_numbers_or_empty_have_their_control_charts(place):
    (place / "lots.csv").write_text("\n".join(["lot,line,v", *(f"{b},{t},{50 + (i * 7 + b * 3) % 5}" for t in ("1", "2", "") for b in range(1, 21) for i in range(3))]))
    got = opened(place, path="lots.csv", what={"chart": "control", "x": "lot", "y": "v", "group": "line", "within": "sd"})
    assert len(got["control"]["panels"]) == 3 and got["control"]["left_out"] == 0


def test_too_few_points_for_control_limits_are_said(place):
    (place / "few.csv").write_text("lot,v\n1,5\n")
    assert opened(place, path="few.csv", what={"chart": "control", "x": "lot", "y": "v"})["why"] == "There are too few points of v to tell whether one falls out: it takes 10."


def test_an_odd_group_with_few_readings_gets_its_line(place):
    r, t = random.Random(5), datetime.datetime(2026, 9, 1)
    rows = ["at,coater,weight"]
    for i in range(900):
        k = 8 if i % 40 == 0 else i % 7 + 1
        rows.append(f"{t + datetime.timedelta(hours=2 * i):%Y-%m-%d %H:%M},C{k},{r.gauss(250, 3) - 15 * (k == 8):.1f}")
    (place / "c.csv").write_text("\n".join(rows))
    got = opened(place, path="c.csv", what={"chart": "compare", "y": "weight", "group": "coater"})
    names = [one["name"] for one in got["line"]["lines"]]
    assert [b["name"] for b in got["compare"]["boxes"] if b["apart"]] == ["C8"] and "C8" in names and len(names) + got["line"]["left_out"] == 8


def test_without_one_clear_time_there_are_only_the_boxes(place):
    (place / "n.csv").write_text("g,y,a,b\n" + "\n".join(f"{'ab'[i % 2]},{i % 7},2026-01-{i % 28 + 1:02},2026-02-{i % 28 + 1:02}" for i in range(60)))
    what = {"chart": "compare", "y": "y", "group": "g"}
    assert "line" not in opened(place, path="n.csv", what=what)
    assert opened(place, path="n.csv", what=what | {"x": "b"})["line"]["x"] == "b"


def test_a_file_that_changed_is_drawn_anew_and_says_so(place):
    f = place / "tablets.csv"
    was = chartpage.mark(f)
    os.utime(f, ns=(1, 1))   # git writes the same file with a new time
    assert not opened(place, was=was)["changed"]
    f.write_text(f.read_text() + "B9999,D2,P1,2026-11-28 10:00,2.4,80.0\n")
    got = opened(place, was=was)
    assert got["changed"] and sum(b["n"] for b in got["compare"]["boxes"]) == 401
    f.unlink()
    assert opened(place, was=was) == {"type": "chart_shown", "id": "p-1", "why": "tablets.csv isn't there any more."}


def test_what_mentat_may_not_read_is_refused_without_a_question(place, tmp_path):
    out = tmp_path / "other"
    out.mkdir()
    (out / "tablets.csv").write_text(demo.rows())
    (place / "link.csv").symlink_to(out / "tablets.csv")
    for path in (str(out / "tablets.csv"), "../other/tablets.csv", "link.csv"):
        assert opened(place, path=path)["why"] == "mentat may not read tablets.csv on its own. Ask about it in the chat again."


@pytest.mark.parametrize("what", [{"chart": "why", "y": "hardness_n"}, {"chart": ["x"]}, None, {"chart": "compare", "y": "nope", "group": "dryer"}])
def test_what_cannot_be_drawn_says_why(place, what):
    assert set(opened(place, what=what)) == {"type", "id", "why"}


def test_the_chart_of_a_search_shows_the_tool_it_names(place):
    a = worker(place, {"path": "tablets.csv", "chart": "bar", "x": "press", "y": "hardness_n"}, {"path": "tablets.csv", "chart": "why", "y": "hardness_n"}, "Done.")
    a.run("why is the hardness going bad?")
    first = chartpage.shown(a.actions)[0]
    assert first["what"] == {"chart": "compare", "y": "hardness_n", "group": "dryer", "x": "test_date"} and " lower with dryer D2 than " in first["head"]
    assert opened(place, **{k: first[k] for k in ("path", "what", "was")})["title"].startswith("D2 runs")


def test_the_worktrees_file_comes_before_the_projects(place, monkeypatch):
    tree = place / ".mentat" / "worktrees" / "w"
    tree.mkdir(parents=True)
    conductor = SimpleNamespace(worktree=SimpleNamespace(root=tree))
    assert opened(place, conductor)["compare"]["boxes"]
    (tree / "tablets.csv").write_text("\n".join(demo.rows().split("\n")[:201]) + "\n")
    assert sum(b["n"] for b in opened(place, conductor)["compare"]["boxes"]) == 200


def test_the_answer_keeps_what_its_charts_show_and_no_numbers(place):
    ask = {"path": "tablets.csv", "what": "```json\n" + json.dumps(BOXES) + "\n```"}
    week = {"path": "tablets.csv", "chart": "line", "x": "test_date", "y": "hardness_n", "per": "week"}
    a = worker(place, {"path": "tablets.csv"}, ask, ask, week, {**WHY, "path": "tablets.csv", "what": '{"chart": "compare", "y": "no", "group": "dryer"}'}, "Done.")
    a.run("compare the dryers")
    line, boxes = kept = chartpage.shown(a.actions)
    assert boxes["what"] == BOXES and line["what"] == {k: v for k, v in week.items() if k != "path"}
    assert all(set(c) == {"path", "what", "was", "head"} and c["path"] == "tablets.csv" for c in kept) and boxes["head"].startswith("D2 runs") and len(json.dumps(kept)) < 1000
    assert len(chartpage.shown([*a.actions, {"kind": "chart", "lines": "x", "why": True}])) == 1   # as many as the answer has lines of
    assert "compare" in opened(place, **{k: boxes[k] for k in ("path", "what", "was")})


def test_a_chart_opens_while_mentat_works(place, monkeypatch):
    from test_edit_message import Harness, _git
    _git(place, "init", "-q")
    _git(place, "add", ".")
    _git(place, "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "x")
    h = Harness(place, place.parent, block=True)
    try:
        h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
        end = time.time() + 10
        while not h.briefs and time.time() < end:
            time.sleep(0.02)
        h.send({"type": "chart_open", "id": "p-9", "path": "tablets.csv", "what": BOXES})
        assert h.wait("chart_shown", timeout=20)[0]["title"].startswith("D2 runs") and not h.events("done")
    finally:
        h.release.set()
        h.close()


def test_the_done_message_and_the_reopened_chat_carry_them(tmp_path, monkeypatch):
    from mentat import requestchat
    monkeypatch.setattr(requestchat.rewind, "code_mark", lambda o: None)
    a = agent.Agent(tmp_path, "m", UI())
    a.messages.append(entry := {"role": "user", "content": "hi", "mid": "m1"})
    c = {"path": "t.csv", "what": BOXES, "was": []}
    requestchat.RequestInChat(a, SimpleNamespace(finished=True, worktree=None, stop_reason=""), entry).done("Said.", False, [{"kind": "chart", "lines": "D2 is low.\n\nmore", "drawn": c}])
    want = [{**c, "head": "D2 is low."}]
    assert next(m for m in a.ui.sent if m["type"] == "done")["charts"] == want and a._visible_messages()[-1]["charts"] == want


def test_a_button_stands_only_under_an_answer_with_that_charts_lines():
    c = {"path": "t.csv", "what": BOXES, "was": []}
    acts = [{"kind": "chart", "lines": "boxes", "drawn": c}, {"kind": "chart", "lines": "bars"}, {"kind": "chart", "lines": "dots"}]
    assert chartpage.shown(acts) == [] and chartpage.shown(acts[:2]) == [{**c, "head": "boxes"}]


def test_the_trend_stays_when_the_odd_groups_own_line_fails(place):
    r, t, odd = random.Random(5), datetime.datetime(2026, 9, 1), "C" * 70
    rows = [f"{t + datetime.timedelta(hours=2 * i):%Y-%m-%d %H:%M},{odd if i % 40 == 0 else 'C' + str(i % 7)},{r.gauss(250, 3) - 15 * (i % 40 == 0):.1f}" for i in range(900)]
    (place / "c.csv").write_text("at,coater,weight\n" + "\n".join(rows))
    assert opened(place, path="c.csv", what={"chart": "compare", "y": "weight", "group": "coater"})["line"]["lines"]


def test_a_file_written_while_it_was_read_counts_as_changed(place):
    f = place / "tablets.csv"
    read = chartpage.stamp(f)
    os.utime(f, ns=(1, 1))
    assert opened(place, was=chartpage.mark(f, read))["changed"]


def test_every_other_kind_has_the_terminals_numbers(place):
    for name, what in {"histogram": {"chart": "histogram", "y": "hardness_n", "group": "dryer"}, "bars": {"chart": "bar", "x": "press"}}.items():
        got, same = opened(place, what=what), chart.answer(place / "tablets.csv", what, picture=True)
        assert got["title"] == same.head and got[name] == json.loads(json.dumps(same.plot)) | ({"whole": False, "groups": [g | {"share": [round(100 * n / g["n"], 3) for n in g["counts"]]} for g in same.plot["groups"]]} if name == "histogram" else {})
    days = opened(place, what={"chart": "bar", "x": "test_date", "per": "day"})
    assert "bars" not in days and len(days["line"]["lines"][0]["points"]) > 100   # too many bars are a line, as in the terminal


def test_a_scatter_plot_and_a_trend_have_every_single_reading(place):
    rows = [r.split(",") for r in demo.rows().strip().split("\n")[1:]]
    got = opened(place, what={"chart": "scatter", "x": "moisture_pct", "y": "hardness_n", "group": "dryer"})["scatter"]
    assert "squares" not in got and got["dots"]["of"] == 400
    assert sorted((x, y, got["names"][g]) for x, y, g, _ in got["dots"]["points"]) == sorted((float(r[4]), float(r[5]), r[1]) for r in rows)
    trend = opened(place)
    names = [b["name"] for b in trend["compare"]["boxes"]]
    when = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc).timestamp()
    assert sorted((x, y, names[g]) for x, y, g, _ in trend["line"]["dots"]["points"]) == sorted((when(r[3]), float(r[5]), r[1]) for r in rows)


def test_of_many_readings_some_are_drawn_always_the_same_and_every_lone_one(place):
    r = random.Random(4)
    rows = [f"{r.gauss(0, 1):.4f},{r.gauss(0, 1):.4f}" for _ in range(30_000)] + ["7.5,7.5"]
    (place / "many.csv").write_text("a,b\n" + "\n".join(rows))
    got, again = (opened(place, path="many.csv", what={"chart": "scatter", "x": "a", "y": "b"})["scatter"] for _ in range(2))
    points = got["dots"]["points"]
    assert got == again and got["dots"]["of"] + got["beyond"] == 30_001 and 1900 < len(points) < 4100
    assert all(f"{x:.4f},{y:.4f}" in rows for x, y, *_ in points[:50]) and len({(x, y) for x, y, *_ in points}) > 0.99 * len(points)
    middle = sum(abs(x) < 1 and abs(y) < 1 for x, y, *_ in points) / len(points)
    assert 0.25 < middle < 0.5   # dense where the readings are, 47% of them
    lone = [i for i in map(lambda s: tuple(map(float, s.split(","))), rows) if max(map(abs, i)) > 3.6 and max(map(abs, i)) < 4]
    assert all(any(abs(x - a) < 0.3 and abs(y - b) < 0.3 for x, y, *_ in points) for a, b in lone)


def test_phases_have_their_names_and_every_point_its_place(place):
    rows = [f"{tool},{'old' if i < 15 else 'new'},{i + 1},{50 + (i * 7) % 5 + (40 if i == 20 and tool == 'B' else 0)}" for tool in "AB" for i in range(30)]
    (place / "p.csv").write_text("tool,pump,lot,v\n" + "\n".join(rows))
    what = {"chart": "control", "x": "lot", "y": "v", "phase": "pump", "group": "tool"}
    panels = opened(place, path="p.csv", what=what)["control"]["panels"]
    assert [p["name"] for p in panels] == ["B", "A"] and all(p["at"] == {str(i): str(i + 1) for i in range(30)} for p in panels)
    assert [(ph["at"], ph["says"]) for ph in panels[1]["phases"]] == [(0, "old"), (15, "new")] and " to " in panels[1]["phases"][0]["limits"]


def test_subgroups_with_phases_have_a_third_group_too(place):
    rows = [f"{b},{t},{1 + b // 11},{50 + (i * 7 + b * 3) % 5}" for t in "ABCD" for b in range(1, 25) for i in range(4)]
    (place / "s.csv").write_text("lot,tool,pump,v\n" + "\n".join(rows))
    got = opened(place, path="s.csv", what={"chart": "control", "x": "lot", "y": "v", "group": "tool", "phase": "pump", "within": "range"})["control"]
    assert len(got["panels"]) == 3 and got["left_out"] == 1 and all([ph["says"] for ph in p["phases"]] == ["pump 1", "pump 2", "pump 3"] and p["at"]["23"] == "24" for p in got["panels"])


def test_no_values_are_said(place):
    assert opened(place, what={"chart": "histogram", "y": "hardness_n", "where": [["hardness_n", ">", 1000]]})["why"].startswith("This covers only")


def test_a_trend_of_months_has_its_last_day_and_no_dots_of_groups_without_a_box(place):
    t, r = datetime.datetime(2024, 1, 1), random.Random(1)
    (place / "m.csv").write_text("at,g,v\n" + "\n".join(f"{t + datetime.timedelta(hours=12 * i + 11.9):%Y-%m-%d %H:%M},{'' if i % 9 == 0 else 'G' + str(i % 30)},{r.gauss(5, 1):.3f}" for i in range(2192)))
    got = opened(place, path="m.csv", what={"chart": "compare", "y": "v", "group": "g"})
    assert got["line"]["per"] == "month" and got["compare"]["left_out"] == 10
    points, boxes = got["line"]["dots"]["points"], got["compare"]["boxes"]
    assert got["line"]["dots"]["of"] + got["line"]["dots"]["aside"] + got["compare"]["beyond"] == sum(b["n"] for b in boxes) == len(points) and {g for _, _, g, _ in points} == set(range(len(boxes)))


def test_the_line_inside_the_chart_says_what_the_answer_says(place):
    inside = lambda what, path="tablets.csv": (got := opened(place, path=path, what=what))["inside"] | {"title": got["title"]}
    boxes = {"chart": "compare", "y": "hardness_n", "group": "dryer"}
    got = inside(boxes)
    assert (got["file"], got["of"], got["sure"]) == ("tablets.csv", "400 readings", True) and f"({got['key']})" in got["title"] and set(got["pair"]) == {"D1", "D2", "D3"}
    assert got["why"].startswith(f"{got['test']}: {got['key'].rstrip('*')} is below 0.05")
    part = inside(boxes | {"where": [["dryer", "in", ["D1", "D2"]], ["press", "=", "P2"]]})
    assert set(part["pair"]) == {"D1", "D2"} and part["filters"] == ["only dryer = D1 or D2", "only press = P2"]
    (place / "lone.csv").write_text("g,day,v\n" + "\n".join(f"{g},{d},{50 + (d * 7) % 5}" for g, n in (("a", 12), ("b", 9)) for d in range(1, n + 1)))
    same = inside({"chart": "compare", "y": "v", "group": "g", "x": "day"}, "lone.csv")
    assert same["of"] == "18 readings" and not same["sure"] and same["key"].startswith("p = ")   # those the test used, not all 21
    both = {"chart": "scatter", "x": "moisture_pct", "y": "hardness_n"}
    assert inside(both)["key"].startswith("least squares \u00b7 r\u00b2 = ") and ", p " in inside(both)["key"]
    each = inside(both | {"group": "dryer"})
    assert each["key"] == "" and set(each["r"]) == {"D1", "D2", "D3"}
    time = inside(both | {"x": "test_date"})
    assert time["key"].startswith("r = ") and "p" not in time["key"] and not time["sure"]
    assert inside(SINGLE)["test"] == "limits at 3 sigma"
    lots = [f"{'ABC'[b % 3]},L{b},{50 + (b * 7) % 5 + i / 10 + 2 * (b % 3)}" for b in range(31) for i in range(3)]
    (place / "lots.csv").write_text("tool,lot,v\n" + "\n".join(lots))
    assert inside({"chart": "compare", "y": "v", "group": "tool", "unit": "lot"}, "lots.csv")["of"] == "93 readings, 31 points"
    (place / "two.csv").write_text("g,a,b\n" + "\n".join(f"A,{i},{(i * 7) % 5 + i}" for i in range(30)) + "\nB,1,2\nB,2,3\n")
    assert set(inside({"chart": "scatter", "x": "a", "y": "b", "group": "g"}, "two.csv")["r"]) == {"A"}   # two points always lie on a line
    wild = [f"{'AB'[i % 2]},{50 + (i * 7) % 5 + (i % 2) * 3 + (9000 if i in (7, 31) else 0)}" for i in range(120)]
    (place / "wild.csv").write_text("g,v\n" + "\n".join(wild))
    held = inside({"chart": "compare", "y": "v", "group": "g"}, "wild.csv")
    assert held["test"].endswith("ANOVA, wild ones held in") and "wild readings lie far" in held["why"]
    phases = {"chart": "control", "x": "day", "y": "v", "phase": "g", "fixed": [{"phase": "a", "low": 40, "high": 60}]}
    assert inside(phases, "lone.csv")["test"] == "some limits typed"
    one = inside({"chart": "histogram", "y": "hardness_n"})
    assert one["key"].split()[1] in one["title"]
    assert (inside({"chart": "bar", "x": "press"})["of"], inside({"chart": "line", "x": "test_date", "y": "hardness_n", "per": "week"})["test"]) == ("400 rows", "mean of hardness_n per week")


def test_the_builders_pencil_comes_with_a_chart_that_it_can_say_all_of(place):
    assert opened(place, what=BOXES)["builder"] is True and opened(place, what=SINGLE)["builder"] is True
    assert "builder" not in opened(place, what=SINGLE | {"fixed": {"low": 80, "high": 120}}) and "builder" not in opened(place, what=SINGLE | {"within": "range"})


def test_a_comparison_opens_with_the_step_that_was_chosen_in_the_builder(place):
    usual, month = opened(place, what=BOXES), opened(place, what=BOXES, step="month")
    assert usual["line"]["per"] == "week" and month["line"]["per"] == "month" and month["title"] == usual["title"]
    assert "line" not in opened(place, what=BOXES, step="") and opened(place, what=BOXES, step=3)["line"] == usual["line"]


def test_a_comparison_with_a_date_gets_the_pencil_and_one_with_a_category_does_not(place):
    assert opened(place, what=BOXES | {"x": "test_date"})["builder"] is True
    for what in (BOXES | {"x": "press"}, BOXES | {"x": "moisture_pct"}, {"chart": "control", "x": "moisture_pct", "y": "hardness_n"}):
        assert "builder" not in opened(place, what=what)
