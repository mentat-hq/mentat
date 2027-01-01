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
    chartbuild.message(a.ui, a, None, {"type": "chart_build", "id": "p-1", "path": "tablets.csv", **msg})
    [got] = a.ui.sent
    assert got["id"] == "p-1"
    return json.loads(json.dumps(got))


def built(root, file="tablets.csv", kind=None, per=None, where=None, **at):
    return json.loads(json.dumps(chartbuild.built(root / file, {"at": at, "kind": kind, "per": per, "where": where})))


def drawn(got):
    """What is painted, without the sentences."""
    return {k: v for k, v in got.items() if k in ("compare", "line", "control", "histogram", "bars", "scatter")}


def test_the_columns_say_where_they_can_go(place):  # noqa: F811
    got = sent(place, type="chart_file")
    assert got["type"] == "chart_columns" and got["rows"] == 400
    of = {c["name"]: c for c in got["columns"]}
    assert of["hardness_n"]["first"] == ["y", "x"] and of["hardness_n"]["no"] == {"group": "group needs text"} and (of["hardness_n"]["low"], of["hardness_n"]["high"]) == ("71.5", "113.9")
    assert of["dryer"]["first"] == ["group", "x"] and of["dryer"]["no"] == {"y": "y needs a number"} and of["dryer"]["different"] == 3
    assert of["test_date"]["first"] == ["x"] and of["batch"]["first"] == [] and of["batch"]["no"]["x"] == "399 values, at most 53 fit"
    (place / "codes.csv").write_text("line,v,none\n" + "\n".join(f"{i % 3 + 1},{i / 7:.2f}," for i in range(60)))
    of = {c["name"]: c for c in sent(place, type="chart_file", path="codes.csv")["columns"]}
    assert of["line"]["first"] == ["y", "x", "group"] and set(of["none"]["no"].values()) == {"it is empty"}  # a code of a few whole numbers is a group too


@pytest.mark.parametrize(("at", "kinds"), [
    (ALL, "trend line scatter control"), ({"y": "hardness_n", "group": "dryer"}, "trend histogram bar"), ({"y": "hardness_n", "x": "dryer"}, "trend bar"),
    ({"y": "hardness_n"}, "histogram"), ({"x": "hardness_n", "group": "press"}, "histogram"), ({"y": "hardness_n", "x": "moisture_pct"}, "scatter"),
    ({"x": "press"}, "bar"), ({"group": "press"}, "bar"), ({"x": "test_date"}, "bar"), ({"y": "hardness_n", "x": "press", "group": "dryer"}, "bar")])
def test_the_kinds_that_fit_all_draw_and_the_others_say_what_they_need(place, at, kinds):  # noqa: F811
    got = built(place, **at)
    fits = [k for k, why in got["kinds"].items() if not why]
    assert [k for k in fits if k != "bar" or "bar" in kinds.split()] == kinds.split() and got["kind"] == fits[0]
    assert all(len(why) < 40 for why in got["kinds"].values())
    for k in fits:
        one = built(place, kind=k, **at)
        assert one["kind"] == k and drawn(one) and "why" not in one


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
    send = lambda name: chartbuild.message(a.ui, a, None, {"type": "chart_build", "id": name, "path": "tablets.csv", "at": ALL})
    old = threading.Thread(target=send, args=("old",))
    old.start()
    assert slow.wait(20)
    send("new")
    old.join(20)
    got = {m["id"]: m for m in a.ui.sent}
    assert got["old"] == {"type": "chart_built", "id": "old", "dropped": True} and got["new"]["title"].startswith("D2 runs")
