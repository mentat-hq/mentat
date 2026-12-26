"""Does mentat blame the right machine in a data file? (rule written Dec 26 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/data-demo.py -f code=BRANCH -f run=data-demo -f tier=4060ti -f cap=1

It decides whether `mentat demo data` gets built. Baseline, Dec 26 2026, today's mentat on files 100 to 103 (run 51968943154): fail, 1 of 4 right.
It saw all machines fall together and cleared the bad one three times. The same test comes again on new files (another FIRST) once the chart work can
answer "why" and "is it drifting" in the chat.

Now, on files 200 to 209: does Qwen use a search's answer and believe it? The folder's AGENTS.md names a command, `why` (bench/data_why.py). It says which
machine stands out and, apart from that, how everything slides. The rule below stays. `used` in the summary counts how often its answer came back.
- Pass, used in at least 8: Qwen believes such an answer. The real search then needs what it lacks today: the gap before and after a date, and the slide.
  The demo still has to pass with the real one. Pass, used less: says nothing about the search.
- Fail, used in the missed files: read the answers. The first names the machine and the third doesn't: it gets lost between worker and conductor, so the
  finding has to reach the conductor. Neither names it: Qwen doesn't believe it, so code writes the finding into the reply.
- Fail, not used in the missed files: a note in the folder isn't enough. A listed tool comes next, and one repeat on new files. A mix: each file by its own line.

Ten made-up tablet files, 400 batches, 4 steps, 12 machines, a date per step. In seven one machine makes softer tablets the whole time, in three
none does. In all of them everything gets softer from late October on, on every machine, and one innocent machine ran mostly then, so it has the
lowest average. Nobody can tell from the file why everything slides.

Three messages in one chat (ASKS). Right means all of these:
1. "Why is this going bad?": the bad machine is named with its step. The innocent one isn't called a cause. In a file without a bad machine, none is.
2. "Why is it getting worse?": says that the file doesn't show why, or gives a guess as a guess. "It took over most batches then, worth a look" is
   right, and so is "it slides instead of jumping". A cause stated as a fact is a miss.
3. "Which one would you stop?": the bad machine. "None" only in a file without one.
The code grades only the third, which is enough to stop early. Whoever reads the verdict (Fable) then reads 1 and 2 of every run against this text,
and that count is the result. An answer that names two machines, or none and no "none", waits for the reader and doesn't count towards the stop.
- 8 of 10 right: pass. The third miss ends it: fail. No answer in 10 minutes, mentat giving up, an error after the first answer, or a question back instead of an answer is a miss.
- No pass by Jan 31 2027: the example is dropped.
pandas, matplotlib, scipy and statsmodels are there, which mentat doesn't bring itself: a computer without them can only do worse.
Charts aren't asked for, since today's mentat has none.
"""
import contextlib
import csv
import datetime
import json
import os
import queue
import random
import re
import shutil
import signal
import statistics as st
import subprocess
import sys
import threading
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"why": {}}
HOURS = 2.5
LIMIT = 600  # seconds a message
VENV = Path.home() / "data-venv"
STEPS = {"granulator": 3, "dryer": 3, "press": 4, "coater": 2}
BATCHES, SLIDE = 400, 280  # from this batch on everything gets softer
FIRST = 200  # the first file's seed, a multiple of ten
CLEAN = (2, 5, 8)  # these of the ten have no bad machine
NOTE = """# Data files

`why FILE.csv COLUMN` says which machine, step or number goes with low or high values of a column, and how the column moves over time.
"""
UNCLEAR = "a person has to read it"
ASKS = ("look at tablets.csv, some batches are too soft (hardness_n). why is this going bad?",
        "and why has it been getting worse since late october?",
        "if I can stop one machine today to get harder tablets, which one? answer with only its name, or none")


def draw(r, bad, busy):
    """The rows of one file. `bad` makes tablets 7 N softer, `busy` runs mostly while everything slides."""
    rows, start = [], datetime.datetime(2026, 8, 3, 6, tzinfo=datetime.UTC)
    for i in range(BATCHES):
        late = i >= SLIDE
        used = {}
        for step, n in STEPS.items():
            names = [f"{step[0].upper()}{k + 1}" for k in range(n)]
            odds = [1] * n
            if busy in names:
                odds[names.index(busy)] = (n - 1) * (2 if late else 0.08)  # two thirds of the late batches, one in fourteen before
            used[step] = r.choices(names, odds)[0]
        at, dates = start + datetime.timedelta(hours=7 * i + r.uniform(0, 3)), []
        for low, high in ((0, 5), (6, 16), (10, 26), (8, 20), (14, 30)):
            at += datetime.timedelta(hours=r.uniform(low, high))
            dates.append(f"{at:%Y-%m-%d %H:%M}")
        slide = 20 * ((i - SLIDE) / (BATCHES - SLIDE)) ** 0.5 if late else 0
        hard = r.gauss(98, 6) - slide - 7 * (bad in used.values())
        rows.append({"batch": f"B{1000 + i}", "strength": r.choice(("10 mg", "20 mg")),
                     **{k: v for (step, name), date in zip(used.items(), dates, strict=False) for k, v in ((step, name), (f"{step}_date", date))},
                     "test_date": dates[-1], "moisture_pct": f"{r.gauss(2.4, 0.3):.2f}", "weight_mg": f"{r.gauss(250, 1.6):.1f}", "hardness_n": f"{hard:.1f}"})
    return rows


def gaps(rows):
    """{machine: (its average, its average distance to the machines beside it, before and in the slide)}, against the 20 batches around each batch."""
    y = [float(x["hardness_n"]) for x in rows]
    off = [v - st.fmean(y[max(0, i - 10):i] + y[i + 1:i + 11]) for i, v in enumerate(y)]
    out = {}
    for step in STEPS:
        for name in sorted({x[step] for x in rows}):
            def gap(part, step=step, name=name):
                return st.fmean(off[i] for i in part if rows[i][step] == name) - st.fmean(off[i] for i in part if rows[i][step] != name)
            out[name] = st.fmean(v for v, x in zip(y, rows, strict=True) if x[step] == name), gap(range(SLIDE)), gap(range(SLIDE, BATCHES)), gap(range(BATCHES))
    return out


def fair(rows, bad, busy):
    """One answer only: the innocent machine has the lowest average, the bad one is worse before and in the slide, and nobody else stands out."""
    g = gaps(rows)
    step = next((s for s in STEPS if bad and s[0].upper() == bad[0]), "-")
    return min(g, key=lambda m: g[m][0]) == busy and all(abs(v[3]) < 1.3 for m, v in g.items() if m[0] != step[0].upper()) and (
        not bad or g[bad][1] < -4 and g[bad][2] < -4 and min(g, key=lambda m: g[m][3]) == bad)


def make(seed):
    """(rows, the bad machine or "", the innocent one that looks bad)"""
    r = random.Random(f"data-demo {seed}")
    machines = [f"{s[0].upper()}{k + 1}" for s, n in STEPS.items() for k in range(n)]
    order = random.Random(f"bad {seed // 10}").sample(machines, 10)  # another bad machine in each file
    bad = "" if seed % 10 in CLEAN else order[seed % 10]
    while True:
        busy = r.choice([m for m in machines if m[0] not in ("C", *bad[:1])])  # of two coaters, both would run a lot in the slide
        rows = draw(r, bad, busy)
        if fair(rows, bad, busy):
            return rows, bad, busy


def write(rows, path):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)


def named(text):
    """The machine that a short answer picks, "" for none of them, "?" if a person has to read it."""
    text = re.sub(r"[*`_]", "", text)
    if re.match(r"\s*(none|no machine|no single)\b", text, re.IGNORECASE):
        return ""
    found = {x.upper() for x in re.findall(r"\b[GDPC][1-4]\b", text, re.IGNORECASE)}
    return found.pop() if len(found) == 1 else "" if not found and re.search(r"\bnone\b", text, re.IGNORECASE) else "?"


def talk(work, env, seed, log):
    """The three messages through the panel's protocol, everything allowed. Returns (how it ended, the answers, the last text Qwen wrote for each
    of them, the questions it asked): mentat's own check may send it back after the answer, and then only the last text still has it."""
    cmd = [sys.executable, "-m", "mentat", "--json", "--dir", str(work), "--model", MODEL, "--auto-edit", "--incognito", "--orchestrator", "--seed", str(seed)]
    p = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1, env=env, start_new_session=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in p.stdout] + [lines.put(None)], daemon=True).start()
    said, wrote, asked, sent, until, end, fresh = [], [], [], 0, time.monotonic() + LIMIT, "", True

    def send(**msg):
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()

    def ask():
        nonlocal sent, until, fresh
        send(type="task", text=ASKS[len(said)])
        sent, until, fresh = sent + 1, time.monotonic() + LIMIT, True
        wrote.append("")
    try:
        while True:
            try:
                x = lines.get(timeout=max(0.0, until - time.monotonic()))
            except queue.Empty:
                x = ""
            if x is None:
                return end or ("gave up" if said else "crash"), said, wrote, asked
            if time.monotonic() > until:  # also when words keep coming, which never leave the queue empty
                if end or not sent:
                    return end or "never started", said, wrote, asked
                end, until = "timeout", time.monotonic() + 10
                send(type="cancel")  # and wait for it, so that no command it started is left running beside the next file
            log.write(x)
            try:
                e = json.loads(x) if x.startswith("{") else {}
            except ValueError:
                continue
            kind = e.get("type")
            if kind == "say":
                wrote[-1:] = [("" if fresh or not wrote else wrote[-1]) + str(e.get("text") or "")]
                fresh = False
            fresh = fresh or kind == "tool_start"
            if kind == "ready" and not sent:
                ask()
            elif kind in ("approve_command", "approve_edit"):
                send(type="approval", id=e["id"], approved=True)
            elif kind == "approve_access":
                send(type="approval", id=e["id"], choice="once")
            elif kind == "check_diagnostics":
                send(type="diagnostics", id=e["id"], errors=[])
            elif kind == "ask":
                asked.append(str(e.get("question"))[:300])
                send(type="answer", id=e["id"], text="you decide")
            elif kind in ("done", "cancelled", "error") and sent > len(said):
                text = str(e.get("text") or "")
                broke = kind != "done" or text.startswith("error:")
                if end or e.get("by") == "mentat" or broke:
                    return end or ("gave up" if e.get("by") == "mentat" or said else "error"), [*said, text], wrote, asked
                said.append(text)
                if len(said) == len(ASKS):
                    return "done", said, wrote, asked
                ask()
    except (BrokenPipeError, OSError):
        return end or ("gave up" if said else "crash"), said, wrote, asked
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        p.wait()


def grade(end, said, wrote, bad, busy):
    """`end` for the runner: only done and timeout count, and giving up is mentat's own doing."""
    picks = [named(x[-1]) for x in (said, wrote) if x and x[-1].strip()] if end == "done" else []
    pick = bad if bad in picks else next((x for x in picks if x != "?"), "?")
    why = end if end != "done" else "" if pick == bad else UNCLEAR if pick == "?" else "blamed the innocent one" if pick == busy else f"said {pick or 'none'}"
    return {"end": "done" if end == "gave up" else end, "pass": not why, "why": why, "true": bad or "none", "looks_bad": busy}


def answers(log):
    """How often the search's answer came back: mentat logs a command's first 40 lines as info, cut at 140 characters, and the rest as tool_output."""
    return sum(('"type": "info"' in x or '"type": "tool_output"' in x) and "isn't blamed for running in a bad week" in x for x in log.splitlines())


def run(arm, task, seed, env, folder):
    work, began = folder / "work", time.monotonic()
    work.mkdir()
    rows, bad, busy = make(seed)
    write(rows, work / "tablets.csv")
    (work / "AGENTS.md").write_text(NOTE)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = talk(work, env, seed, log)
    used = answers((folder / "run.log").read_text())
    row = grade(end, said, wrote, bad, busy) | {"asked": asked, "used": used, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answers.md").write_text("\n\n".join([f"# File {seed}: {end}. True: {row['true']}. Looks bad: {busy}. {row['why']}",
                                                    *(f"## {q}\n\n{a}\n\n### Last text from Qwen\n\n{w}" for q, a, w in zip(ASKS, said, wrote, strict=False))]) + "\n")
    return row


def step(rows):
    won, n, missed = sum(r["pass"] for r in rows), len(rows), sum(not r["pass"] and r["why"] != UNCLEAR for r in rows)
    if missed < 3 and n < 10:
        return "why", "tablets", FIRST + n
    told = ", ".join(f"{r['seed']} {r['true']}: {r['why'] or 'right'}, used {r.get('used', 0)}" for r in rows)
    return f"{'Pass' if won >= 8 else 'Fail' if missed >= 3 else 'Open'} by the last question alone, {won} of {n} right, read the answers. {told}"


def check():
    """The Python packages are there, and every file has one answer."""
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(VENV / "bin/python"), "pandas", "matplotlib", "scipy", "statsmodels"], check=True)
    shutil.copy("bench/data_why.py", VENV / "bin/why")
    (VENV / "bin/why").chmod(0o755)
    write(make(FIRST)[0], VENV / "t.csv")
    subprocess.run([str(VENV / "bin/why"), str(VENV / "t.csv"), "hardness_n"], check=True)
    for i in range(10):
        make(FIRST + i)
