"""The Chart Builder on a long table: one row per reading, each parameter like a column (src/mentat/longtable.py)."""
import csv
import io
import json

import pytest
from test_chartpage import place  # noqa: F401

from mentat import chartbuild, chartfilter, chartpage, longtable
from mentat.erg import data, duck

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
