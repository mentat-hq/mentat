"""Only one SELECT passes (src/mentat/erg/readonly.py)."""
import pytest

from mentat.erg.readonly import ReadError, one


@pytest.mark.parametrize("sql", [
    "SELECT * FROM lots", "select 1 a;", "  -- all lots\nSELECT lot FROM lots -- drop table lots", "WITH x AS (SELECT 1 a) SELECT a FROM x", "(SELECT 1 a) UNION ALL (SELECT 2)",
    "SELECT 1 a UNION SELECT 2 EXCEPT SELECT 3", "SELECT [delete], \"into\", 'drop table x; exec y' s FROM [update]", "SELECT a FROM t WHERE b IN (SELECT b FROM u) ORDER BY a",
    "SELECT into_stock, last_update, t.[set] FROM t", "/* a /* nested */ drop */ SELECT 1 a", "SELECT 'it''s; [' q, N'--' r FROM t /* ' */", "SELECT a FROM t INNER MERGE JOIN u ON t.i = u.i", "SELECT @@VERSION v, #t.a FROM #t",
    ";WITH x AS (SELECT 1 a), y AS (SELECT a FROM x) SELECT a FROM y OPTION (MAXDOP 1, USE HINT('FORCE_LEGACY_CARDINALITY_ESTIMATION'))", "SELECT a, 1.5e-3 b, 0xFF c, .5 d, $1 e FROM t ORDER BY a OFFSET 5 ROWS FETCH NEXT 5 ROWS ONLY",
    "SELECT * FROM t PIVOT (MAX(v) FOR s IN ([into], [b])) p CROSS APPLY (SELECT TOP 1 x FROM u) q", "SELECT CASE WHEN a > 1 THEN 2 END b, SUM(x) OVER (PARTITION BY c) s FROM t FOR JSON PATH", "SELECT größe, a--b\r\nFROM t"])
def test_one_select_passes(sql):
    assert one(sql) == sql.strip().strip(";")


@pytest.mark.parametrize("sql", [
    "", "DELETE FROM lots", "SELECT * INTO copy FROM lots", "SELECT 1 a; DROP TABLE lots", "SELECT 1 a DROP TABLE lots", "WITH x AS (SELECT * FROM lots) DELETE FROM x", "EXEC xp_cmdshell 'dir'", "SELECT 1 a exec('drop table x')",
    "SELECT 1 a SELECT 2 b", "SELECT 1 a; SELECT 2 b", "SELECT 'a", "SELECT [a FROM t", "SELECT 1 /* a", "SELECT 1 a */ DROP", "USE master SELECT 1 a", "SELECT * FROM OPENROWSET(BULK '/etc/passwd', SINGLE_CLOB) x", "SELECT 1 a MERGE lots USING x ON 1=1",
    "SELECT '' '' DROP TABLE lots --'", "SELECT 1 a/**/DROP/**/TABLE lots", "SELECT 1 a WAITFOR DELAY '1:00'", "DECLARE @a int SELECT @a", "SELECT/*'*/1 a DROP TABLE lots/*'*/", "SELECT 1 a --\nDROP TABLE lots", "SELECT 1 [a]]] DROP TABLE lots",
    "SELECT 1 a /* x /* y */ ' */ SELECT 2 b --' */", "SELECT 1 a --x\rDROP TABLE lots", "SELECT 1 a WHERE 1=1DECLARE @x int", "SELECT 1 a WHERE 1=1.DECLARE @x int", "SELECT 1 a WHERE 1=0x1UPDATE lots SET a=1", "SELECT 1 a WHERE 1=1eDROP TABLE lots", "SELECT $DROP TABLE lots",
    "SELECT 1 a WHERE 1 = £1DELETE FROM lots WHERE 1 = £1COMMIT", "SELECT 1 a WHERE 1 = €1EXEC xp_cmdshell 'dir'", "SELECT 1 a WHERE 1 = \uffe11DROP TABLE lots", "SELECT 1 a WHERE 1 = é1DELETE FROM lots", "SELECT 1 a WHERE 1 = é1e5DELETE FROM lots", "SELECT 1 a WHERE 1 = é0x1UPDATE lots SET a=1", "SELECT 1 a WHERE 1 = é$DELETE FROM lots", "SELECT 1 a WHERE b = c€1DELETE FROM lots",
    "SELECT 1 a UNION (SELECT 2) SELECT 3 b", "SELECT 'x' a /* open", "SELECT 1 a --\u2028'\nDROP TABLE lots --'", "SELECT 1 a\x00", "SELECT 1 a FROM t\u00a0DROP TABLE lots", "SELECT NEXT VALUE FOR s a", "SELECT 1 a) DROP TABLE lots", "SELECT 1 a USE master", "(SELECT 1 a) SELECT 2 b", "SELECT 1 a ADD SIGNATURE TO p BY CERTIFICATE c", "SELECT 1 a END CONVERSATION @c"])
def test_anything_else_is_refused(sql):
    with pytest.raises(ReadError):
        one(sql)


@pytest.mark.parametrize("sql", [
    "SELECT v.a, w.b FROM (VALUES (1, 2)) v(a, b) JOIN (SELECT 1 a) AS [w]([b]) ON w.b = v.a", "WITH x (a) AS (SELECT 1), [y] ([a]) AS (SELECT 2) SELECT x.a FROM x, y", "SELECT TOP (5) UPPER(a) b FROM db.dbo.lots WITH (NOLOCK)",
    "SELECT CAST(a AS decimal(9, 2)) a, CONVERT(varchar(10), b, 120) b, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c) OVER (PARTITION BY d) m FROM t", "SELECT a FROM t GROUP BY GROUPING SETS ((a), ())",
    "SELECT j.a FROM t CROSS APPLY OPENJSON(t.x) WITH (a nvarchar(50) '$.a') j", "SELECT [dbo].[t].[a], t.größe FROM [db].[dbo].[t] t", "SELECT s.value v FROM t CROSS APPLY STRING_SPLIT(t.x, ',') s", "SELECT 1.5 a, .5 b, a.b c FROM a",
    "SELECT id FROM sales WHERE maß IN (1, 4) AND qualité BETWEEN (1) AND (5)", "SELECT т.цена, т.имя, т.город FROM таблица т WITH (NOLOCK)", "SELECT a FROM t ORDER BY a OFFSET 0 ROWS FETCH NEXT (10) ROWS ONLY", "SELECT PARSENAME(a, 1) b FROM t TABLESAMPLE (10 PERCENT)",
    "SELECT STUFF((SELECT ',' + b FROM t FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)'), 1, 1, '') l"])
def test_functions_that_only_read_and_names_of_tables_pass(sql):
    assert one(sql) == sql


@pytest.mark.parametrize("sql", [
    "SELECT * FROM srv.db.dbo.lots", "SELECT * FROM [srv] . [db]..lots", "SELECT * FROM \"srv\".db.dbo.lots", "SELECT * FROM srv...lots", "SELECT * FROM srv.dbö.dbo.lots", "SELECT * FROM srv./* x */db.dbo.lots",
    "SELECT * FROM sys.fn_trace_gettable('/tmp/a.trc', 1)", "SELECT * FROM fn_get_audit_file('//host/share/*', NULL, NULL)", "SELECT * FROM ::fn_dblog(NULL, NULL)", "SELECT * FROM [sys].[fn_xe_file_target_read_file]('x', NULL, NULL, NULL)",
    "SELECT dbo.cleanup(1) a", "SELECT [dbo].[cleanup](1) a", "SELECT dbo.öabs(1) a", "SELECT \"cleanup\"(1) a", "SELECT TOP (5) cleanup(1) a", "SELECT TOP (5) [cleanup](1) a", "SELECT a, cleanup(nolock) b FROM t", "SELECT col.Write(1) a FROM t",
    "SELECT dbo.cleanup/* x */(1) a", "SELECT PWDCOMPARE('a', b) c FROM t", "SELECT * FROM lots WITH (TABLOCKX)", "SELECT * FROM lots WITH (UPDLOCK, HOLDLOCK)", "SELECT (1 a", "SELECT a FROM t CROSS APPLY cleanup(a)",
    "SELECT dbo.cleanup\u200b(1) a", "SELECT NEXT\u200bVALUE FOR dbo.s a", "SELECT NE\u0349XT VALUE FOR dbo.s a", "SELECT a FROM lots WITH (TAB\u0349LOCKX)", "SELECT dbo.cleanup\u0349(1) a", "SELECT dbo.cleanup\uff12(1) a", "SELECT a FROM srv\uff11.db.dbo.lots",
    "SELECT a FROM lots WITH (SERIALIZABLE)", "SELECT a FROM lots WITH (REPEATABLEREAD)", "SELECT v FROM subtract(1)", "SELECT dbo.value(1) a"])
def test_what_could_do_more_than_read_is_refused(sql):
    """Files of the server, another server, functions of its owner, and locks that stop others."""
    with pytest.raises(ReadError):
        one(sql)


def test_a_currency_in_a_name_or_a_text_passes():
    assert one("SELECT [€], 'preis in £' a FROM [lots €]")
