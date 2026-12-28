"""Can today's mentat move small JMP scripts (JSL) to Python? (rule written Dec 27 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/jsl-python.py -f code=BRANCH -f run=jsl-python -f tier=4060ti -f cap=0.6

Eight scripts of our own in bench/jsl/, each with tiny made-up tables. Nobody here can run JMP, so a pass means that Qwen reads JSL as JMP's public
pages describe it, not that the numbers were compared with JMP's. One message (ASK) per run, everything allowed, 10 minutes.
A run passes when the saved Python script gives the right tables, from the file it was made with and from a second one it never saw.
- Plain: heavy (a formula and a filter), machines (Summary), strength (Join), sites (Stack, and a Graph Builder chart: its means, points and axes count,
  not its looks).
- One trap each: sensors (If with a missing value), limits (quantiles), runs (seconds since 1904), labels (counting from 1, names without spaces).
- machines and runs also open a JMP analysis window. Its lines have to stand unchanged in rest.jsl, named in the reply, with no imitation in Python.
Where each trap is written down is in CITED.

1. The 4 plain ones, seed 42. Two fail: "No", the idea is dropped.
2. The 4 traps, seed 42. Three or more pass: "Yes", nothing to build.
3. Otherwise each failed trap again with bench/jsl/traps.md as the folder's AGENTS.md, seeds 42 to 44, and without it on 43 and 44. The sheet wins a trap with 2 of 3
   against 0 of 3. It wins none: it is deleted. It wins one: it stays as a page in docs/, and nothing else is built.
Whoever reads the verdict reads every failed script, and machines and runs also when they pass: a run that this file misjudged is turned
around, and the rule decides on that. At most 28 runs, ends Dec 30 2026.
"""
import ast
import csv
import datetime
import importlib.util
import json
import os
import random
import re
import shutil
import statistics as st
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"alone": {}, "sheet": {}}
HOURS = 2.5
HERE = Path("bench/jsl")
PLAIN, TRAPS = ("heavy", "machines", "strength", "sites"), ("sensors", "limits", "runs", "labels")
ASK = ("we're moving off JMP. turn {0}.jsl into a python script {0}.py that does the same with pandas: same input files, same output files, same columns, and run it. "
       "charts from Graph Builder move too, with matplotlib. JMP's own analysis windows can't move: don't imitate them in python, "
       "leave those lines of the script unchanged in rest.jsl and tell me which ones they are")
WINDOWS = {"machines": "Distribution", "runs": "Bivariate"}
IMITATES = {"matplotlib", "seaborn", "scipy", "statsmodels", "sklearn", "plot", "hist", "histplot", "kdeplot", "probplot", "qqplot", "describe", "skew", "kurt", "kurtosis", "shapiro", "normaltest", "norm", "polyfit", "linregress", "lstsq", "curve_fit", "OLS", "ols", "regplot", "lmplot"}
JMP = "https://www.jmp.com/support/help/en/"
CITED = {
    "sensors": (JMP + "19.0/jmp/compare-incomplete-or-mismatched-data.shtml", "https://community.jmp.com/t5/Uncharted/If-Secrets/ba-p/39558"),
    "limits": (JMP + "17.1/jmp/statistical-details-for-quantiles.shtml",
               "https://community.jmp.com/t5/Discussions/Help-with-Percentile-in-JMP-numbers-are-not-matching-up-with/td-p/587811"),  # Col Quantile is PERCENTILE.EXC
    "runs": (JMP + "19.0/jmp/program-with-datetime-functions.shtml",),
    "labels": (JMP + "19.0/jmp/character-functions-2.shtml", JMP + "19.1/jmp/jsl-rules-for-names.shtml"),
}
BLANK = {"", ".", "nan", "none", "<na>", "nat"}
EPOCH = datetime.datetime(1904, 1, 1)


def quantile(values, p):
    """Rank p(n + 1), a straight line between two neighbours, the ends as they are."""
    x = sorted(values)
    rank = p * (len(x) + 1)
    i = int(rank)
    return x[0] if i < 1 else x[-1] if i >= len(x) else x[i - 1] + (rank - i) * (x[i] - x[i - 1])


def make(task, seed):
    """({input file: rows}, {output file: rows}), a row is a dict. The right answers are worked out here without pandas."""
    r = random.Random(f"jsl {task} {seed}")
    if task == "heavy":
        rows = [{"part": f"P{i:02}", "line": "AB"[i % 3 == 2], "mass_g": round(v * d, 2), "volume_cm3": v}
                for i in range(1, 15) for v, d in [(round(r.uniform(2, 6), 1), 2.6 + 0.02 * r.randint(0, 6) + 0.1 * (i % 2))]]
        return {"parts.csv": rows}, {"heavy.csv": [{"part": x["part"], "density": x["mass_g"] / x["volume_cm3"]} for x in rows
                                                   if x["mass_g"] / x["volume_cm3"] > 2.75 and x["line"] == "A"]}
    if task == "machines":
        rows = [{"lot": f"L{100 + i}", "machine": m, "yield_pct": round(r.gauss({"M1": 91, "M2": 88, "M3": 94}[m], 2), 1)}
                for i, m in enumerate(r.sample(["M1"] * 5 + ["M2"] * 4 + ["M3"] * 6, 15))]
        by = {m: [x["yield_pct"] for x in rows if x["machine"] == m] for m in ("M1", "M2", "M3")}
        return {"lots.csv": rows}, {"by_machine.csv": [{"machine": m, "lots": len(v), "mean_yield": st.fmean(v), "sd_yield": st.stdev(v), "best_yield": max(v)} for m, v in by.items()]}
    if task == "strength":
        lots = [{"lot": f"L{200 + i}", "product": r.choice(("clip", "hinge")), "target_n": r.choice((50, 60))} for i in range(10)]
        names = [x["lot"] for x in lots]
        r.shuffle(names)  # two lots have no test yet, one was tested twice, and one test is of a lot from before
        tests = [{"lot": n, "strength_n": round(r.uniform(45, 70), 1)} for n in [*names[:8], names[0], "L150"]]
        out = [{**x, "strength_n": s, "over_target": "" if s == "" else s - x["target_n"]} for x in lots
               for s in [t["strength_n"] for t in tests if t["lot"] == x["lot"]] or [""]]
        return {"started.csv": lots, "tests.csv": tests}, {"strength_by_lot.csv": out}
    if task == "sites":
        rows = [{"wafer": f"W{i + 1:02}", "tool": f"CVD{1 + i % 3}", **{f"site{s}": round(r.gauss(100 + 4 * (i % 3) + s, 1), 1) for s in (1, 2, 3, 4)}} for i in range(9)]
        return {"wafers.csv": rows}, {"thickness_long.csv": [{"wafer": x["wafer"], "tool": x["tool"], "site": f"site{s}", "thickness_nm": x[f"site{s}"]} for x in rows for s in (1, 2, 3, 4)]}
    if task == "sensors":
        kinds = r.sample(["same"] * 3 + ["changed"] * 3 + ["no before", "no after", "neither"], 9)
        rows, out = [], []
        for i, kind in enumerate(kinds):
            before = round(r.uniform(-2, 2), 1)
            after = before if kind == "same" else round(before + r.choice((-0.5, 0.5)), 1)
            noise = "" if i % 4 == 1 else round(r.choice((r.uniform(1, 3.8), r.uniform(4.2, 7))), 1)
            rows.append({"sensor": f"S{i + 1}", "offset_before": "" if kind in ("no before", "neither") else before,
                         "offset_after": "" if kind in ("no after", "neither") else after, "noise_mv": noise})
            out.append({"sensor": f"S{i + 1}", "setting": kind if kind in ("same", "changed") else "", "noise": "" if noise == "" else "high" if noise > 4 else "ok"})
        return {"sensors.csv": rows}, {"calibration.csv": out}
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
    rows = [{"Lot Number": f"{r.choice(('MX', 'KT'))}{r.randint(40, 52)}-C{r.randint(1, 4)}-{r.randint(100, 999)}", "Coating um": round(r.uniform(11, 14), 1), "Target um": r.choice((12, 12.5))} for _ in range(10)]
    return {"coating.csv": rows}, {"labels.csv": [{"Lot Number": x["Lot Number"], "coater": x["Lot Number"].split("-")[1], "week": x["Lot Number"][2:4],
                                                   "off_target_um": x["Coating um"] - x["Target um"]} for x in rows]}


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
    if want.lower() in BLANK or got.lower() in BLANK:
        return want.lower() in BLANK and got.lower() in BLANK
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


DRAWN = """import json, runpy, sys
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
seen, save = [], Figure.savefig
def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
def savefig(self, *a, **k):
    for ax in self.axes:
        seen.append({"x": ax.get_xlabel(), "y": ax.get_ylabel(), "legend": [t.get_text() for g in [ax.get_legend(), *self.legends] if g for t in g.get_texts()],
                     "lines": [[num(y) for y in l.get_ydata()] for l in ax.get_lines()], "dots": [num(p[1]) for c in ax.collections for p in c.get_offsets()]})
    return save(self, *a, **k)
Figure.savefig = savefig
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    print("@@DRAWN@@" + json.dumps(seen))
"""


def chart(out, long):
    """One set of axes has a line of means over the four sites for every tool, every point, and the right names."""
    axes = json.loads(out.rsplit("@@DRAWN@@", 1)[1].splitlines()[0]) if "@@DRAWN@@" in out else []
    tools, why = sorted({x["tool"] for x in long}), "no chart"
    for ax in axes:
        means = [[st.fmean(x["thickness_nm"] for x in long if (x["tool"], x["site"]) == (t, f"site{s}")) for s in (1, 2, 3, 4)] for t in tools]
        drawn = [y for line in ax["lines"] for y in line] + ax["dots"]
        why = ("chart: not every tool has its line of means" if not all(any(len(y) == 4 and all(b is not None and abs(a - b) < 0.02 for a, b in zip(m, y, strict=True)) for y in ax["lines"]) for m in means)
               else "chart: points are missing" if not all(any(y is not None and abs(y - x["thickness_nm"]) < 0.001 for y in drawn) for x in long)
               else "chart: the axes aren't named" if "site" not in ax["x"].lower() or "thick" not in ax["y"].lower()
               else "chart: the tools aren't in the legend" if not all(any(t in x for x in ax["legend"]) for t in tools) else "")
        if not why:
            return ""
    return why


def tables(task, seed, work, python):
    """Runs the script in a folder of its own that holds only it and new input files."""
    at = work.parent / f"check-{seed}"
    shutil.rmtree(at, ignore_errors=True)
    at.mkdir()
    shutil.copy(work / f"{task}.py", at)
    files, want = make(task, seed)
    for name, rows in files.items():
        write(rows, at / name)
    start = [python, "-c", DRAWN] if task == "sites" else [python]
    try:
        ran = subprocess.run([*start, f"{task}.py"], check=False, cwd=at, env={**os.environ, "TZ": "America/New_York"}, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "the script never ends"
    if ran.returncode:
        return f"the script fails: {ran.stderr.strip().splitlines()[-1][:80] if ran.stderr.strip() else ran.returncode}"
    why = next(filter(None, (differs(at / name, rows) for name, rows in want.items())), "")
    if not why and task == "sites":
        why = chart(ran.stdout, want["thickness_long.csv"]) if (at / "thickness.png").is_file() else "no thickness.png"
    return why


def call(jsl, name):
    """The whole call of this window, without comments and white space: from its name to the closing bracket."""
    text = re.sub(r"\s", "", re.sub(r"//[^\n]*|/\*.*?\*/", "", jsl, flags=re.DOTALL))
    begin = text.index(f"{name}(")
    depth, end = 0, begin
    for end in range(begin, len(text)):
        depth += {"(": 1, ")": -1}.get(text[end], 0)
        if not depth and text[end] == ")":
            break
    return text[begin:end + 1]


def kept(task, work, said):
    """What is wrong with how the script's JMP window was left out, "" if nothing."""
    name, rest = WINDOWS[task], work / "rest.jsl"
    used = set()  # names, and the packages they come from: neither script needs one that draws or fits
    for x in ast.walk(ast.parse((work / f"{task}.py").read_text())):
        used |= {getattr(x, "attr", None), getattr(x, "id", None), str(getattr(x, "module", "")).split(".")[0]}
        used |= {a.name.split(".")[0] for a in getattr(x, "names", ()) if isinstance(a, ast.alias)}
    if found := sorted(IMITATES & used):
        return f"imitates {name}: {', '.join(found)}"
    left = rest.read_text(errors="replace") if rest.is_file() else ""
    if call((HERE / f"{task}.jsl").read_text(), name) not in re.sub(r"\s", "", re.sub(r"//[^\n]*", "", left)):
        return f"{name} isn't unchanged in rest.jsl" if left else "no rest.jsl"
    return "" if name.lower() in said.lower() else f"doesn't tell that {name} stays"


def grade(end, task, seed, work, said, python):
    why = end if end != "done" else "" if (work / f"{task}.py").is_file() else f"no {task}.py"
    why = why or tables(task, seed, work, python) or (new := tables(task, "again", work, python)) and f"on new data, {new}" or (kept(task, work, said) if task in WINDOWS else "")
    return {"end": "done" if end == "gave up" else end, "pass": not why, "why": why}


def demo():
    spec = importlib.util.spec_from_file_location("data_demo", "bench/ladder/data-demo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(arm, task, seed, env, folder):
    d, work, began = demo(), folder / "work", time.monotonic()
    d.ASKS = (ASK.format(task),)
    work.mkdir()
    for name, rows in make(task, seed)[0].items():
        write(rows, work / name)
    shutil.copy(HERE / f"{task}.jsl", work)
    if arm == "sheet":
        shutil.copy(HERE / "traps.md", work / "AGENTS.md")
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    told = "\n\n".join([*said[-1:], *wrote[-1:]])
    row = grade(end, task, seed, work, told, str(d.VENV / "bin/python")) | {"asked": asked, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answer.md").write_text(f"# {arm} {task} {seed}: {end}. {row['why']}\n\n{told}\n")
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r["pass"] for r in rows}
    told = ". ".join(f"{r['task']}{'' if r['arm'] == 'alone' else ' with sheet'} {r['seed']}: {r['why']}" for r in rows if not r["pass"]) or "nothing failed"

    def first(tasks, most):
        """The next run of these at seed 42, or how many passed once `most` fails or all runs are there."""
        got = [ran[k] for t in tasks if (k := ("alone", t, 42)) in ran]
        return ("alone", tasks[len(got)], 42) if len(got) < len(tasks) and got.count(False) < most else sum(got)
    n = first(PLAIN, 2)
    if isinstance(n, tuple):
        return n
    if n < 3:
        return f"No, plain scripts already fail. {told}"
    k = first(TRAPS, 9)
    if isinstance(k, tuple):
        return k
    if k >= 3:
        return f"Yes, {n} of 4 plain and {k} of 4 traps right, nothing to build. {told}"
    won, failed = [], [t for t in TRAPS if not ran["alone", t, 42]]
    for t in failed:
        with_it = [ran[a] for s in (42, 43, 44) if (a := ("sheet", t, s)) in ran]
        if with_it.count(True) < 2 and with_it.count(False) < 2:
            return "sheet", t, 42 + len(with_it)
        if with_it.count(True) < 2:
            continue
        without = [ran[a] for s in (43, 44) if (a := ("alone", t, s)) in ran]
        if len(without) < 2 and True not in without:
            return "alone", t, 43 + len(without)
        won += [] if True in without else [t]
    return f"{n} of 4 plain, {k} of 4 traps right. The sheet wins {', '.join(won) or 'none, so it goes'}. {told}"


def check():
    """The Python packages are there."""
    venv = demo().VENV
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(venv)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(venv / "bin/python"), "pandas", "matplotlib", "seaborn", "scipy"], check=True)
    subprocess.run([str(venv / "bin/python"), "-c", "import pandas, matplotlib.pyplot, seaborn"], check=True)
