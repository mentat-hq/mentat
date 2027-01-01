"""Steps on tables and charts of JMP scripts (src/mentat/erg/jslsteps.py, jslcharts.py). Every script here is made up."""
import pytest

from mentat.erg.jslread import read, stored
from mentat.erg.jslsteps import WEEKS, ordered

OPEN = 'dt = Open( "C:\\fab\\lots.csv" );\n'


def steps(script: str, table: str = "lots") -> list[dict]:
    found = read(OPEN + script)
    assert not found.unread, found.unread
    return found.tables[table].get("steps", [])


@pytest.mark.parametrize(("jsl", "own"), [
    ("Substr( :part, 5, 3 )", "part([part], 5, 3)"), ('Char( :nr ) || " " || :op', "join([nr], ' ', [op])"), ("(:a + :b) * 2", "([a] + [b]) * 2"), (":a / (:b * 2)", "[a] / ([b] * 2)"),
    ("1 <= :a <= 3", "1 <= [a] and [a] <= 3"), ('If( :a > 7, "high", :a > 3, "mid", "low" )', "if([a] > 7, 'high', if([a] > 3, 'mid', 'low'))"),
    ('Match( :t, "Q", "it\'s", "other" )', "match([t], 'Q', 'it''s', 'other')"), ('Word( 1, :lot, "-" )', "word([lot], 1, '-')"), ("Word( 2, :lot )", "word([lot], 2, ' ')"),
    ("Trim( Uppercase( :op ) )", "trim(upper([op]))"), ("Substr( :lot, Length( :part ) + 2 )", "part([lot], length([part]) + 2, length([lot]))"), ("Num( :nr ) + 1", "number([nr]) + 1"), ("Root( :a ^ 2 + 1 )", "sqrt([a] * [a] + 1)"), ("(:a + 1) ^ 2", "([a] + 1) * ([a] + 1)"),
    ("!Is Missing( :a ) & (:b == 1 | :b == 2)", "not is_empty([a]) and ([b] = 1 or [b] = 2)"), (":a - (:b - 1)", "[a] - ([b] - 1)"), (":a / (24 * 60)", "[a] / (24 * 60)"), ("-(:a + 1)", "-([a] + 1)"), (":b / :a ^ 2", "[b] / ([a] * [a])"),
    ("(:a - 1) ^ 4 / 2", "power([a] - 1, 4) / 2"), ("Power( :a, :b )", "power([a], [b])"), ("Exp( :a * 10 )", "exp([a] * 10)"), ('Munger( :die, 0, "y" )', "find([die], 'y')"), ('Contains( :lot, "-" ) > 0', "find([lot], '-') > 0"),
    ('If( Contains( :t, "x" ), 1, 0 )', "if(find([t], 'x') > 0, 1, 0)"), ('!Contains( :t, "x" ) & :a > 1', "not (find([t], 'x') > 0) and [a] > 1"), ('Contains( :t, "x" ) | :a > 1', "find([t], 'x') > 0 or [a] > 1"),
    ('Substr( :die, Munger( :die, 0, "y" ) + 1 )', "part([die], find([die], 'y') + 1, length([die]))"),
    ('Substr( :die, 2, Contains( :die, "y" ) - 2 )', "if(find([die], 'y') - 2 < 0, part([die], 2, length([die])), part([die], 2, find([die], 'y') - 2))")])
def test_formulas(jsl, own):
    assert steps(f'dt << New Column( "New (x)", Numeric, Formula( {jsl} ) );') == [{"id": "new_x", "step": "add", "column": "new_x", "as": own}]
    assert steps(f'c = dt << New Column( "New (x)" ); c << Set Formula( {jsl} ); c << Eval Formula;')[0]["as"] == own


def test_match_and_if_kinds_come_from_their_results():
    found = read(OPEN + 'dt << New Column( "score", Formula( Match( :grade, "A", 100, "B", 80, 0 ) ) ); dt << New Column( "band", Formula( Match( :grade, "A", "High", "Low" ) ) ); '
                        'dt << New Column( "flag", Numeric, Nominal, Formula( Match( :grade, "A", 1, 0 ) ) ); dt << New Column( "pick", Formula( Match( :grade, "A", :x, :y ) ) ); '
                        'dt << Data Filter( Add Filter( Columns( :score, :band ) ) ); dt << Distribution( Column( :score ), Column( :band ), Column( :flag ) ); '
                        'dt << Graph Builder( Variables( X( :run ), Y( :pick ) ), Elements( Bar( X, Y ) ) );')
    assert not found.unread and [f["as"] for f in found.filters] == ["range", "pick"]
    assert [c["chart"] for c in found.charts.values()] == [
        {"chart": "histogram", "y": "score"}, {"chart": "bar", "x": "band"}, {"chart": "bar", "x": "flag"}, {"chart": "bar", "x": "run", "y": "pick"}]


def test_two_times_are_asked_about_because_jmp_counts_in_seconds():
    found = read(OPEN + 'dt << New Column( "Wait", Formula( :done - :began ) ); dt << New Column( "More", Formula( :Wait - :Wait ) );')
    assert found.open == ["Are done and began times? Then JMP counts the seconds between them."]


def test_a_column_whose_formula_is_not_read_is_never_looked_for_in_the_data():
    found = read(OPEN + 'c = dt << New Column( "Mask" ); c << Set Formula( Munger( :lot, 1, "-", "" ) ); dt << Oneway( Y( :nm ), X( :Mask ) );')
    assert "mask" not in found.tables["lots"].get("expect", {}) and found.charts == {} and len(found.unread) == 2


def test_summary():
    found = read(OPEN + 's = dt << Summary( Group( :Lot, :Tool ), Mean( :Name( "Nm (x)" ) ), Std Dev( :Name( "Nm (x)" ) ), Output Table( "By lot" ) );\n'
                        's << New Column( "cv", Formula( :Name( "Std Dev(Nm (x))" ) / :Name( "Mean(Nm (x))" ) ) ); s << New Column( "bad", Formula( :gone + 1 ) );')
    assert found.tables["by_lot"] == {"from": {"table": "lots"}, "labels": {"n_rows": "N Rows", "mean_nm_x": "Mean(Nm (x))", "std_dev_nm_x": "Std Dev(Nm (x))"}, "steps": [
        {"id": "group", "step": "group", "by": ["lot", "tool"], "columns": {"n_rows": ["count"], "mean_nm_x": ["mean", "nm_x"], "std_dev_nm_x": ["sd", "nm_x"]}},
        {"id": "cv", "step": "add", "column": "cv", "as": "[std_dev_nm_x] / [mean_nm_x]"}]}
    assert found.tables["lots"]["expect"]["nm_x"] == {"column": "Nm (x)"} and [u["why"] for u in found.unread] == ["the table by_lot has no column gone"]


def test_a_summary_counts_the_values_of_a_column():
    found = read(OPEN + 'dt << Summary( Group( :lot ), N( :nm, :tool ), Mean( :nm ), data table name( "S 2" ) );')
    assert found.tables["s_2"]["steps"][0]["columns"] == {"n_rows": ["count"], "n_nm": ["count", "nm"], "n_tool": ["count", "tool"], "mean_nm": ["mean", "nm"]} and not found.unread + found.left_out
    found = read(OPEN + 'dt << Summary( Group( :lot ), Mean( :nm ), N( :nm ), statistics column name format( "column" ), Output Table( "S" ) );')
    assert list(found.tables["s"]["steps"][0]["columns"]) == ["n_rows", "nm"] and ["N(nm)" in s for s in found.left_out] == [True]


@pytest.mark.parametrize("jsl", ['Munger( :die, 3, "y" )', "Munger( :die, 0, 4 )", 'Munger( :die, 0, "" )', 'Munger( :die, 0, "y", "" )', 'Contains( :die, "y", 2 )', 'Substr( :die, Munger( :die, 0, "y" ) )', 'Substr( :die, Munger( :die, 0, "y" ) - 1 )',
                                 'Substr( :die, Munger( :die, 0, "y" ), 2 )', 'Substr( :die, 2, :a )', 'Left( :die, Contains( :die, "y" ) - 1 )', ":a ^ 2 ^ 3", "Power( :a )"])
def test_a_search_whose_result_is_not_sure_is_refused(jsl):
    found = read(OPEN + f'dt << New Column( "z", Formula( {jsl} ) );')
    assert len(found.unread) == 1 and "steps" not in found.tables["lots"]


def test_a_look_at_a_folder_changes_nothing_but_what_uses_the_list_is_not_read():
    found = read('files = Files In Directory( "C:\\fab" ); Show( files ); ' + OPEN + 'dt << Oneway( Y( :nm ), X( :tool ) ); Open( files[1] );')
    assert len(found.charts) == 1 and [u["text"] for u in found.unread] == ["Open( files[1] )"]


def test_summary_keeps_every_group_column():
    found = read(OPEN + 's = dt << Summary( Group( :lot ), Mean( :nm ), Group( :tool ), Group( :lot, :step ), Group(), Output Table( "S" ) ); s << Oneway( Y( :Name( "Mean(nm)" ) ), X( :lot ) );')
    assert found.tables["s"]["steps"] == [{"id": "group", "step": "group", "by": ["lot", "tool", "step"], "columns": {"n_rows": ["count"], "mean_nm": ["mean", "nm"]}}] and not found.unread and len(found.charts) == 1
    assert steps('dt << Summary( Group( :lot, :lot ), Mean( :nm ), Output Table( "S" ) );', "s")[0]["by"] == ["lot"]


def test_join():
    found = read(OPEN + 'b = Open( "tools.csv" ); j = dt << Join( With( b ), Select With( :vendor ), By Matching Columns( :tool = :name ), Drop multiples( 0, 0 ), '
                        'Include Nonmatches( 1, 0 ), Output Table( "Both" ) ); j << Oneway( Y( :nm ), X( :vendor ) );')
    assert found.tables["both"]["steps"] == [{"id": "join", "step": "join", "with": "tools", "link": "lots_tools", "take": ["vendor"], "unmatched": "keep"}]
    assert found.links == {"lots_tools": {"columns": {"both": ["tool"], "tools": ["name"]}}} and not found.unread
    assert read(OPEN + 'b = Open( "t.csv" ); dt << Join( With( b ), By Matching Columns( :a = :a ), Include Nonmatches( 1, 1 ) );').unread


BOTH = 'a = Open( "a.csv" ); b = Open( "b.csv" ); DO j = a << Join( With( b ), By Matching Columns( :lot = :lot ), Output Table( "J" ) ); j << Oneway( Y( :nm ), X( :tool ) );'
QUERIES = ('a = Open Database( "DSN=F;", "SELECT {} FROM x", "A" ); b = Open Database( "DSN=F;", "SELECT {} FROM y", "B" ); '
           'j = a << Join( With( b ), By Matching Columns( :lot = :lot ), Output Table( "J" ) ); j << Oneway( Y( :nm ), X( :tool ) );')


def joined(script, **files):
    """The columns that the join takes from the second table, and what is asked."""
    found = read(script, look=lambda table, file: files.get(file[:-4]))
    assert not found.unread, found.unread
    return found.tables["j"]["steps"][0]["take"], [q for q in found.open if "joined" in q]


@pytest.mark.parametrize(("a", "b", "take", "asked"), [
    (["lot", "nm"], ["lot", "tool"], ["tool"], ""), (["lot", "tool"], ["Lot", "N m"], ["nm"], ""), (["lot", "nm", "tool"], ["lot", "x"], [], ""),
    (["lot", "x"], ["lot", "nm", "tool"], ["nm", "tool"], ""), (["lot", "x"], None, ["nm", "tool"], ""), (None, ["lot", "x"], [], ""),  # it has to be in one of them
    (["lot", "nm", "tool"], ["lot", "tool"], [], "tool"), (["lot", "nm", "tool"], None, [], "nm tool"), (None, ["lot", "nm", "tool"], [], "nm tool"), (None, None, [], "nm tool")])
def test_a_joined_column_is_looked_for_in_both_files(a, b, take, asked):
    got, questions = joined(BOTH.replace("DO", ""), a=a, b=b)
    assert sorted(got) == take and sorted(q.split(" holds ")[1].split(":")[0] for q in questions) == asked.split()


def test_a_joined_column_is_looked_for_in_the_select_of_both_queries():
    assert joined(QUERIES.format("lot, x.nm", "lot, UPPER( t ) AS tool")) == (["tool"], [])
    assert joined(QUERIES.format("lot, AVG( x ) AS nm", "*"))[1] and joined(QUERIES.format("*", "lot, tool"))[1]
    assert joined(QUERIES.format("lot, AVG( x ) AS nm", "*"))[0] == ["tool"]  # not in the first, so it can only be in the second


def test_what_the_script_did_to_a_table_counts_before_its_file():
    a, b = ["lot", "nm", "was"], ["lot", "was"]
    assert joined(BOTH.replace("DO", 'Column( b, "was" ) << Set Name( "tool" );'), a=a, b=b) == (["was"], [])
    assert joined(BOTH.replace("DO", 'b << New Column( "tool", Formula( Uppercase( :was ) ) );'), a=a, b=b) == (["tool"], [])
    assert joined(BOTH.replace("DO", 'a << New Column( "tool", Formula( Uppercase( :was ) ) );'), a=a, b=[*b, "tool"])[1]  # both have one
    stacked = 'b = b << Stack( Columns( :p, :q ), Source Label Column( "tool" ), Stacked Data Column( "v" ) );'
    assert joined(BOTH.replace("DO", stacked), a=a, b=["lot", "p", "q"]) == (["tool"], [])
    found = read(BOTH.replace("DO", stacked).replace("X( :tool )", "X( :p )"), look=lambda table, file: a if file == "a.csv" else ["lot", "p", "q"])
    assert [u["why"] for u in found.unread] == ["the joined table j has no column p"]


@pytest.mark.parametrize("does", ['For( i = 1, i <= 2, i++, a << New Column( "t" || Char( i ), Formula( :nm * i ) ) );', 'Column( a, "x" ) << Set Name( pre || "ol" );',
                                  'a << Bivariate( Y( :nm ), X( :x ), Fit Line( {Save Residuals} ) );', 'Eval( more );',
                                  'a << New Column( "tool", Character );', 'a << New Column( "tool", Formula( Fly( :x ) ) );'])
def test_a_file_does_not_settle_it_after_columns_that_cannot_be_told(does):
    found = read(BOTH.replace("DO", does), look=lambda table, file: ["lot", "nm", "x"] if file == "a.csv" else ["lot", "tool"])
    assert not found.charts or [q for q in found.open if "holds tool" in q]


def test_a_column_that_was_used_in_the_second_table_is_still_asked_for():
    assert len(joined(BOTH.replace("DO", "b << Oneway( Y( :nm ), X( :tool ) );"))[1]) == 2


def test_many_joins_of_one_table_do_not_take_forever():
    many = 't2 = a << Sort( By( :lot ) ); a = a << Join( With( t2 ), By Matching Columns( :lot = :lot ) ); ' * 60
    found = read('a = Open( "a.csv" ); ' + many + 'a << Oneway( Y( :nm ), X( :tool ) );', look=lambda table, file: ["lot", "nm", "tool"])
    assert found.open


def test_a_column_that_select_with_leaves_out_is_in_the_first_table():
    assert joined(BOTH.replace("DO", "").replace("By Matching", "Select With( :nm ), By Matching")) == (["nm"], [])


def test_a_table_joined_twice_is_followed_to_the_right_file():
    twice = BOTH.replace("DO", 'c = Open( "c.csv" ); a = a << Join( With( c ), By Matching Columns( :lot = :lot ), Output Table( "AC" ) );')
    found = read(twice, look=lambda table, file: {"a.csv": ["lot", "x"], "b.csv": ["lot", "tool"], "c.csv": ["lot", "nm"]}[file])
    assert not found.open and [found.tables[t]["steps"][0]["take"] for t in ("ac", "j")] == [["nm"], ["tool"]]


def test_set_name_drops_the_old_name_and_updates_the_handle():
    found = read('dt = Open( "lots.csv", Columns( lot = Character, temp = Numeric ) ); c = Column( dt, "temp" ); c << Set Name( "room_temp" ) << Modeling Type( "Nominal" ); '
                 'c << Set Name( "ambient" ); dt << New Column( "temp", Formula( :nm + 1 ) ); dt << Oneway( Y( :temp ), X( :ambient ) );')
    assert not found.unread and found.tables["lots"]["expect"]["temp"] == {"kind": "category"} and found.tables["lots"]["labels"] == {"temp": "ambient", "temp_2": "temp"}
    assert [c["chart"] for c in found.charts.values()] == [{"chart": "compare", "y": "temp_2", "group": "temp"}]
    found = read(OPEN + 'f = dt << Summary( Group( :lot ), Mean( :temp ), Output Table( "By lot" ) ); Column( f, "Mean(temp)" ) << Set Name( "temp" ); '
                        'f << Distribution( Column( :Name( "Mean(temp)" ) ) );')
    assert found.charts == {} and [u["why"] for u in found.unread] == ["the table by_lot has no column Mean(temp)"]
    found = read('dt = Open( "lots.csv", Columns( lot = Character, temp = Numeric ) ); Column( dt, "temp" ) << Set Name( "Temp" ); dt << Distribution( Column( :Temp ) );')
    assert not found.unread and found.tables["lots"]["labels"] == {"temp": "Temp"} and list(found.tables["lots"]["expect"]) == ["lot", "temp"]
    found = read('dt = Open( "lots.csv", Columns( lot = Character, temp = Numeric ) ); Column( dt, "temp" ) << Set Name( "room_temp" ) << Fly(); dt << Distribution( Column( :temp ) );')
    assert len(found.unread) == 1 and list(found.tables["lots"]["expect"]) == ["lot", "temp"] and not found.tables["lots"].get("labels")
    found = read('dt = Open( "lots.csv", Columns( lot = Character, tool = Character ) ); raw = Open( "furnace.csv" ); '
                 'f = raw << Summary( Group( :lot ), Mean( :temp ), Output Table( "By lot" ) ); Column( f, "Mean(temp)" ) << Set Name( "temp" ); '
                 'j = dt << Join( With( f ), Select With( :temp ), By Matching Columns( :lot = :lot ), Output Table( "Joined" ) ); j << Oneway( Y( :temp ), X( :tool ) );')
    assert not found.unread and found.tables["joined"]["steps"][0]["take"] == ["mean_temp"] and [c["chart"] for c in found.charts.values()] == [{"chart": "compare", "y": "mean_temp", "group": "tool"}]


def test_a_table_made_before_a_rename_keeps_the_old_name():
    made = 'dt << New Column( "temp", Formula( :nm + 1 ) ); s = dt << Subset( All Rows( 1 ), Output Table( "S" ) ); Column( dt, "temp" ) << Set Name( "room" ); '
    found = read(OPEN + made + 's << Oneway( Y( :temp ), X( :tool ) ); dt << Oneway( Y( :room ), X( :tool ) );')
    assert not found.unread and [(c["table"], c["chart"]["y"]) for c in found.charts.values()] == [("s", "temp"), ("lots_2", "temp")]
    found = read(OPEN + 'raw = Open( "f.csv" ); f = raw << Summary( Group( :lot ), Mean( :nm ), Output Table( "F" ) ); j = dt << Join( With( f ), By Matching Columns( :lot = :lot ), Output Table( "J" ) ); '
                        'Column( f, "Mean(nm)" ) << Set Name( "mm" ); j << Oneway( Y( :Name( "Mean(nm)" ) ), X( :tool ) );')
    assert found.tables["j"]["steps"][0]["take"] == ["mean_nm"] and "mean_nm" not in found.tables["lots"]["expect"]


@pytest.mark.parametrize("before", ['Column( dt, "temp" ) << Set Name( "room" ); ', ':room << Set Values( [1, 2] ); Column( dt, "room" ) << Set Name( "temp" ); '])
def test_a_name_that_is_gone_or_whose_values_are_not_known(before):
    found = read(OPEN + before + 'dt << Oneway( Y( :temp ), X( :tool ) );')
    assert not found.charts and found.unread


def test_what_a_function_does_to_a_table():
    chart = 'dt << Oneway( Y( :nm ), X( :tool ) );'
    for own, first, unread in (("dt << Select Where( :nm > 5 ); dt << Delete Rows", "leave_out", 0), ("dt << New Column( \"nm2\", Formula( :nm + 1 ) )", "add", 0), ("more()", "", 2)):
        found = read(f"more = Function( {{}}, dt << Delete Rows ); go = Function( {{}}, {own} ); " + OPEN + "go();" + chart)
        assert len(found.unread) == unread and bool(found.charts) != bool(unread) and [s["step"] for s in found.tables["lots"].get("steps", [])] == [first] * bool(first)
    found = read('go = Function( {}, dt = Open( "b.csv" ) ); ' + OPEN + "go();" + chart)
    assert [c["table"] for c in found.charts.values()] == ["b"] and not found.unread


@pytest.mark.parametrize("call", ['go( Data Table( "lots" ) )', "go( :nm )", "::go( dt )", "here:go( {dt} )", "Apply( go, {dt} )"])
def test_what_a_function_gets_counts_as_changed(call):
    found = read("go = Function( {t}, t << Delete Rows ); " + OPEN + call + "; dt << Oneway( Y( :nm ), X( :tool ) );")
    assert not found.charts and len(found.unread) == 2


def test_a_function_that_gets_only_a_number_leaves_the_table_alone():
    found = read("say = Function( {n}, Show( n ) ); " + OPEN + "say( N Rows( dt ) ); dt << Oneway( Y( :nm ), X( :tool ) );")
    assert len(found.charts) == 1


def test_a_filter_in_a_function_is_asked_about_once():
    found = read('go = Function( {}, dt << Data Filter( Add Filter( Columns( :a ), Where( :a == 1 ) ) ) ); ' + OPEN + 'go(); go(); dt << Oneway( Y( :nm ), X( :tool ) );')
    assert len(found.open) == 1 and found.lines[found.open[0]] == 1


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


@pytest.mark.parametrize("jsl", [
    "Distribution( Y( :nm ), Freq( :n ) )", "Distribution( Continuous Distribution( Column( :nm ), Freq( :n ) ) )", "Oneway( Y( :nm ), X( :tool ), Weight( :n ) )",
    "Bivariate( Y( :nm ), X( :temp ), Freq( :n ) )", "Variability Chart( Y( :nm ), X( :tool ), Freq( :n ) )", "Pareto Plot( Cause( :why ), Freq( :n ), Weight( :w ) )",
    "Graph Builder( Variables( X( :tool ), Y( :nm ), Frequency( :n ) ), Elements( Bar( X, Y ) ) )",
    'Graph Builder( Variables( X( :run ), Y( :nm ) ), Elements( Points( X, Y, Summary Statistic( "Mean" ) ) ) )'])
def test_a_chart_whose_rows_count_more_than_once_is_not_drawn_without_that(jsl):
    found = read(OPEN + f"dt << {jsl};")
    assert found.charts == {} and [u["line"] for u in found.unread] == [2] and "mentat's" in found.unread[0]["why"]


def test_the_groups_of_a_pareto_plot_are_listed():
    found = read(OPEN + "dt << Pareto Plot( Cause( :why ), X( :tool ), Freq( :n ) );")
    assert len(found.charts) == 1 and "In Pareto Plot: X( :tool )" in found.left_out


@pytest.mark.parametrize("again", ["Exclude", "Exclude()", "Hide and Exclude", 'Exclude( "toggle" )', "Exclude( 0 )"])
def test_a_second_exclude_without_a_1_can_bring_rows_back(again):
    mark = "dt << Select Where( :a > 1 ); "
    found = read(OPEN + f"{mark} dt << Exclude; {mark} dt << {again}; dt << Distribution( Column( :nm ) );")
    assert len(found.tables["lots"]["steps"]) == 1 and not found.charts and [u["why"] for u in found.unread][0] == "mentat can't bring excluded rows back"
    assert len(steps(f"{mark} dt << Exclude; dt << Select Where( :b > 1 ); dt << Exclude( 1 );")) == 2


@pytest.mark.parametrize("does", ["dt << Subset( All Rows );", 'dt << Stack( Columns( :a, :b ), Source Label Column( "W" ), Stacked Data Column( "V" ) );', "dt << Concatenate( b );",
                                  "b << Concatenate( dt );", "b << Join( With( dt ), By Matching Columns( :a = :a ) );", "dt << Sort( By( :a ) );"])
def test_only_a_summary_is_sure_to_pass_over_excluded_rows(does):
    before = 'b = Open( "b.csv" );' + OPEN + "dt << Select Where( :a > 1 ); dt << Exclude;"
    found = read(before + does)
    assert len(found.tables) == 2 and "keeps the rows that it excludes" in found.unread[0]["why"]
    assert not read(before + "dt << Summary( Group( :a ) );").unread


@pytest.mark.parametrize("does", ["f = dt << Data Filter( Add Filter( Columns( :a ), Where( :a == 1 ) ) );", "f = dt << Data Filter(); f << Add Filter( Columns( :a ), Where( :a == 1 ) );",
                                  "dt << Data Filter( Add Filter( Columns( x ), Where( x == 1 ) ) );", "d << Local Data Filter( Add Filter( Columns( :a ), Where( :a == 1 ) ) );",
                                  'New Window( "w", Data Filter Context Box( dt << Data Filter( Local, Add Filter( Columns( :a ), Where( :a == 1 ) ) ) ) );'])
def test_a_filter_that_starts_with_some_rows_is_asked_about(does):
    found = read(OPEN + "d = dt << Distribution( Column( :nm ) );" + does)
    assert len(found.charts) == 1 and len(found.open) == 1 and found.open[0].startswith("Which rows should the charts and tables show?")


def test_a_filter_takes_the_selection_and_can_exclude():
    found = read(OPEN + "dt << Select Where( :b > 1 ); dt << Data Filter( Add Filter( Columns( :a ), Where( :a == 1 ) ) ); dt << Delete Rows;")
    assert "steps" not in found.tables["lots"] and "which rows are selected" in found.unread[0]["why"]
    found = read(OPEN + "dt << Data Filter( Mode( Include( 1 ) ), Add Filter( Columns( :a ), Where( :a == 1 ) ) ); dt << Select Where( :b > 1 ); dt << Exclude;")
    assert "steps" not in found.tables["lots"] and len(found.unread) == 1


@pytest.mark.parametrize("does", ["Summary( Group( :a ), Mean( :b ), Include marginal statistics )", 'Summary( Group( :a ), "Include marginal statistics" )', "Subset( All rows, Randomly )",
                                  'Stack( Columns( :a, :b ), Source Label Column( "W" ), Stacked Data Column( "V" ), Drop All Rows( 1 ) )', 'Subset( {1, 2} )',
                                  'Stack( Columns( :a, :b ), Source Label Column( "W" ), Stacked Data Column( "V" ), Contiguous )',
                                  'Join( With( b ), By Matching Columns( :a = :a ), "Cartesian Join" )'])
def test_an_option_of_a_table_step_that_is_not_known_is_refused(does):
    found = read('b = Open( "b.csv" );' + OPEN + f"dt << {does};")
    assert list(found.tables) == ["b", "lots"] and "steps" not in found.tables["lots"] and "mentat doesn't know" in found.unread[0]["why"]


def test_options_that_change_nothing_are_no_reason_to_refuse():
    assert steps('dt << Stack( Columns( :a, :b ), Source Label Column( "W" ), Stacked Data Column( "V" ), Name( "Non-stacked columns" )( Keep( :c ) ), "invisible", Output Table( "T" ) );', "t")
    assert steps('dt << Summary( private, Group( :a ), N, Link to Original Data Table( 0 ), Output Table( "S" ) );', "s")
    assert steps('dt << Summary( Group( :a ), Mean( :b ), Freq( "None" ), Statistics Column Name Format( "column" ), Output Table( "S" ) );', "s")
    for how in ("Append to first table", '"Append to First Table"', "Append to first table( 1 )"):
        assert [s["step"] for s in steps(f'b = Open( "b.csv" ); dt << Concatenate( b, {how} );')] == ["append"]


def test_all_rows_are_not_only_the_selected_ones():
    for how in ("All Rows", "All Rows( 1 )"):
        found = read(OPEN + f"dt << Select Where( :a > 1 ); dt << Subset( {how} );")
        assert len(found.tables) == 2 and not any("steps" in t for t in found.tables.values())


def test_what_a_button_does_to_a_table_is_never_lost():
    found = read(OPEN + 'w = New Window( "w", Button Box( "Go", dt << Select Where( :a > 1 ) << Exclude, w << Close Window ) );')
    assert [s["step"] for s in found.tables["lots"]["steps"]] == ["leave_out"] and not found.unread
    assert read(OPEN + 'New Window( "w", Button Box( "Go", dt << Data Filter( Add Filter( Columns( :a ), Where( :a == 1 ) ) ) ) );').open
    assert read(OPEN + 'New Window( "w", Button Box( "Go", other << Exclude ) );').unread


@pytest.mark.parametrize("does", [":n << Preselect Role( Freq );", 'dt << New Column( "m", Numeric, Preselect Role( Weight ) );', "f = Function( {t}, t << Exclude ); f( dt );"])
def test_what_changes_every_later_chart_is_not_passed_over(does):
    found = read(OPEN + does + "dt << Distribution( Column( :nm ) );")
    assert not found.charts and "in a way that wasn't read" in found.unread[-1]["why"]


def drawn(script):
    found = read(OPEN + script)
    assert not found.unread, found.unread
    return [c["chart"] for c in found.charts.values()], found.tables["lots"].get("steps", []), [x for x in found.left_out if "Colors" not in x]


def test_groups_inside_groups_become_one_column():
    charts, made, left = drawn("Variability Chart( Y( :v, :w ), X( :tool, :Lot No ) );")
    assert charts == [{"chart": "compare", "y": y, "group": "tool_lot_no"} for y in "vw"] and not left
    assert made == [{"id": "tool_lot_no", "step": "add", "column": "tool_lot_no", "as": "join([tool], ' / ', [lot_no])"}]  # once for both
    charts, _, left = drawn("Graph Builder( Variables( X( :tool ), X( :part, Position( 1 ) ), Y( :v ) ), Elements( Box Plot( X, Y ) ) );")
    assert charts == [{"chart": "compare", "y": "v", "group": "tool_part"}] and not left
    charts, made, _ = drawn("Variability Chart( Y( :v ), X( :tool, :lot ), By( :part ) ); Variability Chart( Y( :v ), X( :part, :tool, :lot ) );")
    assert [c["group"] for c in charts] == ["part_tool_lot"] * 2 and len(made) == 2 and made[-1]["as"] == "join([part], ' / ', [tool], ' / ', [lot])"
    assert "More columns" in " ".join(drawn("Graph Builder( Variables( X( :tool ), X( :part ), Y( :v ) ), Elements( Box Plot( X, Y ) ) );")[2])  # side by side in JMP


@pytest.mark.parametrize(("jsl", "chart"), [
    ("Distribution( Continuous Distribution( Column( :v ) ), By( :tool ) );", {"chart": "histogram", "y": "v", "group": "tool"}),
    ("Bivariate( Y( :v ), X( :w ), By( :tool, :part ) );", {"chart": "scatter", "x": "w", "y": "v", "group": "tool_part"}),
    ("Oneway( Y( :v ), X( :tool ), By( :part ) );", {"chart": "compare", "y": "v", "group": "part_tool"}),
    ("Graph Builder( Variables( X( :day ), Y( :v ), Wrap( :part ) ), Elements( Line( X, Y ) ) );", {"chart": "line", "x": "day", "y": "v", "group": "part"}),
    ("Graph Builder( Variables( X( :day ), Y( :v ), Overlay( :tool ), Group X( :part ) ), Elements( Line( X, Y ) ) );", {"chart": "line", "x": "day", "y": "v", "group": "part_tool"}),
])
def test_one_chart_for_each_group_becomes_groups_in_one(jsl, chart):
    charts, _, left = drawn(jsl)
    assert charts == [chart] and len(left) == 1 and left[0].count("One chart for each ") == 1 and ("its test takes all" in left[0]) == (chart["chart"] == "compare")


def test_a_number_written_on_a_chart_is_lost_only_if_the_table_lacks_it():
    box = 'Graph Builder( Variables( X( :tool ), Y( :v ) ), Elements( Box Plot( X, Y ), Caption Box( X, Y, Summary Statistic( "%s" ) ) ) );'
    assert not drawn(box % "Mean")[2] and not drawn(box % "N")[2] and "Caption Box" in drawn(box % "Max")[2][0]
    bar = 'Graph Builder( Variables( X( :tool ), Y( :v ) ), Elements( Bar( X, Y, Summary Statistic( "%s" ) ), Caption Box( X, Y, Summary Statistic( "%s" ) ) ) );'
    assert not drawn(bar % ("Sum", "Sum"))[2] and drawn(bar % ("Sum", "Mean"))[2]


def test_clearing_a_selection_changes_no_chart():
    assert drawn("dt << Clear Row Selection; Oneway( Y( :v ), X( :tool ) );")[0]


def test_a_month_makes_its_column_a_time():
    found = read(OPEN + 'dt << New Column( "Month", Character, Formula( Char( Year( :out ) ) || "-" || If( Length( Char( Month( :out ) ) ) == 1, "0" || Char( Month( :out ) ), Char( Month( :out ) ) ) ) );'
                 "dt << Graph Builder( Variables( X( :Month ), Y( :v ) ), Elements( Bar( X, Y ) ) );")
    assert not found.unread and found.tables["lots"]["expect"]["out"]["kind"] == "time"
    month, wait = 'dt << New Column( "m", Formula( Month( :out ) ) ); ', 'dt << New Column( "wait", Formula( (:out - :in) / 3600 ) ); '
    found, later = read(OPEN + month + wait), read(OPEN + wait + month)
    assert {s["as"] for f in (found, later) for s in f.tables["lots"]["steps"]} == {"month([out])", "days([out], [in]) * 86400 / 3600", "(days([out], [in]) * 86400) / 3600"} and not later.open
    quoted = read(OPEN + 'dt << New Column( "x", Formula( If( :out - :in > 5, "[out] - [in]", "it\'s" ) ) ); ' + month)
    assert quoted.tables["lots"]["steps"][0]["as"].endswith(", '[out] - [in]', 'it''s')") and "days(" in quoted.tables["lots"]["steps"][0]["as"]
    assert read(OPEN + 'dt << New Column( "x", Formula( Substr( :lot, Length( :lot ) - 2 ) ) );').unread
    chain = read(OPEN + 'dt << New Column( "x", Formula( :a - :b ) ); dt << New Column( "y", Formula( :out - :b ) ); ' + month)
    assert not chain.open and chain.tables["lots"]["steps"][0]["as"] == "days([a], [b]) * 86400"
    assert found.tables["lots"]["expect"]["in"]["kind"] == "time" and not found.open
    assert read(OPEN + 'dt << New Column( "x", Formula( :out * 2 ) ); dt << New Column( "m", Formula( Month( :a, 1 ) ) );').unread


def _lined(axis: str, *lines: tuple, chart: str = "Graph Builder( Variables( X( :tool ), Y( :nm ) ), Elements( Points( X, Y ) )") -> str:
    refs = ", ".join(f'Add Ref Line( {at}, "Solid", "Red", "{label}", 1 )' for at, label in lines)
    return f'dt << {chart}, SendToReport( Dispatch( {axis}, ScaleBox, {{Min( 0 ), {refs}}} ) ) );'


GRAPH, ONEWAY = '{}, "nm"', "Oneway( Y( :nm ), X( :tool )"


@pytest.mark.parametrize(("does", "limits"), [
    (_lined(GRAPH, (5, "LSL 5"), (-1.5, "x")), {"low": 5}), (_lined(GRAPH, ("lo", "LSL"), ("lo + 4", "USL"), (7, "Target")), {"low": 5, "high": 9, "target": 7}),
    (_lined(GRAPH, (5, "nm LSL-5"), (9, "USL: 9 Ohms")), {"low": 5, "high": 9}), (_lined('{"Oneway Analysis"}, "2"', (-5, "Upper Spec Limit"), chart=ONEWAY), {"high": -5}),
    (_lined('{"nm"}, "1"', (5, "LSL"), chart="Distribution( Continuous Distribution( Column( :nm ) )"), {"low": 5}),
    (_lined(GRAPH, (5, "LSL")) + _lined('{"x"}, "2"', (5, "LSL"), (9, "USL"), chart=ONEWAY), {"low": 5, "high": 9})])
def test_labeled_lines_become_limits(does, limits):
    found = read("lo = 5; " + OPEN + does)
    assert found.limits == {"lots": {"nm": limits}} and not found.unread


@pytest.mark.parametrize(("does", "why"), [
    (_lined(GRAPH, (5, "LCL"), (9, "UCL 9")), "The line at 9 called UCL 9: only one called LSL"), (_lined(GRAPH, (5, "")), "The line at 5: only"),
    (_lined(GRAPH, (5, "LSL to USL")), "only one called"), (_lined(GRAPH, (5, "Pulsl")), "only one called"),
    (_lined(GRAPH, ("Col Mean( :nm )", "LSL")), "only known when the script runs"), (_lined('{}, "tool"', (5, "LSL")), "which column's axis"),
    (_lined(GRAPH, (5, "LSL"), chart="Bivariate( Y( :nm ), X( :temp )"), "which column's axis"),
    (_lined(GRAPH, (5, "LSL")).replace("ScaleBox", "ScaleBox( 2 )"), "which column's axis"), (_lined(GRAPH, (5, "LSL")).replace("Y( :nm )", "Y( :nm ), Y( :temp, Position( 1 ) )"), "which column's axis"),
    (_lined(GRAPH, (5, "LSL"), chart='Graph Builder( Variables( X( :tool ), Y( :nm ) ), Elements( Bar( X, Y, Summary Statistic( "Sum" ) ) )'), "no single values"),
    *((_lined(GRAPH, (8, label)), "only one called") for label in ("80% of USL", "USL/2", "LSL - 3 sigma", "Target max", "No USL", "UCL target", "Large LSL", "USL 9", "LSL " + "1" * 90000 + " x")),
    ('Open Database( "DSN=FAB;UID=" || who, "SELECT a FROM t", "T" );' + _lined(GRAPH, (5, "WHO")).replace('"WHO"', "who").replace("dt <<", 'Data Table( "lots" ) <<'), "The line at 5: Add Ref Line( 5"),
    (_lined('{"Oneway"}, "Std Dev"', (5, "USL"), chart=ONEWAY), "which column's axis"), (_lined(GRAPH, (5, "LSL"), (6, "LSL")), "draws several for nm"), (_lined(GRAPH, (5, "LSL")) + _lined(GRAPH, (6, "LSL")), "draws several for nm"),
    (_lined(GRAPH, (9, "LSL"), (6, "USL")), "in their order"),
    (_lined(GRAPH, (5, "LSL")).replace("SendTo", 'Where( :tool == "T1" ), SendTo') + "dt << Distribution( Column( :nm ) );", "show different rows")])
def test_lines_that_are_no_sure_limits_are_named(does, why):
    found = read('who = "fab_reader"; ' + OPEN + does)
    assert "fab_reader" not in repr(found.left_out)
    assert not found.limits and any(why in s for s in found.left_out) and found.charts and not found.unread


SINGLE = 'dt << Control Chart( Sample Label( :lot ), Group Size( 1 ), KSigma( 3 ), Chart Col( :nm, Individual Measurement( Show Control Limits( 1 ) ) ) );'
SORTED = "dt << Sort( By( :made ), Replace Table );"


def test_a_control_chart_goes_by_what_the_rows_are_sorted_by():
    for script in (SORTED + SINGLE, SORTED + "dt2 = dt << Subset( All Rows, Selected columns only( 0 ) );" + SINGLE.replace("dt", "dt2"),
                   SORTED + "dt << Control Chart Builder( Variables( Y( :nm ) ), Show Two Shewhart Charts( 0 ), Chart( Position( 1 ), Points( Statistic( \"Individual\" ) ), Limits( Sigma( \"Moving Range\" ) ) ), Chart( Position( 2 ) ) );"):
        found = read(OPEN + script)
        assert not found.unread and [c["chart"] for c in found.charts.values()] == [{"chart": "control", "x": "made", "y": "nm"}], found.unread
        assert any("go by made" in s for s in found.left_out)
    found = read(OPEN + SORTED + SINGLE.replace("Limits( 1 )", "Limits( 0 ), Shade Zones( 1 )").replace("KSigma", "Range Span( 3 ), KSigma").replace(") ) );", ") ), By( :tool ) );"))
    assert found.charts["nm_by_made"]["chart"]["group"] == "tool" and any("hides its control limits and shades the zones" in s for s in found.left_out)


def test_a_table_keeps_the_order_that_it_was_made_with():
    on = lambda script: [c["chart"]["x"] for c in read(OPEN + script).charts.values()]
    part, two = "dt2 = dt << Subset( All Rows, Selected columns only( 0 ) );", SINGLE.replace("dt", "dt2")
    assert on(part + SORTED + two) == [] and on(SORTED + part + SORTED.replace("made", "lot") + two) == ["made"]
    assert on('c = Column( dt, "made" ); dt << Sort( By( c ), Replace Table ); c = Column( dt, "lot" );' + SINGLE) == ["made"]
    assert on(SORTED + 'Column( dt, "made" ) << Set Name( "old" ); dt << New Column( "made", Numeric, Formula( :nm * 2 ) );' + SINGLE) == []


@pytest.mark.parametrize(("script", "why"), [
    ('Column( dt, "nm" ) << Set Property( "Control Limits", {Avg( 5 )} );' + SORTED + SINGLE, "without the kind of chart"), (SINGLE, "isn't known"), (SORTED + 'dt2 = dt << Summary( Group( :lot ), Mean( :nm ) );dt2 << Control Chart( Chart Col( :lot, Individual Measurement ) );', "isn't known"),
    ("dt << Sort( By( :lot, :made ), Replace Table );" + SINGLE, "isn't known"), (SORTED + "dt << Sort( By( :lot, :made ), Replace Table );" + SINGLE, "isn't known"),
    (SORTED + SINGLE.replace("KSigma( 3 )", "KSigma( 2 )"), "KSigma( 2 )"), (SORTED + SINGLE.replace("Group Size( 1 )", "Sample Size( :lot )"), "Sample Size"),
    (SORTED + SINGLE.replace("Group Size( 1 )", "Range Span( 3 )"), "two by two"),
    (SORTED + SINGLE.replace("Show Control Limits( 1 )", "UCL( 5 )"), "only some of the control limits"), (SORTED + SINGLE.replace("Individual Measurement", "XBar"), "XBar"),
    (SORTED + SINGLE.replace("Individual Measurement( Show Control Limits( 1 ) )", "Run Chart"), "a run chart"), (SORTED + "dt << Control Chart( Chart Col( :nm ) );", "no such chart"),
    (SORTED + "dt << Control Chart Builder( Variables( Subgroup( :lot ), Y( :nm ) ) );", "Subgroup"), (SORTED + "dt << Control Chart Builder( Variables( Y( :nm ) ), Class( Shewhart Attribute ) );", "Class"),
    (SORTED + "dt << Control Chart Builder( Variables( Y( :nm ) ), Chart( Limits( Sigma( \"Range\" ) ) ) );", "Limits")])
def test_another_control_chart_is_refused(script, why):
    found = read(OPEN + script)
    assert not found.charts and why in found.unread[-1]["why"], found.unread


@pytest.mark.parametrize(("sql", "column"), [
    ("SELECT a, t.b AS c FROM t ORDER BY t.b DESC;", "c"), ("SELECT * FROM t ORDER BY made", "made"), ("SELECT a.k, b.k2 FROM a JOIN b ON a.i = b.i ORDER BY a.k", "k"),
    ("SELECT row_number() OVER (ORDER BY z) r, z FROM t ORDER BY z", "z"), ("SELECT a FROM t WHERE d > {since} ORDER BY a", "a"), ("SELECT [Made At] FROM t ORDER BY [Made At]", "Made At"),
    ("SELECT a FROM t ORDER BY a, b", ""), ("WITH x AS (SELECT q FROM z ORDER BY q) SELECT a FROM x", ""), ("SELECT x + 1 AS made, made FROM t ORDER BY made", ""), ("SELECT max(a) m FROM t GROUP BY b ORDER BY max(a)", ""),
    ("SELECT a FROM t ORDER BY 1", ""), ("SELECT a FROM t ORDER BY b", ""), ("SELECT a FROM t ORDER BY a LIMIT 5", ""), ("SELECT a FROM t UNION SELECT a FROM u ORDER BY a", ""), ("SELECT a FROM t", ""),
    ("SELECT made - wait AS delta, nm FROM m ORDER BY made", ""), ("SELECT made::date, date FROM m ORDER BY made", ""), ("SELECT made + tool, tool FROM m ORDER BY made", ""), ("SELECT made - wait FROM m ORDER BY wait", ""),
    ("SELECT k AS z FROM t MINUS SELECT z AS q FROM u ORDER BY z", ""), ("SELECT lower(a) AS made FROM t ORDER BY made", "made"), ("SELECT t.made day FROM t ORDER BY made", "day")])
def test_the_column_that_a_query_ends_its_order_with(sql, column):
    assert ordered(sql) == column


def test_rows_that_meet_one_of_several_conditions_are_left_out_one_condition_after_the_other():
    out = steps('dt << Select Where( (:a > 1 & :b < 2) | :c >= 3 | :tool == "T9" | 5 < :a ); dt << Exclude;')
    assert [s["step"] for s in out] == ["leave_out"] * 4 and [s["where"] for s in out] == [[["a", ">", 1], ["b", "<", 2]], [["c", ">=", 3]], [["tool", "=", "T9"]], [["a", ">", 5]]] and len({s["id"] for s in out}) == 4
    assert [s["step"] for s in steps("dt << Select Where( :a > 1 | :b < 2 ); dt << Invert Row Selection; dt << Subset( Output Table( \"rest\" ) );", "rest")] == ["leave_out"] * 2
    for does in ("dt << Subset( Selected Rows( 1 ) );", "dt << Invert Row Selection; dt << Delete Rows;"):
        found = read(OPEN + "dt << Select Where( :a > 1 | :b < 2 );" + does)
        assert "steps" not in found.tables["lots"] and any("only leave them out" in u["why"] for u in found.unread)
    assert read(OPEN + 'dt << Select Where( :a > 1 & (:b > 1 | :c > 1) ); dt << Delete Rows;').unread


ROWS = "dt << Select Where( :a > 1 ); For Each Row( If( {}, {} ) );"


@pytest.mark.parametrize(("test", "then"), [("Selected( Row State() ) == 1", "Hidden( Row State() ) = 1; Excluded( Row State() ) = 1;"), ("Selected( Row State() )", "Excluded( Row State() ) = 1")])
def test_selected_rows_that_are_excluded_one_by_one(test, then):
    assert steps(ROWS.format(test, then)) == steps("dt << Select Where( :a > 1 ); dt << Exclude;")


@pytest.mark.parametrize(("test", "then"), [("Selected( Row State() ) == 0", "Excluded( Row State() ) = 1"), ("Selected( Row State() )", "Hidden( Row State() ) = 1"), ("Selected( Row State() )", "Excluded( Row State() ) = 0"),
                                            ("Selected( Row State( 3 ) )", "Excluded( Row State() ) = 1"), ("Selected( Row State() )", "Excluded( Row State() ) = 1, :a = 2"), ("Selected( Row State() )", "Excluded( Row State() ) = 1; :a = 2"), (":a > 1", "Excluded( Row State() ) = 1")])
def test_rows_changed_one_by_one_in_another_way_are_not_read(test, then):
    found = read(OPEN + ROWS.format(test, then) + "dt << Distribution( Column( :nm ) );")
    assert "steps" not in found.tables["lots"] and len(found.unread) >= 2 and not found.charts


TWIN = 'c = dt << New Column( "Lot Type", Character ); c << Set Formula( Match( :lottype, "A", "a", "other" ) );'


def test_two_columns_whose_names_differ_only_in_spaces():
    found = read(OPEN + TWIN + "dt << Oneway( Y( :nm ), X( :Lot Type ) ); dt << Oneway( Y( :nm ), X( :lottype ) ); dt << Summary( Group( :Lot Type, :lottype ), Output Table( \"s\" ) );")
    assert not found.unread and [c["chart"]["group"] for c in found.charts.values()] == ["lot_type", "lottype"] and "lottype" in found.tables["lots"]["expect"] and "lot_type" not in found.tables["lots"]["expect"]
    assert found.tables["lots"]["steps"][0] == {"id": "lot_type", "step": "add", "column": "lot_type", "as": "match([lottype], 'A', 'a', 'other')"}
    assert found.tables["s"]["steps"][0]["by"] == ["lot_type", "lottype"]
    assert "isn't sure which column" in read(OPEN + TWIN + "dt << Oneway( Y( :nm ), X( :Name( \"L ot Type\" ) ) );").unread[0]["why"]
    assert read(OPEN + TWIN.replace(":lottype", ":Name( \"lot type\" )")).unread  # capitals alone make no other column


def test_a_twin_of_a_column_that_changed_unread_is_not_used():
    found = read(OPEN + TWIN + ":lottype << Set Values( x ); dt << Oneway( Y( :nm ), X( :lottype ) ); dt << Oneway( Y( :nm ), X( :Lot Type ) );")
    assert len(found.unread) == 3 and not found.charts


def test_a_number_sign_ends_a_column_name():
    assert steps("dt << Select Where( :Test # > 1 | :Lot# == 2 ); dt << Exclude;")[0]["where"] == [["test", ">", 1]]
    assert read(OPEN + "dt << Distribution( Column( :Device # ) );").tables["lots"]["expect"] ["device"]["column"] == "Device #"
    assert read(OPEN + "dt << Distribution( Column( :Lot# ) );").tables["lots"]["expect"] ["lot"]["column"] == "Lot#"
    assert not read(OPEN + "dt << Distribution( Column( :Lot # 2 ) );").charts


@pytest.mark.parametrize("does", [":Lot Type << Set Each Value( Uppercase( :lottype ) );", 'dt << Oneway( Y( :a ), X( :lottype ) ); dt << New Column( "Lot Type", Character, Formula( Match( :lottype, "A", "a", "b" ) ) );'])
def test_a_column_that_may_be_the_same_one_is_not_used_afterwards(does):
    found = read(OPEN + does + "dt << Oneway( Y( :nm ), X( :Lot Type ) );")
    assert len(found.unread) == 2 and not any(c["chart"]["y"] == "nm" for c in found.charts.values())


def test_twins_are_those_of_one_table_and_of_what_is_made_from_it():
    found = read(OPEN + 'b = Open( "b.csv" ); b << New Column( "Lot Type", Formula( Uppercase( :a ) ) );' + TWIN + "b << Oneway( Y( :nm ), X( :lottype ) ); s = dt << Subset( All Rows ); s << Oneway( Y( :nm ), X( :lottype ) );")
    assert [c["chart"]["group"] for c in found.charts.values()] == ["lot_type", "lottype"] and "lottype" not in found.tables["b"]["expect"] and not found.unread
    closed = read(OPEN + "s = dt << Summary( Group( :lottype ), Mean( :nm ) );" + 'b = Open( "b.csv" ); d = b << New Column( "Lot Type", Formula( Uppercase( :lottype ) ) ); j = b << Join( With( s ), By Matching Columns( :a = :lottype ) ); j << Oneway( Y( :c ), X( :lottype ) );')
    assert "lottype" not in found.tables["b"]["expect"] and len([t for t in closed.tables if "lottype" in closed.tables[t].get("expect", {})]) == 2


def test_a_limit_never_goes_to_the_twin():
    found = read(OPEN + 'dt << New Column( "Thick ness", Formula( :thickness * 2 ) ); dt << Graph Builder( Variables( X( :a ), Y( :thickness ), Y( :Thick ness ) ), Elements( Points( X, Y ) ), '
                 'SendToReport( Dispatch( {}, "thickness", ScaleBox, {Add Ref Line( 5, "Solid", "Red", "USL", 1 )} ) ) );')
    assert "thick_ness" not in found.limits.get("lots", {})


def test_a_formula_that_is_not_read_leaves_no_twins():
    found = read(OPEN + 'c = dt << New Column( "Lot Type" ); c << Set Formula( Fly( :lottype ) ); dt << Oneway( Y( :nm ), X( :lottype ) );')
    assert len(found.unread) == 2 and not found.charts


def test_a_column_of_another_table_or_of_an_earlier_copy_makes_no_twin():
    found = read(OPEN + 'b = Open( "b.csv" ); b << New Column( "Lot Type", Formula( Uppercase( :a ) ) ); dt:Lot Type << Set Each Value( Uppercase( :lottype ) ); dt << Oneway( Y( :nm ), X( :lottype ) );')
    assert found.unread and not found.charts
    found = read(OPEN + 'p = dt << Subset( All Rows, Output Table( "p" ) );' + TWIN + "p << Oneway( Y( :nm ), X( :Lot Type ) );")
    assert found.unread and not found.charts
    assert not read(OPEN + 'c = dt << New Column( "Lot Type" ); c << Set Each Value( Uppercase( :lottype ) );').unread


@pytest.mark.parametrize(("jsl", "own"), [
    ('Date Increment( :t, "Week", 0, "start" )', "start([t], 'sunday')"), ('Date Increment( :t, "week" )', "later(start([t], 'sunday'), 1, 'week')"), ('Date Increment( :t, "Month", -2 )', "later(start([t], 'month'), -2, 'month')"),
    ('Date Increment( :t, "Day", 3, "actual" )', "later([t], 3, 'day')"), ('Date Increment( :t, "Week", 0 ) + In Days( 1 )', "later(start([t], 'sunday'), 1, 'day')"),
    ('Date Increment( :t, "Day", 0 ) + In Days( 1 ) + In Hours( 2 )', "later(later(start([t], 'day'), 1, 'day'), 2, 'hour')"),
    ('Date Increment( Date Increment( :t, "Day", 0 ) - In Hours( 6 ), "Day", 0 )', "start(later(start([t], 'day'), -6, 'hour'), 'day')"), ('Year( Date Increment( :t, "Quarter", 0 ) )', "year(start([t], 'quarter'))")])
def test_date_increment(jsl, own):
    """A week in JMP begins on Sunday. "start", which holds without a word too, goes from the beginning of the week, month ... on."""
    found = read(OPEN + f'dt << New Column( "w", Numeric, Formula( {jsl} ) );')
    table, = found.tables.values()
    assert [s["as"] for s in table["steps"]] == [own] and not found.open and found.left_out == ([WEEKS] if "week" in jsl.lower() else [])


@pytest.mark.parametrize("jsl", ['Date Increment( :t, "Month", 1, "actual" )', 'Date Increment( :t, "Day", 1.5, "fractional" )', 'Date Increment( :t, "Day", 1.5 )', 'Date Increment( :t, unit, 0 )', 'Date Increment( :t, "Fortnight", 0 )',
                                 'Date Increment( :t, "Day", :n )', 'Date Increment( 5, "Day", 0 )'])
def test_a_date_increment_that_isnt_sure_is_not_translated(jsl):
    found = read(OPEN + f'dt << New Column( "w", Numeric, Formula( {jsl} ) );')
    assert not any(t.get("steps") for t in found.tables.values()) and found.unread
