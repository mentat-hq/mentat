"""JMP scripts as mentat files (src/mentat/erg/jslfile.py). Every script here is made up."""
import random
import time

import pytest

from mentat.erg import analysis
from mentat.erg.jsl import JslError
from mentat.erg.jslfile import Made, _short, convert, convert_menu, qualified, selected

OPEN = 'dt = Open( "C:\\fab\\lots.csv" );\n'
SNOW = ('conn = "DRIVER={SnowflakeDSIIDriver};SERVER=acme-plant1.snowflakecomputing.com;UID=qc_reader;AUTHENTICATOR=externalbrowser;WAREHOUSE=WH1;DATABASE=PLANT;SCHEMA=RAW;ROLE=READER";\n'
        'dt = Open Database( conn, "QUERY", "Lots" );\ndt << Oneway( Y( :nm ), X( :Tool ) );')
YIELD = '''connection = "DSN=FABDB;UID=fab_reader;PWD=brass-otter-52;";
New Window( "Yield by tool", V List Box(
    Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ), Text Box( "To" ), toBox = Text Edit Box( "2026-12-31" ),
    Button Box( "Run",
        from = fromBox << Get Text; to = toBox << Get Text;
        sql = "SELECT tool, 100.0 * SUM(good_dies) / SUM(total_dies) AS yield, COUNT(*) AS wafers
FROM wafers
WHERE finished BETWEEN '" || from || "' AND '" || to || "'
GROUP BY tool ORDER BY tool";
        dt = Open Database( connection, sql, "Yield" );
        If( N Rows( dt ) == 0, note << Set Text( "Nothing found" ),
            dt << Graph Builder( Variables( X( :tool ), Y( :yield ) ), Elements( Bar( X, Y, Legend( 1 ) ) ) ) );
    ),
    note = Text Box( "" ) ) );'''
MENU = 'New Window( "Fab analyses", V List Box( Button Box( "A  Yield", Include( "yield.jsl" ) ), Button Box( "B  Lots", Include( "lots.jsl" ) ), Button Box( "C  Gone", Include( "gone.jsl" ) ) ) );'


def made(script: str, file: str = "lots.jsl", **more) -> Made:
    """The result, whose file has been through a real write and read."""
    out = convert(script, file, **more)
    if out.file:
        assert analysis.parse(analysis.text(out.file).encode()) == out.file
    return out


def test_a_query_window_becomes_the_file_that_a_person_wrote_by_hand():
    asked = made(YIELD, "yield.jsl")
    assert asked.file is None and list(asked.needs) == ["fabdb"] and "dsn FABDB" in asked.needs["fabdb"]
    for place in ("sqlserver/fab-sql01/fab", "SERVER=FAB-SQL01;DATABASE=Fab;UID=me;PWD=brass-otter-52"):
        out = made(YIELD, "yield.jsl", places={"FABDB": place})
        assert not (out.needs or out.left_out or out.open)
        own, hand = out.file, analysis.read(analysis.Path(__file__).parent / "fixtures/analysis/yield-by-tool.mentat")
        assert own["name"] == "Yield by tool" and own["inputs"] == hand["inputs"] and own["tables"]["yield"]["from"] == hand["tables"]["yield"]["from"]
        assert own["tables"]["yield"]["expect"] == {"tool": {"kind": "category"}, "yield": {"kind": "number"}}
        assert [c["chart"] for c in own["charts"].values()] == [c["chart"] for c in hand["charts"].values()]
        assert "otter" not in repr(out) and "fab_reader" not in repr(own) and out.found.sign_in == {"yield": {"name": "fab_reader"}}
    assert "The answer can't be used" in made(YIELD, places={"fabdb": "FABDB"}).needs["fabdb"]


def test_a_menu_becomes_one_file_for_each_button():
    out, said = convert_menu("Menu.jsl", {"menu.jsl": MENU, "Yield.jsl": YIELD, "lots.jsl": 'x = Password("brass'}, {"fabdb": "sqlserver/fab-sql01/fab"})
    assert list(out) == ["menu.jsl", "Yield.jsl"] and out["menu.jsl"].file is None and out["menu.jsl"].left_out == ["The script only starts others"]
    assert (out["Yield.jsl"].file["name"], out["Yield.jsl"].file["menu"]) == ("A Yield", "Fab analyses")
    assert len(said) == 2 and "lots.jsl: " in said[0] and said[1] == "gone.jsl isn't there, which the button C Gone starts."


def test_a_menu_in_one_script_becomes_one_file_for_each_button(monkeypatch):
    script = ('dt = Open( "lots.csv" ); New Window( "Fab", Text Box( "Least" ), low = Number Edit Box( 5 ), Button Box( "Thin", dt << Oneway( Y( :nm ), X( :tool ) ) ), '
              'Button Box( "Lots", n = low << Get; dt << Select Where( :nm < n ); dt << Delete Rows; dt << Oneway( Y( :nm ), X( :lot ) ) ), Button Box( "More", Include( "more.jsl" ) ) );')
    out, said = convert_menu("fab.jsl", {"fab.jsl": script, "more.jsl": 'b = Open( "b.csv" ); b << Distribution( Column( :a ) );'})
    assert list(out) == ["fab.jsl", "fab.jsl: Thin", "fab.jsl: Lots", "more.jsl"] and not said
    files = {k: m.file for k, m in out.items() if m.file}
    assert [(f["name"], f["menu"]) for f in files.values()] == [("Thin", "Fab"), ("Lots", "Fab"), ("More", "Fab")] and "steps" not in files["fab.jsl: Thin"]["tables"]["lots"]
    assert files["fab.jsl: Lots"]["inputs"][0]["ask"] == "Least" and len(files["fab.jsl: Lots"]["charts"]) == 1
    alone = script.split(', Button Box( "More"')[0] + " );"
    assert convert(alone, "fab.jsl").left_out == ["The script only starts others"] and len(convert_menu("fab.jsl", {"fab.jsl": alone})[0]) == 3
    monkeypatch.setattr("mentat.erg.jslfile.MOST_LETTERS", len(script) + 1)
    big, said = convert_menu("fab.jsl", {"fab.jsl": script})
    assert len(big) == 1 and "too large" in said[0] and "Thin" in said[0]


def test_a_menu_to_pick_from_that_starts_other_scripts():
    menu = 'New Window( "Fab", <<Modal, rb = Radio Box( {"Yield", "Lots"} ), Button Box( "OK", c = rb << Get ) ); If( c == 1, Include( "a.jsl" ), Include( "b.jsl" ) );'
    out, said = convert_menu("fab.jsl", {"fab.jsl": menu, "a.jsl": 'a = Open( "a.csv" ); a << Distribution( Column( :x ) );', "b.jsl": 'b = Open( "b.csv" ); b << Distribution( Column( :x ) );'})
    assert [(m.file["name"], m.file["menu"], list(m.file["tables"])) for m in out.values() if m.file] == [("Yield", "Fab", ["a"]), ("Lots", "Fab", ["b"])] and not said
    more, _ = convert_menu("fab.jsl", {"fab.jsl": 'Include( "helpers.jsl" );' + menu + 'If( c == 1, d = Open( "d.csv" ), 1 );'})
    assert any("goes on after a choice" in s for s in more["fab.jsl"].left_out)


def test_snowflake_gets_the_schema_of_the_connection():
    out = made(SNOW.replace("QUERY", "SELECT tool, nm FROM lots"))
    assert out.file["tables"]["lots"] == {"from": {"database": "snowflake/acme-plant1/plant", "sql": ["SELECT tool, nm FROM RAW.lots"]},
                                          "expect": {"tool": {"kind": "category", "column": "Tool"}, "nm": {"kind": "number"}}, "labels": {"tool": "Tool"}}
    assert [s for s in out.left_out if "schema RAW" in s] and [s for s in out.left_out if "warehouse WH1 and the role READER" in s] and not out.open
    assert "qc_reader" not in repr((out.file, out.left_out, out.open))
    refused = made(SNOW.replace("QUERY", "SELECT mail(tool) AS tool, nm FROM lots"))
    assert refused.file is None and any("Line 2: The table lots" in s and "MAIL" in s for s in refused.left_out) and any("The chart nm by Tool" in s for s in refused.left_out)


@pytest.mark.parametrize(("sql", "own"), [
    ("SELECT * FROM lots l, tools JOIN PLANT.RAW.x ON 1 = 1", "SELECT * FROM S.lots l, S.tools JOIN PLANT.RAW.x ON 1 = 1"),
    ("WITH a AS (SELECT x FROM lots), b (c) AS (SELECT 1) SELECT * FROM a JOIN b ON a.x = b.c JOIN d ON {x} = 'from y'",
     "WITH a AS (SELECT x FROM S.lots), b (c) AS (SELECT 1) SELECT * FROM a JOIN b ON a.x = b.c JOIN S.d ON {x} = 'from y'"),
    ("SELECT u IS DISTINCT FROM v, (SELECT max(w) FROM (SELECT * FROM good) g) FROM t WHERE z IN (SELECT q FROM h) AND a IS NOT DISTINCT FROM b",
     "SELECT u IS DISTINCT FROM v, (SELECT max(w) FROM (SELECT * FROM S.good) g) FROM S.t WHERE z IN (SELECT q FROM S.h) AND a IS NOT DISTINCT FROM b"),
    ('SELECT a FROM "Lots" UNION ALL SELECT a, b FROM t, LATERAL flatten(input => t.v) f ORDER BY a, b', 'SELECT a FROM S."Lots" UNION ALL SELECT a, b FROM S.t, LATERAL flatten(input => t.v) f ORDER BY a, b'),
    ("SELECT s.limit, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY nm) AS med FROM lots s GROUP BY tool ORDER BY a LIMIT 5", "SELECT s.limit, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY nm) AS med FROM S.lots s GROUP BY tool ORDER BY a LIMIT 5"),
    ("SELECT EXTRACT(day FROM ts) FROM t JOIN u ON t.a IS DISTINCT FROM b", "SELECT EXTRACT(day FROM ts) FROM S.t JOIN S.u ON t.a IS DISTINCT FROM b"),
    ("SELECT a FROM t // no", None)])
def test_only_names_of_tables_get_a_schema(sql, own):
    assert qualified(sql, "S") == own


@pytest.mark.parametrize(("sql", "columns"), [
    ("SELECT DISTINCT TOP 5 a.Lot, [Nm x], COUNT(*) AS n, x + 1 y1 FROM t", {}), ("SELECT a.Lot, [Nm x], COUNT(*) AS n, MAX(d) last FROM t", {"lot": ("Lot", False), "nm_x": ("Nm x", False), "n": ("n", True), "last": ("last", False)}),
    ("SELECT x + t.a FROM t", {}), ("SELECT db..t.a, t.[b c] FROM t", {"a": ("a", False), "b_c": ("b c", False)}),
    ("SELECT * FROM t", {}), ("SELECT a, SUM(b) FROM t", {}), ("SELECT CASE WHEN a = 1 THEN 2 END FROM t", {}), ("WITH a AS (SELECT 1 b) SELECT b FROM a", {}), ("SELECT SUM(a) / b AS c FROM t", {"c": ("c", False)})])
def test_the_columns_of_a_query_that_nothing_uses(sql, columns):
    assert selected(sql) == columns


def test_a_query_without_a_chart_still_becomes_a_table():
    out = made(SNOW.split("dt <<")[0].replace("QUERY", "SELECT lot, nm, COUNT(*) AS n FROM RAW.lots GROUP BY lot, nm"))
    assert out.file["tables"]["lots"]["expect"] == {"lot": {"kind": "category"}, "nm": {"kind": "category"}, "n": {"kind": "number"}}
    assert "open" not in made(SNOW.split("dt <<")[0].replace("QUERY", "SELECT Lot, nm FROM RAW.lots"), kinds={"lot": "category", "nm": "number"}).file
    assert out.file["open"] == ["What do these columns of lots hold, numbers, texts or times? The script doesn't say, and each counts as a text now: lot, nm"]


def test_kinds_come_from_what_is_done_with_a_column():
    out = made(OPEN + 's = dt << Summary( Group( :Lot ), Mean( :nm ), Max( :late ), Output Table( "By lot" ) ); s << New Column( "x", Formula( :Name( "Max(late)" ) * 2 ) );\n'
               'b = Open( "tools.csv" ); j = dt << Join( With( b ), Select With( :vendor ), By Matching Columns( :chamber = :name ), Output Table( "Both" ) );\n'
               'j << New Column( "first", Formula( If( :vendor == "A", :name2, "x" ) ) ); dt << Select Where( :chamber == "C1" ); dt << Delete Rows; dt << Oneway( Y( :nm ), X( :first ) );')
    kinds = {c: e["kind"] for t in out.file["tables"].values() for c, e in t.get("expect", {}).items()}
    assert kinds["nm"] == kinds["late"] == "number" and kinds["chamber"] == kinds["name"] == kinds["vendor"] == "category"
    assert any("count as texts: Lot" in s for s in out.left_out)


def test_two_times_can_be_told_and_then_jmps_seconds_are_right():
    script = OPEN + 'dt << New Column( "Wait", Formula( (:done - :began) / 3600 ) ); dt << Oneway( Y( :Wait ), X( :tool ) );'
    out = made(script)
    assert [q for q in out.file["open"] if "Line 2: Are done and began times?" in q] and out.file["tables"]["lots"]["steps"][0]["as"] == "([done] - [began]) / 3600"
    out = made(script, kinds={"Done": "time", "began": "time"})
    assert not out.open and out.file["tables"]["lots"]["steps"][0]["as"] == "days([done], [began]) * 86400 / 3600" and out.file["tables"]["lots"]["expect"]["done"] == {"kind": "time"}


def test_a_refused_step_takes_along_all_that_comes_from_its_table():
    out = made(OPEN + 'dt << New Column( "bad", Formula( :tool * 2 ) ); dt << Select Where( :tool == "T1" ); s = dt << Subset( Selected Rows( 1 ), Output Table( "One" ) );\n'
               's << Oneway( Y( :nm ), X( :tool ) ); dt << Data Filter( Add Filter( Columns( :tool ) ) );\nb = Open( "more.csv" ); b << Distribution( Column( :a ) );', kinds={"tool": "category"})
    assert list(out.file["tables"]) == ["more"] and [c["table"] for c in out.file["charts"].values()] == ["more"] and "filters" not in out.file
    said = "\n".join(out.file["left_out"])
    assert "Line 2: The table lots: its step bad: * needs a number" in said and "The table one: it needs the table lots" in said and "Line 3: The chart nm by tool" in said and "The filter on tool" in said


def test_what_is_not_understood_is_in_the_file_with_its_line_and_no_sign_in():
    out = made(OPEN + 'dt << Oneway( Y( :nm ), X( :tool ) );\nFly( "UID=qc_reader;" );\ndt << Control Chart( Chart Col( :nm ) );')
    assert out.file["left_out"] == ['Line 3: Not understood: Fly( "…" ) (mentat doesn\'t know this command)',
                                    "Line 4: Not understood: dt << Control Chart( Chart Col( :nm ) ) (mentat has no such chart or analysis)"]


def test_questions_about_something_that_is_gone_stop_nothing():
    out = made(OPEN + 'dt << Oneway( Y( :nm ), X( :tool ) );\n' + SNOW.split("dt <<")[0].replace("QUERY", 'SELECT * FROM RAW.t WHERE a = \'" || Word( 1, z ) || "\''))
    assert list(out.file["tables"]) == ["lots"] and "open" not in out.file and any("What goes into the query" in s for s in out.left_out)


def test_a_question_stays_while_one_table_still_needs_it():
    one = 'NAME = Open( "NAME.csv" ); NAME << New Column( "Wait", Formula( :done - :began ) ); BAD NAME << Oneway( Y( :Wait ), X( :tool ) );\n'
    out = made(one.replace("NAME", "old").replace("BAD", 'old << New Column( "bad", Formula( :tool * 2 ) );') + one.replace("NAME", "new").replace("BAD", ""), kinds={"tool": "category"})
    assert list(out.file["tables"]) == ["new"] and any("Are done and began times?" in q for q in out.file["open"])


@pytest.mark.parametrize("said", ['Run Program( Executable( "sqlcmd" ), Options( {"-U", "jdoe77"} ) );', 'New HTTP Request( URL( "https://jdoe77@fab.example/api" ) );', 'cfg["user"] = "jdoe77"; // jdoe77',
                                  'Frob( "fab-sql01", "jdoe77", /* jdoe77 */ "brass-otter-52" );', 'Open Database( "DSN=X", "SELECT a FROM t WHERE b = \'" || Look( "jdoe77" ) || "\'" );',
                                  'New Window( "W", Text Box( "User" ), u = Text Edit Box( "jdoe77" ), Button Box( "Run", n = u << Get Text; Open Database( "DSN=X;UID=" || n, "SELECT a FROM t WHERE b = \'" || n || "\'", "T" ) ) );',
                                  'New Window( "W", Text Box( "User" ), u = Combo Box( {"jdoe77", "x"} ), Button Box( "Run", n = u << Get Selected; Open Database( "DSN=X;UID=" || n, "SELECT a FROM t WHERE b = \'" || n || "\'", "T" ) ) );'])
def test_no_name_that_signs_in_gets_out(said):
    out = made(OPEN + "dt << Oneway( Y( :nm ), X( :tool ) );\n" + said, places={"x": "sqlserver/a/b"})
    assert out.file and "jdoe77" not in repr((out.file, out.needs, out.left_out, out.open)) and "otter" not in repr(out)


def test_two_files_of_one_name_in_two_folders_are_asked_about():
    script = 'a = Open( "C:\\jdoe77\\2025\\lots.csv" ); b = Open( "C:\\jdoe77\\2026\\lots.csv" ); a << Oneway( Y( :nm ), X( :tool ) ); b << Oneway( Y( :nm ), X( :tool ) );'
    out = made(script)
    assert out.file is None and list(out.needs) == ["lots_2"] and "jdoe77" not in repr(out.needs)
    assert [t["from"]["file"] for t in made(script, places={"lots_2": "lots-2026.csv"}).file["tables"].values()] == ["lots.csv", "lots-2026.csv"]
    assert made(script.replace("2025", "2026")).file


@pytest.mark.parametrize(("piece", "own"), [
    ('Format( Today(), "yyyy-mm-dd" ) || " 00:00:00"', "CONCAT({until}, ' 00:00:00')"), ('Format( Today(), "ddMonyyyy" ) || "%"', None), ('"A" || Char( low << Get ) || "%"', None), ('"%" || (lot << Get Text) || "%"', "CONCAT('%', {lot}, '%')")])
def test_only_texts_and_plain_days_are_put_together_by_the_database(piece, own):
    out = made(f'New Window( "W", Text Box( "Low" ), low = Number Edit Box( 5 ), Text Box( "Lot" ), lot = Text Edit Box( "L" ), Button Box( "Run", '
               f'dt = Open Database( "DSN=X", "SELECT tool, nm FROM t WHERE a LIKE \'" || {piece} || "\'", "T" ); dt << Oneway( Y( :nm ), X( :tool ) ) ) );', places={"x": "sqlserver/a/b"})
    if own:
        assert out.file["tables"]["t"]["from"]["sql"] == [f"SELECT tool, nm FROM t WHERE a LIKE {own}"] and "open" not in out.file
    else:
        assert out.file is None and any("only a piece of a longer text" in s for s in out.left_out)


def test_a_dsn_called_like_a_table_keeps_its_own_question():
    script = 'a = Open Database( "DSN=data;", "SELECT x, y FROM t", "Lots" ); a << Oneway( Y( :x ), X( :y ) ); b = Data Table( "data" ); b << New Column( "bad", Formula( :tool * 2 ) ); b << Oneway( Y( :bad ), X( :tool ) );'
    out = made(script, kinds={"tool": "category"})
    assert out.file is None and list(out.needs) == ["dsn data"]
    assert "not-known" not in repr(made(script, kinds={"tool": "category"}, places={"dsn data": "sqlserver/a/b"}).file)


def test_two_unknown_columns_that_are_compared_are_asked_about():
    script = OPEN + 'dt << New Column( "late", Formula( If( :done > :due, 1, 0 ) ) ); dt << Oneway( Y( :late ), X( :tool ) );'
    out = made(script)
    assert out.file["tables"]["lots"]["expect"]["due"] == {"kind": "number"} and "done, due" in out.file["open"][0]
    assert "open" not in made(script, kinds={"done": "time", "due": "time"}).file


def test_a_script_with_half_a_letter_and_long_chains_of_formulas():
    with pytest.raises(JslError):
        convert('dt = Open( "lo\ud800ts.csv" );', "x.jsl")
    assert made(OPEN + 'dt << Oneway( Y( :nm ), X( :tool ) ); Frob( "DSN=X;\ufeffPWD=abc;" );').file
    many = "".join(f'dt << New Column( "x{i}", Formula( If( :a{i} == :a{i + 1} & :p{i} == :q{i} & Is Missing( :r{i} ), 1, 0 ) ) );\n' for i in range(20))
    began = time.monotonic()
    assert made(OPEN + many + 'dt << New Column( "y", Formula( :a20 * 2 ) );').file["tables"]["lots"]["expect"]["a0"] == {"kind": "number"} and time.monotonic() - began < 8


def test_a_script_of_a_jmp_table():
    out = made('Thickness( Oneway( Y( :nm ), X( :tool ) ) )', "lots.jmp")
    assert out.file["name"] == "Thickness" and out.file["came_from"]["script"] == "Thickness" and out.file["tables"]["lots" if "lots" in out.file["tables"] else "data"]["from"] == {"file": "lots.jmp"}


def test_a_file_that_is_picked_has_to_be_named():
    script = 'dt = Open(); dt << Distribution( Column( :a ) );'
    out = made(script)
    assert out.file is None and list(out.needs) == ["table"]
    assert made(script, places={"table": "lots.csv"}).file["tables"]["table"]["from"] == {"file": "lots.csv"}
    assert made(script, places={"table": "../lots.csv"}).file is None


@pytest.mark.parametrize(("box", "start", "asks"), [("Number Edit Box()", 0, True), ("Number Edit Box( 5 )", 5, False), ("Text Edit Box()", "", False)])
def test_what_an_input_starts_with(box, start, asks):
    out = made(f'New Window( "W", <<Modal, Text Box( "Limit" ), b = {box}, Button Box( "Run", n = b << Get; m = b << Get Text ) );\n' + OPEN + f'dt << New Column( "x", Formula( Match( {"n" if "Number" in box else "m"}, :a, 1, 0 ) ) );')
    assert out.file["inputs"][0]["start"] == start and bool(out.open) == asks


def test_too_many_charts_and_long_queries():
    out = made(OPEN + "".join(f"dt << Distribution( Column( :c{i} ) );\n" for i in range(40)))
    assert len(out.file["charts"]) == 36 and sum("The chart c" in s for s in out.left_out) == 4
    line = "SELECT " + ", ".join(f"'it''s  -- {i}' AS column_{i}" for i in range(500)) + " FROM t"
    assert " ".join(_short(line)) == line and max(map(len, _short(line))) < 4000 and all(one.count("'") % 2 == 0 for one in _short(line))


def test_damaged_scripts_give_a_right_file_or_none():
    pick, scripts = random.Random(7), [YIELD, SNOW.replace("QUERY", "SELECT tool, nm FROM lots"), OPEN + 's = dt << Summary( Group( :Lot ), Mean( :nm ), Output Table( "By lot" ) ); s << New Column( "x", Formula( :Name( "Mean(nm)" ) * 2 ) );']
    for n in range(600):
        script = scripts[n % 3]
        a, b = sorted(pick.randrange(len(script)) for _ in range(2))
        script = pick.choice([script[:a] + script[min(b, a + 9):], script[:a] + pick.choice('";(){}[]|<:,\0é') + script[a:], script[:a] + script[a:b] * 2 + script[b:]])
        try:
            made(script, places={"fabdb": "sqlserver/fab-sql01/fab"})
        except JslError:
            pass


def test_a_part_that_could_give_a_wrong_result_is_in_the_file_with_its_line_and_reason():
    out = made(OPEN + "dt << Distribution( Continuous Distribution( Column( :nm ) ) );\ndt << Distribution( Y( :nm ), Freq( :n ) );\n"
               "dt << Data Filter( Add Filter( Columns( :nm ), Where( :nm > 1 ) ) );\ndt << Summary( Group( :tool ), Mean( :nm ), Include marginal statistics );")
    assert len(out.file["charts"]) == 1 and list(out.file["tables"]) == ["lots"]
    assert [s[:7] for s in out.file["left_out"]] == ["Line 3:", "Line 5:"] and "by a weight" in out.file["left_out"][0] and "in a summary" in out.file["left_out"][1]
    assert len(out.file["open"]) == 1 and out.file["open"][0].startswith("Line 4: Which rows")


def test_summary_with_separate_groups_keeps_them_all():
    out = made('dt = Open( "C:\\fab\\wafers.csv", Columns( lot = Character, tool = Character, nm = Numeric ) );\n'
               's = dt << Summary( Group( :lot ), Group( :tool ), Mean( :nm ), Output Table( "Lot means" ) );\ns << Oneway( Y( :Name( "Mean(nm)" ) ), X( :tool ) );', "lot_means.jsl")
    assert out.file["tables"]["lot_means"]["steps"] == [{"id": "group", "step": "group", "by": ["lot", "tool"], "columns": {"n_rows": ["count"], "mean_nm": ["mean", "nm"]}}]
    assert not out.left_out and out.open == ["Line 2: Does the summary of wafers group by all of these: lot, tool? The script names them one by one."]


def test_a_renamed_column_does_not_shadow_a_joined_column_of_the_old_name():
    script = ('dt = Open( "C:\\fab\\lots.csv", Columns( lot = Character, tool = Character, temp = Numeric ) );\nColumn( dt, "temp" ) << Set Name( "room_temp" );\n'
              'raw = Open( "C:\\fab\\furnace.csv" );\nf = raw << Summary( Group( :lot ), Mean( :temp ), Output Table( "By lot" ) );\nColumn( f, "Mean(temp)" ) << Set Name( "temp" );\n'
              'j = dt << Join( With( f ), By Matching Columns( :lot = :lot ), Output Table( "Joined" ) );\nj << Oneway( Y( :temp ), X( :tool ) );')
    out = made(script, "temps.jsl")
    assert out.file["tables"]["joined"]["steps"][0]["take"] == ["mean_temp"] and [c["chart"] for c in out.file["charts"].values()] == [{"chart": "compare", "y": "mean_temp", "group": "tool"}]
    assert not (out.left_out or out.open or out.needs)
    clash = made(script.replace('Mean( :temp ), Output Table', 'Mean( :temp ), Statistics Column Name Format( "column" ), Output Table').replace('Column( f, "Mean(temp)" ) << Set Name( "temp" );\n', ''), "temps.jsl")
    assert clash.file["charts"] == {} and any("two joined tables have a column temp" in s for s in clash.left_out)
    clean = made(script.replace(', temp = Numeric', '').replace('Column( dt, "temp" ) << Set Name( "room_temp" );\n', ''), "temps.jsl")
    assert clean.file["tables"]["joined"]["steps"][0]["take"] == ["mean_temp"] and not (clean.left_out or clean.open or clean.needs)


def test_match_formulas_keep_their_kind_in_charts():
    score = OPEN + 'dt << New Column( "score", Formula( Match( :grade, "A", 100, "B", 80, 0 ) ) );\n'
    bar = made(score + 'dt << Graph Builder( Variables( X( :run ), Y( :score ) ), Elements( Bar( X, Y ) ) );', "score.jsl")
    assert [c["chart"] for c in bar.file["charts"].values()] == [{"chart": "bar", "x": "run", "y": "score"}] and not (bar.left_out or bar.open or bar.needs)
    hist = made(score + 'dt << Distribution( Column( :score ) );', "score.jsl")
    assert [c["chart"] for c in hist.file["charts"].values()] == [{"chart": "histogram", "y": "score"}] and not (hist.left_out or hist.open or hist.needs)
    band = OPEN + 'dt << New Column( "band", Formula( Match( :grade, "A", "High", "B", "Mid", "Low" ) ) );\n'
    lying = made(band + 'dt << Graph Builder( Variables( X( :nm ), Y( :band ) ), Elements( Bar( X, Y ) ) ); dt << Distribution( Column( :band ) );', "band.jsl")
    assert [c["chart"] for c in lying.file["charts"].values()] == [{"chart": "bar", "x": "band", "y": "nm"}, {"chart": "bar", "x": "band"}] and not (lying.left_out or lying.open or lying.needs)
    if_text = made(OPEN + 'dt << New Column( "band", Formula( If( :nm > 10, "high", "low" ) ) ); dt << Distribution( Column( :band ) );', "band.jsl")
    assert [c["chart"] for c in if_text.file["charts"].values()] == [{"chart": "bar", "x": "band"}] and not (if_text.left_out or if_text.open or if_text.needs)


def test_limits_go_into_the_file_and_leave_with_their_table():
    lines = 'SendToReport( Dispatch( {}, "Nm x", ScaleBox, {Add Ref Line( 5, "Solid", "Red", "LSL" ), Add Ref Line( 9, "Solid", "Red", "UCL" )} ) ) );'
    chart = 'dt << Graph Builder( Variables( X( :tool ), Y( :Nm x ) ), Elements( Points( X, Y ) ), ' + lines
    out = made(OPEN + chart)
    assert out.file["limits"] == {"lots": {"nm_x": {"low": 5}}} and any("Line 2: The line at 9 called UCL" in s for s in out.left_out)
    out = made(OPEN + chart, kinds={"Nm x": "category"})
    assert "limits" not in (out.file or {}) and any("The limits of nm_x: " in s for s in out.left_out)
    out = made(OPEN + 'dt << New Column( "bad", Formula( :tool * 2 ) );' + chart + 'b = Open( "more.csv" ); b << Distribution( Column( :a ) );', kinds={"tool": "category"})
    assert list(out.file["tables"]) == ["more"] and "limits" not in out.file and any("The limits of nm_x: it needs the table lots" in s for s in out.left_out)


# ---- menus whose choices open scripts of their own ----
CONN = 'Names Default To Here( 1 ); ::conn = "Driver={SQL Server};Server=fab-sql01;Database=fab;UID=fab_reader;PWD=brass-otter-52;"; ::title = "Lots";'
LOTS = 'Names Default To Here( 1 ); dt = Open Database( ::conn, "SELECT tool, nm FROM lots", ::title ); dt << Oneway( Y( :nm ), X( :tool ) );'
BINS = LOTS.replace("lots", "bins")
BOX = 'nw = New Window( "Fab", <<Modal, cb = {}, Button Box( "OK", c = cb << {} ) ); '


def buttons(a: str, b: str, before: str = "", window: str = "nw = ") -> str:
    return f'{before}{window}New Window( "Fab", V List Box( Button Box( "Lots", {a} ), Button Box( "Bins", {b} ) ) );'


def started(menu: str, **scripts: str) -> dict[str, tuple[str, str]]:
    """What each file of the menu is called, and its query."""
    out, said = convert_menu("menu.jsl", {"menu.jsl": menu, "conn.jsl": CONN, "lots.jsl": f'Include( "conn.jsl" ); {LOTS}', "bins.jsl": f'Include( "conn.jsl" ); {BINS}', **{f"{k}.jsl": v for k, v in scripts.items()}})
    assert not said and "otter" not in repr(out)
    files = [m.file for m in out.values() if m.file]
    assert all(f["menu"] == "Fab" and "open" not in f and len(f["charts"]) == 1 and next(iter(f["tables"].values()))["from"]["database"] == "sqlserver/fab-sql01/fab" for f in files)
    return {f["name"]: next(iter(f["tables"].values()))["from"]["sql"][0] for f in files}


BOTH = {"Lots": "SELECT tool, nm FROM lots", "Bins": "SELECT tool, nm FROM bins"}


@pytest.mark.parametrize("menu", [
    buttons('nw << Close Window; Include( "lots.jsl" )', 'Include( "bins.jsl" ); nw << Close Window'),
    buttons('Include( dir || "lots.jsl" )', 'Include( dir || "/bins.jsl" )', "dir = Get Default Directory(); "),
    buttons('Try( Include( "$DOCUMENTS/fab/lots.jsl" ), Caption( "no" ) )', 'Include( Get Path Variable( "DOCUMENTS" ) || "fab/bins.jsl", <<New Context )'),
    buttons('<<Set Function( Function( {this}, Include( "lots.jsl" ) ) )', '<<Set Script( Include( "bins.jsl" ) )', window=""),
    buttons('<<Set Icon( "Lots" ), Include( "lots.jsl" )', 'Show( "bins" ); Include( "bins.jsl" )'),
    buttons('go( "lots" )', 'go( "bins" )', 'go = Function( {f}, Include( "scripts/" || f || ".jsl" ) ); '),
    BOX.format('List Box( {"Lots", "Bins"}, Max Selected( 1 ) )', "Get Selected") + 'If( c[1] == "Lots", Include( "lots.jsl" ), c[1] == "Bins", Include( "bins.jsl" ) );',
    BOX.format('List Box( {"Lots", "Bins"} )', "Get Selected Indices") + 'If( c[1] == 1, Include( "lots.jsl" ) ); If( c[1] == 2, Include( "bins.jsl" ) );',
    BOX.format('Radio Box( {"Lots", "Bins"} )', "Get") + 'If( c == 1, Include( "lots.jsl" ) ); If( c == 2, Include( "bins.jsl" ) );',
    BOX.format('Check Box( {"Lots", "Bins"} )', "Get Selected") + 'If( Contains( c, "Lots" ), Include( "lots.jsl" ) ); If( Contains( c, "Bins" ) > 0, Include( "bins.jsl" ) );',
    'New Window( "Fab", <<Modal, a = Check Box( "Lots" ), b = Check Box( {"Bins"} ), Button Box( "OK", x = a << Get; y = b << Get( 1 ) ) ); If( x, Include( "lots.jsl" ) ); If( y == 1, Include( "bins.jsl" ) );',
])
def test_the_ways_to_start_a_script_from_a_menu(menu):
    assert started(menu) == BOTH


@pytest.mark.parametrize("before", ['Include( "conn.jsl" ); ', CONN + " "])
def test_a_connection_that_the_menu_makes_reaches_the_scripts_it_starts(before):
    assert started(buttons('Include( "lots.jsl" )', 'Include( "bins.jsl" )', before), lots=LOTS, bins=BINS) == BOTH


def test_each_tick_of_a_check_box_can_be_an_analysis_in_the_script_itself():
    out, _ = convert_menu("m.jsl", {"m.jsl": BOX.format('Check Box( {"Lots", "Bins"} )', "Get Selected") + f'{CONN} If( Contains( c, "Lots" ), {LOTS} ); If( Contains( c, "Bins" ), {BINS} );'})
    assert {m.name: list(m.file["tables"].values())[0]["from"]["sql"] for m in out.values() if m.file} == {name: [sql] for name, sql in BOTH.items()}
    assert not [s for m in out.values() for s in m.left_out if "nothing that was read" in s]


def test_a_script_that_a_button_starts_can_be_a_menu_and_one_that_starts_itself_ends():
    inner = buttons('nw << Close Window; Include( "lots.jsl" )', 'Include( "bins.jsl" )')
    for menu in ('nw = New Window( "All", Button Box( "More", nw << Close Window; Include( "more.jsl" ) ) );', 'Include( "more.jsl" );', 'New Window( "All", Button Box( "More", go = 1; Include( "more.jsl" ) ) );'):
        out, said = convert_menu("menu.jsl", {"menu.jsl": menu, "more.jsl": inner, "lots.jsl": f"{CONN} {LOTS}", "bins.jsl": f"{CONN} {BINS}"})
        assert [(m.name, m.menu) for m in out.values() if m.file] == [("Lots", "All" if "go = 1" in menu else "Fab"), ("Bins", "All" if "go = 1" in menu else "Fab")] and not said, menu
    out, _ = convert_menu("a.jsl", {"a.jsl": 'Include( "b.jsl" );', "b.jsl": 'Include( "c.jsl" );', "c.jsl": 'Include( "b.jsl" ); d = Open( "d.csv" ); d << Distribution( Column( :x ) );'})
    assert "What does b.jsl do?" in out["a.jsl"].open[0] and out["a.jsl"].file["charts"]


def test_lines_of_an_included_script_are_told_with_its_name():
    out, _ = convert_menu("a.jsl", {"a.jsl": '\n\nInclude( "b.jsl" );\nsorry( 1 );', "b.jsl": '//!\nd = Open( "d.csv" );\nd << Distribution( Column( :x ) );\nodd( "2" );'})
    assert [s.partition(":")[0] for s in out["a.jsl"].left_out] == ["Line 4 of b.jsl", "Line 4"]


def test_what_an_included_script_sets_is_known_only_where_jmp_shares_it():
    use = 'Include( "b.jsl"{} ); dt = Open Database( "Driver=SQL Server;Server=s;Database=d", q, "T" ); dt << Distribution( Column( :x ) );'
    for option, own, sql in (("", "q", "SELECT x FROM b"), (", <<New Context", "q", "{?}"), (", <<New Context", "::q", "{?}")):
        out, _ = convert_menu("a.jsl", {"a.jsl": 'q = "SELECT x FROM a"; ' + use.format(option), "b.jsl": f'{own} = "SELECT x FROM b";'})
        assert out["a.jsl"].found.tables["t"]["from"]["sql"] == [sql], (option, own)
    out, _ = convert_menu("a.jsl", {"a.jsl": 'q = "SELECT x FROM a"; ' + use.format(", <<Parse Only"), "b.jsl": 'q = "SELECT x FROM b";'})
    assert "What does b.jsl do?" in out["a.jsl"].open[0]


def test_a_button_that_sets_a_variable_keeps_it_from_the_scripts_of_the_others():
    out, _ = convert_menu("m.jsl", {"m.jsl": 'New Window( "Fab", Button Box( "Test", ::t = "bins" ), Button Box( "A", Include( "a.jsl" ) ), Button Box( "B", Include( "b.jsl" ) ) ); ::t = "lots"; ::u = "x";',
                                   "a.jsl": 'dt = Open Database( "Driver=SQL Server;Server=s;Database=d", "SELECT x FROM " || ::t || ::u, "T" );', "b.jsl": "1;"})
    assert out["a.jsl"].found.tables["t"]["from"]["sql"] == ["SELECT x FROM {?}x"]


def test_a_password_that_shows_only_with_both_scripts_stays_out():
    out, _ = convert_menu("a.jsl", {"a.jsl": 'Include( "b.jsl" ); dt = Open Database( "Server=s;Database=d;UID=me;PWD=" || k, "SELECT x FROM t", "T" );', "b.jsl": 'k = "brass-otter-52"; tool = "x";'})
    assert "otter" not in repr(out) and any("What does b.jsl do?" in said for said in out["a.jsl"].open)
    out, _ = convert_menu("m.jsl", {"m.jsl": buttons('Include( "a.jsl" )', 'Include( "b.jsl" )', 'k = "brass-otter-52"; '), "a.jsl": 'dt = Open Database( "Server=s;Database=d;UID=me;PWD=" || k, "SELECT x FROM t WHERE k = \'" || k || "\'", "T" );', "b.jsl": "1;"})
    assert "otter" not in repr(out["a.jsl"])


def test_a_button_that_opens_a_script_and_two_folders_for_an_included_one_are_told():
    out, said = convert_menu("m.jsl", {"m.jsl": buttons('Open( "a.jsl" )', 'Open( "b.jsl" )'), "a.jsl": 'Include( "x/c.jsl" );', "b.jsl": '//!\nInclude( "y/c.jsl" );', "c.jsl": "1;"})
    assert len(said) == 2 and "opens a.jsl, which JMP only shows" in said[0] and "b.jsl includes y/c.jsl" in said[1]
    out, said = convert_menu("m.jsl", {"m.jsl": buttons('Include( "a.jsl" ); z = 1', 'Include( "b.jsl" )', 'Include( "x/c.jsl" ); '), "a.jsl": "1;", "b.jsl": 'Include( "b2.jsl" );', "b2.jsl": 'Include( "c.jsl" );', "c.jsl": "1;"})
    assert said == ["b2.jsl includes c.jsl, and the scripts name another folder for c.jsl too. Both were read as the same script."]


@pytest.mark.parametrize(("a", "b"), [
    ('Include( "b.jsl" );', "WHERE"), ('Include( "b.jsl" );', "WHERE2"), ('j = k; Include( "b.jsl" );', "WHERE3"), ('Include( "b.jsl" ); mk( k );', "mk = Function( {w}, WHERE4 );")])
def test_a_password_of_the_menu_stays_out_of_a_script_that_a_started_one_includes(a, b):
    use = 'dt = Open Database( "Driver=SQL Server;Server=s;Database=d;UID=me;PWD=" || {0}, "SELECT x FROM t WHERE k = \'" || {0} || "\'", "T" ); dt << Distribution( Column( :x ) )'
    for word, name in (("WHERE4", "w"), ("WHERE3", "j"), ("WHERE2", "::k"), ("WHERE", "k")):
        b = b.replace(word, use.format(name))
    for before in ('k = "brass-otter-52"; ', 'Include( "k.jsl" ); '):
        out, _ = convert_menu("m.jsl", {"m.jsl": buttons('Include( "a.jsl" )', 'Include( "c.jsl" )', before), "a.jsl": a, "b.jsl": b, "c.jsl": "1;", "k.jsl": 'k = "brass-otter-52";'})
        assert "otter" not in repr(out)


T = 'dt = Open Database( "Driver=SQL Server;Server=s;Database=d", "SELECT x FROM " || ::t, "T" ); dt << Distribution( Column( :x ) );'


@pytest.mark.parametrize(("menu", "table"), [
    ('::t = "lots"; New Window( "Fab", <<Modal, Button Box( "A", Include( "a.jsl" ) ), Button Box( "B", Include( "b.jsl" ) ) ); ::t = "bins";', "lots"),
    ('::t = "lots"; ' + BOX.format('Radio Box( {"A", "B"} )', "Get") + 'If( c == 1, Include( "a.jsl" ), c == 2, Include( "b.jsl" ) ); ::t = "bins";', "lots"),
    ('setup = Function( {}, ::t = "bins" ); ::t = "lots"; New Window( "Fab", Button Box( "Test", setup() ), Button Box( "A", Include( "a.jsl" ) ), Button Box( "B", Include( "b.jsl" ) ) );', "{?}"),
    ('::t = "lots"; ' + buttons('Include( "a.jsl" )', 'Include( "sets.jsl" )'), "{?}")])
def test_a_started_script_finds_what_the_menu_holds_at_that_moment(menu, table):
    out, _ = convert_menu("m.jsl", {"m.jsl": menu, "a.jsl": T, "b.jsl": "1;", "sets.jsl": '::t = "bins";'})
    assert out["a.jsl"].found.tables["t"]["from"]["sql"] == [f"SELECT x FROM {table}"]


def test_two_ifs_for_one_choice_both_run():
    sheet = lambda name: f'{name} = Open( "{name}.csv" ); {name} << Distribution( Column( :x ) );'
    for box, get, a, b in (('Radio Box( {"Lots", "Bins"} )', "Get", "c == 1", "c == 2"), ('Check Box( {"Lots", "Bins"} )', "Get Selected", 'Contains( c, "Lots" )', 'Contains( c, "Bins" )')):
        menu = BOX.format(box, get) + f'If( {a}, Include( "a.jsl" ) ); If( {b}, Include( "b.jsl" ) ); If( {a}, Include( "more.jsl" ) );'
        out, _ = convert_menu("m.jsl", {"m.jsl": menu, "a.jsl": sheet("a"), "b.jsl": sheet("b"), "more.jsl": sheet("more")})
        assert {m.name: list(m.file["charts"]) and list(m.file["tables"]) for m in out.values() if m.file} == {"Lots": ["a", "more"], "Bins": ["b"]}


def test_a_script_that_starts_itself_again_is_read_once():
    out, _ = convert_menu("m.jsl", {"m.jsl": 'd = Open( "d.csv" ); d << Distribution( Column( :x ) ); New Window( "Again", Button Box( "Refresh", Close( d, No Save ); Include( "M.jsl" ) ) );'})
    assert list(out["m.jsl"].found.tables) == ["d"] and len(out["m.jsl"].found.charts) == 1
    other = 'e = Open( "e.csv" ); New Window( "Again", Button Box( "Refresh", e = 1; Include( "o.jsl" ) ) );'
    out, _ = convert_menu("m.jsl", {"m.jsl": 'Include( "o.jsl" );', "o.jsl": other})
    assert list(out["m.jsl"].found.tables) == ["e"]
    deep, _ = convert_menu("s0.jsl", {f"s{i}.jsl": f'Include( "s{i + 1}.jsl" );' for i in range(300)})
    assert any("What does s2" in said for said in deep["s0.jsl"].open)


def test_a_tick_that_changes_the_table_of_another_is_told():
    menu = ('dt = Open( "d.csv" ); nw = New Window( "Fab", <<Modal, a = Check Box( "Drop" ), b = Check Box( "Plot" ), Button Box( "OK", x = a << Get; y = b << Get ) ); '
            'If( x, dt << Select Where( :nm > 5 ) << Delete Rows ); If( y, dt << Oneway( Y( :nm ), X( :tool ) ) );')
    out, _ = convert_menu("m.jsl", {"m.jsl": menu})
    assert any("Other ticks can change the tables" in said and "Drop" in said for said in out["m.jsl: Plot"].left_out)


def test_odd_buttons_and_ticks():
    for odd in ("Set Script()", "<<Set Function()", "<<Set Script"):
        convert_menu("m.jsl", {"m.jsl": f'New Window( "Fab", Button Box( "A", {odd} ) );'})
    out, _ = convert_menu("m.jsl", {"m.jsl": buttons('Include( "old.jsl" ), <<Set Script( Include( "new.jsl" ) )', 'Include( "b.jsl" )'), "new.jsl": "1;", "b.jsl": "1;"})
    assert list(out) == ["m.jsl", "new.jsl", "b.jsl"]
    menu = BOX.format('Check Box( {"Lots", "Bins"} )', "Get( -1 )") + 'If( c, Include( "a.jsl" ) ); If( c == 1, Include( "b.jsl" ) );'
    assert not convert_menu("m.jsl", {"m.jsl": menu})[0]["m.jsl"].found.menu


# ---- scripts kept in a .jmp file ----
YIELDS = ["Site: Fab", "Yield( Oneway( Y( :nm ), X( :tool ) ) )", 'New Script( "Thin ones", dt = Current Data Table(); dt << Select Where( :nm > 5 ); dt << Delete Rows(); dt << Distribution( Column( :nm ) ) )',
          'Newest( Open Database( "Driver={SQL Server};Server=fab-sql01;Database=fab;UID=me;PWD=[removed]", "SELECT nm, tool FROM lots", "New" ) << Oneway( Y( :nm ), X( :tool ) ) )']


@pytest.mark.parametrize("menu", [
    buttons('dt = Open( "lots.jmp" ); dt << Run Script( "Yield" )', 'Open( "lots.jmp" ) << Run Script( "Thin Ones" )'),
    buttons('dt << Run Script( "Yield" )', 'dt << Run Script( "Thin ones" )', 'dt = Open( "lots.jmp" ); ')])
def test_a_button_runs_a_script_that_the_table_holds(menu):
    out, said = convert_menu("m.jsl", {"m.jsl": menu, "lots.jmp": YIELDS})
    lots, bins = [m.file for m in out.values() if m.file]
    assert not said and (lots["name"], bins["name"]) == ("Lots", "Bins") and lots["tables"] == {"lots": {**lots["tables"]["lots"], "from": {"file": "lots.jmp"}}}
    assert [c["chart"]["chart"] for c in lots["charts"].values()] == ["compare"] and [s["step"] for s in bins["tables"]["lots"]["steps"]] == ["leave_out"]
    assert ["Other buttons" in said for said in lots.get("left_out", [])] == [True] * menu.startswith("dt = ")


def test_a_script_of_a_table_that_loads_from_a_database_or_runs_when_it_is_opened():
    out, _ = convert_menu("m.jsl", {"m.jsl": 'Open( "lots.jmp" ) << Run Script( "Newest" );', "lots.jmp": YIELDS})
    assert out["m.jsl"].file["tables"]["new"]["from"] == {"database": "sqlserver/fab-sql01/fab", "sql": ["SELECT nm, tool FROM lots"]} and out["m.jsl"].found.hidden_in == ["Newest in lots.jmp"]
    out, _ = convert_menu("m.jsl", {"m.jsl": 'Open( "lots.jmp" );', "lots.jmp": ["OnOpen( Oneway( Y( :nm ), X( :tool ) ) )"]})
    assert len(out["m.jsl"].file["charts"]) == 1 and "JMP asks before it runs it" in out["m.jsl"].left_out[0]


@pytest.mark.parametrize("run", ['dt << Run Script( "Gone" )', "dt << Run Script( 2 )", 'x = dt << Summary( Group( :tool ), Mean( :nm ) ); x << Run Script( "Yield" )', 'dt << Run Script( "Site" )'])
def test_a_script_that_is_not_there_makes_the_table_unsure(run):
    out, _ = convert_menu("m.jsl", {"m.jsl": f'dt = Open( "lots.jmp" ); {run}; Current Data Table() << Oneway( Y( :nm ), X( :tool ) );', "lots.jmp": YIELDS})
    assert not out["m.jsl"].found.charts and len(out["m.jsl"].found.unread) == 2


def test_a_table_is_opened_once_and_its_script_on_open_runs_once():
    held = ["OnOpen( Oneway( Y( :nm ), X( :tool ) ) )", "Thin( Current Data Table() << Select Where( :nm > 5 ); Current Data Table() << Delete Rows() )"]
    out, _ = convert_menu("m.jsl", {"m.jsl": 'a = Open( "lots.jmp" ); a << Run Script( "Thin" ); b = Open( "lots.jmp" ); b << Distribution( Column( :nm ) );', "lots.jmp": held})
    tables = out["m.jsl"].found.tables
    assert len(out["m.jsl"].found.charts) == 2 and not [t for t in tables.values() if "file" in t["from"]][1:] and [s["step"] for t in tables.values() for s in t.get("steps", [])] == ["leave_out"]


@pytest.mark.parametrize("held", [["OnOpen( x = 1 )", ""], ["On Open( x = 1 )", "OnOpen( y = 1 )"], ["OnOpen( " + "x = 1; " * 60_000 + ")"]])
def test_a_script_on_open_that_cannot_be_read_for_sure_is_asked_about(held):
    out, _ = convert_menu("m.jsl", {"m.jsl": 'a = Open( "lots.jmp" ); a << Oneway( Y( :nm ), X( :tool ) );', "lots.jmp": held})
    assert not out["m.jsl"].found.charts and "What does the script On Open in lots.jmp do?" in out["m.jsl"].found.open[0]


def test_what_a_held_script_leaves_unsure():
    after = lambda script, **more: convert_menu("m.jsl", {"m.jsl": script, "lots.jmp": YIELDS, **more})[0]["m.jsl"].found
    assert len(after('a = Open( "lots.jmp" ); b = Open( "other.csv" ); a << Run Script( "Yield" ); Distribution( Column( :nm ) );').charts) == 1
    assert not after('a = Open( "lots.jmp" ); a << New Script( "Yield", Distribution( Column( :nm ) ) ); a << Run Script( "Yield" );').charts
    assert not after('a = Open( "lots.jmp" ); a << Run Script( "Yie-ld" );').charts
    assert not after('a = Open( "x/lots.jmp" ); a << Run Script( "Yield" );').charts
