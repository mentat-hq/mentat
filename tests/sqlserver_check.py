"""`mentat run` on a real SQL Server as a database user (src/mentat/erg/sqlfetch.py, sqlserver.py, runfile.py). Made-up data. The numbers are worked out by
SQL Server itself and by plain Python. Run by .github/workflows/sqlserver.yml; the Windows sign-in is in winsql_check.py.

  PYTHONPATH=src SA_PASSWORD=... uv run python tests/sqlserver_check.py localhost,14333"""
import contextlib
import io
import json
import os
import re
import resource
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mentat import cli
from mentat.erg import duck, fetched, keep, run, runfile, sqlfetch, sqlserver, sqltls
from mentat.erg.address import read as address

HERE, failed, LOTS, SECRET = Path(tempfile.mkdtemp()), [], 1_000_000, f"Aa1-{secrets.token_hex(8)}"
SETUP = ["CREATE DATABASE Fab COLLATE Latin1_General_100_CI_AS", "USE Fab", """CREATE TABLE lots (id int PRIMARY KEY, lot char(12) NOT NULL, tool varchar(10) NOT NULL, made datetime2(7) NOT NULL, nm decimal(9,3) NULL, note nvarchar(60) NULL)""",
         f"""INSERT lots SELECT value, CONCAT('L', value), CONCAT('ETCH0', value % 4), DATEADD(minute, value % 43200, '2026-01-01'), IIF(value % 97 = 0, NULL, 100 + (CAST(value AS bigint) * 7919 % 1000) / 100.0 + IIF(value % 4 = 3, 2, 0)),
             CASE value % 5 WHEN 0 THEN NULL WHEN 1 THEN N'' WHEN 2 THEN N'"x",' + NCHAR(13) + NCHAR(10) + N'晶' ELSE N' a ' END FROM GENERATE_SERIES(1, {LOTS})"""]
ODD = {"CAST(200 AS tinyint)": "200", "CAST(-0.05 AS decimal(5,2))": "-0.05", "CAST('99999999999999999999999999999999999999' AS decimal(38,0))": "9" * 38, "CAST(1.5 AS money)": "1.5000", "CAST(0.1 AS real)": "0.1",
       "CAST(1e300 AS float)": "1e+300", "CAST('2026-12-30 23:59:59.9999999' AS datetime2(7))": "2026-12-30 23:59:59.999999", "CAST('2026-12-30 10:11:12.5 +05:30' AS datetimeoffset)": "2026-12-30 04:41:12.5+00",
       "CAST('23:59:59.9999999' AS time(7))": "23:59:59.999999", "CAST('0001-01-01' AS date)": "0001-01-01", "0x01FF": "0x01ff", "CAST(1 AS bit)": "1", "CAST('ab' AS char(9))": "ab", "CAST(N'' AS nvarchar(5))": "",
       "CAST(NULL AS nvarchar(5))": None, "CAST(NULL AS datetime)": None, "CAST('6F9619FF-8B86-D011-B42D-00C04FC964FF' AS uniqueidentifier)": "6f9619ff-8b86-d011-b42d-00c04fc964ff", "N'a\"b,'+NCHAR(10)+N'😀'": "a\"b,\n😀"}


def say(ok, name, detail=""):
    print("PASS" if ok else "FAIL", name, detail, flush=True)
    if not ok:
        failed.append(name)


class Terminal(io.StringIO):
    def isatty(self):
        return True


def mentat(*words, answers="", password="", terminal=True):
    """The command as in a terminal: its exit code, what it printed, and what it said beside that."""
    typed = []

    def getpass(prompt):
        typed.append(prompt)
        return password
    runfile.getpass.getpass = getpass
    out, err = io.StringIO(), Terminal() if terminal else io.StringIO()
    sys.stdin = Terminal(answers) if terminal else io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["run", str(HERE / "t.mentat"), *words])
    return code, out.getvalue(), err.getvalue(), typed


def admin(server):
    """A connection for what mentat itself never does, with the same driver."""
    sys.path.insert(0, str(sqlserver.DRIVER.install()))
    os.environ["MSSQL_PYTHON_NATIVE_PROVIDER"] = "mssql-odbc"
    import mssql_python
    return mssql_python.connect(f"Server=tcp:{server};Database=master;UID=sa;PWD={{{os.environ['SA_PASSWORD']}}};Encrypt=yes;TrustServerCertificate=yes", autocommit=True)


def main(server):
    where = address(f"sqlserver://{server}/Fab").address
    accepted = ""
    try:
        sqltls.server(where)
    except sqltls.Unknown as e:
        accepted = e.fingerprint
    with admin(server) as c, c.cursor() as ask:
        for sql in (*SETUP, f"CREATE LOGIN reader WITH PASSWORD = '{SECRET}'", "CREATE USER reader FOR LOGIN reader", "ALTER ROLE db_datareader ADD MEMBER reader"):
            ask.execute(sql)

        def alone(sql):
            return ask.execute(sql).fetchall()
        real(where, accepted, alone)


def real(where, accepted, alone):
    f = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "Thickness", "inputs": [{"name": "since", "ask": "Since", "type": "date", "start": "2026-01-02"},
                                                                                       {"name": "tool", "ask": "Tool", "type": "choice", "choices": ["all", "ETCH01"], "start": "all", "empty": "all"}],
         "tables": {"r": {"from": {"database": where.name, "sql": ["SELECT lot, made, tool, nm, note", "FROM lots WHERE made >= {since} AND ({tool} IS NULL OR tool = {tool})"]},
                          "expect": {"lot": {"kind": "category"}, "made": {"kind": "time"}, "tool": {"kind": "category"}, "nm": {"kind": "number"}, "note": {"kind": "category"}}}},
         "charts": {"trend": {"title": "Trend", "table": "r", "chart": {"chart": "line", "x": "made", "y": "nm", "per": "day"}}, "box": {"title": "By tool", "table": "r", "chart": {"chart": "compare", "y": "nm", "group": "tool"}}}}
    (HERE / "t.mentat").write_text(json.dumps(f))
    code, _, err, _ = mentat()
    say(code == 2 and "type your user name" in err and "FROM lots" in err, "nobody signs in unasked, and the query is shown", err[-300:])
    code, _, err, _ = mentat("--user", "reader", terminal=False)
    say(code == 2 and "needs the password" in err, "without a terminal no password is asked")
    code, _, err, _ = mentat("--user", "reader", password=SECRET, answers="n\n")
    say(code == 2 and "can't prove" in err and not (HERE / "own/mentat/databases.json").exists(), "a certificate that nobody vouches for, and no", err[-300:])
    code, _, err, _ = mentat("--user", "reader", password="wrong", answers="y\n")
    say(code == 2 and "refuses this user name or password" in err and not (HERE / "own/mentat/databases.json").exists() and not keep._known, "a wrong password", err[-200:])
    began = time.monotonic()
    code, out, err, typed = mentat("--user", "reader", password=SECRET, answers="y\n")
    n = alone("SELECT COUNT(*) FROM lots WHERE made >= '20260102'")[0][0]
    say(code == 0 and f"{n:,} rows." in out and len(typed) == 1 and SECRET not in out + err, f"mentat run: {n:,} rows to two charts", f"{time.monotonic() - began:.1f} s {err[-300:] if code else ''}")
    most, theirs = (resource.getrusage(who).ru_maxrss // 1024 for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    say(most < 200 and theirs < 1500, "memory", f"mentat {most} MB, DuckDB {theirs} MB")
    lines = err.split("\r\x1b[K")
    say(any(x.startswith("Asking ") for x in lines) and any(re.match(r"[\d,]+ rows so far", x) for x in lines), "the line that shows how far it is", " | ".join(lines[4:8] + lines[-4:]))
    kept = json.loads((HERE / "own/mentat/databases.json").read_text())
    say(kept == {where.name: {"user": "reader", "certificate": accepted}}, "what is remembered", str(kept))
    began = time.monotonic()
    code, _, err, typed = mentat()
    say(code == 0 and "Using the rows" in err and "Signing in" not in err and not typed, "a second run fetches nothing", f"{time.monotonic() - began:.1f} s")
    got = run.Run(HERE, ways=fetched.Ways(lambda _: sqlfetch.Login("reader", certificate=accepted, password=SECRET))).go(f, picture=True)
    days = alone("SELECT CONVERT(char(10), made, 23) d, AVG(CAST(nm AS float)) m, COUNT(nm) n FROM lots WHERE made >= '20260102' GROUP BY CONVERT(char(10), made, 23) ORDER BY 1")
    here = got.charts["trend"].rows if "trend" in got.charts else []
    say(len(here) == len(days) == 29 and all(a["x"][:10] == b[0] and abs(a["v"] - b[1]) < 1e-9 and a["n"] == b[2] for a, b in zip(here, days)), "the trend is what the server says", f"{got.wrong} {here[:1]} {days[:1]}")
    values = {}
    for tool, nm in alone("SELECT tool, CAST(nm AS float) FROM lots WHERE made >= '20260102' AND nm IS NOT NULL"):
        values.setdefault(tool, []).append(nm)
    want = {t: [min(v), *statistics.quantiles(v, n=4, method="inclusive"), max(v), len(v)] for t, v in values.items()}
    boxes = {b["name"]: [*b["box"], b["n"]] for b in got.charts["box"].plot["boxes"]} if "box" in got.charts else {}
    say(set(boxes) == set(want) and all(abs(a - b) < 1e-3 for t in want for a, b in zip(boxes[t], want[t])), "the box plot is what Python says", f"{boxes} {want}" if boxes != want else "")
    seen = duck.query(f"SELECT count(*) n, count(note) notes, count(DISTINCT lot) lots, max(length(lot)) longest FROM {got.tables['r'].rows_sql}", got.tables["r"].files)[0][0]
    want = alone("SELECT COUNT(*), COUNT(NULLIF(DATALENGTH(note), 0)), COUNT(DISTINCT lot), MAX(LEN(lot)) FROM lots WHERE made >= '20260102'")[0]
    say(tuple(seen.values()) == tuple(want), "texts: none lost, and no blanks behind a char", f"{seen} {want}")
    one = run.Run(HERE, ways=fetched.Ways(lambda _: sqlfetch.Login("reader", certificate=accepted, password=SECRET))).go(f, {"tool": "ETCH01"}, ["box"])
    say(not one.wrong and one.tables["r"].rows == sum(1 for _ in alone("SELECT id FROM lots WHERE made >= '20260102' AND tool = 'ETCH01'")), "an input that means all, and one value", str(one.wrong))
    odd(where, accepted)
    before = sorted(p.name for p in (HERE / "own/mentat/data").iterdir())

    def leaves(text):  # Ctrl+C in the middle of the rows
        if "so far" in text:
            raise KeyboardInterrupt
    try:
        run.Run(HERE, ways=fetched.Ways(lambda _: sqlfetch.Login("reader", certificate=accepted, password=SECRET), progress=leaves, again=True)).go(f)
        broke = False
    except KeyboardInterrupt:
        broke = True
    say(broke and before == sorted(p.name for p in (HERE / "own/mentat/data").iterdir()), "Ctrl+C leaves nothing behind, and the rows from before stay")
    picked(f, accepted, alone)
    keep._known[runfile._secret(where, "reader")] = "old"
    code, _, err, typed = mentat("--again", password=SECRET)
    say(code == 2 and "refuses" in err and not typed and not keep._known, "a kept password that no longer works is forgotten at once", err[-200:])
    killed(where, accepted, alone)
    left = [p for p in HERE.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes()]
    say(not left, "the password is in no file", str(left))


def picked(f, accepted, alone):
    """Filters before the query: the rows are those that SQL Server itself finds, and only they travel."""
    f = json.loads(json.dumps(f))
    ways = fetched.Ways(lambda _: sqlfetch.Login("reader", certificate=accepted, password=SECRET))

    def rows(picks):
        got = run.Run(HERE, ways=ways).go(f, charts=["box"], picks={"r": picks})
        notes = [n for of in got.said.values() for n in of]
        return got.tables["r"].rows if "r" in got.tables else str(got.wrong), notes
    plain, since = f["tables"]["r"]["from"]["sql"], "FROM lots WHERE made >= '20260102'"
    for picks, where in (([["lot", "in", ["L500000", "l500001", "L7", "L0"]]], "lot IN ('L500000', 'L500001', 'L7')"),
                         ([["lot", "not in", ["L500000", "l500001"]], ["tool", "in", ["etch01"]]], "lot NOT IN ('L500000', 'L500001') AND tool = 'ETCH01'"),
                         ([["lot", "in", [f"l{i * 7}" for i in range(1, 100_001)]]], "id % 7 = 0 AND id <= 700000"), ([["note", "not in", ["", " a ", *(f"晶{i}" for i in range(50_000))]]], "note <> '' AND note <> ' a '"),
                         ([["note", "in", [""]]], "(note IS NULL OR note = '')"), ([["note", "not in", [""]]], "note <> ''"),
                         ([["nm", "<=", "104.25"], ["nm", ">=", "104"]], "nm BETWEEN 104 AND 104.25"), ([["nm", "not in", ["104.25"]]], "(nm IS NULL OR nm <> 104.25)"),
                         ([["made", ">=", "2026-01-10"], ["made", "<=", "2026-01-11"]], "made >= '20260110' AND made < '20260112'")):
        want, (n, notes) = alone(f"SELECT COUNT(*) {since} AND {where}")[0][0], rows(picks)
        say(n == want and not any("filtered here" in x for x in notes), f"filter {str(picks)[:200]}", f"{n} {want} {notes}")
    f["tables"]["r"]["from"]["sql"] = ["WITH a AS (SELECT * FROM lots) SELECT lot, made, tool, nm, note FROM a WHERE made >= {since} AND ({tool} IS NULL OR tool = {tool})"]
    n, notes = rows([["lot", "in", ["L500000", "L500001"]]])
    say(n == alone(f"SELECT COUNT(*) {since} AND lot IN ('L500000', 'L500001')")[0][0] and any("WITH" in x for x in notes), "a query with WITH is read whole and filtered here", f"{n} {notes}")
    f["tables"]["r"]["from"]["sql"] = ["SELECT lot, made, tool, CAST(IIF(id % 2 = 0, 'x', CAST(id AS varchar(9))) AS int) AS nm, note", "FROM lots WHERE id % 2 = 1 AND made >= {since} AND ({tool} IS NULL OR tool = {tool})"]
    n, notes = rows([["nm", "<=", "1500"]])
    say(isinstance(n, int) and n == alone(f"SELECT COUNT(*) {since} AND id % 2 = 1 AND id <= 1500")[0][0], "a query that may fail with a filter around it", f"{n} {notes}")
    f["tables"]["r"]["from"]["sql"] = plain
    code, out, err, _ = mentat("--only", "lot=L500000,L500001", "nm<=200", password=SECRET, terminal=True)
    say(code == 0 and "Only lot = L500000 or L500001 and nm <= 200. 2 rows." in out + err, "mentat run --only", (out + err)[-400:])


def killed(where, accepted, alone):
    """mentat is ended the hard way while the server works: its query must end as well."""
    code = ("import json, sys; from pathlib import Path; from mentat.erg import sqlserver; from mentat.erg.address import read\n"
            "where, secret, accepted, to = json.loads(sys.stdin.readline())\n"
            "sqlserver.read(read(where).address, 'reader', secret, 'SELECT COUNT_BIG(*) n FROM lots a CROSS JOIN lots b WHERE a.nm + b.nm < 0', Path(to), certificate=accepted)")

    def runs(want):
        until = time.monotonic() + 20
        while (there := bool(alone("SELECT 1 FROM sys.dm_exec_requests r JOIN sys.dm_exec_sessions s ON s.session_id = r.session_id WHERE s.login_name = 'reader'"))) != want and time.monotonic() < until:
            time.sleep(0.2)
        return there
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, text=True)
    p.stdin.write(json.dumps([where.name.replace("/", "://", 1), SECRET, accepted, str(HERE / "killed.parquet")]) + "\n")
    p.stdin.flush()
    began = runs(True)
    p.kill()
    p.wait()
    say(began and not runs(False), "if mentat is killed, its query ends too", f"it had begun: {began}")


def odd(where, accepted):
    def rows(sql):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            to = Path(tmp, "t.parquet")
            got, _, notes = sqlfetch.fetch(where, sqlfetch.Login("reader", certificate=accepted, password=SECRET), sql, {}, Path(tmp), to, duck.query, None)
            return got, notes, duck.query(f"SELECT COLUMNS(*)::VARCHAR FROM read_parquet({duck.file(to)})", [to])[0]
    got, notes, (first, second) = rows(f"SELECT {', '.join(f'{sql} c{i}' for i, sql in enumerate(ODD))} FROM (SELECT 1 x UNION ALL SELECT 2) t")
    say(first == second and list(first.values()) == list(ODD.values()) and len(notes) == 1, "odd values", str([(a, b) for a, b in zip(first.values(), ODD.values()) if a != b]))
    for sql, want in (("SELECT MAX(nm) a FROM lots WHERE 1 = 0", [None]), ("SELECT CAST(NULL AS int) a UNION ALL SELECT 7", [None, "7"]), ("SELECT CASE id WHEN 1 THEN N'x' END a FROM lots WHERE id < 3 ORDER BY id", ["x", None]),
                      ("SELECT id a FROM lots WHERE 1 = 0", [])):
        say([r["a"] for r in rows(sql)[2]] == want, f"one column: {want}")
    got, _, back = rows("SELECT REPLICATE(CAST(N'x' AS nvarchar(max)), 3000000) a, 1 b")
    say(got.rows == 1 and len(back[0]["a"]) == 3_000_000, "a text of 3 MB")
    try:
        said = rows("SELECT REPLICATE(CAST('x' AS varchar(max)), 17000000) a, 1 b")
    except sqlfetch.ReadError as e:
        said = str(e)
    say("longer than 16 MB" in str(said)[:200], "one of 17 MB is refused", str(said)[:200])


if __name__ == "__main__":
    os.environ["XDG_DATA_HOME"] = str(HERE / "own")
    keep._with = lambda do: None  # never the store of who runs this
    try:
        main(sys.argv[1])
    finally:
        shutil.rmtree(HERE, ignore_errors=True)
    print(f"{len(failed)} failed" if failed else "all passed")
    sys.exit(bool(failed))
