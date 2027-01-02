"""Filters in the Chart Builder (src/mentat/chartfilter.py): what a filter must not move, what may not be claimed under it, and the counts on the cards."""
import json
import sys
from datetime import date, timedelta

import pytest
from test_chartpage import place  # noqa: F401  (a fixture)

from mentat import chartbuild, chartfilter, chartpage
from mentat.erg import duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
ALL = {"y": "hardness_n", "x": "test_date", "group": "dryer"}
P2 = ["press", "in", ["P2"]]


def built(root, at, *where, file="tablets.csv", **more):
    return json.loads(json.dumps(chartbuild.built(root / file, {"at": at, "where": list(where), **more})))


def counted(root, *cards, where=(), file="tablets.csv"):
    return json.loads(json.dumps(chartfilter.counted(root / file, {"where": list(where), "cards": list(cards)})))


def axes(got):
    line = got.get("line") or {}
    one = got.get("compare") or got.get("scatter") or got.get("histogram") or line
    return one["marks"], one.get("across"), one.get("start"), one.get("width"), line.get("ends")


@pytest.mark.parametrize(("at", "kind"), [(ALL, "trend"), (ALL, "line"), ({"y": "hardness_n", "x": "moisture_pct"}, "scatter"), (ALL, "scatter"), ({"y": "hardness_n"}, "histogram")])
def test_an_axis_moves_only_under_a_filter_on_its_own_column(place, at, kind):  # noqa: F811
    whole, one = built(place, at, kind=kind), built(place, at, ["press", "in", ["P1", "P2", "P3", "P4"]], ["batch", "in", ["B1005", "B1006", "B1007"]], kind=kind)
    assert one["kind"] == whole["kind"] == kind and one["per"] == whole["per"] and axes(one) == axes(whole)
    high = built(place, at, ["hardness_n", ">=", 100], P2, kind=kind)
    assert axes(high)[0] != axes(whole)[0] and axes(high)[1:2] + axes(high)[4:] == axes(whole)[1:2] + axes(whole)[4:]  # y zooms, x stays
    assert axes(high)[0] == axes(built(place, at, ["hardness_n", ">=", 100], kind=kind))[0]


def test_a_filter_on_the_date_zooms_x_and_leaves_y(place):  # noqa: F811
    whole, week = built(place, ALL), built(place, ALL, ["test_date", ">=", "2026-09-07"], ["test_date", "<=", "2026-09-13"])
    assert week["per"] == whole["per"] == "week" and week["steps"] == whole["steps"]  # one week alone is still a week
    assert week["compare"]["marks"] == whole["compare"]["marks"] and week["line"]["ends"][0] == week["line"]["ends"][1]
    assert built(place, ALL, ["test_date", ">=", "2026-09-07"], ["test_date", "<=", "2026-09-13"], course=True)["line"]["ends"] == week["line"]["ends"]  # a chart of an answer names no date
    assert week["inside"]["filters"] == ["test_date Sep 7 to Sep 13"]


def test_the_sentence_leaves_the_filter_to_its_chip(place):  # noqa: F811
    got = built(place, ALL, P2)
    assert got["title"].startswith("D3 runs 5.76 above D2") and got["rows"] == 103 and got["whole"] == ["D3", "D1", "D2"] and got["inside"]["filters"] == ["press P2"]
    assert got["about"].endswith("This is 1 of 4 values of press: even when nothing differs, about 1 in 20 such charts looks significant.")
    answer = chartpage.numbers(place / "tablets.csv", got["what"])  # a chart of an answer stays as itsentence in the chat
    assert answer["title"].startswith("This covers only the rows with press = P2. ") and "whole" not in answer


def test_groups_that_were_picked_count_all_the_choices(place):  # noqa: F811
    (place / "near.csv").write_text("v,g,h\n" + "\n".join(f"{(i * 37 % 19) + {'a': 0, 'b': 2.2, 'c': 1}['abc'[i % 3]]},{'abc'[i % 3]},{i % 2}" for i in range(180)))
    at, pair = {"y": "v", "group": "g"}, ["g", "in", ["a", "b"]]
    alone = chartpage.numbers(place / "near.csv", {"chart": "compare", "y": "v", "group": "g", "where": [pair]})
    got = built(place, at, pair, file="near.csv")
    p = lambda said: float(said["inside"]["key"].strip("*").split()[-1])
    assert 0.002 < p(alone) < 0.05 and p(got) == pytest.approx(3 * p(alone), abs=0.002) and "all 3 choices of groups counted" in got["title"]
    assert "alone, times 3 choices" in got["inside"]["why"] and got["inside"]["test"].endswith("p \u00d7 3")
    assert "choices" not in built(place, at, ["h", "=", 1], file="near.csv")["title"]


def test_nothing_is_claimed_where_the_filter_made_the_difference(place):  # noqa: F811
    got = built(place, ALL, ["hardness_n", ">=", 95])
    assert got["title"] == "Median of hardness_n: D1 99.5, D2 99.55, D3 100.3." and got["about"] == "Filtered by hardness_n itself, so nothing is compared."
    assert not got["inside"]["key"] and not got["inside"]["sure"] and not any(b["apart"] for b in got["compare"]["boxes"])
    assert built(place, ALL, ["hardness_n", ">=", 95], kind="control")["title"] == "Filtered by hardness_n itself, so these limits aren't the process's."
    got = built(place, {"y": "hardness_n", "x": "moisture_pct", "group": "dryer"}, ["hardness_n", ">=", 95])
    assert not got["inside"]["key"] and not got["inside"]["r"] and "r =" not in got["title"] + got["about"]
    one = built(place, ALL, ["dryer", "in", ["D2"]])
    assert one["title"].startswith("hardness_n of D2: median 93.4, half lies between ") and one["about"] == "One group is left, so nothing is compared." and one["compare"]["boxes"]


def test_a_card_counts_under_the_other_filters(place):  # noqa: F811
    got = counted(place, {"column": "press"}, {"column": "dryer"}, where=[P2])
    assert got["rows"] == 103 and got["of"] == 400 and [n for _, n in got["cards"]["press"]["values"]] == [104, 103, 99, 94] and sum(n for _, n in got["cards"]["dryer"]["values"]) == 103
    dates, numbers = counted(place, {"column": "test_date"}, {"column": "moisture_pct"}, where=[P2])["cards"].values()
    assert dates["units"] == ["day", "week", "month"] and dates["unit"] == "week" and (dates["starts"][0], dates["ends"][-1]) == ("2026-08-03", "2026-11-29") and sum(dates["counts"]) == 103
    assert len(numbers["edges"]) == len(numbers["counts"]) + 1 and sum(numbers["counts"]) == 103
    month = counted(place, {"column": "test_date", "unit": "month"})["cards"]["test_date"]
    assert month["starts"] == ["2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01"] and month["ends"][1] == "2026-09-30" and sum(month["counts"]) == 400


def test_a_search_finds_parts_and_a_list_finds_whole_names(place):  # noqa: F811
    name = counted(place, {"column": "batch"})["cards"]["batch"]
    assert name["values"] == [] and name["different"] == 399  # too many to list
    some = counted(place, {"column": "batch", "find": "b100"})["cards"]["batch"]
    assert some["found"] == len(some["keep"]) > 3 and all("B100" in v for v in some["keep"])
    first, second = some["keep"][:2]
    listed = counted(place, {"column": "batch", "find": f"{first.lower()}\n{second}, nope"})["cards"]["batch"]
    assert listed["keep"] == [first, second] and listed["missing"] == ["nope"]
    assert [v for v, _ in counted(place, {"column": "batch"}, where=[["batch", "in", [second]]])["cards"]["batch"]["values"]] == [second]
    assert counted(place, {"column": "batch", "find": "1"})["cards"]["batch"]["found"] > 50


def test_odd_columns_have_a_card_too(place):  # noqa: F811
    (place / "odd.csv").write_text("g,n,one,far,hour\n" + "\n".join(f"{['x', '', 'its', 'x'][i % 4]},{i % 3},7,{'1e308' if i == 5 else i},2026-01-05 {i % 24:02}:00:00" for i in range(60)))
    cards = counted(place, *({"column": c} for c in ("g", "n", "one", "far", "hour", "gone")), file="odd.csv")["cards"]
    assert dict(cards["g"]["values"])[""] == 15 and cards["n"]["whole"] and sum(cards["one"]["counts"]) == 60 and len(cards["n"]["counts"]) == 3 and sum(cards["hour"]["counts"]) == 60
    assert counted(place, where=[["g", "in", [""]]], file="odd.csv")["rows"] == 15
    (place / "comma.csv").write_text('who,v\n"Acme, Inc.",1\n"Acme, Ltd.",2\nBolt,3\n')
    found = lambda q: counted(place, {"column": "who", "find": q}, file="comma.csv")["cards"]["who"]
    assert found("acme, inc.")["keep"] == ["Acme, Inc."] and found("bolt, nut")["keep"] == ["Bolt"] and found("bolt, nut")["missing"] == ["nut"]
    (place / "open.csv").write_text("d,v\n" + "\n".join(f"{'9999-12-31' if i == 3 else f'2026-03-{i + 1:02}'},{i}" for i in range(20)))
    never = counted(place, {"column": "d"}, where=[["d", "<=", "2026-03-10"]], file="open.csv")
    assert never["rows"] == 9 and never["cards"]["d"]["units"] == [] and never["cards"]["d"]["high"].startswith("9999-12-31")  # too far for bars, its ends are typed
    with pytest.raises(duck.DataError):
        counted(place, where=[["nowhere", "in", ["x"]]])


def test_dates_in_several_stretches_and_the_last_days(place):  # noqa: F811
    two, fixed = ["test_date", "within", [["2026-08-03", "2026-08-09"], ["2026-09-07", "2026-09-13"]]], lambda a, b: counted(place, where=[["test_date", ">=", a], ["test_date", "<=", b]])["rows"]
    assert counted(place, where=[two])["rows"] == fixed("2026-08-03", "2026-08-09") + fixed("2026-09-07", "2026-09-13")
    got = built(place, ALL, two)
    assert got["inside"]["filters"] == ["test_date Aug 3 to Aug 9, Sep 7 to Sep 13"] and "test_date 2026-08-03 to 2026-08-09 or 2026-09-07 to 2026-09-13" in got["compare"]["where"]
    newest = counted(place, {"column": "test_date"})["cards"]["test_date"]["high"][:10]
    last = str(date.fromisoformat(newest) - timedelta(6))
    got = built(place, ALL, ["test_date", "last", 7])
    assert got["rows"] == fixed(last, newest) and got["inside"]["filters"] == ["test_date last 7 days"]
    for wrong in (["test_date", "last", 0], ["test_date", "last", True], ["test_date", "last", "7"], ["press", "last", 7], ["test_date", "within", []], ["test_date", "within", [["2026-09-13", "2026-09-07"]]], ["test_date", "within", [["2026-09-07' OR 1", "x"]]]):
        with pytest.raises(duck.DataError):
            counted(place, where=[wrong])


def test_times_of_one_day_have_bars_by_hour_or_minute(place):  # noqa: F811
    (place / "day.csv").write_text("at,one,v\n" + "\n".join(f"2026-03-02 {8 + i // 20:02}:{i % 20 * 3:02}:59.5,2026-03-02 08:{i % 30:02}:10,{i}" for i in range(100)))
    hours, minutes = counted(place, {"column": "at"}, {"column": "one"}, file="day.csv")["cards"].values()
    assert hours["units"] == ["hour"] and hours["starts"][0] == "2026-03-02 08:00" and hours["starts"][-1] == "2026-03-02 12:00" and hours["counts"] == [20] * 5
    assert minutes["units"] == ["minute"] and len(minutes["starts"]) == 30 and sum(minutes["counts"]) == 100
    keep = [["at", ">=", hours["starts"][1]], ["at", "<=", hours["ends"][2]]]  # the last half second of an hour belongs to it
    assert counted(place, where=keep, file="day.csv")["rows"] == 40 and counted(place, {"column": "at"}, where=keep, file="day.csv")["cards"]["at"]["counts"] == [20] * 5
    got = chartbuild.built(place / "day.csv", {"at": {"y": "v", "x": "at"}, "where": keep})
    assert got["inside"]["filters"] == ["at Mar 2 09:00 to Mar 2 10:59"] and got["rows"] == 40


def test_wide_and_narrow_number_filters_keep_exact_ends_on_odd_inputs(place):  # noqa: F811
    wide = counted(place, {"column": "hardness_n"})["cards"]["hardness_n"]
    assert (wide["low"], wide["high"]) == ("71.5", "113.9") and counted(place, where=[["hardness_n", "<=", float(wide["high"])]])["rows"] == 400
    rows = [f"{37.77491 + (i % 4) * 0.00001:.5f}" for i in range(20)] + [""]
    (place / "narrow.csv").write_text("lat\n" + "\n".join(rows) + "\n")
    card = counted(place, {"column": "lat"}, file="narrow.csv")["cards"]["lat"]
    assert (card["low"], card["high"]) == ("37.77491", "37.77494")
    for at in (37.77492, 37.77493):  # a value on an edge stands in the bar that starts there
        assert sum(n for n, edge in zip(card["counts"], card["edges"]) if edge > at - 1e-9) == counted(place, where=[["lat", ">=", at]], file="narrow.csv")["rows"]
    assert counted(place, where=[["lat", "<=", float(card["high"])]], file="narrow.csv")["rows"] == 20
    assert counted(place, where=[["lat", "<=", 37.77493]], file="narrow.csv")["rows"] == 15
    (place / "tie.csv").write_text("lat,serial,code\n37.77491,123456789012345678,007\n,123456789012345679,008\n")
    odd = counted(place, {"column": "lat"}, {"column": "serial"}, {"column": "code"}, file="tie.csv")["cards"]
    assert (odd["lat"]["low"], odd["lat"]["high"]) == ("37.77491", "37.77491") and counted(place, where=[["lat", "<=", float(odd["lat"]["high"])]], file="tie.csv")["rows"] == 1
    assert odd["serial"]["high"] == "123456789012345679" and sum(odd["serial"]["counts"]) == 2 and len(odd["code"]["values"]) == 2


def test_long_serial_filter_chip_and_rare_numeric_group_line_stay_exact(place):  # noqa: F811
    assert built(place, ALL, ["hardness_n", ">=", 100])["inside"]["filters"] == ["hardness_n from 100"]
    (place / "serials.csv").write_text("g,serial,v\n" + "\n".join(f"{'AB'[i % 2]},{12345678901234560 + i % 2},{10 + i % 5}" for i in range(40)) + "\n")
    got = built(place, {"y": "v", "group": "g"}, ["serial", "=", "12345678901234561"], file="serials.csv")
    assert got["inside"]["filters"] == ["serial 12345678901234561"] and got["rows"] == 20
    t0 = date(2026, 9, 1)
    rows = ["at,coater,weight", *(f"{t0 + timedelta(days=i // 12)} {(i % 12) * 2:02}:00,{100000000000000000 + (8 if i % 40 == 0 else i % 7 + 1)},{250 + (i % 5) - 25 * (i % 40 == 0)}" for i in range(900))]
    (place / "coaters8.csv").write_text("\n".join(rows) + "\n")
    course = chartpage.numbers(place / "coaters8.csv", {"chart": "compare", "y": "weight", "group": "coater"})
    assert "100000000000000008" in [one["name"] for one in course["line"]["lines"]]


def test_a_small_number_typed_with_zeros_in_front_is_told_without_them(place):  # noqa: F811
    (place / "n.csv").write_text("x,v\n" + "".join(f"{x},{x * 2}\n" for x in range(50)))
    got = chartbuild.built(place / "n.csv", {"at": {"y": "v"}, "where": [["x", ">=", "00000000000000042"]]})
    assert got["rows"] == 8 and got["inside"]["filters"] == ["x from 42"]


def test_an_odd_numbered_group_gets_its_line_beside_empty_cells(place):  # noqa: F811
    at = lambda i: f"2026-09-{i // 24 % 28 + 1:02} {i % 24:02}:00"
    rows = [(at(i), "" if i % 6 == 0 else 8 if i % 40 == 1 else i % 6, 225 + i % 5 if i % 40 == 1 and i % 6 else 250 + i % 5) for i in range(900)]
    (place / "c.csv").write_text("at,coater,weight\n" + "".join(f"{a},{c},{w}\n" for a, c, w in rows))
    assert "8" in [one["name"] for one in chartpage.numbers(place / "c.csv", {"chart": "compare", "y": "weight", "group": "coater"})["line"]["lines"]]
