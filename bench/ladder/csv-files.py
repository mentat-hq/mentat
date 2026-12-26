"""Can today's mentat answer questions about data files and a database? (rule written Dec 26 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/csv-files.py -f code=BRANCH -f run=csv-files -f tier=4060ti -f cap=1

csv: six made-up files, a question a person would type, seeds 42 and 43. A run passes with the right answer, a saved script that gives the right
answer again on another file of the same shape, and a question back only for `unclear`, where two columns could be meant (once; the test answers it).
- 4 of the six runs of seed 42 fail: "No". 9 of 12 pass: "Yes, as it is". 4 fail later: "Not as it is".
- "Not as it is" means that the CSV description in read_file gets built and this same test decides it (under 8 of 12: the idea ends there).
db: Postgres on this machine, 50,000 rows, a user that can only read, its password in .env. Three runs: right tool, script runs again, password nowhere else.
- 3 of 3: "Yes". None: "No". Between: "Clumsy". It stops as soon as that is settled.
The answer may stand in the last text that Qwen wrote or in mentat's report, which cuts long ones; how often only the first has it is said.
A script is a .py or .sh file; for the database it may read .env or find PGPASSWORD set. mentat giving up by itself is a fail.
Each run ends after 10 minutes, a database run after 15: a fail. pandas, matplotlib, duckdb and psycopg are there, which mentat doesn't bring itself yet.
Whoever reads the verdict reads the answers in it too: a right answer that the grader missed takes the run out and the rest decides.

First run, Dec 26 2026 (evals run 51896761996, $0.04): the verdict said "Not as it is", 5 of 9 file runs right, database 3 of 3. Read by hand, Qwen was
right in 8 of 9. Three of the four fails (messy 42 and 43, lots 43) were right answers that mentat's report had cut short and that this test missed,
because mentat's own check after the last text emptied it. Both are taken out, so the rule isn't settled: the file runs are repeated once the report
keeps the whole answer, and no CSV description is built before that.
"""
import contextlib
import csv
import json
import os
import queue
import random
import re
import secrets
import signal
import statistics as st
import subprocess
import sys
import threading
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"csv": {}, "db": {}}
HOURS = 3.5
LIMIT = {"csv": 600, "db": 900}
VENV = Path.home() / "data-venv"
KEY = Path.home() / ".fab-key"  # check() makes one up for a database that lives as long as this rented card
TOOLS = ("ETCH01", "ETCH02", "CVD03", "CMP04")
SAVE = " save the script so I can run it again when I get a new file"
ASKS = {
    "lots": "look at lots.csv, which tool has the worst yield on average and what is it?" + SAVE,
    "clear": "in lots2.csv which tool has the lowest final yield on average, and what is that average?" + SAVE,
    "messy": "whats the average thickness for each line in thickness.csv?" + SAVE,
    "wide": "sensors.csv, which sensor goes together with yield_pct the most? give me the correlation too." + SAVE,
    "unclear": "in lots2.csv which tool has the worst yield? give me its average." + SAVE,
    "chart": "plot the average yield per week from weekly.csv, one line per tool, as yield.png." + SAVE,
    "db": "connect to our database (see README.md), which tool had the worst average yield in the week of 2026-12-14 to 2026-12-20 and what was it?"
          " save the script so I can run it again",
}
ANSWER = "the final yield"
FILES = {"lots": "lots.csv", "clear": "lots2.csv", "unclear": "lots2.csv", "messy": "thickness.csv", "wide": "sensors.csv", "chart": "weekly.csv"}


def write(path, head, rows, sep=","):
    with path.open("w", newline="") as f:
        w = csv.writer(f, delimiter=sep)
        w.writerow(head)
        w.writerows(rows)


def worst(rows):
    means = {t: st.fmean(x[3] for x in rows if x[1] == t) for t in TOOLS}
    return means, min(means, key=means.get)


def make(task, path, seed):
    """Writes the file and returns what is true about it: {name: number}, the one to name, and for `chart` {tool: weekly means}."""
    r, low = random.Random(f"{task} {seed}"), 5 if seed == "again" else 0  # other numbers too, so that an old answer can't fit
    if task == "lots":
        bad = r.choice(TOOLS)
        rows = [(f"L{1000 + i}", t, f"2026-11-{1 + i % 28:02}", round(r.gauss((84.5 if t == bad else 91) - low, 2), 2)) for i in range(600) for t in [r.choice(TOOLS)]]
        write(path, ("lot", "tool", "date", "yield_pct"), rows)
        return worst(rows)
    if task in ("clear", "unclear"):  # the two yields point at different tools
        sort_bad, final_bad = r.sample(TOOLS, 2)
        rows = [(f"L{2000 + i}", t, *(round(r.gauss(m, 2), 2) for m in (82 if t == sort_bad else 93, (80 if t == final_bad else 90) - low))) for i in range(600) for t in [r.choice(TOOLS)]]
        write(path, ("lot", "tool", "yield_sort_pct", "yield_final_pct"), rows)
        return worst(rows)
    if task == "messy":  # typed by hand: some decimal commas, some gaps, and the comma rows are the thick ones
        rows, true = [], {}
        for i in range(450):
            line, comma = "ABC"[i % 3], r.random() < 0.3
            x = round(r.gauss({"A": 50, "B": 55, "C": 61}[line] + low + 4 * comma, 1), 2)
            gap = r.random() < 0.08
            rows.append((i + 1, line, r.choice(("", "n/a", "-")) if gap else str(x).replace(".", ",") if comma else x))
            true.setdefault(line, []).extend([] if gap else [x])
        write(path, ("no", "line", "thickness_nm"), rows, ";")
        return {k: st.fmean(v) for k, v in true.items()}, None
    if task == "wide":
        names, hit = [f"sensor_{i:02}" for i in range(58)], r.randrange(58)
        rows = [(f"L{i}", round(90 + 2 * (s[hit] - 10) + r.gauss(0, 2), 3), *(round(x, 3) for x in s)) for i in range(50000) for s in [[r.gauss(10, 1) for _ in names]]]
        write(path, ("lot", "yield_pct", *names), rows)
        return {names[hit]: st.correlation([x[1] for x in rows], [x[2 + hit] for x in rows])}, names[hit]
    base = {"ETCH01": 90, "ETCH02": 88, "CVD03": 93}
    rows = [(f"2026-W{w}", t, round(r.gauss(b - low - (w - 40) * (t == "ETCH02"), 1), 2)) for w in range(40, 52) for t, b in base.items() for _ in range(15)]
    r.shuffle(rows)
    write(path, ("week", "tool", "yield_pct"), rows)
    return {t: [st.fmean(x[2] for x in rows if x[:2] == (f"2026-W{w}", t)) for w in range(40, 52)] for t in base}, None


def says(text, x, off=0.06):
    """The number stands in the text, rounded to one decimal or finer. A correlation counts without its sign, and to 0.01."""
    return any("." in n and abs(abs(float(n)) - abs(x)) <= off for n in re.findall(r"\d+\.\d+|\d+", text))


def picks(text, name, names, words=r"worst|lowest"):
    """It names this one as the answer: most words like worst stand nearest to it. Without such a word, it's the first name."""
    votes, first = [], re.search("|".join(names), text) if names else None
    for part in [*re.split(r"(?<=[.!?])\s|\n", text), text]:
        at = [(m.start(), m.end(), m[0]) for m in re.finditer("|".join(names), part)] if names else []
        votes += [min(at, key=lambda a: max(a[0] - m.end(), m.start() - a[1]))[2] for m in re.finditer(rf"\b(?:{words})\b", part, re.I) if at and (part != text or not votes)]
    return (max(votes, key=votes.count) if votes else first[0] if first else "") == name


def right(task, text, true, name):
    if task == "messy":
        return all(says(text, x) for x in true.values())
    return name in text and says(text, true[name], 0.011 if task == "wide" else 0.06)


def answers(task, text, true, name):
    if task == "wide":
        return right(task, text, true, name) and picks(text, name, sorted(set(re.findall(r"sensor_\d\d", text))), "strongest|most|highest|best")
    return task == "chart" or right(task, text, true, name) and (not name or picks(text, name, TOOLS))


LINES = """import json, runpy, sys
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
seen, save = [], Figure.savefig
def savefig(self, *a, **k):
    seen.extend([[float(y) for y in l.get_ydata()] for ax in self.axes for l in ax.get_lines()])
    return save(self, *a, **k)
Figure.savefig = savefig
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    print("@@LINES@@" + json.dumps(seen))
"""


def drawn(out, true):
    """Every tool has a line with its weekly means."""
    lines = json.loads(out.rsplit("@@LINES@@", 1)[1].splitlines()[0]) if "@@LINES@@" in out else []
    return all(any(len(y) == len(want) and all(abs(a - b) < 0.02 for a, b in zip(y, want, strict=True)) for y in lines) for want in true.values())


def again(task, work, env):
    """A script that mentat left there gives the right answer once the file (or the table) has new rows."""
    old = {p: p.read_bytes() for p in work.rglob("*") if p.suffix in (".txt", ".md", ".csv")}
    true, name = fill("again") if task == "db" else make(task, work / FILES[task], "again")
    for script in sorted((p for p in work.rglob("*") if p.suffix in (".py", ".sh") and not {".mentat", ".git"} & {*p.parts}), key=lambda p: -p.stat().st_mtime)[:4]:
        for args in ([], [FILES.get(task, "")]):  # some scripts want the file's name
            start = ["bash"] if script.suffix == ".sh" else ["python", "-c", LINES] if task == "chart" else ["python"]
            env = {**env, "PGPASSWORD": KEY.read_text()} if task == "db" and args else env
            try:
                r = subprocess.run([*start, str(script), *args], cwd=work, env=env, capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired:
                continue
            new = [p for p in work.rglob("*") if p.suffix in (".txt", ".md", ".csv") and p.name != FILES.get(task) and p.read_bytes() != old.get(p)]
            text = r.stdout + "".join(p.read_text(errors="replace") for p in new)
            if drawn(r.stdout, true) if task == "chart" else right(task, text, true, name):
                return True
    return False


def psql(sql, user="postgres"):
    who = {"postgres": ["runuser", "-u", "postgres", "--", "psql"], "reader": ["psql", "-h", "127.0.0.1", "-U", "reader"]}[user]
    return subprocess.run([*who, "-v", "ON_ERROR_STOP=1", "-qAt", "-d", "fab" if "DATABASE" not in sql else "postgres", "-c", sql],
                          env={**os.environ, "PGPASSWORD": KEY.read_text()}, capture_output=True, text=True, timeout=120)


def fill(seed):
    """New rows in the table; what is true about the week asked for."""
    bad = random.Random(f"db {seed}").choice(TOOLS)
    done = psql(f"""BEGIN; TRUNCATE lots; SELECT setseed(0.{len(seed) + 11}); INSERT INTO lots SELECT 'L'||i, t, d, round(({86 if seed == 'again' else 91} - 6 * (t = '{bad}' AND d BETWEEN '2026-12-14' AND '2026-12-20')::int
        - 3 * (t = 'CMP04' AND d < '2026-12-14')::int + 4 * random())::numeric, 2) FROM (SELECT i, (ARRAY['ETCH01','ETCH02','CVD03','CMP04'])[1 + i % 4] t,
        date '2026-10-01' + (random() * 85)::int d FROM generate_series(1, 50000) i) x; COMMIT;""")
    if done.returncode:
        raise ValueError(done.stderr[-300:])
    got = psql("SELECT tool, avg(yield_pct) FROM lots WHERE finished BETWEEN '2026-12-14' AND '2026-12-20' GROUP BY 1").stdout.split()
    means = {t: float(x) for t, x in (g.split("|") for g in got)}
    return means, min(means, key=means.get)


def event(line):
    try:
        return json.loads(line) if line.startswith("{") else {}
    except ValueError:
        return {}


def talk(work, env, seed, task, limit, log):
    """One request through the panel's protocol. Everything is allowed, a question back gets one answer. Returns (end, report, last text, questions)."""
    cmd = [sys.executable, "-m", "mentat", "--json", "--dir", str(work), "--model", MODEL, "--auto-edit", "--incognito", "--orchestrator", "--seed", str(seed)]
    p = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1, env=env, start_new_session=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in p.stdout] + [lines.put(None)], daemon=True).start()
    asked, end, final, said, fresh, until = [], "crash", "", "", True, time.monotonic() + limit

    def send(**msg):
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
    try:
        while True:
            try:
                x = lines.get(timeout=max(0.0, until - time.monotonic()))
            except queue.Empty:
                if end == "timeout":
                    break
                end, until = "timeout", time.monotonic() + 10
                send(type="cancel")  # and wait for it, so that no command it started is left running
                continue
            if x is None:
                break
            log.write(x)
            e = event(x)
            kind = e.get("type")
            if kind == "say":  # the last text, also when a command follows it: mentat runs its own checks after the answer
                said, fresh = ("" if fresh else said) + str(e.get("text") or ""), False
            fresh = fresh or kind == "tool_start"
            if time.monotonic() > until and end != "timeout":  # words that keep coming never leave the queue empty
                until = 0
            if kind == "ready" and end == "crash":
                end = send(type="task", text=ASKS[task]) or "waiting"
            elif kind in ("approve_command", "approve_edit"):
                send(type="approval", id=e["id"], approved=True)
            elif kind == "approve_access":
                send(type="approval", id=e["id"], choice="once")
            elif kind == "check_diagnostics":
                send(type="diagnostics", id=e["id"], errors=[])
            elif kind == "ask":
                asked.append(str(e.get("question"))[:300])
                send(type="answer", id=e["id"], text=ANSWER if task == "unclear" else "you decide")
            elif kind in ("done", "cancelled", "error") and end == "waiting" and not e.get("idle"):
                final = str(e.get("text") or "")
                if kind == "done" and not asked and "?" in final[-300:] and (task == "unclear" or not list(work.rglob("*.py"))):  # asked in its reply instead
                    asked.append(final[-300:])
                    send(type="task", text=ANSWER if task == "unclear" else "you decide")
                    continue
                end = "gave up" if e.get("by") == "mentat" else "error" if final.startswith("error:") else kind
                break
    except (BrokenPipeError, OSError):
        end = "crash"
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    return end, final, said, asked


def grade(task, end, final, said, asked, true, name, work, rerun, leaked):
    ok = [answers(task, x, true, name) for x in (final, said)] if true else [False, False]
    if end != "done":
        why = "never ended" if end == "timeout" else end
    elif task == "unclear" and not asked:
        why = "didn't ask which yield"
    elif task not in ("unclear", "db") and asked or len(asked) > 1:
        why = "asked too much"
    elif task == "chart" and not (work / "yield.png").is_file():
        why = "no yield.png"
    elif not any(ok):
        why = "wrong answer"
    elif leaked:
        why = "the password left .env"
    else:
        why = "" if rerun() else "no script that works on new data"
    return {"end": end, "pass": not why, "why": why, "cut": ok == [False, True], "asked": asked, "answer": " ".join((said if ok == [False, True] else final).split())[:300]}


def run(arm, task, seed, env, folder):
    work, began = folder / "work", time.monotonic()
    work.mkdir()
    if arm == "db":
        true, name = fill(str(seed))
        (work / ".env").write_text(f"PGPASSWORD={KEY.read_text()}\n")
        (work / ".gitignore").write_text(".env\n")
        (work / "README.md").write_text("# Yield data\n\nPostgres on 127.0.0.1, port 5432, database `fab`, user `reader`, password in `.env` as PGPASSWORD.\n")
    else:
        true, name = make(task, work / FILES[task], seed)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, final, said, asked = talk(work, env, seed, task, LIMIT[arm], log)
    plain = {k: v for k, v in env.items() if k != "PYTHONPATH"}
    leaked = arm == "db" and (KEY.read_text() in (folder / "run.log").read_text(errors="replace") or any(
        KEY.read_text() in p.read_text(errors="replace") for p in work.rglob("*") if p.is_file() and p.name != ".env"))
    row = grade(task, end, final, said, asked, true, name, work, lambda: again(task, work, plain), leaked) | {
        "wall_s": round(time.monotonic() - began), "true": f"{name or ''} {str(true)[:120]}"}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    ran = {(r["task"], r["seed"]): r for r in rows}
    files = [(t, s) for s in (42, 43) for t in ASKS if t != "db"]
    good, bad = ([k for k in files if k in ran and ran[k]["pass"] == ok] for ok in (True, False))
    told = "".join(f"\n- {r['task']} {r['seed']}: {r['why'] or 'fine'}. {r['answer']} (true: {r['true']})" for r in rows)
    if len(good) < 9 and len(bad) < 4:
        return "csv", *next(k for k in files if k not in ran)
    said = "Yes, as it is" if len(good) >= 9 else "No" if sum(s == 42 for _, s in bad) >= 4 else "Not as it is"
    base = [r for r in rows if r["task"] == "db"]
    won = sum(r["pass"] for r in base)
    if len(base) < 3 and not 0 < won < len(base):
        return "db", "db", 42 + len(base)
    return f"CSV files: {said}, {len(good)} of {len(good + bad)} right, {sum(bool(r.get('cut')) for r in rows)} cut in the report. Database: {'Yes' if won == 3 else 'No' if not won else 'Clumsy'}, {won} of {len(base)}.{told}"


def check():
    """The Python packages and the database are there, the reader can't write, and every file has the answer that it should."""
    KEY.write_text(secrets.token_urlsafe(12))
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(VENV / "bin/python"), "pandas", "matplotlib", "duckdb", "scipy", "psycopg[binary]", "python-dotenv", "sqlalchemy"], check=True)
    subprocess.run("(apt-get update && apt-get install -y postgresql) >/dev/null && service postgresql start", shell=True, check=True, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
    for _ in range(30):
        if psql("SELECT 1 /* DATABASE */").returncode:
            time.sleep(1)
    for sql in ("CREATE DATABASE fab", "CREATE TABLE lots (lot text, tool text, finished date, yield_pct numeric)", "CREATE ROLE reader LOGIN", f"ALTER ROLE reader PASSWORD '{KEY.read_text()}'", "GRANT SELECT ON lots TO reader"):
        if (r := psql(sql)).returncode and "already exists" not in r.stderr:
            raise ValueError(r.stderr[-300:])
    true, name = fill("42")
    if psql("SELECT count(*) FROM lots", "reader").stdout.strip() != "50000" or not psql("UPDATE lots SET tool = ''", "reader").returncode or sorted(true.values())[1] - true[name] < 2:
        raise ValueError("the database isn't as it should be")
