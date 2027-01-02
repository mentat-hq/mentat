"""One chart for each value of a column (src/mentat/chartsplit.py): each is the chart that a filter on that value would draw, on the axes of the whole, and its p counts the others."""
import json
import random
import re
import sys
import threading
import time

import pytest
from test_chartbuild import drawn
from test_chartpage import place  # noqa: F401

from mentat import chartbuild, chartfilter
from mentat.erg import chart, duck, stats, together

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
TREND = {"y": "hardness_n", "x": "test_date", "group": "dryer", "course": True}  # the date draws the course, the test is over all readings


def built(root, file="tablets.csv", **msg):
    at = {p: msg.pop(p) for p in chartbuild.PLACES if p in msg}  # the rest is what the page sends beside them
    return json.loads(json.dumps(chartbuild.built(root / file, {"at": at, **msg})))


def names(got):
    return [t["name"] for t in got["split"]["tiles"]]


def chance(raw, n=1):
    return chart.chance(min(1, raw * n)) if raw * n < 0.995 else "p > 0.99"


def test_each_one_is_the_chart_of_its_value_and_its_p_counts_the_others(place):  # noqa: F811
    got = built(place, **TREND, split="press")
    assert names(got) == ["P2", "P3", "P1", "P4"] and got["title"] == "D2 runs 5.25 or more below every other dryer in hardness_n within the same press (p < 0.001*)."
    raw = {}
    for t in got["split"]["tiles"]:
        one = built(place, **TREND, where=[["press", "=", t["name"]]])
        medians = lambda c: {b["name"]: (b["n"], b["box"]) for b in c["compare"]["boxes"]}
        assert medians(t) == medians(one) and t["line"]["lines"] == one["line"]["lines"] and t["line"]["dots"] == one["line"]["dots"]
        raw[t["name"]] = chart.answer(place / "tablets.csv", {"chart": "compare", "y": "hardness_n", "group": "dryer", "where": [["press", "=", t["name"]]]}).test.p
        assert t["say"].rstrip("*") == chance(raw[t["name"]], 4) == t["inside"]["key"].rstrip("*") and t["say"].rstrip("*") in t["title"]
        assert t["sure"] == t["say"].endswith("*") == (raw[t["name"]] * 4 < stats.LIMIT) == t["inside"]["sure"]
        assert f"all 4 presses {'counted' if t['sure'] else 'are counted'}" in t["title"] and t["inside"]["parts"][1].startswith("p \u00d7 4 presses, alone ")
    assert sorted(raw, key=raw.get) == names(got)
    assert not any(b["apart"] for t in got["split"]["tiles"] if not t["sure"] for b in t["compare"]["boxes"])  # what isn't clear isn't marked
    assert got["inside"]["parts"] == ["p in each chart \u00d7 4 presses", "most significant first"] and got["inside"]["key"] == "all presses p < 0.001*" and got["inside"]["of"] == "400 readings"


def test_all_have_the_same_axes_and_places(place):  # noqa: F811
    whole = built(place, **TREND)
    tiles = built(place, **TREND, split="press")["split"]["tiles"]
    assert all(t["compare"]["marks"] == whole["compare"]["marks"] and t["line"]["ends"] == whole["line"]["ends"] and sorted(t["compare"]["names"]) == ["D1", "D2", "D3"] for t in tiles)
    (place / "gaps.csv").write_text("v,at,g,s\n" + "\n".join(f"{i % 7 + 20 * (i % 3)},2026-0{1 + i % 5}-1{i % 9},{'abc'[i % 3 if i % 2 else 0]},{'xy'[i % 2]}" for i in range(200)))
    for kind, at in (("histogram", {"y": "v", "group": "g"}), ("bar", {"y": "v", "x": "g"}), ("scatter", {"y": "v", "x": "at"}), ("line", {"y": "v", "x": "at"}), ("control", {"y": "v", "x": "at"})):
        x, y = (t[{"bar": "bars"}.get(kind, kind)] for t in built(place, "gaps.csv", kind=kind, split="s", **at)["split"]["tiles"])
        if kind == "histogram":
            assert [g["name"] for g in x["groups"]] == [g["name"] for g in y["groups"]] == ["a", "b", "c"] and x["most"] == y["most"] and (x["start"], x["width"], x["marks"]) == (y["start"], y["width"], y["marks"])
            assert sorted(g["n"] for one in (x, y) for g in one["groups"])[:2] == [0, 0]
        elif kind == "bar":
            assert x["names"] == y["names"] and set(x["names"]) == {"a", "b", "c"} and x["ends"] == y["ends"] and len(x["bars"]) < 3
        elif kind == "control":
            assert x["panels"][0]["planes"][0]["ends"] == y["panels"][0]["planes"][0]["ends"]
        else:
            assert x["marks"] == y["marks"] and x["ends" if kind == "line" else "across"] == y["ends" if kind == "line" else "across"]


@pytest.mark.parametrize(("at", "kinds"), [
    (TREND, "trend line scatter heatmap"), ({"y": "hardness_n", "x": "test_date"}, "line scatter control"), ({"y": "hardness_n"}, "histogram"), ({"y": "hardness_n", "x": "moisture_pct", "group": "dryer"}, "scatter"),
    ({"x": "dryer"}, "bar"), ({"y": "hardness_n", "x": "dryer"}, "trend bar"), ({"y": "hardness_n", "group": "dryer"}, "trend histogram bar")])
def test_what_fits_without_the_split_fits_with_it(place, at, kinds):  # noqa: F811
    got = built(place, **at, split="press")
    assert [k for k, why in got["kinds"].items() if not why and (k != "bar" or "bar" in kinds)] == kinds.split()
    for kind in kinds.split():
        one = built(place, **at, split="press", kind=kind)
        assert one["kind"] == kind and len(one["split"]["tiles"]) == 4 and all(drawn(t) and t["title"] and "why" not in t for t in one["split"]["tiles"]) and not drawn(one)
        again = json.loads(json.dumps(chartfilter.numbers(place / "tablets.csv", one["what"], per=(one["per"] or "") if kind == "trend" else None)))
        assert again["split"] == one["split"] and again["title"] == one["title"]  # its description opens the same charts


def test_dates_keep_their_order_and_have_steps(place):  # noqa: F811
    got = built(place, y="hardness_n", group="dryer", split="test_date")
    assert got["split"]["by"] == "week" and got["split"]["units"] == ["week", "month"] and len(names(got)) == 17 and names(got)[:3] == ["Aug 3", "Aug 10", "Aug 17"]
    assert not got["split"]["sort"]["can"] and got["inside"]["parts"] == ["p in each chart \u00d7 16 weeks"] and "1 week with fewer than 5 readings" in got["about"]
    [few] = [t for t in got["split"]["tiles"] if t["say"] == "too few to compare"]
    assert not few["sure"] and not few["inside"]["key"] and few["title"].startswith("Too few readings to compare in the week from ")
    got = built(place, y="hardness_n", group="dryer", split="test_date", by="month")
    assert names(got) == ["Aug", "Sep", "Oct", "Nov"] and sum(int(t["n"].split()[0]) for t in got["split"]["tiles"]) == 400


def test_the_order_of_the_column_can_be_had_too(place):  # noqa: F811
    got = built(place, **TREND, split="press", sort="own")
    assert names(got) == ["P1", "P2", "P3", "P4"] and got["split"]["sort"] == {"can": True, "on": False, "own": False, "says": "Most significant first"} and got["inside"]["parts"] == ["p in each chart \u00d7 4 presses"]
    assert {t["name"]: t["say"] for t in got["split"]["tiles"]} == {t["name"]: t["say"] for t in built(place, **TREND, split="press")["split"]["tiles"]}


def test_a_filter_hides_charts_but_not_that_they_were_looked_at(place):  # noqa: F811
    whole = {t["name"]: t["say"] for t in built(place, **TREND, split="press")["split"]["tiles"]}
    got = built(place, **TREND, split="press", where=[["press", "in", ["P2", "P4"]]])
    assert {t["name"]: t["say"] for t in got["split"]["tiles"]} == {n: whole[n] for n in ("P2", "P4")} and "2 presses have no rows left." in got["about"]
    assert got["inside"]["key"] == "" and "*" not in got["title"] and "No one test for the presses that were picked" in got["about"]  # those two were picked after a look
    got = built(place, **TREND, split="press", where=[["dryer", "in", ["D1", "D2"]]])  # two of three dryers, picked after a look: three pairs
    assert got["inside"]["parts"][0] == "p in each chart \u00d7 3 pairs \u00d7 4 presses"
    got = built(place, **TREND, split="press", where=[["hardness_n", ">", 90]])
    assert not any(t["say"] for t in got["split"]["tiles"]) and "so nothing is compared" in got["about"]
    assert built(place, **TREND, split="press", where=[["moisture_pct", ">", 90]])["why"] == "No row fits all of these filters."


def test_odd_names_and_empty_cells_have_a_chart_too(place):  # noqa: F811
    random.seed(3)
    odd = ["it's", 'say "x"', "a;b", "100%", "", "[a]*", "\u00fc 2"]
    (place / "odd.csv").write_text('"the group","v","who\'s"\n' + "\n".join(",".join('"' + str(x).replace('"', '""') + '"' for x in (random.choice("pq"), round(random.gauss(5, 1), 3), odd[i % 7])) for i in range(210)))
    got = built(place, "odd.csv", y="v", group="the group", split="who's")
    assert sorted(names(got)) == sorted(["(empty)", "who's 100%", *(n for n in odd if n not in ("", "100%"))]) and all(t["n"] == "30 readings" for t in got["split"]["tiles"]) and got["inside"]["parts"][0] == "p in each chart \u00d7 7 values of who's"
    (place / "step.csv").write_text("v,g,step\n" + "\n".join(f"{i % 11 + (i % 2) * (i % 3)},{'ab'[i % 2]},{[1, 2, 10][i % 3]}" for i in range(240)))
    got = built(place, "step.csv", y="v", group="g", split="step")  # numbers have an order of their own
    assert [re.search(r"\d+", n)[0] for n in names(got)] == ["1", "2", "10"] and not got["split"]["sort"]["can"]


def test_long_codes_stay_apart(place):  # noqa: F811
    (place / "codes.csv").write_text("v,g,tool\n" + "\n".join(f"{i % 11 + (i % 2)},{'ab'[i // 4 % 2]},{2026001 + i % 4}" for i in range(400)))
    got = built(place, "codes.csv", y="v", group="g", split="tool")
    assert [t["n"] for t in got["split"]["tiles"]] == ["100 readings"] * 4 and got["inside"]["parts"][0] == "p in each chart \u00d7 4 tools" and got["inside"]["of"] == "400 readings"


def test_lines_of_groups_are_all_counted_and_keep_their_colors(place):  # noqa: F811
    at = {"y": "hardness_n", "x": "moisture_pct", "group": "dryer", "split": "press"}
    whole = {t["name"]: t["inside"]["r"] for t in built(place, **at)["split"]["tiles"]}
    got = built(place, **at, where=[["dryer", "in", ["D1", "D2"]]])
    assert got["inside"]["parts"][0] == "p in each chart \u00d7 12 groups" and all(t["inside"]["r"][g] == r for t in got["split"]["tiles"] for g, r in whole[t["name"]].items() if g != "D3")
    (place / "six.csv").write_text("v,w,g,s\n" + "\n".join(f"{i % 13},{i % 17},{f'T{(i * i) % 6}' if i % 5 else ''},{'xy'[i % 2]}" for i in range(400)))
    x, y = built(place, "six.csv", kind="scatter", y="v", x="w", group="g", split="s")["split"]["tiles"]
    assert x["scatter"]["names"] == y["scatter"]["names"] and "(empty)" in x["scatter"]["names"] and x["inside"]["parts"][1].startswith(f"p \u00d7 {len(x['inside']['r']) + len(y['inside']['r'])} groups")
    rows = (place / "six.csv").read_text().splitlines()[1:]
    for v, w, g, _ in x["scatter"]["dots"]["points"]:
        assert g == len(x["scatter"]["names"]) or any(r.startswith(f"{w:g},{v:g},{x['scatter']['names'][g].replace('(empty)', '')},") for r in rows)


def test_one_that_cannot_be_drawn_is_told(place):  # noqa: F811
    (place / "lost.csv").write_text("v,g,s\n" + "\n".join(f"{i % 11},{'ab'[i % 2] if i % 3 else ''},s{i % 3}" for i in range(300)))
    got = built(place, "lost.csv", y="v", group="g", split="s")
    assert sorted(names(got)) == ["s1", "s2"] and got["about"].endswith(" in 2 of 2 values of s. s0 can't be drawn: No row has both v and g under these filters.")
    got = built(place, y="hardness_n", group="dryer", split="press", where=[["dryer", "=", "D2"]])
    assert all("Too few" not in t["title"] and not t["say"] for t in got["split"]["tiles"]) and "too few" not in got["title"] + got["about"]


def test_noise_in_many_charts_is_seldom_significant(place):  # noqa: F811
    random.seed(11)
    (place / "noise.csv").write_text("v,g,s\n" + "\n".join(f"{random.gauss(0, 1):.4f},{random.choice('abc')},s{i % 24}" for i in range(2400)))
    got = built(place, "noise.csv", y="v", group="g", split="s")
    raw = [float(re.search(r"alone (?:< )?([\d.]+)", t["inside"]["parts"][1])[1]) for t in got["split"]["tiles"]]
    assert len(raw) == 24 and raw == sorted(raw) and not any(t["sure"] for t in got["split"]["tiles"])


def test_what_they_ask_together_goes_to_one_duckdb(tmp_path, monkeypatch, duckdb):
    started, query = [], duck.query
    monkeypatch.setattr(together.duck, "query", lambda *a, **k: started.append(duck.INSTEAD.get()) or query(*a, **k))

    def job(n):
        [one] = query(f"SELECT {n} AS n")
        if n == 2:
            query("SELECT nothing FROM nowhere")
        two, three = query([f"SELECT {n + one[0]['n']} AS n;", "SELECT 1 AS n WHERE false;"])
        assert three == []
        return two[0]["n"]
    got = together.run([lambda n=n: job(n) for n in range(5)])
    assert got[:2] + got[3:] == [0, 2, 6, 8] and isinstance(got[2], duck.DataError)
    assert started.count(None) <= 1 + 1 + 5 and duck.INSTEAD.get() is None  # the one that fails has the others asked by themselves, once
    with pytest.raises(ZeroDivisionError):
        together.run([lambda: 1 / 0, lambda: job(1)])
    monkeypatch.setattr(together.duck, "query", lambda *a, **k: 1 / 0 if duck.INSTEAD.get() is None else query(*a, **k))
    before = threading.active_count()
    with pytest.raises(ZeroDivisionError):  # what breaks the run itself leaves nobody waiting
        together.run([lambda: query("SELECT 1 AS n"), lambda: query("SELECT 2 AS n")])
    for _ in range(50):
        if threading.active_count() > before:
            time.sleep(0.02)
    assert threading.active_count() <= before
    monkeypatch.setattr(together.duck, "query", query)
    stop = threading.Event()
    with pytest.raises(duck.DataError):
        together.run([lambda: stop.set() or job(1), lambda: job(3)], stop.is_set)


def test_split_histograms_draw_the_same_groups_with_their_real_counts(place):  # noqa: F811
    """Each chart drew its own six largest, so a group that only another one drew had "0 readings" beside it."""
    sizes = {"Day": (20, 20, 20, 20, 20, 20, 15), "Night": (20, 20, 20, 20, 20, 10, 30), "Late": (0, 0, 0, 0, 0, 9, 0)}
    (place / "h.csv").write_text("shift,tool,v\n" + "\n".join(f"{s},T{t},{50 + i % 7}" for s, ns in sizes.items() for t, n in enumerate(ns, 1) for i in range(n)) + "\n")
    tiles = {t["name"]: t["histogram"] for t in built(place, "h.csv", y="v", group="tool", split="shift", kind="histogram")["split"]["tiles"]}
    for s, h in tiles.items():  # T6 is the smallest of all seven
        assert [(g["name"], g["n"], sum(g["counts"])) for g in h["groups"]] == [(f"T{t}", n, n) for t, n in enumerate(sizes[s], 1) if t != 6], s
        assert h["left_out"] == 1 and len({len(g["counts"]) for g in h["groups"]}) == 1


@pytest.mark.parametrize("x, first, second, order", [("step", "1 3 10", "10 1 2 3", "1 2 3 10"), ("day", "2026-02-23 2026-03-09", "2026-03-02 2026-03-09", "2026-02-23 2026-03-02 2026-03-09"),
                                                     ("grade", "high low", "medium low high", "low medium high"), ("tool", "B C", "A B C", "B C A")])
def test_split_bars_stand_in_the_order_of_x(place, x, first, second, order):  # noqa: F811
    """A value that the first chart lacks stood last. Plain words have no order: there the first chart's stands, the highest first."""
    rows = [f"{press},{v},{g},{50 - 10 * i + k}" for press, its in (("P1", first), ("P2", second)) for i, v in enumerate(its.split()) for g in ("G2", "G1") for k in range(4)]
    (place / "b.csv").write_text(f"press,{x},gas,v\n" + "\n".join(rows) + "\n")
    alone = built(place, "b.csv", x=x, y="v", split="press", kind="bar")["split"]["tiles"]
    assert all(t["bars"]["names"] == order.split() for t in alone)
    if x != "tool":
        both = built(place, "b.csv", x=x, y="v", group="gas", split="press", kind="bar")["split"]["tiles"]
        assert both[0]["bars"]["names"] == [f"{v} {g}" for v in order.split() for g in ("G1", "G2")]


def test_split_keeps_small_and_18_digit_numbers_sorted_with_gaps_and_ties(place):  # noqa: F811
    rows = [",A,5"]
    for i in range(20):
        rows.append(f"100000000000000001,{'AB'[i % 2]},10")
        rows.append(f"99999999999999999,{'AB'[i % 2]},10")
        rows.append(f"100000000000000000,A,50")
    (place / "mixed_ids.csv").write_text("tool,g,v\n" + "\n".join(rows) + "\n")
    got = built(place, "mixed_ids.csv", y="v", group="g", split="tool")
    assert [(t["name"], t["n"]) for t in got["split"]["tiles"]] == [
        ("tool 99999999999999999", "20 readings"),
        ("tool 100000000000000000", "20 readings"),
        ("tool 100000000000000001", "20 readings"),
    ]
