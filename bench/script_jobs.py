"""The data score's 20 jobs on JMP scripts: ten that open data files and ten that ask a SQL Server, as an engineer writes them.

Each script goes through `mentat convert` and `mentat run`, as a person would type them, and the job counts when every number worked out by pandas and SciPy
stands in what `mentat run` prints, to 4 significant digits. The scripts were written before mentat was tried on them, and a script that fails stays as it is.
Made-up data, from a seed. No model takes part.

    PYTHONPATH=src SA_PASSWORD=... uv run --with scipy==1.16.3 --with pandas==2.3.3 --with statsmodels==0.14.6 --with python-tds==1.17.1 python bench/script_jobs.py SEED [--server localhost,14333] [--show]
"""
import argparse
import os
import pty
import random
import re
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

TOOLS = ("ETCH01", "ETCH02", "CVD03", "CMP04")
LIMIT = 30  # seconds for a command
KINDS = {"lot": "text", "tool": "text", "chamber": "text", "part": "text", "started": "time"}  # every other column is a number
DB = 'dt = Open Database( "DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE=Fab;UID=reader;PWD={password};", "{sql}", "{table}" );\n'


def frames(seed):
    r, t, lots = random.Random(f"script jobs {seed}"), pd.Timestamp("2026-10-01 06:00"), []
    shift = dict(zip(r.sample(TOOLS, 4), (0, 0.4, -0.5, -1.6), strict=True))
    for i in range(400):
        t += pd.Timedelta(r.randint(60, 380), unit="min")
        tool, pressure = r.choice(TOOLS), round(r.gauss(50, 4), 2)
        lots.append({"lot": f"L{30000 + i}", "run_no": i + 1, "started": t, "tool": tool, "chamber": r.choice("AB"), "part": r.choice(("P1", "P2", "P3")),
                     "pressure_mtorr": pressure, "thickness_nm": round(92 + shift[tool] + 0.3 * (pressure - 50) + r.gauss(0, 1.5), 2), "good_dies": r.randint(480, 590), "total_dies": 600})
    lots = pd.DataFrame(lots)
    cd = pd.DataFrame([{"lot": x, "wafer": w, "cd_nm": round(45 + off + r.gauss(0, 0.7), 3), "cd_edge_nm": round(46 + off + r.gauss(0, 0.9), 3)}
                       for x in lots.lot[:60] for off in [r.gauss(0, 0.3)] for w in range(1, 6)])
    return lots, cd


def means(d, by="tool", y="thickness_nm"):
    return list(d.groupby(by)[y].mean())


def imr(y):
    s = 3 * y.diff().abs().mean() / 1.12838
    return [y.mean() - s, y.mean() + s]


def xbar(d, y="cd_nm"):
    g = d.groupby("lot")[y]
    s = 3 * (g.max() - g.min()).mean() / 2.32593 / 5 ** 0.5
    return [g.mean().mean() - s, g.mean().mean() + s]


def files(lots, cd):
    """{name: (script, the numbers)} on lots.csv and cd.csv beside it."""
    ols = sm.OLS(lots.thickness_nm, sm.add_constant(lots.pressure_mtorr)).fit().params
    etch = lots[lots.tool.isin(["ETCH01", "ETCH02"])]
    joined = cd.merge(lots[["lot", "tool"]], on="lot")
    # JMP's weeks begin on Sunday
    weekly = lots.groupby((lots.started - pd.to_timedelta((lots.started.dt.day_of_week + 1) % 7, unit="D")).dt.normalize()).thickness_nm.mean()
    return {
        "oneway": ('dt = Open( "lots.csv" );\nOneway( Y( :thickness_nm ), X( :tool ), Means( 1 ), Mean Diamonds( 1 ), Box Plots( 1 ) );\n', means(lots)),
        "bivariate": ('dt = Open( "lots.csv" );\nbiv = dt << Bivariate( Y( :thickness_nm ), X( :pressure_mtorr ), Fit Line( {Line Color( {212, 73, 88} )} ) );\n', [ols.iloc[1]]),
        "distribution": ('dt = Open( "lots.csv" );\ndt << Distribution( Continuous Distribution( Column( :thickness_nm ), Horizontal Layout( 1 ), Vertical( 0 ) ) );\n',
                         [lots.thickness_nm.median()]),
        "subset": ('dt = Open( "lots.csv" );\ndt << Select Where( :tool == "ETCH01" | :tool == "ETCH02" );\nsub = dt << Subset( Selected Rows( 1 ), Selected Columns( 0 ), Output Table( "Etchers" ) );\n'
                   'sub << Oneway( Y( :thickness_nm ), X( :chamber ), Means( 1 ) );\n', means(etch, "chamber")),
        "formula": ('dt = Open( "lots.csv" );\ndt << New Column( "yield_pct", Numeric, "Continuous", Format( "Fixed Dec", 8, 2 ), Formula( 100 * :good_dies / :total_dies ) );\ndt << Run Formulas;\n'
                    'Graph Builder(\n\tSize( 600, 400 ),\n\tShow Control Panel( 0 ),\n\tVariables( X( :tool ), Y( :yield_pct ) ),\n\tElements( Bar( X, Y, Legend( 3 ), Summary Statistic( "Mean" ) ) )\n);\n',
                    list((100 * lots.good_dies / lots.total_dies).groupby(lots.tool).mean())),
        "summary": ('dt = Open( "cd.csv" );\nlotsum = dt << Summary( Group( :lot ), Mean( :cd_nm ), Std Dev( :cd_nm ), statistics column name format( "stat(column)" ), Output Table Name( "By lot" ) );\n'
                    'lotsum << Distribution( Continuous Distribution( Column( :Name( "Mean(cd_nm)" ) ) ) );\n', [cd.groupby("lot").cd_nm.mean().median()]),
        "join": ('meas = Open( "cd.csv" );\nruns = Open( "lots.csv" );\nboth = meas << Join( With( runs ), Merge Same Name Columns, By Matching Columns( :lot = :lot ), Drop multiples( 0, 0 ), Include Nonmatches( 0, 0 ), Output Table( "CD with tool" ) );\n'
                 'both << Oneway( Y( :cd_nm ), X( :tool ), Means( 1 ) );\n', means(joined, y="cd_nm")),
        "trend": ('dt = Open( "lots.csv" );\ndt << New Column( "week", Numeric, "Continuous", Format( "m/d/y", 12 ), Formula( Date Increment( :started, "Week", 0, "start" ) ) );\n'
                  'Graph Builder( Size( 700, 400 ), Show Control Panel( 0 ), Variables( X( :week ), Y( :thickness_nm ) ), Elements( Line( X, Y, Legend( 1 ) ), Points( X, Y, Legend( 2 ) ) ) );\n', [weekly.min(), weekly.max()]),
        "control": ('dt = Open( "lots.csv" );\ndt << Sort( By( :started ), Order( Ascending ), Replace Table( 1 ) );\nControl Chart Builder( Variables( Y( :thickness_nm ) ), '
                    'Chart( Position( 1 ), Points( Statistic( "Individual" ) ), Limits( Sigma( "Moving Range" ) ) ), Chart( Position( 2 ), Points( Statistic( "Moving Range" ) ), Limits( Sigma( "Moving Range" ) ) ) );\n', imr(lots.thickness_nm)),
        "stack": ('dt = Open( "cd.csv" );\ntall = dt << Stack( columns( :cd_nm, :cd_edge_nm ), Source Label Column( "site" ), Stacked Data Column( "value" ), Output Table( "CD stacked" ) );\n'
                  'tall << Oneway( Y( :value ), X( :site ), Means( 1 ) );\n', [cd.cd_nm.mean(), cd.cd_edge_nm.mean()]),
    }


def queries(lots, cd):
    """{name: (script, the numbers)}: a query each, in the ways that fab scripts build them. {table} is opened first."""
    def q(sql, table="lots"):
        return DB.replace("{sql}", sql).replace("{table}", table)
    oct_ = lots[(lots.started >= "2026-10-10") & (lots.started < "2026-11-01")]
    picked, few = lots[lots.tool == "ETCH02"], lots[lots.lot.isin(["L30005", "L30010", "L30015", "L30020", "L30025", "L30030"])]
    share = lots.groupby("tool")[["good_dies", "total_dies"]].sum()
    joined = cd.merge(lots[["lot", "tool"]], on="lot")
    week = lots.assign(w=lots.started.dt.isocalendar().week.astype(int)).groupby("w").thickness_nm.mean()
    return {
        "sql-tools": (q("SELECT lot, tool, thickness_nm FROM dbo.lots") + "dt << Oneway( Y( :thickness_nm ), X( :tool ), Means( 1 ), Box Plots( 1 ) );\n", means(lots)),
        "sql-dates": ('New Window( "Thickness", <<Modal,\n\tText Box( "From" ), fromBox = Text Edit Box( "2026-10-10" ),\n\tText Box( "To" ), toBox = Text Edit Box( "2026-10-31" ),\n'
                      '\tH List Box( Button Box( "OK", d1 = fromBox << Get Text; d2 = toBox << Get Text; ), Button Box( "Cancel" ) )\n);\n'
                      + q("SELECT lot, tool, thickness_nm FROM dbo.lots WHERE started >= '\" || d1 || \"' AND started < DATEADD( day, 1, '\" || d2 || \"' )") + "dt << Oneway( Y( :thickness_nm ), X( :tool ), Means( 1 ) );\n", means(oct_)),
        "sql-combo": ('New Window( "Chambers", <<Modal,\n\tText Box( "Tool" ), toolBox = Combo Box( {"ETCH02", "ETCH01", "CVD03", "CMP04"} ),\n\tButton Box( "OK", t = toolBox << Get Selected )\n);\n'
                      + q("SELECT chamber, thickness_nm FROM dbo.lots WHERE tool = '\" || t || \"'") + "dt << Oneway( Y( :thickness_nm ), X( :chamber ), Means( 1 ) );\n", means(picked, "chamber")),
        "sql-lots": ('New Window( "Lots", <<Modal,\n\tText Box( "Lots, with commas" ), lotBox = Text Edit Box( "L30005,L30010,L30015,L30020,L30025,L30030" ),\n\tButton Box( "OK", lots = lotBox << Get Text )\n);\n'
                     'inlist = Substitute( lots, ",", "\',\'" );\n' + q("SELECT part, thickness_nm FROM dbo.lots WHERE lot IN ('\" || inlist || \"')") + "dt << Distribution( Continuous Distribution( Column( :thickness_nm ) ) );\n", [few.thickness_nm.median()]),
        "sql-yield": (q("SELECT tool, 100.0 * SUM( good_dies ) / SUM( total_dies ) AS yield_pct FROM dbo.lots GROUP BY tool") +
                      'Graph Builder( Variables( X( :tool ), Y( :yield_pct ) ), Elements( Bar( X, Y, Legend( 1 ) ) ) );\n', list(100 * share.good_dies / share.total_dies)),
        "sql-join": (q("SELECT c.lot, c.wafer, c.cd_nm, l.tool FROM dbo.cd AS c INNER JOIN dbo.lots AS l ON l.lot = c.lot", "cd") + "dt << Oneway( Y( :cd_nm ), X( :tool ), Means( 1 ) );\n", means(joined, y="cd_nm")),
        "sql-control": (q("SELECT run_no, started, thickness_nm FROM dbo.lots ORDER BY started") + 'dt << Control Chart Builder( Variables( Y( :thickness_nm ) ), Chart( Points( Statistic( "Individual" ) ) ) );\n', imr(lots.thickness_nm)),
        "sql-xbar": (q("SELECT lot, wafer, cd_nm FROM dbo.cd", "cd") + 'dt << Control Chart Builder( Variables( Subgroup( :lot ), Y( :cd_nm ) ), Chart( Position( 1 ), Points( Statistic( "Average" ) ), Limits( Sigma( "Range" ) ) ), Chart( Position( 2 ), Points( Statistic( "Range" ) ) ) );\n', xbar(cd)),
        "sql-week": (q("SELECT DATEPART( iso_week, started ) AS week_no, AVG( thickness_nm ) AS mean_nm FROM dbo.lots GROUP BY DATEPART( iso_week, started )") +
                     'dt << Graph Builder( Variables( X( :week_no ), Y( :mean_nm ) ), Elements( Line( X, Y ), Points( X, Y ) ) );\n', [week.min(), week.max()]),
        "sql-two": (q("SELECT lot, tool, thickness_nm FROM dbo.lots", "lots").replace("dt =", "runs =") + q("SELECT lot, AVG( cd_nm ) AS cd_mean FROM dbo.cd GROUP BY lot", "cds").replace("dt =", "cds =") +
                    'both = cds << Join( With( runs ), By Matching Columns( :lot = :lot ), Merge Same Name Columns, Drop multiples( 0, 0 ), Include Nonmatches( 0, 0 ), Output Table( "both" ) );\n'
                    "both << Oneway( Y( :cd_mean ), X( :tool ), Means( 1 ) );\n", means(cd.groupby("lot", as_index=False).cd_nm.mean().merge(lots[["lot", "tool"]], on="lot"), y="cd_nm")),
    }


def missing(text, numbers):
    """The numbers that don't stand in `text` to 4 significant digits; more digits, commas and rounding of the last one are fine."""
    said = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text.replace("\u2212", "-")) if n.strip(",")]
    return [round(x, 4) for x in numbers if not any(abs(s - x) <= 0.51 * 10 ** (np.floor(np.log10(abs(x))) - 3) for s in said)]


def terminal(args, folder, password=""):
    """A command typed in a terminal: its questions are answered as a person would, by column kind, yes, or the password. Returns (exit code, all text)."""
    pid, fd = pty.fork()
    if not pid:
        os.chdir(folder)
        os.execvpe(sys.executable, [sys.executable, "-m", "mentat", *args], {**os.environ, "NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "200"})
    text, seen, until = "", 0, time.monotonic() + LIMIT
    while time.monotonic() < until:
        if not select.select([fd], [], [], 1)[0]:
            new = text[seen:]
            if new.strip() and (not new.endswith("\n") or new.rstrip().endswith("[y/N]")):  # it waits for an answer
                asked = re.findall(r"column (\w+) of", new)
                name = asked[-1] if asked else ""
                answer = password if new.strip().splitlines()[-1].startswith("Password") else KINDS.get(name, "number") if name and "text or time" in new else "y" if re.search(r"\by(es)?\b", new, re.I) else ""
                os.write(fd, (answer + "\n").encode())
                seen = len(text)
            continue
        try:
            got = os.read(fd, 65536)
        except OSError:
            break
        if not got:
            break
        text += got.decode(errors="replace")
    else:
        os.kill(pid, 9)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), text


def fill(server, lots, cd, password):
    import pytds
    host, port = server.split(",")
    for _ in range(40):
        try:
            c = pytds.connect(host, "master", "sa", os.environ["SA_PASSWORD"], port=int(port), autocommit=True)
            break
        except Exception:  # noqa: BLE001 - it is starting
            time.sleep(2)
    with c, c.cursor() as ask:
        for sql in ("IF DB_ID('Fab') IS NOT NULL ALTER DATABASE Fab SET SINGLE_USER WITH ROLLBACK IMMEDIATE", "DROP DATABASE IF EXISTS Fab", "CREATE DATABASE Fab", "USE Fab",
                    "CREATE TABLE dbo.lots (lot varchar(10) PRIMARY KEY, run_no int, started datetime2(0), tool varchar(10), chamber char(1), part varchar(4), pressure_mtorr decimal(6,2), thickness_nm decimal(7,2), good_dies int, total_dies int)",
                    "CREATE TABLE dbo.cd (lot varchar(10), wafer int, cd_nm decimal(7,3), cd_edge_nm decimal(7,3))", "IF SUSER_ID('reader') IS NOT NULL DROP LOGIN reader",
                    f"CREATE LOGIN reader WITH PASSWORD = '{password}'", "CREATE USER reader FOR LOGIN reader", "ALTER ROLE db_datareader ADD MEMBER reader"):
            ask.execute(sql)
        for name, d in (("lots", lots), ("cd", cd)):
            ask.executemany(f"INSERT dbo.{name} VALUES ({', '.join(['%s'] * d.shape[1])})", [tuple(str(v) for v in row) for row in d.itertuples(index=False)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int, help="below 42 to work with, 42 and up for the score")
    ap.add_argument("--server", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--show", action="store_true", help="print each job; without it only the count, since the sealed seed's jobs are not to be tuned on")
    a = ap.parse_args()
    lots, cd = frames(a.seed)
    jobs = files(lots, cd)
    password = "Aa1-" + os.urandom(8).hex()
    if a.server:
        fill(a.server, lots, cd, password)
        jobs |= queries(lots, cd)
    print("filled", flush=True) if a.show else None
    won, home = 0, tempfile.mkdtemp()  # one home, so that DuckDB is fetched once
    for name, (script, numbers) in jobs.items():
        if a.only and name not in a.only.split(","):
            continue
        os.environ |= {"HOME": home, "XDG_DATA_HOME": f"{home}/data"}
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)
            lots.to_csv(f / "lots.csv", index=False)
            cd.to_csv(f / "cd.csv", index=False)
            (f / "job.jsl").write_text(script.replace("{{", "{").replace("}}", "}").replace("{server}", a.server).replace("{password}", password) if name.startswith("sql") else script)
            code, said = terminal(["convert", "job.jsl"], f)
            text = ""
            made = sorted(f.glob("*.mentat"))
            if made:
                code, text = terminal(["run", made[0].name, *(["--user", "reader"] if name.startswith("sql") else [])], f, password)
            lost = missing(text, numbers)
            won += not lost and bool(made)
            if a.show:
                print(f"== {name}: {'right' if made and not lost else 'missed ' + str(lost)} (exit {code})", flush=True)
                if lost or not made:
                    print(said[-1500:], "\n--", text[-1800:])
    print(f"{won} of {len(jobs)}")


if __name__ == "__main__":
    main()
