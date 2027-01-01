"""Which server is behind an ODBC source (src/mentat/erg/odbc.py), and the check of a server (wincheck.py), with a stand-in for Windows'
PowerShell. The real one: tests/winsql_check.py."""
import json
import re
import shlex
from types import SimpleNamespace

import pytest

from mentat import cli
from mentat.erg import odbc, wincheck, winsql
from mentat.erg.address import Address
from mentat.erg.readonly import ReadError

FAB = {"name": "Fab", "type": "User", "platform": "64-bit", "driver": "ODBC Driver 18 for SQL Server", "server": "SQL01\\Prod", "database": "Factory", "trusted_connection": "Yes"}
ME = "CORP\\ana"


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """Windows with these ODBC sources, or with another answer of its PowerShell."""
    def put(*found, out=None, err="", code=0):
        (tmp_path / "exe").write_text(f"""#!/usr/bin/env python3
import sys
out = {out!r}
if out is None:
    out = {json.dumps({"sources": found})!r} if "Get-OdbcDsn" in sys.argv[-1] else {ME!r}
sys.stdout.buffer.write(out.encode())
sys.stderr.write({err!r})
sys.exit({code})
""")
        (tmp_path / "exe").chmod(0o755)
        monkeypatch.setattr(winsql, "_WINDOWS", str(tmp_path / "exe"))
    return put


@pytest.fixture
def server(monkeypatch):
    """A SQL Server that says who came, and what it was asked."""
    asked = []

    def put(account=ME, came=wincheck._CAME, proven=True, database=None):
        def read(where, sql, to, *, unproven=False):
            asked.append((where.name, unproven))
            if not proven and not unproven:
                raise winsql.Unproven("sql01 can't prove that it is sql01.")
            to.write_text(came, encoding="utf-8")
            return winsql.Table(to, {}, 1, where.database if database is None else database, False, account)
        monkeypatch.setattr(winsql, "read", read)
        return asked
    return put


def test_a_source_leads_to_its_server(windows):
    windows({**FAB, "type": "System", "server": "other"}, {**FAB, "platform": "32-bit", "server": "older"}, FAB, {"name": "Lab\x1b[2J", "type": "System", "platform": "64-bit", "driver": "PostgreSQL"})
    assert odbc.look_up(" fab ").address() == Address("sqlserver", "sql01", "Factory", instance="prod")
    assert odbc.look_up("FAB").address("Pilot").database == "Pilot"
    with pytest.raises(ReadError, match='no ODBC source called "Fob". For a server, write SERVER/DATABASE. It has Fab, Lab'):
        odbc.look_up("Fob")


def test_sources_whose_names_differ_only_in_spaces(windows):
    windows({**FAB, "name": "Fab  1", "server": "dev-sql", "database": "Fab  Prod"}, {**FAB, "name": "Fab 1", "type": "System", "server": "prod-sql", "database": "Factory"},
            {**FAB, "name": "Bad\x1b[2J", "driver": "Evil\x1b[2J"})
    assert odbc.look_up("Fab 1").server == "prod-sql" and odbc.look_up(" fab 1 ").address() == Address("sqlserver", "prod-sql", "Factory")
    assert odbc.look_up("Fab  1").address() == Address("sqlserver", "dev-sql", "Fab  Prod")
    with pytest.raises(ReadError, match=r'^"Bad \[2J" uses Evil \[2J') as e:
        odbc.look_up("bad\x1b[2j").address()
    assert "\x1b" not in str(e.value)


@pytest.mark.parametrize("change, words", [
    ({"driver": "PostgreSQL Unicode"}, '"Fab" uses PostgreSQL Unicode, which isn\'t'), ({"driver": "SQL Server Wire Protocol"}, "isn't Microsoft's"),
    ({"trusted_connection": ""}, "another way"), ({"trusted_connection": "1"}, "another way"), ({"authentication": "ActiveDirectoryInteractive"}, "another way"),
    ({"server": ""}, "names no server"), ({"database": ""}, "names no database"), ({"server": "np:\\\\sql01\\pipe"}, "can't be used"),
    ({"server": "sql01};Server={evil"}, "can't be used")])
def test_a_source_that_is_no_use(windows, change, words):
    windows({**FAB, **change})
    with pytest.raises(ReadError, match=words):
        odbc.look_up("Fab").address()


def test_a_list_that_can_not_be_read(windows):
    for out in ("{}", "[]", "?"):
        windows(out=out)
        with pytest.raises(ReadError, match="can't read"):
            odbc.look_up("Fab")


@pytest.mark.parametrize("driver", ["SQL Server", "SQL Server Native Client 11.0", "ODBC Driver 17 for SQL Server"])
def test_microsofts_drivers(driver):
    assert odbc.Source("x", driver, "a", "b", True).address() == Address("sqlserver", "a", "b")


@pytest.mark.parametrize("answer, far, words", [
    ({"out": "LIMITED", "code": 3}, 1, "restricted on this computer"), ({"out": "", "err": "blocked by group policy", "code": 1}, 0, "didn't start.*blocked by"),
    ({"out": "hello"}, 0, "didn't start.*hello")])
def test_the_check_says_how_far_windows_lets_it(windows, answer, far, words):
    windows(**answer)
    got = list(wincheck.check("sql01/Factory", lambda question: pytest.fail("asked")))
    assert [yes for yes, _ in got] == [True] * far + [False] + [None] * (3 - far) and re.search(words, got[far][1])
    assert len(list(wincheck.check("", bool))) == 2


@pytest.mark.parametrize("where, name", [
    ("sql01/Factory", "sql01/factory"), ("SQL01\\Prod/Factory", "sql01\\prod/factory"), ("sqlserver://sql01:1444/Factory", "sql01,1444/factory"),
    ("Server=sql01;Database=Factory;Pwd=x", "sql01/factory"), ("Fab", "sql01\\prod/factory")])
def test_a_server_that_knows_the_person(windows, server, where, name):
    windows(FAB)
    asked, questions = server(proven=False), []
    got = list(wincheck.check(where, lambda question: not questions.append(question)))
    assert [yes for yes, _ in got] == [True] * 4 and asked == [(f"sqlserver/{name}", False), (f"sqlserver/{name}", True)]
    assert f"database Factory{' (from the ODBC source' if where == 'Fab' else ', as ' + ME}" in questions[0] and "can't prove" in questions[1]


@pytest.mark.parametrize("windows_name, database_name, yes", [
    ("AzureAD\\AnaSilva", "CORP\\ana", True), ("LAPTOP\\ana", "SQL01\\Ana", True), ("CORP\\ana", "CORP\\bo", False), ("LAPTOP\\ana", "SQL01\\Guest", False),
    ("CORP\\ana", "ana@corp.example", True), ("AzureAD\\AnaSilva", "", False), ("AzureAD\\AnaSilva", "NT AUTHORITY\\ANONYMOUS LOGON", False)])
def test_a_person_with_two_names(windows, server, windows_name, database_name, yes):
    windows(out=windows_name)
    server(account=database_name)
    got = list(wincheck.check("sql01/Factory", lambda question: True))
    assert got[2][0] is yes and database_name in got[2][1] and windows_name in got[2][1]


def test_a_named_pipe_is_called_one(windows):
    windows(FAB)
    got = list(wincheck.check("Server=np:\\\\.\\pipe\\sql\\query;Database=F", lambda question: pytest.fail("asked")))
    assert got[2] == (False, "This is a named pipe of a SQL Server, which mentat doesn't use. Give the server's name, such as sql01.corp.example.")


@pytest.mark.parametrize("where, inside", [
    ("sql01.corp.example/Factory", False), ("", False), ("SQL01\\FAB/Factory", True), ("sql01/Lab$1", True), ("Fab Demo", True), ("Server=a;Database=\"b\"", True), ("it's", True), ("a`b", True), ("a/b && calc", True)])
def test_the_command_for_wsl_keeps_the_address(monkeypatch, capsys, where, inside):
    """PowerShell, cmd and the shell in WSL each read some signs in their own way, so an address with one is typed in WSL."""
    monkeypatch.setattr(cli, "detect_os", lambda: "windows")
    monkeypatch.setattr(cli, "detect", lambda: SimpleNamespace(os="windows"))
    monkeypatch.setattr(cli, "describe", lambda m: "Windows")
    monkeypatch.setattr(cli.windows, "select_distro", lambda: None)
    monkeypatch.setattr(cli.windows, "distros", lambda: [])
    cli.main(["doctor", "--database", *([where] if where else [])])
    lines = capsys.readouterr().out.strip().split("\n")
    assert lines[-1].startswith("Then run there:") is inside and ("-- ~" in lines[-1]) is not inside
    words = shlex.split(lines[-1].partition("~/.local/bin/mentat ")[2])
    assert words == ["doctor", "--database", *([where] if where else [])]


@pytest.mark.parametrize("where, how, says, answers, words", [
    ("a/b", {}, [False], [False, None], "you didn't say yes"), ("a/b", {"proven": False}, [True, False], [False, None], "can't prove"),
    ("a/b", {"account": "SQL01\\\x1b[2Jguest"}, [True], [False, None], "knows you as SQL01\\ [2Jguest"),
    ("sql01/Factory", {"database": "master"}, [True], [False, None], "answered is master, not Factory"),
    ("a/b", {"came": "x"}, [True], [True, False], "arrived changed"),
    ("snowflake://acme-x/db", {}, [], [False, None], "is no SQL Server"), ("a b/c", {}, [], [False, None], "can't be the name"), ("nope", {}, [], [False, None], "no ODBC source")])
def test_the_check_stops_at_a_no(windows, server, where, how, says, answers, words):
    windows(FAB)
    asked, left = server(**how), list(says)
    got = list(wincheck.check(where, lambda question: left.pop(0)))
    assert [yes for yes, _ in got] == [True] * 2 + answers and words in got[2 + answers.index(False)][1]
    assert not left and len(asked) == (says[:1] == [True])


def test_the_check_accepts_another_case_or_no_database(windows, server, monkeypatch):
    windows()
    server(database="Factory")
    questions = []
    got = list(wincheck.check("sql01/factory", lambda question: not questions.append(question)))
    assert [yes for yes, _ in got] == [True] * 4 and len(questions) == 1 and "database Factory, knows you" in got[2][1]
    monkeypatch.setattr(wincheck, "_address", lambda _: Address("sqlserver", "sql01", ""))
    server(database="master")
    questions.clear()
    got = list(wincheck.check("sql01", lambda question: not questions.append(question)))
    assert [yes for yes, _ in got] == [True] * 4 and len(questions) == 1 and "database master, knows you" in got[2][1]


def test_in_the_terminal(windows, server, monkeypatch, capsys):
    def run(*where):
        return cli.main(["doctor", "--database", *where]), capsys.readouterr().out
    windows()
    server()
    monkeypatch.setattr(cli, "detect_os", lambda: "wsl")
    monkeypatch.delenv("MENTAT_RUNS_THIS", raising=False)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    code, out = run()
    assert code == 0 and out.count("[yes]") == 2 and "'SERVER/DATABASE'" in out
    code, out = run("a/b")
    assert code == 1 and "outside mentat" in out
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda question: "y")
    code, out = run("a/b")
    assert code == 0 and out.count("[yes]") == 4
    monkeypatch.setattr("builtins.input", lambda question: "")
    code, out = run("a/b")
    assert code == 1 and "[no] Windows didn't sign in" in out and "[not tried] A row arrives" in out
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    for where in ((), ("a/b",)):
        code, out = run(*where)
        assert code == 1 and "[no] Run this yourself" in out and "[yes]" not in out


def test_the_helper_can_be_one_argument():
    text = odbc._HELPER.read_text(encoding="ascii")
    assert '"' not in text and "Pwd" not in text and "Password" not in text
