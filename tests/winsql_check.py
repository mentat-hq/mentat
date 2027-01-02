"""A real SQL Server read as the Windows user, from WSL (src/mentat/erg/winsql.py), the check that a person runs (wincheck.py), and the ODBC sources that lead to it (odbc.py). Run by .github/workflows/wsl-sql.yml with made-up data.

  PYTHONPATH=src python3 tests/winsql_check.py SERVER WINDOWS_ACCOUNT | --limited"""
import argparse
import contextlib
import csv
import datetime
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from decimal import Decimal, getcontext
from pathlib import Path

from mentat.erg import odbc, runfile, wincheck, winsql
from mentat.erg.address import read as address
from mentat.erg.readonly import ReadError

TO, failed = Path(tempfile.mkdtemp()) / "rows.csv", []
getcontext().prec = 60
LONG = "SELECT SUM(SQRT(a.yield * b.yield + 1e9)) n FROM lots a, lots b"
ODD = {"CAST(12.5 AS decimal(38,30))": "12.500000000000000000000000000000", "CAST('-99999999999999999999999999999999999.99' AS decimal(38,2))": "-99999999999999999999999999999999999.99",
       "CAST(-0.05 AS decimal(5,2))": "-0.05", "CAST(1.5 AS money)": "1.5000", "CAST(0.1 AS real)": "0.1", "CAST(0.1 AS float)": "0.10000000000000001",
       "CAST('2026-12-30 10:11:12.1234567 +05:30' AS datetimeoffset)": "2026-12-30 10:11:12.1234567+05:30", "CAST('2026-12-30T10:11:12.123' AS datetime)": "2026-12-30 10:11:12.123",
       "CAST('0001-01-01' AS date)": "0001-01-01", "CAST('23:59:59.5' AS time(7))": "23:59:59.5000000", "CAST('00:00' AS time(0))": "00:00:00", "0x01FF": "0x01ff",
       "CAST(1 AS bit)": "1", "CAST(NULL AS bit)": "", "CAST(NULL AS varbinary(3))": "", "N'晶\"圆\",'": '晶"圆",', "N'😀'+NCHAR(13)+NCHAR(10)+N'\\N'": "😀\r\n\\N", "N'NULL {0}'": "NULL {0}"}


def say(ok, name, detail=""):
    print("PASS" if ok else "FAIL", name, detail, flush=True)
    if not ok:
        failed.append(name)


def refused(name, kind, words, where, sql="SELECT 1 a", **options):
    start = time.monotonic()
    try:
        said = winsql.read(where, sql, TO, **options)
    except ReadError as e:
        said = e
    say(type(said) is kind and words in str(said), name, f"{time.monotonic() - start:.0f} s, {type(said).__name__}: {said}")


def rows(where, sql, **inputs):
    start = time.monotonic()
    table = winsql.read(where, sql, TO, unproven=True, inputs=inputs)
    took = time.monotonic() - start
    with TO.open(newline="", encoding="utf-8") as f:
        return table, list(csv.reader(f))[1:], f"{took:.1f} s, {TO.stat().st_size / 1e6:.0f} MB"


def helpers():
    seen = subprocess.run([winsql._powershell(), "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"],
                          check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace").stdout
    return seen.count("winsql.py starts it")


def real(server, account):
    where = address(f"sqlserver://{server}/FabDemo").address
    refused("a certificate that nobody vouches for", winsql.Unproven, "can't prove", where)
    table, got, took = rows(where, f"SELECT {', '.join(f'{sql} c{i}' for i, sql in enumerate(ODD))} FROM (SELECT 1 x UNION ALL SELECT 2) t")
    say(table.account.lower() == account.lower(), "the database reports the Windows user", table.account)
    say(got == [list(ODD.values())] * 2, "odd values", f"{took} {[(a, b) for a, b in zip(got[0], ODD.values()) if a != b]}")
    odd, days = "x'; DROP TABLE lots--{0}", [datetime.date(1901, 2, 1), datetime.date(1901, 12, 31)]
    _, got, took = rows(where, "SELECT @odd a, @wide b, @moment c, @x d, COUNT(*) e, MIN(made) f, MAX(made) g, @stmt h, @params i, @p0 j FROM lots WHERE made BETWEEN @from AND @to AND id NOT IN (@ids)",
                        odd=odd, wide="晶\"😀", moment=datetime.datetime(2026, 2, 1, 9, 5), x=5.2, stmt="SELECT 99 z", params="", p0="p", ids=list(range(1, 1991)), **{"from": days[0], "to": days[1]})
    _, [[want]], _ = rows(where, "SELECT COUNT(*) n FROM lots WHERE made BETWEEN '19010201' AND '19011231' AND id > 1990")
    say(int(want) > 3000 and got == [[odd, "晶\"😀", "2026-02-01 09:05:00", "5.2", want, *map(str, days), "SELECT 99 z", "", "p"]], "inputs arrive as they are", f"{took} {got} {want}")
    many = [f"L{i}" for i in range(99_990)] + ["晶", "it's <&\">", *map(str, range(8))]
    _, got, took = rows(where, "SELECT COUNT(*) n FROM (VALUES (N'l7'), (N'晶'), (N'it''s <&\">'), (N'x'), (N'3')) t(v) WHERE v IN (@many) AND v IN (@many)", many=many)
    say(got == [["4"]], "a list of 100,000", f"{took} {got}")
    _, [want], _ = rows(where, """SELECT COUNT_BIG(*) a, SUM(CAST(big AS decimal(38,0))) b, SUM(CAST(id AS decimal(10,0)) * dose) c, SUM(CAST(DATEDIFF(day, '1900-01-01', made) AS bigint)) d,
        SUM(CAST(DATALENGTH(note) AS bigint)) e, SUM(CAST(ok AS bigint)) f, COUNT(note) g, COUNT(yield) h FROM lots""")
    _, got, took = rows(where, "SELECT id, big, dose, yield, made, stamp, shift, ISNULL(note, '?none') note, ok FROM lots")
    first = datetime.date(1900, 1, 1).toordinal()
    have = [len(got), sum(int(r[1] or 0) for r in got), sum(int(r[0]) * Decimal(r[2] or 0) for r in got), sum(datetime.date.fromisoformat(r[4]).toordinal() - first for r in got if r[4]),
            sum(len(r[7].encode("utf-16-le")) for r in got if r[7] != "?none"), sum(int(r[8] or 0) for r in got), sum(r[7] != "?none" for r in got), sum(bool(r[3]) for r in got)]
    say([Decimal(w) for w in want] == have, "1 million rows add up to the server's own numbers", f"{took} {want if [Decimal(w) for w in want] != have else ''}")
    wide = ", ".join(f"{('dose', 'yield', 'big', 'id')[i % 4]} c{i}" for i in range(100))
    say(len(rows(where, f"SELECT TOP 100000 {wide} FROM lots")[1]) == 100000, "100 columns, 100,000 rows", rows(where, f"SELECT TOP 100000 {wide} FROM lots")[2])
    refused("a table that isn't there", ReadError, "no table nope", where, "SELECT a FROM nope", unproven=True)
    refused("a database that isn't there", ReadError, "Your Windows account can't open Nope", address(f"sqlserver://{server}/Nope").address, unproven=True)
    refused("a server that isn't there", ReadError, "doesn't answer", address("sqlserver://nowhere.invalid/FabDemo").address)
    refused("a query that takes too long", ReadError, "took over", where, LONG, timeout=5, unproven=True)
    say(not helpers(), "nothing goes on in Windows after that")
    p = subprocess.Popen([sys.executable, "-c", f"from mentat.erg import winsql, address; winsql.read(address.read('sqlserver://{server}/FabDemo').address, {LONG!r}, winsql.Path({str(TO)!r}), unproven=True)"])
    time.sleep(6)
    before = helpers()
    p.kill()
    p.wait()
    time.sleep(3)
    say((before, helpers()) == (1, 0), "nor after mentat was killed", str(before))
    _, [[left]], _ = rows(where, "SELECT COUNT(*) n FROM sys.dm_exec_sessions WHERE program_name = 'mentat' AND session_id <> @@SPID")
    say(left == "0", "nor on the server", left)
    with socket.create_server((subprocess.check_output(["hostname", "-I"], text=True).split()[0], 0)) as silent:  # it takes the call and never says a word, so the sign-in hangs
        here = "{}:{}".format(*silent.getsockname())
        p = subprocess.Popen([sys.executable, "-c", f"from mentat.erg import winsql, address; winsql.read(address.read('sqlserver://{here}/FabDemo').address, 'SELECT 1 a', winsql.Path({str(TO)!r}))"])
        silent.settimeout(12)
        call = silent.accept()[0]
        before = helpers()
        p.kill()
        p.wait()
        time.sleep(2)
        say((before, helpers()) == (1, 0), "nor after mentat was killed while it signs in", str(before))
        call.close()
    by_source(server, account)
    analysis(where, account)


class Terminal(io.StringIO):
    def isatty(self):
        return True


def analysis(where, account):
    """`mentat run` on a mentat file whose table is on that server."""
    folder = TO.parent
    os.environ["XDG_DATA_HOME"] = str(folder / "own")
    f = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "Yield", "inputs": [{"name": "since", "ask": "Since", "type": "date", "start": "1990-01-01"}],
         "tables": {"r": {"from": {"database": where.name, "sql": ["SELECT made, ok, dose, note, stamp, big FROM lots", "WHERE made >= {since}"]},
                          "expect": {"made": {"kind": "time"}, "ok": {"kind": "category"}, "dose": {"kind": "number"}, "note": {"kind": "category"}, "stamp": {"kind": "time"}, "big": {"kind": "number"}}}},
         "charts": {"box": {"title": "By ok", "table": "r", "chart": {"chart": "compare", "y": "dose", "group": "ok"}}}}
    (folder / "t.mentat").write_text(json.dumps(f))

    def go(answers, **options):
        out, err, sys.stdin = io.StringIO(), Terminal(), Terminal(answers)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runfile.command(argparse.Namespace(**{k: None for k in runfile.OPTIONS} | {"file": str(folder / "t.mentat"), "inputs": [], "only": [], "chart": None, "again": False, "last": False} | options))
        return code, out.getvalue(), err.getvalue()
    kept = folder / "own/mentat/databases.json"
    code, _, err = go("n\n")
    say(code == 2 and "FROM lots" in err and "Nobody signed in" in err and not kept.exists(), "mentat run: without a yes nobody signs in", err[-300:])
    start = time.monotonic()
    code, out, err = go("y\ny\n")
    _, [[want, mean]], _ = rows(where, "SELECT COUNT(*) n, AVG(IIF(ok = 1, dose, NULL)) m FROM lots WHERE made >= '19900101'")
    shown = [line for line in out.splitlines() if line.startswith("| 1 |")]
    say(code == 0 and f"{int(want):,} rows." in out and "rows so far" in err, "mentat run: rows to a chart, after a yes to the server and one to its certificate", f"{time.monotonic() - start:.0f} s, {want} rows {err[-400:] if code else ''}")
    say(any(f"| {float(mean):,.0f} |" in line for line in shown), "its mean is the server's", f"{mean} {shown}")
    said = json.loads(kept.read_text()) if kept.exists() else {}
    say(said.get(where.name, {}).get("account", "").lower() == account.lower() and "can't prove" in said[where.name].get("unproven", ""), "what is remembered", str(said))
    code, _, err = go("")
    say(code == 0 and "Using the rows" in err, "a second run fetches nothing and asks nothing", err[-200:])
    code, _, err = go("", again=True)
    say(code == 0 and "still can't prove" in err, "read anew without a question, and it says what was accepted", err[-300:])
    os.environ["MENTAT_RUNS_THIS"] = "1"
    say(go("y\ny\n", again=True)[0] == 2, "no command that mentat runs signs in")
    del os.environ["MENTAT_RUNS_THIS"]


def by_source(server, account):
    say(winsql.account().lower() == account.lower(), "Windows says who is signed in", winsql.account())
    known = odbc._sources()
    say({"Access", "By password", "Fab Demo", "No database"} <= {s.name for s in known}, "ODBC sources are listed", str(known))
    say(odbc.look_up("fab demo").address() == address(f"sqlserver://{server}/FabDemo").address, "the person's own source counts before the computer's")
    for name, words in (("Access", "isn't Microsoft's driver"), ("By password", "another way"), ("No database", "names no database")):
        try:
            said = odbc.look_up(name).address()
        except ReadError as e:
            said = e
        say(words in str(said), f"refused: {name}", str(said))
    for where in (f"{server}/FabDemo", "Fab Demo"):
        asked = []
        got = list(wincheck.check(where, lambda question, asked=asked: not asked.append(question)))
        say([yes for yes, _ in got] == [True] * 4 and len(asked) == 2, f"the check of {where}", f"{got} {asked}")
    got = list(wincheck.check(f"{server}/FabDemo", lambda question: False))
    say([yes for yes, _ in got] == [True, True, False, None], "without a yes nobody signs in", str(got[2:]))


if sys.argv[1] == "--limited":
    got = list(wincheck.check("x/y", lambda question: True))
    say([yes for yes, _ in got] == [True, False, None, None], "the check when PowerShell is restricted", str(got))
    refused("restricted PowerShell is noticed", winsql.Restricted, "restricted on this computer", address("sqlserver://x/y").address)
else:
    real(*sys.argv[1:])
sys.exit(bool(failed))
