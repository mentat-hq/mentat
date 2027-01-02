"""Heatmaps: the cells are the file's, chance stays without a color, and the Chart Builder and the page show the same."""
from __future__ import annotations

import math
import random
import sys

import pytest

from mentat import chartbuild, chartfilter, chartpage
from mentat.erg import chart, data, draw, duck, heat, spec

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
SAID = {"chart": "heatmap", "x": "predicted", "group": "actual"}
MEANS = {"chart": "heatmap", "x": "day", "group": "press", "y": "v", "per": "week"}


@pytest.fixture
def files(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def write(name, head, rows):
        f = tmp_path / name
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return f
    return write


@pytest.fixture
def answers(files):  # scratch is never predicted
    return files("p.csv", "actual,predicted,line", [("none", "none", "A")] * 8 + [("none", "ring", "B")] * 2 + [("ring", "ring", "A")] * 5 + [("scratch", "ring", "B")] * 3 + [("ring", "", "B")])


def presses(files, odd=0.0, per=6, weeks=8, seed=1):
    r = random.Random(seed)
    return files("t.csv", "press,day,shift,v", [(f"P{p:02}", f"2026-{8 + w * 7 // 28:02}-{1 + w * 7 % 28 + 2:02}", "day" if i % 2 else "night", f"{r.gauss(98 + (odd if (p, w) == (7, 5) else 0), 4):.2f}")
                                                for p in range(1, 13) for w in range(weeks) for i in range(per)])


def test_a_confusion_matrix_has_both_columns_on_both_axes(answers):
    found = chart.answer(answers, SAID, picture=True)
    assert found.head == "Rows by predicted and actual: 68% of 19 have the same value in both."
    assert found.table == [["actual, by predicted", "none", "ring", "scratch", "(empty)", "All"], ["none", "8", "2", "", "", "10"], ["ring", "", "5", "", "1", "6"], ["scratch", "", "3", "", "", "3"], ["(empty)", "", "", "", "", ""], ["All", "8", "10", "", "1", "19"]]
    p = found.plot
    cells = {(p["across"][i], p["down"][j]): (n, v, t) for i, j, n, v, t in p["cells"]}
    assert cells["none", "none"] == (8, None, 0.8) and cells["ring", "scratch"] == (3, None, 1.0) and len(cells) == 5  # the share of its row, and no cell without a row
    assert p["key"] == {"two": False, "low": "0%", "high": "100% of the row's count", "plain": ""} and p["foot"] == []


def test_numbers_that_only_look_alike_are_no_square(files):
    f = files("n.csv", "hour,lane", [(h, 1 + h % 3) for h in range(24)])
    p = chart.answer(f, {"chart": "heatmap", "x": "hour", "group": "lane"}, picture=True).plot
    assert p["down"] == ["1", "2", "3"] and p["across"] == [str(h) for h in range(24)]
    g = files("d.csv", "digit,read", [(h % 10, h % 9) for h in range(90)])
    assert chart.answer(g, {"chart": "heatmap", "x": "read", "group": "digit"}, picture=True).plot["across"] == [str(h) for h in range(10)]


def test_chance_has_no_color_and_an_odd_cell_has(files):
    colored = []
    for seed in range(12):
        p = chart.answer(presses(files, seed=seed), MEANS, picture=True).plot
        colored.append(sum(c[-1] != 0 for c in [*p["cells"], *p["side"], *p["foot"]]))
    assert sum(n > 0 for n in colored) <= 3, colored  # at 3 spreads, whatever the number of cells, it would be about every fourth table and more
    p = chart.answer(presses(files, odd=-9), MEANS, picture=True).plot
    out = [(p["heads"][i], p["down"][j], t) for i, j, _, _, t in p["cells"] if t]
    assert [o[:2] for o in out] == [("Sep 7", "P07")] and out[0][2] == -1.0
    assert p["key"]["plain"].endswith("could be chance") and p["digits"] == 1 and p["across"][0].startswith("2026-08-03")


def test_one_reading_in_each_cell_says_nothing_about_chance(files):
    p = chart.answer(presses(files, per=1), MEANS, picture=True).plot
    assert p["key"]["plain"] == "" and sum(c[-1] != 0 for c in p["cells"]) > 90


@pytest.mark.parametrize(("stat", "want"), [("median", 2.5), ("min", 1), ("max", 4), ("sum", 10), ("count", 5)])
def test_every_number_of_a_cell(files, stat, want):
    f = files("s.csv", "a,b,v", [("x", "u", v) for v in (1, 2, 3, 4, "")] + [("y", "u", -7), ("y", "w", 6)])
    found = chart.answer(f, {"chart": "heatmap", "x": "a", "group": "b", "y": "v", "stat": stat}, picture=True)
    assert {(r["x"], r["g"]): r["v"] for r in found.rows}["x", "u"] == want
    p = found.plot
    if stat in ("min", "max", "sum"):  # two colors around 0, as far on both sides
        top = max(abs(r["v"]) for r in found.rows)
        assert p["key"]["two"] and all(math.isclose(t, v / top, abs_tol=2e-3) for *_, v, t in p["cells"]) and p["foot"] == [] and p["side"][0][-1] is None


def test_a_time_gets_a_step_that_fits(files):
    f = files("h.csv", "at,m,v", [(f"2026-{1 + i // 28:02}-{1 + i % 28:02} {i % 24:02}:10", f"M{i % 3}", i) for i in range(300)])
    d = {"chart": "heatmap", "x": "at", "group": "m"}
    assert chart.answer(f, d, picture=True).plot["per"] == "week"
    with pytest.raises(duck.DataError, match='at has 300 days, at most 53 fit. Take a wider "per"'):
        chart.answer(f, d | {"per": "day"})
    assert chart.answer(f, d | {"where": [["at", "<", "2026-01-20"]]}, picture=True).plot["per"] == ""


def test_what_a_heatmap_takes(files):
    known = data.table(files("k.csv", "a,b,v,day", [(f"a{i % 3}", f"b{i % 60}", i + 0.5, f"2026-01-{1 + i % 28:02}") for i in range(300)])).columns
    say = lambda **d: spec.problem({"chart": "heatmap", **d}, known)
    assert say(x="a", group="a") == "" and say(x="day", group="a", y="v", stat="median", per="week") == ""
    assert say(x="a") == '"heatmap" needs "group", a column name.' and 'about 60 different values, at most 53 fit' in say(x="a", group="b")
    assert say(x="a", group="a", stat="mean").startswith('"stat": mean needs "y"') and 'Put it on "x"' in say(x="a", group="day") and say(x="a", group="a", y="b").startswith('"y" has to be a number')


def test_the_terminal_paints_it_and_the_page_gets_the_same(files, answers):
    p = chart.answer(answers, SAID, picture=True).plot
    rows = draw.paint(p, color=False).split("\n")
    assert rows[0] == "Rows by predicted and actual" and rows[2].split() == ["none", "8", "2", "10"] and all(len(r) <= 80 for r in rows)
    wide = draw.paint(chart.answer(presses(files, weeks=16), MEANS, picture=True).plot, color=False)
    assert "more columns don't fit here" in wide and max(map(len, wide.split("\n"))) <= 80
    page = chartpage.numbers(answers, SAID)
    assert page["title"] == "Rows by predicted and actual" and page["about"] == "19 rows, 68% have the same value in both." and page["heat"]["cells"] == p["cells"]
    assert page["inside"]["test"] == "pale 0%, blue 100% of the row's count" and page["inside"]["of"] == "19 rows"


def test_a_filter_keeps_the_axes_and_a_split_shares_the_colors(files, answers):
    d = SAID | {"where": [["line", "=", "B"]]}
    p = chartfilter.numbers(answers, d)["heat"]
    assert p["across"] == p["down"] == ["none", "ring", "scratch", "(empty)"] and sum(c[2] for c in p["cells"]) == 6
    said = chartfilter.numbers(answers, SAID | {"split": "line"})
    (a, b), key = [t["heat"] for t in said["split"]["tiles"]], "100% of the row's count"
    assert a["across"] == b["across"] and a["key"]["high"] == b["key"]["high"] == key and said["inside"]["test"] == f"pale 0%, blue {key}"
    f = presses(files, odd=-9)
    tiles = [t["heat"] for t in chartfilter.numbers(f, MEANS | {"split": "shift"})["split"]["tiles"]]
    assert tiles[0]["scale"] == tiles[1]["scale"] and tiles[0]["scale"]["mid"] == pytest.approx(chart.answer(f, MEANS, picture=True).plot["scale"]["mid"])
    sums = [t["heat"] for t in chartfilter.numbers(f, MEANS | {"stat": "sum", "split": "shift"})["split"]["tiles"]]
    high = sums[0]["scale"]["high"]
    assert high == sums[1]["scale"]["high"] and all(c[4] == pytest.approx(c[3] / high, abs=2e-3) for s in sums for c in s["cells"])


def test_colors_of_charts_side_by_side_meet_around_0():
    one = lambda low, high, two, cells: {"stat": "sum", "scale": {"two": two, "low": low, "high": high}, "cells": cells}
    maps = [one(0, 4.0, False, [[0, 0, 1, 2.0, 0.5]]), one(-8.0, 8.0, True, [[0, 0, 1, -8.0, -1.0]])]
    heat.alike(maps)
    assert [m["cells"][0][4] for m in maps] == [0.25, -1.0] and all(m["key"]["two"] and m["key"]["high"] == "8" for m in maps)


def test_the_builder_offers_it_for_two_columns(files, answers):
    made = chartbuild.built(answers, {"at": {"x": "predicted", "group": "actual"}})
    assert made["kinds"]["heatmap"] == "" and made["kind"] == "bar" and chartbuild.built(answers, {"at": {"x": "predicted"}})["kinds"]["heatmap"] == "needs x and group"
    f = presses(files)
    made = chartbuild.built(f, {"at": {"x": "day", "group": "press", "y": "v"}, "kind": "heatmap"})
    assert made["per"] == "week" and made["steps"] == ["week", "month"] and made["what"] == MEANS and made["heat"]["heads"][:2] == ["Aug 3", "Aug 10"]
    assert chartbuild.built(f, {"at": {"x": "v", "group": "press"}})["kinds"]["heatmap"].endswith("values, at most 53 fit")


def test_without_a_picture_there_is_none(answers):
    assert chart.answer(answers, SAID).plot is None  # the command line paints whatever is there


def test_months_that_are_too_many_are_said(files):
    f = files("m.csv", "m,g", [(f"{2019 + i // 12}-{1 + i % 12:02}", "ab"[i % 2]) for i in range(72)])
    with pytest.raises(duck.DataError, match="m has 72 .*, at most 53 fit. Keep fewer"):
        chart.answer(f, {"chart": "heatmap", "x": "m", "group": "g"})


def test_large_sums_keep_their_digits_and_long_names_stay_apart(files):
    long = "a very long category name that goes on and on "
    f = files("l.csv", "a,b,v", [(long + "x", "u", 12345678), (long + "y", "u", 23456789)])
    found = chart.answer(f, {"chart": "heatmap", "x": "a", "group": "b", "y": "v", "stat": "sum"}, picture=True)
    assert [c[3] for c in found.plot["cells"]] == [12345678, 23456789] and len(set(found.table[0])) == 4


def test_a_filter_and_a_split_take_the_step_of_the_whole_chart(files):
    days = [(f"2026-{1 + i // 28:02}-{1 + i % 28:02}", "ab"[i % 2], "rare" if i % 40 == 3 else "often", i) for i in range(300)]
    f, d = files("r.csv", "at,m,lot,v", days), {"chart": "heatmap", "x": "at", "group": "m", "y": "v"}
    whole = chartpage.numbers(f, d)["heat"]
    some = chartfilter.numbers(f, d | {"where": [["lot", "=", "rare"]]})["heat"]
    assert whole["per"] == some["per"] == "week" and some["across"] == whole["across"]
    assert {(t["heat"]["per"], len(t["heat"]["across"])) for t in chartfilter.numbers(f, d | {"split": "lot"})["split"]["tiles"]} == {("week", len(whole["across"]))}


def test_a_split_counts_the_rows_without_a_value_too(answers):
    said = chartfilter.numbers(answers, SAID | {"split": "line"})
    assert said["inside"]["of"] == "19 rows" and sum(c[2] for t in said["split"]["tiles"] for c in t["heat"]["cells"]) == 19
