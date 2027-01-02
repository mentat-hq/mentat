"""The Chart Builder on a long table: one row per reading, each parameter like a column (src/mentat/longtable.py)."""
import csv
import io
import json
import random

import pytest
from test_chartpage import place  # noqa: F401

from mentat import chartbuild, chartfilter, chartpage, longtable
from mentat.erg import chart, columns, data, duck

NEW = {"moisture_pct": lambda r: float(r["moisture_pct"]), "hardness_n": lambda r: float(r["hardness_n"]), "count": lambda r: int(float(r["hardness_n"])) % 7}


@pytest.fixture
def long(place):  # noqa: F811
    """tablets.csv and the same readings one below the other."""
    rows = list(csv.DictReader(io.StringIO((place / "tablets.csv").read_text())))
    lines = [f"{r['batch']},{r['dryer']},{r['press']},{r['test_date']},{name},{of(r)}" for r in rows for name, of in NEW.items()]
    (place / "readings.csv").write_text("batch,dryer,press,test_date,parameter,value\n" + "\n".join(lines) + "\n")
    return place


def built(root, file="readings.csv", **msg):
    at = {p: msg.pop(p) for p in chartbuild.PLACES if p in msg}
    return json.loads(json.dumps(chartbuild.built(root / file, {"at": at, **msg})))


def test_each_parameter_stands_like_a_column(long):
    got = chartbuild.file(long / "readings.csv")
    by = {c["name"]: c for c in got["columns"]}
    assert list(by) == ["batch", "dryer", "press", "test_date", "parameter", "count", "hardness_n", "moisture_pct"] and got["long"] == 3
    one, wide = by["hardness_n"], next(c for c in chartbuild.file(long / "tablets.csv")["columns"] if c["name"] == "hardness_n")
    assert (one["low"], one["high"], one["kind"], one["of"], one["first"]) == (wide["low"], wide["high"], "number", "one", ["y", "x"])
    assert by["count"]["low"] == "0" and set(one["no"]) == {"group", "split"} and by["parameter"]["first"] == ["split"] and "split" not in by["parameter"]["no"]
    assert "long" not in chartbuild.file(long / "tablets.csv")


@pytest.mark.parametrize("at", [{"y": "hardness_n", "group": "dryer"}, {"y": "hardness_n", "group": "dryer", "x": "test_date", "where": [["press", "=", "P2"]]}, {"y": "hardness_n", "x": "test_date", "kind": "control"},
                                {"x": "moisture_pct"}, {"y": "hardness_n", "group": "dryer", "split": "press"}, {"y": "hardness_n", "where": [["hardness_n", ">=", 100]]}])
def test_its_chart_is_the_one_of_a_wide_table(long, at):
    got, wide = built(long, **at), built(long, "tablets.csv", **at)
    drop = lambda x: json.dumps({k: v for k, v in x.items() if k not in ("what", "long", "kinds")}, sort_keys=True).replace("readings.csv", "tablets.csv")
    for one in (x["line"]["dots"] for x in (got, wide) if x.get("line", {}).get("dots")):
        one["points"] = sorted(p[:3] for p in one["points"])  # a row has another number there
    assert drop(got) == drop(wide) and got["long"] == {"name": at.get("y") or at["x"], "column": "parameter", "value": "value"}
    # the description is one that mentat itself could have written, and opens the same chart again
    what = got["what"]
    assert what["where"][0] == ["parameter", "=", at.get("y") or at["x"]] and {"y": "value"}.items() <= what.items()
    table = data.table(long / "readings.csv")
    assert longtable.written(table, *longtable.taken(table, what)[1:]) == what
    per = ("" if "x" not in at else got["per"]) if got["kind"] == "trend" else None
    again = json.loads(json.dumps(chartfilter.numbers(long / "readings.csv", what, per=per)))
    assert again["title"] == got["title"] and again["inside"] == got["inside"]


def test_one_chart_for_each_compares_nothing_across_them(long):
    got = built(long, group="dryer", split="parameter")
    tiles = {t["name"]: t for t in got["split"]["tiles"]}
    assert got["title"] == "3 parameters, each with its own y axis." and got["about"] == "They are different things, so nothing is compared across them." and got["split"]["own"] and not got["inside"]["key"]
    assert got["long"]["name"] == "" and "where" not in got["what"] and next(iter(tiles)) == "hardness_n"
    alone = built(long, y="hardness_n", group="dryer")
    one = tiles["hardness_n"]
    assert one["compare"]["marks"] == alone["compare"]["marks"] != tiles["moisture_pct"]["compare"]["marks"] and "\u00d7 3 parameters" in one["inside"]["parts"][1]
    assert one["title"] == "D2 runs 5.23 or more below every other dryer in hardness_n (p < 0.001*, all 3 parameters counted)." and not any(b["apart"] for t in tiles.values() for b in t["compare"]["boxes"])
    some = {t["name"]: t for t in built(long, group="dryer", split="parameter", where=[["press", "=", "P1"]])["split"]["tiles"]}
    assert all(some[n]["compare"]["marks"] == tiles[n]["compare"]["marks"] for n in tiles)  # a filter moves no axis
    for kind in ("line", "bar", "control", "scatter"):
        assert len(built(long, x="test_date", split="parameter", kind=kind)["split"]["tiles"]) == 3, kind
    spread = {t["name"]: t["histogram"] for t in built(long, split="parameter")["split"]["tiles"]}
    assert spread["hardness_n"]["marks"] != spread["moisture_pct"]["marks"]


def test_one_parameter_at_a_time(long):
    for at in ({"y": "hardness_n", "x": "moisture_pct"}, {"y": "hardness_n", "split": "parameter"}):
        with pytest.raises(duck.DataError, match="one parameter at a time"):
            built(long, **at)
    with pytest.raises(duck.DataError, match="no column weight"):
        built(long, y="weight")
    ask = {"where": [["dryer", "=", "D2"]], "cards": [{"column": "press"}]}
    one, every = (chartfilter.counted(long / "readings.csv", ask | more) for more in ({"take": "hardness_n"}, {}))
    assert one["of"] == 400 and every["of"] == 1200 and [3 * n for _, n in one["cards"]["press"]["values"]] == [n for _, n in every["cards"]["press"]["values"]]


def test_names_that_are_columns_too_numbers_and_two_units(place):  # noqa: F811
    of = {101: ("V", 1), 102: ("nm", 400), 103: ("%", 5)}
    (place / "codes.csv").write_text("lot,tool,test_no,result,unit\n" + "\n".join(f"L{i},{'AB'[i % 2]},{p},{size * (1 + i % 9 / 50)},{'mV' if p == 101 and i % 2 else u}" for i in range(90) for p, (u, size) in of.items()))
    table = data.table(place / "codes.csv")
    assert list(longtable.parameters(table)) == ["test_no 101", "test_no 102", "test_no 103"]
    got = built(place, "codes.csv", y="test_no 101", group="tool")
    assert got["what"]["where"] == [["test_no", "=", 101.0]] and "in test_no 101" in got["title"] and got["about"].endswith("Its readings come in 2 units, and nothing converts them.")
    (place / "names.csv").write_text("lot,parameter,value\n" + "\n".join(f"L{i},{p},{size + i % 7}" for i in range(60) for p, size in (("Lot", 1), ("value", 500))))
    assert list(longtable.parameters(data.table(place / "names.csv"))) == ["Lot (parameter)", "value (parameter)"]
    assert built(place, "names.csv", y="Lot (parameter)")["rows"] == 60


def test_a_chart_of_an_answer_opens_with_its_parameter(long):
    what = {"chart": "compare", "y": "value", "group": "dryer", "where": [["parameter", "in", ["hardness_n"]], ["value", ">", 80]]}
    table = data.table(long / "readings.csv")
    one, then, name = longtable.taken(table, what)
    assert name == "hardness_n" and then == {"chart": "compare", "y": "hardness_n", "group": "dryer", "where": [["hardness_n", ">", 80]]} and one.rows == 400 and not one.tall
    for other in (what | {"where": [["parameter", "in", ["hardness_n", "count"]]]}, what | {"group": "parameter"}, {"chart": "bar", "x": "dryer"}):
        assert longtable.taken(table, other) == (table, other, "")
    assert chartpage.BUILDS >= what.keys()


def test_what_a_split_by_parameter_leaves_out_and_says(place):  # noqa: F811
    of = {101: ("V", 1), 102: ("nm", 400), 103: ("%", 5)}
    rows = [f"L{i},{'AB'[i % 2]},{p},{size * (1 + i % 9 / 50)},{'mV' if p == 101 and i % 2 else u}" for i in range(90) for p, (u, size) in of.items()]
    (place / "codes.csv").write_text("lot,tool,test_no,result,unit\n" + "\n".join([*rows, *(f"L{i},A,,7.{i},V" for i in range(9))]))
    got = built(place, "codes.csv", group="tool", split="test_no")
    assert got["title"].startswith("3 parameters") and len(got["split"]["tiles"]) == 3 and "\u00d7 3 parameters" in got["split"]["tiles"][0]["inside"]["parts"][1]
    assert got["about"].endswith(" test_no 101's readings come in 2 units, and nothing converts them.")
    assert [t["name"].endswith("101") for t in got["split"]["tiles"]] == [t.get("about", "").endswith("Its readings come in 2 units, and nothing converts them.") for t in got["split"]["tiles"]]


def test_several_numbers_in_a_row_stay_columns(place):  # noqa: F811
    (place / "two.csv").write_text("lot,tool,parameter,avg,sigma\n" + "\n".join(f"L{i},{'AB'[i % 2]},{p},{size * (1 + i % 7 / 100):.5g},{size * (1 + i % 5) / 200:.5g}" for i in range(60) for p, size in (("thick", 400), ("volt", 1.2), ("leak", 0.03), ("res", 12000))))
    table = data.table(place / "two.csv")
    assert len(table.tall.value) == 2 and not longtable.parameters(table) and "long" not in chartbuild.file(place / "two.csv")
    assert built(place, "two.csv", y="sigma", group="tool", where=[["parameter", "=", "thick"]])["what"]["y"] == "sigma"


def test_only_the_most_frequent_are_listed(long, monkeypatch):
    monkeypatch.setattr(longtable, "MOST", 2)
    longtable._listed.clear()
    got, table = chartbuild.file(long / "readings.csv"), data.table(long / "readings.csv")
    assert got["long"] == 3 and sum(c.get("of") == "one" for c in got["columns"]) == 2
    what = {"chart": "histogram", "y": "value", "where": [["parameter", "=", "moisture_pct"]]}
    opens = lambda w: longtable.opens(table, w, longtable.taken(table, w)[2])
    assert not opens(what) and opens(what | {"where": [["parameter", "=", "count"]]}) and not opens({"chart": "compare", "y": "value", "group": "parameter"}) and opens({"chart": "bar", "x": "dryer"})
    longtable._listed.clear()


@pytest.fixture
def sampled(place):  # noqa: F811
    """Thickness on all 320 wafers, doping on 16 of them at four sites each: its 64 readings are no 64 wafers. doping.csv holds only those rows."""
    rng, level = random.Random(3), {}
    for i in range(320):
        level[f"W{i:03}"] = rng.gauss(0, 1)
    tool = {w: f"T{1 + i % 4}" for i, w in enumerate(level)}
    some = [w for w in level if tool[w] in ("T1", "T2")][:16]
    doped = [f"{w},{tool[w]},{2 if i < 8 else 3},{site},doping,{50 + level[w] + (tool[w] == 'T2') * 0.9 + rng.gauss(0, 0.2):.4f}" for i, w in enumerate(some) for site in range(1, 5)]
    thick = [f"{w},{tool[w]},{1 + i % 3},{site},thickness,{400 + level[w] * 5 + rng.gauss(0, 1):.3f}" for i, w in enumerate(level) for site in (1, 2)]
    head = "wafer,tool,chamber,site,parameter,value\n"
    (place / "sampled.csv").write_text(head + "\n".join(thick + doped) + "\n")
    (place / "doping.csv").write_text(head.replace("parameter,value", "doping") + "\n".join(line.replace(",doping,", ",") for line in doped) + "\n")
    return place


def test_repeated_readings_of_a_parameter_that_few_units_have_arent_independent(sampled):
    """What holds readings together was looked for with the whole table's number of wafers, so 64 readings of 16 wafers counted as 64."""
    what = {"chart": "compare", "y": "value", "group": "tool", "where": [["parameter", "=", "doping"]]}
    chat = chart.answer(data.table(sampled / "sampled.csv"), what).test
    got, alone = built(sampled, "sampled.csv", y="doping", group="tool"), built(sampled, "doping.csv", y="doping", group="tool")
    assert chat.of == "points" and sum(chat.counts.values()) == 16 and chat.p > 0.05
    assert got["title"] == alone["title"] and got["inside"]["key"] == alone["inside"]["key"] and not got["inside"]["sure"] and chart.chance(chat.p) in got["inside"]["key"]
    tile = next(t for t in built(sampled, "sampled.csv", group="tool", split="parameter")["split"]["tiles"] if t["name"] == "doping")
    assert not tile["inside"]["sure"]


def test_a_parameters_columns_say_what_its_own_rows_hold(sampled):
    full, alone = data.table(sampled / "sampled.csv"), data.table(sampled / "doping.csv")
    mine = longtable.of(full, "doping")
    assert mine.columns["doping"].low == alone.columns["doping"].low and mine.columns["doping"].values is None
    for name in ("tool", "chamber", "site"):
        a, b = mine.columns[name], alone.columns[name]
        assert (a.different, a.empty, a.low, a.high, a.values) == (b.different, b.empty, b.low, b.high, b.values), name
    assert mine.columns["wafer"].different < 20 < full.columns["wafer"].different and mine.columns["tool"].values == ["T1", "T2"] and full.columns["tool"].different == 4
    # two groups and both kept: no choice was made, so p isn't multiplied
    both = built(sampled, "sampled.csv", y="doping", group="tool", where=[["tool", "in", ["T1", "T2"]]])
    assert both["inside"]["key"] == built(sampled, "doping.csv", y="doping", group="tool", where=[["tool", "in", ["T1", "T2"]]])["inside"]["key"]


def test_a_filter_may_name_what_only_other_parameters_have(sampled):
    """It stays when another parameter goes on y."""
    got = built(sampled, "sampled.csv", y="doping", where=[["tool", "in", ["T1", "T4"]]])
    assert got["rows"] == 32 and not got.get("why")
    for where in ([["tool", "=", "T4"]], [["chamber", "=", 1]]):
        none = built(sampled, "sampled.csv", y="doping", where=where)
        assert none["rows"] == 0 and "where" not in none.get("why", "")
    with pytest.raises(duck.DataError, match="never is"):
        built(sampled, "sampled.csv", y="doping", where=[["tool", "=", "T9"]])


def test_empty_cells_among_a_parameters_rows(place, monkeypatch):  # noqa: F811
    rows = ["wafer,tool,chamber,operator,parameter,value"]
    for i in range(60):
        rows += [f"W{i:03},T{1 + i % 2},{1 + i % 2},{'' if i == 7 else f'op{i % 3}'},thickness,{400 + i % 7 + s}" for s in range(3)]
        rows += [f"W{i:03},T{1 + i % 2},{'' if i == 5 else 1 + i % 2},op{i % 3},doping,{50 + i % 5 + s}" for s in range(3)]
    (place / "gaps.csv").write_text("\n".join(rows) + "\n")
    table = data.table(place / "gaps.csv")
    monkeypatch.setattr(columns, "parts", lambda asks: list(asks))  # a question for each column, as in a very wide table
    doping, thickness = (longtable.of(table, name).columns for name in ("doping", "thickness"))
    assert (doping["chamber"].empty, doping["operator"].empty, thickness["chamber"].empty, thickness["operator"].empty) == (3, 0, 0, 3)
    assert doping["chamber"].values == ["1", "2"] and thickness["operator"].values == ["op0", "op1", "op2"]
    for at in ({"y": "doping"}, {"y": "thickness"}, {"split": "parameter"}):
        assert not built(place, "gaps.csv", group="tool", **at).get("why")
    assert built(place, "gaps.csv", y="doping", where=[["operator", "=", "op1"]])["rows"] == 60
    assert chartfilter.counted(place / "gaps.csv", {"take": "doping", "cards": [{"column": "operator"}]})["of"] == 180


def test_split_by_parameter_counts_the_choices_of_the_whole_table(sampled):
    """Never fewer than one parameter's own, so its p is never too small."""
    got = built(sampled, "sampled.csv", group="tool", split="parameter", where=[["tool", "in", ["T1", "T2"]]])
    assert "6 pairs" in got["inside"]["parts"][0]


@pytest.mark.parametrize("seed", range(6))
def test_any_parameter_gives_what_its_rows_give_as_a_file(place, seed):  # noqa: F811
    rng = random.Random(seed)
    units, sites, tools, share = rng.choice([60, 200]), rng.choice([2, 5]), rng.choice([2, 3]), rng.choice([0.1, 0.3, 0.6])
    level, holder = [rng.gauss(0, 1) for _ in range(units)], rng.choice(["wafer", "batch", "lot"])
    head, rows, mine = f"{holder},tool,shift,parameter,value\n", [], []
    for i in range(units):
        first = f"{'' if rng.random() < 0.05 else f'U{i}'},T{i % tools},{'day' if i // tools % 2 else 'night'}"
        rows += [f"{first},thickness,{400 + level[i] + rng.gauss(0, 1):.3f}"] * 2
        if i < max(12, share * units):
            mine += [f"{first},doping,{5 + level[i] + rng.gauss(0, 0.3):.3f}" for _ in range(sites)]
    (place / "all.csv").write_text(head + "\n".join(rows + mine) + "\n")
    (place / "one.csv").write_text(head.replace("parameter,value", "doping") + "\n".join(r.replace(",doping,", ",") for r in mine) + "\n")
    for at in ({}, {"where": [["shift", "=", "day"]]}, {"where": [["tool", "in", ["T0", "T1"]]]}, {"split": "shift"}):
        a, b = (built(place, f, y="doping", group="tool", **at) for f in ("all.csv", "one.csv"))
        assert (a["title"], a["inside"]["key"], [t["title"] for t in a.get("split", {}).get("tiles", [])]) == (b["title"], b["inside"]["key"], [t["title"] for t in b.get("split", {}).get("tiles", [])]), at


def test_long_numeric_parameter_codes_keep_units_and_survive_json(place):  # noqa: F811
    rows = ["L0,A,,5.0,V"]
    for i in range(30):
        rows.append(f"L{i},{'AB'[i % 2]},100000000000000000,{10.0 + i % 3},V")
        rows.append(f"L{i},{'AB'[i % 2]},100000000000000001,{900.0 + i % 3},{'mV' if i == 0 else 'nm'}")
        rows.append(f"L{i},{'AB'[i % 2]},42,{50.0 + i % 3},V")
    (place / "serialparam.csv").write_text("lot,tool,test_no,result,unit\n" + "\n".join(rows) + "\n")
    small = built(place, "serialparam.csv", y="test_no 42", group="tool")
    assert small["what"]["where"] == [["test_no", "=", 42]] and small["rows"] == 30
    big = built(place, "serialparam.csv", y="test_no 100000000000000001", group="tool")
    assert big["what"]["where"] == [["test_no", "=", "100000000000000001"]] and "2 units" in big["about"]
    reopened = chartfilter.numbers(place / "serialparam.csv", big["what"])
    assert sum(b["n"] for b in reopened["compare"]["boxes"]) == 30 and min(b["ends"][0] for b in reopened["compare"]["boxes"]) >= 900.0


def test_many_parameter_codes_kept_as_decimals_open(place):  # noqa: F811
    to = place / "codes.parquet"
    duck.query(f"COPY (SELECT (100 + i % 80)::DOUBLE AS test_no, (i % 2) * 100.0 + (i % 80) * 50.0 + (i % 5) * 0.1 AS result, CASE WHEN i % 2 = 0 THEN 'V' ELSE 'mV' END AS unit FROM range(800) t(i)) TO {duck.text(to)} (FORMAT parquet)", write=to)
    got = chartbuild.file(to)
    assert got["rows"] == 800 and got["long"] == 80
