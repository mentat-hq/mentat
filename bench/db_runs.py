"""The free check behind the SQL Server example run: made-up plants on a real SQL Server, read with sqlcmd, no model. (rule written Dec 26 2026, before the first full run)

    docker run -d -e ACCEPT_EULA=Y -e MSSQL_SA_PASSWORD=... -p 127.0.0.1:1433:1433 mcr.microsoft.com/mssql/server:2025-latest
    SQLCMDPASSWORD=... python bench/db_runs.py 127.0.0.1 [--sqlcmd PATH] [--erg SRC]

It needs a sqlcmd program and mentat's search for a bad machine (src/mentat/erg/search.py; --erg names another checkout's src folder that has it).

Ten files like those of bench/ladder/data-demo.py, as two tables. In seven a machine makes softer tablets the whole time, in three none does.
The user first asks for the wrong column, hardness_n + offset_old_n, and then corrects it to hardness_n + offset_n. The old offset hides the bad
machine, or, in a file without one, makes a good machine look bad. So a correction that isn't carried through gives a wrong answer.
- A file counts as right if the corrected column names the bad machine and nothing else, or nothing where there is none; the wrong column names
  nothing, or the good machine where there is no bad one; every batch came through with its last test, also the one tested twice while the clock
  went back; and the dryer's dates, which start with the day, were read so.
- 9 of 10 right: pass, mentat's own way to read from a database comes next. The second miss ends it: fail.

Result, Dec 26 2026, files 300 to 309, SQL Server 2025 and the search of commit 8fde57a2: pass, 10 of 10 right.
"""
import argparse
import csv
import datetime
import os
import random
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

DEMO = runpy.run_path(str(Path(__file__).parent / "ladder/data-demo.py"))
FIRST, FILES, NEED = 300, 10, 9
PLANT = ZoneInfo("America/New_York")
BACK = "2026-11-01 06:20"  # UTC: 01:20 at the plant, 36 minutes after 01:44
QUERY = """SELECT b.*, q.tested_at, q.hardness_n, q.offset_old_n, q.offset_n, q.note
FROM dbo.batches b JOIN dbo.qc_tests q ON q.batch_id = b.batch_id
WHERE b.press_date >= '2026-08-01';
"""
TABLES = """DROP TABLE IF EXISTS dbo.batches, dbo.qc_tests;
CREATE TABLE dbo.batches (batch_id varchar(10) PRIMARY KEY, strength varchar(10), granulator varchar(4), dryer varchar(4), press varchar(4), coater varchar(4),
  granulator_date datetime2(0), dryer_date varchar(20), press_date datetime2(0), coater_date datetime2(0));
CREATE TABLE dbo.qc_tests (batch_id varchar(10), tested_at datetimeoffset(0), hardness_n decimal(5,1), offset_old_n decimal(4,1), offset_n decimal(4,1), note nvarchar(80));
"""


def make(seed):
    """(batches, tests, the bad machine or "", the innocent one with the lowest average, the good one that the old offset makes look bad or "")"""
    rows, bad, busy = DEMO["make"](seed)
    r = random.Random(f"db-runs {seed}")
    steps = list(DEMO["STEPS"])
    trap = "" if bad else r.choice([f"{s[0].upper()}{k + 1}" for s in steps for k in range(DEMO["STEPS"][s]) if f"{s[0].upper()}{k + 1}" != busy])
    turn = min(range(len(rows)), key=lambda i: abs(_local(rows[i]["test_date"]) - _local(BACK)))  # the batch tested nearest to the hour that comes twice
    batches, tests, again = [], [], {turn, *r.sample([i for i in range(len(rows)) if i != turn], 36)}
    for i, x in enumerate(rows):
        at = {s: _local(x[f"{s}_date"]) for s in steps}
        batches.append([x["batch"], x["strength"], *(x[s] for s in steps),
                        *(f"{at[s]:%d/%m/%Y %H:%M}" if s == "dryer" else f"{at[s]:%Y-%m-%d %H:%M}" for s in steps)])
        now = round(r.uniform(-0.5, 0.5), 1)
        old = now + (7 if bad and bad in x.values() else -7 if trap and trap in x.values() else 0)
        shown = float(x["hardness_n"]) - now  # so that the corrected column is the file's own hardness
        tested = BACK if i == turn else x["test_date"]
        if i in again:
            tests.append([x["batch"], _offset(tested, -0.6 if i == turn else -3), shown - 3 + r.gauss(0, 3), old, now, "first try, repeated"])
        tests.append([x["batch"], _offset(tested, 0), shown, old, now, r.choice(("", "ok", "filler 3, slow"))])
    return batches, tests, bad, busy, trap


def _local(text, hours=0):
    at = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=datetime.UTC) + datetime.timedelta(hours=hours)
    return at.astimezone(PLANT)


def _offset(text, hours):
    return _local(text, hours).isoformat(sep=" ")


def load(batches, tests):
    """The SQL that puts both tables into the database."""
    def one(v):
        return "NULL" if v == "" else f"{v:.1f}" if isinstance(v, float) else "N'" + v.replace("'", "''") + "'"
    return TABLES + "".join(f"INSERT dbo.{name} VALUES ({', '.join(map(one, row))});\n" for name, rows in (("batches", batches), ("qc_tests", tests)) for row in rows)


def cells(text):
    """sqlcmd's answer with -W and a tab as rows: the line of dashes under the names is dropped, and NULL is an empty cell."""
    rows = [line.split("\t") for line in text.splitlines() if line.strip()]
    if len(rows) < 2 or any(set(c) != {"-"} for c in rows[1]):
        raise SystemExit(f"not a table: {text[:200]!r}")
    names, rest = rows[0], rows[2:]
    if any(len(x) != len(names) for x in rest):
        raise SystemExit("a cell holds a tab or a line break")
    return [dict(zip(names, ["" if c == "NULL" else c for c in x], strict=True)) for x in rest]


def last_test(rows):
    """One row per batch, its latest test. The time has an offset, and it changes in November."""
    last = {}
    for x in sorted(rows, key=lambda x: datetime.datetime.fromisoformat(x["tested_at"].replace(" -", "-").replace(" +", "+"))):
        last[x["batch_id"]] = x
    return [last[k] for k in sorted(last)]


def write(rows, offset, path):
    """The table with true_n = hardness_n + `offset`, without the columns that it was made from."""
    out = [{**{k: v for k, v in x.items() if k not in ("hardness_n", "offset_old_n", "offset_n", "note")},
            "true_n": f"{float(x['hardness_n']) + float(x[offset]):.1f}"} for x in rows]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader()
        w.writerows(out)


def verdict(named, wrong, bad, trap, whole, days):
    """What is wrong with one file, or "". `named` and `wrong`: what was blamed with the corrected and with the first column."""
    return ("rows are missing or it isn't the last test" if not whole else "the dryer's dates were misread" if not days
            else f"blamed {' and '.join(named) or 'none'} instead of {bad or 'none'}" if named != ([bad] if bad else [])
            else f"the first column blamed {' and '.join(wrong) or 'none'} instead of {trap or 'none'}" if wrong != ([trap] if trap else []) else "")


def blamed(path, home):
    """(the machine of each step that stands out, whether the dryer's dates were read with the day first)"""
    from mentat.erg import data, duck, layout, search
    t = data.table(path, home)
    def ask(sql):
        return duck.query(sql, t.files)
    found = search.search(t.rows_sql, layout.read(t, ask), "true_n", ask)
    return [_named(f) for f in found.clear()], "dryer_date: read as day, month, year" in t.notes


def _named(find):
    """The machine, and what the search adds: that others go with the same batches, or that it is the harder one."""
    name = find.tools[0].name if find.tools else find.column
    return name + (f" or {', '.join(find.same)}" if find.same else "") + (" (harder)" if find.tools and find.tools[0].gap > 0 else "")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("server")
    p.add_argument("--sqlcmd", default="sqlcmd")
    p.add_argument("--user", default="sa")
    p.add_argument("--erg", default=str(Path(__file__).parents[1] / "src"))
    a = p.parse_args()
    if not os.environ.get("SQLCMDPASSWORD"):
        raise SystemExit("put the password in SQLCMDPASSWORD")
    sys.path.insert(0, a.erg)
    if not (Path(a.erg) / "mentat/erg/search.py").is_file():
        raise SystemExit("mentat's search isn't in this checkout: name one that has it with --erg")
    right = missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        def sql(text, *more):
            (tmp / "q.sql").write_text(text)
            ran = subprocess.run([a.sqlcmd, "-S", a.server, "-U", a.user, "-C", "-b", *more, "-i", str(tmp / "q.sql")], capture_output=True, text=True, timeout=300, check=False)
            if ran.returncode:
                raise SystemExit((ran.stdout + ran.stderr)[-500:])
            return ran.stdout
        sql("IF DB_ID('MentatExample') IS NULL CREATE DATABASE MentatExample;")
        for seed in range(FIRST, FIRST + FILES):
            batches, tests, bad, busy, trap = make(seed)
            sql(load(batches, tests), "-d", "MentatExample")
            got = cells(sql("SET NOCOUNT ON;\n" + QUERY, "-d", "MentatExample", "-W", "-s", "\t"))
            rows = last_test(got)
            whole = len(got) == len(tests) and len(rows) == len(batches) and all("first try" not in x["note"] for x in rows)
            write(rows, "offset_old_n", tmp / f"{seed}-first.csv")
            write(rows, "offset_n", tmp / f"{seed}-corrected.csv")
            wrong, _ = blamed(tmp / f"{seed}-first.csv", tmp / "home")
            named, days = blamed(tmp / f"{seed}-corrected.csv", tmp / "home")
            why = verdict(named, wrong, bad, trap, whole, days)
            right, missed = right + (not why), missed + bool(why)
            print(f"{seed}: planted {bad or 'none'}, looks worst {busy}{f', old offset points at {trap}' if trap else ''}. "
                  f"First column: {', '.join(wrong) or 'none'}. Corrected: {', '.join(named) or 'none'}. {why or 'right'}", flush=True)
            if missed > FILES - NEED:
                break
    print(f"{'Pass' if right >= NEED else 'Fail'}: {right} of {right + missed} right")
    sys.exit(right < NEED)


if __name__ == "__main__":
    main()
