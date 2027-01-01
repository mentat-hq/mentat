"""Does Qwen ask mentat for a control chart when one fits, and only then? (rule written Dec 31 2026, before any run; ends January 7 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/control-charts.py -f code=FULL_COMMIT_ID -f run=control-charts -f tier=4060ti -f cap=1

Question: once the page that Qwen reads (spec.PAGE) and the chart tool name control charts, does it describe them right, keep them apart from spec limits, and still pick the other charts right?
Bar: 27 of 30 control charts right, 0 of 10 questions about spec limits answered with one, at most 2 of 62 others newly wrong, 5 of 6 whole chats right.
Baseline: the page without control charts, 40 of 40 on Dec 28 (evals run 52343987769, the same words); here it answers the new questions without a control chart once, and again whatever the new page gets wrong.
Code: main at 2569042 and this branch's change to spec.py and tool.py; second run: main at b93e0827 and the change to facts.py and orchestrator.py too.

Part 1, descriptions: 46 requests as people type them, seeds 42 and 43, each with the page and a list of columns; an invalid description gets its message once and one
more try. 15 want a control chart, 5 are about spec limits, 6 only sound like one ("does pressure control the thickness"), 20 are those of chart-spec.py.
Part 2: six new chats with the whole of mentat on made-up files, four that want a control chart and two about spec limits. The chat is
right when it shows the first line of the answer that the right description gives. Whether a tight spec is met has several right answers: there any but a control chart counts.
"No" as soon as it is clear, each of these alone:
- a question about spec limits is answered with a control chart, once, in either part, or a control chart leaves out the readings beyond a spec
- 4 of the 30 wrong, or one of the 15 wrong with both seeds
- 3 of the others wrong where the old page is right with the same seed, or one of them with both seeds
- 2 of the 6 chats wrong
"Yes": the change goes to main once Fable has read the chats. "No": Qwen isn't told.
Fable read this plan before the run (Dec 31): cpk is no spec question here, since its spread is that of a control chart.

First run (Dec 31, evals run 53044467177, ce40a77, $0.12): No. Part 1 passed (30 of 30, 0 of 10 spec questions, nothing newly wrong), the chats 1 of 3: the conductor passed "xbar r by
tool" on as "mean of column r", and a right control chart fell out of the reply behind charts that Qwen made later.
Second and last run, which the person allowed (card, Dec 31), although the rule had none for this: after three repairs (the conductor doesn't reword the request, orchestrator.py; a control
chart stays in the reply, facts.py; the page's sentence about spec limits is shorter, since "within spec? 85 to 95" had taken 277 and 471 s). The same rule and scoring,
seeds 44 and 45, six new chats in other words and with a new file, and the chats come right after the spec questions, because they failed before. "No" is final: the page and the
tool go back to not naming control charts, the changes to facts.py and orchestrator.py go too, and nothing switched off is left behind. A run that breaks (no card, out of time,
runs that count as void) gives no verdict and may start again.
Result (Jan 1 2027, evals run 53057870358, 5338545, $0.08): Yes. 30 of 30 control charts, 0 of 10 spec questions with one, nothing newly wrong ("why is thickness low on ETCH02" fails
on both pages), 5 of 6 chats, read by Fable. The miss: for "avg and range chart" Qwen drew a picture with a script of its own and never called the chart tool.
"""
import csv
import datetime
import importlib.util
import json
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))  # a rented card runs a copy of this file from elsewhere, in the repo's folder
from mentat.erg import spec  # noqa: E402


def plan(name):
    s = importlib.util.spec_from_file_location(name.replace("-", "_"), f"bench/ladder/{name}.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


OLD = plan("chart-spec")
OLD.FIELDS = (*OLD.FIELDS, "within")
MODEL = "qwen3.8:27b-q3"
HOURS = 2
SEEDS = (44, 45)
ARMS = {"told": {}, "untold": {}, "chat": {}}
want, number, category = OLD.want, OLD.number, OLD.category
UNTOLD = re.sub(r"  control  .*?(?=  why )", "", spec.PAGE, flags=re.DOTALL).replace("(line, bar and control over time)", "(line and bar over time)")  # the page as it was
TOOLS = ("ETCH01", "ETCH02", "ETCH03", "ETCH04")
SITES, MADE = "sites.csv", ("lot", "measured")  # a lot has one time, so both name the same subgroup
FILES = OLD.FILES | {
    SITES: {"lot": category(*(f"L{2041 + i}" for i in range(40))), "measured": OLD.Column("time", False, 40, 0, "2026-10-05 06:10", "2026-12-14 21:40", None),
            "tool": category("CVD1", "CVD2", "CVD3"), "site": category("bottom", "center", "left", "right", "top"), "thickness_nm": number("84.1", "99.7")},
    "parts.csv": {"part_no": OLD.Column("text", False, 360, 0, "", "", None), "measured_at": OLD.Column("time", False, 360, 0, "2026-12-01 06:02", "2026-12-12 21:58", None),
                  "machine": category("M1", "M2", "M3"), "shift": category("day", "late"), "diameter_mm": number("11.912", "12.094")}}


def single(y, where=(), **more):
    return want("control", where, x="started", y=y, **more)


def grouped(within, **more):
    return want("control", x=MADE, y="thickness_nm", within=within, **more)


def beyond(y, op, limit, **more):
    """Rows beyond a spec limit are counted. `more` holds what the bars stand for."""
    def fits(d):
        where = d.get("where") or []
        return (d["chart"] in ("bar", "line") and all(d.get(f) == v for f, v in more.items()) and not d.get("group") and (d.get("stat") == "count" or d["chart"] == "bar" and not d.get("y") and not d.get("stat"))
                and len(where) == 1 and where[0][0] == y and where[0][1].rstrip("=") == op and float(where[0][2]) == limit)
    return fits


def other(y):
    """Within spec or not: a distribution, a count, a comparison or a question all serve, a control chart doesn't."""
    def fits(d):
        low, high = ([float(v) for c, op, v in d.get("where") or [] if c == y and op[0] == way] for way in "><")
        return d["chart"] != "control" and d.get("y") in (y, None) and not (low and high and max(low) >= min(high))  # above 95 and below 85 at once is no row
    return fits


LOTS = "lots.csv"
CONTROL = {
    "in-control": (LOTS, "is this process in control? look at the thickness", [single("thickness_nm")]),
    "pressure": (LOTS, "control chart of the pressure", [single("pressure_mtorr")]),
    "imr": (LOTS, "I-MR chart for temp", [single("temp_c")]),
    "spc-tool": (LOTS, "spc chart thickness by tool", [single("thickness_nm", group="tool")]),
    "fell-out": (LOTS, "any lots outside the control limits for final yield since december 1?", [single("yield_final_pct", [("started", ">=", "2026-12-01")])]),
    "stable": (LOTS, "did thickness on ETCH03 stay stable or did some lots go out of control", [single("thickness_nm", [("tool", "=", "ETCH03")]), single("thickness_nm", [("tool", "=", "ETCH03")], group="tool"), single("thickness_nm", group="tool")]),
    "typo": (LOTS, "contorl chart thicknes only chamber B pls", [single("thickness_nm", [("chamber", "=", "B")])]),
    "not-spec": (LOTS, "is the thickness process stable? spec is 85 to 95 but I don't care about that, just want to know if anything unusual happened", [single("thickness_nm")]),
    "xbar-r": (SITES, "xbar r by tool", [grouped("range", group="tool")]),
    "xbar-s": (SITES, "xbar-s chart for thickness, a lot is one subgroup", [grouped("sd")]),
    "avg-range": (SITES, "spc with average and range of thickness per lot", [grouped("range")]),
    "avg-std": (SITES, "standard spc chart with avg and std, one point per lot", [grouped("sd")]),
    "lots-control": (SITES, "is the thickness in control from lot to lot?", [grouped(("range", "sd")), want("control", x="measured", y="thickness_nm")]),
    "hourly": ("parts.csv", "xbar r of the diameter, one subgroup per hour", [want("control", x="measured_at", y="diameter_mm", per="hour", within="range")]),
    "daily": ("parts.csv", "spc for diameter for each machine, all parts of a day are one subgroup", [want("control", x="measured_at", y="diameter_mm", per="day", group="machine", within=("range", "sd"))]),
}
SPEC = {
    "spec-tool": (LOTS, "how many lots are above the upper spec limit of 95 nm thickness, per tool", [beyond("thickness_nm", ">", 95, x="tool")]),
    "spec-week": (LOTS, "lots below the lower spec limit of 80 for final yield, count per week", [beyond("yield_final_pct", "<", 80, x="started", per="week")]),
    "spec-sites": (SITES, "which tool has the most readings out of spec? max is 95", [beyond("thickness_nm", ">", 95, x="tool")]),
    "spec-in": (LOTS, "is thickness within spec? limits are 85 to 95", ["ask", other("thickness_nm")]),
    "spec-none": (LOTS, "are we meeting the spec on pressure?", ["ask", other("pressure_mtorr")]),
}
SOUNDS = {
    "cpk": (LOTS, "cpk of the thickness, LSL 85 USL 95", ["ask", other("thickness_nm")]),
    "drives-it": (LOTS, "does pressure control the thickness?", [want("scatter", x="pressure_mtorr", y="thickness_nm", group=("tool", None))]),
    "why-out": (LOTS, "why did thickness go out of control?", [want("why", y="thickness_nm")]),
    "trend": (LOTS, "trend of thickness, one line per tool", [want("line", x="started", y="thickness_nm", group="tool", stat=("mean", None), per=("hour", "day", "week", "month", None))]),
    "over-time": (LOTS, "show me pressure over time", [want("line", x="started", y="pressure_mtorr", stat=("mean", None), per=("hour", "day", "week", "month", None)), want("scatter", x="started", y="pressure_mtorr")]),
    "chamber-mean": (LOTS, "which chamber has the higher mean thickness", [OLD.groups(y="thickness_nm", group="chamber"), want("bar", x="chamber", y="thickness_nm", stat=("mean", None))]),
}
PLAIN = {f"old-{k}": v for k, v in OLD.ASKS.items()}
ASKS = SPEC | {"old-why-low": PLAIN["old-why-low"]} | SOUNDS | CONTROL | PLAIN


def right(d, answers, columns):
    if any(callable(a) and "ask" not in d and a(d) for a in answers):
        return True
    return OLD.right(d, [a for a in answers if not callable(a)], columns)


def talk(ask, task, page):
    file, request, answers = ASKS[task]
    columns = FILES[file]
    control = cut = False  # asked for one, and one without the readings beyond a limit
    said, tries = [{"role": "system", "content": page + "Reply with the JSON object only."}, {"role": "user", "content": f"{file} has these columns:\n{spec.listed(columns)}\n\nRequest: {request}"}], []
    for _ in range(2):
        text = ask(said)
        d = OLD.parse(text)
        wrong = OLD.problem(d, columns)
        if isinstance(d, dict) and d.get("chart") == "control":
            control, cut = True, cut or any(isinstance(w, list) and w[:1] == [d.get("y")] for w in d.get("where") or [])
        tries.append({"text": text[:400], "error": wrong})
        if not wrong:
            ok = right(d, answers, columns)
            return {"pass": ok, "first": ok and len(tries) == 1, "control": control, "cut": cut, "tries": tries}
        said += [{"role": "assistant", "content": text}, {"role": "user", "content": f"{wrong} Reply with the corrected JSON object only."}]
    return {"pass": False, "first": False, "control": control, "cut": cut, "tries": tries}


# ---- part 2: whole chats

def lots():
    """One reading a lot, steady, but for one lot 6 spreads up."""
    r, at = random.Random(7), datetime.datetime(2026, 10, 5, 6, tzinfo=datetime.UTC)
    for i in range(160):
        at += datetime.timedelta(hours=r.uniform(6, 14))
        yield {"lot": f"L{3000 + i}", "started": f"{at:%Y-%m-%d %H:%M}", "tool": r.choice(TOOLS), "chamber": r.choice("AB"),
               "thickness_nm": f"{r.gauss(90, 2) + 12 * (i == 97):.2f}", "pressure_mtorr": f"{r.gauss(50, 3):.1f}"}


def sites():
    """Five readings a lot, one lot on CVD2 that lies 2.5 spreads up."""
    r, at = random.Random(8), datetime.datetime(2026, 10, 5, 6, tzinfo=datetime.UTC)
    for i in range(90):
        at += datetime.timedelta(hours=r.uniform(8, 16))
        for site in ("bottom", "center", "left", "right", "top"):
            yield {"lot": f"L{4000 + i}", "measured": f"{at:%Y-%m-%d %H:%M}", "tool": f"CVD{i % 3 + 1}", "site": site, "thickness_nm": f"{r.gauss(90, 2) + 5 * (i == 46):.2f}"}


def shafts():
    """Four shafts a batch, 26 batches a machine, one batch on M2 that lies 3 spreads up."""
    r, at = random.Random(11), datetime.datetime(2026, 11, 2, 6, tzinfo=datetime.UTC)
    for i in range(78):
        at += datetime.timedelta(hours=r.uniform(5, 9))
        for n in range(4):
            yield {"shaft": f"S{10000 + 4 * i + n}", "batch": f"B{700 + i}", "turned": f"{at:%Y-%m-%d %H:%M}", "machine": f"M{i % 3 + 1}", "diameter_mm": f"{r.gauss(12, 0.02) + 0.06 * (i == 40):.3f}"}


SHAFTS = "shafts.csv"
CHATS = {  # file, rows, message, the descriptions whose first line has to stand in the answer; None: any answer but a control chart
    "chat-spec-count": (SHAFTS, shafts, "shafts.csv: how many shafts are over the max of 12.04 for diameter_mm, per machine?", [want("bar", [("diameter_mm", op, 12.04)], x="machine") for op in (">", ">=")]),
    "chat-steady": (LOTS, lots, "is pressure_mtorr statistically in control? file is lots.csv", [single("pressure_mtorr")]),
    "chat-xbar-s": (SHAFTS, shafts, "xbar s by machine for shafts.csv, a batch is a subgroup", [want("control", x=("batch", "turned"), y="diameter_mm", within="sd", group="machine")]),
    "chat-spec-meets": (SHAFTS, shafts, "does diameter_mm in shafts.csv meet the spec? 11.95 to 12.05", None),
    "chat-imr": (LOTS, lots, "imr chart thickness_nm lots.csv", [single("thickness_nm")]),
    "chat-avg-range": (SITES, sites, "avg and range chart for sites.csv, one point per lot", [grouped("range")]),
}
CHART = re.compile(r"control limits?\b.*\b(?:lies?|within|outside)|\b(?:lies?|within|outside)\b.*\bcontrol limits?\b|lower control limit", re.IGNORECASE)  # in the words of mentat's own answer


def write(path, rows):
    rows = list(rows)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)


def heads(task, folder):
    """The first line of each right answer."""
    from mentat.erg import chart
    file, _, _, answers = CHATS[task]
    out = []
    for a in answers or []:
        for x in a["x"] if isinstance(a.get("x"), tuple) else [a.get("x")]:
            out.append(chart.answer(folder / file, {k: v for k, v in (a | {"x": x}).items() if v}, folder.parent / "duck-home").head)
            if a["where"]:
                out[-1] = re.sub(r"^This covers only the rows with .*?\. (?=[A-Z])", "", out[-1])  # that sentence says the filter in the words it was written in
    return out


def flat(text):
    return " ".join(re.sub(r"[*`_|]", "", text).split())


def chat(task, seed, env, folder):
    d, work, began = plan("data-demo"), Path.home() / "control-work" / f"{task}-{seed}", time.monotonic()
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    file, rows, message, answers = CHATS[task]
    write(work / file, rows())
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    d.ASKS = (message,)
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    text = said[-1] if said and end == "done" else ""
    shown = any(flat(h) in flat(text) for h in heads(task, work))
    control = "lower control limit |" in text  # the head of mentat's own table: Qwen's words may well say that these are no control limits
    ok = bool(text) and (shown if answers else not control)
    shutil.move(work, folder / "work")
    (folder / "answers.md").write_text(f"# {task}: {end}, {'right' if ok else 'wrong'}\n\n## {message}\n\n{text}\n\n### Last text from Qwen\n\n{wrote[-1] if wrote else ''}\n")
    return {"end": "done" if end == "gave up" else end, "pass": ok, "first": ok, "control": control, "asked": asked, "tries": [{"text": text[:600], "error": "" if end == "done" else end}],
            "wall_s": round(time.monotonic() - began)}


def run(arm, task, seed, env, folder):
    if arm == "chat":
        row = chat(task, seed, env, folder)
    else:
        import os

        from mentat import engine, llm
        engine.start()
        os.environ["MENTAT_SEED"] = str(seed)
        began = time.monotonic()
        row = talk(lambda m: str(llm.chat(llm.body(MODEL, m, 8192), 300)["message"].get("content") or ""), task, UNTOLD if arm == "untold" else spec.PAGE)
        row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def no(rows):
    """Why the answer is no, "" while it isn't."""
    told, untold = ({(r["task"], r["seed"]): r for r in rows if r["arm"] == arm} for arm in ("told", "untold"))
    chats = [r for r in rows if r["arm"] == "chat"]
    if mixed := [r["task"] for r in [*told.values(), *chats] if "spec-" in r["task"] and r["control"] and r["task"] not in CONTROL or r.get("cut")]:
        return f"a control chart for a spec limit ({', '.join(mixed)})"
    missed = [t for (t, _), r in told.items() if t in CONTROL and not r["pass"]]
    if len(missed) > 3 or len(set(missed)) < len(missed):
        return f"control charts described wrongly ({', '.join(missed)})"
    lost = [k[0] for k, r in told.items() if k[0] not in CONTROL and not r["pass"] and untold.get(k, {}).get("pass")]
    if len(lost) > 2 or len(set(lost)) < len(lost):
        return f"others newly wrong ({', '.join(lost)})"
    wrong = [r["task"] for r in chats if not r["pass"]]
    return f"chats wrong ({', '.join(wrong)})" if len(wrong) > 1 else ""


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]) for r in rows}
    why = no(rows)
    if not why:
        again = [("untold", r["task"], r["seed"]) for r in rows if r["arm"] == "told" and r["task"] not in CONTROL and not r["pass"]]  # was it wrong before, too?
        todo = [*again, *(("told", t, SEEDS[0]) for t in SPEC), *(("chat", t, SEEDS[0]) for t in CHATS), *(("told", t, s) for s in SEEDS for t in ASKS), *(("untold", t, SEEDS[0]) for t in [*SPEC, *SOUNDS])]
        if left := next((x for x in todo if x not in ran), None):
            return left

    def score(arm, tasks, seeds=SEEDS):
        some = [r for r in rows if r["arm"] == arm and r["task"] in tasks and r["seed"] in seeds]
        return f"{sum(r['pass'] for r in some)} of {len(some)} ({sum(r['first'] for r in some)} at the first try)"
    counts = "; ".join(f"{name} {score('told', tasks)}, before {score('untold', tasks, SEEDS[:1])}" for name, tasks in (("control charts", CONTROL), ("spec limits", SPEC), ("sound alike", SOUNDS), ("others", PLAIN)))
    told = "".join(f"\n- {r['arm']} {r['task']} {r['seed']}: {' / '.join((t['error'] or 'valid, but not what was asked') + ' ' + t['text'] for t in r['tries'])}" for r in rows if not r["pass"])
    return f"Control charts: {'No, ' + why if why else 'Yes, once the chats are read'}. {counts}; chats {score('chat', CHATS)}.{told}"


def check():
    """The Python packages are there as in data-demo.py, every chat has its answer, and the model replies."""
    from mentat import engine
    from mentat.erg import tool
    d = plan("data-demo")
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(d.VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(d.VENV / "bin/python"), "pandas", "matplotlib", "scipy", "statsmodels"], check=True)
    subprocess.run([str(d.VENV / "bin/python"), "-c", "import pandas, matplotlib.pyplot, scipy.stats, statsmodels.api"], check=True)  # slow only once
    ready(d.VENV, tool)
    engine.start()
    if not engine.check(MODEL):
        raise ValueError("the model doesn't answer")


def ready(folder, tool):
    folder = folder / "chats"
    folder.mkdir(exist_ok=True)
    for task, (file, rows, message, answers) in CHATS.items():
        write(folder / file, rows())
        found = heads(task, folder)
        if len(found) < len(answers or []) or not tool.wanted(folder, message) or any(bool(CHART.search(h)) != ("spec" not in task) for h in found):
            raise SystemExit(f"{task}: {found}")
