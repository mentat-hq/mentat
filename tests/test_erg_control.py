"""Control charts (src/mentat/erg/control.py) against NIST's published example and a plain calculation, and what a reader has to be told about the limits."""
import datetime
import math
import random
import statistics
import sys

import pytest

from mentat.erg import analysis, change, chart, run, spec
from mentat.erg.columns import Column
from mentat.erg.duck import DataError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
NIST = (49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1)  # flow rates, NIST/SEMATECH e-Handbook 6.3.2.2


@pytest.fixture
def ask(tmp_path, duckdb):
    def go(head, rows, **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return chart.answer(f, {"chart": "control", "x": "t", "y": "v", **d}, tmp_path / "home")
    return go


def test_the_example_of_nist(ask):
    found = ask("t,v", enumerate(NIST, 1))
    r = found.rows[0]
    assert r["m"] == pytest.approx(50.81) and r["gap"] == pytest.approx(1.8778, abs=5e-5)
    assert (r["m"] - 3 * r["gap"] / 1.128, r["m"] + 3 * r["gap"] / 1.128) == pytest.approx((45.8159, 55.8041), abs=1e-4)  # NIST rounds the constant
    assert (r["low"], r["high"]) == pytest.approx((45.8159, 55.8041), abs=0.002)
    assert found.head == "All 10 points of v lie within the control limits 45.82 to 55.8." and "fewer than 20 points are rough" in found.text() and "only spec limits say that" in found.text()


def test_groups_gaps_and_several_readings_as_a_plain_calculation_has_them(ask):
    r = random.Random(5)
    rows = [[f"G{g}", t, "" if r.random() < 0.05 else f"{r.gauss(10 * g, 1 + g):.4f}"] for g in range(4) for t in range(9 + 12 * g) for _ in range(r.choice((1, 1, 3)))]
    rows += [["G3", 100, 90], ["G3", "", 1]]
    r.shuffle(rows)  # x orders the points, not the file
    found, want = ask("g,t,v", rows, group="g"), {}
    for g, t, v in rows:
        if v != "" and t != "":
            want.setdefault(g, {}).setdefault(t, []).append(float(v))
    for one in found.rows:
        points = [statistics.fmean(v) for _, v in sorted(want.pop(one["g"]).items())]
        center, half = statistics.fmean(points), 3 * statistics.fmean(abs(a - b) for a, b in zip(points, points[1:])) / (2 / math.sqrt(math.pi))
        assert (one["low"], one["high"]) == pytest.approx((center - half, center + half)) and one["k"] == len(points)
        assert one["out"] == (sum(abs(p - center) > half for p in points) if len(points) >= 10 else 0)
    said = found.text()
    assert not want and "100 G3 (90, above)" in said and "1 in G3" in found.head and "Fewer than 10 points, so none is judged in G0." in said
    assert "the mean of all readings with the same t, 1 to 3 of them" in said and "Points from few readings scatter more" in said and "Rows without t left out: 1." in said and "3 of 1,000" not in said


def test_equal_wandering_and_rounded_points(ask):
    same = ask("t,v", [(t, 0.1) for t in range(20) for _ in range(7)])  # their means differ in the last digit
    assert same.head == "All points of v are the same, so they give no control limits." and not same.rows[0]["out"]
    r, rows, v = random.Random(1), [], 0.0
    for t in range(200):
        v = 0.95 * v + r.gauss(0, 1)
        rows.append((t, f"{v:.4f}"))
    said = ask("t,v", rows).text()
    assert "v wanders or jumps: its points are spread" in said and "3 of 1,000" not in said
    assert "A third of the neighbouring points or more are equal." in ask("t,v", [(t, int(t % 7 == 0)) for t in range(60)]).text()
    assert ask("t,v", enumerate((1, 2, 3))).head == "There are too few points of v to tell whether one falls out: it takes 10."
    mixed = ask("g,t,v", [("A", t, 5) for t in range(50)] + [("B", t, t) for t in range(3)], group="g")
    assert mixed.head == "No g has points of v that can be judged by control limits." and "none is judged in B" in mixed.text() and "no limits in A" in mixed.text()
    assert ask("t,v", [(1, 5)]).rows[0]["low"] is None


def test_times_and_too_many_points(ask, monkeypatch):
    r = random.Random(2)
    rows = [(datetime.datetime(2026, 3, 1) + datetime.timedelta(hours=6 * i), 60 if 80 <= i < 84 else f"{r.gauss(20, 1):.3f}") for i in range(160)]
    found = ask("t,v", rows, per="day")
    assert found.rows[0]["k"] == 40 and found.head.startswith("1 of 40 points of v lies outside the control limits ") and "Outside: 2026-03-21 (60, above)." in found.text()
    monkeypatch.setattr(chart, "CELLS", 100)
    with pytest.raises(DataError, match='Add "per"'):
        ask("t,v", rows)


def test_what_fits_and_that_a_model_does_not_read_of_it():
    cols = {k: Column(kind, True, 5, 0, "", "", None) for k, kind in (("lot", "category"), ("n", "number"), ("at", "time"), ("nm", "number"))}
    d = {"chart": "control", "x": "at", "y": "nm"}
    assert not spec.problem(d, cols) and not spec.problem(d | {"x": "n"}, cols) and not spec.problem(d | {"per": "day", "group": "lot"}, cols)
    assert "puts the points in order" in spec.problem(d | {"x": "lot"}, cols) and 'needs "x"' in spec.problem({"chart": "control", "y": "nm"}, cols)
    assert "control" not in spec.PAGE and "control" not in spec.problem({"chart": "pie"}, cols)


FILE = {"mentat": 2, "id": "abcdefghij", "version": 1, "name": "Steady", "tables": {"w": {"from": {"file": "w.csv"}, "expect": {"t": {"kind": "number"}, "v": {"kind": "number"}}}},
        "charts": {"c": {"title": "Steady?", "table": "w", "chart": {"chart": "control", "x": "t", "y": "v"}}}, "limits": {"w": {"v": {"low": 0, "high": 52}}}}


def test_in_a_mentat_file_spec_limits_stay_apart(tmp_path, duckdb):
    (tmp_path / "w.csv").write_text("t,v\n" + "".join(f"{i},{v}\n" for i, v in enumerate(NIST)))
    out = run.Run(tmp_path, tmp_path / "home").go(FILE)
    said = out.charts["c"].text()
    assert not out.wrong and "control limits 45.82 to 55.8" in said and "Spec limits of v: low 0, high 52. 4 of 10 values are outside." in said


def test_only_a_file_with_a_control_chart_has_the_new_format():
    with pytest.raises(analysis.Bad, match="it has to be 2"):
        analysis.check(FILE | {"mentat": 1})
    old = FILE | {"mentat": 1, "charts": {"c": {"title": "Steady?", "table": "w", "chart": {"chart": "histogram", "y": "v"}}}}
    analysis.check(old)
    new = change.change(old, {"do": "set", "at": "charts/d", "to": FILE["charts"]["c"]})
    assert new["mentat"] == 2 and change.change(old, {"do": "set", "at": "charts/c/title", "to": "New"})["mentat"] == 1
    assert change.change(new, {"do": "remove", "at": "charts/d"})["mentat"] == 2
