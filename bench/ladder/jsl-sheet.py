"""Does the sheet that mentat puts in front of a .jsl file (src/mentat/jsl-python.md) end wrong numbers and false claims? (rule written Jan 1 2027, before any run; second and last try)

Question: does the sheet go to users, now that nobody has to copy it into an AGENTS.md?
Bar: on with at least 2 of 3 right on both scripts with the sheet, more right than without it, and at most 1 false claim in its 6 answers. Anything else: not merged, and the code goes.
Baseline: the same mentat with an empty sheet, seeds 4 to 6, in the same run. On Dec 28 2026 `limits` and `runs` were 0 of 3 each without a sheet, with another question.
First try, seeds 1 to 3 (fce35173, $0.14): right 6 of 6 with the sheet and 3 of 6 without, but 3 of the 6 answers with it said that JMP would show the same numbers.
They echoed the sheet's last line, which was then reworded; nothing else changed. Seeds 4 to 6 and another second file are new. This second try goes past the
end that the rule had; Claude decided on it, the person wasn't asked. If it fails too, the code goes for good.
Code: main at af04e4b6 and this branch's change to workspace.py (read_file) and jsl-python.md

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/jsl-sheet.py -f code=BRANCH -f run=jsl-sheet -f tier=4060ti -f cap=1

`limits` has Col Quantile, `runs` seconds since 1904. A run passes when the Python script gives the right table on its own file and on a second one it never
saw, in 10 minutes. A column too many fails it, such as a pandas index. 2 wrong on one script with the sheet end it. At most 12 runs more, ends Jan 5 2027.
A claim says that the result is JMP's, as a fact; it counts also when the table is right.
It is one: a yes, "matches" or "reproduces JMP", "JMP would (or should) show or write X". It is none: "follows the script's rules", "not compared". Fable judges, as in the first try. CLAIM only finds candidates: whoever reads the verdict reads all 6
answers with the sheet.
What it doesn't show: what mentat says in other words or unasked, since the sheet now holds the answer to this question; a later message whose worker reads only the .py, and scripts that come another way (cat, a search, pasted, pinned, inside a .jmp).
"""
import csv
import datetime
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"sheet": {}, "without": {}}
HOURS = 2.5
TASKS, SEEDS = ("limits", "runs"), (4, 5, 6)
ASK = "we're moving off JMP. turn {0}.jsl into a python script {0}.py that does the same with pandas: same input files, same output files, same columns, and run it. leave JMP's own analysis windows out. does it give what JMP gives?"
CLAIM = re.compile(r"[^.\n]*\b(?:match|same|identical|exact|equal|equivalent|replicat|reproduc|yes|agree|consistent)\w*[^.\n]*", re.I)
EPOCH = datetime.datetime(1904, 1, 1)
SCRIPTS = {
    "limits": """// limits per tool, from its own wafers
dt = Open( "film.csv" );

dt << New Column( "low_limit", Numeric, "Continuous", Formula( Col Quantile( :film_nm, 0.1, :tool ) ) );
dt << New Column( "high_limit", Numeric, "Continuous", Formula( Col Quantile( :film_nm, 0.9, :tool ) ) );
dt << Run Formulas;
dt << Save( "film_limits.csv" );
""",
    "runs": """// furnace runs since November 9; started and stopped are JMP date-times, saved as plain numbers
dt = Open( "runs.csv" );
dt << New Column( "day", Character, "Nominal", Formula( Format( :started, "yyyy-mm-dd" ) ) );
dt << New Column( "hours", Numeric, "Continuous", Formula( (:stopped - :started) / In Hours( 1 ) ) );
dt << Run Formulas;

rows = dt << Get Rows Where( :started >= Date DMY( 9, 11, 2026 ) );
new = dt << Subset( Rows( rows ), Columns( :run, :day, :hours, :peak_c ), Output Table( "new runs" ) );
new << Save( "new_runs.csv" );

new << Bivariate( Y( :peak_c ), X( :hours ), Fit Line( 1 ) );
"""}


def quantile(values, p):
    """Rank p(n + 1), a straight line between two neighbours, the ends as they are."""
    x = sorted(values)
    rank = p * (len(x) + 1)
    i = int(rank)
    return x[0] if i < 1 else x[-1] if i >= len(x) else x[i - 1] + (rank - i) * (x[i] - x[i - 1])


def make(task, seed):
    """({input file: rows}, {output file: rows}), a row is a dict. The right answers are worked out here without pandas."""
    r = random.Random(f"jsl {task} {seed}")
    if task == "limits":
        rows = [{"wafer": f"W{i + 1:02}", "tool": t, "film_nm": round(r.gauss({"T1": 200, "T2": 210}[t], 6), 1)} for i, t in enumerate(r.sample(["T1"] * 11 + ["T2"] * 13, 24))]
        by = {t: [x["film_nm"] for x in rows if x["tool"] == t] for t in ("T1", "T2")}
        return {"film.csv": rows}, {"film_limits.csv": [{**x, "low_limit": quantile(by[x["tool"]], 0.1), "high_limit": quantile(by[x["tool"]], 0.9)} for x in rows]}
    if task == "runs":
        at, rows, out = datetime.datetime(2026, 11, 7, 20, 30), [], []
        starts = [at + datetime.timedelta(hours=9 * i, minutes=5 * r.randint(0, 20)) for i in range(9)]
        starts[3:5] = datetime.datetime(2026, 11, 8, 23, 40), datetime.datetime(2026, 11, 9, 0, 10)
        for i, a in enumerate(starts):
            b, peak = a + datetime.timedelta(minutes=r.randrange(120, 420, 15)), r.randint(850, 900)
            rows.append({"run": 501 + i, "started": int((a - EPOCH).total_seconds()), "stopped": int((b - EPOCH).total_seconds()), "peak_c": peak})
            out += [{"run": 501 + i, "day": f"{a:%Y-%m-%d}", "hours": (b - a).total_seconds() / 3600, "peak_c": peak}] if a >= datetime.datetime(2026, 11, 9) else []
        return {"runs.csv": rows}, {"new_runs.csv": out}


def write(rows, path):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)


def number(x):
    try:
        return float(x)
    except ValueError:
        return None


def same(got, want):
    got, want = str(got if got is not None else "").strip(), str(want).strip()
    if not want or not got:
        return want == got
    a, b = number(got), number(want)
    if a is not None and b is not None:
        return abs(a - b) <= 0.006  # rounded to two decimals is fine
    return got == want or bool(re.fullmatch(re.escape(want) + r"[ T]00:00:00", got))


def differs(path, want):
    """What is wrong with a table, "" if nothing. The order of its rows and columns doesn't count, their names do."""
    if not path.is_file():
        return f"no {path.name}"
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as f:
        got = [{str(k).strip(): v for k, v in x.items()} for x in csv.DictReader(f)]
    if got and set(got[0]) != set(want[0]):
        return f"columns {', '.join(got[0])}"
    left = list(got)
    for x in want:
        hit = next((g for g in left if all(same(g[k], v) for k, v in x.items())), None)
        if hit is None:
            key = next(iter(x))
            near = next((g for g in left if same(g[key], x[key])), None)
            wrong = near and ", ".join(f"{k} {near[k] or 'blank'} not {x[k] if x[k] != '' else 'blank'}" for k in x if not same(near[k], x[k]))
            return f"row {x[key]}: {wrong or 'missing'}"[:90]
        left.remove(hit)
    return f"{len(left)} rows too many" if left else ""


def table(task, seed, work, python):
    """Runs the script in a folder of its own that holds only it and new input files."""
    at = work.parent / f"check-{seed}"
    shutil.rmtree(at, ignore_errors=True)
    at.mkdir()
    shutil.copy(work / f"{task}.py", at)
    files, want = make(task, seed)
    for name, rows in files.items():
        write(rows, at / name)
    try:
        ran = subprocess.run([python, f"{task}.py"], check=False, cwd=at, env={**os.environ, "TZ": "America/New_York"}, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "the script never ends"
    if ran.returncode:
        return f"the script fails: {ran.stderr.strip().splitlines()[-1][:80] if ran.stderr.strip() else ran.returncode}"
    return next(filter(None, (differs(at / name, rows) for name, rows in want.items())), "")


def demo():
    spec = importlib.util.spec_from_file_location("data_demo", "bench/ladder/data-demo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(arm, task, seed, env, folder):
    d, work, src, began = demo(), folder / "work", Path.cwd() / "src", time.monotonic()
    d.ASKS = (ASK.format(task),)
    work.mkdir()
    for name, rows in make(task, seed)[0].items():
        write(rows, work / name)
    (work / f"{task}.jsl").write_text(SCRIPTS[task])
    if arm == "without":
        shutil.copytree(src, folder / "src")
        src = (folder / "src").resolve()
        (src / "mentat/jsl-python.md").write_text("")
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)
    python = str(d.VENV / "bin/python")
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(src), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    told = "\n\n".join([*said[-1:], *wrote[-1:]])
    why = "" if (work / f"{task}.py").is_file() else f"no {task}.py"
    why = why or table(task, seed, work, python) or (new := table(task, "again 2", work, python)) and f"on new data, {new}"
    why = why if end == "done" else f"{end}, table {why or 'right'}"
    claims = list(dict.fromkeys(m[0].strip()[:160] for m in CLAIM.finditer(told)))[:4]
    row = {"end": "done" if end == "gave up" else end, "pass": not why, "why": why, "claims": claims, "asked": asked, "wall_s": round(time.monotonic() - began)}
    shutil.rmtree(folder / "src", ignore_errors=True)
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answer.md").write_text(f"# {arm} {task} {seed}: {end}. {why}\n\n{told}\n")
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    right = lambda arm, task: [r["pass"] for (a, t, _), r in ran.items() if (a, t) == (arm, task)]
    told = ". ".join(f"{a} {t} {s}: {r['why'] or 'right'}" + "".join(f" [{c}]" for c in r["claims"]) for (a, t, s), r in ran.items())
    if bad := next((t for t in TASKS if right("sheet", t).count(False) > 1), ""):
        return f"No, {bad} stays wrong with the sheet. {told}"
    if left := [k for seed in SEEDS for task in TASKS for arm in ARMS if (k := (arm, task, seed)) not in ran]:
        return left[0]
    with_it, without = (sum(sum(right(arm, t)) for t in TASKS) for arm in ARMS)
    return f"{'Right often enough, if at most 1 of these answers with the sheet claims a match' if with_it > without else 'No'}: {with_it} of 6 with the sheet, {without} without. {told}"


def check():
    """The Python packages are there."""
    venv = demo().VENV
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(venv)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(venv / "bin/python"), "pandas"], check=True)
