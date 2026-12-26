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
    "SELECT 1 a UNION (SELECT 2) SELECT 3 b", "SELECT 'x' a /* open", "SELECT 1 a --\u2028'\nDROP TABLE lots --'", "SELECT 1 a\x00", "SELECT 1 a FROM t\u00a0DROP TABLE lots", "SELECT NEXT VALUE FOR s a", "SELECT 1 a) DROP TABLE lots", "SELECT 1 a USE master", "(SELECT 1 a) SELECT 2 b", "SELECT 1 a ADD SIGNATURE TO p BY CERTIFICATE c", "SELECT 1 a END CONVERSATION @c"])
def test_anything_else_is_refused(sql):
    with pytest.raises(ReadError):
        one(sql)
