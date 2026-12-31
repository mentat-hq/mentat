"""Steps on tables and charts of JMP scripts (src/mentat/erg/jslsteps.py, jslcharts.py). Every script here is made up."""
import pytest

from mentat.erg.jslread import read, stored

OPEN = 'dt = Open( "C:\\fab\\lots.csv" );\n'


def steps(script: str, table: str = "lots") -> list[dict]:
    found = read(OPEN + script)
    assert not found.unread, found.unread
    return found.tables[table].get("steps", [])


@pytest.mark.parametrize(("jsl", "own"), [
    ("Substr( :part, 5, 3 )", "part([part], 5, 3)"), ('Char( :nr ) || " " || :op', "join(join([nr]), ' ', [op])"), ("(:a + :b) * 2", "([a] + [b]) * 2"), (":a / (:b * 2)", "[a] / ([b] * 2)"),
    ("1 <= :a <= 3", "1 <= [a] and [a] <= 3"), ('If( :a > 7, "high", :a > 3, "mid", "low" )', "if([a] > 7, 'high', if([a] > 3, 'mid', 'low'))"),
    ('Match( :t, "Q", "it\'s", "other" )', "match([t], 'Q', 'it''s', 'other')"), ("Root( :a ^ 2 + 1 )", "sqrt([a] * [a] + 1)"), ("(:a + 1) ^ 2", "([a] + 1) * ([a] + 1)"),
    ("!Is Missing( :a ) & (:b == 1 | :b == 2)", "not is_empty([a]) and ([b] = 1 or [b] = 2)"), (":a - (:b - 1)", "[a] - ([b] - 1)"), (":a / (24 * 60)", "[a] / (24 * 60)"), ("-(:a + 1)", "-([a] + 1)"), (":b / :a ^ 2", "[b] / ([a] * [a])")])
def test_formulas(jsl, own):
    assert steps(f'dt << New Column( "New (x)", Numeric, Formula( {jsl} ) );') == [{"id": "new_x", "step": "add", "column": "new_x", "as": own}]
    assert steps(f'c = dt << New Column( "New (x)" ); c << Set Formula( {jsl} ); c << Eval Formula;')[0]["as"] == own


def test_two_times_are_asked_about_because_jmp_counts_in_seconds():
    found = read(OPEN + 'dt << New Column( "Wait", Formula( :done - :began ) ); dt << New Column( "More", Formula( :Wait - :Wait ) );')
    assert found.open == ["Are done and began times? Then JMP counts the seconds between them."]


def test_a_column_whose_formula_is_not_read_is_never_looked_for_in_the_data():
    found = read(OPEN + 'c = dt << New Column( "Mask" ); c << Set Formula( Word( 1, :lot, "-" ) ); dt << Oneway( Y( :nm ), X( :Mask ) );')
    assert "mask" not in found.tables["lots"].get("expect", {}) and found.charts == {} and len(found.unread) == 2


def test_summary():
    found = read(OPEN + 's = dt << Summary( Group( :Lot, :Tool ), Mean( :Name( "Nm (x)" ) ), Std Dev( :Name( "Nm (x)" ) ), Output Table( "By lot" ) );\n'
                        's << New Column( "cv", Formula( :Name( "Std Dev(Nm (x))" ) / :Name( "Mean(Nm (x))" ) ) ); s << New Column( "bad", Formula( :gone + 1 ) );')
    assert found.tables["by_lot"] == {"from": {"table": "lots"}, "labels": {"n_rows": "N Rows", "mean_nm_x": "Mean(Nm (x))", "std_dev_nm_x": "Std Dev(Nm (x))"}, "steps": [
        {"id": "group", "step": "group", "by": ["lot", "tool"], "columns": {"n_rows": ["count"], "mean_nm_x": ["mean", "nm_x"], "std_dev_nm_x": ["sd", "nm_x"]}},
        {"id": "cv", "step": "add", "column": "cv", "as": "[std_dev_nm_x] / [mean_nm_x]"}]}
    assert found.tables["lots"]["expect"]["nm_x"] == {"column": "Nm (x)"} and [u["why"] for u in found.unread] == ["the table by_lot has no column gone"]


def test_join():
    found = read(OPEN + 'b = Open( "tools.csv" ); j = dt << Join( With( b ), Select With( :vendor ), By Matching Columns( :tool = :name ), Drop multiples( 0, 0 ), '
                        'Include Nonmatches( 1, 0 ), Output Table( "Both" ) ); j << Oneway( Y( :nm ), X( :vendor ) );')
    assert found.tables["both"]["steps"] == [{"id": "join", "step": "join", "with": "tools", "link": "lots_tools", "take": ["vendor"], "unmatched": "keep"}]
    assert found.links == {"lots_tools": {"columns": {"both": ["tool"], "tools": ["name"]}}} and not found.unread
    assert read(OPEN + 'b = Open( "t.csv" ); dt << Join( With( b ), By Matching Columns( :a = :a ), Include Nonmatches( 1, 1 ) );').unread


def test_stack_and_append():
    [step] = steps('dt << Stack( Columns( :a, :b ), Source Label Column( "Which" ), Stacked Data Column( "Value" ), Output Table( "Tall" ) );', "tall")
    assert step == {"id": "stack", "step": "stack", "columns": ["a", "b"], "name": "which", "value": "value"}
    assert steps('b = Open( "more.csv" ); dt << Concatenate( b, Append to first table );') == [{"id": "append", "step": "append", "with": "more"}]


def test_rows_that_go_after_a_chart_do_not_change_that_chart():
    found = read(OPEN + 'dt << Oneway( Y( :nm ), X( :tool ) ); dt << Select Where( :tool == "T9" | :tool == "T8" ); dt << Delete Rows; dt << Oneway( Y( :nm ), X( :tool ) );')
    assert "steps" not in found.tables["lots"] and [c["table"] for c in found.charts.values()] == ["lots", "lots_2"]
    assert found.tables["lots_2"]["steps"] == [{"id": "leave_out", "step": "leave_out", "where": [["tool", "in", ["T9", "T8"]]], "why": "The script deletes these rows"}]


def test_rows_selected_in_a_way_that_is_not_read_are_never_taken():
    found = read(OPEN + 'dt << Select Where( :a > 1 ); dt << Select Where( Contains( :b, "x" ) ); dt << Delete Rows; dt << Subset( Selected Rows( 1 ) );')
    assert "steps" not in found.tables["lots"] and len(found.unread) == 3 and len(found.tables) == 1


def test_after_a_table_that_is_not_read_the_open_one_is_not_guessed():
    found = read(OPEN + 'dt << Split( Split By( :p ), Split( :v ) ); Column( "a" ) << Set Name( "b" ); Distribution( Column( :a ) ); dt << Distribution( Column( :a ) );')
    assert len(found.unread) == 3 and len(found.charts) == 1


@pytest.mark.parametrize(("jsl", "chart"), [
    ("Graph Builder( Variables( X( :tool ), Y( :nm ) ), Elements( Bar( X, Y ) ) )", {"chart": "bar", "x": "tool", "y": "nm"}),
    ('Graph Builder( Variables( X( :tool ), Y( :nm ) ), Elements( Bar( X, Y, Summary Statistic( "Sum" ) ) ) )', {"chart": "bar", "x": "tool", "y": "nm", "stat": "sum"}),
    ("Graph Builder( Variables( X( :made ), Y( :nm ), Overlay( :tool ) ), Elements( Points( X, Y ), Line( X, Y ) ) )", {"chart": "line", "x": "made", "y": "nm", "group": "tool"}),
    ("Graph Builder( Variables( X( :run ), Y( :nm ) ), Elements( Points( X, Y ) ), Where( :nm > 5 ) )", {"chart": "scatter", "x": "run", "y": "nm", "where": [["nm", ">", 5]]}),
    ("Graph Builder( Variables( X( :tool ), Y( :nm ) ), Elements( Box Plot( X, Y ) ) )", {"chart": "compare", "y": "nm", "group": "tool"}),
    ("Distribution( Continuous Distribution( Column( :nm ) ) )", {"chart": "histogram", "y": "nm"}), ("Distribution( Nominal Distribution( Column( :tool ) ) )", {"chart": "bar", "x": "tool"}),
    ("Oneway( Y( :nm ), X( :tool ), Quantiles( 1 ) )", {"chart": "compare", "y": "nm", "group": "tool"}), ("Bivariate( Y( :nm ), X( :temp ), Fit Line )", {"chart": "scatter", "x": "temp", "y": "nm"}),
    ("Pareto Plot( Cause( :why ), Freq( :n ) )", {"chart": "bar", "x": "why", "y": "n", "stat": "sum"}), ("Pareto Plot( Cause( :why ) )", {"chart": "bar", "x": "why"}),
    ("Variability Chart( Y( :nm ), X( :tool ) )", {"chart": "compare", "y": "nm", "group": "tool"})])
def test_charts(jsl, chart):
    for script in (f"dt << {jsl};", f"{jsl};", f"Platform( dt, {jsl} );"):
        found = read(OPEN + script)
        assert [c["chart"] for c in found.charts.values()] == [chart] and not found.unread


def test_a_chart_that_mentat_does_not_have_is_said():
    found = read(OPEN + "dt << Control Chart( Chart Col( :nm ) ); dt << Graph Builder( Variables( X( :a ), Y( :b ) ), Elements( Contour( X, Y ) ) );")
    assert found.charts == {} and len(found.unread) == 2 and "no such chart" in found.unread[0]["why"]


def test_kinds_titles_and_filters():
    found = read('dt = Open( "a.csv", Columns( tool = Character, run = Numeric, made = Numeric ) ); Column( "run" ) << Modeling Type( "Ordinal" ); dt:made << Format( "m/d/y h:m:s" );'
                 'dt << Data Filter( Add Filter( Columns( :tool, :made ) ) ); dt << Graph Builder( Variables( X( :run ), Y( :nm ) ), Elements( Points( X, Y ) ), '
                 'SendToReport( Dispatch( {}, "graph title", TextEditBox, {Set Text( "Thickness" )} ) ) );')
    assert found.tables["a"]["expect"] == {"tool": {"kind": "category"}, "run": {"kind": "category"}, "made": {"kind": "time"}, "nm": {"kind": "number"}}
    assert [f["as"] for f in found.filters] == ["pick", "dates"] and found.charts["thickness"]["title"] == "Thickness" and found.charts["thickness"]["chart"]["chart"] == "compare"


def test_a_script_kept_in_a_jmp_table():
    name, found = stored("Off target( New Column( \"off\", Formula( :nm - 5 ) ); Distribution( Column( :off ) ) )", "lots.jmp")
    assert name == "Off target" and found.tables["data"]["from"] == {"file": "lots.jmp"} and found.open == [] and len(found.charts) == 1
    name, found = stored('Source( Open Database( "DSN=FAB", "SELECT a FROM t", "Lots" ) )', "lots.jmp")
    assert name == "Source" and found.tables["lots"]["from"]["sql"] == ["SELECT a FROM t"]
    assert stored("Distribution( Column( :a ) )", "lots.jmp")[0] == ""
    name, found = stored("Distribution( Distribution( Column( :a ) ) )", "lots.jmp")
    assert name == "Distribution" and len(found.charts) == 1


@pytest.mark.parametrize("does", ["dt << Delete Rows( {1, 2, 3} );", "For Each Row( :nm = :nm * 10 );", "dt:nm[3] = 5;", "dt << Update( With( b ), Match Columns( :a = :a ) );",
                                  "For Each Row( Excluded( Row State() ) = 1 );", 'c = Column( dt, "nm" ); c << Set Values( x );'])
def test_a_change_that_is_not_read_makes_the_table_or_column_unknown(does):
    found = read(OPEN + "dt << Oneway( Y( :nm ), X( :tool ) );" + does + "dt << Distribution( Column( :nm ) ); dt << Summary( Group( :nm ) );")
    assert len(found.charts) == 1 and list(found.tables) == ["lots"] and len(found.unread) >= 3


@pytest.mark.parametrize(("does", "steps"), [("dt << Clear Select; dt << Delete Rows;", None), ("dt << Select All Rows; dt << Delete Rows;", None),
                                             ('dt << Subset( All rows, Output Table( "S" ) );', None)])
def test_an_old_selection_is_not_used(does, steps):
    found = read(OPEN + "dt << Select Where( :a > 1 );" + does)
    assert all(t.get("steps") == steps for t in found.tables.values())


@pytest.mark.parametrize("does", ['dt << Summary( Group( :lot ), Mean( :nm ), Freq( :n ) );', "dt << Join( With( b ), By Matching Columns( :a = :a ), Drop multiples( 1, 0 ) );",
                                  "dt << Join( With( b ), By Matching Columns( :a = :a ), Cartesian Join );", 'dt << Select Where( :tool != "T9" );', "Distribution( Y( Column() ) );",
                                  "dt << Close Window; Distribution( Column( :x ) );", 'dt << Distribution( Column( :a ), Local Data Filter( Add Filter( Columns( :b ), Where( :b == 1 ) ) ) );'])
def test_options_that_change_the_rows_are_not_passed_over(does):
    found = read('b = Open( "b.csv" );' + OPEN + does)
    assert len(found.unread) == 1 and not found.charts and len(found.tables) == 2


def test_what_is_asked_about_a_file_an_include_and_rows_that_go_later():
    assert "Data Starts( 5 )" in read('Open( "a.txt", Import Settings( Data Starts( 5 ), Labels( 1 ) ) );').open[0]
    found = read(OPEN + 'Include( "config.jsl" ); Distribution( Column( :a ) );')
    assert "config.jsl" in found.open[0] and not found.charts
    found = read(OPEN + "dt << Distribution( Column( :a ) ); dt << Select Where( :a > 1 ); dt << Exclude;")
    assert "after these are drawn: a" in found.open[0]


def test_a_failed_step_leaves_no_new_table():
    found = read(OPEN + "dt << Distribution( Column( :a ) ); dt << Select Where( :a > 1 ); dt << Delete Rows << Fly;")
    assert list(found.tables) == ["lots"] and "steps" not in found.tables["lots"]


def test_oneway_with_two_groups_is_two_charts():
    assert [c["chart"]["group"] for c in read(OPEN + "dt << Oneway( Y( :nm ), X( :a, :b ) );").charts.values()] == ["a", "b"]
