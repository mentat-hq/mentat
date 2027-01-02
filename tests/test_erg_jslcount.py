"""How much of a JMP script came over (src/mentat/erg/jslcount.py). Every script here is made up."""
import pytest

from mentat import cli
from mentat.erg import jslcount, jslfile
from mentat.erg.jsl import Script

OPEN = 'dt = Open( "lots.csv" );\n'


def said(script, library=None, press=()):
    made = jslfile.convert(script, "a.jsl", library=library, press=press)
    assert made.file, made.left_out
    return str(jslcount.count(made.found, made.file))


@pytest.mark.parametrize("script, want", [
    (OPEN + "Distribution( Column( :nm ) );", "2 of 2 steps converted (100%)."),
    ("// a note\nNames Default To Here( 1 );\n" + OPEN + 'Show( dt );\nn = 3;\nDistribution( Column( :nm ) );\nWait( 1 );', "2 of 2 steps converted (100%)."),
    (OPEN + "Distribution( Column( :nm ) );\nFly( dt );", "2 of 3 steps converted (66%). Left out: line 3."),
    (OPEN + 'dt << Oneway( Y( :nm ), X( :tool ), Means( 1 ) );', "2 of 2 steps converted, 1 of them only in part: line 2."),
    (OPEN + 'dt << Oneway( Y( :nm ), X( :tool ), Means( 1 ) );\nFly( dt );\nFly( dt );', "2 of 4 steps converted (50%), 1 of them only in part: line 2. Left out: lines 3, 4."),
    (OPEN + "Distribution( Column( :nm ) );\nFor( i = 1, i < 3, i++,\n Distribution( Column( :um ) );\n x = i;\n dt << Save( \"b.csv\" );\n);", "2 of 4 steps converted (50%). Left out: lines 4, 6."),
    (OPEN + "Distribution( Column( :nm ) );\n" + "Fly( dt );\n" * 7, "2 of 9 steps converted (22%). Left out: lines 3, 4, 5, 6, 7 and 2 more."),
])
def test_the_sentence(script, want):
    assert said(script) == want == said(script)


def test_what_goes_with_its_table_is_left_out_too():
    """A step that was understood counts only if it still stands in the file."""
    script = OPEN + 'Distribution( Column( :nm ) );\nother = Open( "b.csv" );\nother << New Column( "x", Numeric, Formula( :a + 1 ) );\nother << Distribution( Column( :x ) );'
    made = jslfile.convert(script, "a.jsl")
    assert str(jslcount.count(made.found, made.file)) == "5 of 5 steps converted (100%)."
    del made.file["tables"]["b"]
    made.file["charts"] = {n: c for n, c in made.file["charts"].items() if c["table"] != "b"}
    assert str(jslcount.count(made.found, made.file)) == "2 of 5 steps converted (40%). Left out: lines 3, 4, 5."


@pytest.mark.parametrize("script, want", [
    # the file has the filter, and asks which rows count: never 100%
    ("dt << Data Filter( Mode( Include( 1 ) ), Add Filter( Columns( :nm ), Where( :nm >= 3 ) ) );\nDistribution( Column( :nm ) );", "3 of 3 steps converted, 1 of them only in part: line 2."),
    ("dt << Data Filter( Add Filter( Columns( :nm ) ) );\nDistribution( Column( :nm ) );", "2 of 2 steps converted (100%)."),
    # several statements on one line: only the table that is gone is left out
    ('a = Open( "a.csv" ); b = Open( "b.csv" ); Fly( a );\nb << Distribution( Column( :x ) );\ndt << Distribution( Column( :nm ) );', "4 of 6 steps converted (66%). Left out: line 2."),
])
def test_a_filter_with_rows_chosen_and_statements_on_one_line(script, want):
    assert said(OPEN + script) == want


def test_a_function_counts_once_and_only_where_it_runs():
    script = OPEN + "draw = Function( {t},\n t << Distribution( Column( :nm ) );\n);\nnever = Function( {t}, t << Delete Rows );\ndraw( dt );\ndraw( dt );"
    assert said(script) == "2 of 2 steps converted (100%)."


def test_an_included_script_counts_and_one_that_is_not_there_ends_the_count():
    script = 'Include( "load.jsl" );\nDistribution( Column( :nm ) );'
    assert said(script, {"load.jsl": OPEN + "Fly( dt );"}) == "2 of 3 steps converted (66%). Left out: line 2 of load.jsl."
    assert said(OPEN + "Distribution( Column( :nm ) );\n" + script, {}) == "None"


def test_a_menu_counts_what_each_button_does():
    script = OPEN + 'New Window( "Menu",\n Button Box( "A", Distribution( Column( :nm ) ) ),\n Button Box( "B", dt << Oneway( Y( :nm ), X( :tool ) ); Fly( dt ) )\n);'
    menu = jslfile.convert(script, "a.jsl").found.menu
    assert [said(script, press=b["press"]) for b in menu] == ["2 of 2 steps converted (100%).", "2 of 3 steps converted (66%). Left out: line 4."]


def test_steps_are_found_without_running_the_script():
    script = Script('If( x > 1, dt << Delete Rows, dt << Delete Columns( :a ) );\n:b[2] = 5;\nx = 5;\nNew Window( "w", V List Box( dt << Distribution( Column( :a ) ), Button Box( "go", Bivariate( Y( :a ), X( :b ) ) ) ) );\ndt << Select Where( :a > 1 );')
    assert [script.line(n) for n in jslcount.of_script(script).values()] == [1, 1, 2, 4, 4]


def test_convert_prints_it(tmp_path, capsys):
    (tmp_path / "a.jsl").write_text(OPEN + "Distribution( Column( :nm ) );\nFly( dt );")
    (tmp_path / "lots.csv").write_text("nm\n1\n2\n")
    assert cli.main(["convert", str(tmp_path / "a.jsl")]) == 0
    assert "    2 of 3 steps converted (66%). Left out: line 3.\n    Left out: Line 3: Not understood: Fly( dt )" in capsys.readouterr().out
