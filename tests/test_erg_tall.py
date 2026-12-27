"""Tall tables (src/mentat/erg/tall.py): mentat finds the column that says what was measured, and never puts several of them in one test."""
import random
import sys

import pytest

from mentat.erg import columns, duck, tall

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
SIZES = {"Vth": (0.45, 0.02, "V"), "Ileak": (3e-9, 1e-9, "A"), "Rs": (120, 5, "ohm"), "Thickness": (45, 0.6, "nm")}


@pytest.fixture
def find(tmp_path, duckdb):
    def one(head, rows):
        f, about = tmp_path / "tall.csv", {}
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        for i, c in enumerate(head.split(",")):
            cells = sorted({r[i] for r in rows})
            number = not isinstance(cells[0], str)
            about[c] = columns.Column("number" if number else "category", number and isinstance(cells[0], int), len(cells), 0, str(cells[0]), str(cells[-1]), [str(v) for v in cells] if len(cells) <= 50 else None)
        return tall.find(f"read_csv({duck.file(f)})", about, len(rows), lambda sql: duck.query(sql, [f]))
    return one


def readings(sizes=SIZES, unit=True):
    r = random.Random(1)
    return [[f"L{lot}", w, d, f"T{lot % 3}", p, float(f"{r.gauss(m, s):.4g}"), *([u] if unit else [])] for lot in range(8) for w in range(1, 4) for d in range(1, 6) for p, (m, s, u) in sizes.items()]


@pytest.mark.parametrize("parameter, value, unit", [("parameter", "value", "unit"), ("TEST_NAME", "RESULT", ""), ("test_name", "mV", ""), ("TESTNAME", "mean_mV", ""), ("kpi", "value", "UOM"), ("sensor", "reading", "")])
def test_the_column_that_says_what_was_measured(find, parameter, value, unit):
    one = find(f"lot,wafer,die,tool,{parameter},{value}{',' + unit if unit else ''}", readings(unit=bool(unit)))
    assert (one.parameter, one.value, one.many, one.sure, one.by) == (parameter, [value], 4, True, ["lot", "wafer", "die"])
    for d in ({"group": "tool"}, {"group": parameter}):
        assert "can't share a chart or a test" in tall.wrong({"chart": "compare", "y": value, **d}, one, 4, None)
    assert not tall.wrong({"chart": "compare", "y": value, "group": "tool"}, one, 1, ["Vth"])
    assert f'"where": [["{parameter}", "=", "Ileak"]]' in tall.wrong({"chart": "histogram", "y": value}, one, 4, None)


def test_parameters_of_one_size_may_stand_side_by_side(find):
    one = find("lot,wafer,die,tool,parameter,value", readings({f"Zone{i}": (350, 2, "C") for i in range(4)}, unit=False))
    assert not tall.wrong({"chart": "compare", "y": "value", "group": "parameter"}, one, 4, None)
    assert tall.wrong({"chart": "compare", "y": "value", "group": "tool"}, one, 4, None)
    far = find("lot,wafer,die,tool,parameter,value", readings({"Voltage_V": (0.5, 0.1, "V"), "Thickness_nm": (450, 0.2, "nm")}, unit=False))
    assert tall.wrong({"chart": "compare", "y": "value", "group": "parameter"}, far, 2, None)


@pytest.mark.parametrize("head, cells", [
    ("lot,site,tool,value", lambda r, i: [f"L{i // 20}", ["center", "edge", "top"][i % 3], f"T{i % 4}", r.gauss(50, 2)]),
    ("lot,test,value", lambda r, i: [f"L{i // 20}", ["pass", "fail"][i % 2], r.gauss(50, 2)]),
    ("item,region,price", lambda r, i: [f"I{i % 9}", ["north", "south"][i % 2], r.gauss(20, 6)])])
def test_other_tables_are_left_alone(find, head, cells):
    r = random.Random(2)
    assert find(head, [cells(r, i) for i in range(240)]) is None
