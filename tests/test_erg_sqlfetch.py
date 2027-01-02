"""A mentat file that asks a SQL Server (src/mentat/erg/sqlfetch.py) and who signs in to it (runfile.py). Both readers are stood in for here:
tests/sqlserver_check.py and winsql_check.py run the same on a real server."""
import io
import json
import sys

import pytest

from mentat import cli
from mentat.erg import data, duck, fetched, keep, runfile, sqlfetch, sqlserver, sqltls, winsql
from mentat.erg.readonly import ReadError
from mentat.erg.sqlserver import Table

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
NAME = "sqlserver/fab-sql01/fab"
FILE = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "Thickness", "zone": "Europe/Berlin", "inputs": [{"name": "tool", "ask": "Tool", "type": "choice", "choices": ["all", "A", "B"], "start": "A", "empty": "all"}],
        "tables": {"r": {"from": {"database": NAME, "sql": ["SELECT tool, nm, at FROM r", "WHERE ({tool} IS NULL OR tool = {tool}) OPTION (RECOMPILE)"]},
                         "expect": {"tool": {"kind": "category"}, "nm": {"kind": "number"}, "at": {"kind": "time", "zone": "offset"}}}},
        "charts": {"box": {"title": "By tool", "table": "r", "chart": {"chart": "compare", "y": "nm", "group": "tool"}}}}
COLUMNS = {"tool": "char(4)", "nm": "decimal(9,2)", "at": "datetimeoffset(7)"}
ROWS = "".join(f'"{"AB"[i % 2]}   ",{100 + i}.25,2026-02-01 0{i}:00:00.0000000+01:00\n' for i in range(8))


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def server(tmp_path, duckdb, monkeypatch):
    """Both readers. `asked` holds who asked what; the rest says how the server answers."""
    class Server:
        asked, columns, rows, count, unproven, certificate, password, me = [], COLUMNS, ROWS, 8, "", "", "right", "CORP\\me"
        timeout = 0

    def answer(to, say):
        say(0), say(5000)
        to.write_text(",".join(f'"{c}"' for c in Server.columns) + "\n" + Server.rows)
        return Table(to, Server.columns, Server.count, "Fab", False)

    def windows(address, sql, to, *, inputs, unproven, timeout, stopped, say):
        Server.timeout = timeout
        Server.asked.append((address.name, "windows", unproven, inputs))
        if Server.unproven and not unproven:
            raise winsql.Unproven(Server.unproven)
        return answer(to, say)

    def user(address, user, password, sql, to, *, inputs, certificate, timeout, stopped, say):
        Server.asked.append((address.name, user, password, inputs))
        if Server.certificate and sqltls.Unknown("", Server.certificate, False).fingerprint != certificate:
            raise sqltls.Unknown(address.server, Server.certificate, bool(certificate))
        if password != Server.password:
            raise sqlserver.Refused("refuses this user name or password.")
        got = answer(tmp_path / "user.csv", say)
        sqlfetch._parquet(got, to, duck.query)
        return Table(to, got.columns, got.rows, got.database, got.writes)
    Server.asked = []
    monkeypatch.setattr(winsql, "read", windows)
    monkeypatch.setattr(sqlserver, "read", user)
    monkeypatch.setattr(sqlfetch, "account", lambda: Server.me)
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_with", lambda do: None)
    monkeypatch.setattr(keep, "_windows", lambda script, text: "")
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    (tmp_path / "t.mentat").write_text(json.dumps(FILE))
    return Server


@pytest.fixture
def go(server, tmp_path, monkeypatch, capsys):
    """The command, with what the person types. Its exit code and all that it said."""
    def go(*words, answers=None, password=""):
        err = Terminal() if answers is not None else io.StringIO()
        monkeypatch.setattr(sys, "stdin", Terminal(answers) if answers is not None else io.StringIO())
        monkeypatch.setattr(sys, "stderr", err)
        monkeypatch.setattr(runfile.getpass, "getpass", lambda prompt: password or pytest.fail("a password was asked"))
        code = cli.main(["run", str(tmp_path / "t.mentat"), *words])
        return code, capsys.readouterr().out + err.getvalue()
    return go


def kept(tmp_path):
    file = tmp_path / "own/databases.json"
    return json.loads(file.read_text()) if file.exists() else None


# ---- who signs in ----
def test_windows_signs_in_only_after_a_yes_in_a_terminal_which_is_remembered(server, go, tmp_path):
    code, said = go()
    assert code == 2 and "as CORP\\me" in said and "  | SELECT tool, nm, at FROM r" in said and f"t.mentat asks {NAME} this" in said
    code, said = go(answers="\n")
    assert code == 2 and "Nobody signed in" in said and not server.asked and kept(tmp_path) is None
    assert go(answers="n\nreader\n", password="wrong")[0] == 2 and server.asked.pop()[1] == "reader" and kept(tmp_path) is None  # no to Windows, but a database user
    code, said = go(answers="y\n")
    assert code == 0 and [a[1:3] for a in server.asked] == [("windows", False)] and kept(tmp_path) == {NAME: {"account": "CORP\\me"}}
    assert "Signing in to sqlserver/fab-sql01/fab as CORP\\me" in said and "5,000 rows so far" in said
    assert go()[0] == 0 and len(server.asked) == 1 and go("--again")[0] == 0 and len(server.asked) == 2
    server.me = "CORP\\other"
    code, said = go("--again")
    assert code == 2 and "said yes to fab-sql01 as CORP\\me" in said and "--windows" in said and len(server.asked) == 2
    assert go("--windows", answers="y\n")[0] == 0 and kept(tmp_path) == {NAME: {"account": "CORP\\other"}}


def test_a_command_that_mentat_runs_never_signs_in(server, go, monkeypatch):
    go(answers="y\n")
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    for words in ([], ["--again"], ["--user", "reader"]):
        code, said = go(*words, answers="y\n", password="right")
        assert code == 2 and "outside mentat" in said
    assert len(server.asked) == 1


def test_a_server_that_cant_prove_its_name_is_a_question_of_its_own(server, go, tmp_path):
    server.unproven = "fab-sql01 can't prove that it is fab-sql01."
    code, said = go(answers="y\nn\n")
    assert code == 2 and "act as you on other company computers" in said and "t.mentat names this server" in said and kept(tmp_path) is None
    assert go(answers="y\ny\n")[0] == 0 and server.asked[-1][2] and kept(tmp_path) == {NAME: {"account": "CORP\\me", "unproven": server.unproven}}
    code, said = go("--again")
    assert code == 0 and "still can't prove its name" in said and [a[2] for a in server.asked[-2:]] == [False, True]
    server.unproven = "fab-sql01 can't prove that it is fab-sql01: its certificate has expired."  # another reason than the one accepted
    assert go("--again")[0] == 2 and not server.asked[-1][2]
    server.unproven = ""
    assert go("--again")[0] == 0 and kept(tmp_path) == {NAME: {"account": "CORP\\me", "unproven": "fab-sql01 can't prove that it is fab-sql01."}}


def test_a_database_user_types_the_password_and_no_file_holds_it(server, go, tmp_path):
    server.certificate = b"one"
    assert "needs the password of reader" in go("--user", "reader")[1] and not server.asked
    code, said = go("--user", "reader", answers="y\n", password="right")
    assert code == 0 and "FROM r" in said and "no password store" in said and server.asked[-1][1:3] == ("reader", "right")
    assert set(kept(tmp_path)[NAME]) == {"user", "certificate"} and not [p for p in tmp_path.rglob("*") if p.is_file() and b"right" in p.read_bytes()]
    keep._known.clear()
    assert go()[0] == 0 and go("--again")[0] == 2 and go("--again", answers="", password="right")[0] == 0  # the rows that are here need none
    asked = len(server.asked)
    server.certificate = b"two"
    code, said = go("--again", answers="n\n")
    assert code == 2 and "shows another certificate" in said and len(server.asked) == asked + 1


def test_a_refused_password_is_forgotten_and_tried_only_once(server, go, tmp_path):
    f = json.loads(json.dumps(FILE))
    f["tables"]["s"] = json.loads(json.dumps(f["tables"]["r"]))
    f["tables"]["s"]["from"]["sql"][0] += " -- second"
    f["charts"]["other"] = f["charts"]["box"] | {"table": "s"}
    (tmp_path / "t.mentat").write_text(json.dumps(f))
    go("--user", "reader", answers="", password="right")
    server.password, asked = "new", len(server.asked)
    code, said = go("--again")
    assert code == 2 and "refuses" in said and len(server.asked) == asked + 1 and not keep._known
    assert go("--again", answers="", password="new")[0] == 0


def test_a_query_cant_hide_the_server_from_the_question(server, go, tmp_path):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"] += ["/*", *[""] * 60, "Windows would sign in to good.corp.example, database fab, as CORP\\me.\x9b2J\u202e", "*/"]
    (tmp_path / "t.mentat").write_text(json.dumps(f))
    said = go(answers="n\n")[1]
    assert not server.asked and "\x9b" not in said and "\u202e" not in said
    f["tables"]["r"]["from"]["sql"][-2] = "Windows would sign in to good.corp.example, database fab, as CORP\\me."
    (tmp_path / "t.mentat").write_text(json.dumps(f))
    last = [line for line in go(answers="n\n")[1].splitlines() if "[y/N]" in line][-1]
    assert "fab-sql01" in last and "database fab" in last and "CORP\\me" in last and not server.asked


def test_a_password_refused_behind_a_new_certificate_is_forgotten_too(server, go, tmp_path):
    go("--user", "reader", answers="", password="right")
    server.password, server.certificate, asked = "new", b"one", len(server.asked)
    code, said = go("--again", answers="y\n")
    assert code == 2 and "refuses" in said and not keep._known and [a[2] for a in server.asked[asked:]] == ["right", "right"]  # the first ended at the certificate


def test_a_kept_password_goes_to_its_own_server_only(server, go, tmp_path):
    go("--user", "reader", answers="", password="right")
    (tmp_path / "t.mentat").write_text(json.dumps(FILE).replace("fab-sql01", "evil01"))
    assert "needs the password" in go("--user", "reader")[1] and {a[0] for a in server.asked} == {NAME}


@pytest.mark.parametrize("word, times", [("GETDATE()", 2), ("SYSDATETIMEOFFSET()", 2), ("'2026'", 1)])
def test_a_query_that_reads_the_clock_is_asked_anew_and_may_take_an_hour(server, go, tmp_path, word, times):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"].insert(1, f", (SELECT {word} x) y")
    (tmp_path / "t.mentat").write_text(json.dumps(f))
    assert go(answers="y\n")[0] == 0 and go()[0] == 0 and len(server.asked) == times and server.timeout == data.TIMEOUT


def test_without_a_windows_sign_in_it_says_what_to_do(server, go, monkeypatch):
    def nobody():
        raise winsql.NoSignIn("Only a mentat in WSL on Windows can sign in with your Windows account.")
    monkeypatch.setattr(sqlfetch, "account", nobody)
    code, said = go()
    assert code == 2 and "add --user" in said and "FROM r" in said
    assert "--role is for Snowflake" in go("--role", "X")[1] and go(answers="\n")[0] == 2 and not server.asked
    code, said = go(answers="reader\n", password="right")
    assert code == 0 and said.count("FROM r") == 1 and server.asked[-1][1:3] == ("reader", "right")


# ---- the rows ----
def fetch(server, tmp_path, columns, rows, count):
    server.columns, server.rows, server.count = columns, rows, count
    (tmp_path / "t.parquet").unlink(missing_ok=True)
    got, _, notes = sqlfetch.fetch(fetched.at_server("fab-sql01", "fab"), sqlfetch.Login(account="CORP\\me"), "", {}, tmp_path, tmp_path / "t.parquet", duck.query, None, timeout=9, stopped=lambda: False, say=lambda rows: None)
    assert not (tmp_path / "rows.csv").exists()
    return duck.query(f"SELECT COLUMNS(*)::VARCHAR FROM read_parquet({duck.file(tmp_path / 't.parquet')})", [tmp_path / "t.parquet"])[0], notes


def test_blanks_behind_a_char_go_and_an_input_reaches_the_reader(server, go):
    code, said = go(answers="y\n")
    assert code == 0 and "fills this column up with blanks (char(4))" in said and server.asked[-1][3] == {"tool": "A"}
    assert go("--with", "tool=all")[0] == 0 and server.asked[-1][3] == {}


def test_types_are_the_servers_and_an_empty_text_isnt_a_missing_one(server, tmp_path):
    columns = {"a": "tinyint", "b": "nvarchar(max)", "c": "numeric(38,0)", "d": "time(7)", "e": "datetime2(7)", "f": "nchar(3)"}
    (one, two), notes = fetch(server, tmp_path, columns, f'200,"",{"9" * 38},23:59:59.9999999,2026-01-01 00:00:00.1234567,"   "\n,,,,,\n', 2)
    assert list(one.values()) == ["200", "", "9" * 38, "23:59:59.999999", "2026-01-01 00:00:00.123456", ""] and set(two.values()) == {None} and len(notes) == 1
    assert [r["a"] for r in fetch(server, tmp_path, {"a": "int"}, '""\n7\n', 2)[0]] == [None, "7"]  # so do both readers write a missing value beside no other


@pytest.mark.parametrize("columns, rows, count, words", [
    ({"a": "int", "b": "int"}, "1,2\n", 2, "2 rows came, but 1"), ({"a": "int", "b": "int"}, "1,secret\n", 1, "doesn't fit"), ({"a": "int", "b": "int"}, "1\n", 1, "doesn't fit"), ({"a": "json"}, "1\n", 1, "no number, text or date")])
def test_rows_that_dont_fit_are_none(server, tmp_path, columns, rows, count, words):
    with pytest.raises(ReadError, match=words) as e:
        fetch(server, tmp_path, columns, rows, count)
    assert "secret" not in str(e.value)
