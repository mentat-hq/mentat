"""Numbers and times as people and databases write them (src/mentat/erg/columns.py): cells of text go in, what mentat takes them for comes out."""
import sys

import pytest

from mentat.erg import columns, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
NUMBERS = {  # cells, what they are, what the note says
    "comma": (["49,63", "51.2", "n/a", "-"], ["49.63", "51.2", None, None], "a comma was read as the decimal point"),
    "both": (["12,5", "1,234.5", "1", "2"], ["12.5", "1234.5", "1.0", "2.0"], "the decimal point"),
    "names": (["007", "010", "1", "2"], ["007", "010", "1", "2"], "2 of 4 numbers look like names, such as 007"),
    "long": (["12345678901234567890", "12345678901234567891", "1", "2"], ["12345678901234567890", "12345678901234567891", "1", "2"], "too long to be exact, so it stays text"),
    "european": (["1.234,56", "12,5", "0,25", "1"], ["1234.56", "12.5", "0.25", "1.0"], "the decimal point"),
    "whole": (["1.0", "2.0", "7.0", "n/a"], ["1", "2", "7", None], ""),
    "mm": (["3.2 mm", "1,5 mm", "4mm", "2 mm"], ["3.2", "1.5", "4.0", "2.0"], "read as numbers in mm"),
    "units": (["3.2 mm", "4 um", "5 mm", "6 mm"], ["3.2 mm", "4 um", "5 mm", "6 mm"], "different units, such as mm and um"),
    "limit": (["<0.1", "0.5", "0.6", "0.7"], ["<0.1", "0.5", "0.6", "0.7"], "1 of 4 values are no numbers, such as '<0.1', so it stays text"),
}
TIMES = {  # cells, what they mean, the zone, what the note says
    "snowflake_tz": (["2026-12-26 01:45:00.000 -0500", "2026-12-27 01:45:00.123456789 -0500"], ["2026-12-26 01:45:00", "2026-12-27 01:45:00.123456"], "UTC-05:00", ""),
    "sqlserver_text": (["Dec 26 2026  1:45AM", "Jan  2 2026 11:45PM"], ["2026-12-26 01:45:00", "2026-01-02 23:45:00"], "", "read as month, day, year"),
    "oracle_time": (["26-DEC-26 01.45.00.000000 AM", "26-DEC-26 01.45.00.000000 PM"], ["2026-12-26 01:45:00", "2026-12-26 13:45:00"], "", "day, month, year"),
    "european_day": (["26.12.2026 01:45", "2.1.2026 13:45"], ["2026-12-26 01:45:00", "2026-01-02 13:45:00"], "", "day, month, year"),
    "either": (["01/02/2026", "03/04/2026"], ["2026-01-02", "2026-03-04"], "", "read as month, day, year. It could also be day, month, year"),
    "week": (["2026-W40", "2026W41"], ["2026-09-28", "2026-10-05"], "", "2026-W40 was read as the week from Monday 2026-09-28 on"),
    "no_week": (["2025-W53", "2026-W54"], ["2025-W53", "2026-W54"], "", ""),  # 2025 has 52
    "both_orders": (["12/26/2026", "26/12/2026"], ["12/26/2026", "26/12/2026"], "", "some of its dates have the day first and others the month, so it stays text"),
    "no_date": (["2026-12-26", "2026-12-36"], ["2026-12-26", "2026-12-36"], "", "1 of 2 values is no date that mentat can read, such as '2026-12-36', so it stays text"),
}


@pytest.fixture
def seen(tmp_path, duckdb):
    """Each column's cells after its fix, what else is known of it, and the notes."""
    def read(cells):
        f = tmp_path / "raw.parquet"
        rows = ", ".join(f"({', '.join(map(duck.text, r))})" for r in zip(*cells.values()))
        duck.query(f"COPY (SELECT * FROM (VALUES {rows}) t({', '.join(map(duck.name, cells))})) TO {duck.text(f)} (FORMAT parquet)", write=f)
        fixes, more, notes = columns.read(list(cells), duck.file(f), False, lambda sql: duck.query(sql, [f]))
        got = duck.query([columns.MACROS, f"SELECT {', '.join(f'CAST({fixes.get(c, duck.name(c))} AS VARCHAR) {duck.name(c)}' for c in cells)} FROM {duck.file(f)};"], [f])[-1]
        return {c: [r[c] for r in got] for c in cells}, more, notes
    return read


def test_numbers(seen):
    got, _, notes = seen({f"{k}{len(v[0])}": v[0] for k, v in NUMBERS.items()})
    for case, (_, want, note) in NUMBERS.items():
        said = [n for n in notes if n.startswith(f"{case}{len(want)}: ")]
        assert got[f"{case}{len(want)}"] == want and (note in said[0] if note else not said), case


def test_times(seen, monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Tokyo")  # this computer's zone changes nothing
    got, more, notes = seen({k: v[0] for k, v in TIMES.items()})
    for case, (_, want, zone, note) in TIMES.items():
        said = [n for n in notes if n.startswith(f"{case}: ")]
        assert got[case] == want and more.get(case, {}).get("zone", "") == zone and (note in said[0] if note else not said), case


@pytest.mark.parametrize("name, low, high, what", [("week", "1", "53", "week"), ("Month", "1", "12", "month"), ("year", "2020", "2027", "year"), ("bin", "1", "12", ""), ("power_kw", "5", "50", ""), ("KW", "5", "50", "week"), ("month", "1", "40", ""), ("weeks_open", "1", "40", "")])
def test_a_week_month_or_year_alone(name, low, high, what):
    assert columns.period(name, columns.Column("number", True, 9, 0, low, high, None)) == what



@pytest.mark.parametrize("words", ["very low,low,medium,high", "low,med,hi", "S,M,L,XL", "small,medium,large", "Mon,Tue,Wed,Thu,Fri", "January,February,March", "Q1,Q2,Q3,Q4", "Monday,Sat,Sun", "2XS,XS,S,M,L,XL,XXL,3XL,4XL,5XL", "Tues,Wed,Thurs", "Aug,Sept,Oct"])
def test_words_with_a_known_order(words):
    want = words.split(",")
    assert columns.in_order(sorted(want)) == (want, True)


@pytest.mark.parametrize("words", ["ETCH01,ETCH02,ETCH10", "Step 1,Step 2,Step 10", "M,N,S", "M,S", "high,low", "April,June,May,Rosa", "high,low,medium,unknown", "fail,pass", "02134,L,M,XL", "1st,2nd,3rd", "A,a,b"])
def test_other_words_have_none_but_numbers_in_them_count(words):
    want = words.split(",")
    assert columns.in_order(sorted(want)) == (want, False)


@pytest.mark.parametrize("kind, whole, different, ranked, use", [("number", True, 12, False, "ordered"), ("number", True, 13, False, "measured"), ("number", False, 3, False, "measured"), ("time", False, 3, False, "date"), ("category", False, 3, True, "ordered"), ("category", False, 3, False, "unordered")])
def test_what_a_column_is_used_for(kind, whole, different, ranked, use):
    assert columns.Column(kind, whole, different, 0, "", "", None, ranked=ranked).use == use
