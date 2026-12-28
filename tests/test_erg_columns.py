"""Numbers and times as people and databases write them (src/mentat/erg/columns.py). The time cases are standing ones the person asked for:
what Snowflake, SQL Server, Oracle, Excel and others write goes in, and what mentat takes it for comes out."""
import sys

import pytest

from mentat.erg import chart, columns, data, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


FOUND = {}


@pytest.fixture
def seen(tmp_path_factory, duckdb):
    """Reads a file with one column per case, once for all of them: (table, {column: values})."""
    def read(name, columns, sep="\t"):
        if name not in FOUND:
            f = tmp_path_factory.mktemp("data") / f"{name}.csv"
            f.write_text("".join(sep.join(r) + "\n" for r in [columns, *zip(*columns.values())]))
            t = data.table(f, f.parent / "home")
            got = duck.query(f"SELECT CAST(COLUMNS(*) AS VARCHAR) FROM {t.rows_sql}", t.files)[0]
            FOUND[name] = t, {c: [r[c] for r in got] for c in columns}
        return FOUND[name]
    return read


NUMBERS = {  # cells, what they are, what the note says
    "comma": (["49,63", "51.2", "n/a", "-"], ["49.63", "51.2", None, None], "a comma was read as the decimal point"),
    "thousands": (["1,234.5", "1,234,567", "12", ""], ["1234.5", "1234567.0", "12.0", None], "a comma was read as thousands"),
    "both": (["12,5", "1,234.5", "1", "2"], ["12.5", "1234.5", "1.0", "2.0"], "the decimal point"),
    "names": (["007", "010", "1", "2"], ["007", "010", "1", "2"], "2 of 4 numbers look like names, such as 007"),
    "zeros": (["001", "002", "003", "004"], ["001", "002", "003", "004"], ""),
    "serial": (["123456789012345678", "123456789012345679", "1", "-2"], ["123456789012345678", "123456789012345679", "1", "-2"], ""),
    "long": (["12345678901234567890", "12345678901234567891", "1", "2"], ["12345678901234567890", "12345678901234567891", "1", "2"], "too long to be exact, so it stays text"),
    "lots": (["23E04", "1E5", "7", "8"], ["23E04", "1E5", "7", "8"], "look like names"),
    "european": (["1.234,56", "12,5", "0,25", "1"], ["1234.56", "12.5", "0.25", "1.0"], "the decimal point"),
    "huge": (["1.5", "1e400", "2.5", "3"], ["1.5", "1e400", "2.5", "3"], "1 of 4 values look like names"),
    "spaces": (["1.5 ", "\u00a02.5", " 3", "4"], ["1.5", "2.5", "3.0", "4.0"], ""),
    "marks": (["-", "+", "None", "NA"], ["-", "+", "None", "NA"], ""),
    "odd": (["1.5", "Infinity", "NAN", ".5"], ["1.5", None, None, "0.5"], ""),
    "half": (["1.5", "x", "y", "2"], ["1.5", "x", "y", "2"], ""),
    "whole": (["1.0", "2.0", "7.0", "n/a"], ["1", "2", "7", None], ""),
    "percent": (["12.5%", "3 %", "-0.5%", "n/a"], ["12.5", "3.0", "-0.5", None], "read as numbers in %"),
    "mm": (["3.2 mm", "1,5 mm", "4mm", "2 mm"], ["3.2", "1.5", "4.0", "2.0"], "read as numbers in mm"),
    "nm": (["150nm", "200nm", "150nm", "300nm"], ["150", "200", "150", "300"], "read as numbers in nm"),
    "units": (["3.2 mm", "4 um", "5 mm", "6 mm"], ["3.2 mm", "4 um", "5 mm", "6 mm"], "different units, such as mm and um"),
    "no_unit": (["3.2 mm", "4", "5 mm", "6 mm"], ["3.2 mm", "4", "5 mm", "6 mm"], "such as '3.2 mm', so it stays text"),
    "letter": (["1207A", "1208A", "1209A", "1210A"], ["1207A", "1208A", "1209A", "1210A"], ""),
    "grade": (["1.2b2", "1.3b2", "1.4b2", "2.0b2"], ["1.2b2", "1.3b2", "1.4b2", "2.0b2"], "doesn't know 'b2' behind its numbers as a unit, so it stays text"),
    "money": (["$12.50", "$3", "$4", "$5"], ["$12.50", "$3", "$4", "$5"], "4 of 4 values are no numbers, such as '$"),
    "limit": (["<0.1", "0.5", "0.6", "0.7"], ["<0.1", "0.5", "0.6", "0.7"], "1 of 4 values are no numbers, such as '<0.1', so it stays text"),
    "part": (["12_3", "1_000", "7", "8"], ["12_3", "1_000", "7", "8"], ""),
}


@pytest.mark.parametrize("case", NUMBERS)
def test_numbers(seen, case):
    t, got = seen("numbers", {k: v[0] for k, v in NUMBERS.items()})
    _, want, note = NUMBERS[case]
    said = [n for n in t.notes if n.startswith(f"{case}: ")]
    assert got[case] == want
    assert note in said[0] if note else not said


def test_a_semicolon_file_has_decimal_commas(seen):
    t, got = seen("semi", {"a": ["1,234", "2,345"], "b": ["0,5", "1,234,567"], "c": ["1,25", "2,75"]}, ";")
    assert got == {"a": ["1.234", "2.345"], "b": ["0.5", "1234567.0"], "c": ["1.25", "2.75"]} and len(t.notes) == 3


@pytest.mark.parametrize("word, note, kind", [("overload", "1 of 41 values are no numbers, such as 'overload', and count as empty", "number"), ("1207A", "stays text", "text"), (">1000", "stays text", "text")])
def test_a_word_between_numbers(seen, word, note, kind):
    t, _ = seen(word, {"v": ["1.5" if kind == "number" else "1207"] * 40 + [word]})
    assert note in t.notes[0] and (t.columns["v"].kind == "number") == (kind == "number")


Z = "the file marks its times as UTC. Some databases do that to local times too"
ONE_CLOCK = {  # two cells, what they mean, the zone, what the note says
    "snowflake_ntz": (["2026-12-26 01:45:00.000", "2026-03-08 02:30:00.000"], ["2026-12-26 01:45:00", "2026-03-08 02:30:00"], "", ""),  # that hour never was in New York
    "snowflake_tz": (["2026-12-26 01:45:00.000 -0500", "2026-12-27 01:45:00.123456789 -0500"], ["2026-12-26 01:45:00", "2026-12-27 01:45:00.123456"], "UTC-05:00", ""),
    "sqlserver_offset": (["2026-07-01 01:45:00.0000000 -05:00", "2026-07-02 01:45:00.1234567 -05:00"], ["2026-07-01 01:45:00", "2026-07-02 01:45:00.123456"], "UTC-05:00", ""),
    "iso_offset": (["2026-12-26T01:45:00-05:00", "2026-12-26T01:45:00-0500"], ["2026-12-26 01:45:00"] * 2, "UTC-05:00", ""),
    "sqlserver": (["2026-12-26 01:45:00.997", "2026-12-26 01:45:00.1234567"], ["2026-12-26 01:45:00.997", "2026-12-26 01:45:00.123456"], "", ""),
    "sqlserver_text": (["Dec 26 2026  1:45AM", "Jan  2 2026 11:45PM"], ["2026-12-26 01:45:00", "2026-01-02 23:45:00"], "", "read as month, day, year"),
    "iso": (["2026-12-26T01:45:00", "2026-12-26T01:45"], ["2026-12-26 01:45:00"] * 2, "", ""),
    "iso_date": (["2026-12-26", "2026/1/2"], ["2026-12-26", "2026-01-02"], "", ""),
    "oracle": (["26-DEC-26", "02-JAN-69"], ["2026-12-26", "1969-01-02"], "", "read as day, month, year"),
    "oracle_time": (["26-DEC-26 01.45.00.000000 AM", "26-DEC-26 01.45.00.000000 PM"], ["2026-12-26 01:45:00", "2026-12-26 13:45:00"], "", "day, month, year"),
    "excel": (["12/26/2026 1:45", "1/2/2026 13:45"], ["2026-12-26 01:45:00", "2026-01-02 13:45:00"], "", "month, day, year"),
    "excel_ampm": (["12/26/2026 1:45:00 AM", "1/2/2026 1:45:00 PM"], ["2026-12-26 01:45:00", "2026-01-02 13:45:00"], "", "month, day, year"),
    "excel_number": (["46382.0729", "46383.5"], ["46382.0729", "46383.5"], "", ""),
    "european": (["26.12.2026 01:45", "2.1.2026 13:45"], ["2026-12-26 01:45:00", "2026-01-02 13:45:00"], "", "day, month, year"),
    "european_slash": (["26/12/2026", "02/01/2026"], ["2026-12-26", "2026-01-02"], "", "day, month, year"),
    "short_year": (["31/12/26", "01/02/26"], ["2026-12-31", "2026-02-01"], "", "day, month, year"),
    "either": (["01/02/2026", "03/04/2026"], ["2026-01-02", "2026-03-04"], "", "read as month, day, year. It could also be day, month, year"),
    "either_dense": (["01/11/2026", "09/11/2026"], ["2026-11-01", "2026-11-09"], "", "read as day, month, year. It could also be month, day, year"),
    "part_zoned": (["2026-12-26 01:45:00", "2026-12-26T01:45:00Z"], ["2026-12-26 01:45:00", "2026-12-26T01:45:00Z"], "", "some have none, so it stays text"),
    "week": (["2026-W40", "2026W41"], ["2026-09-28", "2026-10-05"], "", "2026-W40 was read as the week from Monday 2026-09-28 on"),
    "week_w": (["2026W40", "2026W41"], ["2026-09-28", "2026-10-05"], "", "2026W40 was read"),
    "week_53": (["2020-W53", "2021-W01"], ["2020-12-28", "2021-01-04"], "", "Monday"),
    "no_week": (["2025-W53", "2026-W54"], ["2025-W53", "2026-W54"], "", ""),  # 2025 has 52
    "month": (["2026-01", "2026/12"], ["2026-01-01", "2026-12-01"], "", "2026-01 was read as the month from 2026-01-01 on"),
    "quarter": (["2026-Q1", "2026Q4"], ["2026-01-01", "2026-10-01"], "", "quarter from 2026-01-01"),
    "batch": (["2026-13", "2026-77"], ["2026-13", "2026-77"], "", ""),
    "both_orders": (["12/26/2026", "26/12/2026"], ["12/26/2026", "26/12/2026"], "", "some of its dates have the day first and others the month, so it stays text"),
    "no_date": (["2026-12-26", "2026-12-36"], ["2026-12-26", "2026-12-36"], "", "1 of 2 values is no date that mentat can read, such as '2026-12-36', so it stays text"),
}
UTC = {
    "summer_ends": (["2026-11-01 01:30:00.000 -0400", "2026-11-01 01:30:00.000 -0500"], ["2026-11-01 05:30:00", "2026-11-01 06:30:00"], "UTC", "UTC-05:00 and UTC-04:00 (summer time)"),
    "summer_starts": (["2026-03-08 01:59:59 -0500", "2026-03-08 03:00:00 -0400"], ["2026-03-08 06:59:59", "2026-03-08 07:00:00"], "UTC", "(summer time)"),
    "beside": (["2026-10-31 08:00:00 -0500", "2026-11-01 08:00:00 -0500"], ["2026-10-31 13:00:00", "2026-11-01 13:00:00"], "UTC", "those of another column aren't"),  # else a duration would be 5 hours off
    "no_zone": (["2026-10-31 08:00:00", "2026-11-01 08:00:00"], ["2026-10-31 08:00:00", "2026-11-01 08:00:00"], "", "can't be compared"),
    "india": (["2026-12-26T01:45+05:30", "2026-12-26T01:45Z"], ["2026-12-25 20:15:00", "2026-12-26 01:45:00"], "UTC", "UTC and UTC+05:30"),
    "z": (["2026-12-26T06:45:00Z", "2026-12-26T06:45:00.123z"], ["2026-12-26 06:45:00", "2026-12-26 06:45:00.123"], "UTC", Z),
    "zero": (["2026-12-26 06:45:00 +0000", "2026-12-26 06:45:00 UTC"], ["2026-12-26 06:45:00"] * 2, "UTC", Z),
    "basic": (["20261226T014500Z", "20261226T014501Z"], ["2026-12-26 01:45:00", "2026-12-26 01:45:01"], "UTC", Z),
}


@pytest.mark.parametrize("name, case", [(n, c) for n, cases in (("one", ONE_CLOCK), ("utc", UTC)) for c in cases])
def test_times(seen, monkeypatch, name, case):
    monkeypatch.setenv("TZ", "Asia/Tokyo")  # this computer's zone changes nothing
    cases = {"one": ONE_CLOCK, "utc": UTC}[name]
    t, got = seen(name, {k: v[0] for k, v in cases.items()})
    _, want, zone, note = cases[case]
    said = [n for n in t.notes if n.startswith(f"{case}: ")]
    assert got[case] == want and t.columns[case].zone == zone
    assert note in said[0] if note else not said


def test_all_utc_stays_as_written(seen):
    t, got = seen("allz", {"a": ["2026-12-26T06:45:00Z", "2026-12-27T06:45:00+00:00"]})
    assert got["a"] == ["2026-12-26 06:45:00", "2026-12-27 06:45:00"] and t.columns["a"].says() == "time, 2026-12-26 06:45:00 to 2026-12-27 06:45:00 UTC"


@pytest.mark.parametrize("cells, bad", [([f"2026-11-{d:02}" for d in range(1, 30)], "pending"), ([f"11/{d}/2026" for d in range(1, 30)], "TBD"), ([f"2026-W{w}" for w in range(20, 49)], "shutdown"), (["2026-11-02T08:00:00Z"] * 29, "?")])
def test_one_bad_date_leaves_the_others(seen, cells, bad):
    t, got = seen(f"bad{bad}", {"at": [*cells[:7], bad, *cells[7:]]})
    assert t.columns["at"].kind == "time" and t.columns["at"].empty == 1 and got["at"][7] is None
    assert t.notes[0].startswith(f"at: 1 of 30 values is no date that mentat can read, such as '{bad}', and counts as empty")


@pytest.mark.parametrize("name, cells, first, per", [
    ("made", ["20261102", "20261130"], "2026-11-02", ""), ("made", ["20261102", "20261131"], None, ""), ("lot", ["19891102", "19891103"], None, ""),
    ("yyyymm", ["202612", "202701"], "2026-12-01", "month"), ("ProdWeek", ["202602", "202612"], "2026-01-05", "week"), ("date", ["202612", "202640"], "2026-03-16", "week"),
    ("lot_id", ["20261102", "20261103"], None, ""), ("lot_date", ["20261102", "20261103"], "2026-11-02", ""), ("order_no", ["202612", "202613"], None, ""), ("week", ["2652", "2701"], None, ""), ("month", ["202600", "202601"], None, ""), ("week", ["52", "1"], None, "")])
@pytest.mark.parametrize("kind", ["csv", "parquet"])
def test_dates_as_whole_numbers(tmp_path, duckdb, name, cells, first, per, kind):
    f = tmp_path / f"a.{kind}"
    if kind == "csv":
        f.write_text("\n".join([name, *cells]) + "\n")
    else:
        duck.query(f"COPY (SELECT unnest([{', '.join(cells)}])::DOUBLE {duck.name(name)}) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    c = t.columns[name]
    assert (c.kind, c.per) == ("time" if first else "number", per) and c.whole != bool(first)
    assert not first and not t.notes or c.low == first and f"{min(cells)} was read as the" in t.notes[0]
    assert duck.query(f"SELECT min({duck.name(name)})::VARCHAR v FROM {t.rows_sql}", t.files)[0][0]["v"] == c.low


def test_names_that_differ_only_in_capitals_are_told(seen):
    t, got = seen("capitals", {"tool": ["ETCH01", "ETCH02", "etch02"]})
    assert got["tool"] == ["ETCH01", "ETCH02", "etch02"] and t.notes == ["tool: ETCH02 and etch02 differ only in capital letters and count as different groups"]


def test_numbers_that_a_parquet_file_holds_as_text(tmp_path, duckdb):
    f = tmp_path / "a.parquet"
    duck.query(f"COPY (SELECT * FROM (VALUES ('1.5', 'P1', '2026-11-02', 2::DECIMAL(18, 0)), ('2', 'P2', '2026-11-03', 3)) t(nm, press, day, n)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    assert [c.kind for c in t.columns.values()] == ["category", "category", "category", "number"] and t.columns["n"].whole
    assert t.notes == [f"{c}: the file holds it as text, though it looks like {what}, so it stays text" for c, what in (("nm", "numbers"), ("day", "dates"))]


@pytest.mark.parametrize("name, low, high, what", [("week", "1", "53", "week"), ("Month", "1", "12", "month"), ("year", "2020", "2027", "year"), ("bin", "1", "12", ""), ("power_kw", "5", "50", ""), ("KW", "5", "50", "week"), ("month", "1", "40", ""), ("weeks_open", "1", "40", "")])
def test_a_week_month_or_year_alone(name, low, high, what):
    assert columns.period(name, columns.Column("number", True, 9, 0, low, high, None)) == what


NAMED = {  # what looks like dates or numbers and names something: cells, what the note says
    "wafer_id": (["2026-01", "2026-02", "2026-12"], ""),
    "fiscal": (["2009-10", "2010-11", "2011-12"], ""),
    "tool_no": (["1", "2", "3", "4"] * 10 + ["spare"], "1 of 41 values are no numbers, such as 'spare', so it stays text"),
    "ways": (["2026-11-02"] * 20 + ["11/02/2026"] * 5, "5 of 25 values are no dates"),
    "forms": (["26.12.2026", "12/26/2026", "2026-12-26"], "its dates are written in different ways, so it stays text"),
}


@pytest.mark.parametrize("name", NAMED)
def test_what_stays_text(seen, name):
    cells, note = NAMED[name]
    t, got = seen(name, {name: cells})
    assert got[name] == cells and t.columns[name].kind == "category"
    assert note in t.notes[0] if note else not t.notes


def test_a_date_in_another_form_leaves_the_others(seen):
    t, _ = seen("another", {"day": ["11/02/2026", *(f"2026-11-{d:02}" for d in range(1, 30))]})
    assert t.columns["day"].kind == "time" and t.columns["day"].empty == 1 and "such as '11/02/2026', and counts as empty" in t.notes[0]


def test_a_wide_parquet_file_of_whole_decimals_can_be_compared(tmp_path, duckdb):
    f = tmp_path / "wide.parquet"
    duck.query(f"COPY (SELECT 'P' || (i % 2) tool, i::DOUBLE wall_mm, (i % 3)::VARCHAR of_count, {', '.join(f'(i % 7)::DOUBLE c{n}' for n in range(3000))} FROM range(60) t(i)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    assert all(c.whole for n, c in t.columns.items() if n not in ("tool", "of_count")) and t.columns["c2999"].values == list("0123456")
    assert t.notes == ["of_count: the file holds it as text, though it looks like numbers, so it stays text"]
    assert "c1" in chart.answer(f, {"chart": "compare", "y": "c1", "group": "tool"}, tmp_path / "home").head


@pytest.mark.parametrize("words", ["very low,low,medium,high", "low,med,hi", "S,M,L,XL", "small,medium,large", "Mon,Tue,Wed,Thu,Fri", "January,February,March", "Q1,Q2,Q3,Q4", "Monday,Sat,Sun", "2XS,XS,S,M,L,XL,XXL,3XL,4XL,5XL", "Tues,Wed,Thurs", "Aug,Sept,Oct"])
def test_words_with_a_known_order(words):
    want = words.split(",")
    assert columns.in_order(sorted(want)) == (want, True)


@pytest.mark.parametrize("words", ["ETCH01,ETCH02,ETCH10", "Step 1,Step 2,Step 10", "M,N,S", "M,S", "high,low", "April,June,May,Rosa", "high,low,medium,unknown", "fail,pass", "02134,L,M,XL", "1st,2nd,3rd", "A,a,b"])
def test_other_words_have_none_but_numbers_in_them_count(words):
    want = words.split(",")
    assert columns.in_order(sorted(want)) == (want, False)


def test_what_the_columns_of_a_file_are_used_for(seen):
    t, _ = seen("uses", {"size": ["S", "L", "M"] * 5, "tool": ["T10", "T2", "T1"] * 5, "bin": ["1", "2", "3"] * 5, "n": [str(i) for i in range(15)], "nm": ["1.5", "2", "3"] * 5, "day": ["2026-11-02"] * 15})
    assert [c.use for c in t.columns.values()] == ["ordered", "unordered", "ordered", "measured", "measured", "date"]
    assert t.columns["tool"].values == ["T1", "T2", "T10"] and t.notes == ["size: its values were put in the order S, M, L"]


@pytest.mark.parametrize("kind, whole, different, ranked, use", [("number", True, 12, False, "ordered"), ("number", True, 13, False, "measured"), ("number", False, 3, False, "measured"), ("time", False, 3, False, "date"), ("category", False, 3, True, "ordered"), ("category", False, 3, False, "unordered")])
def test_what_a_column_is_used_for(kind, whole, different, ranked, use):
    assert columns.Column(kind, whole, different, 0, "", "", None, ranked=ranked).use == use
