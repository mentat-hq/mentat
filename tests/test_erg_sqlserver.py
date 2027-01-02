"""Rows from a SQL Server (src/mentat/erg/sqlserver.py) with a stand-in for sqldriver.py. The last tests ask a real server with the real driver, where
MENTAT_TEST_SQLSERVER names it, and so does tests/sqlserver_check.py."""
import contextlib
import dataclasses
import datetime
import json
import os
import ssl
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mentat.erg import duck, sqlserver
from mentat.erg.address import Address
from mentat.erg.address import read as address
from mentat.erg.readonly import Answered, ReadError
from mentat.erg.sqltls import NoAnswer, Unknown

REAL = os.environ.get("MENTAT_TEST_SQLSERVER")  # read here, since each test starts without mentat's variables
FACTORY = Address("sqlserver", "sql01", "Factory")
# It says the lines of `plan`, waits where mentat has to say something, and keeps what it was asked
HELPER = '''
import json, os, pathlib, sys, time
here = pathlib.Path(__file__).parent
asked = json.loads(sys.stdin.readline())
asked["proof"] = pathlib.Path(asked["connect"].split("ServerCertificate={")[1].split("}")[0]).read_text()
asked["settings"] = [k for k in os.environ if k.startswith(("MSSQL", "ODBC"))]
(here / "asked").write_text(json.dumps(asked))
for line in json.loads((here / "plan").read_text()):
    if "sleep" in line: time.sleep(line["sleep"])
    elif line["is"] == "done": os.write(int(sys.argv[1]), b"rows")
    "is" in line and print(json.dumps(line), flush=True)
    if line.get("is") == "columns" and not sys.stdin.readline(): break
'''
IN, ONE = {"is": "in", "database": "Factory", "writes": False}, {"is": "columns", "columns": [["a", "int", None, None]]}


@pytest.fixture
def ask(tmp_path, monkeypatch):
    (tmp_path / "helper.py").write_text(HELPER)
    (tmp_path / "out").mkdir()
    monkeypatch.setattr(sqlserver, "_HELPER", tmp_path / "helper.py")
    monkeypatch.setattr(sqlserver, "server", lambda at, accepted: (1433, b"certificate"))
    monkeypatch.setattr(type(sqlserver.DRIVER), "install", lambda self: Path("/the/driver"))
    (tmp_path / "out/lots.parquet").write_text("the rows from before")

    def go(*plan, user="qc", password="S3cret-Pw", at=FACTORY, sql="SELECT * FROM lots", **options):
        (tmp_path / "plan").write_text(json.dumps(plan))
        try:
            return sqlserver.read(at, user, password, sql, tmp_path / "out/lots.parquet", **options)
        finally:
            assert os.listdir(tmp_path / "out") == ["lots.parquet"]
            go.asked = json.loads((tmp_path / "asked").read_text()) if (tmp_path / "asked").exists() else None
    go.file = tmp_path / "out/lots.parquet"
    return go


def test_the_rows_come_and_the_driver_gets_one_certificate(ask, monkeypatch):
    monkeypatch.setenv("ODBCSYSINI", "/elsewhere")
    seen = []
    table = ask(IN | {"writes": True}, ONE, {"is": "rows", "rows": 5}, {"is": "done", "rows": 5, "more": False}, password="a}b;c", sql="SELECT a FROM t WHERE d = @d", inputs={"d": datetime.date(2026, 2, 1)}, say=seen.append)
    assert table == sqlserver.Table(ask.file, {"a": "int"}, 5, "Factory", True) and seen == [5] and ask.file.read_text() == "rows"
    assert ask.file.stat().st_mode & 0o777 == 0o600
    assert "Server=tcp:sql01,1433;Database={Factory};UID={qc};PWD={a}}b;c};Encrypt=yes;ServerCertificate={" in ask.asked["connect"] and "Trust" not in ask.asked["connect"]
    assert ask.asked["proof"].startswith("-----BEGIN CERTIFICATE-----") and ask.asked["settings"] == ["MSSQL_PYTHON_NATIVE_PROVIDER"]
    assert ask.asked["values"] == ["SELECT a FROM t WHERE d = @d", "@d date", "2026-02-01"] and ask.asked["query"] == "EXEC sys.sp_executesql ?, ?, @d = ?"


@pytest.mark.parametrize("columns, words", [([], "no table"), ([("a", "int"), ("", "int")], "Column 2"), ([("a", "int"), ("A", "int")], "called A"), ([("a", "xml")], "a is no number"), ([(None, None, 208, "Invalid object name 'dbo.x'.")], "no table dbo.x in Factory")])
def test_columns_are_checked_before_the_query_runs(ask, columns, words):
    with pytest.raises(ReadError, match=words):
        ask(IN, {"is": "columns", "columns": [[*c, None, None][:4] for c in columns]}, {"is": "done", "rows": 1, "more": False})
    assert ask.file.read_text() == "the rows from before"


@pytest.mark.parametrize("number, said, words", [
    (229, "The SELECT permission was denied on the object 'qc_tests', database 'Factory'.", "qc may not read qc_tests"), (229, "Verweigert.", "sql01 says: Verweigert"), (8134, "Divide by zero.", "sql01 says: Divide by zero"),
    (18486, "Login failed for user 'qc'.", "qc is locked"), (-28, "No space", "no space"), (0, "Something else", "sql01 says: Something else")])
def test_errors_in_words_for_the_person(ask, number, said, words):
    with pytest.raises(ReadError, match=words) as e:
        ask(IN, ONE, {"is": "error", "number": number, "said": f"[Microsoft][SQL Server]{said}"})
    assert type(e.value) in (ReadError, Answered) and "S3cret" not in str(e.value) and e.value.__context__ is None and e.value.__cause__ is None and ask.file.read_text() == "the rows from before"


def test_an_error_while_the_rows_come_has_no_names_of_the_driver_in_it(ask):
    with pytest.raises(ReadError, match=r"says: Error converting \[dbo\]"):
        ask(IN, ONE, {"is": "error", "number": 8114, "said": "Executing parameters: [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Error converting [dbo]"})


def test_a_refused_sign_in_is_an_error_of_its_own(ask):
    with pytest.raises(sqlserver.Refused, match="refuses this user name or password, or qc may not open Factory"):
        ask({"is": "error", "number": 18456, "said": "[Microsoft][SQL Server]Login failed for user 'qc'."})


def test_a_server_without_encryption_is_said_in_words(ask, monkeypatch):
    def server(at, accepted):
        raise ssl.SSLError(0, "it offers none")  # as sqltls.py says it: without the `reason` of Python's own
    monkeypatch.setattr(sqlserver, "server", server)
    with pytest.raises(ReadError, match=r"can't agree on an encrypted connection \(it offers none\)"):
        ask()


@pytest.mark.parametrize("plan, words", [([IN, ONE], "broke off"), ([IN, ONE, {"is": "long"}], "longer than 16 MB"), ([IN, ONE, {"is": "done", "rows": 1, "more": True}], "more than one query")])
def test_no_rows_from_half_an_answer(ask, plan, words):
    with pytest.raises(ReadError, match=words):
        ask(*plan)
    assert ask.file.read_text() == "the rows from before"


def test_a_long_query_can_be_stopped(ask, monkeypatch):
    monkeypatch.setattr(sqlserver, "ANSWERS", 0.1)
    for plan, options, words in (([IN, ONE], {"stopped": lambda: True}, "stopped"), ([IN, ONE], {"timeout": 0.1}, "took over"), ([], {}, "doesn't answer")):
        start = time.monotonic()
        with pytest.raises(ReadError, match=words):
            ask(*plan, {"sleep": 20}, **options)
        assert time.monotonic() - start < 10


@pytest.mark.parametrize("hangs", ["connect", "fetchall"])
def test_the_driver_ends_with_mentat_at_any_moment(tmp_path, hangs):
    (tmp_path / "pyarrow").mkdir()
    for name in ("__init__", "compute", "parquet"):
        (tmp_path / f"pyarrow/{name}.py").touch()
    (tmp_path / "mssql_python.py").write_text(f"""import pathlib, time
SQL_WVARCHAR = 0
def at(name):
    if name == {hangs!r}:
        pathlib.Path(__file__).with_name("there").touch()
        time.sleep(30)
class It:
    def cursor(self): return self
    def setinputsizes(self, _): pass
    def execute(self, *_): return self
    def fetchone(self): return "Factory", 0
    def fetchall(self): at("fetchall")
def connect(*_, **__):
    at("connect")
    return It()
""")
    question = {"driver": str(tmp_path), "connect": "", "who": "", "describe": "", "look": ["", ""], "make": "", "fill": [], "query": "", "values": ["", ""]}
    with open(tmp_path / "rows", "wb") as file, subprocess.Popen([sys.executable, "-I", "-S", sqlserver._HELPER, str(file.fileno())], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, pass_fds=[file.fileno()]) as p:
        try:
            p.stdin.write(json.dumps(question).encode() + b"\n")
            p.stdin.flush()
            end = time.monotonic() + 10
            while not (tmp_path / "there").exists() and time.monotonic() < end:
                time.sleep(0.05)
            assert (tmp_path / "there").exists() and p.poll() is None
            p.stdin.close()
            assert p.wait(5) == 1
        finally:
            p.kill()


def test_what_lies_in_the_way_of_the_file(ask, tmp_path):
    (tmp_path / "other").write_text("mine")
    (tmp_path / "out/.lots.parquet.part").symlink_to(tmp_path / "other")
    ask(IN, ONE, {"is": "done", "rows": 1, "more": False})
    assert (tmp_path / "other").read_text() == "mine" and not ask.file.is_symlink()
    with pytest.raises(ReadError, match="can't be kept"):
        sqlserver.read(FACTORY, "qc", "x", "SELECT a FROM t", tmp_path / "gone" / "x.parquet")


@pytest.mark.parametrize("more", [{"password": "\ud800S3cret-Pw"}, {"password": "S3cret-Pw" * 20}, {"user": "CORP\\svc"}, {"at": Address("snowflake", "a-b", "x")}])
def test_no_connection_for_what_is_not_supported(ask, more):
    with pytest.raises(ReadError) as e:
        ask(**more)
    assert ask.asked is None and "S3cret" not in str(e.value)


def test_a_server_that_isnt_there(ask, monkeypatch):
    def nobody(at, accepted):
        raise NoAnswer("timed out")
    monkeypatch.setattr(sqlserver, "server", nobody)
    with pytest.raises(ReadError, match="doesn't answer. Check the VPN or the address, or give the port"):
        ask(at=Address("sqlserver", "sql01", "Factory", instance="FAB"))


def _rows(file):
    return [list(r.values()) for r in duck.query(f"SELECT COLUMNS(*)::VARCHAR FROM read_parquet({duck.file(file)})", [file])[0]]


@pytest.mark.skipif(not REAL, reason="needs a SQL Server: MENTAT_TEST_SQLSERVER='sqlserver://sa@127.0.0.1/master password'")
def test_a_real_server(tmp_path, duckdb):
    where, password = REAL.split()
    found, to = address(where), tmp_path / "rows.parquet"
    with pytest.raises(Unknown) as e:
        sqlserver.read(found.address, found.user, password, "SELECT 1 a", to)
    mark = e.value.fingerprint
    table = sqlserver.read(found.address, found.user, password, "SELECT 'a'+CHAR(9) t, NULL n, REPLICATE(CAST('y' AS varchar(max)), 9000) m, CAST(0.1 AS real) r, '%s' [100%]", to, certificate=mark)
    assert table.rows == 1 and _rows(to) == [["a\t", None, "y" * 9000, "0.1", "%s"]]
    odd, day, moment = "x'; DROP TABLE lots--%s", datetime.date(2026, 2, 1), datetime.datetime(2026, 2, 1, 9, 5)
    sqlserver.read(found.address, found.user, password, "SELECT @odd a, @wide b, @day c, @moment d, @n e, @x f, @stmt + @params + @P1 g FROM sys.databases WHERE name IN (@names) AND name NOT IN (@others)", to, certificate=mark,
                   inputs={"odd": odd, "wide": "晶😀", "day": day, "moment": moment, "n": 2**40, "x": 5.2, "stmt": "SELECT 99 z", "params": "", "P1": "p", "names": ["master", "tempdb"], "others": ["tempdb"] * 1980})
    assert _rows(to) == [[odd, "晶😀", "2026-02-01", "2026-02-01 09:05:00", str(2**40), "5.2", "SELECT 99 zp"]]
    for sql, secret, words in (("SELECT x FROM dbo.nope", password, "no table dbo.nope"), ("SELECT nope FROM sys.objects", password, "no column nope"), ("SELECT 1 a", "wrong", "refuses this")):
        with pytest.raises(ReadError, match=words):
            sqlserver.read(found.address, found.user, secret, sql, to, certificate=mark)
    with pytest.raises(ReadError, match="stopped"):
        sqlserver.read(found.address, found.user, password, "SELECT COUNT_BIG(*) n FROM sys.all_columns a, sys.all_columns b, sys.all_columns c", to, certificate=mark, timeout=1)


@pytest.mark.skipif(not REAL, reason="needs a SQL Server, see above")
def test_what_a_sign_in_could_change_on_a_real_server(tmp_path, monkeypatch):
    """Rights that aren't a plain right on a table: on a view, on one column, on a procedure, by a role, in a database whose name needs brackets."""
    where, password = REAL.split()
    found, to = address(where), tmp_path / "rows.parquet"
    with pytest.raises(Unknown) as e:
        sqlserver.read(found.address, found.user, password, "SELECT 1 a", to)
    mark = e.value.fingerprint
    sys.path.insert(0, str(sqlserver.DRIVER.install()))
    monkeypatch.setenv("MSSQL_PYTHON_NATIVE_PROVIDER", "mssql-odbc")
    import mssql_python
    conn = mssql_python.connect(f"Server=tcp:{found.address.host},{found.address.port or 1433};Database=master;UID={found.user};PWD={{{password}}};Encrypt=yes;TrustServerCertificate=yes", autocommit=True)
    rights = {"reads": "", "views": "GRANT INSERT ON lots_view TO {}", "column": "GRANT UPDATE ON lots(b) TO {}", "runs": "GRANT EXECUTE ON clean TO {}", "role": "ALTER ROLE db_ddladmin ADD MEMBER {}", "writes": "ALTER ROLE db_datawriter ADD MEMBER {}",
              "synonym": "GRANT INSERT ON lots_synonym TO {}", "acts": "GRANT IMPERSONATE ON USER::mentat_writes TO {}", "owns": "GRANT TAKE OWNERSHIP ON lots TO {}", "creates": "GRANT CREATE VIEW TO {}", "admin": "ALTER ROLE db_accessadmin ADD MEMBER {}"}
    end = ["USE master", "ALTER DATABASE [mentat-test.db] SET SINGLE_USER WITH ROLLBACK IMMEDIATE", "DROP DATABASE [mentat-test.db]", *(f"DROP LOGIN mentat_{who}" for who in rights)]
    try:
        with conn.cursor() as ask:
            for sql in ("CREATE DATABASE [mentat-test.db]", "USE [mentat-test.db]", "CREATE TABLE lots (a int, b int)", "INSERT lots VALUES (1, 2)", "CREATE VIEW lots_view AS SELECT a FROM lots", "CREATE PROCEDURE clean AS DELETE FROM lots", "CREATE SYNONYM lots_synonym FOR lots"):
                ask.execute(sql)
            for who, right in rights.items():
                for sql in ("CREATE LOGIN {} WITH PASSWORD = '" + password + "'", "CREATE USER {} FOR LOGIN {}", "GRANT SELECT ON lots TO {}", right):
                    if sql:
                        ask.execute(sql.replace("{}", f"mentat_{who}"))
        there = dataclasses.replace(found.address, database="mentat-test.db")
        said = {who: sqlserver.read(there, f"mentat_{who}", password, "SELECT a FROM lots", to, certificate=mark).writes for who in rights}
        assert said == {who: who != "reads" for who in rights}
    finally:
        with conn.cursor() as ask:
            for sql in end:
                with contextlib.suppress(Exception):
                    ask.execute(sql)
        conn.close()
