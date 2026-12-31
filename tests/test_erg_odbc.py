"""Windows' ODBC sources (src/mentat/erg/odbc.py), with a stand-in for Windows' PowerShell. The real one: tests/winsql_check.py."""
import json
import re

import pytest

from mentat import cli
from mentat.erg import odbc, winsql
from mentat.erg.address import Address
from mentat.erg.readonly import ReadError

DRIVER = "ODBC Driver 18 for SQL Server"
FAB = {"name": "Fab", "type": "User", "platform": "64-bit", "driver": DRIVER, "server": "SQL01\\Prod", "database": "Factory", "trusted_connection": "Yes"}
ME = "CORP\\ana"


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """Windows with these ODBC sources, or with another answer of its PowerShell."""
    def put(*found, out=None, err="", code=0):
        out = json.dumps({"account": ME, "sources": found}) if out is None else out
        (tmp_path / "exe").write_text(f"#!/usr/bin/env python3\nimport sys\nsys.stdout.buffer.write({out!r}.encode())\nsys.stderr.write({err!r})\nsys.exit({code})\n")
        (tmp_path / "exe").chmod(0o755)
        monkeypatch.setattr(winsql, "_WINDOWS", str(tmp_path / "exe"))
    return put


@pytest.fixture
def server(monkeypatch):
    """A SQL Server that says who came, and what it was asked."""
    asked = []

    def put(account=ME, came=odbc._CAME, proven=True):
        def read(where, sql, to, *, unproven=False):
            asked.append((where.name, unproven))
            if not proven and not unproven:
                raise winsql.Unproven("sql01 can't prove that it is sql01.")
            to.write_text(came, encoding="utf-8")
            return winsql.Table(to, {}, 1, where.database, False, account)
        monkeypatch.setattr(winsql, "read", read)
        return asked
    return put


def test_a_source_leads_to_its_server(windows):
    system = {**FAB, "type": "System", "server": "other"}
    windows(system, {**FAB, "platform": "32-bit", "server": "older"}, FAB, {"name": "Lab\x1b[2J", "type": "System", "platform": "64-bit", "driver": "PostgreSQL"})
    account, known = odbc.sources()
    assert account == ME and [s.name for s in known] == ["Fab", "Lab [2J"]
    assert odbc.find(" fab ", known).address() == Address("sqlserver", "sql01", "Factory", instance="prod")
    assert odbc.find("FAB", known).address("Pilot").database == "Pilot"
    with pytest.raises(ReadError, match='no ODBC source called "Fob". It has Fab, Lab'):
        odbc.find("Fob", known)


@pytest.mark.parametrize("change, words", [
    ({"driver": "PostgreSQL Unicode"}, '"Fab" uses PostgreSQL Unicode, which isn\'t'), ({"driver": "SQL Server Wire Protocol"}, "isn't Microsoft's"),
    ({"trusted_connection": ""}, "another way"), ({"trusted_connection": "1"}, "another way"), ({"trusted_connection": "No"}, "another way"), ({"authentication": "ActiveDirectoryInteractive"}, "another way"),
    ({"server": ""}, "names no server"), ({"database": ""}, "names no database"), ({"server": "np:\\\\sql01\\pipe"}, '"Fab" can\'t be used'),
    ({"server": "sql01};Server={evil"}, '"Fab" can\'t be used')])
def test_a_source_that_is_no_use(windows, change, words):
    windows({**FAB, **change})
    with pytest.raises(ReadError, match=words):
        odbc.find("Fab", odbc.sources()[1]).address()


@pytest.mark.parametrize("driver", ["SQL Server", "SQL Server Native Client 11.0", "ODBC Driver 17 for SQL Server"])
def test_microsofts_drivers(driver):
    assert odbc.Source("x", driver, "a", "b", True).address() == Address("sqlserver", "a", "b")


@pytest.mark.parametrize("answer, far, words", [
    ({"out": "LIMITED", "code": 3}, 1, "restricted on this computer"), ({"out": "", "err": "blocked by group policy", "code": 1}, 0, "didn't start.*blocked by"),
    ({"out": "", "err": "Access denied", "code": 2}, 2, "didn't list its ODBC sources: Access denied"), ({"out": "hello"}, 0, "didn't start.*hello"), ({"out": "{}"}, 2, "can't read")])
def test_the_check_says_how_far_windows_lets_it(windows, answer, far, words):
    windows(**answer)
    got = list(odbc.check("Fab", lambda question: pytest.fail("asked")))
    assert [yes for yes, _ in got] == [True] * far + [False] + [None] * (4 - far) and re.search(words, got[far][1])
    assert [text for _, text in got[far + 1:]] == list(odbc._STEPS[far + 1:])
    assert len(list(odbc.check("", bool))) == 3


def test_the_five_answers(windows, server):
    windows(FAB, {**FAB, "name": "Bare", "database": ""})
    asked, questions = server(proven=False), []
    got = list(odbc.check("Fab", lambda question: not questions.append(question)))
    assert [yes for yes, _ in got] == [True] * 5 and asked == [("sqlserver/sql01\\prod/factory", False), ("sqlserver/sql01\\prod/factory", True)]
    assert f"sign in to sql01\\prod as {ME}" in questions[0] and "can't prove" in questions[1]
    server()
    assert all(yes for yes, _ in odbc.check("Bare", lambda question: True)) and asked[-1] == ("sqlserver/sql01\\prod/master", False)


@pytest.mark.parametrize("how, says, answers, words", [
    ({}, [False], [False, None], "you didn't say yes"), ({"proven": False}, [True, False], [False, None], "can't prove"),
    ({"account": "SQL01\\guest"}, [True], [False, None], "knows you as SQL01"), ({"came": "x"}, [True], [True, False], "arrived changed")])
def test_the_check_stops_at_a_no(windows, server, how, says, answers, words):
    windows(FAB)
    asked, left = server(**how), list(says)
    got = list(odbc.check("Fab", lambda question: left.pop(0)))
    assert [yes for yes, _ in got] == [True] * 3 + answers and words in got[2 + len([a for a in answers if a is not None])][1]
    assert not left and len(asked) == says[0]


def test_in_the_terminal(windows, server, monkeypatch, capsys):
    windows(FAB)
    server()
    monkeypatch.setattr(cli, "detect_os", lambda: "wsl")
    monkeypatch.delenv("MENTAT_RUNS_THIS", raising=False)
    assert cli.main(["doctor", "--database"]) == 0
    out = capsys.readouterr().out
    assert f"    Fab: {DRIVER}\n" in out and out.count("[yes]") == 3 and 'mentat doctor --database "NAME"' in out
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert cli.main(["doctor", "--database", "Fab"]) == 1 and "outside mentat" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert cli.main(["doctor", "--database", "Fab"]) == 0 and capsys.readouterr().out.count("[yes]") == 5
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    for command in (["doctor", "--database"], ["doctor", "--database", "Fab"]):
        assert cli.main(command) == 1 and "[no] Run this yourself" in (out := capsys.readouterr().out) and "[yes]" not in out
    monkeypatch.delenv("MENTAT_RUNS_THIS")
    monkeypatch.setattr("builtins.input", lambda question: "")
    assert cli.main(["doctor", "--database", "Fab"]) == 1
    assert "[no] Windows didn't sign in" in (out := capsys.readouterr().out) and "[not tried] A row arrives" in out


def test_the_helper_can_be_one_argument():
    text = odbc._HELPER.read_text(encoding="ascii")
    assert '"' not in text and "Pwd" not in text and "Password" not in text
