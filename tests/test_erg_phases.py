"""Phases of a control chart: stretches with control limits of their own (src/mentat/erg/control.py), against a plain calculation, and from JMP scripts."""
import math
import random
import statistics
import sys

import pytest

from mentat.erg import analysis, chart, draw, jslread, spec, subgroups
from mentat.erg.columns import Column
from mentat.erg.duck import DataError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def ask(tmp_path, duckdb):
    def go(head, rows, **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return chart.answer(f, {"chart": "control", "x": "t", "y": "v", "phase": "p", **d}, tmp_path / "home", picture=True)
    return go


def made(per=1):
    r = random.Random(7)
    return [(g, p, t, round(r.gauss(50 + 3 * i, 1 + i), 4)) for g in "AB" for t in range(45) for i, p in [(0, "old") if t < 25 else (1, "new")] for _ in range(per)]


@pytest.mark.parametrize("group", [None, "g"])
def test_each_phase_has_the_limits_of_its_own_readings(ask, group):
    rows = [r for r in made() if group or r[0] == "A"]
    random.Random(1).shuffle(rows)
    found = ask("g,p,t,v", rows, **({"group": group} if group else {}))
    assert [(r["group"], r["phase"]) for r in found.rows] == [(g, p) for g in (("A", "B") if group else ("",)) for p in ("old", "new")]  # by time, not by name
    for r in found.rows:
        v = [y for g, p, t, y in sorted(rows, key=lambda one: one[2]) if p == r["phase"] and g == (r["group"] or "A")]
        half = 3 * statistics.fmean(abs(a - b) for a, b in zip(v, v[1:])) / (2 / math.sqrt(math.pi))  # no gap between two phases counts
        assert (r["low"], r["high"], r["k"]) == (pytest.approx(statistics.fmean(v) - half), pytest.approx(statistics.fmean(v) + half), len(v))
    assert found.table[0][:3] == (["g", "p", "points"] if group else ["p", "points", "center"]) and f"{'g and ' if group else ''}p" in found.head
    assert "The phases follow each other by their first t" in found.text() and "\x1f" not in found.text() + draw.paint(found.plot)


@pytest.mark.parametrize("within", ["range", "sd"])
def test_phases_of_subgroups_are_like_charts_of_their_own(ask, within):
    rows = made(4)
    both = ask("g,p,t,v", rows, group="g", within=within)
    for r in both.rows:
        alone = ask("g,p,t,v", [one for one in rows if one[0] == r["group"] and one[1] == r["phase"]], within=within).rows[0]
        assert all(r[k] == pytest.approx(alone[k]) for k in ("m", "low", "high", "mid", "within_high", "out", "out_within", "k", "apart"))


def test_the_picture_has_the_phases_one_after_the_other(ask):
    found = ask("g,p,t,v", [r for r in made() if r[0] == "A"] + [("A", "last", t, 53) for t in range(45, 49)])
    panel, = found.plot["panels"]
    plane, = panel["planes"]
    assert [(ph["name"], ph["at"]) for ph in panel["phases"]] == [("old", 0), ("new", 25), ("last", 45)] and panel["n"] == 49
    assert [which for *_, which in plane["points"]] == [0] * 25 + [1] * 20 + [2] * 4 and plane["limits"][2] == (None, 53, None)
    rows = draw.paint(found.plot, color=False).split("\n")
    assert "couldn't" not in rows[0] and rows[1].split()[0::4] == ["old", "new", "last"] and " to " in rows[1] and "of each phase" in "".join(rows)
    first = rows[2:16]
    assert all(r[rows[1].index("new")] in "┊▀▄█x" for r in first)
    narrow = draw.paint(ask("p,t,v", [(f"a long name {t // 2}", t, t % 3) for t in range(40)], within=None, fixed=[{"phase": "a long name 0", "low": 0, "high": 1}]).plot, 40, False)
    assert max(map(len, narrow.split("\n"))) <= 40 and "couldn't" not in narrow


def test_too_few_points_outside_their_rough_limits_are_drawn_where_they_are(ask):
    found = ask("p,t,v", [("a", t, 1 + t % 2 / 10) for t in range(12)] + [("b", 12 + t, v) for t, v in enumerate((1, 1.01, 1, 1.01, 1, 1.01, 5))])
    assert found.rows[1]["high"] < 5 and not found.rows[1]["judged"] and "none is judged in b" in found.text()
    plane = found.plot["panels"][0]["planes"][0]
    marks, _ = draw._control_marks(plane, 14, 70, 18, [40])
    assert plane["points"][-1][1:3] == [5, 0] and min(y for x, y in marks if x == 69) >= 0 and max(y for x, y in marks if x == 69) > max(y for x, y in marks if x < 60)


def test_typed_limits_for_some_phases(ask):
    rows = [r for r in made() if r[0] == "A"]
    free, found = ask("g,p,t,v", rows), ask("g,p,t,v", rows, fixed=[{"phase": "old", "low": 49, "center": 50, "high": 51}, {"phase": "gone", "low": 1, "high": 2}])
    old, new = found.rows
    assert (old["low"], old["m"], old["high"]) == (49, 50, 51) and (new["low"], new["high"]) == (free.rows[1]["low"], free.rows[1]["high"])
    assert old["out"] == sum(not 49 <= v <= 51 for _, p, _, v in rows if p == "old")
    said = found.text()
    assert "The control limits in old were typed in" in said and "The other limits are the mean and 3 spreads" in said and "typed in for gone too" in said
    lots = ask("g,p,t,v", [(g, 1 if p == "old" else 2, t, v) for g, p, t, v in made(3) if g == "A"], within="range", fixed=[{"phase": "1", "low": 49, "high": 51, "within": {"low": 0, "high": 3}}])
    one, two = lots.rows
    assert (one["low"], one["high"], one["within_high"]) == (49, 51, 3) and two["typed"] is None and two["within_high"] == pytest.approx(two["sigma"] * (subgroups.D2[1] + 3 * subgroups.D3[1]))
    assert ask("p,t,v", [(1.5, 1, 2), (2.5, 2, 9)], fixed=[{"phase": 1.5, "low": 1, "high": 3}, {"phase": "2.50", "low": 1, "high": 3}]).head.startswith("1 of 2 points")


def test_a_phase_that_comes_back_is_one_of_its_own(ask):
    r = random.Random(4)
    rows = [("A" if t < 20 or t >= 40 else "B", t, round(r.gauss(50 if t < 20 else 60 if t < 40 else 55, 1), 3)) for t in range(60)]
    found = ask("p,t,v", rows, fixed=[{"phase": "A", "low": 45, "high": 57}])
    assert [(one["phase"], one["k"], one["out"]) for one in found.rows] == [("A", 20, 0), ("B", 20, found.rows[1]["out"]), ("A (2)", 20, sum(v > 57 for _, t, v in rows if t >= 40))]
    assert "such as A (2)" in found.text() and [ph["name"] for ph in found.plot["panels"][0]["phases"]] == ["A", "B", "A (2)"]
    free = ask("p,t,v", rows).rows[2]
    v = [y for _, t, y in rows if t >= 40]
    assert free["high"] == pytest.approx(statistics.fmean(v) + 3 * statistics.fmean(abs(a - b) for a, b in zip(v, v[1:])) / (2 / math.sqrt(math.pi)))
    with pytest.raises(DataError, match='name p as "group"'):
        ask("p,t,v", [("ab"[t % 2], t, t) for t in range(120)])


def test_phases_side_by_side_and_a_change_within_a_day(ask):
    side = ask("p,t,v", [(p, t, t % 3 + (p == "b")) for t in range(20) for p in ("a", "b") if p == "a" or t > 4])
    assert [one["k"] for one in side.rows] == [20, 15] and "These begin before an earlier phase ends: b." in side.text() and "15 t values have readings of several phases" in side.text()
    day = ask("p,t,v", [("old" if h < 60 else "new", f"2026-03-{1 + h // 24:02d} {h % 24:02d}:00", h % 5) for h in range(0, 120, 4)], per="day")
    assert [one["k"] for one in day.rows] == [3, 3] and "1 day has readings of several phases. Each phase counts only its own." in day.text() and "earlier phase" not in day.text()
    names = ask("p,t,v", [("AB"[lot % 2], f"L{lot}", v) for lot in range(8) for v in (1, 2, 4)], within="range")
    assert [one["k"] for one in names.rows] == [4, 4]  # the names of lots say nothing of time


def test_many_groups_with_phases_and_a_phase_of_one_point(ask):
    found = ask("g,p,t,v", [(f"T{g}", p, 10 * p + t, t % 3) for g in range(12) for p in range(5) for t in range(4)], group="g")
    assert len(found.rows) == 60
    with pytest.raises(DataError, match="over all g are too many"):
        ask("g,p,t,v", [(f"T{g}", p, 2 * p + t, t) for g in range(7) for p in range(30) for t in range(2)], group="g")
    one = ask("p,t,v", [("a", t, t % 3) for t in range(30)] + [("b", 30, 1)] + [("c", t, t % 3) for t in range(31, 60)])
    assert one.rows[1]["low"] is None and "couldn't" not in draw.paint(one.plot)
    empty = ask("p,t,v", [("" if t < 15 else "x", t, t % 3) for t in range(30)])
    assert [r["phase"] for r in empty.rows] == ["(empty)", "x"]


def test_a_phase_without_ranges_has_no_lines_of_the_one_before(ask):
    found = ask("p,t,v", [("a", t, t % 3 + i) for t in range(15) for i in range(3)] + [("b", t, 1) for t in range(15, 30)], within="range")
    ranges = found.plot["panels"][0]["planes"][1]
    _, under = draw._control_marks(ranges, 6, 60, 29, [31])
    assert not any(x > 31 and c == "─" for (x, _), (c, _) in under.items()) and any(x < 31 and c == "─" for (x, _), (c, _) in under.items())


def test_long_series_with_phases_stay_small(ask):
    r = random.Random(2)
    found = ask("p,t,v", [("a" if t < 900 else "b", t, round(r.gauss(0 if t < 900 else 9, 1), 3)) for t in range(1500)])
    plane = found.plot["panels"][0]["planes"][0]
    assert len(plane["points"]) < 800 and all((i >= 900) == bool(which) for i, _, _, which in plane["points"])


def test_what_fits():
    cols = {k: Column(kind, True, n, 0, "", "", None) for k, kind, n in (("t", "number", 900), ("v", "number", 900), ("p", "category", 3), ("many", "category", 900), ("g", "category", 3))}
    d = {"chart": "control", "x": "t", "y": "v", "phase": "p"}
    wrong = lambda **more: spec.problem(d | more, cols)
    assert not wrong() and not wrong(group="g", fixed=[{"phase": 1, "low": 1, "high": 2}]) and "at most" in wrong(phase="many")
    assert all("already is another part" in wrong(**one) for one in ({"group": "p"}, {"phase": "t"}, {"phase": "v"}))
    assert all("is a list" in wrong(fixed=one) for one in ({"low": 1, "high": 2}, [], [{"low": 1, "high": 2}], [{"phase": None, "low": 1, "high": 2}], [1]))
    assert "twice" in wrong(fixed=[{"phase": 1, "low": 1, "high": 2}, {"phase": "1.0", "low": 1, "high": 2}]) and 'That is phase "a"' in wrong(fixed=[{"phase": "a", "low": 3, "high": 2}])
    assert "phase" not in spec.PAGE and 'has no "phase"' in spec.problem({"chart": "line", "x": "t", "y": "v", "phase": "p"}, cols)


OPEN = 'dt = Open( "lots.csv" );\n'
SORT = "dt << Sort( By( :made ), Replace Table );"
BARS = ('dt << Control Chart( Phase( :p ), Sample Size( :lot ), KSigma( 3 ), Chart Col( :nm, XBar( Phase Level( "1", Sigma( .3 ), Avg( 4.3 ), LCL( 4 ), UCL( 5 ) ), Phase Level( "2", LCL( 3 ), UCL( 4 ) ) ), '
        'R( Phase Level( "1" ), Phase Level( "2" ) ) ) );')
BUILDER = ('dt << Control Chart Builder( Variables( Subgroup( :lot ), Y( :nm ), Phase( :p ) ), Chart( Position( 1 ), Points( Statistic( "Average" ) ), Limits( Sigma( "Range" ) ) ), '
           'Chart( Position( 2 ), Points( Statistic( "Range" ) ), Limits( Sigma( "Range" ) ) ) );')
ONE = SORT + 'dt << Control Chart( Phase( :p ), Group Size( 1 ), KSigma( 3 ), Chart Col( :nm, Individual Measurement ) );'
COLUMN = 'Column( dt, "nm" ) << Set Property( "Control Limits", {XBar( LCL( 29 ), UCL( 69 ) )} );'


@pytest.mark.parametrize(("script", "chart"), [
    (BARS, {"x": "lot", "within": "range", "fixed": [{"phase": "1", "low": 4, "center": 4.3, "high": 5}, {"phase": "2", "low": 3, "high": 4}]}), (BUILDER, {"x": "lot", "within": "range"}), (ONE, {"x": "made"}),
    (ONE.replace("Measurement", 'Measurement( Phase Level( 1, LCL( 1 ), UCL( 2 ) ) )').replace("Group Size( 1 )", "Group Size( 1 ), By( :tool )"), {"x": "made", "group": "tool", "fixed": [{"phase": "1", "low": 1, "high": 2}]}),
    (SORT + "dt << Control Chart Builder( Variables( Y( :nm ), Phase( :p ) ) );", {"x": "made"})])
def test_phases_of_a_jmp_script(script, chart):
    found = jslread.read(OPEN + script)
    assert not found.unread and [c["chart"] for c in found.charts.values()] == [{"chart": "control", "y": "nm", "phase": "p"} | chart]
    assert any("The phases follow each other" in s for s in found.left_out) and analysis.format_of({"tables": found.tables, "charts": found.charts}) == 5


@pytest.mark.parametrize(("script", "why"), [
    (BARS.replace("Phase( :p ), ", ""), "which column holds the phases"), (BARS.replace('"2", LCL', '"1", LCL'), "which phase"), (BARS.replace("LCL( 3 ), ", ""), "only some"), (BARS.replace('R( Phase Level( "1" ), Phase Level( "2" ) )', "R( UCL( 3 ) )"), "one set of control limits"),
    (BARS.replace("Sigma( .3 )", "Zones( 3 )"), "of a phase"), (BARS.replace("LCL( 3 )", "LCL( 9 )"), "has to be below"), (BARS.replace('"2", LCL', "which, LCL"), "which phase"), (BUILDER.replace(":p ", ":p, :q "), "one column for the phases"), (COLUMN + BUILDER, "one set of control limits"),
    (BUILDER.replace(":p ", ":lot "), "another part of the chart"), (BUILDER.replace('Limits( Sigma( "Range" ) )', 'Limits( Sigma( "Range" ) ), Set Control Limits( {LCL( 1 ), UCL( 2 )} )', 1), "one set of control limits")])
def test_phases_that_are_not_sure_stop_the_chart(script, why):
    found = jslread.read(OPEN + script)
    assert not found.charts and why in repr(found.unread), found.unread
