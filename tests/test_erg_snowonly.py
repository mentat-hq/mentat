"""Only one SELECT goes to Snowflake, and its inputs go beside it (src/mentat/erg/snowonly.py)."""
import datetime

import pytest

from mentat.erg.readonly import ReadError
from mentat.erg.snowonly import bind, one


@pytest.mark.parametrize("sql", [
    "SELECT * FROM lots", "select 1 a;", " -- all\nSELECT lot FROM lots -- drop table lots", "WITH x AS (SELECT 1 a), y (b) AS (SELECT a FROM x) SELECT b FROM y", "(SELECT 1 a) UNION ALL (SELECT 2)", "SELECT 'it''s; \\' ->> drop' a, $$ ' ; delete $$ b /* '; drop */ FROM t",
    "SELECT \"delete\", t.\"a\"\"(b\" FROM fab.lots t", "SELECT v:tool.name::string a, v['x'][0]::number(9, 2) b FROM t, LATERAL FLATTEN(input => t.v) f", "SELECT * EXCLUDE (a) RENAME (b AS c) FROM t QUALIFY ROW_NUMBER() OVER (PARTITION BY a ORDER BY b DESC) = 1",
    "SELECT * FROM t PIVOT (AVG(v) FOR p IN ('P1', 'P2')) AS q (a, b, c)", "SELECT column1 a FROM VALUES (1), (2) LIMIT 5", "SELECT v.a FROM (VALUES (1, 2)) v (a, b) WHERE a != (1) AND b IN (SELECT 1)", "SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY y) m, MEDIAN(y) FROM t SAMPLE (10)",
    "SELECT a FROM t AT(TIMESTAMP => '2026-01-01'::timestamp_ntz) ASOF JOIN u MATCH_CONDITION (t.x >= u.x) ON (t.b = u.b)", "SELECT '@home' a, CHAR(10) b, a::varchar(9) c, EXTRACT(year FROM d) y FROM (t JOIN u ON t.a = '@x') WHERE a IN ('b', '@c') AND REGEXP_LIKE(a, '\\\\d+')", "SELECT a FROM (VALUES ('a', '@b')) v (a, b) SAMPLE ROW (10)",
    "SELECT 1.5e-3 a, .5 b, $1 c, 4 / 2 d, -1 e FROM TABLE(GENERATOR(rowcount => 5))", "SELECT COUNT_IF(a > 1) n, CAST(a AS decimal(9, 2)) c, updated_at, last_delete\r\nFROM t GROUP BY ALL"])
def test_one_select_passes(sql):
    assert one(sql)[0] == sql.strip().rstrip(";")


@pytest.mark.parametrize("sql", [
    "", "DELETE FROM lots", "SHOW TABLES", "SELECT 1 a; DROP TABLE lots", "SELECT 1 a ->> DELETE FROM lots", "SELECT 1 a->>DELETE FROM lots", "SHOW TABLES ->> SELECT * FROM $1", "WITH p AS PROCEDURE () RETURNS int LANGUAGE SQL AS $$ DELETE FROM lots $$ CALL p()",
    "WITH x AS (SELECT 1 a) DELETE FROM lots", "SELECT 1 INTO :a", "SELECT * FROM lots FOR UPDATE", "SELECT s.nextval a", "SELECT s.\"NEXTVAL\" a", "SELECT * FROM TABLE(GETNEXTVAL(s))", "CALL p()", "BEGIN SELECT 1; END", "EXECUTE IMMEDIATE 'drop table lots'",
    "SELECT SYSTEM$SEND_EMAIL('a', 'b', 'c', 'd') x", "SELECT system$cancel_all_queries(1) a", "SELECT AI_COMPLETE('m', a) b FROM t", "SELECT SNOWFLAKE.CORTEX.COMPLETE('m', 'x') a", "SELECT my_function(1) a", "SELECT \"my_function\"(1) a", "SELECT db.s.f(1) a", "SELECT db.s.abs(1) a",
    "SELECT m!PREDICT(a) b FROM t", "SELECT m!abs(a) b FROM t", "SELECT * FROM TABLE(my_table_function(1))", "SELECT * FROM t, my_function/* x */(1)", "SELECT IDENTIFIER('f')(1) a", "SELECT TOP (5) cleanup(1) a", "SELECT GET_DDL('table', 'lots') a",
    "SELECT $1 FROM @~/file.csv", "SELECT * FROM t WHERE a = ?", "SELECT 1 a // 2\n", "SELECT 1 a /* /* */ */", "SELECT 1 a /* open", "SELECT 'open", "SELECT 'a\\' b", "SELECT \"open", "SELECT $$ open", "SELECT a$$b", "SELECT (1 a", "SELECT 1) a", "SELECT 1 a --x\rDROP TABLE lots",
    "SELECT * FROM (SELECT 1 a) MATCH_RECOGNIZE (ORDER BY (x) PATTERN (a+) DEFINE a AS SYSTEM$SEND_EMAIL('i', 't') IS NOT NULL)", "SELECT percent(a, b) c", "SELECT first(a) b", "SELECT number(a) b", "SELECT * FROM TABLE(next(1))",
    "SELECT $1 a FROM '@~/people.csv'", "SELECT t.$1 a FROM '@db.s.raw/' (FILE_FORMAT => 'csv') t", "SELECT 1 a FROM u, '@~/x'", "SELECT 1 a FROM u JOIN '@~/x'", "SELECT 1 a FROM ('@~/x')", "SELECT 1 a FROM '\\x40~/x'", "SELECT 1 a FROM $$@~/x$$",
    "SELECT größe FROM t", "SELECT 1\u00a0a", "SELECT 1 a\x00", "SELECT 1drop a", "SELECT 'a\u2028' b"])
def test_anything_else_is_refused(sql):
    with pytest.raises(ReadError):
        one(sql)


def test_inputs_go_beside_the_text_in_the_order_of_their_places():
    bad = "x'); DROP TABLE lots--"
    sql, values = bind("SELECT '@tool' a, v:x b FROM lots WHERE made >= @From AND tool = @tool /* @gone */ AND lot IN (@lots) AND made < DATEADD(day, @n, @from) AND y > @y", {"from": datetime.date(2026, 2, 1), "tool": bad, "lots": ["L1", "晶"], "n": 7, "y": 1e-7})
    assert sql == "SELECT '@tool' a, v:x b FROM lots WHERE made >= ? AND tool = ? /* @gone */ AND lot IN (?, ?) AND made < DATEADD(day, ?, ?) AND y > ?"
    assert values == [("date", "2026-02-01"), ("varchar", bad), ("varchar", "L1"), ("nvarchar", "晶"), ("int", "7"), ("date", "2026-02-01"), ("decimal", "0.0000001")]


@pytest.mark.parametrize("sql, inputs, words", [
    ("SELECT @a a", {}, "asks for @a"), ("SELECT $1 a FROM @stage/file.csv", {}, "asks for @stage"), ("SELECT 1 a", {"b": 1}, "doesn't use the input b"), ("SELECT 1 a FROM t WHERE b = @b", {"b": ["x"]}, r"Write IN \(@b\)"), ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": []}, "is empty"),
    ("SELECT @b a", {"b": None}, "no text, number or date"), ("SELECT :1 a, ? b", {}, "stands for an input")])
def test_what_does_not_fit_is_said(sql, inputs, words):
    with pytest.raises(ReadError, match=words):
        bind(sql, inputs)
