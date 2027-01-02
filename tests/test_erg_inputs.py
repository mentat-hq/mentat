"""A query's inputs go out beside its text, never in it (src/mentat/erg/inputs.py). On real servers: test_erg_sqlserver.py and winsql_check.py."""
import datetime
import json
from xml.etree import ElementTree
from decimal import Decimal

import pytest

from mentat.erg import snowonly
from mentat.erg.inputs import bind
from mentat.erg.readonly import ReadError, one

DAY = datetime.date(2026, 2, 1)


def test_the_text_holds_names_only():
    bad = "x'; DROP TABLE lots--"
    q = bind("SELECT a, '@from' b FROM lots WHERE made >= @From AND tool = @tool /* @gone */ AND lot IN ( @lots )\nAND lot NOT IN (@LOTS) AND pid <> @@SPID", {"from": DAY, "Tool": bad, "lots": ["L1", "晶"]})
    assert q.sql == "SELECT a, '@from' b FROM lots WHERE made >= @from AND tool = @tool /* @gone */ AND lot IN ( @lots#1, @lots#2 )\nAND lot NOT IN (@lots#1, @lots#2) AND pid <> @@SPID"
    assert q.types == "@from date, @tool varchar(8000), @lots#1 nvarchar(4000), @lots#2 nvarchar(4000)" and list(q.values.values()) == ["2026-02-01", bad, "L1", "晶"]
    assert one(q.sql) == q.sql
    assert q.call("%s") == "EXEC sys.sp_executesql %s, %s, @from = %s, @tool = %s, @lots#1 = %s, @lots#2 = %s"
    assert q.call("@p{}").startswith("EXEC sys.sp_executesql @p0, @p1, @from = @p2, @tool = @p3")


def test_a_query_without_inputs_stays_as_it_is():
    q = bind(" SELECT 1 a; ")
    assert (q.sql, q.types, q.values, q.call("%s")) == ("SELECT 1 a", "", {}, "EXEC sys.sp_executesql %s, %s")


@pytest.mark.parametrize("value, kind, text", [
    (7, "int", "7"), (-2**40, "bigint", "-1099511627776"), (Decimal("-5.20"), "decimal(3, 2)", "-5.20"), (0.1, "decimal(1, 1)", "0.1"), (1e-7, "decimal(7, 7)", "0.0000001"), (Decimal("1E+3"), "decimal(4, 0)", "1000"), (0.0, "decimal(1, 1)", "0.0"),
    (datetime.datetime(2026, 2, 1, 9, 5), "datetime2(7)", "2026-02-01T09:05:00"), ("", "varchar(8000)", ""), ("é" * 4000, "nvarchar(4000)", "é" * 4000)])
def test_each_value_has_its_type(value, kind, text):
    q = bind("SELECT @x a", {"x": value})
    assert (q.types, q.values) == (f"@x {kind}", {"@x": text})


@pytest.mark.parametrize("value", [None, True, float("nan"), float("inf"), 1e300, 2**63, "a\ud800", "a" * 4001, "😀" * 2001, b"a", datetime.datetime(2026, 2, 1, tzinfo=datetime.UTC), datetime.datetime(2026, 2, 1, 9, 0, 0, 3000), {"a": 1}])
def test_a_value_that_no_server_takes(value):
    with pytest.raises(ReadError, match="input x "):
        bind("SELECT @x a", {"x": value})


@pytest.mark.parametrize("sql, inputs, words", [
    ("SELECT @a a", {}, "asks for @a"), ("SELECT @a a", {"b": 1}, "asks for @a"), ("SELECT 1 a", {"b": 1}, "doesn't use the input b"), ("SELECT '@b' a", {"b": 1}, "without quotes"),
    ("SELECT 1 a FROM t WHERE b = @b", {"b": ["x"]}, r"Write IN \(@b\)"), ("SELECT 1 a FROM t WHERE b IN (@b, 'y')", {"b": ["x"]}, r"Write IN \(@b\)"),
    ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": []}, "is empty"), ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": [1] * 2091}, "2,091 values"),
    ("SELECT 1 a FROM t WHERE b IN (@b) OR c IN (@c)", {"b": [1] * 1500, "c": [1] * 591}, "2,091 values together"),
    ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": ["x"] * 100_001}, "takes 100,000"), ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": ["x" * 401] * 2001}, "at most 400"),
    ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": ["x" * 300] * 20_000}, "too long together"), ("SELECT 1 a FROM t WHERE b IN (@b)", {"b": ["\x01"] * 2001}, "can't take"),
    ("SELECT 1 a", {"b, @c": 1}, "can't be called"), ("SELECT 1 a", {1: 1}, "can't be called"), ("SELECT 1 a", {"b#1": 1}, "can't be called"), ("SELECT @b a", {"b": 1, "B": 2}, "each name once"),
    ("DELETE lots WHERE a = @a", {"a": 1}, "only reads")])
def test_what_does_not_fit_is_said(sql, inputs, words):
    with pytest.raises(ReadError, match=words):
        bind(sql, inputs)


def test_a_long_list_goes_as_one_text():
    """A temporary table for SQL Server, which DESCRIBE can't know, and for Snowflake the list itself."""
    lots, sql = [f"L{i}" for i in range(2000)] + ['<"é&'], "SELECT 1 a FROM t WHERE b IN (@lots) AND c > @n AND d IN (@lots) AND e IN (@few)"
    q = bind(sql, {"lots": lots, "n": 5, "few": ["x"]})
    assert q.sql == "SELECT 1 a FROM t WHERE b IN (SELECT v FROM #mentat_list1) AND c > @n AND d IN (SELECT v FROM #mentat_list1) AND e IN (@few#1)" and (q.types, q.values) == ("@n int, @few#1 varchar(8000)", {"@n": "5", "@few#1": "x"})
    assert q.look == ("SELECT 1 a FROM t WHERE b IN (@lots#1) AND c > @n AND d IN (@lots#1) AND e IN (@few#1)", "@n int, @few#1 varchar(8000), @lots#1 nvarchar(4000)")
    assert q.make() == "CREATE TABLE #mentat_list1 (v nvarchar(5) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY)" and len(q.fill("?")) == 1 and "#mentat_list1" in q.fill("?")[0]
    [(_, xml)] = q.lists.values()
    assert [v.get("v") for v in ElementTree.fromstring(xml)] == lots
    asked, values = snowonly.bind(sql, {"lots": lots, "n": 5, "few": ["x"]})
    assert asked.count("IN (SELECT VALUE::VARCHAR FROM TABLE(FLATTEN(PARSE_JSON(?))))") == 2 and [k for k, _ in values] == ["varchar", "int", "varchar", "varchar"] and json.loads(values[0][1]) == json.loads(values[2][1]) == lots
    assert list(bind("SELECT 1 a FROM t WHERE b IN (@b) OR c IN (@c)", {"b": ["x"] * 1500, "c": ["x"] * 591}).lists) == ["#mentat_list1", "#mentat_list2"]  # too many together
    assert not bind("SELECT 1 a FROM t WHERE b IN (@b)", {"b": lots[:2000]}).lists
