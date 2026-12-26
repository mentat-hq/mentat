"""Numbers and times as people and databases write them (src/mentat/erg/columns.py). The time cases are standing ones the person asked for:
what Snowflake, SQL Server, Oracle, Excel and others write goes in, and what mentat takes it for comes out."""
import sys

import pytest

from mentat.erg import data, duck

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
    "names": (["007", "010", "1", "2"], ["007", "010", "1", "2"], ""),
    "serial": (["123456789012345678", "123456789012345679", "1", "-2"], ["123456789012345678", "123456789012345679", "1", "-2"], ""),
    "long": (["12345678901234567890", "12345678901234567891", "1", "2"], ["12345678901234567890", "12345678901234567891", "1", "2"], ""),
    "lots": (["23E04", "1E5", "7", "8"], ["23E04", "1E5", "7", "8"], ""),
    "european": (["1.234,56", "12,5", "0,25", "1"], ["1234.56", "12.5", "0.25", "1.0"], "the decimal point"),
    "huge": (["1.5", "1e400", "2.5", "3"], ["1.5", "1e400", "2.5", "3"], ""),
    "spaces": (["1.5 ", "\u00a02.5", " 3", "4"], ["1.5", "2.5", "3.0", "4.0"], ""),
    "marks": (["-", "+", "None", "NA"], ["-", "+", "None", "NA"], ""),
    "odd": (["1.5", "Infinity", "NAN", ".5"], ["1.5", None, None, "0.5"], ""),
    "half": (["1.5", "x", "y", "2"], ["1.5", "x", "y", "2"], ""),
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


@pytest.mark.parametrize("word, note, kind", [("overload", "1 of 41 values are no numbers, such as 'overload', and count as empty", "number"), ("1207A", "stays text", "text")])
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
    "week": (["2026-W40", "2026-W41"], ["2026-W40", "2026-W41"], "", ""),
    "no_date": (["2026-12-26", "2026-12-36"], ["2026-12-26", "2026-12-36"], "", "1 of 2 values are no times"),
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
