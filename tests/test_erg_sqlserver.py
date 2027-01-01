"""Rows from a SQL Server (src/mentat/erg/sqlserver.py). The last test asks a real one, where MENTAT_TEST_SQLSERVER names it."""
import contextlib
import csv
import dataclasses
import datetime
import hashlib
import io
import os
import ssl
import threading
import time
from decimal import Decimal
from types import SimpleNamespace

import pytds
import pytest

from mentat.erg import sqlserver
from mentat.erg.address import Address
from mentat.erg.address import read as address
from mentat.erg.readonly import ReadError
from mentat.erg.sqltls import Unknown

REAL = os.environ.get("MENTAT_TEST_SQLSERVER")  # read here, since each test starts without mentat's variables
FACTORY = Address("sqlserver", "sql01", "Factory")


class Server:
    """Answers like a pytds connection: first who asks, then the columns, then the rows."""
    def __init__(self, columns=(), rows=(), fails=None, slow=0.0, writes=0):
        self.columns, self.rows, self.fails, self.slow, self.writes, self.asked, self.closed, self.cut = list(columns), list(rows), fails, slow, writes, [], False, threading.Event()
        self._tds_socket = SimpleNamespace(sock=SimpleNamespace(shutdown=lambda how: self.cut.set()))

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, sql, params=None):
        self.asked.append(sql)
        if len(self.asked) == 3:
            if self.slow and self.cut.wait(self.slow):
                raise OSError("cut")
            if self.fails:
                raise self.fails

    def fetchone(self):
        return "Factory", self.writes

    def fetchall(self):
        return [c if len(c) == 4 else (*c, None, None) for c in self.columns]

    def fetchmany(self, n):
        out, self.rows = self.rows[:n], self.rows[n:]
        return out

    def nextset(self):
        return None

    def close(self):
        self.closed = True


def _read(monkeypatch, tmp_path, server, **options):
    monkeypatch.setattr(sqlserver, "_connect", lambda *a: server)
    try:
        return sqlserver.read(FACTORY, "qc", "S3cret-Pw", "SELECT * FROM lots", tmp_path / "lots.csv", **options)
    finally:
        assert server.closed and not [f for f in os.listdir(tmp_path) if f != "lots.csv"]


def test_rows_arrive_as_they_are(monkeypatch, tmp_path):
    india = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    row = ("a\tb\n\"c\",d", None, "NULL", 0.10000000149011612, 0.1 + 0.2, Decimal("0.00000001"), True, b"\x01", datetime.datetime(2026, 12, 26, 10, tzinfo=india), datetime.date(2026, 12, 26), 7, "é漢")
    kinds = ["varchar(9)", "int", "varchar(4)", "real", "float", "decimal(9,8)", "bit", "varbinary(1)", "datetimeoffset(7)", "date", "bigint", "nvarchar(2)"]
    seen = []
    table = _read(monkeypatch, tmp_path, Server([(f"c{i}", k) for i, k in enumerate(kinds)], [row] * 5001, writes=1), say=seen.append)
    text = table.file.read_text(encoding="utf-8")
    got = list(csv.reader(io.StringIO(text, newline="")))
    assert ',,"NULL",' in text and got[1] == ["a\tb\n\"c\",d", "", "NULL", "0.1", "0.30000000000000004", "0.00000001", "1", "0x01", "2026-12-26 10:00:00+05:30", "2026-12-26", "7", "é漢"]
    assert len(got) == 5002 and table.rows == 5001 and seen == [5000, 5001] and table.writes and table.columns["c3"] == "real"
    assert os.name == "nt" or table.file.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("columns, words", [([], "no table"), ([("a", "int"), ("", "int")], "Column 2"), ([("a", "int"), ("A", "int")], "called A"), ([("a", "xml")], "a is no number"), ([(None, None, 208, "Invalid object name 'dbo.x'.")], "no table dbo.x in Factory")])
def test_columns_are_checked_before_the_query_runs(monkeypatch, tmp_path, columns, words):
    server = Server(columns)
    with pytest.raises(ReadError, match=words):
        _read(monkeypatch, tmp_path, server)
    assert len(server.asked) == 2


def _error(number, *said):
    e = pytds.OperationalError(" ".join(said), None)
    e.number, e.text = number, said[-1]
    return e


@pytest.mark.parametrize("error, words", [
    (_error(229, "The SELECT permission was denied on the object 'qc_tests', database 'Factory'."), "qc may not read qc_tests"), (_error(229, "Verweigert."), "sql01 says: Verweigert"), (_error(8134, "Divide by zero."), "sql01 says: Divide by zero"),
    (_error(18456, "Login failed for user 'qc'."), "refuses this user name"), (_error(18456, "Cannot open database.", "Login failed for user 'qc'."), "qc can't open Factory"), (OSError("gone"), "broke off"), (OSError(28, "No space"), "no space")])
def test_errors_in_words_for_the_person(monkeypatch, tmp_path, error, words):
    (tmp_path / "lots.csv").write_text("the rows from before")
    with pytest.raises(ReadError, match=words) as e:
        _read(monkeypatch, tmp_path, Server([("a", "int")], fails=error))
    assert "S3cret" not in str(e.value) and e.value.__context__ is None and e.value.__cause__ is None and (tmp_path / "lots.csv").read_text() == "the rows from before"


def test_a_long_query_can_be_stopped(monkeypatch, tmp_path):
    for options, words in (({"stopped": lambda: True}, "stopped"), ({"timeout": 0.1}, "took over")):
        start = time.monotonic()
        with pytest.raises(ReadError, match=words):
            _read(monkeypatch, tmp_path, Server([("a", "int")], slow=20), **options)
        assert time.monotonic() - start < 10


def test_what_lies_in_the_way_of_the_file(monkeypatch, tmp_path):
    (tmp_path / "other").write_text("mine")
    (tmp_path / ".x.csv.part").symlink_to(tmp_path / "other")
    monkeypatch.setattr(sqlserver, "_connect", lambda *a: Server([("a", "int")], [(None,), (1,)]))
    table = sqlserver.read(FACTORY, "qc", "x", "SELECT a FROM t", tmp_path / "x.csv")
    assert (tmp_path / "other").read_text() == "mine" and not table.file.is_symlink() and table.file.read_text() == '"a"\n""\n1\n'
    with pytest.raises(ReadError, match="can't be kept"):
        sqlserver.read(FACTORY, "qc", "x", "SELECT a FROM t", tmp_path / "gone" / "x.csv")


def test_half_a_character_in_a_row_is_not_blamed_on_the_password(monkeypatch, tmp_path):
    monkeypatch.setattr(sqlserver, "_connect", lambda *a: Server([("a", "nvarchar(9)")], [("x",), ("\ud800",)]))
    with pytest.raises(ReadError, match="^A text holds .* Leave its column out"):
        sqlserver.read(FACTORY, "qc", "x", "SELECT a FROM t", tmp_path / "x.csv")


@pytest.mark.parametrize("password", ["\ud800S3cret-Pw", "S3cret-Pw" * 20])
def test_a_password_that_no_server_takes(monkeypatch, tmp_path, password):
    monkeypatch.setattr(sqlserver, "_connect", lambda *a: a[2].encode("utf-16-le"))
    with pytest.raises(ReadError, match="character") as e:
        sqlserver.read(FACTORY, "qc", password, "SELECT 1 a", tmp_path / "x.csv")
    assert e.value.__context__ is None


def test_no_connection_for_what_is_not_supported(monkeypatch, tmp_path):
    monkeypatch.setattr(sqlserver, "_connect", lambda *a: pytest.fail("connected"))
    for where, user in ((FACTORY, "CORP\\svc"), (Address("snowflake", "a-b", "x"), "qc")):
        with pytest.raises(ReadError):
            sqlserver.read(where, user, "x", "SELECT 1 a", tmp_path / "x.csv")


@pytest.mark.skipif(not REAL, reason="needs a SQL Server: MENTAT_TEST_SQLSERVER='sqlserver://sa@127.0.0.1/master password'")
def test_a_real_server(tmp_path):
    where, password = REAL.split()
    found, to = address(where), tmp_path / "rows.csv"
    with pytest.raises(Unknown) as e:
        sqlserver.read(found.address, found.user, password, "SELECT 1 a", to)
    mark = e.value.fingerprint
    table = sqlserver.read(found.address, found.user, password, "SELECT 'a'+CHAR(9) t, NULL n, REPLICATE(CAST('y' AS varchar(max)), 9000) m, CAST(0.1 AS real) r, '%s' [100%]", to, certificate=mark)
    assert table.rows == 1 and list(csv.reader(to.open(newline="")))[1] == ["a\t", "", "y" * 9000, "0.1", "%s"]
    odd, day, moment = "x'; DROP TABLE lots--%s", datetime.date(2026, 2, 1), datetime.datetime(2026, 2, 1, 9, 5)
    sqlserver.read(found.address, found.user, password, "SELECT @odd a, @wide b, @day c, @moment d, @n e, @x f, @stmt + @params + @P1 g FROM sys.databases WHERE name IN (@names) AND name NOT IN (@others)", to, certificate=mark,
                   inputs={"odd": odd, "wide": "晶😀", "day": day, "moment": moment, "n": 2**40, "x": 5.2, "stmt": "SELECT 99 z", "params": "", "P1": "p", "names": ["master", "tempdb"], "others": ["tempdb"] * 1980})
    assert list(csv.reader(to.open(newline="")))[1:] == [[odd, "晶😀", "2026-02-01", "2026-02-01 09:05:00", str(2**40), "5.2", "SELECT 99 zp"]]
    for sql, secret, words in (("SELECT x FROM dbo.nope", password, "no table dbo.nope"), ("SELECT nope FROM sys.objects", password, "no column nope"), ("SELECT 1 a", "wrong", "refuses this")):
        with pytest.raises(ReadError, match=words):
            sqlserver.read(found.address, found.user, secret, sql, to, certificate=mark)
    with pytest.raises(ReadError, match="stopped"):
        sqlserver.read(found.address, found.user, password, "SELECT COUNT_BIG(*) n FROM sys.all_columns a, sys.all_columns b, sys.all_columns c", to, certificate=mark, timeout=1)


@pytest.mark.skipif(not REAL, reason="needs a SQL Server, see above")
def test_what_a_sign_in_could_change_on_a_real_server(tmp_path):
    """Rights that aren't a plain right on a table: on a view, on one column, on a procedure, by a role, in a database whose name needs brackets."""
    where, password = REAL.split()
    found, to = address(where), tmp_path / "rows.csv"
    with pytest.raises(Unknown) as e:
        sqlserver.read(found.address, found.user, password, "SELECT 1 a", to)
    mark = e.value.fingerprint
    conn = sqlserver._connect(found.address, found.user, password, mark)
    conn.autocommit = True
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


def test_what_is_wrong_with_a_certificate_is_said(monkeypatch):
    import pytds
    for code, words in ((62, "another name"), (64, "another name"), (10, "has expired"), (18, "doesn't know")):
        def connect(*_, cafile, code=code, **__):
            if cafile == "known":
                e = ssl.SSLCertVerificationError("no")
                e.verify_code = code
                raise e
            raise Unknown("sql01", b"certificate", False)
        monkeypatch.setattr(pytds, "connect", connect)
        with pytest.raises(Unknown, match=words) as e:
            sqlserver._connect(FACTORY, "qc", "S3cret-Pw", "")
        assert e.value.fingerprint == hashlib.sha256(b"certificate").hexdigest()
