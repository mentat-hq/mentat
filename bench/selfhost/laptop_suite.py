"""Laptop suite: what an engineer would ask a small model on a normal laptop (8 GB RAM, no GPU).

Not repo-fixing. Four kinds of one-shot asks, each graded pass/fail without a person:
- data: a Python script over a manufacturing CSV or SQLite file (automotive, pharma, semiconductor). The script
  is run on generated data and its printed JSON is compared with the right numbers.
- fetch: Python that pulls data from Snowflake, MS SQL, Oracle or Postgres. No database here, so the code is
  checked statically: right driver, bound parameters, credentials from the environment, connection closed.
- jsl: a JMP (JSL) script, checked statically for the platforms, columns and limits asked for.
- quiz: manufacturing standards questions, graded against a key.

The model is called straight through Ollama (no mentat agent), with the GPU hidden and the threads capped, to
measure what the model can do at that size. Each task records wall time, prompt and reply tok/s, and the peak
memory of the Ollama processes (sampled every second).

    python3 bench/selfhost/laptop_suite.py --model qwen3.5:4b --out DIR [--threads 4] [--gpu]
    python3 bench/selfhost/laptop_suite.py --selftest      # every grader passes its reference answer
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("MENTAT_ENGINE", "ollama")  # talks to Ollama itself; mentat's default engine turns to llama.cpp

API = "http://127.0.0.1:11434"
FITS_8GB_MB = 5000  # Ollama's share of an 8 GB laptop, leaving ~3 GB for the OS, VS Code and a browser

# ---------------------------------------------------------------- data (fixed seeds, so the answers are fixed)


def make_torque(d: Path) -> None:
    r = random.Random(11)
    with (d / "torque.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["station", "part_id", "torque_nm"])
        for st, (mu, sd) in {"ST1": (40.0, 0.5), "ST2": (40.6, 0.7), "ST3": (39.6, 0.9)}.items():
            for i in range(200):
                w.writerow([st, f"{st}-{i:04d}", round(r.gauss(mu, sd), 3)])


def make_tablets(d: Path) -> None:
    r = random.Random(22)
    with (d / "tablets.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["batch", "tablet", "weight_mg"])
        for b, (mu, sd) in {"B101": (250, 2.0), "B102": (251, 6.5), "B103": (249, 2.5), "B104": (250, 3.0),
                            "B105": (259.5, 2.0)}.items():
            for i in range(30):
                w.writerow([b, i + 1, round(r.gauss(mu, sd), 2)])


def make_dies(d: Path) -> None:
    r = random.Random(33)
    with (d / "dies.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["wafer_id", "x", "y", "bin"])
        for wid, bad in {"W01": 0.08, "W02": 0.15, "W03": 0.05, "W04": 0.22}.items():
            for x in range(20):
                for y in range(20):
                    b = 1 if r.random() > bad else r.choice([3, 3, 3, 7, 7, 9])
                    w.writerow([wid, x, y, b])


def make_db(d: Path) -> None:
    r = random.Random(44)
    con = sqlite3.connect(d / "mfg.db")
    con.execute("create table lots (lot_id text, product text, fab_date text, good integer, total integer)")
    for i in range(240):
        day = 1 + i % 90
        month, dd = (1 + (day - 1) // 30, 1 + (day - 1) % 30)
        prod = ["PMIC-A", "MCU-B", "SENSOR-C"][i % 3]
        total = 500
        good = int(total * min(0.99, max(0.5, r.gauss({"PMIC-A": 0.93, "MCU-B": 0.88, "SENSOR-C": 0.81}[prod], 0.03))))
        con.execute("insert into lots values (?,?,?,?,?)", (f"L{i:04d}", prod, f"2026-{month:02d}-{dd:02d}", good, total))
    con.commit()
    con.close()


def _rows(path: Path) -> list[dict]:
    with path.open() as f:
        return list(csv.DictReader(f))


def want_torque(d: Path) -> dict:
    rows = _rows(d / "torque.csv")
    vals = [float(x["torque_nm"]) for x in rows]
    by: dict[str, list[float]] = {}
    for x in rows:
        by.setdefault(x["station"], []).append(float(x["torque_nm"]))
    mu, sd = statistics.mean(vals), statistics.stdev(vals)
    return {"yield_pct": {s: round(100 * sum(38 <= v <= 42 for v in vs) / len(vs), 2) for s, vs in by.items()},
            "overall_cpk": round(min(42 - mu, mu - 38) / (3 * sd), 2)}


def want_tablets(d: Path) -> dict:
    by: dict[str, list[float]] = {}
    for x in _rows(d / "tablets.csv"):
        by.setdefault(x["batch"], []).append(float(x["weight_mg"]))
    rsd = {b: round(100 * statistics.stdev(v) / statistics.mean(v), 2) for b, v in by.items()}
    fail = sorted(b for b, v in by.items() if any(not 237.5 <= w <= 262.5 for w in v) or rsd[b] > 2.0)
    return {"failing_batches": fail, "rsd_pct": rsd}


def want_dies(d: Path) -> dict:
    by: dict[str, list[int]] = {}
    for x in _rows(d / "dies.csv"):
        by.setdefault(x["wafer_id"], []).append(int(x["bin"]))
    y = {w: round(100 * bs.count(1) / len(bs), 2) for w, bs in by.items()}
    fails = [b for bs in by.values() for b in bs if b != 1]
    return {"yield_pct": y, "worst_wafer": min(y, key=y.get), "top_fail_bin": max(set(fails), key=fails.count)}


def want_db(d: Path) -> dict:
    con = sqlite3.connect(d / "mfg.db")
    q = ("select product, 100.0*sum(good)/sum(total) from lots where fab_date between '2026-02-01' and "
         "'2026-02-28' group by product")
    out = {p: round(v, 2) for p, v in con.execute(q)}
    con.close()
    return {"yield_pct": out}


# ---------------------------------------------------------------- tasks

JSON_TAIL = "Print the result as one line of JSON as the last line of output, exactly with the keys given."
CODE_ONLY = "Reply with the complete script in one fenced code block."

TASKS: list[dict] = [
    {"id": "auto-torque", "kind": "data", "make": make_torque, "want": want_torque,
     "prompt": "torque.csv (columns station, part_id, torque_nm) holds bolt torque readings from an automotive "
               "assembly line. The spec is 38 to 42 Nm. Write a Python script that reads ./torque.csv and computes "
               "the yield (percent of readings within spec, inclusive) for each station, and the overall Cpk of all "
               "readings together (sample standard deviation). " + JSON_TAIL +
               ' Keys: {"yield_pct": {"<station>": <percent, 2 decimals>}, "overall_cpk": <2 decimals>}. ' + CODE_ONLY},
    {"id": "pharma-tablets", "kind": "data", "make": make_tablets, "want": want_tablets,
     "prompt": "tablets.csv (columns batch, tablet, weight_mg) holds tablet weights. Target is 250 mg. A batch fails "
               "if any tablet is outside 250 mg +/- 5% or the batch's relative standard deviation (sample stdev / "
               "mean x 100) is above 2.0%. Write a Python script that reads ./tablets.csv and finds the failing "
               "batches. " + JSON_TAIL +
               ' Keys: {"failing_batches": [<sorted batch ids>], "rsd_pct": {"<batch>": <2 decimals>}}. ' + CODE_ONLY},
    {"id": "semi-wafer", "kind": "data", "make": make_dies, "want": want_dies,
     "prompt": "dies.csv (columns wafer_id, x, y, bin) is wafer sort data; bin 1 is a good die, any other bin is a "
               "fail. Write a Python script that reads ./dies.csv and reports each wafer's yield, the wafer with the "
               "lowest yield, and the most common fail bin across all wafers. " + JSON_TAIL +
               ' Keys: {"yield_pct": {"<wafer_id>": <2 decimals>}, "worst_wafer": "<id>", "top_fail_bin": <int>}. '
               + CODE_ONLY},
    {"id": "semi-sql-yield", "kind": "data", "make": make_db, "want": want_db, "must": [r"\?"],
     "prompt": "./mfg.db is a SQLite database with table lots(lot_id TEXT, product TEXT, fab_date TEXT as "
               "YYYY-MM-DD, good INTEGER, total INTEGER). Write a Python script using sqlite3 that computes the yield "
               "per product (sum of good / sum of total x 100) for lots with fab_date from 2026-02-01 to 2026-02-28 "
               "inclusive. Pass the dates as bound query parameters, not in the SQL string. " + JSON_TAIL +
               ' Keys: {"yield_pct": {"<product>": <2 decimals>}}. ' + CODE_ONLY},
    {"id": "fetch-snowflake", "kind": "fetch",
     "prompt": "Write a Python function that fetches the last 7 days of rows from table MFG.PUBLIC.LOT_YIELD "
               "(columns LOT_ID, PRODUCT, TEST_DATE, YIELD_PCT) in Snowflake for one product passed as an argument, "
               "and returns a pandas DataFrame. Use snowflake-connector-python, take account, user, password, "
               "warehouse from environment variables, bind the product as a query parameter and close the "
               "connection. " + CODE_ONLY,
     "checks": {"driver": r"snowflake\.connector", "connects": r"connect\(", "env": r"os\.(environ|getenv)",
                "bound": r"%s|%\(\w+\)s|\?|:\w+|\bparams\b|execute\([^)]*,", "closes": r"\.close\(\)|\bwith\b"}},
    {"id": "fetch-mssql", "kind": "fetch",
     "prompt": "Write a Python function that fetches all rows for one equipment id (argument) from table "
               "dbo.ToolAlarms (AlarmTime, EquipmentId, AlarmCode, Severity) in Microsoft SQL Server and returns "
               "a pandas DataFrame. Use pyodbc, read server, database, user and password from environment "
               "variables, bind the equipment id as a query parameter and close the connection. " + CODE_ONLY,
     "checks": {"driver": r"\bpyodbc\b", "connects": r"connect\(", "env": r"os\.(environ|getenv)",
                "bound": r"\?", "closes": r"\.close\(\)|\bwith\b", "odbc": r"(?i)driver\s*="}},
    {"id": "fetch-oracle", "kind": "fetch",
     "prompt": "Write a Python function that fetches batch records for one batch number (argument) from table "
               "MES.BATCH_RECORD (BATCH_NO, STEP, START_TS, END_TS, OPERATOR) in Oracle and returns a pandas "
               "DataFrame. Use python-oracledb, read user, password and DSN from environment variables, bind the "
               "batch number as a query parameter and close the connection. " + CODE_ONLY,
     "checks": {"driver": r"\boracledb\b|cx_Oracle", "connects": r"connect\(", "env": r"os\.(environ|getenv)",
                "bound": r":\w+", "closes": r"\.close\(\)|\bwith\b"}},
    {"id": "fetch-postgres", "kind": "fetch",
     "prompt": "Write a Python function that fetches SPC measurements between two timestamps (arguments) from "
               "table spc.measurements (ts, line, characteristic, value) in PostgreSQL and returns a pandas "
               "DataFrame. Use psycopg (or psycopg2), read host, dbname, user and password from environment "
               "variables, bind both timestamps as query parameters and close the connection. " + CODE_ONLY,
     "checks": {"driver": r"\bpsycopg2?\b", "connects": r"connect\(", "env": r"os\.(environ|getenv)",
                "bound": r"%s|%\(\w+\)s", "closes": r"\.close\(\)|\bwith\b"}},
    {"id": "jsl-capability", "kind": "jsl",
     "prompt": "Write a JMP JSL script that opens the data table C:\\data\\fill.jmp, makes an XBar and R control "
               "chart of the column fill_volume with subgroups by the column batch, and runs a Distribution of "
               "fill_volume with a process capability analysis using LSL 498 and USL 502. " + CODE_ONLY,
     "checks": {"opens": r"Open\(", "chart": r"Control Chart( Builder)?\s*\(", "column": r"fill_volume",
                "subgroup": r"(?i)subgroup|:batch|\"batch\"", "distribution": r"Distribution\s*\(",
                "capability": r"(?i)capability|spec limits", "lsl": r"498", "usl": r"502", "balanced": None}},
]

QUIZ = [
    ("q-cpk", "What is the formula for Cpk?", r"(?i)min.*3"),
    ("q-ppap", "How many submission levels does AIAG PPAP define?", r"(?i)\b5\b|five"),
    ("q-iatf", "Which quality management standard for the automotive industry builds on ISO 9001?",
     r"(?i)IATF\s*16949"),
    ("q-part11", "Which US FDA regulation covers electronic records and electronic signatures?",
     r"(?i)21\s*CFR\s*(Part\s*)?11\b"),
    ("q-rpn", "In an FMEA, how is the Risk Priority Number calculated?",
     r"(?i)sever.*occur.*detect|S\s*[x×*]\s*O\s*[x×*]\s*D"),
    ("q-we1", "What is Western Electric rule 1 for control charts?", r"(?i)(one|1|single|any)\b.*point.*(3|three)"),
    ("q-gem", "Which SEMI standard defines GEM, the generic equipment model for host-to-tool communication?",
     r"(?i)E\s*-?\s*30\b"),
    ("q-grr", "Under the AIAG MSA manual, below what %GRR is a measurement system generally acceptable?",
     r"\b10\s*%|\b10\b"),
    ("q-ich", "Which ICH guideline covers quality risk management in pharmaceutical manufacturing?",
     r"(?i)\bQ\s*9\b"),
    ("q-13485", "Which ISO standard specifies quality management systems for medical devices?",
     r"(?i)13485"),
]
for qid, q, key in QUIZ:
    TASKS.append({"id": qid, "kind": "quiz", "key": key,
                  "prompt": f"{q} Answer in one short line, no explanation."})

# Reference answers for --selftest: each grader must pass these (and fail an empty reply).
REF = {
    "auto-torque": """```python
import csv, json, statistics
rows = list(csv.DictReader(open('torque.csv')))
by = {}
for r in rows: by.setdefault(r['station'], []).append(float(r['torque_nm']))
v = [float(r['torque_nm']) for r in rows]; m, s = statistics.mean(v), statistics.stdev(v)
print(json.dumps({"yield_pct": {k: round(100*sum(38<=x<=42 for x in xs)/len(xs), 2) for k, xs in by.items()},
                  "overall_cpk": round(min(42-m, m-38)/(3*s), 2)}))
```""",
    "pharma-tablets": """```python
import pandas as pd, json
d = pd.read_csv('tablets.csv'); g = d.groupby('batch')['weight_mg']
rsd = (100*g.std()/g.mean()).round(2)
bad = sorted(set(d[(d.weight_mg < 237.5) | (d.weight_mg > 262.5)].batch) | set(rsd[rsd > 2].index))
print(json.dumps({"failing_batches": bad, "rsd_pct": rsd.to_dict()}))
```""",
    "semi-wafer": """```python
import pandas as pd, json
d = pd.read_csv('dies.csv'); y = (100*d.assign(g=d.bin.eq(1)).groupby('wafer_id').g.mean()).round(2)
print(json.dumps({"yield_pct": y.to_dict(), "worst_wafer": y.idxmin(),
                  "top_fail_bin": int(d[d.bin != 1].bin.mode()[0])}))
```""",
    "semi-sql-yield": """```python
import sqlite3, json
con = sqlite3.connect('mfg.db')
q = "select product, 100.0*sum(good)/sum(total) from lots where fab_date between ? and ? group by product"
print(json.dumps({"yield_pct": {p: round(v, 2) for p, v in con.execute(q, ('2026-02-01', '2026-02-28'))}}))
```""",
    "fetch-snowflake": """```python
import os, pandas as pd, snowflake.connector
def fetch(product):
    con = snowflake.connector.connect(account=os.environ['SF_ACCOUNT'], user=os.environ['SF_USER'],
        password=os.environ['SF_PASSWORD'], warehouse=os.environ['SF_WAREHOUSE'])
    try:
        cur = con.cursor()
        cur.execute("select * from MFG.PUBLIC.LOT_YIELD where PRODUCT = %s and TEST_DATE >= dateadd(day,-7,current_date)", (product,))
        return cur.fetch_pandas_all()
    finally:
        con.close()
```""",
    "fetch-mssql": """```python
import os, pyodbc, pandas as pd
def fetch(eq):
    cs = f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={os.environ['SERVER']};DATABASE={os.environ['DB']};UID={os.environ['USER']};PWD={os.environ['PWD']}"
    with pyodbc.connect(cs) as con:
        return pd.read_sql("select * from dbo.ToolAlarms where EquipmentId = ?", con, params=[eq])
```""",
    "fetch-oracle": """```python
import os, oracledb, pandas as pd
def fetch(batch):
    with oracledb.connect(user=os.environ['ORA_USER'], password=os.environ['ORA_PW'], dsn=os.environ['ORA_DSN']) as con:
        cur = con.cursor(); cur.execute("select * from MES.BATCH_RECORD where BATCH_NO = :b", b=batch)
        return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
```""",
    "fetch-postgres": """```python
import os, psycopg, pandas as pd
def fetch(a, b):
    with psycopg.connect(host=os.getenv('PGHOST'), dbname=os.getenv('PGDATABASE'), user=os.getenv('PGUSER'), password=os.getenv('PGPASSWORD')) as con:
        cur = con.execute("select * from spc.measurements where ts between %s and %s", (a, b))
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
```""",
    "jsl-capability": """```jsl
dt = Open( "C:\\\\data\\\\fill.jmp" );
dt << Control Chart Builder( Variables( Subgroup( :batch ), Y( :fill_volume ) ), Chart( Points( Statistic( "Average" ) ) ), Chart( Points( Statistic( "Range" ) ) ) );
dt << Distribution( Continuous Distribution( Column( :fill_volume ), Process Capability( Use Column Property Specs( 0 ), LSL( 498 ), USL( 502 ) ) ) );
```""",
    "q-cpk": "Cpk = min((USL - mean) / (3σ), (mean - LSL) / (3σ))", "q-ppap": "5 levels",
    "q-iatf": "IATF 16949", "q-part11": "21 CFR Part 11", "q-rpn": "RPN = Severity x Occurrence x Detection",
    "q-we1": "One point beyond 3 sigma from the centre line", "q-gem": "SEMI E30", "q-grr": "Under 10%",
    "q-ich": "ICH Q9", "q-13485": "ISO 13485",
}

# ---------------------------------------------------------------- grading


def code_block(reply: str) -> str:
    """The largest fenced block (models often add a usage example), else the whole reply."""
    blocks = re.findall(r"```[\w+-]*\n(.*?)```", reply, re.S)
    return max(blocks, key=len) if blocks else reply


def _balanced(code: str) -> bool:
    depth = {"(": 0, "[": 0, "{": 0}
    pair = {")": "(", "]": "[", "}": "{"}
    s = re.sub(r'"(\\.|[^"\\])*"', '""', code)  # brackets inside strings don't count
    for ch in s:
        if ch in depth:
            depth[ch] += 1
        elif ch in pair:
            depth[pair[ch]] -= 1
            if depth[pair[ch]] < 0:
                return False
    return not any(depth.values())


def _close(got, want, tol: float) -> bool:
    if isinstance(want, dict):
        return isinstance(got, dict) and set(map(str, got)) == set(map(str, want)) and all(
            _close(got.get(k, got.get(str(k))), v, tol) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and sorted(map(str, got)) == sorted(map(str, want))
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try:
            return abs(float(got) - want) <= tol
        except (TypeError, ValueError):
            return False
    return str(got) == str(want)


def _python() -> list[str]:
    """pandas is what engineers use, so the script may import it; uv brings it without touching the system."""
    if shutil.which("uv"):
        return ["uv", "run", "-q", "--no-project", "--with", "pandas", "python"]
    return [sys.executable]


def grade(task: dict, reply: str) -> tuple[bool, str]:
    kind = task["kind"]
    if kind == "quiz":
        ok = bool(re.search(task["key"], reply))
        return ok, "" if ok else f"answer {reply.strip()[:80]!r}"
    code = code_block(reply)
    if kind in ("fetch", "jsl"):
        miss = [n for n, rx in task["checks"].items()
                if not (_balanced(code) if rx is None else re.search(rx, code))]
        if kind == "fetch" and re.search(r"""(?i)password\s*=\s*['"][^'"{]+['"]""", code):
            miss.append("hard-coded password")
        return not miss, ("missing: " + ", ".join(miss)) if miss else ""
    for rx in task.get("must", []):
        if not re.search(rx, code):
            return False, f"code lacks {rx}"
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        task["make"](d)
        want = task["want"](d)
        (d / "solution.py").write_text(code)
        try:
            p = subprocess.run([*_python(), "solution.py"], cwd=d, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, "script ran over 180 s"
        lines = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("{")]
        if not lines:
            return False, f"no JSON line (exit {p.returncode}): {(p.stderr or p.stdout).strip()[-160:]}"
        try:
            got = json.loads(lines[-1])
        except json.JSONDecodeError:
            return False, f"bad JSON: {lines[-1][:120]}"
        bad = [k for k in want if not _close(got.get(k), want[k], 0.051 if "cpk" in k else 0.011)]
        return not bad, ("wrong: " + ", ".join(bad) + f" (got {json.dumps({k: got.get(k) for k in bad})[:160]})"
                         if bad else "")


# ---------------------------------------------------------------- running


class MemPeak:
    """Peak resident memory of all Ollama processes (the server and its model runner), sampled every second."""

    def __init__(self) -> None:
        self.peak_mb = 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    @staticmethod
    def now_mb() -> int:
        try:
            out = subprocess.run(["ps", "-C", "ollama", "-o", "rss="], capture_output=True, text=True).stdout
            return sum(int(x) for x in out.split()) // 1024
        except (OSError, ValueError):
            return 0

    def _run(self) -> None:
        while not self._stop.wait(1.0):
            self.peak_mb = max(self.peak_mb, self.now_mb())

    def __enter__(self) -> "MemPeak":
        self._t.start()
        return self

    def __exit__(self, *_) -> None:
        self._stop.set()
        self._t.join(2)


def ask(model: str, prompt: str, options: dict, timeout: float) -> dict:
    body = {"model": model, "stream": False, "options": options, "think": False,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(f"{API}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def machine() -> dict:
    info: dict = {"cpus_seen": os.cpu_count()}
    try:
        info["cpu"] = next(ln.split(":", 1)[1].strip() for ln in open("/proc/cpuinfo") if ln.startswith("model name"))
        info["ram_gb"] = round(int(next(ln.split()[1] for ln in open("/proc/meminfo")
                                        if ln.startswith("MemTotal"))) / 1048576, 1)
    except (OSError, StopIteration, ValueError):
        pass
    return info


def rate(count, ns) -> float | None:
    return round(count / ns * 1e9, 1) if count and ns else None


def run(a: argparse.Namespace) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    options = {"num_ctx": a.ctx, "temperature": 0}
    if not a.gpu:
        options.update(num_gpu=0, num_thread=a.threads)
    pick = set(a.only.split(",")) if a.only else None
    tasks = [t for t in TASKS if not pick or t["id"] in pick]
    summary = {"model": a.model, "options": options, "machine": machine(), "fits_8gb_mb": FITS_8GB_MB,
               "started": time.strftime("%Y-%m-%d %H:%M:%S"), "results": []}
    with MemPeak() as mem:
        for t in tasks:
            t0 = time.time()
            try:
                resp = ask(a.model, t["prompt"], options, a.limit)
                reply, err = resp.get("message", {}).get("content", ""), ""
            except Exception as e:  # noqa: BLE001 - a timeout or a dropped Ollama is a failed task, not a crash
                resp, reply, err = {}, "", f"{type(e).__name__}: {e}"[:160]
            wall = round(time.time() - t0, 1)
            ok, why = grade(t, reply) if not err else (False, err)
            r = {"id": t["id"], "kind": t["kind"], "pass": ok, "why": why, "wall_s": wall,
                 "load_s": round((resp.get("load_duration") or 0) / 1e9, 1),
                 "prompt_tokens": resp.get("prompt_eval_count"), "reply_tokens": resp.get("eval_count"),
                 "prompt_tok_s": rate(resp.get("prompt_eval_count"), resp.get("prompt_eval_duration")),
                 "reply_tok_s": rate(resp.get("eval_count"), resp.get("eval_duration")),
                 "ollama_mb_peak_so_far": mem.peak_mb}
            summary["results"].append(r)
            (out / f"{t['id']}.reply.md").write_text(reply)
            print(f"{t['id']:18} {'pass' if ok else 'FAIL'} {wall:7.1f}s  {why}", flush=True)
            (out / "summary.json").write_text(json.dumps(summary, indent=1))
        summary["ollama_mb_peak"] = max(mem.peak_mb, mem.now_mb())
    summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    (out / "summary.md").write_text(table(summary))
    print(table(summary))
    return 0


def table(s: dict) -> str:
    res = s["results"]
    lines = [f"# laptop suite: {s['model']}", "",
             f"Machine: {s['machine']}. Options: {s['options']}.", "",
             "| task | kind | result | wall s | prompt tok/s | reply tok/s | why |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in res:
        lines.append(f"| {r['id']} | {r['kind']} | {'pass' if r['pass'] else 'fail'} | {r['wall_s']} | "
                     f"{r['prompt_tok_s'] or '-'} | {r['reply_tok_s'] or '-'} | {r['why'][:70]} |")
    kinds = sorted({r["kind"] for r in res})
    per = ", ".join(f"{k} {sum(r['pass'] for r in res if r['kind'] == k)}/{sum(r['kind'] == k for r in res)}"
                    for k in kinds)
    peak = s.get("ollama_mb_peak")
    fits = "" if peak is None else (" (fits an 8 GB laptop)" if peak <= s["fits_8gb_mb"] else " (too big for 8 GB)")
    walls = sorted(r["wall_s"] for r in res)
    med = walls[len(walls) // 2] if walls else 0
    lines += ["", f"**{sum(r['pass'] for r in res)}/{len(res)} passed** ({per}). Median {med} s per ask. "
              f"Ollama peak memory: {peak} MB{fits}.", ""]
    return "\n".join(lines)


def selftest() -> int:
    bad = 0
    for t in TASKS:
        ok, why = grade(t, REF[t["id"]])
        empty_ok, _ = grade(t, "I can't help with that.")
        if not ok or empty_ok:
            bad += 1
            print(f"{t['id']}: reference {'passes' if ok else 'fails: ' + why}; empty reply "
                  f"{'passes (grader too loose)' if empty_ok else 'fails'}")
    print(f"selftest: {len(TASKS) - bad}/{len(TASKS)} graders OK")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", default="qwen3.5:4b")
    ap.add_argument("--out", help="results folder")
    ap.add_argument("--only", help="comma-separated task ids")
    ap.add_argument("--threads", type=int, default=4, help="CPU threads Ollama may use (a normal laptop: 4)")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--limit", type=float, default=1800, help="seconds per ask")
    ap.add_argument("--gpu", action="store_true", help="let Ollama use the GPU (default: hidden, as on a laptop)")
    ap.add_argument("--selftest", action="store_true", help="check every grader against its reference answer")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.out:
        ap.error("--out is required")
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
