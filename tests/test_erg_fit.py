"""The line through a scatter plot (erg/fit.py), its 95% band, and the switch to an orthogonal one."""
import csv
import math
import random
import statistics
import sys

import pytest

from mentat import chartbuild, chartpage
from mentat.erg import chart, stats

pytestmark = [pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL"), pytest.mark.usefixtures("duckdb")]
LINE = {"chart": "scatter", "x": "a", "y": "b"}


@pytest.fixture(scope="module")
def gauges(tmp_path_factory):
    """Two gauges read the same parts, the second 3 too high. `small` is the same thing in another unit, `none` has nothing to do with it."""
    p, rng = tmp_path_factory.mktemp("fit") / "gauges.csv", random.Random(4)
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["part", "site", "day", "a", "b", "small", "none"])
        for i in range(120):
            t = rng.gauss(100, 6)
            w.writerow([f"P{i}", "NS"[i % 2], f"2026-11-{i // 5 + 1:02}", round(t + rng.gauss(0, 2.2), 2), round(t + 3 + rng.gauss(0, 2.2), 2), round(t / 1000, 5), round(rng.gauss(100, 6), 2)])
    return p


def _rows(p, where=lambda r: True):
    return [(float(r["a"]), float(r["b"])) for r in csv.DictReader(p.open()) if where(r)]


def _deming(rows):
    mx, my = (statistics.fmean(c) for c in zip(*rows))
    u, v, w = sum((x - mx) ** 2 for x, _ in rows), sum((y - my) ** 2 for _, y in rows), sum((x - mx) * (y - my) for x, y in rows)
    return (v - u + math.hypot(v - u, 2 * w)) / (2 * w)


def _fit(p, **more):
    said = chartpage.numbers(p, LINE | more)
    return said, said["scatter"]["fit"]


def test_least_squares_and_its_band(gauges):
    said, fit = _fit(gauges)
    rows = _rows(gauges)
    xs, ys = zip(*rows)
    slope, offset = statistics.linear_regression(xs, ys)
    (one,) = fit["lines"]
    assert one["ends"] == [[pytest.approx(x), pytest.approx(offset + slope * x)] for x in (min(xs), max(xs))]  # only as far as there are readings
    mx, n = statistics.fmean(xs), len(rows)
    s = math.sqrt(sum((y - offset - slope * x) ** 2 for x, y in rows) / (n - 2))
    x, low, high = one["band"][0]
    half = 1.98027 * s * math.sqrt(1 / n + (x - mx) ** 2 / sum((q - mx) ** 2 for q in xs))  # t of 118
    assert (high - low) / 2 == pytest.approx(half, rel=1e-4) and (high + low) / 2 == pytest.approx(offset + slope * x)
    r = statistics.correlation(xs, ys)
    assert said["inside"]["key"] == f"least squares \u00b7 r\u00b2 = {r * r:.2f}, p < 0.001*" and fit["no"] == ""


def test_orthogonal_and_its_range(gauges):
    said, fit = _fit(gauges, fit="orthogonal")
    rows = _rows(gauges)
    n, slope = len(rows), _deming(rows)
    left = [n * slope - (n - 1) * _deming(rows[:i] + rows[i + 1:]) for i in range(n)]
    middle, side = statistics.fmean(left), 1.98027 * statistics.stdev(left) / math.sqrt(n)
    (x0, y0), (x1, y1) = fit["lines"][0]["ends"]
    assert (y1 - y0) / (x1 - x0) == pytest.approx(slope) and "band" not in fit["lines"][0]
    assert said["title"] == f"b rises by {slope:.2f} per 1 a (orthogonal)."
    assert said["about"].startswith(f"Slope {slope:.2f} ({middle - side:.2f} to {middle + side:.2f}). b reads ") and said["about"].endswith("Dashed: equal.")
    assert said["inside"]["key"] == "orthogonal, equal errors" and not said["inside"]["sure"]
    assert slope > statistics.linear_regression(*zip(*rows))[0]  # an error in x flattens the other line


def test_the_same_line_whichever_gauge_is_x(gauges):
    lean = lambda f: (f["lines"][0]["ends"][1][1] - f["lines"][0]["ends"][0][1]) / (f["lines"][0]["ends"][1][0] - f["lines"][0]["ends"][0][0])
    assert lean(_fit(gauges, fit="orthogonal")[1]) == pytest.approx(1 / lean(_fit(gauges, fit="orthogonal", x="b", y="a")[1]))


def test_each_group_and_each_chart_has_its_own(gauges):
    for kind in ("least squares", "orthogonal"):
        said, fit = _fit(gauges, group="site", fit=kind)
        assert [one["name"] for one in fit["lines"]] == ["N", "S"] and said["inside"]["test"].startswith(kind)
        made = chartbuild.built(gauges, {"at": {"x": "a", "y": "b", "split": "site"}, "kind": "scatter", "fit": kind})
        tiles = {t["name"]: t["scatter"]["fit"]["lines"] for t in made["split"]["tiles"]}
        for one in fit["lines"]:
            (alone,) = tiles[one["name"]]
            assert alone["ends"] == [pytest.approx(e) for e in one["ends"]]
        assert made["inside"]["test"].startswith(kind) and made["what"].get("fit") == ("orthogonal" if kind == "orthogonal" else None)


def test_a_filter_fits_again(gauges):
    said = chartbuild.built(gauges, {"at": {"x": "a", "y": "b"}, "kind": "scatter", "where": [["site", "=", "N"]]})
    xs, ys = zip(*_rows(gauges, lambda r: r["site"] == "N"))
    slope, offset = statistics.linear_regression(xs, ys)
    assert said["scatter"]["fit"]["lines"][0]["ends"][0] == [min(xs), pytest.approx(offset + slope * min(xs))]
    by_itself = chartbuild.built(gauges, {"at": {"x": "a", "y": "b"}, "kind": "scatter", "where": [["b", ">", 100]]})
    assert "fit" not in by_itself["scatter"]  # no link is judged there


def test_where_there_is_no_line(gauges):
    said, fit = _fit(gauges, y="none")
    assert fit["lines"] == [] and fit["no"] == "No clear relation to fit" and said["inside"]["key"].startswith("r\u00b2 = ")
    assert "fit" not in chartpage.numbers(gauges, LINE | {"x": "day"})["scatter"]
    said, fit = _fit(gauges, y="small", fit="orthogonal")  # two units: the line would turn with them
    assert fit["kind"] == "least squares" and fit["no"] == "Needs both on one scale" and len(fit["lines"]) == 1
    assert "so this is least squares" in chart.answer(gauges, LINE | {"y": "small", "fit": "orthogonal"}).text()


def test_one_reading_that_could_turn_it_leaves_no_orthogonal_line(tmp_path):
    p = tmp_path / "one.csv"
    p.write_text("a,b\n" + "".join(f"{10 + i % 3},{10 + i % 2}\n" for i in range(12)) + "40,40\n")
    found = chart.answer(p, LINE | {"fit": "orthogonal"})
    assert found.rows[0]["p"] < stats.LIMIT and "too unsteadily" in found.head
    assert chartpage.numbers(p, LINE | {"fit": "orthogonal"})["scatter"]["fit"]["lines"] == []
