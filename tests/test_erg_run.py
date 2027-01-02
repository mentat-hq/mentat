"""A mentat file is run on its data files: right numbers, or a sentence that says why not (src/mentat/erg/run.py, steps.py)."""
import copy
import datetime
import json
import os
import random
import re
import statistics
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from test_erg_jmp import listed, numbers, prop, table

from mentat.erg import data, duck, jslfile, run, runfile, spec
from mentat.erg.analysis import Bad
from mentat.erg.change import change

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
FIXTURES = Path(__file__).parent / "fixtures" / "analysis"
TODAY = datetime.date(2026, 3, 31)
NUM, CAT = {"kind": "number"}, {"kind": "category"}


def one(expect, *steps, charts=None, **more):
    """A file with one table, a, from a.csv."""
    return {"mentat": 6, "id": "a1b2c3d4e5", "version": 1, "name": "Test", "tables": {"a": {"from": {"file": "a.csv"}, "expect": expect, "steps": [{"id": f"s{i}", **s} for i, s in enumerate(steps, 1)]}},
            "charts": charts or {}, **more}


@pytest.fixture
def place(tmp_path, duckdb):
    def go(f, given=None, again=None, **files):
        for name, content in files.items():
            (tmp_path / f"{name}.csv").write_text(content)
        return (again or run.Run(tmp_path, tmp_path / "home")).go(f, given, today=TODAY)
    go.folder = tmp_path
    return go


def rows(out, name="a", order="ALL"):
    assert not out.wrong
    t = out.tables[name]
    found = duck.query(f"SELECT {', '.join(map(duck.name, t.columns))} FROM {t.rows_sql} ORDER BY {order}", t.files)[0]
    return [tuple(r.values()) for r in found]


LOTS = "lot,tool,n,nm\nL1,A,1,10\nL1,B,2,20\nL2,A,3,\nL2,B,4,40\n,A,5,50\n"
LOT = {"lot": CAT, "tool": CAT, "n": NUM, "nm": NUM}


@pytest.mark.parametrize(("steps", "result"), [
    ([{"step": "keep", "where": [["tool", "=", "A"], ["n", "<", 5]]}], [("L1", "A", 1, 10), ("L2", "A", 3, None)]),
    ([{"step": "leave_out", "where": [["nm", ">", 15]], "why": "Too thick"}], [("L1", "A", 1, 10), ("L2", "A", 3, None)]),
    ([{"step": "keep", "where": [["lot", "=", ""]]}], [(None, "A", 5, 50)]),
    ([{"step": "group", "by": ["lot"], "columns": {"rows": ["count"], "has": ["count", "nm"], "s": ["sum", "nm"], "m": ["mean", "nm"], "md": ["median", "n"], "lo": ["min", "nm"], "hi": ["max", "n"], "sd": ["sd", "n"]}}],
     [("L1", 2, 2, 30, 15, 1.5, 10, 2, 0.5 ** 0.5), ("L2", 2, 1, 40, 40, 3.5, 40, 4, 0.5 ** 0.5), (None, 1, 1, 50, 50, 5, 50, 5, None)]),
    ([{"step": "keep", "where": [["lot", "in", ["", "L2"]], ["tool", "=", "A"]]}], [("L2", "A", 3, None), (None, "A", 5, 50)]),
    ([{"step": "group", "by": [], "columns": {"rows": ["count"]}}], [(5,)]),
    ([{"step": "last", "n": 1, "of": ["lot"], "by": "n"}], [("L2", "A", 3, None), ("L2", "B", 4, 40)]),
    ([{"step": "running", "column": "r", "how": "sum", "of": "n", "along": ["n"], "within": ["tool"]}, {"step": "group", "by": ["n", "r"], "columns": {}}], None),
    ([{"step": "running", "column": "r", "how": "range", "of": "nm", "along": ["n"], "within": [], "over": 2}, {"step": "keep", "where": [["r", ">=", 0]]}], [("L1", "B", 2, 20, 10), (None, "A", 5, 50, 10)]),
    ([{"step": "stack", "columns": ["n", "nm"], "name": "what", "value": "v"}, {"step": "keep", "where": [["lot", "=", "L2"]]}], [("L2", "A", "n", 3), ("L2", "A", "nm", None), ("L2", "B", "n", 4), ("L2", "B", "nm", 40)]),
    ([{"step": "keep", "where": [["lot", "!=", ""]]}, {"step": "add", "column": "x", "as": "[n]"}, {"step": "group", "by": ["lot", "tool"], "columns": {"v": ["sum", "n"]}},
      {"step": "split", "column": "tool", "value": "v", "columns": {"on_a": "A", "on_c": "C"}, "stat": "sum"}], [("L1", 1, None), ("L2", 3, None)])])
def test_each_step_gives_the_right_rows(place, steps, result):
    if result is None:  # a group needs a new column
        steps[1]["columns"] = {"k": ["count"]}
        result = [(1, 1, 1), (2, 2, 1), (3, 4, 1), (4, 6, 1), (5, 9, 1)]
    assert [tuple(pytest.approx(v) if isinstance(v, float) else v for v in r) for r in result] == rows(place(one(LOT, *steps), a=LOTS))


def test_what_the_steps_did_is_told(place):
    f = one(LOT, {"step": "leave_out", "where": [["nm", ">", 15]], "why": "Too thick"}, {"step": "split", "column": "tool", "value": "n", "columns": {"b": "B"}, "stat": "count"})
    assert place(f, a=LOTS).said["a"] == ["s1 left out 3 of 5 rows (Too thick)", "s2: 2 rows have another tool than the ones asked for and aren't used"]


def test_a_tie_at_the_last_place_and_an_unclear_hour_are_told(place):
    f = one({"lot": CAT, "at": {"kind": "time", "zone": "America/New_York"}}, {"step": "last", "n": 1, "of": ["lot"], "by": "at"}, zone="America/New_York")
    out = place(f, a="lot,at\nA,2026-11-01 01:30\nB,2026-11-01 01:30\nC,2026-03-08 02:30\nD,2026-03-08 03:30\n")
    assert out.said["a"] == ["at: 3 of its times fall in the hour that the clocks skip or show twice, so they can be an hour off",
                             "s1 kept 1 of 4 rows. 1 more of lot had the same at as the last one kept, and their names decided"]


def test_an_empty_text_of_a_parquet_file_is_an_empty_cell(place, tmp_path):
    to = tmp_path / "a.parquet"
    duck.query(f"COPY (SELECT * FROM (VALUES ('', 1, true), (NULL, 2, false), ('L1', 3, true)) t(lot, n, ok)) TO {duck.text(to)} (FORMAT parquet)", write=to)
    f = one({"lot": CAT, "n": NUM, "ok": CAT}, {"step": "keep", "where": [["lot", "=", ""]]})
    f["tables"]["a"]["from"]["file"] = "a.parquet"
    assert rows(place(f), order="n") == [(None, 1, "true"), (None, 2, "false")]


def test_a_file_that_nobody_checked_reads_nothing_outside(place):
    f = one(LOT)
    f["tables"]["a"]["from"]["file"] = "../a.csv"
    with pytest.raises(Bad, match="without its folder"):
        place(f)


CELLS = ("id,t,n,w,big,at,off,none\n1,ab'c,2.5,007,1234567890123456,2026-03-08 01:30,2026-03-08T06:30:00Z,\n"
         "2,,0,010,2,2026-03-08 03:30,2026-03-08T07:30:00Z,\n3,xyz,-4,100,3,,,\n")
KINDS = {"id": NUM, "t": CAT, "n": NUM, "w": CAT, "big": NUM, "at": {"kind": "time", "zone": "America/New_York"}, "off": {"kind": "time", "zone": "offset"}, "none": NUM}
SAID = [
    ("100 * [n] / [id]", [250, 0, -400 / 3]), ("1 / [n]", [0.4, None, -0.25]), ("ln([n])", [0.9162907318741551, None, None]), ("sqrt([n])", [2.5 ** 0.5, 0, None]), ("round([n])", [3, 0, -4]), ("round([n] / 3, 2)", [0.83, 0, -1.33]),
    ("if([n] > 0, 'pos', 'neg')", ["pos", "neg", "neg"]), ("if([none] > 0, 1, 2)", [2, 2, 2]), ("[none] > 0", [None] * 3), ("is_empty([t])", [0, 1, 0]), ("[t] = ''", [0, 1, 0]), ("[t] != 'xyz'", [1, 1, 0]), ("[t] = 'ab''c'", [1, 0, 0]),
    ("join([id], '-', [t])", ["1-ab'c", "2-", "3-xyz"]), ("join([big], '')", ["1234567890123456", "2", "3"]), ("join([n], '')", ["2.5", "0", "-4"]), ("part([t], 2, 1)", ["b", None, "y"]), ("part([w], 1, 2)", ["00", "01", "10"]), ("part([t], 1, 0)", [None] * 3),
    ("match([t], 'xyz', 'X', '', 'none', 'other')", ["other", "none", "X"]), ("match([id], 1, 10, 2, 20, 0)", [10, 20, 0]), ("[n] >= 0 and not [id] = 1", [0, 1, 0]), ("[id] = 1 or [none] > 1", [1, None, None]),
    ("word([t], 1, 'y')", ["ab'c", None, "x"]), ("word([t], 2, '''b')", ["c", None, None]), ("word('a--b-]', -1, '-]')", ["b"] * 3), ("upper([t])", ["AB'C", None, "XYZ"]),
    ("lower('ÄB ')", ["äb "] * 3), ("trim('  a b ')", ["a b"] * 3), ("length([t])", [4, 0, 3]), ("number([w]) + 1", [8, 11, 101]), ("number([t])", [None] * 3), ("number('12_5')", [None] * 3), ("number(' -1.5e1')", [-15] * 3), ("number('inf')", [None] * 3), ("year([at])", [2026, 2026, None]),
    ("hour([off])", [1, 3, None]), ("month([at]) * 100 + day([off])", [308, 308, None]), ("year({day})", [2026] * 3),
    ("days([off], [at])", [0, 0, None]), ("[at] <= {day}", [1, 1, None]), ("[at] <= if([id] > 0, {day}, {day})", [1, 1, None]), ("days([at], {day})", [1.5 / 24, 2.5 / 24, None]),  # the clocks went forward between the two
    ("[n] * 1e60 * 1e60 * 1e60 * 1e60 * 1e60 * 1e60", [None, 0, None]), ("[n] - [none]", [None] * 3), ("-abs([n])", [-2.5, 0, -4]),
    ("power([n], 4)", [39.0625, 0, 256]), ("power([n], 0.5)", [2.5 ** 0.5, 0, None]), ("power([n], -1)", [0.4, None, -0.25]), ("power([none], 2)", [None] * 3), ("if(power([n], 0.5) > 1, 1, 0)", [1, 0, 0]),
    ("exp([n])", [12.182493960703473, 1, 0.01831563888873418]), ("exp([big])", [None, 7.38905609893065, 20.085536923187668]), ("exp([none])", [None] * 3),
    ("find([t], 'c')", [4, 0, 0]), ("find([t], 'C')", [0] * 3), ("find([id], [t])", [0, None, 0]), ("if(find([t], 'y') = 0, 1, 2)", [1, 1, 2]), ("find([w], 0)", [1, 1, 2]), ("find('a.b%', '%')", [4] * 3),
    # March 8 is a Sunday, and its clock goes from 2 to 3: 1:30 is half an hour before that and 3:30 half an hour after
    ("days([at], start([at], 'sunday'))", [1.5 / 24, 2.5 / 24, None]), ("days([at], start([at], 'week'))", [6 + 1.5 / 24, 6 + 2.5 / 24, None]), ("days([off], start([off], 'day'))", [1.5 / 24, 2.5 / 24, None]),
    ("days([off], start([off], 'hour')) * 24", [0.5, 0.5, None]), ("month(start([at], 'quarter')) * 100 + day(start([at], 'quarter'))", [101, 101, None]), ("days(start([at], 'year'), start({day}, 'year'))", [0, 0, None]),
    ("days(later([at], 1, 'hour'), [at]) * 24", [1, 1, None]), ("hour(later([at], 1, 'hour'))", [3, 4, None]), ("hour(later([at], -1, 'day'))", [1, 3, None]), ("days(later([at], 0.5, 'day'), [at]) * 24", [11, 12, None]),
    ("day(later([at], -1, 'week'))", [1, 1, None]), ("day(later({day}, 23, 'day')) * 100 + day(later(later({day}, 23, 'day'), -1, 'month'))", [3128] * 3), ("month(later([at], 1, 'quarter'))", [6, 6, None]),
    ("hour(if([id] > 1, {day}, [at]))", [1, 0, 0]), ("days(start(if([id] > 1, {day}, [at]), 'day'), {day})", [0, 0, 0]), ("days(later(if([id] > 1, {day}, [at]), 1, 'hour'), {day}) * 24", [2.5, 1, 1]),
    ("year(later([at], [big], 'year'))", [None, 2028, None]), ("day(later([at], [none], 'day'))", [None] * 3), ("[at] >= start({day}, 'sunday')", [1, 1, None]), ("later([at], 1, 'day') < later({day}, 1, 'day')", [0, 0, None])]


def test_an_hour_that_the_clock_shows_twice_has_two_starts(place):
    """November 1 in New York: 1:30 comes at 5:30 and at 6:30 in UTC."""
    f = one({"at": {"kind": "time", "zone": "offset"}}, {"step": "add", "column": "h", "as": "start([at], 'hour')"}, {"step": "group", "by": ["h"], "columns": {"n": ["count"]}}, zone="America/New_York")
    out = place(f, a="at\n2026-11-01T05:30:00Z\n2026-11-01T06:30:00Z\n2026-11-01T06:45:00Z\n")
    assert not out.wrong
    t = out.tables["a"]
    assert sorted(r["n"] for r in duck.query(f"SELECT * FROM {t.rows_sql}", t.files)[0]) == [1, 2]


def test_formulas_give_the_right_values(place):
    asked = [(f"z{i}", text, result) for i, (text, result) in enumerate(SAID) if result]
    f = one(KINDS, *({"step": "add", "column": z, "as": text} for z, text, _ in asked), zone="America/New_York", inputs=[{"name": "day", "ask": "Day", "type": "date", "start": "2026-03-08"}])
    out = place(f, a=CELLS)
    assert not out.wrong
    t = out.tables["a"]
    got = duck.query(f"SELECT * FROM {t.rows_sql} ORDER BY id", t.files)[0]
    assert {text: [r[z] for r in got] for z, text, _ in asked} == {text: [pytest.approx(v) if isinstance(v, float) else v for v in result] for _, text, result in asked}


def test_a_formula_of_an_input_that_means_all_is_refused_and_one_too_long_too(place):
    f = one(LOT, {"step": "add", "column": "z", "as": "if([tool] = {tool}, 1, 0)"}, inputs=[{"name": "tool", "ask": "Tool", "type": "text", "start": None, "empty": "All"}])
    assert "needs one value" in place(f, a=LOTS).wrong["tables/a"]
    nested = "[n]"
    for _ in range(25):
        nested = f"sqrt({nested})"
    assert "Make two columns" in place(one(LOT, {"step": "add", "column": "z", "as": nested})).wrong["tables/a"]


def test_names_and_texts_of_the_data_run_nothing(place):
    odd = """x"); .shell touch hit; --'"""
    f = one({"tool": {"kind": "category", "column": odd}, "v": NUM}, {"step": "keep", "where": [["tool", "!=", odd]]}, {"step": "keep", "where": [["tool", "=", "{t}"]]}, {"step": "add", "column": "z", "as": "join({t}, '''; .shell touch hit')"},
            inputs=[{"name": "t", "ask": "T", "type": "text", "start": "a"}])
    text = "'; SELECT error('x') --"
    out = place(f, {"t": text}, a='"' + odd.replace('"', '""') + f'",v\n"{text}",1\n"{odd.replace(chr(34), chr(34) * 2)}",2\n')
    assert rows(out) == [(text, 1, f"{text}'; .shell touch hit")] and not list(place.folder.rglob("hit"))


@pytest.mark.parametrize(("expect", "cells", "says"), [
    ({"yeild": NUM}, "yield\n1\n2\n", "no column yeild. Did you mean yield?"), ({"v": NUM}, "v\na\nb\n", "is a text there and not a number"), ({"v": {"kind": "time"}}, "v\n1\n2\n", "is a number there and not a time"),
    ({"v": {"kind": "number", "min": 0, "max": 100}}, "v\n1\n100.00001\n-3\n", "goes from -3 to 100, and 2 of its values aren't at least 0 and at most 100"), ({"v": {"kind": "number", "unit": "um"}}, "v\n1.5 nm\n2.5 nm\n", "is in nm there and not in um"),
    ({"v": {"kind": "time"}}, "v\n2026-01-01T10:00:00Z\n", '"zone": "offset"'), ({"v": {"kind": "time", "zone": "offset"}}, "v\n2026-01-01 10:00\n", "Say which zone"), ({"v": {"kind": "time", "zone": "Europe/Berlin"}}, "v\n2026-01-01T10:00:00Z\n", 'has to be "offset"'),
    ({"v": NUM, "w": NUM}, "v,w\na,b\n", "v is a text there and not a number. w is a text"), ({"v": CAT}, "v\n2\n1.5\n", "is a number there and not a text"), ({"v": NUM}, None, "no file a.csv")])
def test_data_that_isnt_what_the_file_expects_is_refused(place, expect, cells, says):
    out = place(one(expect, zone="America/New_York"), **({"a": cells} if cells else {}))
    assert says in out.wrong["tables/a"] and not out.tables


def test_what_fits_in_another_dress_is_taken(place):
    f = one({"lot": {"kind": "category", "column": "LOT NO"}, "none": {"kind": "time"}, "um": {"kind": "number", "unit": "\u00b5m"}})
    assert rows(place(f, a="Lot No,none,um\n1207,,1.5 \u03bcm\n1208,,2.5 \u03bcm\n")) == [("1207", None, 1.5), ("1208", None, 2.5)]


def joined(ignore=(), unmatched="keep", kind=CAT):
    f = one({"w": kind, "n": NUM}, {"step": "join", "with": "b", "link": "w", "take": ["nm"], "unmatched": unmatched}, links={"w": {"columns": {"a": ["w"], "b": ["wafer"]}, "ignore": list(ignore)}})
    f["tables"]["b"] = {"from": {"file": "b.csv"}, "expect": {"wafer": kind, "nm": NUM}}
    return f


def test_a_join_counts_who_finds_no_partner(place):
    a, b = "w,n\nW 01,1\nW2,2\n,3\n000x,4\n", "wafer,nm\nw1,10\nW2,20\nW9,90\n,99\n0x,7\n"
    assert rows(out := place(joined(), a=a, b=b), order="n") == [("W 01", 1, None), ("W2", 2, 20), (None, 3, None), ("000x", 4, None)]
    assert out.said["a"] == ["s1: 3 of 4 rows found no partner in b, and 4 rows of b weren't used. 1 more would match if capitals, spaces and zeros in front didn't count"]
    assert rows(place(joined(["zeros"], "drop")), order="n") == [("W2", 2, 20), ("000x", 4, 7)]
    assert rows(place(joined(["case", "spaces"]), a="w,n\nW 1,1\n"), order="n") == [("W 1", 1, 10)]
    f = joined(unmatched="drop")
    f["tables"]["a"]["steps"][0]["take"] = []
    assert rows(place(f, a=a)) == [("W2", 2)]
    assert rows(place(joined(kind=NUM), a="w,n\n7,1\n", b="wafer,nm\n7.0,10\n7.5,20\n")) == [(7, 1, 10)]


def test_a_key_found_twice_stops_the_join_and_what_needs_it(place):
    f = joined(["case"])
    f["tables"]["c"] = {"from": {"table": "a"}}
    f["charts"] = {"c": {"title": "C", "table": "c", "chart": {"chart": "histogram", "y": "nm"}}, "b": {"title": "B", "table": "b", "chart": {"chart": "histogram", "y": "nm"}}}
    out = place(f, a="w,n\nw1,1\n", b="wafer,nm\nw1,10\nW1,20\nw2,5\n")
    assert out.wrong["tables/a"] == out.wrong["tables/c"] == out.wrong["charts/c"] == "tables/a/steps/s1: 1 key stands in b more than once, so rows would double. Group b first."
    assert list(out.charts) == ["b"] and list(out.tables) == ["b"]


def test_an_order_with_ties_is_refused(place):
    out = place(one(LOT, {"step": "running", "column": "r", "how": "sum", "of": "n", "along": ["lot"], "within": []}), a=LOTS)
    assert "2 places along lot hold several rows" in out.wrong["tables/a"]


def test_append_and_the_hour_that_comes_twice(place):
    """05:30 and 06:30 UTC both stand as 01:30 on New York's clocks, an hour apart."""
    f = one({"at": {"kind": "time", "zone": "offset"}, "n": NUM}, {"step": "append", "with": "b"}, {"step": "group", "by": [], "columns": {"first": ["min", "at"], "last": ["max", "at"], "s": ["sum", "n"]}}, {"step": "add", "column": "d", "as": "24 * days([last], [first])"},
            zone="America/New_York")
    f["tables"]["b"] = {"from": {"file": "b.csv"}, "expect": {"at": {"kind": "time", "zone": "America/New_York"}, "n": {"kind": "number", "column": "N"}}}
    out = place(f, a="at,n\n2026-11-01T05:30:00Z,1\n2026-11-01T06:30:00Z,2\n", b="N,at\n0.5,2026-11-01 00:30\n")
    assert rows(out) == [("2026-11-01 00:30:00", "2026-11-01 01:30:00", 3.5, 2)] and out.tables["a"].columns["last"].zone == "America/New_York"


def test_a_day_covers_all_of_it_on_the_files_own_clock(place):
    f = one({"at": {"kind": "time", "zone": "offset"}}, {"step": "keep", "where": [["at", "<=", "{to}"], ["at", ">=", "2026-01-01"]]}, zone="America/New_York", inputs=[{"name": "to", "ask": "To", "type": "date", "start": "today-3m"}])
    out = place(f, {"to": "2026-01-02"}, a="at\n2026-01-01T04:59:00Z\n2026-01-01T05:00:00Z\n2026-01-03T04:59:00Z\n2026-01-03T05:00:00Z\n")
    assert rows(out) == [("2026-01-01 00:00:00",), ("2026-01-02 23:59:00",)]


INPUTS = [{"name": "since", "ask": "Since", "type": "date", "start": "today-1m"}, {"name": "n", "ask": "Lots", "type": "number", "start": 3, "empty": "All lots"}, {"name": "tool", "ask": "Tool", "type": "choice", "choices": ["A", "B", "All"], "start": None, "empty": "All"}]


def test_inputs_start_and_are_checked():
    fill = lambda **given: run.filled_in({"inputs": INPUTS}, given, TODAY)
    assert fill() == {"since": "2026-02-28", "n": 3, "tool": None} and fill(since="today-2y", n=4.0, tool="A") == {"since": "2024-03-31", "n": 4, "tool": "A"}
    assert fill(since=datetime.date(2026, 1, 2), n="All lots", tool="All") == {"since": "2026-01-02", "n": None, "tool": None}
    for bad in ({"since": "2026-02-30"}, {"since": "yesterday"}, {"since": 5}, {"since": None}, {"n": "4"}, {"n": True}, {"n": float("nan")}, {"tool": "C"}, {"tool": 1}, {"nope": 1}, {"since": "today-9999y"}):
        with pytest.raises(Bad):
            fill(**bad)


def test_several_values_are_typed_with_commas():
    fill = lambda v, start=(): run.filled_in({"inputs": [{"name": "lots", "ask": "Lots", "type": "list", "start": list(start)}]}, {} if v is None else {"lots": v}, TODAY)["lots"]
    assert fill("L1, L 2,,L1;L3\r\nL4") == ["L1", "L 2", "L3", "L4"] and fill(["a,b"]) == ["a,b"] and fill(None, ["L1"]) == ["L1"]
    for bad in (None, "", " , ", [], 5, [5], "x" * 301, ",".join(map(str, range(100_001)))):
        with pytest.raises(Bad, match="Lots: "):
            fill(bad)


def test_an_input_that_means_all_leaves_its_condition_out(place):
    f = one(LOT, {"step": "keep", "where": [["tool", "=", "{tool}"], ["n", "<", 5]]}, {"step": "leave_out", "where": [["tool", "=", "{tool}"]], "why": "x"}, {"step": "last", "n": "{n}", "of": ["lot"], "by": "n"},
            inputs=INPUTS[1:], charts={"c": {"title": "Last {n}, {tool}", "table": "a", "chart": {"chart": "histogram", "y": "n", "where": [["tool", "=", "{tool}"]]}}})
    out = place(f, {"n": "All lots"}, a=LOTS)
    assert len(rows(out)) == 4 and out.titles["c"] == "Last All lots, All" and out.under["c"] == "From a.csv. Lots: All lots. Tool: All. 4 rows after 3 steps."
    assert "whole number" in place(f, {"n": 2.5}).wrong["charts/c"]


def test_open_questions_stop_a_run(place):
    with pytest.raises(Bad, match="Which ovens"):
        place(one(LOT, open=["Which ovens count as old?"]), a=LOTS)


def test_no_rows_left_is_said_and_harms_no_other_table(place):
    f = one(LOT, {"step": "keep", "where": [["n", ">", 99]]}, charts={"c": {"title": "C", "table": "a", "chart": {"chart": "histogram", "y": "n"}}, "d": {"title": "D", "table": "b", "chart": {"chart": "histogram", "y": "n"}}})
    f["tables"]["b"] = {"from": {"file": "a.csv"}, "expect": LOT, "steps": [{"id": "x", "step": "append", "with": "a"}]}
    out = place(f, a=LOTS)
    assert out.wrong == {"charts/c": "charts/c: no row is left in a."} and out.tables["a"].rows == 0 and out.tables["b"].rows == 5 and "d" in out.charts


def test_limits_are_told_under_the_chart(place):
    f = one(LOT, charts={"c": {"title": "C", "table": "a", "chart": {"chart": "histogram", "y": "nm", "where": [["tool", "=", "B"]]}}}, limits={"a": {"nm": {"low": 15, "high": 30, "target": 20}}})
    assert place(f, a=LOTS).charts["c"].more[-1] == "Limits of nm: low 15, target 20, high 30. 1 of 2 values are outside."


def test_a_number_of_a_step_is_never_taken_for_a_date_or_a_gap(place):
    cells = "n\n" + "".join(f"{i % 30}\n" for i in range(200))
    f = one({"n": NUM}, {"step": "add", "column": "code", "as": "if([n] = 7, 9999, [n] + 0.5)"}, {"step": "add", "column": "day", "as": "20260101 + [n]"})
    t = place(f, a=cells).tables["a"]
    assert t.columns["code"].high == "9999" and t.columns["code"].empty == 0 and t.columns["day"].kind == "number"


def test_a_jmp_table_runs(place):
    f = json.loads((FIXTURES / "jmp-table.mentat").read_text())
    (place.folder / "lots.jmp").write_bytes(table(6, listed("tool", [1, 0, 1, 0, 1, 2], ["CVD-2", "CVD-1", "CVD-9"]), numbers("nm", [101, 98, 103, 99, 102, 500], said=prop('Units("nm")')), numbers("target", [100] * 6)))
    out = place(f)
    assert rows(out, "lots", "nm") == [("CVD-2", 98, 100, -2), ("CVD-2", 99, 100, -1), ("CVD-1", 101, 100, 1), ("CVD-1", 102, 100, 2), ("CVD-1", 103, 100, 3)]
    assert out.tables["lots"].columns["nm"].unit == "nm" and set(out.charts) == {"off_target_by_tool", "all_readings"} and "CVD-1" in out.charts["off_target_by_tool"].text()


def test_a_converted_jmp_script_runs(place):
    made = jslfile.convert('dt = Open( "C:\\fab\\a.csv" );\ndt << Oneway( Y( :nm ), X( :tool ) );', "a.jsl")
    assert not (made.left_out or made.open)
    out = place(made.file, a=LOTS)
    assert not out.wrong and len(out.charts) == 1


def test_a_converted_script_gives_the_numbers_of_a_separate_calculation(place):
    """Skewness and kurtosis through a summary, a join and a second summary, and places on a wafer out of a die's name."""
    made = jslfile.convert("""dt = Open( "a.csv" );
        dt << New Column( "X", Numeric, Formula( Num( Substr( :die, 2, Munger( :die, 0, "y" ) - 2 ) ) ) );
        dt << New Column( "Y", Numeric, Formula( Num( Substr( :die, Munger( :die, 0, "y" ) + 1 ) ) ) );
        dt << Summary( Group( :lot ), Mean( :nm ), Std Dev( :nm ), N( :nm ), Output Table Name( "S" ) );
        dt << Join( With( Data Table( "S" ) ), By Matching Columns( :lot = :lot ), Output Table( "J" ) );
        Data Table( "J" ) << New Column( "k", Numeric, Formula( ((:nm - :Name( "Mean(nm)" )) / :Name( "Std Dev(nm)" )) ^ 4 ) );
        Data Table( "J" ) << Summary( Group( :lot ), Sum( :k ), N( :nm ), Sum( :X ), Sum( :Y ), Data Table Name( "T" ) );""", "a.jsl")
    assert made.file["mentat"] == 3 and not made.open and [s for s in made.left_out if "count as texts" not in s and "used later" not in s] == []
    cells = {"L1": [("x3y14", 10), ("x12y7", 12.5), ("x5y5", 19), ("x1y2", None)], "L2": [("x40y1", 3), ("x7", 4), ("x9y9", 8)]}
    out, wanted = place(made.file, a="lot,die,nm\n" + "".join(f"{lot},{die},{'' if nm is None else nm}\n" for lot, has in cells.items() for die, nm in has)), []
    for lot, has in cells.items():
        nm = [v for _, v in has if v is not None]
        mean, sd = statistics.mean(nm), statistics.stdev(nm)
        xy = [(int(m[1]), int(m[2]) if m[2] else 0) for die, _ in has if (m := re.fullmatch(r"x(\d+)(?:y(\d+))?", die))]
        wanted.append((lot, len(has), pytest.approx(sum(((v - mean) / sd) ** 4 for v in nm)), len(nm), sum(x for x, _ in xy), sum(y for _, y in xy)))
    assert rows(out, "t") == wanted


def test_twin_columns_and_rows_left_out_by_any_condition_give_the_numbers_of_a_separate_calculation(place):
    made = jslfile.convert("""dt = Open( "a.csv" );
        c = dt << New Column( "Lot Type", Character ); c << Set Formula( Match( :lottype, "P", "PROD", "E", "ENG", "other" ) );
        dt << Select Where( :nm > 90 | :nm < 10 | (:lottype == "P" & :site == 1) );
        For Each Row( If( Selected( Row State() ) == 1, Hidden( Row State() ) = 1; Excluded( Row State() ) = 1; ) );
        dt << Summary( Group( :Lot Type, :lottype ), Mean( :nm ), Output Table Name( "S" ) );""", "a.jsl")
    assert not made.open and all("count as texts" in s for s in made.left_out)
    r = random.Random(3)
    rows_ = [(r.choice("PEX"), r.choice((1, 2)), r.choice((None, r.randint(0, 100)))) for _ in range(200)]
    out, has = place(made.file, a="lottype,site,nm\n" + "".join(f"{t},{s},{'' if nm is None else nm}\n" for t, s, nm in rows_)), {}
    for t, s, nm in rows_:
        if not (nm is not None and (nm > 90 or nm < 10) or t == "P" and s == 1):
            has.setdefault(({"P": "PROD", "E": "ENG"}.get(t, "other"), t), []).append(nm)
    assert sorted(rows(out, "s")) == [(*k, len(v), pytest.approx(statistics.mean(x for x in v if x is not None))) for k, v in sorted(has.items())]


# ---- the big example: 12 tables, 33 charts, six pages. CSV files stand in for its two databases, as a new kind of source would be added ----
BIG, PAGE = json.loads((FIXTURES / "big.mentat").read_text()), ["yield_by_tool", "temp_yield", "nm_by_site", "lots"]
ZONE = ZoneInfo("America/New_York")


@pytest.fixture
def big(place, monkeypatch):
    r, truth, folder = random.Random(7), {}, place.folder
    wafers, sensors, sites = ["wafer_id,lot,tool,finished,good_dies,total_dies"], ["WAFER,ETCHED_AT,ETCH_TEMP,PRESSURE"], ["wafer,site1,site2,site3,site4,site5"]
    for i in range(240):
        w, tool, temp = f"W{i:05}", f"ETCH0{r.randint(1, 3)}", r.gauss(65, 2)
        end = datetime.datetime(2026, 10, 2, 6) + datetime.timedelta(hours=8 * i)
        etched, nm = end - datetime.timedelta(hours=r.randint(6, 70)), [round(r.gauss(100, 2), 2) for _ in range(5)]
        t = truth[w] = {"tool": tool, "good": r.randint(150, 200), "temp": temp if i % 40 else None, "nm": nm, "wait": (end.replace(tzinfo=ZONE).timestamp() - etched.replace(tzinfo=ZONE).timestamp()) / 86400}
        wafers.append(f"{w},L{100 + i // 25},{tool},{end},{t['good']},200")
        sites.append(",".join([w, *map(str, nm)]))
        if t["temp"]:
            sensors.append(f"{w.lower()},{etched.replace(tzinfo=ZONE).astimezone(datetime.timezone.utc):%Y-%m-%dT%H:%M:%SZ},{temp},{r.gauss(50, 3)}")
    old = ["wafer_id,lot,tool,finished,good_dies,total_dies", *(f"P{i},P0,ETCH09,2026-09-01 {i:02}:00,{150 + i},200" for i in range(20))]
    for name, lines in (("sqlserver", wafers), ("snowflake", sensors), ("metrology", sites), ("old_plant", old)):
        (folder / f"{name}.csv").write_text("\n".join(lines) + "\n")

    def database(of, source, plan, at):
        assert plan.values["since"] == "2026-10-01"
        path = folder / f"{source['database'].split('/')[0]}.csv"
        if not path.exists():
            raise Bad(at, f"{source['database']} doesn't answer.")
        return path.stat().st_mtime_ns, lambda: data.table(path, of.home, of.stopped, of.say)
    monkeypatch.setitem(run.SOURCES, "database", database)
    return run.Run(folder, folder / "home"), truth


def test_a_big_analysis_has_the_right_numbers_and_follows_its_changes(big):
    r, truth = big
    out = r.go(BIG, charts=PAGE)
    assert not out.wrong and list(out.charts) == PAGE and set(out.made) == {"wafers", "old_wafers", "sensors", "sites", "nm_by_wafer", "all", "by_lot"}
    t = out.tables["all"]
    got = duck.query(f"SELECT * FROM {t.rows_sql}", t.files)[0]
    assert len(got) == 260 and out.tables["by_lot"].rows == 10
    for x in (x for x in got if x["wafer_id"][0] == "W"):
        w = truth[x["wafer_id"]]
        assert x["yield_pct"] == w["good"] / 2 and x["nm_mean"] == pytest.approx(statistics.mean(w["nm"])) and x["nm_sd"] == pytest.approx(statistics.stdev(w["nm"]))
        assert x["etch_temp"] == w["temp"] and x["wait_days"] == (pytest.approx(w["wait"]) if w["temp"] else None)
    again = r.go(BIG, charts=PAGE)
    assert again.made == again.drawn == [] and again.charts["lots"] is out.charts["lots"]

    def after(f, given=None):
        one = r.go(f, given, charts=PAGE)
        assert not one.wrong
        return one.made, one.drawn
    f = change(BIG, {"do": "set", "at": "charts/temp_yield/chart/group", "to": "tool"})
    assert after(f) == ([], ["temp_yield"])
    g = change(f, {"do": "set", "at": "tables/sites/steps/bad/where", "to": [["nm", ">", 103]]})
    made, drawn = after(g)
    assert made == ["sites", "nm_by_wafer", "all", "by_lot"] and set(drawn) == set(PAGE)
    assert after(f) == ([], [])  # an undo
    assert after(f, {"roll": 5}) == (["by_lot"], ["lots"])
    path = r.folder / "old_plant.csv"
    path.write_text(path.read_text().replace("150,200", "151,200"))
    assert after(f)[0] == ["old_wafers", "all", "by_lot"]
    fresh = run.Run(r.folder, r.folder / "other").go(f, charts=PAGE)
    assert {n: a.text() for n, a in fresh.charts.items()} == {n: a.text() for n, a in r.go(f, charts=PAGE).charts.items()}


def test_one_source_that_is_down_leaves_the_rest(big):
    r, _ = big
    (r.folder / "snowflake.csv").unlink()
    out = r.go(BIG, charts=PAGE)
    assert list(out.charts) == ["nm_by_site"] and all("snowflake/acme-plant1/plant doesn't answer" in out.wrong[f"charts/{n}"] for n in PAGE if n != "nm_by_site")


def test_a_database_is_refused_until_it_has_a_reader(place):
    big = json.loads(json.dumps(BIG).replace("sqlserver/", "postgres/"))
    out = place(big)
    assert "can't read postgres/" in out.wrong["tables/wafers"]


def test_a_stop_ends_the_whole_run(place):
    (place.folder / "a.csv").write_text(LOTS)
    with pytest.raises(duck.DataError, match="stopped"):
        run.Run(place.folder, place.folder / "home", stopped=lambda: True).go(one(LOT))


def test_older_versions_stay_for_an_undo_but_not_all(place):
    home = place.folder / "home"
    for n in range(12):
        place(one(LOT, {"step": "keep", "where": [["n", ">", n]]}), a=LOTS)
        for i, p in enumerate(sorted(home.glob("[0-9a-f]*"), key=os.path.getmtime)):
            os.utime(p, (p.stat().st_mtime - 10 + i / 100,) * 2)
    about = [json.loads((p / "about.json").read_text())["source"] for p in home.glob("[0-9a-f]*")]
    assert about.count("a1b2c3d4e5/a") == run.VERSIONS


def test_the_file_isnt_changed_by_a_run(place):
    f = joined()
    was = copy.deepcopy(f)
    place(f, a="w,n\nw1,1\n", b="wafer,nm\nw1,10\n")
    assert f == was


def test_a_join_between_decimal_and_whole_stops_on_rounding(place):
    out = place(joined(kind=NUM), a="w,n\n1.5,10\n12345678901234568,20\n", b="wafer,nm\n12345678901234567,100\n12345678901234568,200\n")
    assert "rounding" in out.wrong["tables/a"]
    assert rows(place(joined(kind=NUM), a="w,n\n1.5,10\n2,20\n", b="wafer,nm\n2,100\n3,200\n"), order="n") == [(1.5, 10, None), (2.0, 20, 100)]
    assert rows(place(joined(kind=NUM), a="w,n\n12345678901234568,20\n", b="wafer,nm\n12345678901234567,100\n12345678901234568,200\n")) == [(12345678901234568, 20, 200)]


def test_long_decimals_stay_whole_up_to_bigint(tmp_path, duckdb):
    whole, frac = tmp_path / "a.parquet", tmp_path / "frac.parquet"
    duck.query(f"COPY (SELECT 12345678901234567::DECIMAL(38,0) AS serial, 10 AS nm UNION ALL SELECT 12345678901234568::DECIMAL(38,0), 20) TO {duck.text(whole)} (FORMAT parquet)", write=whole)
    duck.query(f"COPY (SELECT 1.5::DECIMAL(18,2) AS serial, 10 AS nm UNION ALL SELECT 2.5::DECIMAL(18,2), 20) TO {duck.text(frac)} (FORMAT parquet)", write=frac)
    f_num = one({"serial": NUM, "nm": NUM}, {"step": "keep", "where": [["serial", "=", 12345678901234567]]})
    f_cat = one({"serial": CAT, "nm": NUM})
    f_frac = one({"serial": NUM, "nm": NUM})
    for f, name in ((f_num, "a.parquet"), (f_cat, "a.parquet"), (f_frac, "frac.parquet")):
        f["tables"]["a"]["from"]["file"] = name
    assert rows(run.Run(tmp_path, tmp_path / "h1").go(f_num, today=TODAY)) == [(12345678901234567, 10)]
    assert rows(run.Run(tmp_path, tmp_path / "h2").go(f_cat, today=TODAY)) == [("12345678901234567", 10), ("12345678901234568", 20)]
    assert rows(run.Run(tmp_path, tmp_path / "h3").go(f_frac, today=TODAY)) == [(1.5, 10), (2.5, 20)]
    f_cat["tables"]["a"]["from"]["file"] = "frac.parquet"
    assert "not a text" in run.Run(tmp_path, tmp_path / "h4").go(f_cat, today=TODAY).wrong["tables/a"]


def test_an_empty_text_in_a_charts_where_leaves_empty_cells_out(place):
    a_csv = "lot,nm\n" + "".join(f"L{i:02d},10\n" for i in range(1, 55)) + ",500\n,500\n"
    f = one({"lot": CAT, "nm": NUM}, limits={"a": {"nm": {"high": 100}}}, charts={
        "non_empty": {"title": "Known lots", "table": "a", "chart": {"chart": "histogram", "y": "nm", "where": [["lot", "!=", ""]]}},
        "other": {"title": "Not L01", "table": "a", "chart": {"chart": "histogram", "y": "nm", "where": [["lot", "!=", "L01"]]}}})
    out = place(f, a=a_csv)
    assert not out.wrong and out.charts["non_empty"].more[-1] == "Limits of nm: high 100. 0 of 54 values are outside."
    assert out.charts["other"].more[-1] == "Limits of nm: high 100. 2 of 55 values are outside."



def test_limits_also_show_on_a_why_chart_without_y(place):
    a_csv = "tool,nm\nA,10\nA,11\nA,12\nB,50\nB,51\nB,52\n"
    f = one({"tool": CAT, "nm": NUM}, limits={"a": {"nm": {"low": 5, "high": 30}}}, charts={
        "w": {"title": "Why", "table": "a", "chart": {"chart": "why"}},
        "with_y": {"title": "Why nm", "table": "a", "chart": {"chart": "why", "y": "nm"}}})
    out = place(f, a=a_csv)
    assert not out.wrong and "Limits of nm: low 5, high 30. 3 of 6 values are outside." in out.charts["w"].more
    assert "Limits of nm: low 5, high 30. 3 of 6 values are outside." in out.charts["with_y"].more



@pytest.mark.parametrize(("where", "column"), [
    ("WHERE lot IN ({lots})", "lot"), ("JOIN x ON x.a = w.a AND w.[LOT] IN ({lots})", "lot"), ("WHERE (\"Lot\" IN ({lots}) OR b = 1)", "lot"), ("WHERE Tool_ID IN ({lots})", "tool"),
    ("WHERE lot NOT IN ({lots})", ""), ("WHERE NOT lot IN ({lots})", ""), ("WHERE upper(lot) IN ({lots})", ""), ("WHERE 'x' + lot IN ({lots})", ""),
    ("WHERE other IN ({lots})", ""), ("WHERE n IN ({lots})", ""), ("WHERE lot IN ({lots}) AND tool_id IN ({lots})", ""), ("WHERE lot IN ({lots}) GROUP BY lot", ""), ("WHERE lot IN ({lots}) LIMIT 5", "")])
def test_the_column_that_a_list_picks_in_a_query(where, column):
    t = {"from": {"database": "snowflake/a/b", "sql": ["SELECT * FROM w", where]}, "expect": {**LOT, "tool": {"kind": "category", "column": "TOOL_ID"}}}
    assert run._picked(t, "lots") == column
    assert run._picked({**t, "steps": [{"step": "keep"}]}, "lots") == ""  # it may take the last row of a value


def test_ordinary_and_long_whole_number_inputs_and_phases(place):
    f = {
        "mentat": 1, "id": "s3r1al0002", "version": 1, "name": "Serials",
        "inputs": [
            {"name": "s", "ask": "Serial", "type": "number", "start": 42.0},
            {"name": "c", "ask": "Code", "type": "choice", "choices": ["00123", "12345678901234567"], "empty": "All", "start": None},
        ],
        "tables": {"u": {"from": {"file": "u.csv"}, "expect": {"s": {"kind": "number"}, "c": {"kind": "category"}, "v": {"kind": "number"}},
                         "steps": [{"id": "k", "step": "keep", "where": [["s", "=", "{s}"], ["c", "=", "{c}"]]}]}},
        "charts": {"h": {"title": "S={s} C={c}", "table": "u", "chart": {"chart": "histogram", "y": "v"}}},
    }
    csv_text = "s,c,v\n42,00123,1.5\n,00123,2.0\n-12345678901234567,12345678901234567,9.0\n-12345678901234568,12345678901234567,99.0\n150,00123,5.0\n"
    got_42 = place(f, runfile._inputs(f, ["s=42.0", "c=00123"]), u=csv_text)
    assert got_42.tables["u"].rows == 1 and got_42.titles["h"] == "S=42 C=00123"
    got_exp = place(f, runfile._inputs(f, ["s=1.5E2"]), u=csv_text)
    assert got_exp.tables["u"].rows == 1 and got_exp.titles["h"] == "S=150 C=All"
    got_neg = place(f, runfile._inputs(f, ["s=-12345678901234567", "c=12345678901234567"]), u=csv_text)
    assert got_neg.tables["u"].rows == 1 and got_neg.titles["h"] == "S=-12345678901234567 C=12345678901234567"
    assert runfile._inputs(f, ["s=12.5"])["s"] == 12.5
    for huge in ("9" * 65, "9" * 500, "9" * 5000, "123abc"):
        with pytest.raises(Bad, match="Serial: a number belongs here"):
            run.filled_in(f, runfile._inputs(f, [f"s={huge}"]), TODAY)
    assert spec.same(1, "1.0") and not spec.same(100000000000000000, "100000000000000001")
    assert spec.same(".5", "0.5") and spec.same("+1", "1") and spec.same("1.", "1") and not spec.same("before", "after")
