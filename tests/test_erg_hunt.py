"""What a bug hunt on Dec 28 2026 found in the search for causes, each with its case."""
import random
import sys

import pytest
from test_erg_search import day, find  # noqa: F401

from mentat.erg import data, duck, layout, search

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


def test_a_lot_is_the_unit_where_every_column_is_a_whole_number(tmp_path, duckdb):
    r = random.Random(4)
    lots = [(1001 + i, r.randint(1, 4), r.randint(1, 3), r.gauss(500, 40)) for i in range(150)]
    f = tmp_path / "t.csv"
    f.write_text("lot,press,coater,wafer,hardness\n" + "".join(f"{lot},{press},{coater},{w},{round(level + r.gauss(0, 5))}\n" for lot, press, coater, level in lots for w in range(1, 11)))
    t = data.table(f, tmp_path / "home")
    about = layout.read(t, lambda sql: duck.query(sql, t.files))
    assert (about.unit, about.units, about.coded) == ("lot", 150, ["press", "coater"])


def test_one_wild_reading_does_not_turn_the_direction_of_a_press(find):  # noqa: F811
    def row(i, r):
        press = r.choice("123")
        return {"press": f"P{press}", "coater": r.choice(["C1", "C2"]), "hardness": 100 - 1.5 * (press == "2") + 9000 * (i == wild and press == "2")}
    for wild in range(50, 60):
        best = find(row, n=300).finds[0]
        assert best.column == "press" and best.tools[0].name == "P2" and best.tools[0].gap == pytest.approx(-1.5, abs=0.5)


def test_a_press_that_mostly_runs_high_and_often_fails_is_low(find):  # noqa: F811
    """The score and the sentence have to agree, whatever the press's own spread is."""
    for seed in range(8):
        q = random.Random(seed)

        def row(i, r, q=q):
            press = q.choice("1234")
            return {"press": f"P{press}", "coater": q.choice(["C1", "C2"]), "hardness": 100 if press != "2" else 97.5 if q.random() < 0.35 else 100.3}
        found = {f.column: f for f in find(row, n=400).finds}
        p2 = next((t for t in found["press"].tools if t.name == "P2"), None)
        assert p2 is None or p2.p >= 0.05 or p2.gap < -0.3


def _whole(tmp_path, head, rows):
    f = tmp_path / "t.csv"
    f.write_text(head + "\n" + "".join(",".join(map(str, r)) + "\n" for r in rows))
    t = data.table(f, tmp_path / "home")
    return layout.read(t, lambda sql: duck.query(sql, t.files))


def test_no_day_or_operator_is_taken_for_the_lot(tmp_path, duckdb):
    r = random.Random(1)
    days = [(i // 5 + 1, i // 35 + 1, i // 150 + 1, r.randint(1, 4), r.randint(1, 3), round(r.gauss(500, 10))) for i in range(600)]
    assert _whole(tmp_path, "day,week,month,press,coater,hardness", days).unit is None
    people = [(r.randint(1, 30), r.randint(1, 3), r.randint(1, 4), round(r.gauss(500, 10))) for i in range(600)]
    assert _whole(tmp_path, "operator,shift,press,hardness", people).unit is None


def test_the_slope_of_a_mostly_empty_count(find):  # noqa: F811
    best = find(lambda i, r: {"press": r.choice(["P1", "P2"]), "spots": (x := r.randint(1, 20) * (r.random() < 0.15)), "hardness": 100 - 0.5 * x}, n=600).finds[0]
    assert best.column == "spots" and best.line.slope == pytest.approx(-0.5, abs=0.1)


def test_a_lot_in_numbers_that_is_not_taken_is_named(tmp_path, duckdb):
    r = random.Random(6)
    lots = [(i + 1000, r.randint(1, 4), r.randint(1, 3)) for i in range(100)]
    about = _whole(tmp_path, "lot,press,coater,wafer,site,hardness", [(*lot, w, s, round(r.gauss(500, 10))) for lot in lots for w in range(1, 4) for s in range(1, 3)])
    assert (about.unit, about.repeats) == (None, "lot")


def test_a_sensor_off_for_a_stretch_gives_no_tiny_slope(find):  # noqa: F811
    for seed in range(4):
        q = random.Random(seed)

        def row(i, r, q=q):
            x = q.uniform(5, 15)
            return {"press": q.choice(["P1", "P2"]), "blend": x * (100 if 200 < i < 300 and q.random() < 0.3 else 1), "hardness": 100 - 0.4 * x}
        line = find(row, n=500).finds[0].line
        assert line is None or -0.6 < line.slope < -0.2
