"""Control charts (src/mentat/erg/control.py) against NIST's published example and a plain calculation, and what a reader has to be told about the limits."""
import datetime
import math
import random
import statistics
import sys

import pytest

from mentat.erg import analysis, change, chart, jslread, run, spec, subgroups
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


def test_the_factors_are_those_of_nist_and_of_a_calculation():
    nist = {2: (1.880, 0, 3.267), 3: (1.023, 0, 2.575), 4: (.729, 0, 2.282), 5: (.577, 0, 2.115), 6: (.483, 0, 2.004), 7: (.419, .076, 1.924), 8: (.373, .136, 1.864),
            9: (.337, .184, 1.816), 10: (.308, .223, 1.777)}  # A2, D3, D4 in the e-Handbook, 6.3.2.1
    for n, said in nist.items():
        d2, d3 = subgroups.D2[n - 2], subgroups.D3[n - 2]
        assert (3 / d2 / math.sqrt(n), max(0, 1 - 3 * d3 / d2), 1 + 3 * d3 / d2) == pytest.approx(said, abs=6e-4)
    step = 0.02
    below = [0.5 * (1 + math.erf(i * step / math.sqrt(2))) for i in range(-400, 401)]
    for n, d2 in enumerate(subgroups.D2, 2):
        assert d2 == pytest.approx(step * sum(1 - f ** n - (1 - f) ** n for f in below), abs=2e-5)


def of_subgroups(rows, within):
    """The limits worked out from their definition, reading by reading: {(group, place): (mean, apart, low, high, apart low, apart high)}."""
    groups, want, c4 = {}, {}, lambda n: math.sqrt(2 / (n - 1)) * math.gamma(n / 2) / math.gamma((n - 1) / 2)
    for g, t, v in rows:
        if "" not in (t, v):
            groups.setdefault(g, {}).setdefault(t, []).append(float(v))
    for g, subs in groups.items():
        mid = (lambda n: subgroups.D2[n - 2]) if within == "range" else c4
        varies = (lambda n: subgroups.D3[n - 2]) if within == "range" else lambda n: math.sqrt(1 - c4(n) ** 2)
        apart = {t: max(v) - min(v) if within == "range" else statistics.stdev(v) for t, v in subs.items() if len(v) > 1}
        s = statistics.fmean(a / mid(len(subs[t])) for t, a in apart.items())
        center = statistics.fmean(x for v in subs.values() for x in v)
        for t, v in subs.items():
            n, inner = len(v), (None, None, None)
            if t in apart:
                inner = apart[t], max(0, s * (mid(n) - 3 * varies(n))), s * (mid(n) + 3 * varies(n))
            want[g, t] = statistics.fmean(v), center - 3 * s / math.sqrt(n), center + 3 * s / math.sqrt(n), *inner
    return want


@pytest.mark.parametrize("within", ["range", "sd"])
def test_subgroups_of_all_sizes_as_a_plain_calculation_has_them(ask, within):
    r = random.Random(7)
    rows = [[f"G{g}", t, "" if r.random() < 0.05 else f"{r.gauss(10 * g, 1 + g):.4f}"] for g in range(4) for t in range(9 + 12 * g) for _ in range(r.choice((1, 3, 5, 9)))]
    rows += [["G3", 100, v] for v in (60, 61, 95)] + [["G2", 101, 20]] * 7 + [["G3", "", 1]]
    r.shuffle(rows)
    found, want = ask("g,t,v", rows, group="g", within=within), of_subgroups(rows, within)
    for one in found.rows:
        mine = [w for (g, _), w in want.items() if g == one["g"]]
        many = one["pairs"] >= 10
        assert one["k"] == len(mine) and one["out"] == (sum(not w[1] <= w[0] <= w[2] for w in mine) if many else 0)
        assert one["out_within"] == (sum(not w[4] <= w[3] <= w[5] for w in mine if w[3] is not None) if many else 0)
        assert any((one["low"], one["high"]) == pytest.approx(w[1:3]) for w in mine)
    said = found.text()
    assert "Look at the " + subgroups.NAMES[within][0] + " first" in said and "101 G2 (0, below its limit " in said  # nine equal readings are as odd as wild ones
    assert "1 to 9 of them" in said and "Subgroups with one reading have no" in said and "Rows without t left out: 1." in said and "none is judged in G0" in said


def steady(k, n, seed, between=0.0, sites=0.0):
    r = random.Random(seed)
    return [(t, f"{base + r.gauss(0, 1) + sites * (2 * i / (n - 1) - 1):.4f}") for t in range(k) for base in [50 + r.gauss(0, between)] for i in range(n)]


def test_what_a_subgroup_chart_says_of_its_limits(ask):
    found = ask("t,v", steady(40, 5, 3), within="range")
    assert found.head == "All 40 means of v lie within the control limits 48.54 to 51.22, but 1 of 40 ranges lies outside theirs, 0 to 4.921."
    assert "for means of that many readings, not for single ones" in found.text() and "differ more" not in found.text() and "closer together" not in found.text()
    for wild in ({7: 1.5}, {7: 4, 21: -9}):  # one or two bad ones are no difference among all
        said = ask("t,v", [(t, float(v) + wild.get(t, 0)) for t, v in steady(60, 5, 3)], within="range").text()
        assert "Means outside: 7 (" in said and "differ more" not in said
    assert "The subgroups differ more from each other than" in ask("t,v", steady(40, 5, 3, between=1), within="sd").text()
    assert "The means lie closer together than" in ask("t,v", steady(40, 5, 3, sites=2.5), within="sd").text()
    named = ask("t,v", [(f"L{t}", v) for t, v in steady(12, 3, 1)], within="range").text()
    assert "in the order of the names of t" in named and "fewer than 20 subgroups are rough" in named
    assert ask("t,v", [(t, t) for t in range(20) for _ in range(3)], within="sd").head == "All readings of v within each t are the same, so they give no control limits."
    singles = ask("t,v", [(t, t % 7) for t in range(100)] + [(t, 3) for t in range(5)], within="range")  # five pairs don't carry limits for a hundred
    assert singles.head == "There are too few subgroups of v to tell whether one falls out: it takes 10 with two readings or more."


def test_what_is_no_subgroup(ask):
    with pytest.raises(DataError, match='No two readings of v have the same t.*Leave "within" out'):
        ask("t,v", enumerate(NIST), within="range")
    with pytest.raises(DataError, match='A range says little about 30 readings.*"within": "sd"'):
        ask("t,v", [(t, i) for t in range(3) for i in range(30)], within="range")
    cols = {"lot": Column("category", True, 5, 0, "", "", None), "nm": Column("number", True, 5, 0, "", "", None)}
    d = {"chart": "control", "x": "lot", "y": "nm"}
    assert spec.problem(d, cols) and not spec.problem(d | {"within": "sd"}, cols) and "range, sd" in spec.problem(d | {"within": "all"}, cols)


OPEN = 'dt = Open( "lots.csv" );\n'
LEGACY = "dt << Control Chart( Sample Size( :lot ), KSigma( 3 ), Chart Col( :nm, XBar( Show Center Line( 1 ) ), R ) );"
BUILDER = ('dt << Control Chart Builder( Show Control Panel( 0 ), Variables( Subgroup( :lot ), Y( :nm ) ), Chart( Position( 1 ), Points( Statistic( "Average" ) ), Limits( Sigma( "Standard Deviation" ) ) ), '
           'Chart( Position( 2 ), Points( Statistic( "Standard Deviation" ) ), Limits( Sigma( "Standard Deviation" ) ), Connecting Line( 1 ) ) );')


@pytest.mark.parametrize(("script", "within"), [(LEGACY, "range"), (LEGACY.replace("), R", "), S"), "sd"), (LEGACY.replace("Size", "Label"), "range"), (LEGACY.replace(", R )", " )"), "range"),
                                                (LEGACY.replace("XBar( Show Center Line( 1 ) ), ", ""), "range"), (BUILDER, "sd"), (BUILDER.replace("Standard Deviation", "Range"), "range")])
def test_subgroup_charts_of_jmp_scripts(script, within):
    found = jslread.read(OPEN + script)
    assert not found.unread and [c["chart"] for c in found.charts.values()] == [{"chart": "control", "x": "lot", "y": "nm", "within": within}], found.unread
    assert any("same lot are one subgroup" in s for s in found.left_out)
    assert any("mentat takes the ranges" in s for s in found.left_out) == (script == LEGACY.replace(", R )", " )"))


def test_each_column_of_a_jmp_script_has_its_own_spread():
    found = jslread.read(OPEN + LEGACY.replace(", R )", " ), Chart Col( :temp, S )"))
    assert {c["chart"]["y"]: c["chart"]["within"] for c in found.charts.values()} == {"nm": "range", "temp": "sd"} and any("has the means too" in s for s in found.left_out)


@pytest.mark.parametrize(("script", "why"), [
    (LEGACY.replace(", R )", ", R ), Chart Col( :temp )"), "mentat has XBar charts with R or S"), (LEGACY.replace(":lot", "5"), "which rows make a subgroup"), (LEGACY.replace("Size( :lot )", "Size( 5 ), Sample Label( :lot )"), "which rows make a subgroup"), (LEGACY.replace("Sample Size( :lot ), ", ""), "which rows make a subgroup"),
    (LEGACY.replace(", R )", ", R, S )"), "mentat has XBar charts with R or S"), (LEGACY.replace("KSigma( 3 )", "KSigma( 2 )"), "KSigma( 2 )"), (LEGACY.replace("KSigma( 3 )", "KSigma( 3 ), Phase( :tool )"), "Phase"),
    (LEGACY.replace("Show Center Line( 1 )", "Test 1( 1 )"), "Test 1"), (LEGACY.replace("Show Center Line( 1 )", "UCL( 9 )"), "only some of the control limits"), (LEGACY.replace(", R )", ", R, EWMA )"), "mentat has XBar charts with R or S"),
    (BUILDER.replace(":lot", ":lot, :tool"), "one column"), (BUILDER.replace('Sigma( "Standard Deviation" )', 'Sigma( "Range" )', 1), "mentat has XBar charts with R or S"), (BUILDER.replace("Standard Deviation", "Levey Jennings"), "mentat has XBar charts with R or S"),
    (BUILDER.replace("Y( :nm ) ", "Y( :nm ), Phase( :tool ) "), "Phase"), ('Column( dt, "nm" ) << Set Property( "Control Limits", {Avg( 5 )} );' + LEGACY, "without the kind of chart")])
def test_subgroup_charts_with_other_limits_are_not_read(script, why):
    found = jslread.read(OPEN + script)
    assert not found.charts and why in repr(found.unread)
