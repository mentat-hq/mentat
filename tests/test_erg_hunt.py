"""What a bug hunt on Dec 28 2026 found in the search for causes, each with its case."""
import random
import sys

import pytest
from test_erg_search import day, find  # noqa: F401

from mentat.erg import chart, data, duck, layout, search, why

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


def test_one_huge_reading_is_no_crash(tmp_path, duckdb):
    f = tmp_path / "t.parquet"
    duck.query(f"COPY (SELECT 'P' || (hash(i) % 3) press, CASE i WHEN 50 THEN 1e308 ELSE (hash(i * 3) % 1000) / 100.0 - 3 * (hash(i) % 3 = 1)::INT END::DOUBLE y FROM range(300) t(i)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    ask = lambda sql: duck.query(sql, t.files)
    assert search.search(t.rows_sql, layout.read(t, ask), "y", ask).finds[0].column == "press"


def test_chambers_that_alternate_survive_the_thinning(tmp_path, duckdb):
    r, f = random.Random(1), tmp_path / "t.csv"
    f.write_text("chamber,hardness\n" + "".join(f"C{i % 2},{100 - 2 * (i % 2) + r.gauss(0, 1):.2f}\n" for i in range(40_000)))
    t = data.table(f, tmp_path / "home")
    ask = lambda sql: duck.query(sql, t.files)
    found = search.search(t.rows_sql, layout.read(t, ask), "hardness", ask)
    assert found.finds and found.finds[0].column == "chamber" or "chamber" in found.rounds


def test_one_glitch_of_a_sensor_does_not_turn_the_direction(find):  # noqa: F811
    def row(i, r):
        x = r.uniform(5, 15)
        return {"press": r.choice(["P1", "P2"]), "blend": f"{x if i != 77 else 9000:.2f}", "hardness": 100 - 0.6 * x if i != 77 else 104}
    best = find(row).finds[0]
    assert best.column == "blend" and best.p < 0.05 and best.line.r < 0


def test_the_way_in_is_no_copy_of_the_way_out(find):  # noqa: F811
    def row(i, r):
        x = r.gauss(200, 5)
        return {"press": r.choice(["P1", "P2"]), "temp_in": f"{x:.2f}", "temp_out": x}
    found = find(row, y="temp_out")
    assert not found.copies and found.finds[0].column == "temp_in"


def test_a_sensor_beside_the_measurement_is_no_copy():
    same = search._again
    assert same("hardness_kg", "mean hardness") and same("temp_in", "mean temp_in") and same("hardness", "hardness in")
    assert not same("temp", "temp recipe") and not same("temp chamber", "temp") and not same("temp_in", "temp_out")


def _why(tmp_path, rows, **more):
    f = tmp_path / "why.csv"
    f.write_text("\n".join(rows) + "\n")
    return chart.answer(f, {"chart": "why", "y": "hardness"} | more, tmp_path / "home").text()


def test_a_bad_press_with_most_batches_is_not_turned_into_a_good_one(tmp_path, duckdb):
    """P1 has 70% of the batches and is low, P3 too few to tell. "P2 runs higher than the others" would blame the healthy one."""
    for seed in range(4):
        r = random.Random(seed)
        rows = [f"B{i},{(p := r.choices(['P1', 'P2', 'P3'], (70, 28, 2))[0])},C{r.randint(1, 3)},{100 - 1.5 * (p == 'P1') + r.gauss(0, 1):.3f}" for i in range(400)]
        assert "lower with press P1 than with P2" in _why(tmp_path, ["batch,press,coater,hardness", *rows]).split("\n")[0]


def test_a_number_that_is_filled_twice_is_no_crash(tmp_path, duckdb):
    r = random.Random(3)
    rows = [f"P{r.randint(1, 2)},{'' if i not in (50, 55) else i},{r.gauss(100, 1) if i not in (50, 55) else 101:.2f}" for i in range(200)]
    assert "hardness" in _why(tmp_path, ["press,probe,hardness", *rows])


def test_a_lot_is_the_unit_where_every_column_is_a_whole_number(tmp_path, duckdb):
    r = random.Random(4)
    lots = [(1001 + i, r.randint(1, 4), r.randint(1, 3), r.gauss(500, 40)) for i in range(150)]
    f = tmp_path / "t.csv"
    f.write_text("lot,press,coater,wafer,hardness\n" + "".join(f"{lot},{press},{coater},{w},{round(level + r.gauss(0, 5))}\n" for lot, press, coater, level in lots for w in range(1, 11)))
    t = data.table(f, tmp_path / "home")
    about = layout.read(t, lambda sql: duck.query(sql, t.files))
    assert (about.unit, about.units, about.coded) == ("lot", 150, ["press", "coater"])


def test_wild_readings_among_equal_ones_do_not_hide_a_press(tmp_path, duckdb):
    """More than 80% of the batches have no defect at all, so the usual spread is zero."""
    r = random.Random(5)
    rows = [f"P{(p := r.randint(1, 4))},C{r.randint(1, 2)},{40_000 if i == 77 else r.randint(1, 3) * (r.random() < (0.3 if p == 3 else 0.02))}" for i in range(400)]
    assert "higher with press P3" in _why(tmp_path, ["press,coater,defects", *rows], y="defects").split("\n")[0]


def test_one_wild_reading_does_not_turn_the_direction_of_a_press(find):  # noqa: F811
    def row(i, r):
        press = r.choice("123")
        return {"press": f"P{press}", "coater": r.choice(["C1", "C2"]), "hardness": 100 - 1.5 * (press == "2") + 9000 * (i == wild and press == "2")}
    for wild in range(50, 60):
        best = find(row, n=300).finds[0]
        assert best.column == "press" and best.tools[0].name == "P2" and best.tools[0].gap == pytest.approx(-1.5, abs=0.5)


def test_what_was_held_fixed_is_said_in_full():
    f = search.Find("rack", 0.01, 4.0, [], behind="coater", held=["press"])
    found = search.Result(300, 3, 300, [f], [], 1.0, 300, 0, [], [])
    assert "with coater and press held fixed nothing is left of it" in why._doubts("hardness", [], found, "batch")[0]


def test_a_number_that_stands_for_no_value_is_named(tmp_path, duckdb):
    r = random.Random(6)
    rows = [f"P{r.randint(1, 2)},{1e300 if i == 9 else r.uniform(5, 15):.2f},{r.gauss(100, 1):.2f}" for i in range(200)]
    assert "count as empty: blend" in _why(tmp_path, ["press,blend,hardness", *rows])
