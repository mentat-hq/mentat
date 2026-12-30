"""Wafer maps as text (src/mentat/erg/wafer.py), on made-up wafers of 1,257 dies: what lies on them is said, and nothing where only chance is at work."""
import random
import sys

import pytest

from mentat.erg import chart, data, duck, wafer

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
DIES = [(x, y) for x in range(-20, 21) for y in range(-20, 21) if x * x + y * y <= 400]


@pytest.fixture
def ask(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def answer(rows, head="die_x,die_y,v", **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return chart.answer(f, {"chart": "wafer", "x": "die_x", "y": "die_y", "value": "v"} | d).text()
    return answer


def fails(pattern, noise=0.03):
    r = random.Random(3)
    return [(x, y, "fail" if pattern(x, y) or r.random() < noise else "pass") for x, y in DIES]


def test_a_scratch_is_said(ask):
    said = ask(fails(lambda x, y: x == y and -12 < x < 6))
    head = said.split("\n")[0]
    assert "dies fail (" in head and "of the fails touch each other in one group, larger than chance makes." in head and "elsewhere" not in head
    assert "That group reaches from die_x -1" in said and "made no group above" in said and "Every v except pass counts as a fail." in said


def test_a_ring_and_a_full_center_are_said(ask):
    ring, center = ask(fails(lambda x, y: x * x + y * y > 340)), ask(fails(lambda x, y: x * x + y * y < 50, 0.25))
    assert "at the edge against" in ring.split("\n")[0] and "in the center against" in center.split("\n")[0]
    assert "| center |" in ring and "| edge |" in ring


def test_chance_is_no_pattern(ask):
    said = ask(fails(lambda x, y: False, 0.08))
    assert "%)." in said.split("\n")[0] and "larger than" not in said and "elsewhere" not in said and "no more than chance makes" in said
    assert "A loose ring or line can still be there." in said


def test_false_alarms_are_rare():
    r, groups, parts = random.Random(7), 0, 0
    for i in range(100):
        dies = {p: float(r.random() < (0.05, 0.3)[i % 2]) for p in DIES}
        found = chart.Answer("x.")
        wafer._together({"x": "x", "y": "y"}, {p for p, v in dies.items() if v}, DIES, dict(zip(DIES, DIES)), found)
        groups, parts = groups + ("larger" in found.head), parts + bool(wafer._uneven(dies, wafer.zones(dies, DIES, "x", "y")))
    assert groups <= 3 and parts <= 3


def test_a_measurement_names_its_highest_and_lowest_part(ask):
    r = random.Random(1)
    said = ask([(x, y, f"{100 + x / 10 + r.gauss(0, .3):.2f}") for x, y in DIES])
    assert said.startswith("v is ") and "highest in the high die_x half (10" in said and "lowest in the low die_x half (9" in said and "Not tested" in said


def test_bins_filters_and_several_wafers(ask):
    rows = [(w, x, y, 2 if w == 2 and x > 10 else 1) for w in (1, 2) for x, y in DIES]
    head = "wafer,die_x,die_y,bin"
    one = ask(rows, head, value="bin", **{"pass": 1}, where=[["wafer", "=", 2]])
    assert one.startswith("This covers only the rows with wafer = 2. ") and "of 1,257 dies fail" in one and "in the high die_x half against 0.0% elsewhere" in one
    both = ask(rows, head, value="bin", **{"pass": 1})
    assert "of 2,514 readings fail" in both and "Up to 2 readings per die" in both and "than chance" not in both
    gone = ask([(x, y, "fail" if x < 0 else "") for x, y in DIES], where=[["die_x", ">", 5]], **{"pass": "fail"})
    assert "No row has a die's place and v under these filters." in gone


@pytest.mark.parametrize("rows", [[(0, 0, "fail")], [(0, 0, "pass")], [(x, 0, "fail") for x in range(9)], [(0, 0, "fail"), (1, 0, "pass")]])
def test_a_few_dies_are_no_trouble(ask, rows):
    assert "fail" in ask(rows, **{"pass": rows[-1][2]})


def test_two_parameters_in_one_column_share_no_map(ask):
    r = random.Random(2)
    rows = [(x, y, p, f"{m + r.gauss(0, 1):.2f}") for x, y in DIES for p, m in (("leak_na", 5), ("vth_mv", 400), ("ron_ohm", 90))]
    with pytest.raises(duck.DataError, match="different things"):
        ask(rows, "die_x,die_y,parameter,value", value="value")
    assert "over 1,257 dies" in ask(rows, "die_x,die_y,parameter,value", value="value", where=[["parameter", "=", "vth_mv"]])


@pytest.mark.parametrize("place", [lambda i: 2 * i, lambda i: round(7.5 * i)])
def test_places_in_steps_of_two_or_in_mm_still_touch(ask, place):
    said = ask([(place(x), place(y), v) for x, y, v in fails(lambda x, y: x == y and -12 < x < 6)])
    assert "touch each other in one group, larger than chance makes." in said.split("\n")[0] and f"to {place(5)} and" in said


def test_a_measurement_of_pure_noise_names_no_part(ask):
    for seed in range(3):
        r = random.Random(seed)
        for dies in (DIES, [p for p in DIES if max(map(abs, p)) < 4]):
            said = ask([(x, y, f"{r.gauss(100, 1):.3f}") for x, y in dies])
            assert "highest" not in said and "No part stands out" in said and "A streak or a small spot can still be there." in said


def test_halves_are_named_by_their_column(ask):
    assert "in the high die_y half against" in ask(fails(lambda x, y: y > 12), x="die_y", y="die_x").split("\n")[0]


def test_dies_without_a_value_or_left_out_still_shape_the_wafer(ask):
    half = fails(lambda x, y: x * x + y * y < 50)
    for said in (ask([(x, y, v if x <= 0 else "") for x, y, v in half]), ask(half, where=[["die_x", "<=", 0]])):
        assert "in the center against" in said.split("\n")[0] and "| high die_x half |" not in said


def test_with_many_fails_touching_is_not_tested(ask):
    assert "Not tested: whether the fails that touch" in ask(fails(lambda x, y: False, 0.4)) and "larger than" not in ask(fails(lambda x, y: False, 0.4))


def test_the_chance_of_a_draw():
    assert wafer._draw(10, 3, 4, 3) == pytest.approx(4 / 120) and wafer._draw(1000, 50, 400, 0) == pytest.approx(1)
