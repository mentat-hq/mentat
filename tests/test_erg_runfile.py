"""A mentat file that asks Snowflake (src/mentat/erg/fetched.py) and its command, `mentat run` (runfile.py). DuckDB answers in Snowflake's place;
tests/snowflake_check.py runs the same with Snowflake's real driver."""
import dataclasses
import datetime
import io
import json
import os
import shlex
import statistics
import sys
import types

import pytest

from mentat import cli, engine
from mentat.erg import data, duck, fetched, jslfile, keep, run, runfile, snowflake
from mentat.erg.address import Address
from mentat.erg.readonly import Answered, ReadError
from mentat.erg.snowonly import bind
from mentat.erg.sqlserver import Table

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
NAME = "snowflake/acme-plant1/fab"
FILE = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "Thickness", "zone": "Europe/Berlin",
        "inputs": [{"name": "since", "ask": "Since", "type": "date", "start": "2026-02-01"}, {"name": "tool", "ask": "Tool", "type": "choice", "choices": ["all", "A", "B"], "start": "A", "empty": "all"},
                   {"name": "most", "ask": "At most", "type": "number", "start": 900}],
        "tables": {"r": {"from": {"database": NAME, "sql": ["SELECT made, tool, nm FROM r", "WHERE made >= {since} AND nm < {most}"]},
                         "expect": {"made": {"kind": "time", "column": "MADE", "zone": "offset"}, "tool": {"kind": "category", "column": "TOOL"}, "nm": {"kind": "number", "column": "NM", "unit": "nm", "min": 0, "max": 900}},
                         "steps": [{"id": "s1", "step": "keep", "where": [["tool", "=", "{tool}"]]}]}},
        "charts": {"trend": {"title": "Since {since}", "table": "r", "chart": {"chart": "line", "x": "made", "y": "nm", "per": "day"}}, "box": {"title": "By tool", "table": "r", "chart": {"chart": "compare", "y": "nm", "group": "tool"}}}}
ROWS = [(datetime.datetime(2026, 1, 28, 12) + datetime.timedelta(hours=7 * i), "AB"[i % 2], 100 + i % 7 + i % 2 * 5) for i in range(60)]


@pytest.fixture
def server(tmp_path, duckdb, monkeypatch):
    """What was asked, in `asked`; `fails` and `writes` say how it answers."""
    class Server:
        asked, fails, fails_later, writes, extra, looked, cannot_filter = [], None, None, False, "", 0, ""

    def read(address, login, sql, to, *, inputs, page, timeout, stopped, say, hello=lambda account: None, look=False):
        query, values = bind(sql, inputs)
        if look:
            Server.looked += 1
            return Table(to, {"MADE": "timestamp_tz", "TOOL": "varchar", "NM": "number(9,2)", "TWICE": "number(9,2)", "SPARE": "varchar"}, 0, "FAB", False, login.user or "ANN")
        Server.asked.append((address.name, login, query, values))
        if Server.cannot_filter and "q WHERE" in query:
            raise Answered(Server.cannot_filter)
        if Server.fails:
            raise ReadError(Server.fails)
        hello(login.user or "ANN")
        if Server.fails_later:
            raise ReadError(Server.fails_later)
        say(0, None)
        say(0, 60)
        for _, text in values:
            query = query.replace("?", duck.text(text), 1)
        rows = ", ".join(f"('{at:%Y-%m-%d %H:%M}+00'::TIMESTAMPTZ, '{tool}', {nm}::DECIMAL(9,2){Server.extra})" for at, tool, nm in ROWS)
        duck.query(f'COPY (WITH r AS (FROM (VALUES {rows}) t("MADE", "TOOL", "NM")) {query}) TO {duck.text(to)} (FORMAT parquet)', write=to)
        n = duck.query(f"SELECT count(*) n FROM read_parquet({duck.file(to)})", [to])[0][0]["n"]
        say(n, 60)
        assert not stopped()
        return Table(to, {}, n, "FAB", Server.writes, login.user or "ANN")
    monkeypatch.setattr(snowflake, "read", read)
    monkeypatch.setattr(snowflake, "install", lambda say: None)
    Server.asked, Server.looked, Server.cannot_filter = [], 0, ""
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    (tmp_path / "t.mentat").write_text(json.dumps(FILE))
    return Server


@pytest.fixture
def go(server, tmp_path):
    def go(f=FILE, given=None, again=False, picks=None, **ways):
        return run.Run(tmp_path, tmp_path / "home", ways=fetched.Ways(lambda address: snowflake.Login("QC"), again=again, **ways)).go(f, given, picks=picks)
    return go


def kept(tmp_path):
    return sorted(p.name for p in (tmp_path / "home").iterdir())


def test_the_numbers_are_those_of_the_rows_and_the_inputs_are_bound(server, go):
    out = go()
    assert not out.wrong
    (_, _, query, values), = server.asked
    assert query == "SELECT made, tool, nm FROM r\nWHERE made >= ? AND nm < ?" and values == [("date", "2026-02-01"), ("int", "900")]
    mine = [nm for at, tool, nm in ROWS if at >= datetime.datetime(2026, 2, 1) and tool == "A"]
    assert out.tables["r"].rows == len(mine) and out.charts["box"].table[1][:3] == ["A", str(len(mine)), f"{statistics.mean(mine):.4g}"]
    assert out.under["trend"].startswith(f"From {NAME} ({datetime.date.today():%Y-}") and "Since: 2026-02-01." in out.under["trend"] and out.tables["r"].columns["made"].zone == "Europe/Berlin"


def test_the_database_is_asked_again_only_for_another_query_input_person_or_on_request(server, go, tmp_path):
    first = go()
    assert go(given={"tool": "B"}).tables["r"].read == first.tables["r"].read and len(server.asked) == 1  # only a step uses it
    go(given={"since": "2026-02-03"})
    assert len(server.asked) == 2
    new = go(again=True)
    assert len(server.asked) == 3 and new.made == ["r"] and new.tables["r"].read > first.tables["r"].read
    server.fails = "The query took over 60 minutes and was stopped."
    assert "tables/r: The query took over" in go(again=True).wrong["charts/box"]
    assert go().tables["r"].read == new.tables["r"].read  # the rows from before are still there
    run.Run(tmp_path, tmp_path / "home", ways=fetched.Ways(lambda address: snowflake.Login("QC", role="OTHER"))).go(FILE)
    assert len(server.asked) == 5


def test_filters_go_around_the_query_and_only_their_rows_are_kept(server, go):
    """Text is left to the database, numbers and days are asked for a little wider and looked at again here. Each set of filters has rows of its own."""
    everything = go(given={"tool": "all"}).tables["r"].rows
    picks = {"r": [["tool", "in", ["B"]], ["nm", ">=", "107"], ["made", "<=", "2026-02-10"]]}
    got = go(given={"tool": "all"}, picks=picks)
    want = [nm for at, tool, nm in ROWS if tool == "B" and nm >= 107 and "2026-02-01" <= (at + datetime.timedelta(hours=1)).isoformat()[:10] <= "2026-02-10"]
    query, values = server.asked[-1][2:]
    assert got.tables["r"].rows == len(want) > 0 and not got.wrong and query.startswith("SELECT q.* FROM (\nSELECT made") and query.count("?") == len(values)
    assert 'q."TOOL" IN (?)' in query and 'q."MADE" <= ?' in query and "Only tool = B and nm >= 107 and made <= 2026-02-10." in got.under["trend"]
    asked = len(server.asked)
    assert go(given={"tool": "all"}).tables["r"].rows == everything and len(server.asked) == asked  # both stay kept
    server.cannot_filter = "Division by zero"
    got = go(given={"tool": "all"}, again=True, picks=picks)
    assert got.tables["r"].rows == len(want) and "q WHERE" not in server.asked[-1][2] and any("filtered here" in n for n in got.said["r"])
    f, looked = json.loads(json.dumps(FILE)), server.looked
    f["tables"]["r"]["from"]["sql"].append("ORDER BY made LIMIT 30")  # the 30 rows first, then the filter
    got = go(f, given={"tool": "all"}, picks={"r": [["tool", "=", "B"]]})
    assert got.tables["r"].rows == 15 and server.looked == looked and "q WHERE" not in server.asked[-1][2] and any("ORDER" in n for n in got.said["r"])


def test_kept_rows_are_not_used_for_a_column_that_the_file_now_takes_from_elsewhere(server, go):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"][0] = "SELECT made, tool, nm, nm * 2 AS twice FROM r"
    low = {"r": [["nm", "<=", "104"]]}
    everything = [nm for at, _, nm in ROWS if (at + datetime.timedelta(hours=1)).isoformat() >= "2026-02-01"]
    assert go(f, given={"tool": "all"}, picks=low).tables["r"].rows == sum(nm <= 104 for nm in everything) > 0
    f["tables"]["r"]["expect"]["nm"] = {"kind": "number", "column": "TWICE"}
    assert go(f, given={"tool": "all"}, picks={"r": [["NM", "<=", "210"]]}).tables["r"].rows == sum(nm * 2 <= 210 for nm in everything) > 0
    asked = len(server.asked)
    f["tables"]["r"]["expect"]["nm"] = {"kind": "number", "column": "NM"}
    assert go(f, given={"tool": "all"}, picks={"r": [["nm", "<=", "210"]]}).tables["r"].rows == len(everything) and len(server.asked) == asked + 1


def test_a_filter_that_does_not_fit_is_said_before_any_row_is_read(server, tmp_path, capsys):
    (tmp_path / "own").mkdir()
    (tmp_path / "own/databases.json").write_text(json.dumps({NAME: {"user": "ANN"}}))
    for word, said in (("nm>=x", "nm is a number, and x isn't"), ("tool>=A", "use = or != with it"), ("tol=A", "no column tol. Did you mean"), ("s/nm=1", "no table s"), ("nm", "is no filter"), ("nm>=1,2", "one value")):
        assert cli.main(["run", str(tmp_path / "t.mentat"), "--only", word]) == 2
        assert said in capsys.readouterr().err, word
    assert not server.asked
    cli.main(["run", str(tmp_path / "t.mentat"), "--with", "tool=all", "--only", "tool=B", "made>=today-1000d", "SPARE="])
    assert 'q."SPARE" IS NULL' in server.asked[-1][2]


def test_a_query_that_reads_the_clock_is_always_asked_anew_but_once_for_two_tables(server, go):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"].append("AND made <= CURRENT_TIMESTAMP")
    go(f), go(f)
    assert len(server.asked) == 2
    f = json.loads(json.dumps(FILE))
    f["tables"]["s"] = json.loads(json.dumps(f["tables"]["r"]))
    assert not go(f, again=True).wrong and len(server.asked) == 3


def test_rows_that_another_window_replaces_meanwhile(server, go, tmp_path):
    def other(text):
        if text.startswith("Looking"):
            go(again=True)
    assert not go(progress=other).wrong and not go(again=True, progress=other).wrong and not [n for n in kept(tmp_path) if n.startswith(".")]


@pytest.mark.parametrize("breaks", ["The query took too long", KeyboardInterrupt])
def test_a_fetch_that_fails_leaves_nothing(server, go, tmp_path, breaks):
    if isinstance(breaks, str):
        server.fails = breaks
        assert breaks in go().wrong["tables/r"]
    else:
        def gone(text):
            if "of" in text:
                raise breaks
        with pytest.raises(breaks):
            go(progress=gone)
    assert not kept(tmp_path)


def test_what_comes_back_has_to_be_what_the_file_expects(server, go):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["expect"] |= {"nm": {"kind": "number", "column": "NM", "max": 103}, "lot": {"kind": "category"}, "at": {"kind": "number", "column": "MADE"}}
    said = go(f).wrong["tables/r"]
    assert f"{NAME} isn't what this file expects" in said and "no column lot" in said and "MADE is a time there" in said and "nm goes from 100 to 111" in said
    f["tables"]["r"]["expect"] = FILE["tables"]["r"]["expect"]
    assert not go(f).wrong and len(server.asked) == 1  # its rows are kept, so mending the file fetches nothing


@pytest.mark.parametrize("sql, given, words", [
    (["DELETE FROM r WHERE made >= {since} AND nm < {most}"], {}, "only reads"), (["SELECT made, tool, nm, SYSTEM$WAIT(9) x FROM r WHERE made >= {since} AND nm < {most}"], {}, "the function SYSTEM$WAIT"),
    (["SELECT made, tool, nm FROM r WHERE made >= {since} AND nm < {most} AND made < {now}"], {}, "{now} can't be filled in"),
    (["SELECT made, tool, nm FROM r WHERE made >= {since} AND nm < {most} AND tool = {tool}"], {"tool": "all"}, "can't mean all")])
def test_some_queries_are_refused_before_anybody_signs_in(server, go, sql, given, words):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"] = sql
    assert words in go(f, given).wrong["tables/r"] and not server.asked


def test_an_input_that_means_all_lets_every_row_pass_where_the_query_says_so(server, go):
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["steps"] = []
    query = "  SELECT made, tool, nm FROM r WHERE made >= {since} AND nm < {most} AND ({tool} IS NULL OR tool = {tool} AND (1 = 1))"
    f["tables"]["r"]["from"]["sql"] = [query]
    every, one = go(f, {"tool": "all"}), go(f, {"tool": "A"})
    assert "Tool: all." in every.under["box"] and every.tables["r"].rows == sum(at >= datetime.datetime(2026, 2, 1) for at, *_ in ROWS) > one.tables["r"].rows > 0
    for wrong in (query + " AND tool = {tool}", query.replace("({tool}", "NOT ({tool}"), query.replace("NULL OR", "NULL AND"), query.replace("({tool} IS NULL", "(atool IS NULL"),
                  query.replace("({tool}", "NOT (({tool}") + ")", query + " = FALSE", query.replace("({tool}", "IFF(({tool}") + ", 0, 1) = 1"):  # these would drop rows
        f["tables"]["r"]["from"]["sql"] = [wrong]
        assert "can't mean all" in go(f, {"tool": "all"}).wrong["tables/r"]


def test_numbers_and_dates_stay_what_the_database_said(server, go):
    """9999 in a CSV may stand for a missing value and 20260102 for a day. A typed column of a database is taken as it is."""
    f = json.loads(json.dumps(FILE))
    f["tables"]["r"]["from"]["sql"] = ["SELECT made, tool, CASE WHEN nm > 105 THEN 9999 ELSE nm END nm, 20260102 AS lot FROM r WHERE made >= {since} AND nm < {most}"]
    f["tables"]["r"]["expect"] = {"made": {"kind": "time", "column": "MADE", "zone": "offset"}, "tool": {"kind": "category", "column": "TOOL"}, "nm": {"kind": "number"}, "lot": {"kind": "category"}}
    out = go(f)
    assert not out.wrong and float(out.tables["r"].columns["nm"].high) == 9999 and out.tables["r"].columns["lot"].values == ["20260102"]


def test_how_far_a_query_is():
    seen = []
    far = fetched.Progress(seen.append)
    far.tick()
    far.page()
    far.tick()
    far.came(0, None)
    far.since -= 72
    for rows, of in ((0, 15_000_000), (6_200_000, 15_000_000), (6_200_000, 15_000_000), (15_000_000, 15_000_000), (0, 0)):
        far.tick()
        far.came(rows, of)
    assert seen == ["Signing in to Snowflake", "Waiting for you to sign in on the page", "Snowflake is working · 0 s", "Snowflake is working · 1 min 12 s", "0 of 15,000,000 rows · 0%",
                    "6,200,000 of 15,000,000 rows · 41%", "15,000,000 of 15,000,000 rows · 100%", "0 of 0 rows"]


# ---- the command ----
def test_the_first_time_it_shows_the_server_and_the_query_then_it_remembers_who_signs_in(server, tmp_path, capsys):
    file = str(tmp_path / "t.mentat")
    assert cli.main(["run", file]) == 2 and not server.asked
    said = capsys.readouterr().err
    assert NAME in said and "WHERE made >= {since}" in said and "--user" in said
    long = json.loads(json.dumps(FILE))
    long["tables"] |= {"s": {"from": {"database": NAME, "sql": ["SELECT a", *["-- nothing"] * 99, "FROM salaries"]}, "expect": {"a": {"kind": "number"}}}}
    (tmp_path / "long.mentat").write_text(json.dumps(long))
    assert cli.main(["run", str(tmp_path / "long.mentat")]) == 2 and not server.asked
    said = capsys.readouterr().err
    assert "FROM salaries" in said and "WHERE made >= {since}" in said and "--user" in said
    key = tmp_path / "k.p8"
    key.write_text("-----BEGIN PRIVATE KEY-----")
    server.fails = "refused"
    assert cli.main(["run", file, "--user", "QX"]) == 2 and not (tmp_path / "own/databases.json").exists()
    server.fails, server.writes = None, True
    assert cli.main(["run", file, "--with", "since=2026-02-02", "tool=B", "most=905.5", "--user", "QC", "--role", "READER", "--key-file", str(key), "--chart", "box"]) == 0
    out = capsys.readouterr()
    assert f"Signing in to {NAME} as QC" in out.err and out.out.startswith("By tool\n") and "Since 2026-02-02\n" not in out.out and "could also change data there" in out.err and server.asked[-1][3] == [("date", "2026-02-02"), ("decimal", "905.5")]
    assert json.loads((tmp_path / "own/databases.json").read_text()) == {NAME: {"user": "QC", "role": "READER", "key_file": str(key)}} and os.stat(tmp_path / "own/databases.json").st_mode & 0o77 == 0
    assert cli.main(["run", file]) == 0 and server.asked[-1][1] == snowflake.Login("QC", role="READER", key_file=str(key))
    capsys.readouterr()
    assert cli.main(["run", file, "--warehouse", "TYPO"]) == 0 and "Using the rows" in capsys.readouterr().err and "TYPO" not in (tmp_path / "own/databases.json").read_text()  # nobody signed in
    assert cli.main(["run", file, "--again", "--role", "R2"]) == 0 and server.asked[-1][1].role == "R2" and server.asked[-1][1].user == "QC"
    assert cli.main(["run", file, "--user", "BOB"]) == 0 and server.asked[-1][1] == snowflake.Login("BOB")  # not with the role and key of the one before


def test_a_list_says_which_of_its_values_gave_no_rows(server, tmp_path, capsys):
    f = json.loads(json.dumps(FILE).replace("nm < {most}", "tool IN ({tools})")) | {"mentat": 4}
    f["inputs"] = [f["inputs"][0], {"name": "tools", "ask": "Tools", "type": "list", "start": ["A"]}]
    f["tables"]["r"]["steps"] = []
    (tmp_path / "l.mentat").write_text(json.dumps(f))
    assert cli.main(["run", str(tmp_path / "l.mentat"), "--user", "QC", "--with", "tools=A\nCVD-9\nB"]) == 0
    assert "Tools: 1 of 3 gave no rows: CVD-9\n" in capsys.readouterr().err
    cli.main(["run", str(tmp_path / "l.mentat"), "--with", "tools=X,Y"])  # no row at all
    assert "Tools: 2 of 2 gave no rows: X, Y\n" in capsys.readouterr().err


def test_a_number_longer_than_64_bits_goes_to_the_database_with_all_its_digits(server, tmp_path):
    (tmp_path / "t.mentat").write_text(json.dumps(FILE))
    cli.main(["run", str(tmp_path / "t.mentat"), "--user", "QC", "--with", "most=12345678901234567891"])  # the made-up server's column is too small for it
    assert server.asked[-1][3][1][1] == "12345678901234567891"


@pytest.mark.parametrize("words, said", [(["--with", "nope"], "NAME=VALUE"), (["--with", "x=1"], "there is no input x"), (["--with", "most=many"], "a number belongs here"), (["--chart", "nope"], "no chart nope"), (["--key-file", "/nowhere"], "can't be read")])
def test_what_is_typed_wrong_is_said(server, tmp_path, capsys, words, said):
    assert cli.main(["run", str(tmp_path / "t.mentat"), "--user", "QC", *words]) == 2
    assert said in capsys.readouterr().err and not server.asked


def test_a_file_that_is_missing_or_names_two_databases(server, tmp_path, capsys):
    assert cli.main(["run", str(tmp_path / "no.mentat")]) == 2
    two = json.loads(json.dumps(FILE))
    two["tables"]["s"] = json.loads(json.dumps(two["tables"]["r"])) | {"from": {"database": "snowflake/other/fab", "sql": ["SELECT made, tool, nm FROM r"]}}
    (tmp_path / "two.mentat").write_text(json.dumps(two))
    assert cli.main(["run", str(tmp_path / "two.mentat"), "--user", "QC"]) == 2
    assert "2 databases that --user could be for" in capsys.readouterr().err and not server.asked
    assert cli.main(["run", str(tmp_path / "two.mentat")]) == 2 and "run this in a terminal" in capsys.readouterr().err
    assert cli.main(["run", str(tmp_path / "two.mentat"), "--role", "READER"]) == 2 and "Give it with a file that reads only that one" in capsys.readouterr().err
    assert cli.main(["run", str(tmp_path / "t.mentat"), "--windows"]) == 2 and "--windows is for a SQL Server, and this file reads none" in capsys.readouterr().err


def test_a_terminal_asks_first_and_then_it_is_whoever_signs_in(server, tmp_path, monkeypatch, capsys):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    def go(typed, *words):
        monkeypatch.setattr(sys, "stdin", Terminal(typed))
        monkeypatch.setattr(sys, "stderr", screen := Terminal())
        return cli.main(["run", str(tmp_path / "t.mentat"), *words]), screen.getvalue()
    code, said = go("\n", "--role", "READER")
    assert code == 2 and "FROM r" in said and "didn't say yes" in said and "type your user name" not in said and not server.asked
    assert go("n\n")[0] == go("QC\n")[0] == 2 and not server.asked
    assert go("", "--user", "")[0] == 2 and not server.asked  # none is no yes
    code, said = go("\n", "--company")  # this page needs a name
    assert code == 2 and "type your user name" in said and go("Yes\n", "--company")[0] == 2 and not server.asked
    server.fails_later = "There is no warehouse TYPO"
    code, said = go("y\n", "--role", "READER", "--warehouse", "TYPO")
    assert code == 2 and server.asked[-1][1] == snowflake.Login("", role="READER", warehouse="TYPO") and f"Signed in to {NAME} as ANN" in said
    assert json.loads((tmp_path / "own/databases.json").read_text()) == {NAME: {"user": "ANN", "role": "READER"}}  # the sign-in counts, the typo doesn't
    server.fails_later = None
    assert go("")[0] == 0 and server.asked[-1][1] == snowflake.Login("ANN", role="READER")
    (tmp_path / "own/databases.json").unlink()
    asked = len(server.asked)
    assert go("y\n")[0] == 0 and [login.user for _, login, *_ in server.asked[asked:]] == ["", "ANN"] and server.asked[asked][2] == "SELECT 1 A"
    assert go("")[0] == 0 and len(server.asked) == asked + 2  # the rows are kept under the name
    assert json.loads((tmp_path / "own/databases.json").read_text()) == {NAME: {"user": "ANN"}}
    assert go("", "--again")[0] == 0 and server.asked[-1][1].user == "ANN"
    other = NAME.rpartition("/")[0] + "/other"
    (tmp_path / "own/databases.json").unlink()
    two = json.loads(json.dumps(FILE))
    two["tables"]["s"] = json.loads(json.dumps(two["tables"]["r"])) | {"from": {"database": other, "sql": ["SELECT made, tool, nm FROM r"]}}
    two["charts"]["more"] = two["charts"]["box"] | {"table": "s"}
    (tmp_path / "t.mentat").write_text(json.dumps(two))
    asked = len(server.asked)
    code, said = go("y\ny\n")  # one page for both databases of the account, but a question for each
    assert code == 0 and said.count("has never signed in") == 2 and [(name, login.user) for name, login, *_ in server.asked[asked:]] == [(NAME, ""), (other, "ANN")]  # the rows of the first are kept


def test_the_first_sign_in_on_a_computer_that_never_had_duckdb(tmp_path, monkeypatch):
    """Without the `duckdb` fixture, which makes the folder that a new install doesn't have."""
    class Screen(io.StringIO):
        def isatty(self):
            return True
    asked = []

    def read(address, login, sql, to, **more):
        asked.append((login.user, sql, to.parent.is_dir()))
        raise ReadError("That is as far as this test goes.")
    monkeypatch.setattr(engine, "DIR", tmp_path / "new" / "engine")
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    monkeypatch.setattr(snowflake, "install", lambda say: None)
    monkeypatch.setattr(snowflake, "read", read)
    monkeypatch.setattr(sys, "stdin", Screen("y\n"))
    monkeypatch.setattr(sys, "stderr", Screen())
    (tmp_path / "t.mentat").write_text(json.dumps(FILE))
    assert cli.main(["run", str(tmp_path / "t.mentat")]) == 2
    assert asked == [("", "SELECT 1 A", True)], sys.stderr.getvalue()


def test_a_terminal_also_takes_a_key_file_without_single_sign_on(server, tmp_path, monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    def go(typed, *words):
        monkeypatch.setattr(sys, "stdin", Terminal(typed))
        monkeypatch.setattr(sys, "stderr", screen := Terminal())
        return cli.main(["run", str(tmp_path / "t.mentat"), *words]), screen.getvalue()
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    (key := tmp_path / "my it's.p8").write_text("-----BEGIN PRIVATE KEY-----")
    two = json.loads(json.dumps(FILE))
    two["tables"]["s"] = json.loads(json.dumps(two["tables"]["r"]))
    two["charts"]["more"] = two["charts"]["box"] | {"table": "s"}
    (tmp_path / "t.mentat").write_text(json.dumps(two))
    code, said = go("k\n\n")
    assert code == 2 and "in the browser? [y/N]\n\x1b[2mOr type k " in said and "didn't say who" in said
    code, said = go("k\nQC\n\n")
    assert code == 2 and "named no key file" in said
    code, said = go(f"k\nQC\n~/nope\nk\nQC\n{key}\n")  # the second table doesn't ask again
    assert code == 2 and f"{tmp_path}/nope can't be read" in said and said.count("Or type k") == 1
    assert go("k\nQC\n''\n")[0] == go("k\nQC\na\0b\n")[0] == 2
    with monkeypatch.context() as here:
        here.setenv("MENTAT_RUNS_THIS", "1")
        code, said = go(f"k\nQC\n{key}\n")
        assert code == 2 and "outside mentat" in said and "Or type k" not in said
    assert not server.asked and not (tmp_path / "own/databases.json").exists()
    monkeypatch.setenv("NO_COLOR", "1")
    code, said = go(f"K\nQC\n{shlex.quote(str(key))}\n", "--role", "READER")
    assert code == 0 and "\x1b[2m" not in said and {login for _, login, *_ in server.asked} == {snowflake.Login("QC", role="READER", key_file=str(key))}
    code, said = go("", "--again")
    assert code == 0 and "Or type k" not in said and server.asked[-1][1].key_file == str(key)  # kept
    (tmp_path / "own/databases.json").unlink()
    two["tables"]["s"]["from"]["database"] = other = NAME.rpartition("/")[0] + "/other"
    (tmp_path / "t.mentat").write_text(json.dumps(two))
    assert go(f"y\nk\nQC\n{key}\n", "--again")[0] == 0  # one of the account on the page, the other with a key file
    assert json.loads((tmp_path / "own/databases.json").read_text()) == {NAME: {"user": "ANN"}, other: {"user": "QC", "key_file": str(key)}}


def test_another_way_to_sign_in_takes_the_place_of_the_kept_one(server, tmp_path, monkeypatch, capsys):
    def go(*words):
        code = cli.main(["run", str(tmp_path / "t.mentat"), "--again", *words])
        return code, capsys.readouterr().err, server.asked[-1][1] if server.asked else None
    (key := tmp_path / "k.p8").write_text("-----BEGIN PRIVATE KEY-----")
    by_key, by_company = snowflake.Login("QC", role="READER", key_file=str(key)), snowflake.Login("QC", role="READER", company=True)
    assert go("--user", "QC", "--role", "READER", "--key-file", str(key))[2] == by_key
    assert go("--user", "qc")[2] == go("--no-company")[2] == by_key  # the same person, in other letters
    assert go("--company")[2] == go()[2] == by_company
    assert go("--key-file", str(key))[2] == go()[2] == by_key
    asked = len(server.asked)
    code, said, _ = go("--company", "--key-file", str(key))
    assert code == 2 and "Give one of them" in said and len(server.asked) == asked
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    assert go("--user", "qc")[2] == by_key and len(server.asked) == asked + 1
    code, said, _ = go("--company")
    assert code == 2 and "Only you can change who signs in" in said and len(server.asked) == asked + 1


def test_a_command_that_mentat_runs_signs_in_only_where_the_person_did(server, tmp_path, monkeypatch, capsys):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    def go(*words, asks=NAME, sql=None):
        two = json.loads(json.dumps(FILE))
        two["tables"]["r"]["from"] = {"database": asks, "sql": sql or FILE["tables"]["r"]["from"]["sql"]}
        (tmp_path / "t.mentat").write_text(json.dumps(two))
        monkeypatch.setattr(sys, "stdin", Terminal("y\nk\nQC\n"))  # one that brings a terminal of its own
        code, before = cli.main(["run", str(tmp_path / "t.mentat"), "--again", *words]), len(server.asked)
        return code, capsys.readouterr().err, before
    (key := tmp_path / "k.p8").write_text("-----BEGIN PRIVATE KEY-----")
    account = NAME.rpartition("/")[0]
    assert go("--user", "QC", "--role", "READER")[0] == 0
    who = (tmp_path / "own/databases.json").read_text()
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True, raising=False)
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    for words in ([], ["--user", "QC"], ["--user", "QC", "--key-file", str(key)], ["--company"]):
        code, said, asked = go(*words, asks=f"{account}/other")
        assert code == 2 and f"{account}/other" in said and "outside mentat" in said and "[y/N]" not in said and asked == 1, words
    for words in (["--user", "BOB"], ["--role", "ADMIN"], ["--key-file", str(key)], ["--company"]):
        code, said, asked = go(*words)
        assert code == 2 and "who signs in" in said and "outside mentat" in said and asked == 1, words
    for table in ("other.public.r", '"OTHER" . "PUBLIC".r', "other..r", "(SELECT * FROM fab.public.r, other.public.r)", '"fab".public.r', "TABLE('other.public.r')"):
        code, said, asked = go(sql=[f"SELECT made, tool, nm FROM {table} WHERE made >= {{since}} AND nm < {{most}}"])
        assert code == 2 and "outside mentat" in said and asked == 1, table
    assert go()[0] == 0 and go("--user", "QC", "--role", "READER", "--warehouse", "W2")[0] == 0 and server.asked[-1][1] == snowflake.Login("QC", role="READER", warehouse="W2")
    assert (tmp_path / "own/databases.json").read_text() == who  # nothing it says is kept
    runfile._keep(f"{account}/other", snowflake.Login("QC"))  # the person signed in there too
    asked = len(server.asked)
    there = ["SELECT made, tool, nm FROM other.public.r WHERE made >= {since} AND nm < {most}"]
    assert "outside mentat" in go(sql=there)[1] and len(server.asked) == asked  # as another role
    runfile._keep(f"{account}/other", snowflake.Login("QC", role="READER"))
    go(sql=there)
    assert len(server.asked) == asked + 1
    for at, same, others in (("fab-data", "fab-data", "FAB-DATA"), ("fab\u00e9", "fab\u00e9", "FAB\u00c9"), ("fab", "FAB", "fab")):
        runfile._keep(f"{account}/{at}", snowflake.Login("QC"))
        who = runfile.SignIns(tmp_path / "t.mentat", FILE, {}, False, print)
        who.asking(Address("snowflake", "acme-plant1", at), {same})
        with pytest.raises(ReadError, match="another database"):
            who.asking(Address("snowflake", "acme-plant1", at), {others})


def test_a_job_without_a_terminal_has_the_password_of_the_key_in_a_variable(server, tmp_path, monkeypatch, capsys):
    key, file = tmp_path / "k.p8", str(tmp_path / "t.mentat")
    key.write_text("-----BEGIN ENCRYPTED PRIVATE KEY-----")
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_with", lambda do: None)
    monkeypatch.setattr(keep, "_windows", lambda script, text: "")
    for name in keep.PHRASES:
        monkeypatch.delenv(name, raising=False)

    def go(*words, **given):
        for name, value in given.items():
            monkeypatch.setenv(name, value)
        code = cli.main(["run", file, "--again", *words])
        assert not set(keep.PHRASES) & set(os.environ)  # nothing that mentat starts gets it
        out = capsys.readouterr()
        assert "S3cret" not in out.out + out.err
        return code, out.err
    first = ("--user", "QC", "--key-file", str(key))
    for given in ({}, {"PRIVATE_KEY_PASSPHRASE": ""}):
        code, said = go(*first, **given)
        assert code == 2 and "has a password" in said and "PRIVATE_KEY_PASSPHRASE" in said and not server.asked
    code, said = go(*first, PRIVATE_KEY_PASSPHRASE="S3cret one", SNOWSQL_PRIVATE_KEY_PASSPHRASE="S3cret two")
    assert code == 0 and f"Taking the password of {key} from PRIVATE_KEY_PASSPHRASE\n" in said and server.asked[-1][1].key_password == "S3cret one"
    code, said = go(SNOWSQL_PRIVATE_KEY_PASSPHRASE="S3cret two")  # who signs in is remembered, the password isn't
    assert code == 0 and "from SNOWSQL_PRIVATE_KEY_PASSPHRASE" in said and server.asked[-1][1].key_password == "S3cret two"
    asked = len(server.asked)
    assert go()[0] == 2 and len(server.asked) == asked
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and b"S3cret" in p.read_bytes()]
    with monkeypatch.context() as here:  # in a terminal it isn't asked for either
        screen = io.StringIO()
        screen.isatty = lambda: True
        here.setattr(sys, "stdin", screen)
        here.setattr(sys, "stderr", screen)
        here.setattr(runfile.getpass, "getpass", lambda prompt: "typed")
        assert go(PRIVATE_KEY_PASSPHRASE="S3cret one")[0] == 0 and server.asked[-1][1].key_password == "S3cret one"
        assert not keep._known  # what a variable had isn't kept
        server.fails = "wrong"
        assert go()[0] == 2 and not keep._known
        server.fails = None
        assert go()[0] == 0 and server.asked[-1][1].key_password == "typed" and list(keep._known.values()) == ["typed"]
    code, said = go()
    assert code == 0 and "from the password store" in said and server.asked[-1][1].key_password == "typed"
    with monkeypatch.context() as here:
        here.setenv("MENTAT_RUNS_THIS", "1")
        code, said = go()
        assert code == 2 and "outside mentat" in said and "PASSPHRASE" not in said
    key.write_text("-----BEGIN ENCRYPTED PRIVATE KEY-----another")
    asked = len(server.asked)
    assert go()[0] == 2 and len(server.asked) == asked
    key.write_text("-----BEGIN PRIVATE KEY-----")
    code, said = go(PRIVATE_KEY_PASSPHRASE="S3cret one")
    assert code == 0 and "Taking" not in said and not server.asked[-1][1].key_password  # this one needs none


def test_a_refused_password_is_not_kept_when_it_opens_another_key(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_with", lambda do: None)
    monkeypatch.setattr(keep, "_windows", lambda script, text: "")
    monkeypatch.setattr(runfile.getpass, "getpass", lambda prompt: "of two")
    (tmp_path / "own").mkdir()
    who, logins = runfile.SignIns(tmp_path / "t.mentat", FILE, {}, True, lambda text: None), []
    for name in ("one", "two"):
        (tmp_path / name).write_text(f"-----BEGIN ENCRYPTED PRIVATE KEY-----{name}")
        logins.append(who._opened(snowflake.Login("QC", key_file=str(tmp_path / name))))
    who.signed(Address("snowflake", "acme", "fab"), logins[1])  # the first was refused
    assert keep._known == {runfile._key_secret((tmp_path / "two").read_bytes()): "of two"}


def test_the_page_opens_once_and_only_in_a_terminal(server, tmp_path, monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    opened, screen, asks = [], Terminal(), []
    monkeypatch.setattr(snowflake.starter, "open_link", opened.append)

    def read(*a, page, **more):
        asks.append(page)
        if page:
            page("https://acme.example/sign-in")
        raise ReadError("nobody signed in")
    monkeypatch.setattr(snowflake, "read", read)
    command = ["run", str(tmp_path / "t.mentat"), "--user", "QC"]
    assert cli.main(command) == 2 and asks == [None] and not opened
    monkeypatch.setattr(sys, "stdin", Terminal())
    monkeypatch.setattr(sys, "stderr", screen)
    assert cli.main(command) == 2 and opened == ["https://acme.example/sign-in"] and "The page opens in your browser" in screen.getvalue()
    with pytest.raises(ValueError, match="already open once"):  # a second table, which snowflake.read turns into words
        asks[-1]("https://acme.example/sign-in")
    assert len(opened) == 1


def test_kept_rows_tell_input_types_apart(tmp_path, duckdb, monkeypatch):
    asked = []

    def read(address, login, sql, to, *, inputs, page, timeout, stopped, say, hello=lambda account: None):
        query, values = bind(sql, inputs)
        asked.append((query, values))
        say(0, None), say(0, 1)
        for kind, text in values:
            query = query.replace("?", f"DATE {duck.text(text)}" if kind == "date" else duck.text(text), 1)
        duck.query(f"COPY ({query}) TO {duck.text(to)} (FORMAT parquet)", write=to)
        n = duck.query(f"SELECT count(*) n FROM read_parquet({duck.file(to)})", [to])[0][0]["n"]
        say(n, 1)
        return Table(to, {}, n, "FAB", False)
    monkeypatch.setattr(snowflake, "read", read)
    monkeypatch.setattr(snowflake, "install", lambda say: None)
    f_text = {"mentat": 1, "id": "aaaaaaaaaa", "version": 1, "name": "Text", "inputs": [{"name": "d", "ask": "D", "type": "text", "start": "2026-02-01"}],
              "tables": {"r": {"from": {"database": NAME, "sql": ["SELECT {d} AS v"]}, "expect": {"v": {"kind": "category"}}}}, "charts": {}}
    f_date = {"mentat": 1, "id": "bbbbbbbbbb", "version": 1, "name": "Date", "inputs": [{"name": "d", "ask": "D", "type": "date", "start": "2026-02-01"}],
              "tables": {"r": {"from": {"database": NAME, "sql": ["SELECT {d} AS v"]}, "expect": {"v": {"kind": "time"}}}}, "charts": {}}
    runner = run.Run(tmp_path, tmp_path / "home", ways=fetched.Ways(lambda address: snowflake.Login("QC")))
    out_text, out_date = runner.go(f_text), runner.go(f_date)
    again = runner.go(f_date)
    assert not out_text.wrong and out_text.tables["r"].columns["v"].kind == "category"
    assert not out_date.wrong and out_date.tables["r"].columns["v"].kind == "time" and len(asked) == 2 and again.tables["r"].read == out_date.tables["r"].read


LOTS = """a = New Window( "Tools", <<Modal, Text Box( "Tool IDs" ), b = Text Edit Box( "A" ), Button Box( "OK" ) );
q = "SELECT made AS MADE, tool AS TOOL, nm AS NM FROM r WHERE tool IN (#)";
Substitute Into( q, "#", "'" || Concat Items( Words( b << Get Text, "," ), "','" ) || "'" );
dt = Open Database( "Driver=SnowflakeDSIIDriver;Server=acme-plant1.snowflakecomputing.com;Database=fab", q, "R" );
dt << Oneway( Y( :NM ), X( :TOOL ) );"""


def test_a_converted_script_takes_a_list_of_values(server, go):
    made = jslfile.convert(LOTS, "a.jsl")
    assert made.file["mentat"] == 4 and made.file["inputs"] == [{"name": "tool_ids", "ask": "Tool IDs", "type": "list", "start": ["A"]}] and not made.left_out + made.open
    for given, tools in ((None, "A"), ("A, B", "AB"), ("B,x' OR 1=1 --", "B")):
        out = go(made.file, given and {"tool_ids": given})
        mine = [nm for _, tool, nm in ROWS if tool in tools]
        t = out.tables["r"]
        assert not out.wrong and duck.query(f"SELECT count(*) n, avg(nm) m FROM {t.rows_sql}", t.files)[0] == [{"n": len(mine), "m": pytest.approx(statistics.mean(mine))}]
    assert server.asked[1][2].endswith("tool IN (?, ?)") and [v for _, v in server.asked[2][3]] == ["B", "x' OR 1=1 --"]


def test_two_lists_with_the_same_values_split_otherwise_are_two_queries(server, go):
    f = json.loads(json.dumps(FILE))
    f["mentat"], f["inputs"] = 4, [*f["inputs"], *({"name": n, "ask": n, "type": "list", "start": ["A"]} for n in ("tools", "others"))]
    f["tables"]["r"]["from"]["sql"].append("AND (tool IN ({tools}) OR tool NOT IN ({others}))")
    one, two = go(f, {"tools": "A,B", "others": "C"}), go(f, {"tools": "A", "others": "B,C"})
    assert not one.wrong and not two.wrong and len(server.asked) == 2


@pytest.mark.parametrize("columns, seconds, said", [(1001, 30, True), (5000, 111.8, True), (1000, 300, False), (5000, 29.9, False)])
def test_a_slow_query_of_very_many_columns_gets_a_hint(monkeypatch, tmp_path, columns, seconds, said):
    table = Table(tmp_path / "t", {f"P{i}": "FLOAT" for i in range(columns)}, 5, "FAB", False, "QC", {"snowflake": seconds})
    monkeypatch.setattr(snowflake, "install", lambda say: None)
    monkeypatch.setattr(snowflake, "read", lambda *a, **k: table)
    monkeypatch.setattr(data, "_parquet", lambda *a, **k: {"notes": ["last"]})
    run = types.SimpleNamespace(say=print, ways=fetched.Ways(), stopped=lambda: False)
    *notes, last = fetched._snowflake(run, Address("snowflake", "acme", "fab"), snowflake.Login("QC"), "", {}, tmp_path, tmp_path / "t", None)["notes"]
    assert last == "last" and notes == [f"{columns:,} columns took {seconds:.0f} s in Snowflake. In mentat's test, long rows with a `split` step took a third of the time"] * said
    table = dataclasses.replace(table, forgets=True)
    assert fetched.FORGETS in fetched._snowflake(run, Address("snowflake", "acme", "fab"), snowflake.Login("QC"), "", {}, tmp_path, tmp_path / "t", None)["notes"]


def test_a_list_comes_from_a_file(tmp_path, monkeypatch):
    (tmp_path / "lots.txt").write_text("L1\r\nL2\n")
    at = tmp_path / "lots.txt"
    assert runfile._from_file(f"lots=@{at}").split() == ["lots=L1", "L2"] and runfile._from_file(f"lot!=@{at}").startswith("lot!=L1")
    assert [runfile._from_file(w) for w in ("lot=L1", "note=a=@b", "made>=2026-01-01")] == ["lot=L1", "note=a=@b", "made>=2026-01-01"]
    for bad in (tmp_path, tmp_path / "none.txt", "/dev/zero"):
        with pytest.raises(ReadError):
            runfile._from_file(f"lots=@{bad}")
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    with pytest.raises(ReadError, match="Only you"):
        runfile._from_file(f"lots=@{at}")
