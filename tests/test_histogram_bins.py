"""How wide a histogram's bars are: by how many readings there are and how far they spread, and never finer than the gauge (plot._bins)."""
import random

import pytest
from test_chartpage import place  # noqa: F401
from test_chartsplit import built

from mentat.erg import chart, plot


@pytest.fixture
def bars(place):  # noqa: F811
    def made(values, group=None, **more):
        f = place / f"v{len([*place.iterdir()])}.csv"
        f.write_text("g,v\n" + "\n".join(f"{group(i) if group else 'a'},{v}" for i, v in enumerate(values)) + "\n")
        p = chart.answer(f, {"chart": "histogram", "y": "v", **({"group": "g"} if group else {})}, picture=True, **more).plot
        counts = [sum(c) for c in zip(*(g["counts"] for g in p["groups"]))]
        drawn = [i for i, n in enumerate(counts) if n]
        assert "failed" not in p and sum(counts) + p["beyond"] == len(values)
        return p, counts[drawn[0]:drawn[-1] + 1]
    return made


def normal(n, middle=50, spread=2, seed=7):
    r = random.Random(seed)
    return [round(r.gauss(middle, spread), 5) for _ in range(n)]


def test_more_readings_get_narrower_bars(bars):
    few, some, many = (bars(normal(n)) for n in (30, 400, 50_000))
    assert few[0]["width"] >= some[0]["width"] > many[0]["width"] and len(few[1]) < 10 and few[1].count(0) <= 1 and not some[1].count(0) and len(many[1]) > 28
    assert all(plot.BARS[0] - 1 <= len(c) <= plot.BARS[1] for _, c in (few, some, many))


@pytest.mark.parametrize("step, offset", [(0.25, 0), (0.05, 0), (0.25, 0.1), (5, 0), (0.0002, 0)])
def test_bars_arent_finer_than_the_gauge_and_its_values_lie_in_their_middle(bars, step, offset):
    values = [f"{offset + step * round(v):.6g}" for v in normal(600, 40, 3)]
    p, counts = bars(values)
    assert p["width"] == pytest.approx(step) and not counts.count(0)
    at = (float(values[0]) - p["start"]) / p["width"]
    assert at % 1 == pytest.approx(0.5, abs=1e-3)
    wide, _ = bars([f"{offset + step * round(v):.6g}" for v in normal(3000, 4000, 300)])  # many steps to a bar, and as many in each
    assert wide["width"] / step > 1.5 and wide["width"] / step == pytest.approx(round(wide["width"] / step))


def test_few_whole_numbers_have_a_bar_each(bars):
    p, counts = bars([min(9, int(random.Random(i).expovariate(0.5))) for i in range(60)])
    assert p["width"] == 1 and p["start"] % 1 == 0.5
    p, _ = bars([round(v) for v in normal(300, 5000, 400)])
    assert p["width"] in (100, 200) and p["start"] % 1 == 0.5


@pytest.mark.parametrize("values", [[7.5] * 20, [0.0] * 300 + normal(100, 3, 1), [v * 1e-12 for v in normal(200)], [1e15 + i / 4 for i in range(40)], [0.1, 0.1 + 0.2, 0.3] * 9, [1.5, 2.5], [*normal(400), 500, 620, -300], [-1e59, 0.5, 1e59]])
def test_odd_readings_are_all_counted(bars, values):
    _, counts = bars(values)
    assert len(counts) <= plot.BARS[1]


def test_groups_and_charts_side_by_side_share_their_bars(bars, place):  # noqa: F811
    one, _ = bars(normal(2000))
    five, _ = bars(normal(2000), group=lambda i: f"G{i % 5}")
    assert five["width"] > one["width"]
    (place / "s.csv").write_text("line,v\n" + "\n".join(f"L{i % 20:02},{v}" for i, v in enumerate(normal(8000))) + "\n")
    whole = built(place, "s.csv", y="v", kind="histogram")["histogram"]
    tiles = [t["histogram"] for t in built(place, "s.csv", y="v", split="line", kind="histogram")["split"]["tiles"]]
    assert len({(t["start"], t["width"], len(t["groups"][0]["counts"])) for t in tiles}) == 1 and tiles[0]["start"] == whole["start"] and tiles[0]["width"] >= 2 * whole["width"]
    some = built(place, "s.csv", y="v", kind="histogram", where=[["line", "=", "L01"]])["histogram"]
    assert (some["start"], some["width"], some["groups"][0]["n"]) == (whole["start"], whole["width"], 400)  # a filter moves no bar


def test_a_small_or_constant_group_has_no_say(bars):
    main, _ = bars(normal(300))
    p, counts = bars([*normal(300), *[49] * 5, *[51] * 5, *[52] * 3], group=lambda i: "A" if i < 300 else "B" if i < 305 else "C" if i < 310 else "D")
    assert p["width"] == main["width"] and counts.count(0) <= 1
    p, counts = bars([50, 50, 51, 52, 55, 57], group=lambda i: f"G{i // 2}")  # none has a say
    assert len(counts) <= 8


def test_wild_or_equal_readings_dont_set_the_width(bars):
    p, _ = bars([0.0] * 300 + normal(100, 3, 1))  # the middle half is all 0
    assert 0.2 <= p["width"] <= 1
    p, counts = bars(normal(200, 5, 0.5, 1) + [0.0] * 2)
    assert p["width"] <= 0.5


def test_thirty_ages_dont_get_a_bar_for_each_year(bars):
    r = random.Random(2)
    p, counts = bars([20, 56, *(r.randint(20, 56) for _ in range(28))])
    assert p["width"] >= 5 and not counts.count(0)
    p, _ = bars([-v for v in range(1, 9)] * 3)
    assert p["width"] == 1 and p["step"] == 1


@pytest.mark.parametrize("low, high", [(2.3, 3.1), (0.1, 4.4), (1.4, 1.8)])
def test_the_highest_reading_is_on_the_axis(bars, low, high):
    r = random.Random(5)
    p, _ = bars([low, high, *(round(r.uniform(low, high), 9) for _ in range(598))])
    assert p["beyond"] == 0


@pytest.mark.parametrize("stray", [10.26, 999_999])
def test_one_stray_value_doesnt_hide_the_gauge(bars, stray):
    p, _ = bars([*(0.25 * round(v) for v in normal(600, 40, 6)), stray])
    assert p["step"] == (0 if stray == 10.26 else 0.25) and p["width"] % 0.25 == 0 and p["start"] % 0.25 == 0.125  # pointing at a bar names its edges, since not every value is on the gauge
    assert not bars(normal(400))[0]["step"]


def test_a_parameter_of_a_long_table_shows_its_gauge(place):  # noqa: F811
    r = random.Random(3)
    rows = [f"W{i:04},{name},{v}" for i in range(1500) for name, v in (("thickness", 0.25 * round(r.gauss(40, 3))), ("width", round(r.gauss(7, 1), 6)), ("depth", round(r.gauss(90, 5), 6)))]
    (place / "tall.csv").write_text("wafer,parameter,value\n" + "\n".join(rows) + "\n")
    p = chart.answer(place / "tall.csv", {"chart": "histogram", "y": "value", "where": [["parameter", "=", "thickness"]]}, picture=True).plot
    assert p["step"] == 0.25
