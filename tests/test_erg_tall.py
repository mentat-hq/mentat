"""Tall tables (src/mentat/erg/tall.py): mentat finds the column that says what was measured, and never puts several of them in one test."""
import random
import sys

import pytest

from mentat.erg import chart, data, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
SIZES = {"Vth": (0.45, 0.02, "V"), "Ileak": (3e-9, 1e-9, "A"), "Rs": (120, 5, "ohm"), "Thickness": (45, 0.6, "nm")}


@pytest.fixture
def table(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def make(head, rows):
        f = tmp_path / "tall.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return f
    return make


def readings(sizes=SIZES, unit=True, names=None, seed=1):
    r = random.Random(seed)
    return [[f"L{lot}", w, d, f"T{lot % 3}", (names or {}).get(p, p), f"{r.gauss(m, s):.4g}", *([u] if unit else [])]
            for lot in range(8) for w in range(1, 4) for d in range(1, 6) for p, (m, s, u) in sizes.items()]


@pytest.mark.parametrize("parameter, value, unit, names", [
    ("parameter", "value", "unit", None), ("TEST_NAME", "RESULT", "", None), ("Characteristic", "Measurement", "", None), ("test_name", "mV", "", None), ("TESTNAME", "mean_mV", "", None), ("indicator", "value", "", None), ("param_no", "mV", "", {"Vth": 1001, "Ileak": 1002, "Rs": 2001, "Thickness": 2002}),
    ("kpi", "value", "UOM", None), ("sensor", "reading", "", None), ("test_num", "meas_value", "", {"Vth": 1001, "Ileak": 1002, "Rs": 2001, "Thickness": 2002})])
def test_several_parameters_never_share_a_test(table, parameter, value, unit, names):
    f = table(f"lot,wafer,die,tool,{parameter},{value}{',' + unit if unit else ''}", readings(unit=bool(unit), names=names))
    one = data.table(f).tall
    assert (one.parameter, one.value, one.many, one.by) == (parameter, [value], 4, ["lot", "wafer", "die"])
    for d in ({"group": "tool"}, {"group": parameter}, {"group": "tool", "where": [["lot", "!=", "L1"]]}, {"group": "tool", "where": [[parameter, "in", list((names or SIZES).values() if names else SIZES)[:2]]]}):
        with pytest.raises(duck.DataError, match="can't share a chart or a test"):
            chart.answer(f, {"chart": "compare", "y": value, **d})
    keep = names["Vth"] if names else "Vth"
    assert "p = " in chart.answer(f, {"chart": "compare", "y": value, "group": "tool", "unit": "reading", "where": [[parameter, "=", keep]]}).text()
    assert f'"{parameter}" says what was measured' in chart.answer(f).text()


def test_the_error_holds_a_filter_that_works(table):
    f = table("lot,wafer,die,tool,parameter,value,unit", readings())
    with pytest.raises(duck.DataError, match=r'4 different things, "parameter" says which: Ileak, Rs, Thickness, Vth\..*"where": \[\["parameter", "=", "Ileak"\]\]'):
        chart.answer(f, {"chart": "histogram", "y": "value"})
    assert "Ileak" in chart.answer(f, {"chart": "bar", "x": "parameter"}).text()


def test_parameters_of_one_size_may_stand_side_by_side(table):
    f = table("lot,wafer,die,tool,parameter,value", readings({f"Zone{i}": (350, 2, "C") for i in range(4)}, unit=False))
    assert data.table(f).tall.sure
    assert "p = " in chart.answer(f, {"chart": "compare", "y": "value", "group": "parameter", "unit": "reading"}).text()
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, {"chart": "compare", "y": "value", "group": "tool"})


@pytest.mark.parametrize("head, cells, group", [
    ("time,shift,channel,reading", lambda r, i: [f"2026-01-{1 + i // 20:02}", "AB"[i % 2], f"CH{i % 4}", f"{r.gauss(65 if i % 4 == 3 else 50, 1):.2f}"], "channel"),
    ("order_id,item,region,qty,price", lambda r, i: [i, f"I{i % 9}", ["north", "south"][i // 9 % 2], 1 + i % 5, f"{[2, 5, 9, 20, 45, 80, 150, 300, 520][i % 9] * r.uniform(.8, 1.2):.2f}"], "region"),
    ("run,operator,test,result", lambda r, i: [i, f"O{i % 3}", f"T{i % 4}", f"{r.gauss(50 + 9 * (i % 4), 2):.2f}"], "operator"),
    ("deal,account,unit,region,value", lambda r, i: [i, f"A{i % 40}", ["Retail", "Wholesale", "Online"][i % 40 % 3], "NS"[i // 40 % 2], f"{r.lognormvariate(5, 1):.2f}"], "region")])
def test_groups_that_differ_are_no_parameters(table, head, cells, group):
    r = random.Random(3)
    f = table(head, [cells(r, i) for i in range(400)])
    assert "p = " in (said := chart.answer(f, {"chart": "compare", "y": head.split(",")[-1], "group": group}).text()) or "p < " in said


def test_three_temperatures_beside_a_pressure(table):
    f = table("lot,wafer,die,tool,parameter,value,unit", readings({**{f"Zone{i}": (350, 2, "C") for i in range(3)}, "Pressure": (5, .1, "Pa")}))
    side = {"chart": "compare", "y": "value", "group": "parameter", "unit": "reading"}
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, side)
    assert "p = " in chart.answer(f, side | {"where": [["parameter", "!=", "Pressure"]]}).text()


def test_a_number_beside_the_name_and_rows_without_one(table):
    rows = [[*r[:4], {"Vth": 1, "Ileak": 2, "Rs": 3, "Thickness": 4}[r[4]], *r[4:]] for r in readings()] + [["L0", 1, 9, "T1", "", "", 7, "V"]] * 3
    f = table("lot,wafer,die,tool,test_num,test_name,value,unit", rows)
    look = {"chart": "compare", "y": "value", "group": "tool", "unit": "reading"}
    assert data.table(f).tall.parameter == "test_name"
    assert "p = " in chart.answer(f, look | {"where": [["test_num", "=", 1]]}).text()
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, look | {"where": [["test_name", "!=", p] for p in ("Vth", "Rs", "Ileak")]})


def test_two_units_of_one_parameter_are_said(table):
    rows = readings()
    for r in rows[::40]:
        r[6] = "A" if r[4] == "Ileak" else "mV" if r[4] == "Vth" else r[6]
    f = table("lot,wafer,die,tool,parameter,value,unit", rows)
    assert "Vth come in 2 units" in chart.answer(f, {"chart": "histogram", "y": "value", "where": [["parameter", "=", "Vth"]]}).text()


def test_many_parameters(table):
    r = random.Random(5)
    f = table("part,tool,test_name,value", [[i, f"T{i % 2}", f"TEST_{p}", f"{r.gauss(p, 1 + p / 50):.3f}"] for i in range(4) for p in range(6000)])
    with pytest.raises(duck.DataError, match="6,000 different things"):
        chart.answer(f, {"chart": "compare", "y": "value", "group": "tool"})


@pytest.mark.parametrize("head, cells", [
    ("lot,site,tool,value", lambda r, i: [f"L{i // 20}", ["center", "edge", "top"][i % 3], f"T{i % 4}", f"{r.gauss(50, 2):.2f}"]),
    ("lot,sensor,value", lambda r, i: [f"L{i // 20}", f"S{i % 5}", f"{r.gauss(50, 2):.2f}"]),
    ("lot,test,value", lambda r, i: [f"L{i // 20}", ["pass", "fail"][i % 2], f"{r.gauss(50, 2):.2f}"]),
    ("lot,tool,test,hardness,weight", lambda r, i: [f"L{i // 20}", f"T{i % 4}", ["short", "long"][i % 2], f"{r.gauss(90, 2):.2f}", f"{r.gauss(250, 2):.2f}"]),
    ("item,region,price", lambda r, i: [f"I{i % 9}", ["north", "south"][i % 2], f"{r.gauss(20, 6):.2f}"]),
    ("lot,test_no,value", lambda r, i: [f"L{i // 20}", 1 + i % 3, f"{r.gauss(50, 2):.2f}"])])
def test_other_tables_are_left_alone(table, head, cells):
    r = random.Random(2)
    assert data.table(table(head, [cells(r, i) for i in range(240)])).tall is None


def test_a_repeat_number_is_no_second_value(table):
    f = table("lot,tool,parameter,reading,value", [[r[0], r[3], r[4], 1 + i // 4 % 2, r[5]] for i, r in enumerate(readings())])
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, {"chart": "compare", "y": "value", "group": "tool"})


def test_parameters_on_other_levels_are_not_compared(table):
    sizes = {"Voltage_V": (0.5, 0.1, "V"), "Thickness_nm": (450, 0.2, "nm")}
    f = table("lot,wafer,die,tool,parameter,value", readings(sizes, unit=False))
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, {"chart": "compare", "y": "value", "group": "parameter"})


def test_two_tests_of_like_size_never_share_one(table):
    r = random.Random(6)
    f = table("lot,tool,test_name,result", [[f"L{i // 8}", f"T{i % 2}", ["probe_yield", "final_yield"][i // 2 % 2], f"{r.gauss(92 + 3 * (i // 2 % 2), 1):.2f}"] for i in range(80)])
    with pytest.raises(duck.DataError, match="can't share"):
        chart.answer(f, {"chart": "compare", "y": "result", "group": "tool"})


def test_a_way_of_testing_and_two_spellings_of_a_unit_only_get_a_note(table):
    r = random.Random(6)
    f = table("lot,tool,test_type,result", [[f"L{i // 8}", f"T{i % 2}", ["standard", "accelerated"][i // 2 % 2], f"{r.gauss(50 + 4 * (i % 2), 1):.2f}"] for i in range(80)])
    said = chart.answer(f, {"chart": "compare", "y": "result", "group": "tool", "unit": "reading"}).text()
    assert said.startswith("T1 runs ") and '"test_type" may say what was measured' in said
    f = table("lot,site,value,unit", [[f"L{i // 4}", ["North", "South"][i % 2], f"{r.gauss(350 + 5 * (i % 2), 1):.2f}", ["C", "degC"][i % 2]] for i in range(80)])
    assert chart.answer(f, {"chart": "compare", "y": "value", "group": "site", "unit": "reading"}).text().startswith("South runs ")
