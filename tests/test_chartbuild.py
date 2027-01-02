"""Behind the Chart Builder (src/mentat/chartbuild.py): what fits where, every choice changes the picture, and only the newest request counts."""
import itertools
import json
import sys
import threading
import time

import pytest
from test_chartpage import UI, place  # noqa: F401  (a fixture)

from mentat import agent, chartbuild, chartpage
from mentat.erg import chart, data

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
ALL = {"y": "hardness_n", "x": "test_date", "group": "dryer"}


def sent(root, **msg):
    a = agent.Agent(root, "m", UI())
    msg = {"type": "chart_build", "id": "p-1", "path": "tablets.csv", **msg}
    chartbuild.message(a.ui, a, None, msg, chartbuild.newest(msg))
    [got] = a.ui.sent
    assert got["id"] == "p-1"
    return json.loads(json.dumps(got))


def built(root, file="tablets.csv", kind=None, per=None, where=None, **at):
    return json.loads(json.dumps(chartbuild.built(root / file, {"at": at, "kind": kind, "per": per, "where": where})))


def drawn(got):
    """What is painted, without the sentences."""
    return {k: v for k, v in got.items() if k in ("compare", "line", "control", "histogram", "bars", "scatter", "heat")}


def test_the_columns_say_where_they_can_go(place):  # noqa: F811
    got = sent(place, type="chart_file")
    assert got["type"] == "chart_columns" and got["rows"] == 400
    of = {c["name"]: c for c in got["columns"]}
    assert of["hardness_n"]["first"] == ["y", "x"] and of["hardness_n"]["no"] == {"group": "group needs text", "split": "split needs text or a date"} and (of["hardness_n"]["low"], of["hardness_n"]["high"]) == ("71.5", "113.9")
    assert of["dryer"]["first"] == ["group", "x"] and of["dryer"]["no"] == {"y": "y needs a number"} and of["dryer"]["different"] == 3
    assert of["test_date"]["first"] == ["x"] and of["batch"]["first"] == [] and of["batch"]["no"]["x"] == "399 values, at most 53 fit" and of["batch"]["no"]["split"] == "about 1 row per batch"
    (place / "codes.csv").write_text("line,v,none\n" + "\n".join(f"{i % 3 + 1},{i / 7:.2f}," for i in range(60)))
    of = {c["name"]: c for c in sent(place, type="chart_file", path="codes.csv")["columns"]}
    assert of["line"]["first"] == ["y", "x", "group"] and set(of["none"]["no"].values()) == {"it is empty"}  # a code of a few whole numbers is a group too


@pytest.mark.parametrize(("at", "kinds"), [
    (ALL, "trend line scatter control heatmap"), ({"y": "hardness_n", "group": "dryer"}, "trend histogram bar"), ({"y": "hardness_n", "x": "dryer"}, "trend bar"),
    ({"y": "hardness_n"}, "histogram"), ({"x": "hardness_n", "group": "press"}, "histogram"), ({"y": "hardness_n", "x": "moisture_pct"}, "scatter"),
    ({"x": "press"}, "bar"), ({"group": "press"}, "bar"), ({"x": "test_date"}, "bar"), ({"y": "hardness_n", "x": "press", "group": "dryer"}, "bar heatmap")])
def test_the_kinds_that_fit_all_draw_and_the_others_say_what_they_need(place, at, kinds):  # noqa: F811
    got = built(place, **at)
    fits = [k for k, why in got["kinds"].items() if not why]
    assert [k for k in fits if k != "bar" or "bar" in kinds.split()] == kinds.split() and got["kind"] == fits[0]
    assert all(len(why) < 40 for why in got["kinds"].values())
    for k in fits:
        one = built(place, kind=k, **at)
        assert one["kind"] == k and drawn(one) and "why" not in one
        again = json.loads(json.dumps(chartpage.numbers(place / "tablets.csv", one["what"], per=(one["per"] or "") if k == "trend" else None)))
        assert drawn(again) == drawn(one) and again["title"] == one["title"]  # its description opens the same chart


def test_every_step_that_is_offered_changes_the_picture(place):  # noqa: F811
    """The person's finding: hour, day, week and month did nothing."""
    (place / "days.csv").write_text("at,v,g\n" + "\n".join(f"2026-0{m}-{d:02},{(m * d * 7) % 13},{'ab'[d % 2]}" for m in range(1, 6) for d in range(1, 29)))
    for file, y, x, group in (("tablets.csv", *ALL.values()), ("days.csv", "v", "at", "g")):
        for some, kind in itertools.product(({"y": y, "x": x, "group": group}, {"y": y, "x": x}, {"x": x}), chartbuild.NEEDS):
            first = built(place, file, kind=kind, **some)
            if first["kind"] != kind:
                continue
            pictures = [json.dumps(drawn(built(place, file, kind=kind, per=s, **some))) for s in first["steps"]]
            assert len(set(pictures)) == len(pictures) != 1, (file, some, kind)
            assert not first["steps"] or first["per"] in first["steps"]
            assert (kind in ("scatter", "histogram")) <= (not pictures), (file, kind)
    assert built(place, **ALL)["steps"] == ["hour", "day", "week", "month"] and "hour" not in built(place, "days.csv", y="v", x="at", group="g")["steps"]


def test_the_step_changes_the_trend_and_never_the_test(place):  # noqa: F811
    """By month the test has three points a dryer and finds no difference, where there is a clear one."""
    got = {s: built(place, per=s, **ALL) for s in ("hour", "day", "week", "month")}
    assert len({one["title"] for one in got.values()}) == 1 and got["month"]["title"].startswith("D2 runs")
    assert [one["line"]["per"] for one in got.values()] == list(got) and len(got["month"]["line"]["lines"][0]["points"]) == 4
    means = chart.answer(place / "tablets.csv", {"chart": "line", **ALL, "per": "month"}, picture=True).plot["lines"]
    assert got["month"]["line"]["lines"] == json.loads(json.dumps(means))
    assert "line" not in built(place, y="hardness_n", group="dryer")  # boxes alone until a date is on x


def test_an_answers_chart_draws_the_step_it_names(place):  # noqa: F811
    assert chartpage.numbers(place / "tablets.csv", {"chart": "compare", **ALL, "per": "day"})["line"]["per"] == "day"


def test_bars_only_come_in_steps_that_have_room(place):  # noqa: F811
    got = built(place, kind="bar", y="hardness_n", x="test_date")
    assert got["kind"] == "bar" and got["steps"] == ["week", "month"] and "bars" in got
    assert built(place, kind="bar", **ALL)["steps"] == [] and built(place, kind="bar", **ALL)["per"] == "month"  # one step has room, so there is no choice


def test_filters_leave_some_rows_and_wrong_ones_are_said(place):  # noqa: F811
    got = built(place, where=[["dryer", "=", "D1"]], y="hardness_n", x="test_date")
    assert got["of"] == 400 and 0 < got["rows"] < 200
    assert sent(place, at={"y": "hardness_n"}, where=[["dryer", "=", "D9"]])["why"].startswith('"where": dryer never is')
    assert sent(place, at={"y": "dryer"})["why"] == "dryer: y needs a number." and sent(place, at={"y": "gone"})["why"] == "There is no column gone any more."
    assert sent(place, at={})["why"] and sent(place, path="../x.csv", at=ALL)["why"]


def test_too_few_points_keep_the_kinds(place):  # noqa: F811
    (place / "few.csv").write_text("at,v\n2026-01-01,5\n")
    got = built(place, "few.csv", kind="control", x="at", y="v")
    assert got["why"].startswith("There are too few points") and got["kind"] == "control" and not got["kinds"]["line"]


def test_a_single_reading_keeps_its_row(place):  # noqa: F811
    points = built(place, kind="scatter", **ALL)["scatter"]["dots"]["points"]
    lines = (place / "tablets.csv").read_text().splitlines()
    names = lines[0].split(",")
    assert sorted(p[3] for p in points) == list(range(400)) and all(float(lines[p[3] + 1].split(",")[names.index("hardness_n")]) == p[1] for p in points)


def test_a_newer_request_ends_the_one_that_still_counts(place, monkeypatch):  # noqa: F811
    data.table(place / "tablets.csv")
    a, real, slow = agent.Agent(place, "m", UI()), chartbuild.built, threading.Event()

    def counts(path, msg, home, stopped):
        if msg["id"] == "old":
            slow.set()
            end = time.time() + 20
            while not stopped() and time.time() < end:
                time.sleep(0.01)
        return real(path, msg, home, stopped)
    monkeypatch.setattr(chartbuild, "built", counts)

    def send(name):
        msg = {"type": "chart_build", "id": name, "path": "tablets.csv", "at": ALL}
        chartbuild.message(a.ui, a, None, msg, chartbuild.newest(msg))
    old = threading.Thread(target=send, args=("old",))
    old.start()
    assert slow.wait(20)
    send("new")
    old.join(20)
    got = {m["id"]: m for m in a.ui.sent}
    assert got["old"] == {"type": "chart_built", "id": "old", "dropped": True} and got["new"]["title"].startswith("D2 runs")


def test_readings_close_together_have_steps_that_leave_enough_points(place):  # noqa: F811
    """Fable's finds: 200 readings in 8 hours were 8 points by hour, too few for limits, and those of one hour a single point."""
    for name, apart, steps in (("shift.csv", 144, {"control": [], "line": ["reading", "hour"]}), ("hour.csv", 15, {"control": [], "line": []})):
        (place / name).write_text("at,v,g\n" + "\n".join(f"2026-03-02 {8 + i * apart // 3600:02}:{i * apart // 60 % 60:02}:{i * apart % 60:02},{50 + (i * 7) % 5},{'ab'[i % 2]}" for i in range(200)))
        for kind, offered in steps.items():
            got = built(place, name, kind=kind, y="v", x="at")
            assert "why" not in got and got["steps"] == offered, (name, kind)
            assert len(got["control"]["panels"][0]["planes"][0]["points"] if kind == "control" else got["line"]["lines"][0]["points"]) > (7 if kind == "line" else 99)
        assert len(built(place, name, y="v", x="at", group="g")["line"]["lines"][0]["points"]) > 7


def test_weeks_and_months_that_cut_otherwise_both_stay(place):  # noqa: F811
    """Two weeks within two months: as many of each, and yet other points."""
    (place / "w.csv").write_text("at,v\n" + "\n".join(f"{d},{i % 5}" for i, d in enumerate(["2026-03-30", "2026-03-31", "2026-04-01", "2026-04-02", "2026-04-07"] * 4)))
    got = built(place, "w.csv", kind="line", y="v", x="at")
    assert got["steps"] == ["day", "week", "month"]


def test_a_table_with_a_row_for_each_measurement_says_so(place):  # noqa: F811
    (place / "tall.csv").write_text("batch,parameter,value\n" + "\n".join(f"B{i},{p},{v + i % 7}" for i in range(60) for p, v in (("hardness", 90), ("weight", 250))))
    got = sent(place, type="chart_file", path="tall.csv")
    assert got["long"] == 2 and [c["name"] for c in got["columns"]] == ["batch", "parameter", "hardness", "weight"]
    assert built(place, "tall.csv", y="value")["kinds"]["histogram"] == "needs one parameter"
    assert built(place, "tall.csv", y="value", where=[["parameter", "=", "weight"]])["kind"] == "histogram"


def test_codes_with_up_to_53_numbers_are_groups_and_no_row_of_bars(place):  # noqa: F811
    (place / "wafers.csv").write_text("wafer,v\n" + "\n".join(f"{i % 25 + 1},{50 + (i * 7) % 11}" for i in range(300)))
    assert "group" in next(c for c in sent(place, type="chart_file", path="wafers.csv")["columns"] if c["name"] == "wafer")["first"]
    assert built(place, "wafers.csv", y="v", group="wafer")["kind"] == "trend"
    got = built(place, "wafers.csv", y="v", x="wafer")
    assert got["kinds"]["bar"] == "more than 20 bars" and not got["kinds"]["line"]
    assert built(place, "wafers.csv", kind=["bar"], y="v")["kind"] == "histogram"


def test_a_date_that_only_draws_the_course_stays_out_of_the_test(place):  # noqa: F811
    """A chart that came without one keeps its test, whatever step its course is drawn with."""
    came = chartpage.numbers(place / "tablets.csv", {"chart": "compare", "y": "hardness_n", "group": "dryer"})
    weeks, months, put = (sent(place, at=ALL, kind="trend", per=per, course=course) for per, course in (("week", True), ("month", True), ("month", False)))
    assert weeks["title"] == months["title"] == came["title"] != put["title"] and drawn(weeks) == json.loads(json.dumps(drawn(came)))
    assert months["line"]["per"] == "month" and "x" not in months["what"] and put["what"]["x"] == "test_date"


def test_quarters_draw_bars_up_to_twenty_and_refuse_more(place):  # noqa: F811
    many = [f"{y}-Q{q},{y + q}" for y in range(2020, 2026) for q in (1, 2, 3, 4)]
    (place / "many_q.csv").write_text("qtr,v\n" + "\n".join(many) + "\n")
    over = built(place, "many_q.csv", kind="bar", x="qtr", y="v")
    assert over["kinds"]["bar"] == "more than 20 bars" and over["kind"] == "line"
    counts = built(place, "many_q.csv", kind="bar", x="qtr")
    assert counts["kind"] == "bar" and len(counts["line"]["lines"][0]["points"]) == 24
    (place / "odd_q.csv").write_text("qtr,g,v\n2025-q1,a,10\n2025 Q2,A,10\n2025q3,a,\n2025-Q4,A,10\n")
    odd = built(place, "odd_q.csv", kind="bar", x="qtr", y="v")
    assert odd["kinds"]["bar"] == "" and odd["kind"] == "bar" and len(odd["bars"]["bars"]) == 3
    (place / "one_q.csv").write_text("qtr,v\n2025-Q1,5\n")
    assert built(place, "one_q.csv", kind="bar", x="qtr", y="v")["kind"] == "bar"
    (place / "hour.csv").write_text("at,v\n" + "".join(f"2026-03-02 09:{m:02},{m}\n" for m in range(30)))
    assert built(place, "hour.csv", kind="bar", x="at")["kinds"]["bar"] == "more than 20 bars"  # a bar for each reading
