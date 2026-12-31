"""One mentat file that joins Snowflake with SQL Server (tests/fixtures/analysis/two-databases.mentat), run by `mentat run`: a real SQL Server, and
Snowflake's real driver against a stand-in. Made-up lots, and what has to come out is worked out from them in plain Python. Run by .github/workflows/sqlserver.yml.

  PYTHONPATH=src SA_PASSWORD=... uv run --with 'fakesnow[server]==0.15.1' python tests/two_databases_check.py localhost,14333"""
import contextlib
import datetime
import io
import json
import os
import random
import statistics
import sys
import time

import pytds
from snowflake_check import HERE, Path, Terminal, asked, failed, say, standing

from mentat import cli
from mentat.erg import fetched, keep, run, runfile, snowflake, sqlfetch, sqlserver, sqltls
from mentat.erg.address import read as address

FILE = Path(__file__).with_name("fixtures") / "analysis/two-databases.mentat"
SECRET, SINCE = f"Aa1-{random.SystemRandom().getrandbits(64):x}", datetime.datetime(2026, 10, 1)
dice = random.Random(7)
LOTS = [f"L{i:05}" for i in range(6000)]
START = {lot: datetime.datetime(2026, 9, 25) + datetime.timedelta(minutes=20 * i) for i, lot in enumerate(LOTS)}
RUNS = [(lot.lower() if i % 7 == 0 else lot, f"ETCH0{i % 3}", START[lot], START[lot] - datetime.timedelta(hours=i * 5 % 240)) for i, lot in enumerate(LOTS) if i % 11]
NM = [(f" {lot}" if i % 13 == 0 else lot, "AB"[i % 2], START[lot] + datetime.timedelta(hours=9), round(100 + i % 3 + i * 5 % 240 / 50 + dice.random(), 3)) for i, lot in enumerate(LOTS) if i % 17]


def values(rows):
    """Rows as SQL, a thousand at a time."""
    for i in range(0, len(rows), 1000):
        yield ", ".join("(" + ", ".join(str(v) if isinstance(v, float) else f"'{v:%Y-%m-%dT%H:%M:%S}'" if isinstance(v, datetime.datetime) else f"'{v}'" for v in row) + ")" for row in rows[i:i + 1000])


def fill(server):
    """The tables of the SQL Server, and a user who can only read them. Gives the fingerprint of its certificate."""
    host, _, port = server.partition(",")
    try:
        sqlserver._connect(address(f"sqlserver://{server}/master").address, "sa", os.environ["SA_PASSWORD"], "")
    except sqltls.Unknown as e:
        proof = e.fingerprint
    with pytds.connect(host, "master", "sa", os.environ["SA_PASSWORD"], port=int(port), cafile=f"{server} {proof}", autocommit=True) as c, c.cursor() as ask:
        for sql in ("DROP DATABASE IF EXISTS FabTwo", "IF SUSER_ID('two') IS NOT NULL DROP LOGIN two", "CREATE DATABASE FabTwo", "USE FabTwo", "CREATE TABLE etch_runs (lot char(12), tool varchar(10), started datetime2(0), cleaned datetime)",
                    *(f"INSERT etch_runs VALUES {some}" for some in values(RUNS)), f"CREATE LOGIN two WITH PASSWORD = '{SECRET}'", "CREATE USER two FOR LOGIN two", "ALTER ROLE db_datareader ADD MEMBER two"):
            ask.execute(sql)
    return proof


def mentat(path, *words, answers=""):
    runfile.getpass.getpass = lambda prompt: SECRET
    out, err, sys.stdin = io.StringIO(), Terminal(), Terminal(answers)
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["run", str(path), *words])
    return code, out.getvalue(), err.getvalue()


def main(server, proof):
    text = FILE.read_text().replace("sqlserver/fab-sql01/fab", f"sqlserver/{server}/fabtwo").replace("snowflake/acme-plant1/fab", "snowflake/fakesnow/fab")
    path = HERE / "two.mentat"
    path.write_text(text)
    key = str(HERE / "user.p8")
    code, _, err = mentat(path, "--user", "two")
    say(code == 2 and "Leave it out" in err, "one --user for two databases is refused", err[-200:])
    began = time.monotonic()
    code, out, err = mentat(path, "--key-file", key, answers="two\ny\nQC\n" if text.index('"runs"') < text.index('"measured"') else "QC\ntwo\ny\n")
    say(code == 0 and err.count("type your user name") == 2 and "etch_runs" in err and "FROM thickness" in err, "each database is asked for in turn, then the file runs", f"{time.monotonic() - began:.1f} s {err[-600:] if code else ''}")
    kept = json.loads((HERE / "own/mentat/databases.json").read_text())
    say(kept == {f"sqlserver/{server}/fabtwo": {"user": "two", "certificate": proof}, "snowflake/fakesnow/fab": {"user": "QC", "key_file": key}}, "what is remembered", str(kept))
    say(f"sqlserver/{server}/fabtwo (" in out and "snowflake/fakesnow/fab (" in out, "the line under a chart names both")
    before = len(asked)
    first, (code, _, err) = out + err, mentat(path)
    say(code == 0 and err.count("Using the rows of") == 2 and len(asked) == before, "a second run fetches nothing", err[-300:])

    def who(a):
        return snowflake.Login("QC", key_file=key) if a.kind == "snowflake" else sqlfetch.Login("two", certificate=proof, password=SECRET)
    got = run.Run(HERE, ways=fetched.Ways(who)).go(json.loads(text), picture=True)
    say(not got.wrong, "no part failed", str(got.wrong))
    runs = {lot.strip().upper(): (tool, (start - clean).total_seconds() / 86400) for lot, tool, start, clean in RUNS if start >= SINCE}
    nm = [(lot.strip().upper(), y) for lot, _, at, y in NM if at >= SINCE]
    by_tool = {}
    for lot, y in nm:
        if lot in runs:
            by_tool.setdefault(runs[lot][0], []).append(y)
    boxes = {b["name"]: [*b["box"], b["n"]] for b in got.charts["by_tool"].plot["boxes"]}
    want = {t: [min(v), *statistics.quantiles(v, n=4, method="inclusive"), max(v), len(v)] for t, v in by_tool.items()}
    say(set(boxes) == set(want) and all(abs(a - b) < 1e-6 for t in want for a, b in zip(boxes[t], want[t])), "thickness by etcher is what Python says", f"{boxes} {want}")
    together = got.tables["both"]
    ages = fetched.duck.query(f"SELECT sum(days_since_clean * nm)::DOUBLE s, count(*) n FROM {together.rows_sql}", together.files)[0][0]
    mine = [runs[lot][1] * y for lot, y in nm if lot in runs]
    say(ages["n"] == len(mine) and abs(ages["s"] - sum(mine)) < 1e-3, "each lot has the days of its own run", f"{ages} {len(mine)} {sum(mine)}")
    alone, unused = sum(lot not in runs for lot, _ in nm), len(set(runs) - {lot for lot, _ in nm})
    say(any(f"{alone:,} of {len(nm):,} rows found no partner in runs and were dropped, and {unused:,} rows of runs weren't used" in s for s in got.said["both"]), "lots without a partner are counted aloud", f"{got.said['both']} {alone} {unused}")
    down = json.loads(text.replace(f"sqlserver/{server}/", "sqlserver/localhost,1/"))
    got = run.Run(HERE, ways=fetched.Ways(who)).go(down)
    say(set(got.charts) == {"by_product"} and "localhost,1 doesn't answer" in got.wrong["charts/by_tool"], "one database down: the chart that needs only the other still comes", str(got.wrong))
    left = [p for p in HERE.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes()]
    say(not left and SECRET not in first + err, "the password is in no file", str(left))


if __name__ == "__main__":
    found = fill(sys.argv[1])
    with standing("CREATE TABLE FAB.PUBLIC.THICKNESS (lot varchar, product varchar, measured timestamp_ntz, nm number(9,3))", *(f"INSERT INTO FAB.PUBLIC.THICKNESS VALUES {some}" for some in values(NM))):
        keep._known.clear()
        main(sys.argv[1], found)
    print(f"{len(failed)} failed" if failed else "all passed")
    sys.exit(bool(failed))
