"""A chart's description (src/mentat/erg/spec.py): what is wrong with one is said so that a model can fix it, and its rows are the right ones."""
import sys

import pytest

from mentat.erg import data, duck, spec
from mentat.erg.columns import Column


def col(kind, whole=False, different=900, low="", high="", values=None):
    return Column(kind, whole, len(values) if values else different, 0, low, high, values)


COLUMNS = {"lot": col("text"), "started": col("time", low="2026-10-05", high="2026-12-14"), "tool": col("category", values=["ETCH01", "ETCH02", "ETCH03"]),
           "nm": col("number", low="84.1", high="99.7"), "temp_c": col("number"), "wafer": col("number", True, values=[str(i) for i in range(1, 26)]),
           "ok": col("category", values=["false", "true"]), "die_x": col("number", True, low="-14", high="14"), "die_y": col("number", True, low="-11", high="11"),
           "bin": col("number", True, values=["1", "2", "3"]), "grade": col("category", values=["A", "B"]), "serial": col("number", True, low="1", high="90000"),
           "cabin_temp": col("number", True, low="18", high="99"), "SortCode": col("number", True, low="1", high="99"), "bad": col("number", True, values=["0", "1"])}
MAP = {"chart": "wafer", "x": "die_x", "y": "die_y", "value": "nm"}


@pytest.mark.parametrize("d", [
    {"chart": "compare", "y": "nm", "group": "tool", "x": "started"}, {"chart": "scatter", "x": "started", "y": "nm"},
    {"chart": "bar", "x": "tool", "where": [["ok", "=", False], ["nm", ">", "90"]], "y": None}, {"chart": "bar", "x": "tool", "y": "lot", "stat": "count"},
    {"chart": "line", "x": "started", "y": "nm", "per": "week", "group": "wafer"}, {"chart": "bar", "x": "tool", "where": [["wafer", "=", 7]]},
    {"chart": "compare", "y": "nm", "group": "lot", "where": [["lot", "in", ["L1", "L2"]]]}, {"chart": "histogram", "y": "nm", "where": [["wafer", "<", 7.5], ["tool", ">", "ETCH01"]]},
    MAP, MAP | {"value": "ok", "pass": True}, MAP | {"value": "cabin_temp"}, MAP | {"value": "SortCode", "pass": 1}, MAP | {"value": "bad", "pass": 0}, MAP | {"value": "bin", "pass": 1}, MAP | {"value": "bin", "pass": "1"}, MAP | {"value": "grade", "pass": "A"}, MAP | {"value": "nm", "pass": None}])
def test_right_ones_pass(d):
    assert spec.problem(d, COLUMNS) == ""


BOX = {"chart": "compare", "y": "nm", "group": "tool"}


@pytest.mark.parametrize("d, says", [
    ([], "one JSON object"), ({"chart": "pie"}, 'can\'t be "pie". It is one of: compare, scatter'), ({"chart": ["bar"]}, "It is one of"),
    ({"chart": "compare", "y": "nm"}, '"compare" needs "group", a column name'), ({"chart": "wafer", "y": "nm"}, '"wafer" needs "x", a column name'), ({"chart": "map"}, "compare, scatter, histogram, bar, line, why, wafer."),
    (MAP | {"x": "nm"}, '"x" of a wafer is the column with the die\'s place, a whole number, never the measurement, which goes in "value". nm is number'), (MAP | {"y": "serial"}, '"y" of a wafer is'), (MAP | {"value": "lot"}, "lot is text"),
    (MAP | {"value": "bin"}, 'Add "pass", the bin of a good die. bin has: 1, 2, 3.'), (MAP | {"value": "tool"}, 'Add "pass"'), (MAP | {"value": "bin", "pass": 9}, '"pass": bin never is 9'),
    (MAP | {"value": "ok", "pass": "yes"}, "ok never is"), (MAP | {"pass": "low"}, "nm is a measurement"), (MAP | {"value": "ok"}, 'Add "pass"'), (MAP | {"value": "SortCode"}, 'Add "pass"'), (MAP | {"value": "bad"}, 'Add "pass", the bad of a good die. bad has: 0, 1.'), (MAP | {"value": "bin", "pass": [1]}, '"pass" takes one value'), (MAP | {"group": "tool"}, "It takes: x, y, value, pass, where"),
    (BOX | {"y": "NMM"}, "Did you mean nm?"), (BOX | {"y": "humidity"}, "There are: lot, started, tool"), (BOX | {"stat": "mean"}, 'has no "stat". It takes: y, group, x, per, unit, where'),
    (BOX | {"group": ["tool", "ok"]}, "takes one name"), (BOX | {"y": "tool"}, '"y" has to be a number, tool is text'),
    ({"chart": "bar", "x": "tool", "stat": "mean"}, 'mean needs "y"'), ({"chart": "bar", "x": "lot"}, "at most 53 fit"), (BOX | {"x": "temp_c"}, "at most 53 fit"),
    (BOX | {"y": "temp"}, "Did you mean temp_c?"), (BOX | {"group": "lot"}, "lot has about 900 different values, at most 53 fit"), ({"chart": "bar", "x": "tool", "y": "lot"}, 'leave "y" out'),
    ({"chart": "bar", "x": "tool", "stat": "mode"}, "mean, median"), ({"chart": "scatter", "x": "tool", "y": "nm"}, '"compare" takes it as "group"'),
    ({"chart": "line", "x": "tool", "y": "nm"}, 'Use "bar"'), ({"chart": "line", "x": "temp_c", "y": "nm"}, 'temp_c is a number. Use "bar"'), ({"chart": "bar", "x": "tool", "per": "week"}, 'Leave "per" out'),
    (BOX | {"where": ["tool", "=", "ETCH01"]}, "is a list of [column, op, value]"), (BOX | {"where": [["shift", "=", 1]]}, 'no column "shift"'),
    (BOX | {"where": [["tool", "is", "ETCH01"]]}, "op is one of"), (BOX | {"where": [["tool", "in", "ETCH01"]]}, '"in" takes a list'),
    (BOX | {"where": [["tool", "=", None]]}, "doesn't work"), (BOX | {"where": [["tool", "in", []]]}, "doesn't work"),
    (BOX | {"where": [["tool", "=", "etch2"]]}, "never is"), (BOX | {"where": [["nm", ">", "high"]]}, "Write it like 12.5"),
    (BOX | {"where": [["started", ">", "2026-13-01"]]}, "Write it like 2026-01-31"), (BOX | {"where": [["started", ">", "2026-12-26T01:45:00-05:00"]]}, "without a zone. The times of started are as the file shows them"), (BOX | {"where": [["wafer", ">", True]]}, "is a number"),
    (BOX | {"where": [["tool", "=", "ETCH01"], ["tool", "=", "ETCH02"]]}, 'use "in"'), (BOX | {"where": {}}, "is a list of"),
    (BOX | {"where": [["tool", "=", "ETCH01"], ["tool", "is", "x"]]}, "op is one of"), (BOX | {"where": [["wafer", ">", 1], ["wafer", "<", "abc"]]}, "Write it like 12.5"),
    (BOX | {"where": [["nm", "<", 10 ** 309]]}, "is a number"), (BOX | {"where": [["nm", "<", "1e400"]]}, "is a number"), (BOX | {"where": [["nm", "<", "1e-99999999999999999999999"]]}, "is a number"),
    (BOX | {"where": [["nm", ">", "\u0669\u0660"]]}, "is a number"),  # digits, but DuckDB takes them for a column's name
    (BOX | {"where": [["started", "<", "2026-11-30T10:00-05"]]}, "without a zone"), (BOX | {"where": [["started", "<", "2026-11-30T10+05:00"]]}, "without a zone"),
    (BOX | {"where": [["started", "in", ["2026-11-30", "2026-12-01 10:00"]]]}, "mixes days and times")])
def test_what_is_wrong_is_said(d, says):
    assert says in spec.problem(d, COLUMNS)


def test_a_long_serial_number_is_compared_exactly():
    serials = {"serial": col("number", True, values=["123456789012345678", "123456789012345679"]), "nm": COLUMNS["nm"]}
    assert spec.problem({"chart": "histogram", "y": "nm", "where": [["serial", "<", 123456789012345679]]}, serials) == ""


def test_two_names_close_by():
    assert spec.problem({"chart": "histogram", "y": "temp"}, {"temp_c": col("number"), "temp_f": col("number"), "nm": col("number")}).endswith("Did you mean temp_f or temp_c?")


def test_a_filter_nobody_checked_is_no_sql():
    with pytest.raises(duck.DataError):
        spec.rows([["nm", "> 0 OR", 1]], COLUMNS)
    with pytest.raises(duck.DataError):
        spec.rows([["nm", ">", "1 OR 1=1"]], COLUMNS)
    with pytest.raises(duck.DataError):
        spec.rows([["started", ">", "soon"]], COLUMNS)


def test_a_wide_file_lists_some_columns():
    wide = {f"c{i}": col("number") for i in range(5000)}
    assert spec.listed(wide).endswith('and 4,850 more') and len(spec.listed(wide)) < 5000
    said = spec.problem({"chart": "histogram", "y": "zzz"}, wide)
    assert said.endswith("c39 and 4,960 more.") and len(said) < 400


def test_the_page_names_every_field():
    for word in (*spec.NEEDS, *sum(spec.NEEDS.values(), ()), *sum(spec.MAY.values(), ()), *sum(spec.WORDS.values(), ()), *spec.OPS):
        assert word in spec.PAGE or word in ("unit", "dates", *spec.WORDS["dates"])  # an answer names it where it helps, Qwen doesn't need it before


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_the_rows_kept(tmp_path, duckdb):
    f = tmp_path / "lots.csv"
    f.write_text("n,at,tool,ok\n1,2026-11-29 23:00,it's,true\n2,2026-11-30 08:00,B,false\n3,2026-11-30 23:59,B,true\n4,2026-12-01 00:00,,false\n")
    t = data.table(f, tmp_path / "home")
    for where, want in [(None, [1, 2, 3, 4]), ([["at", "<=", "2026-11-30"]], [1, 2, 3]), ([["at", ">", "2026-11-30"]], [4]), ([["at", "=", "2026-11-30"]], [2, 3]),
                        ([["at", ">=", "2026-11-30 10:00"]], [3, 4]), ([["tool", "!=", "B"]], [1, 4]), ([["tool", "in", ["it's"]]], [1]), ([["ok", "=", True], ["n", ">", "1"]], [3]),
                        ([["n", "in", [2, 4.0]]], [2, 4])]:
        assert spec.problem({"chart": "histogram", "y": "n", "where": where}, t.columns) == ""
        got = duck.query(f"SELECT n FROM {t.rows_sql} WHERE {spec.rows(where, t.columns)} ORDER BY n", t.files)[0]
        assert [r["n"] for r in got] == want, where


def test_weeks_cant_be_shown_by_day():
    week = {"w": Column("time", False, 9, 0, "2026-11-02", "2026-12-28", None, per="week"), "nm": COLUMNS["nm"]}
    d = {"chart": "line", "x": "w", "y": "nm"}
    assert spec.problem(d | {"per": "day"}, week) == 'w only says the week, so "per" can\'t be day. Leave "per" out.'
    assert not any(spec.problem(d | more, week) for more in ({}, {"per": "week"}, {"per": "month"}))
