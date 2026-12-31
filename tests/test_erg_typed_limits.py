"""Control limits that someone typed in, instead of those that the readings give (`fixed` in erg/spec.py), and where a JMP script holds them."""
import statistics
import sys

import pytest

from mentat.erg import analysis, chart, draw, jslread, spec
from mentat.erg.columns import Column
from mentat.erg.duck import DataError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def ask(tmp_path, duckdb):
    def go(head, rows, **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        return chart.answer(f, {"chart": "control", "x": "t", "y": "v", **d}, tmp_path / "home", picture=True)
    return go


def test_single_readings_are_held_against_the_typed_limits(ask):
    found = ask("t,v", enumerate((5, 7, 6, 9.5, 1)), fixed={"low": 2, "high": 9})  # five: with limits of their own none would be judged
    r = found.rows[0]
    assert found.head == "2 of 5 points of v lie outside the typed control limits 2 to 9." and "Outside: 3 (9.5, above), 4 (1, below)." in found.text()
    assert (r["low"], r["m"], r["high"]) == (2, pytest.approx(5.7), 9)
    assert "were typed in, not worked out from these readings. The center is the mean of these readings. These readings would give" in found.text() and "too few" not in found.text() and "are rough" not in found.text()
    plane = found.plot["panels"][0]["planes"][0]
    assert plane["limits"] == [(2, pytest.approx(5.7), 9)] and [far for *_, far in plane["points"]] == [0, 0, 0, 1, -1]
    assert draw.paint(found.plot, color=False).count("x") >= 2 and "too few" not in draw.paint(found.plot, color=False)


def test_equal_points_and_groups_have_the_typed_limits_too(ask):
    found = ask("g,t,v", [("A", t, 5) for t in range(4)] + [("B", t, 9) for t in range(3)], group="g", fixed={"low": 4, "center": 6, "high": 8})
    assert found.head == "3 of 7 points of v lie outside the typed control limits 4 to 8: 3 in B." and [r["m"] for r in found.rows] == [6, 6]
    assert "the same for each g" in found.text() and "would give" not in found.text() and len(found.plot["panels"]) == 2


SAME = ("mid", "within_low", "within_high", "out_within")
LOTS = [(t, v) for t in range(12) for v in ((10, 12, 14) if t != 5 else (18, 24))]


@pytest.mark.parametrize("within", ["range", "sd"])
def test_subgroups_with_typed_limits_for_the_means(ask, within):
    free, found = ask("t,v", LOTS, within=within), ask("t,v", LOTS, within=within, fixed={"low": 11, "high": 13})
    mine, own = found.rows[0], free.rows[0]
    assert (mine["low"], mine["high"], mine["out"]) == (11, 13, 1) and [mine[k] for k in SAME] == pytest.approx([own[k] for k in SAME])
    assert mine["own"] == pytest.approx((own["low"], own["high"])) and mine["m"] == pytest.approx(statistics.fmean(v for _, v in LOTS))
    assert "They count for subgroups of every size." in found.text() and "come from these readings" in found.text()
    assert len({tuple(p) for p in found.plot["panels"][0]["planes"][0]["limits"]}) == 1  # whatever the size


def test_subgroups_with_all_limits_typed(ask):
    found = ask("t,v", LOTS[:20], within="range", fixed={"low": 11, "center": 12, "high": 13, "within": {"high": 5}})
    assert found.head == "1 of 7 means of v lies outside the typed control limits 11 to 13, and 1 of 7 ranges lies outside theirs."
    assert "Ranges outside: 5 (6, above its limit 5)." in found.text() and "aren't judged" not in found.text()
    few = ask("t,v", LOTS[:20], within="range", fixed={"low": 11, "high": 13})
    assert few.head == "1 of 7 means of v lies outside the typed control limits 11 to 13." and "The ranges aren't judged" in few.text()
    assert [p["judged"] for p in few.plot["panels"][0]["planes"]] == [True, False] and "ranges: too few to judge" in draw.paint(few.plot, color=False)
    flat = ask("t,v", [(t, 3 if t else 9) for t in range(4) for _ in "ab"], within="sd", fixed={"low": 2, "high": 4})
    assert flat.head == "1 of 4 means of v lies outside the typed control limits 2 to 4." and len(flat.plot["panels"][0]["planes"]) == 1
    assert "couldn't be drawn" not in draw.paint(flat.plot, color=False)


@pytest.mark.parametrize(("fixed", "within", "why"), [
    ([1, 2], None, '"fixed" holds'), ({"low": 1}, None, 'needs "high"'), ({"low": 2, "high": 1}, None, "has to be below"), ({"low": 1, "high": 1}, None, "has to be below"),
    ({"low": 1, "center": 9, "high": 3}, None, '"center" between'), ({"low": True, "high": 3}, None, '"low" can\'t be true'), ({"low": 1, "high": float("nan")}, None, '"high" can\'t be'),
    ({"low": "1", "high": 3}, None, "each a number"), ({"low": 1, "high": 3, "within": {"high": 2}}, None, "range or sd"), ({"low": 1, "high": 3, "within": {"low": 2}}, "sd", 'needs "high"'),
    ({"low": 1, "high": 3, "within": {"low": -1, "high": 2}}, "sd", "never below 0"), ({"within": {"high": 2}}, "sd", 'needs "low"'), ({"low": 1, "high": 3, "within": {"high": 0}}, "sd", "has to be above"), ({"low": 1, "center": 3, "high": 3}, None, "has to be below"), (None, None, '"fixed" holds'), ({"low": 1, "high": 3, "sigma": 3}, None, '"fixed" holds')])
def test_limits_that_do_not_fit(fixed, within, why):
    cols = {"t": Column("number", True, 5, 0, "", "", None), "v": Column("number", True, 5, 0, "", "", None)}
    d = {"chart": "control", "x": "t", "y": "v", "fixed": fixed} | ({"within": within} if within else {})
    assert why in spec.problem(d, cols)
    assert not spec.problem(d | {"fixed": {"low": 1, "high": 3} | ({"within": {"low": 0, "high": 2}} if within else {})}, cols)
    assert fixed is None or 'has no "fixed"' in spec.problem({"chart": "line", "x": "t", "y": "v", "fixed": fixed}, cols) and "fixed" not in spec.PAGE


def test_one_point_far_limits_and_groups_of_subgroups(ask):
    one = ask("t,v", [(1, 5)], fixed={"low": 1000, "high": 2000})
    assert one.head == "1 of 1 points of v lies outside the typed control limits 1,000 to 2,000." and "The center is the mean of these readings." in one.text() and "couldn't" not in draw.paint(one.plot)
    assert ask("t,v", [(1, 5)], fixed={"low": 4, "high": 6}).head.startswith("The only point of v lies within")
    found = ask("g,t,v", [(g, f"L{t}", v + 10 * (g == "B")) for g in "AB" for t in range(3) for v in (1, 2, 3)], group="g", within="range", fixed={"low": 1, "center": 2, "high": 3})
    assert found.head == "3 of 6 means of v lie outside the typed control limits 1 to 3: 3 in B." and "order of the names of t" in found.text() and "couldn't" not in draw.paint(found.plot)


def test_an_answer_says_what_is_wrong_and_a_file_needs_the_new_format(ask):
    with pytest.raises(DataError, match="has to be below"):
        ask("t,v", [(1, 2)], fixed={"low": 5, "high": 4})
    f = {"mentat": 5, "id": "abcdefghij", "version": 1, "name": "Steady", "tables": {"w": {"from": {"file": "w.csv"}, "expect": {"t": {"kind": "number"}, "v": {"kind": "number"}}}},
         "charts": {"c": {"title": "Steady?", "table": "w", "chart": {"chart": "control", "x": "t", "y": "v", "fixed": {"low": 1, "high": 2}}}}}
    analysis.check(f)
    with pytest.raises(analysis.Bad, match="it has to be 5"):
        analysis.check(f | {"mentat": 4})


OPEN = 'dt = Open( "lots.csv" );\n'
SORT = "dt << Sort( By( :made ), Replace Table );"
COLUMN = 'Column( dt, "nm" ) << Set Property( "Control Limits", {XBar( Avg( 44 ), LCL( 29 ), UCL( 69 ) )} );'
BARS = "dt << Control Chart( Sample Size( :lot ), KSigma( 3 ), Chart Col( :nm, XBar, R ) );"
SINGLE = SORT + "dt << Control Chart( Group Size( 1 ), KSigma( 3 ), Chart Col( :nm, Individual Measurement ) );"
BUILDER = ('dt << Control Chart Builder( Variables( Subgroup( :lot ), Y( :nm ) ), Chart( Position( 1 ), Points( Statistic( "Average" ) ), Limits( Sigma( "Range" ) ), Set Control Limits( {LCL( 1 ), UCL( 3 ), Avg( 2 )} ) ), '
           'Chart( Position( 2 ), Points( Statistic( "Range" ) ), Limits( Sigma( "Range" ) ), Set Control Limits( {LCL( 0 ), UCL( 0.8 )} ) ) );')


@pytest.mark.parametrize(("script", "fixed"), [
    (COLUMN + BARS, {"low": 29, "center": 44, "high": 69}), (COLUMN.replace("XBar", "Individual Measurement") + SINGLE, {"low": 29, "center": 44, "high": 69}),
    (BARS.replace("XBar", "XBar( LCL( 3.99 ), UCL( 4.72 ), Sigma( .29 ) )"), {"low": 3.99, "high": 4.72}), (BARS.replace("XBar, R", "XBar( LCL( 3 ), UCL( 5 ) ), R( LCL( 0 ), UCL( 2 ) )"), {"low": 3, "high": 5, "within": {"low": 0, "high": 2}}),
    (SINGLE.replace("Measurement", "Measurement( LCL( -4 ), UCL( 5 ) )"), {"low": -4, "high": 5}), (BUILDER, {"low": 1, "center": 2, "high": 3, "within": {"low": 0, "high": 0.8}}),
    (COLUMN + BARS.replace(":nm", ":temp"), None),
    (SORT + 'dt << Control Chart Builder( Variables( Y( :nm ) ), Chart( Position( 1 ), Points( Statistic( "Individual" ) ), Set Control Limits( {LCL( 1 ), UCL( 3 )} ) ) );', {"low": 1, "high": 3})])
def test_typed_limits_of_a_jmp_script(script, fixed):
    found = jslread.read(OPEN + script)
    assert not found.unread and [c["chart"].get("fixed") for c in found.charts.values()] == [fixed]
    assert any("The spread that the script gives" in s for s in found.left_out) == ("Sigma( .29" in script)


def test_limits_inside_a_jmp_table_are_not_passed_over_in_silence():
    said = lambda script: any("a column of the JMP table may hold itself" in s for s in jslread.read(script).left_out)
    jmp = OPEN.replace(".csv", ".jmp")
    assert said(jmp + BARS) and said(jmp + "dt2 = dt << Subset( All Rows, Selected columns only( 0 ) );" + BARS.replace("dt", "dt2")) and not said(OPEN + BARS) and said(jmp + COLUMN + BARS) and not said(jmp + BUILDER)


@pytest.mark.parametrize(("script", "why"), [
    (COLUMN + COLUMN + BARS, "isn't sure"), (BARS + COLUMN, "doesn't read"), (COLUMN + BARS.replace("XBar", "XBar( LCL( 1 ), UCL( 2 ) )"), "both the chart and its column"),
    (COLUMN.replace("LCL( 29 ), ", "") + BARS, "only some"), (COLUMN + SINGLE, "another kind of chart: xbar"), ('Column( dt, "nm" ) << Set Property( "Sigma", 2 );' + BARS, "doesn't read"),
    ('dt << New Column( "b", Numeric, Set Property( "Control Limits", {XBar( LCL( 1 ), UCL( 2 ) )} ) );' + BARS, "doesn't read"),
    (COLUMN + 'Column( dt, "nm" ) << Set Name( "thick" );' + BARS.replace(":nm", ":thick"), "isn't sure"), (COLUMN + "dt2 = dt << Subset( All Rows, Selected columns only( 0 ) );" + BARS.replace("dt", "dt2"), "isn't sure"),
    (BARS.replace("XBar", "XBar( LCL( 7 ), UCL( 2 ) )"), "has to be below"), (BARS.replace("XBar", "XBar( Sigma( 2 ) )"), "gives the spread itself"), (BARS.replace(", R", ", R( UCL( 5 ) )"), "only some"),
    (BARS.replace("XBar", 'XBar( LCL( Col Mean( :nm ) ), UCL( 2 ) )'), "isn't a plain number"), (COLUMN.replace('"Control Limits"', "p") + BARS, "doesn't read"), ('p = "Control Limits";' + COLUMN.replace('"Control Limits"', "p") + BARS, "doesn't read"), (COLUMN.replace(" )}", ", Subgroup Size( 5 ) )}") + BARS, "doesn't read"),
    (COLUMN.replace("{XBar", "{XBar( LCL( 1 ), UCL( 2 ) ), XBar") + BARS, "doesn't read"), (COLUMN.replace("Avg( 44 ), LCL( 29 ), UCL( 69 )", "5") + BARS, "doesn't read"), (COLUMN.replace("XBar( Avg( 44 ), LCL( 29 ), UCL( 69 ) )", "Avg( 5 )") + BARS, "without the kind"),
    (BUILDER.replace("Position( 1 )", "Position( 3 )").replace("Position( 2 )", "Position( 1 )").replace("Position( 3 )", "Position( 2 )"), "whose control limits"), (BUILDER.replace("Y( :nm )", "Y( :nm, :temp )"), "which of its columns"),
    (BUILDER.replace(":lot", ":lot").replace(") ) );", ") ), Chart( Position( 1 ), Points( Statistic( \"Average\" ) ), Limits( Sigma( \"Range\" ) ), Set Control Limits( {LCL( 2 ), UCL( 4 )} ) ) );"), "two sets"),
    (BUILDER.replace("Position( 2 ), ", ""), "whose control limits"), (BUILDER.replace("Avg( 2 )", "Zone( 2 )"), "whose control limits")])
def test_limits_that_are_not_sure_stop_the_chart(script, why):
    found = jslread.read(OPEN + script)
    assert not found.charts and why in repr(found.unread), found.unread
