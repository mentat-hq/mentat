"""JMP scripts, read without JMP (src/mentat/erg/jsl.py, jslbase.py). Every script here is made up."""
import random
import time

import pytest

from mentat.erg.jsl import JslError, Script, key
from mentat.erg.jslread import read

SIGN = 'conn = "DRIVER=SQL Server;SERVER=FAB-SQL01;DATABASE=Fab;UID=qc_reader;PWD=brass-otter-52";\n'
WINDOW = SIGN + '''
New Window( "Thickness",
    V List Box(
        Line Up Box( N Col( 2 ),
            Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ),
            Text Box( "To" ), toBox = Text Edit Box( "2026-12-31" ),
            Text Box( "Tool" ), toolBox = Combo Box( {"All tools", "CVD-1", "CVD-2"} ),
            Text Box( "At least (nm)" ), lowBox = Number Edit Box( 95 )
        ),
        Button Box( "Run",
            from = fromBox << Get Text; to = toBox << Get Text;
            chosen = toolBox << Get Selected; low = lowBox << Get;
            sql = "SELECT run, tool, nm FROM readings WHERE made BETWEEN '" || from || "' AND '" || to || "' AND nm > " || Char( low )
                || If( chosen == "All tools", "", " AND tool = '" || chosen || "'" ) || " ORDER BY run";
            dt = Open Database( conn, sql, "Readings" );
            If( N Rows( dt ) == 0, note << Set Text( "Nothing found" ), note << Set Text( Char( N Rows( dt ) ) || " rows" ) );
        ),
        note = Text Box( "" )
    )
);'''


def sql(script: str) -> str:
    [table] = read(script).tables.values()
    return "\n".join(table["from"]["sql"])


def test_a_window_with_a_query():
    found = read(WINDOW)
    assert found.inputs == [
        {"name": "from", "ask": "From", "type": "date", "start": "2026-10-01"},
        {"name": "to", "ask": "To", "type": "date", "start": "2026-12-31"},
        {"name": "tool", "ask": "Tool", "type": "choice", "start": None, "choices": ["CVD-1", "CVD-2"], "empty": "All tools"},
        {"name": "at_least_nm", "ask": "At least (nm)", "type": "number", "start": 95}]
    assert found.tables["readings"]["from"] == {"database": "sqlserver/fab-sql01/fab", "sql": [
        "SELECT run, tool, nm FROM readings WHERE made BETWEEN {from} AND {to} AND nm > {at_least_nm} AND ({tool} IS NULL OR tool = {tool}) ORDER BY run"]}
    assert found.unread == [] and found.open == [] and found.statements == found.understood == 10


def test_neither_the_password_nor_who_signs_in_comes_out():
    found = read(WINDOW)
    assert found.hidden and "otter" not in repr(found) and found.sign_in == {"readings": {"name": "qc_reader"}}
    found.sign_in.clear()
    assert "qc_reader" not in repr(found)
    assert "qc_reader" not in repr(read(SIGN.replace("conn =", "conn = Fly(") .replace('";', '");')))
    with pytest.raises(JslError, match="password"):
        read('Password("brass')


@pytest.mark.parametrize(("place", "source", "database"), [
    ("DSN=FABDB;UID=me", {"dsn": "FABDB"}, ""),
    ("DSN=Snowflake;SERVER=acme-plant1.snowflakecomputing.com;DATABASE=PLANT", {"dsn": "Snowflake", "server": "acme-plant1.snowflakecomputing.com", "database": "PLANT", "kind": "snowflake"},
     "snowflake/acme-plant1/plant"),
    ("DRIVER={ODBC Driver 18 for SQL Server};SERVER=sql01,1444;DATABASE=Fab", {"server": "sql01,1444", "database": "Fab", "kind": "sqlserver"}, "sqlserver/sql01,1444/fab"),
    ("SERVER=who;DATABASE=knows", {"server": "who", "database": "knows"}, "")])
def test_where_the_database_is(place, source, database):
    found = read(f'dt = Open Database( "{place}", "SELECT a FROM t", "Lots" );')
    assert found.sources == {"lots": source} and found.tables["lots"]["from"]["database"] == database
    assert bool(found.open) == (not database)  # then a person is asked


NEW_QUERY = 'New SQL Query( Version( 130 ), Connection( "ODBC:{}" ), QueryName( "Lots" ), {} )'


@pytest.mark.parametrize("run", [" << Run Foreground", " << Run Foreground()", " << Run", "; dt << Run Background"])
def test_jmps_own_query_window_with_its_sql(run):
    found = read("dt = " + NEW_QUERY.format("DRIVER=SQL Server;SERVER=FAB-SQL01;DATABASE=Fab;UID=me;PWD=brass-otter-52;", 'CustomSQL( "SELECT a FROM t" )') + run + ";")
    assert found.tables["lots"]["from"] == {"database": "sqlserver/fab-sql01/fab", "sql": ["SELECT a FROM t"]} and not found.unread and not found.open
    assert found.sign_in == {"lots": {"name": "me"}} and "otter" not in repr(found)


def test_an_odbc_source_of_jmps_query_window_is_named():
    assert read(NEW_QUERY.format("DSN=Fab;UID=me;", 'CustomSQL( "SELECT a FROM t" )') + ";").sources == {"lots": {"dsn": "Fab"}}


@pytest.mark.parametrize(("asked", "why"), [
    ('Select( Column( "a", "t1" ) ), From( Table( "t", Alias( "t1" ) ) )', "JMP's own parts"), ('CustomSQL( "SELECT a FROM t" ), PostQueryScript( "x" )', "an option")])
def test_a_query_window_that_cant_be_followed_is_listed(asked, why):
    found = read("dt = " + NEW_QUERY.format("DSN=Fab;", asked) + " << Run Foreground;")
    assert not found.tables and why in found.unread[0]["why"]


@pytest.mark.parametrize(("script", "query"), [
    ('q = "SELECT a FROM t WHERE d > \'{}\'"; Substitute Into( q, "{}", Format( Today() - 30*24*3600, "yyyy-mm-dd" ) );', "SELECT a FROM t WHERE d > {since}"),
    ('days = 7; q = Substitute( "SELECT a FROM t WHERE d > \'D\'", "D", Format( Today() - In Days( days ), "yyyy-mm-dd" ) );', "SELECT a FROM t WHERE d > {since}"),
    ('q = "SELECT a"; q ||= " FROM t";', "SELECT a FROM t"),
    ('op = "ETCH"; q = Eval Insert( "SELECT a FROM t WHERE op = \'^op^\'" );', "SELECT a FROM t WHERE op = 'ETCH'"),
    ('q = Concat Items( {"SELECT a", "FROM t"}, " " );', "SELECT a FROM t"),
    ('q = "\n\tSELECT a\n\n\t  FROM t\n";', "SELECT a\n  FROM t"),
    ('q = "readings";', "SELECT * FROM readings")])
def test_how_a_query_is_put_together(script, query):
    assert sql(SIGN + script + 'Open Database( conn, q, "T" );') == query


def test_a_day_counted_from_today_is_asked_with_that_start():
    found = read(SIGN + 'Open Database( conn, "SELECT a FROM t WHERE d > \'" || Format( Today() - In Days( 30 ), "yyyy-mm-dd" ) || "\'", "T" );')
    assert found.inputs == [{"name": "since", "ask": "Since", "type": "date", "start": "today-30d"}]


@pytest.mark.parametrize(("piece", "left", "asks"), [
    ("' AND a = ' || Word( 1, x )".replace("'", '"'), "{?}", "What goes into"),  # not known: no input is called ?, and the question stops a run
    ('" AND lot IN (" || lots || ")"', "{lots}", "several"),
    ('" AND d = {d 5}"', "{d 5}", "of its own")])
def test_what_could_change_a_query_is_asked(piece, left, asks):
    found = read(SIGN + 'New Window( "W", Text Box( "Lots" ), b = Text Edit Box( "L1" ), Button Box( "Run", lots = b << Get Text; '
                 f'Open Database( conn, "SELECT a FROM t WHERE 1 = 1" || {piece}, "T" ) ) );')
    assert left in found.tables["t"]["from"]["sql"][0] and any(asks in q for q in found.open) and found.partly


def test_snowflake_with_the_account_asked():
    said = ('New Window( "W", Text Box( "Account" ), a = Text Edit Box( "" ), Button Box( "Run", who = a << Get Text; Open Database( "DRIVER={SnowflakeDSIIDriver};'
            'SERVER=AB12345.us-east-1.aws.snowflakecomputing.com;UID=" || who || "@plant.example;AUTHENTICATOR=externalbrowser;WAREHOUSE=WH1;DATABASE=PLANT;SCHEMA=RAW;ROLE=READER", '
            '"SELECT a FROM t", "T" ) ) );')
    found = read(said)
    assert found.tables["t"]["from"]["database"] == "snowflake/ab12345.us-east-1.aws/plant" and found.sign_in == {"t": {"asked": "Account"}}
    assert found.sources["t"] == {"kind": "snowflake", "server": "AB12345.us-east-1.aws.snowflakecomputing.com", "database": "PLANT", "warehouse": "WH1", "schema": "RAW",
                                  "role": "READER", "authenticator": "externalbrowser"}
    assert not (found.inputs or found.open or found.left_out or found.unread)
    found = read(said.replace("AB12345.us-east-1.aws.snowflake", '" || who || ".snowflake'))
    assert "server (Account).snowflakecomputing.com" in found.open[0] and found.tables["t"]["from"]["database"] == ""


@pytest.mark.parametrize(("box", "query", "asks"), [
    ("Number Edit Box( 5 )", "SELECT a FROM t /* it's */ WHERE lot LIKE 'A\" || Char( n ) || \"%'", "piece"), ('Text Edit Box( "1001" )', "SELECT a FROM t WHERE lot IN (\" || n || \")", "several"),
    ("Text Edit Box( 5 )", "SELECT a FROM t WHERE b = \" || n || \" AND c = 1", ""), ("Number Edit Box( 5 )", "SELECT a FROM t\" || Char( n ) || \" WHERE b = 1", "piece")])
def test_an_input_that_is_not_one_plain_value_is_asked_about(box, query, asks):
    get = "Get" if "Number" in box else "Get Text"
    found = read(SIGN + f'New Window( "W", b = {box}, Button( "x" ), Button Box( "Run", n = b << {get}; Open Database( conn, "{query}", "T" ) ) );'.replace('\\"', '"').replace('Button( "x" ), ', ""))
    assert not found.unread and [asks in q for q in found.open] == [True] * bool(asks)


def test_an_input_inside_a_longer_text_is_bound_by_itself():
    found = read(SIGN + 'New Window( "W", Text Box( "Lot" ), b = Text Edit Box( "L1" ), Button Box( "Run", n = b << Get Text; '
                 'Open Database( conn, "SELECT a FROM t -- for " || n || "\n WHERE lot LIKE N\'it\'\'s " || n || "%\'", "T" ) ) );')
    assert "\n".join(found.tables["t"]["from"]["sql"]) == "SELECT a FROM t -- for ...\n WHERE lot LIKE CONCAT(N'it''s ', {lot}, N'%')" and not found.open


@pytest.mark.parametrize("col", ["[Rate -- nm/min]", "[Rate /* nm]", "[Tool's ID]", "[Rate ]] -- nm/min]", '"Rate -- nm/min"', '"Tool\'s ""Main"" -- ID"', "`Rate -- nm/min`"])
def test_sql_names_with_comment_marks_or_quotes_do_not_hide_inputs(col):
    escaped = col.replace('"', '\\!"')
    found = read(SIGN + f'New Window( "Etch", Text Box( "Tool" ), toolBox = Text Edit Box( "CVD-1" ), Button Box( "Run", tool = toolBox << Get Text; '
                 f'dt = Open Database( conn, "SELECT lot, {escaped} FROM etch WHERE tool = \'" || tool || "\'", "Etch" ) ) );')
    assert found.tables["etch"]["from"]["sql"] == [f"SELECT lot, {col} FROM etch WHERE tool = {{tool}}"]
    assert [i["name"] for i in found.inputs] == ["tool"] and not found.open and not found.unread


def test_sql_names_and_real_comments_or_literals_stay_apart():
    found = read(SIGN + 'New Window( "Etch", Text Box( "Tool" ), toolBox = Text Edit Box( "CVD-1" ), Button Box( "Run", tool = toolBox << Get Text; '
                 'dt = Open Database( conn, "SELECT [Rate -- nm/min] FROM etch -- [open " || tool || "\nWHERE tag = \'[\' AND tool = \'" || tool || "\'", "Etch" ) ) );')
    assert "\n".join(found.tables["etch"]["from"]["sql"]) == "SELECT [Rate -- nm/min] FROM etch -- [open ...\nWHERE tag = '[' AND tool = {tool}" and not found.open
    asked = read(SIGN + 'New Window( "Etch", Text Box( "Col" ), c = Text Edit Box( "x" ), Button Box( "Run", col = c << Get Text; '
                 'dt = Open Database( conn, "SELECT [" || col || "] FROM etch", "Etch" ) ) );')
    assert asked.tables["etch"]["from"]["sql"] == ["SELECT [{col}] FROM etch"] and any("piece" in q for q in asked.open)


def test_labels_and_boxes_in_two_columns_are_not_mixed_up():
    found = read(SIGN + 'New Window( "W", H List Box( V List Box( Text Box( "From" ), Text Box( "To" ) ), V List Box( startBox = Text Edit Box( "2026-10-01" ), stopBox = Text Edit Box( "2026-12-31" ) ) ),'
                 ' Button Box( "Run", a = startBox << Get Text; b = stopBox << Get Text; Open Database( conn, "SELECT x FROM t WHERE d BETWEEN \'" || a || "\' AND \'" || b || "\'", "T" ) ) );')
    assert [i["ask"] for i in found.inputs] == ["start", "stop"]


def test_scripts_that_run_only_when_something_happens_are_listed():
    found = read(SIGN + 'New Window( "W", <<On Close( Close( dt ) ), Button Box( "Run", <<Set Function( Function( {this}, Open Database( conn, "DELETE FROM t", "T" ) ) ) ) );')
    assert len(found.unread) == 1 and any("isn't a SELECT" in said for said in found.open)


def test_what_comes_after_an_error_is_not_guessed():
    assert read(SIGN + 'Try( q = "SELECT b FROM u"; Throw( "x" ), q = "SELECT c FROM v" ); Open Database( conn, q, "T" );').tables["t"]["from"]["sql"] == ["{?}"]
    assert read(SIGN + 'Try( Fly(); q = "SELECT b FROM u", q = "SELECT c FROM v" ); Open Database( conn, q, "T" );').tables["t"]["from"]["sql"] == ["{?}"]


def test_a_part_that_is_there_only_sometimes_and_holds_or():
    said = WINDOW.replace("chosen || \"'\" )", "chosen || \"' OR 1 = 1\" )")
    assert said != WINDOW and "{?}" in read(said).tables["readings"]["from"]["sql"][0]


@pytest.mark.parametrize("body", [
    'sql = "SELECT run FROM t WHERE nm > 95"; If( chosen == "All tools", "", sql ||= " AND tool = \'" || chosen || "\'" );',
    'sql = "SELECT run FROM t WHERE nm > 95"; If( chosen == "All tools", "", sql = sql || " AND tool = \'" || chosen || "\'" );',
    'sql = "SELECT run FROM t WHERE nm > 95/*w*/"; If( chosen == "All tools", "", Substitute Into( sql, "/*w*/", " AND tool = \'" || chosen || "\'" ) );'])
def test_an_if_that_changes_a_query_is_not_read_as_one_piece(body):
    found = read(SIGN + 'New Window( "W", Text Box( "Tool" ), toolBox = Combo Box( {"All tools", "CVD-1", "CVD-2"} ), '
                 f'Button Box( "Run", chosen = toolBox << Get Selected; {body} dt = Open Database( conn, sql, "T" ) ) );')
    assert found.tables["t"]["from"]["sql"] == ["{?}"] and found.unread and found.open


@pytest.mark.parametrize("body", [
    'sql = "SELECT run FROM t WHERE 1 = 1" || If( chosen == "All tools", "", " AND a = 1" ) || If( chosen == "CVD-1", "", " AND b = 1" );',
    'sql = "SELECT run FROM t WHERE 1 = 1"; sql ||= If( chosen == "All tools", "", " AND a = 1" ); sql ||= If( chosen == "CVD-1", "", " AND b = 1" );'])
def test_two_ifs_on_different_choices_of_one_box_do_not_overwrite_empty(body):
    found = read(SIGN + 'New Window( "W", Text Box( "Tool" ), toolBox = Combo Box( {"All tools", "CVD-1", "CVD-2"} ), '
                 f'Button Box( "Run", chosen = toolBox << Get Selected; {body} dt = Open Database( conn, sql, "T" ) ) );')
    assert "{?}" in found.tables["t"]["from"]["sql"][0] and found.open and found.inputs[0]["empty"] == "All tools"


def test_a_statement_if_on_a_choice_does_not_mark_it_empty():
    for side in ('note << Set Text( chosen )', '" AND a = 1"'):
        found = read(SIGN + 'New Window( "W", Text Box( "Tool" ), toolBox = Combo Box( {"All tools", "CVD-1", "CVD-2"} ), note = Text Box( "" ), '
                     f'Button Box( "Run", chosen = toolBox << Get Selected; If( chosen == "All tools", "", {side} ); '
                     'dt = Open Database( conn, "SELECT run FROM t WHERE tool = \'" || chosen || "\'", "T" ) ) );')
        assert found.unread and "empty" not in found.inputs[0] and found.inputs[0]["start"] == "All tools"


def test_valid_choice_ifs_still_work():
    found = read(SIGN + 'New Window( "W", Text Box( "Tool" ), toolBox = Combo Box( {"All tools", "CVD-1", "CVD-2"} ), Button Box( "Run", chosen = toolBox << Get Selected; '
                 'clause = If( chosen == "All tools", "", " AND tool = \'" || (toolBox << Get Selected) || "\'" ); '
                 'sql = "SELECT run FROM t WHERE 1 = 1" || clause || If( chosen == "All tools", "", " AND active = 1" ); dt = Open Database( conn, sql, "T" ) ) );')
    assert found.tables["t"]["from"]["sql"] == ["SELECT run FROM t WHERE 1 = 1 AND ({tool} IS NULL OR tool = {tool}) AND ({tool} IS NULL OR active = 1)"]
    assert found.inputs == [{"name": "tool", "ask": "Tool", "type": "choice", "start": None, "choices": ["CVD-1", "CVD-2"], "empty": "All tools"}] and not found.unread and not found.open


def test_a_query_that_writes_is_asked_about():
    assert "isn't a SELECT" in read(SIGN + 'Open Database( conn, "EXECUTE make_table", "T" );').open[0]


def test_what_is_not_read_is_listed_and_nothing_is_guessed_from_it():
    found = read(SIGN + 'q = "SELECT a FROM t";\nFor( i = 1, i <= 3, i++,\n  q = q || " ";\n  Show( i );\n);\nOpen Database( conn, q, "T" );\nFly( To The Moon );')
    assert [(u["line"], u["statements"]) for u in found.unread] == [(3, 2), (8, 1)]
    assert found.tables["t"]["from"]["sql"] == ["{?}"] and found.statements == 6


@pytest.mark.parametrize(("define", "use"), [
    ('f = Expr( sql = sql || " WHERE nm > 5" );', 'Eval( Name Expr( f ) );'),
    ('f = {Expr( sql = sql || " WHERE nm > 5" )};', 'Eval( f[1] );'),
    ('f = Function( {}, sql = sql || " WHERE nm > 5" );', 'Apply( f, {1} );'),
    ('f = Function( {}, sql = sql || " WHERE nm > 5"; "a" );', 'y = "b" || f();'),
    ('::f = Function( {}, sql = sql || " WHERE nm > 5" );', '::f();'),
    ('f = Function( {}, {Default Local}, ::sql = sql || " WHERE nm > 5" );', 'f();'),
    ('f = Expr( sql = sql || " WHERE nm > 5" );', 'x = Eval Insert( "^f^" );'),
    ('f = Function( {}, sql = sql || " WHERE nm > 5"; conn );', 'dt = Open Database( f(), sql, "Readings" );')])
def test_a_function_or_expr_that_can_change_a_query_is_not_passed_over(define, use):
    query = 'sql = "SELECT lot, nm FROM readings";\n'
    tail = '' if 'Open Database' in use else '\ndt = Open Database( conn, sql, "Readings" );'
    for script in (SIGN + query + define + "\n" + use + tail, SIGN + define + "\n" + query + use + tail):
        found = read(script)
        assert found.tables["readings"]["from"]["sql"] == ["{?}"] and found.open


@pytest.mark.parametrize("use", [
    'Eval( Parse( "sql = 5" ) );', 'Eval( Parse( "sq" || "l = 5" ) );', 'Eval( Parse( Eval Insert( "sql = ^n^" ) ) );', 'Eval( Parse( "sql = " || Char( n ) ) );', 'y = Eval( Parse( "sql = 5" ) );',
    'If( n > 1, Eval( Parse( "sql = 5" ) ) );', 'Eval( Parse( "Substitute Into( sql, \\!"a\\!", \\!"b\\!" )" ) );', 'f = Function( {}, Eval( Parse( "sql = 5" ) ) ); f();',
    'f = Function( {}, sql = 5 ); Eval( Parse( "f()" ) );', 'Eval( Parse( Eval Insert( "sql = ^a^; ^b^" ) ) );', 't = "sql = 5"; Eval( Parse( t ) );', 'Eval( Substitute( Expr( aa = 5 ), Expr( aa ), Expr( sql ) ) );'])
def test_a_text_that_runs_can_change_a_query(use):
    found = read(SIGN + 'sql = "SELECT lot FROM readings";' + use + 'dt = Open Database( conn, sql, "Readings" );')
    assert found.tables["readings"]["from"]["sql"] == ["{?}"] and found.open


def test_a_text_that_is_kept_and_runs_later():
    for kept in ('f = Parse( "sql = 5" );', 'f = Function( {}, Eval( Parse( "sql = 5" ) ) );'):
        found = read(SIGN + kept + 'sql = "SELECT lot FROM readings"; Eval( f() ); dt = Open Database( conn, sql, "Readings" );')
        assert found.tables["readings"]["from"]["sql"] == ["{?}"] and found.open


@pytest.mark.parametrize(("use", "asks"), [
    ("Eval( Parse( c ) );", 1), ('Eval( Parse( Load Text File( "x.jsl" ) ) );', 1), ('Eval( Parse( Eval Insert( "^c^" ) ) );', 1), ('Eval( Parse( Eval Insert( "^c^ = 5" ) ) );', 1), ('Eval( Parse( "a = 1; " || c ) );', 1),
    ('Eval( Parse( "s" || c || "( 1 )" ) );', 1), ('Eval( Parse( "Eval( Parse( c ) )" ) );', 1), ('Eval( Parse( "f = Function( {}, a = 5 )" ) );', 1), ('Eval( Parse( "a = (" ) );', 1), ("Eval( Parse( c ) + * 5 );", 1),
    ('Eval( Parse( "x = 5" ) );', 0), ('Eval( Parse( Eval Insert( "dt << Distribution( Y( :^c^ ) )" ) ) );', 0), ('Eval( Parse( "dt << Distribution( Y( :" || c || " ) )" ) );', 0), ("Eval( 5 );", 0),
    ('Eval( Parse( Eval Insert( "If( go, ^c^ )" ) ) );', 1), ('Eval( Parse( Eval Insert( "For( i = 1, i <= 3, i++, ^c^ )" ) ) );', 1), ('Eval( Parse( "Try( " || c || " )" ) );', 1), ('Eval( Parse( Eval Insert( "Match( a, 1, ^c^ )" ) ) );', 1),
    ('s = Eval Insert( "dt << Distribution( Y( :^c^ ) )" ); Eval( Parse( s ) );', 0), ('t = "x = 5"; For( i = 1, i < 3, i++, Eval( Parse( t ) ); t = c );', 1), ('t = "x = 5"; f = Function( {}, Eval( Parse( t ) ); 1 ); t = c; y = 1 + f();', 1)])
def test_what_a_text_runs_is_asked_only_where_it_does_not_show(use, asks):
    found = read(SIGN + 'sql = "SELECT lot FROM readings";' + use + 'dt = Open Database( conn, sql, "Readings" );')
    assert [q.startswith("What does the script run here: ") for q in found.open] == [True] * asks and found.tables["readings"]["from"]["sql"] == ["SELECT lot FROM readings"]


def test_a_number_out_of_a_text_is_no_function_of_the_script():
    found = read(SIGN + 'g = Function( {n}, Open Database( conn, "SELECT lot FROM readings WHERE k < " || Char( n ), "Readings" ) ); lim = Num( Parse( "5" ) ); dt = g( lim );')
    assert found.tables["readings"]["from"]["sql"] == ["SELECT lot FROM readings WHERE k < {?}"] and found.open


LONGER = 'sql = sql || " WHERE nm > 5"'


@pytest.mark.parametrize(("define", "use", "longer"), [
    (f"f = Function( {{}}, {LONGER} );", "f();", 1), (f"f = Expr( {LONGER} );", "f;", 1), (f"f = Expr( {LONGER} );", "Eval( f );", 1), (f"f = Function( {{}}, {LONGER} );", "New Window( \"x\", Button Box( \"b\", f() ) );", 0),
    (f"f = Function( {{}}, {LONGER} );", "New Window( \"x\", <<Modal, Button Box( \"b\", f() ) );", 1), (f"g = Function( {{}}, {LONGER} ); f = Function( {{}}, g() );", "f();", 1),
    (f"f = Function( {{}}, {LONGER} ); h = f;", "h();", 1), (f"f = Function( {{}}, {LONGER} ); h = f;", "k = 1;", 0),
    (f"f = Function( {{}}, {{sql}}, {LONGER} );", "f();", 0), ("f = Function( {}, {Default Local}, sql = 5; sql = sql || 1 );", "f();", 0), ("f = Function( {sql}, sql = \"x\" );", "f( 1 );", 0),
    ("f = Function( {a, b}, {c}, c = a || \" WHERE nm > \"; c || b );", "sql = f( sql, \"5\" );", 1), ("f = Function( {a}, Return( a || \" WHERE nm > 5\" ) );", "sql = f( sql );", 1)])
def test_a_function_is_read_where_it_is_called(define, use, longer):
    for script in ('sql = "SELECT lot, nm FROM readings";' + define, define + 'sql = "SELECT lot, nm FROM readings";'):
        found = read(SIGN + script + use + 'dt = Open Database( conn, sql, "Readings" );')
        assert found.tables["readings"]["from"]["sql"] == ["SELECT lot, nm FROM readings" + " WHERE nm > 5" * longer] and not found.unread


@pytest.mark.parametrize("define", [
    f"g = Function( {{}}, {LONGER} ); f = Function( {{}}, {{Default Local}}, sql = \"x\"; Apply( g, {{}} ) );", f"f = Function( {{}}, {LONGER}; f() );", f"f = Function( {{a = 1}}, {LONGER} );",
    "f = Function( {}, {sql}, ::sql = 5 );", "f = Function( {}, {sql}, here:sql = 5 );", f"f = Function( {{}}, If( z, Return( 1 ) ); {LONGER} );", f"f = Function( {{}}, {LONGER}; Return(); x = 1 );",
    f"f = Function( {{}}, {LONGER}; Stop(); x = 1 );", f"g = Function( {{}}, {LONGER} ); f = Function( {{}}, {{sql}}, sql = 1; g() );",
    f"f = Function( {{a}}, {LONGER} );", f"If( z, f = Function( {{}}, {LONGER} ) );", f"f = Function( {{}}, If( z, {LONGER} ) );"])
def test_a_function_that_is_not_followed_makes_what_it_changes_unknown(define):
    found = read(SIGN + 'sql = "SELECT lot FROM r";' + define + 'f(); dt = Open Database( conn, sql, "R" );')
    assert found.unread and any("{?}" in line for line in found.tables["r"]["from"]["sql"])


def test_default_local_that_reads_a_name_first_is_not_sure():
    found = read(SIGN + f'sql = "SELECT lot FROM r"; f = Function( {{}}, {{Default Local}}, {LONGER} ); f(); dt = Open Database( conn, sql, "R" );')
    assert found.unread and found.tables["r"]["from"]["sql"] == ["{?}"]


@pytest.mark.parametrize("given", ['If( z, sql = "x" )', 'sql = "x"', 'sql ||= "x"'])
def test_what_is_given_to_a_function_can_change_something_itself(given):
    found = read(SIGN + f'sql = "SELECT lot FROM r"; go = Function( {{n}}, 1 ); go( {given} ); dt = Open Database( conn, sql, "R" );')
    assert found.unread and found.tables["r"]["from"]["sql"] == ["{?}"]


def test_functions_in_functions_in_ifs_do_not_go_too_deep():
    read("f0 = Function( {}, x = 1 );" + "".join(f"f{i} = Function( {{}}, " + "If( 1 == 1, " * 10 + f"f{i - 1}()" + " )" * 10 + " );" for i in range(1, 20)) + "f19();")


def test_a_test_is_read_once():
    found = read('If( N Rows( dt = Open( "a.csv" ) ) == 0, Stop() ); dt << Distribution( Column( :x ) );')
    assert list(found.tables) == ["a"] and len(found.charts) == 1


def test_two_choices_one_after_the_other():
    said = PICK.replace("HOW", "<<Modal,").replace("BOX", "Radio Box").replace("GET", "Get")
    said += said.replace("c = rb", "d = rc").replace("rb =", "rc =").replace('"Yield", "Trend", "None"', '"Old", "New"') + 'If( c == 1, x = "a", c == 2, x = "b"; Open( "b.csv" ), x = "c" ); If( d == 1, Open( x || "1.csv" ), Open( x || "2.csv" ) );'
    menu = read(said)
    assert [m["name"] for m in menu.menu] == ["Yield", "Trend", "None"]
    inner = read(said, press=menu.menu[0]["press"])
    assert [m["name"] for m in inner.menu] == ["Yield / Old", "Yield / New"] and list(read(said, press=inner.menu[1]["press"]).tables) == ["a2"]


def test_a_menu_whose_buttons_call_the_scripts_own_functions():
    said = (SIGN + 'runA = Expr( dt = Open Database( conn, "SELECT a FROM t", "A" ); dt << Distribution( Column( :a ) ) ); runB = Function( {what}, {dt}, dt = Open Database( conn, "SELECT b FROM " || what, "B" ) );'
            'New Window( "Fab", Button Box( "One", runA ), Button Box( "Two", runB( "u" ) ), Button Box( "Close", w << Close Window ) );')
    menu = read(said)
    assert [b["name"] for b in menu.menu] == ["One", "Two"] and not menu.unread
    one, two = (read(said, press=b["press"]) for b in menu.menu)
    assert list(one.tables) == ["a"] and len(one.charts) == 1 and two.tables["b"]["from"]["sql"] == ["SELECT b FROM u"] and not (one.unread or two.unread or two.left_out)


PICK = 'New Window( "Fab", HOW rb = BOX( {"Yield", "Trend", "None"} ), Button Box( "OK", c = rb << GET ) ); '


@pytest.mark.parametrize(("box", "get", "a", "b"), [("Radio Box", "Get", "1", "2"), ("Combo Box", "Get Selected", '"Yield"', '"Trend"')])
@pytest.mark.parametrize("how", ["If( c == A, a = Open( \"a.csv\" ), c == B, b = Open( \"b.csv\" ) );", "Match( c, A, a = Open( \"a.csv\" ), B, b = Open( \"b.csv\" ) );"])
def test_a_menu_to_pick_from(box, get, a, b, how):
    said = (PICK.replace("HOW", "<<Modal,").replace("BOX", box).replace("GET", get) + how.replace("c == A", f"c == {a}").replace("c == B", f"c == {b}").replace("A,", f"{a},").replace(" B,", f" {b},"))
    menu = read(said)
    assert [m["name"] for m in menu.menu] == ["Yield", "Trend", "None"] and not (menu.tables or menu.unread)
    assert [list(read(said, press=m["press"]).tables) for m in menu.menu] == [["a"], ["b"], []] and not read(said, press=menu.menu[0]["press"]).left_out


@pytest.mark.parametrize("how", ['If( c == "Yield", a = Open( "a.csv" ) );', 'If( c == "Yield", x = 1, c == "Trend", x = 2 );', 'If( c == "Yield", a = Open( "a.csv" ), z == 2, b = Open( "b.csv" ) );'])
def test_a_choice_that_is_no_menu(how):
    found = read(PICK.replace("HOW", "<<Modal,").replace("BOX", "Combo Box").replace("GET", "Get Selected") + how)
    assert not found.menu and len(found.unread) == 1


def test_a_function_whose_grammar_is_not_known_can_still_change_a_query():
    found = read(SIGN + 'add_it = Function( {}, my_sql = my_sql || " WHERE a > 1" ) 5 7; my_sql = "SELECT a FROM t"; add_it(); Open Database( conn, my_sql, "T" );')
    assert found.tables["t"]["from"]["sql"] == ["{?}"] and found.open


@pytest.mark.parametrize(("define", "use"), [("here:f = ", "f()"), ("f = ", "here:f()"), ("::f = ", "here:f()")])
def test_a_function_with_a_scope_before_its_name(define, use):
    found = read(SIGN + f'{define}Function( {{}}, sql = sql || " WHERE nm > 5" ); sql = "SELECT lot FROM r"; {use}; Open Database( conn, sql, "R" );')
    assert found.tables["r"]["from"]["sql"] == ["{?}"] and found.open


@pytest.mark.parametrize("change", ['::sql = "SELECT b FROM u"', 'here:sql ||= " WHERE a > 5"', 'New Namespace( "ns", {f = Function( {}, sql = "x" )} ); ns:f()'])
def test_a_variable_with_a_scope_can_be_the_same_one(change):
    found = read(SIGN + f'sql = "SELECT a FROM t"; {change}; Open Database( conn, sql, "T" );')
    assert found.tables["t"]["from"]["sql"] == ["{?}"] and found.open


def test_a_function_called_often_doesnt_refuse_the_script():
    found = read("log = Function( {m}, " + "n = n + 1;" * 100 + " ); " + 'log( "a" ); k = 1; ' * 200 + SIGN + 'Open Database( conn, "SELECT a FROM t", "T" );')
    assert found.tables["t"]["from"]["sql"] == ["SELECT a FROM t"] and not found.open


def test_a_choice_is_empty_only_where_it_takes_a_part_out_of_a_query():
    ask = SIGN + 'New Window( "W", Text Box( "Grade" ), box = Combo Box( {"A", "B"} ), Button Box( "Run", g = box << Get Selected; '
    label = read(ask + 'label = If( g == "A", "", " (B)" ); Open Database( conn, "SELECT run FROM t WHERE grade = \'" || g || "\'", "T" ) ) );')
    assert label.inputs == [{"name": "grade", "ask": "Grade", "type": "choice", "start": "A", "choices": ["A", "B"]}] and not label.open
    both = read(ask + 'Open Database( conn, "SELECT run FROM t WHERE grade = \'" || g || "\'" || If( g == "A", "", " AND nm > 5" ), "T" ) ) );')
    assert len(both.open) == 1 and "What happens with A" in both.open[0]


def test_a_number_gets_no_text_added():
    found = read(SIGN + 'n = 5; n ||= " x"; Open Database( conn, "SELECT a FROM t WHERE b = " || n, "T" );')
    assert found.unread and found.tables["t"]["from"]["sql"] == ["SELECT a FROM t WHERE b = {?}"]


def test_a_function_that_changes_nothing_of_the_query_leaves_it_alone():
    found = read(SIGN + 'say = Function( {x}, note = x ); sql = "SELECT a FROM t"; say( 1 ); n = say( 2 ); Open Database( conn, sql, "T" );')
    assert found.tables["t"]["from"]["sql"] == ["SELECT a FROM t"] and not found.open


def test_a_failed_statement_leaves_nothing_behind():
    found = read(SIGN + 'x = Fly( Open Database( conn, "SELECT a FROM t", "T" ) ); y = {Open Database( conn, "SELECT a FROM t", "T" ), Fly()};')
    assert found.tables == found.sources == {} and len(found.unread) == 2
    found = read(SIGN + 'x = {dt = Open Database( conn, "SELECT a FROM t WHERE d > \'" || Format( Today(), "yyyy-mm-dd" ) || "\'" ), Fly()};')
    assert found.tables == found.sign_in == {} and found.left_out == found.open == []


def test_a_menu():
    found = read('New Window( "Fab", V List Box( Button Box( "Yield", Include( "C:\\fab\\yield.jsl", <<New Context ) ), Button Box( "Lots", Include( "lots.jsl" ) ) ) );')
    assert found.menu == [{"name": "Yield", "file": "yield.jsl", "path": "C:\\fab\\yield.jsl"}, {"name": "Lots", "file": "lots.jsl"}] and not found.unread


@pytest.mark.parametrize("window", [
    'body = V List Box( Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ), Button Box( "Run", from = fromBox << Get Text; dt = Open Database( conn, "SELECT run, nm FROM readings WHERE made >= \'" || from || "\'", "Readings" ) ) ); New Window( "Thickness", body );',
    'btn = Button Box( "Run", from = fromBox << Get Text; dt = Open Database( conn, "SELECT run, nm FROM readings WHERE made >= \'" || from || "\'", "Readings" ) ); New Window( "Thickness", V List Box( Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ), btn ) );',
    'btn = Button Box( "Run", from = fromBox << Get Text; dt = Open Database( conn, "SELECT run, nm FROM readings WHERE made >= \'" || from || "\'", "Readings" ) ); inner = H List Box( btn ); body = V List Box( Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ), inner ); New Window( "Thickness", body );'])
def test_buttons_in_layout_variables_are_read_when_put_in_a_window(window):
    found = read(SIGN + window)
    assert found.tables["readings"]["from"]["sql"] == ["SELECT run, nm FROM readings WHERE made >= {from}"]
    assert found.inputs == [{"name": "from", "ask": "From", "type": "date", "start": "2026-10-01"}] and not found.unread and not found.open


def test_layout_variable_boxes_menus_and_unshown_buttons():
    menu = read('body = V List Box( Button Box( "Yield", Include( "yield.jsl" ) ) ); New Window( "Fab", body );')
    assert menu.menu == [{"name": "Yield", "file": "yield.jsl"}] and not menu.unread
    modal = read(SIGN + 'body = V List Box( Text Box( "From" ), fromBox = Text Edit Box( "2026-10-01" ) ); w = New Window( "W", <<Modal, body, Button Box( "OK" ) ); '
                 'from = w["fromBox"] << Get Text; dt = Open Database( conn, "SELECT a FROM t WHERE made >= \'" || from || "\'", "T" );')
    assert modal.tables["t"]["from"]["sql"] == ["SELECT a FROM t WHERE made >= {from}"] and not modal.unread
    unshown = read(SIGN + 'body = V List Box( Button Box( "Run", dt = Open Database( conn, "SELECT a FROM t", "T" ) ) );')
    assert unshown.unread and not unshown.tables
    plain = read('ok = Button Box( "OK" ); body = V List Box( Text Box( "Hi" ) ); New Window( "W", body );')
    assert not plain.unread


def test_a_button_of_a_layout_runs_once_and_one_added_later_is_listed():
    run = 'Button Box( "Run", dt = Open Database( conn, "SELECT a FROM t", "T" ) )'
    assert list(read(SIGN + f'body = V List Box( {run} ); New Window( "A", body ); New Window( "B", body );').tables) == ["t"]
    later = read(SIGN + f'body = V List Box( Text Box( "Hi" ) ); b = {run}; body << Append( b ); New Window( "A", body );')
    assert not later.tables and [u["text"][:6] for u in later.unread] == ["body <", "Button"]


def test_a_button_in_two_windows_and_one_whose_name_is_not_known():
    found = read(SIGN + 'body = V List Box( Button Box( "Run", dt = Open Database( conn, "SELECT a FROM t", "T" ) ), Button Box( lbl, Include( "x.jsl" ) ) ); New Window( "A", body ); New Window( "B", body );')
    assert found.menu == [{"name": "Run", "press": (found.menu[0]["press"])}, {"name": "x.jsl", "file": "x.jsl"}] and not found.unread


TWO = """dt = Open( "lots.csv" );
New Window( "Fab", V List Box( Text Box( "Tool" ), box = Text Edit Box( "T1" ),
    Button Box( "Thin", dt << Select Where( :nm < 5 ); dt << Delete Rows; dt << Oneway( Y( :nm ), X( :tool ) ) ),
    Button Box( "All", dt << Oneway( Y( :nm ), X( :lot ) ) ), Button Box( "Close", Close Window() ), Button Box( "Odd", Fly( 1 ) ) ) );"""


def test_buttons_that_each_start_an_analysis_are_a_menu_and_do_not_change_each_other():
    menu = read(TWO)
    assert [b["name"] for b in menu.menu] == ["Thin", "All"] and not menu.charts and [u["text"] for u in menu.unread if "Fly" in u["text"]]
    thin, every = (read(TWO, press=b["press"]) for b in menu.menu)
    assert len(thin.tables["lots"]["steps"]) == 1 and [c["chart"]["group"] for c in thin.charts.values()] == ["tool"]
    assert any(s.endswith("is pressed before it here: Thin") for s in every.left_out) and not any("pressed" in s for s in thin.left_out) and "steps" not in every.tables["lots"] and [c["chart"]["group"] for c in every.charts.values()] == ["lot"] and not (thin.menu or every.menu or every.unread)


def test_a_menu_that_opens_a_menu():
    say = 'New Window( "Fab", Button Box( "Trends", New Window( "Trends", Button Box( "X", a = Open( "x.csv" ) ), Button Box( "Y", a = Open( "y.csv" ) ) ) ), Button Box( "Z", MODAL a = Open( "z.csv" ) ) );'
    for modal in ("", 'New Window( "Sure?", <<Modal, Button Box( "OK" ) );'):
        said = say.replace("MODAL", modal)
        top = read(said)
        inner = read(said, press=top.menu[0]["press"])
        assert [b["name"] for b in top.menu + inner.menu] == ["Trends", "Z", "X", "Y"]
        assert list(read(said, press=inner.menu[1]["press"]).tables) == ["y"] and list(read(said, press=top.menu[1]["press"]).tables) == ["z"]


@pytest.mark.parametrize("second", ["dt << Oneway( Y( :nm ), X( :tool ) )", "Oneway( Y( :nm ), X( :tool ) )"])
def test_buttons_that_build_on_each_other_are_pressed_in_their_order(second):
    found = read(f'New Window( "Fab", Button Box( "Load", dt = Open( "lots.csv" ) ), Button Box( "Draw", {second} ) );')
    assert not found.menu and len(found.charts) == 1 and any(s.endswith("stand in: Load, Draw") for s in found.left_out)
    found = read(f'dt = Open( "ref.csv" ); New Window( "Fab", Button Box( "Load", dt = Open( "lots.csv" ) ), Button Box( "Draw", {second} ) );')
    assert not found.menu and [c["table"] for c in found.charts.values()] == ["lots"]


def test_a_button_that_changes_the_query_of_the_others_is_named():
    said = SIGN + 'sql = "SELECT a FROM t"; New Window( "Fab", Button Box( "Narrow", sql ||= " WHERE a > 5" ), Button Box( "One", Open Database( conn, sql, "T" ) ), Button Box( "Two", Open Database( conn, sql, "U" ) ) );'
    menu = read(said)
    assert [b["name"] for b in menu.menu] == ["One", "Two"]
    for b in menu.menu:
        assert any(s.endswith("before it here: Narrow") for s in read(said, press=b["press"]).left_out)


def test_a_button_that_only_makes_a_table_is_in_the_menu_too():
    menu = read('dt = Open( "a.csv" ); New Window( "Fab", Button Box( "Sum", dt << Summary( Group( :tool ), Mean( :nm ) ) ), Button Box( "Draw", dt << Distribution( Column( :nm ) ) ) );')
    assert [b["name"] for b in menu.menu] == ["Sum", "Draw"]


@pytest.mark.parametrize("how", ["", "<<Modal,"])
def test_two_menus_do_not_multiply(how):
    said = "".join(f'New Window( "{w}", {how} ' + ", ".join(f'Button Box( "{w}{i}", x = Open( "{w}{i}.csv" ) )' for i in range(3)) + " );" for w in "ab")
    menu = read(said)
    assert [b["name"] for b in menu.menu] == ["a0", "a1", "a2", "b0", "b1", "b2"]
    one = read(said, press=menu.menu[1]["press"])
    assert not one.menu and list(one.tables) == ["a1"] and any("nothing is picked here: b0, b1, b2" in s for s in one.left_out)


def test_a_button_is_pressed_after_the_script_unless_its_window_waits():
    said = SIGN + 'sql = "SELECT a FROM t"; b = Button Box( "Narrow", sql ||= " WHERE a > 5" ); New Window( "A", HOW b ); Open Database( conn, sql, "T" );'
    assert read(said.replace("HOW", "")).tables["t"]["from"]["sql"] == ["SELECT a FROM t"]
    assert read(said.replace("HOW", "<<Modal( 0 ),")).tables["t"]["from"]["sql"] == ["SELECT a FROM t"]
    assert read(said.replace("HOW", '<<Type( "Modal Dialog" ),')).tables["t"]["from"]["sql"] == ["SELECT a FROM t WHERE a > 5"]
    assert read(said.replace("HOW", "<<Modal,")).tables["t"]["from"]["sql"] == ["SELECT a FROM t WHERE a > 5"]


def test_a_spacer_in_a_variable_takes_no_label():
    found = read(SIGN + 'sp = Spacer Box(); New Window( "A", Text Box( "Lot" ), sp, tb = Text Edit Box( "x" ), Button Box( "Go", l = tb << Get Text; Open Database( conn, "SELECT a FROM t WHERE lot = \'" || l || "\'", "T" ) ) );')
    assert [i["ask"] for i in found.inputs] == ["Lot"]


def test_which_way_a_test_goes():
    said = 'w = New Window( "W", <<Modal, b = Text Edit Box( "L1" ), Button Box( "OK" ), Button Box( "Cancel" ) ); If( w["Button"] == -1, Stop() ); mode = 2; '
    found = read(SIGN + said + 'Open Database( conn, If( mode == 1, "SELECT a FROM one", "SELECT a FROM two" ), "T" );')
    assert found.tables["t"]["from"]["sql"] == ["SELECT a FROM two"] and not found.unread


@pytest.mark.parametrize(("said", "kinds"), [
    ('a || b || c', ("sign", "||", 3)), ("1 <= :x <= 3", ("sign", "&", 2)), ("a = b = 3", ("sign", "=", 2)), (':Name( "x (nm)" )', ("column", "x (nm)", 0)),
    ('"x (nm)"n', ("name", "x (nm)", 0)), ("dt:a b", ("column", "a b", 1)), ("dt << New Column( 1, )", ("send", "<<", 2)), ("i++", ("sign", "++", 1)), ("f( a; b, c )", ("call", "f", 2)),
    ("-.5", ("sign", "-", 1)), ("7 a", ("unread", "", 0)), ("1.2.3", ("unread", "", 0)), ("1 == 2 == 3", ("unread", "", 0))])
def test_grammar(said, kinds):
    [node] = Script(said).statements
    assert (node.kind, node.said, len(node.parts)) == kinds


def test_order_of_signs():
    [node] = Script("!a & b == c || d + e * f ^ 2 | g").statements

    def shown(n):
        return f"({n.said} {' '.join(map(shown, n.parts))})" if n.parts else n.said
    assert shown(node) == "(| (& (! a) (== b (|| c (+ d (* e (^ f 2)))))) g)"
    assert key("Open  Database") == key("opendatabase")


def test_a_part_without_grammar_spoils_only_itself():
    found = read('a = "x"; b = 01Jan2026 + 1; c = "y";')
    assert len(found.unread) == 1 and found.understood == 2


@pytest.mark.parametrize("bad", ["b = .1.2", "b = . 1.2", "b = . 5", "b = .5.", "b = .5e999", "b = Char( .5e999 - .5e999 )", "b = Char( 1e99 * 1e99 * 1e99 * 1e99 * 0 )"])
def test_bad_leading_dot_numbers_and_overflow_only_spoil_their_statement(bad):
    found = read(SIGN + f'a = "SELECT lot FROM t";\n{bad};\nOpen Database( conn, a, "T" );')
    assert len(found.unread) == 1 and found.tables["t"]["from"]["sql"] == ["SELECT lot FROM t"] and not found.open


def test_valid_leading_dot_numbers_and_missing_still_work():
    assert sql(SIGN + 'Open Database( conn, "SELECT " || Char( .5 + .5 ) || ", " || Char( .5e2 ) || " FROM t", "T" );') == "SELECT 1, 50 FROM t"
    [node] = Script("b = .").statements
    assert node.parts[1].kind == "missing"


@pytest.mark.parametrize("long", ["(" * 5000 + ")" * 5000, "a=" * 5000 + "1", "-" * 5000 + "1", "a||" * 30000 + "a", "f(" * 3000 + ")" * 3000, "a << " * 5000 + "b", "a - " * 5000 + "1", "x = 1;" * 20000,
                                  "If(1 == 1, " * 40 + 'x = "a"' + ")" * 40, "q ||= z;" * 20000, 'Open Database( "DSN=A", "' + "/**/" * 40 + 'DROP", "T" )', 'Open Database( "a", "b" );' * 5000, "New Window( 1, a" + "_" * 3000 + " = Text Edit Box() )",
                                  "x = 1; " + "x = x * 9;" * 3000, 'b = Button Box( "a", f() );' * 20000, 'b0 = Button Box( "a", x = 1 );' + "".join(f"b{i} = V List Box( b{i - 1}, b{i - 1} );" for i in range(1, 40)),
                                  "f = Function( {}, " + "x = 1;" * 5000 + ");" + "f();" * 10000, "f = Function( {}, " + "x = 1;" * 2000 + ") 5;" + "f();" * 2000, "".join(f"f{i} = Function( {{}}, f{i - 1}(); x{i} = 1 );" for i in range(3000)), "s = {1,2}; " + "s = s || s;" * 60, 't = "a";' + "t = t || t;" * 60])
def test_no_script_hangs_or_crashes_it(long):
    began = time.monotonic()
    try:
        read(long)
    except JslError:
        pass
    assert time.monotonic() - began < 10


def test_damaged_scripts_never_crash_it():
    dice, signs = random.Random(7), ['"', "(", ")", ",", ";", "||", "<<", "=", ":", "{", "}", "[", "]", "'", "\\!", "If(", "Today()", " "]
    for _ in range(400):
        at, much = dice.randrange(len(WINDOW)), dice.randrange(30)
        try:
            read(WINDOW[:at] + dice.choice(signs) + WINDOW[at + much:])
        except JslError:
            pass


@pytest.mark.parametrize("define", [
    'f = Function( {}, {Default Local}, If( 1 == 2, sql = "q" ); ' + LONGER + " );",  # set only in a branch that isn't taken
    'f = Function( {}, {Default Local}, Substitute Into( sql, "lot", "x" ); sql = "x" );',
    'g = Function( {}, {Default Local}, ' + LONGER + ' ); f = Function( {}, {sql}, sql = "x"; g() );',
    'g = Function( {}, {sql}, ::sql = "x" ); f = Function( {}, {sql}, sql = "x"; g() );'])
def test_a_name_that_may_be_the_one_outside_makes_the_query_unsure(define):
    found = read(SIGN + 'sql = "SELECT lot FROM r"; ' + define + ' f(); Open Database( conn, sql, "R" );')
    assert found.tables["r"]["from"]["sql"] == ["{?}"] and [u["text"] for u in found.unread] == ["f()"]


def test_what_comes_after_a_choice_that_starts_other_scripts_asks_what_they_do():
    pick = PICK.replace("HOW", "<<Modal,").replace("BOX", "Radio Box").replace("GET", "Get") + 'If( c == 1, Include( "a.jsl" ), c == 2, Include( "b.jsl" ), Include( "a.jsl" ) ); '
    assert not read(pick + "k = 3;").open  # nothing that they can change
    assert [q.split("?")[0] for q in read(pick + 'Open( "t.csv" );').open] == ["What does a.jsl do", "What does b.jsl do"]
    more = read(pick + 'New Window( "More", Button Box( "One", Open( "d.csv" ) ), Button Box( "Two", Open( "e.csv" ) ) );')
    assert len(more.menu) == 3 and any("One, Two" in said for said in more.left_out)


def test_a_function_that_stops_without_rows_is_read_as_if_there_were_some():
    body = ('run = Function( {q}, {Default Local}, dt = Open Database( "DSN=F", q, "T" ); GUARD; dt << Oneway( Y( :nm ), X( :tool ) ); ); run( "SELECT tool, nm FROM lots" );')
    for guard in ("If( N Rows( dt ) == 0, Return() )", 'If( N Row( dt ) == 0, Caption( "none" ); Return( 0 ) )', "If( N Rows( dt ) == 0, Return )"):
        found = read(body.replace("GUARD", guard))
        assert len(found.charts) == 1 and not found.unread, guard
    for other in ("If( N Rows( dt ) == 5, Return() )", "If( N Rows( dt ) != 0, Return() )", "If( N Rows( zz ) == 0, Return() )", "If( N Rows( dt ) == 0, Return(), 1 )", "If( N Rows( dt ) == 0, Return(); dt << Delete Rows )",
                  "If( z == 0, Return() )", "If( N Rows( dt ) == 0, If( z, Return() ); Return() )"):
        found = read(body.replace("GUARD", other))
        assert not found.charts and found.unread, other


TYPED = 'a = New Window( "Lots", <<Modal, Text Box( "Lot IDs" ), b = Text Edit Box( "L1, L2" ), Button Box( "OK" ) ); lots = b << Get Text;\n'
ASK = 'Open Database( "Driver=SQL Server;Server=s;Database=d", "SELECT lot FROM t WHERE lot ' + "{}" + '", "T" );'


@pytest.mark.parametrize("put", ["IN ('\" || Concat Items( Words( lots, \",\" ), \"','\" ) || \"')", "NOT IN ( '\" || Substitute( lots, \",\", \"', '\" ) || \"' ) AND x = 1", "IN (N'\" || Substitute( lots, \",\", \"','\" ) || \"')"])
def test_typed_values_with_commas_become_a_list(put):
    found = read(TYPED + ASK.format(put))
    assert found.inputs == [{"name": "lot_ids", "ask": "Lot IDs", "type": "list", "start": ["L1", "L2"]}] and not found.unread + found.open + found.left_out
    assert "IN ({lot_ids})" in "".join(found.tables["t"]["from"]["sql"]).replace("( ", "(").replace(" )", ")")


@pytest.mark.parametrize("put", [
    "IN (\" || Substitute( lots, \",\", \",\" ) || \")", "= '\" || Substitute( lots, \",\", \"' OR lot = '\" ) || \"'", "IN ('\" || Substitute( lots, \",\", \"','x\" ) || \"')", "= '\" || Substitute( lots, \",\", \"','\" ) || \"'",
    "IN ('A', '\" || Substitute( lots, \",\", \"','\" ) || \"')", "IN ('\" || Munger( lots, 0, \",\", \"','\" ) || \"')", "IN ('\" || Concat Items( Words( lots, \"-\" ), \"','\" ) || \"')"])
def test_a_list_put_together_in_another_way_is_asked_about(put):
    found = read(TYPED + ASK.format(put))
    assert found.open and "{?}" in "".join(found.tables["t"]["from"]["sql"]) and not found.inputs


def test_one_answer_is_never_both_a_value_and_a_list():
    both = ASK.format("= '\" || lots || \"' OR lot IN ('\" || Substitute( lots, \",\", \"','\" ) || \"')")
    assert "as one value and as several" in read(TYPED + both).unread[0]["why"]
    found = read(TYPED + ASK.format("IN ('\" || Substitute( lots, \",\", \"','\" ) || \"')") + 'dt = Current Data Table(); dt << Select Where( :lot == lots );')
    assert len(found.unread) == 1 and found.inputs[0]["type"] == "list"
    spaced = read(TYPED + ASK.format("IN ('\" || Concat Items( Words( lots, \", \" ), \"','\" ) || \"')"))
    assert "A space separates" in spaced.left_out[0]


@pytest.mark.parametrize(("start", "at", "says"), [("L1;L2", ";", "in the script it doesn't"), ("A;B, C", ",", "in another way than the script: A, B, C"), ("A,,B", ",", "in another way than the script: A, B"), (",A", ",", "script: A"), (",", ",", "script: none")])
def test_values_that_mentat_takes_apart_differently_are_named(start, at, says):
    found = read(TYPED.replace("L1, L2", start) + ASK.format(f"IN ('\" || Substitute( lots, \"{at}\", \"','\" ) || \"')"))
    assert found.inputs[0]["type"] == "list" and says in found.left_out[0]


def test_two_queries_take_the_same_list():
    ask = ASK.format("IN ('\" || Substitute( lots, \",\", \"','\" ) || \"')")
    found = read(TYPED + ask + ask.replace('"T"', '"U"'))
    assert all("IN ({lot_ids})" in "".join(found.tables[t]["from"]["sql"]) for t in "tu") and not found.open + found.unread and len(found.inputs) == 1
