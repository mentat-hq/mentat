"""Known gaps of the search for causes, found by a bug hunt on Dec 28 2026. Each stays marked until its fix, which takes the mark off:
the search doesn't go to main before that.

Two more of the hunt didn't show in tries of our own: a bad press with 55 to 90% of the batches was always the one named (gaps of 1.5 to 30
spreads, 2 to 5 presses), and a number with two values didn't crash. The hunt's own files have to settle those."""
import random
import sys

import pytest

from mentat.erg import data, duck, layout, search
from test_erg_search import day, find  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


def gap(why, raises=AssertionError):
    return pytest.mark.xfail(reason=why, raises=raises, strict=True)


@gap("the second round squares it", OverflowError)
def test_one_huge_reading_is_no_crash(tmp_path, duckdb):
    f = tmp_path / "t.parquet"
    duck.query(f"COPY (SELECT 'P' || (hash(i) % 3) press, CASE i WHEN 50 THEN 1e308 ELSE (hash(i * 3) % 1000) / 100.0 - 3 * (hash(i) % 3 = 1)::INT END::DOUBLE y FROM range(300) t(i)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    ask = lambda sql: duck.query(sql, t.files)  # noqa: E731
    assert search.search(t.rows_sql, layout.read(t, ask), "y", ask).finds[0].column == "press"


@gap("every k-th batch is always the same chamber")
def test_chambers_that_alternate_survive_the_thinning(tmp_path, duckdb):
    r, f = random.Random(1), tmp_path / "t.csv"
    f.write_text("chamber,hardness\n" + "".join(f"C{i % 2},{100 - 2 * (i % 2) + r.gauss(0, 1):.2f}\n" for i in range(40_000)))
    t = data.table(f, tmp_path / "home")
    ask = lambda sql: duck.query(sql, t.files)  # noqa: E731
    found = search.search(t.rows_sql, layout.read(t, ask), "hardness", ask)
    assert found.finds and found.finds[0].column == "chamber" or "chamber" in found.rounds


@gap("the line takes the readings as they are, the score takes ranks")
def test_one_glitch_of_a_sensor_does_not_turn_the_direction(find):  # noqa: F811
    def row(i, r):
        x = r.uniform(5, 15)
        return {"press": r.choice(["P1", "P2"]), "blend": f"{x if i != 77 else 9000:.2f}", "hardness": 100 - 0.6 * x if i != 77 else 104}
    best = find(row).finds[0]
    assert best.column == "blend" and best.p < 0.05 and best.line.r < 0


@gap("in and out are dropped from the name")
def test_the_way_in_is_no_copy_of_the_way_out(find):  # noqa: F811
    def row(i, r):
        x = r.gauss(200, 5)
        return {"press": r.choice(["P1", "P2"]), "temp_in": f"{x:.2f}", "temp_out": x}
    found = find(row, y="temp_out")
    assert not found.copies and found.finds[0].column == "temp_in"
