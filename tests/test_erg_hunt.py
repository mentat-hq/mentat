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
    found = search.Result(300, 3, 300, [f], [], 1.0, 300, 0, [], [], [], False, 0)
    assert "with coater and press held fixed nothing is left of it" in why._doubts("hardness", [], found, "batch")[0]


def test_a_number_that_stands_for_no_value_is_named(tmp_path, duckdb):
    r = random.Random(6)
    rows = [f"P{r.randint(1, 2)},{1e300 if i == 9 else r.uniform(5, 15):.2f},{r.gauss(100, 1):.2f}" for i in range(200)]
    assert "count as empty: blend" in _why(tmp_path, ["press,blend,hardness", *rows])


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


def _sensors(level):
    """2,000 rows of 40 sensors: `level` gives the first one, 30 change in a single row, 3 are set at random and the rest are measured."""
    r = random.Random(7)
    odd = r.sample(range(2000), 30)
    rows = [(level(i, r), *(int(i == at) for at in odd), *(r.randint(1, 4) for _ in range(3)), *(round(r.gauss(50, 9), 3) for _ in range(6)), int(r.random() < 0.07)) for i in range(2000)]
    return ",".join([*(f"s{i:03}" for i in range(40)), "fail"]), rows


@pytest.mark.parametrize("level", [lambda i, r: r.randint(1, 107), lambda i, r: 100 + i // 10], ids=["jumps", "creeps"])
def test_no_sensor_is_taken_for_the_lot(tmp_path, duckdb, level):
    """Sensors that hardly ever change stay the same inside any group of rows, so they can't tell a lot (SECOM)."""
    about = _whole(tmp_path, *_sensors(level))
    assert (about.unit, about.repeats) == (None, "")


def test_a_sensor_that_follows_another_is_no_lot(tmp_path, duckdb):
    r = random.Random(8)
    rows = [(f := r.randint(100, 200), f // 4, round(r.gauss(500, 10), 2)) for _ in range(600)]
    assert _whole(tmp_path, "temp_f,temp_step,hardness", rows).unit is None


def test_a_lot_whose_name_does_not_say_so_is_the_unit_where_its_rows_stand_together(tmp_path, duckdb):
    r = random.Random(9)
    rows = [(700 + i, press, coater, round(r.gauss(500, 10), 2)) for i in range(100) for press, coater in [(r.randint(1, 4), r.randint(1, 3))] for _ in range(6)]
    assert _whole(tmp_path, "heat,press,coater,hardness", rows).unit == "heat"
    r.shuffle(rows)
    for name in ("batch_no", "LOTID", "WaferNo"):
        assert _whole(tmp_path, f"{name},press,coater,hardness", rows).unit == name
    about = _whole(tmp_path, "heat,press,coater,hardness", rows)
    assert (about.unit, about.repeats) == (None, "heat")  # said beside the answer, so nobody trusts its p
    assert _whole(tmp_path, "heat,press,coater,hardness", [(h, f"P{p}", f"C{c}", y) for h, p, c, y in rows]).unit == "heat"
    small = [(i, r.randint(1, 4), r.randint(1, 3), round(r.gauss(500, 10), 2)) for i in range(300)]
    assert _whole(tmp_path, "heat,press,coater,hardness", [row for row in small for _ in range(1 + (row[0] % 10 < 7))]).unit == "heat"


@pytest.mark.parametrize("more", [False, True], ids=["recipe", "recipe and gas"])
def test_a_pressure_around_the_set_point_of_each_recipe_is_no_lot(tmp_path, duckdb, more):
    """Found by Fable: the recipe stays the same inside each pressure, so the pressure passed for the lot and was never searched."""
    r, lines = random.Random(10), ["recipe,gas,pressure_mbar,hardness"]
    for _ in range(600):
        recipe = r.randrange(5)
        mbar = 100 * recipe + 500 + r.randint(-4, 4)
        lines.append(f"R{recipe},{'AB'[recipe % 2 * more]},{mbar},{50 - 0.01 * mbar + r.gauss(0, 0.5):.3f}")
    said = _why(tmp_path, lines).split("\n")[0]
    assert "hardness falls" in said and "pressure_mbar" in said


@pytest.mark.parametrize("streak", [1, 2, 5, 40])
def test_lots_in_any_order_stay_lots_when_a_tool_keeps_several_in_a_row(tmp_path, duckdb, streak):
    """Found by Fable: taken for a sensor, the five rows of such a heat passed for independent, and an innocent press was blamed in 29 of 40 files."""
    r, rows = random.Random(11), []
    for i in range(200):
        if i % streak == 0:
            press, coater = r.randint(1, 4), r.randint(1, 3)
        rows += [(1000 + i, f"P{press}", f"C{coater}", round(r.gauss(500, 10), 2)) for _ in range(5)]
    r.shuffle(rows)
    assert _whole(tmp_path, "heat,press,coater,hardness", rows).unit == "heat"


def test_a_press_without_a_date_is_found(tmp_path, duckdb):
    r = random.Random(2)
    rows = [f"P{(p := r.randint(1, 4))},C{r.randint(1, 2)},{day(i) if p != 4 else ''},{100 - 1.5 * (p == 4) + r.gauss(0, 1):.2f}" for i in range(400)]
    said = _why(tmp_path, ["press,coater,made,hardness", *rows])
    assert "lower with press P4" in said.split("\n")[0] and " rows have no made and stand where they are in the file" in said


def test_nothing_to_search_is_not_the_same_everywhere(tmp_path, duckdb):
    r = random.Random(3)
    rows = [f"{'old' if i < 90 else 'new'},{day(i)},{100 - i / 25 + r.gauss(0, 1):.2f}" for i in range(200)]
    assert _why(tmp_path, ["press,made,hardness", *rows]).startswith("Nothing could be searched")
    assert _why(tmp_path, ["press,made,hardness", *(f"P{i % 7 % 2},{day(i)},100" for i in range(200))]).startswith("hardness is the same everywhere")


def test_a_number_written_down_more_and_more_often_is_no_slide(tmp_path, duckdb):
    r = random.Random(4)

    def rows(slide):
        for i in range(600):
            x = r.uniform(5, 15)
            yield f"P{r.randint(1, 4)},{day(i // 3)},{x if r.random() < i / 600 else ''},{100 - 0.4 * x - slide * i / 600 + r.gauss(0, 0.7):.2f}"
    said = _why(tmp_path, ["press,made,blend,hardness", *rows(0)])
    assert "over time" not in said and "blend" in said.split("\n")[0]
    assert "falls over time" in _why(tmp_path, ["press,made,blend,hardness", *rows(3.5)])


def test_the_slope_of_a_mostly_empty_count(find):  # noqa: F811
    best = find(lambda i, r: {"press": r.choice(["P1", "P2"]), "spots": (x := r.randint(1, 20) * (r.random() < 0.15)), "hardness": 100 - 0.5 * x}, n=600).finds[0]
    assert best.column == "spots" and best.line.slope == pytest.approx(-0.5, abs=0.1)


def test_a_file_without_dates_and_a_name_that_repeats_say_so(tmp_path, duckdb):
    r = random.Random(5)
    lots = [f"L{i},T{r.randint(1, 3)},Q{r.randint(1, 3)},P{(p := r.randint(1, 3))},{i},{100 - 3 * (p == 3) + r.gauss(0, 1):.2f}".replace("T", f"T{w}") for i in range(80) for w in range(4)]
    said = _why(tmp_path, ["lot,tester,probe,press,run,hardness", *lots])
    assert "around the same time" not in said and "goes one way all along: run" in said
    assert "Each row counted on its own, though lot stands on several" in said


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
