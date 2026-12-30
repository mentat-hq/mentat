"""Should a worker get the chart tool, or does it go? The last test of the switch CHART_TOOL (rule written Dec 29 2026, before any run; ends Jan 9 2027).

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/chart-tool.py -f code=FULL_COMMIT_ID -f run=chart-tool-2 -f tier=4060ti -f cap=1

Question: does the tool save much of the wait and name the right machine no less often?
Bar: at least 11 of 14 right with the tool, no fewer than without, and a median time of at most 70% of that without.
Baseline: the first test (run 52347331748), which asked for 3 more right answers and failed: 11 of 14 with it, 9 without. It also took half the time, 130 s
against 259 s at the median. Nobody had asked for that, so it has to show up again, on new files.
Code: main at f302e06a and this branch's change, which tells a fall on all tools apart from the bad machine (why.py).

Fourteen made-up files, each in a new chat, two messages: why is this going bad, and then which one would you check first, answered by its name alone. The code
grades that last answer, the same way with the tool and without it. The seeds are the first from 601 (big) and 311 (small) on that the search alone gets
right, with as many clean files as in the first test (603 is wrong, 315 would have been a second small clean one). So this tests its way through
Qwen to the person, not the search (that is search_check.py's job): a pass says nothing about files where the search is wrong.
- Eight big files from bench/erg/search_check.py: 300 batches, 20 to 40 steps, tablets, battery cells, crackers or wafers. Six have one tool 1.5 spreads low.
- Six tablet files from data-demo.py: 4 steps, everything gets softer late, and an innocent machine looks bad. Five have a bad one.
Each file runs with the tool (arm "tool") and without ("plain") right after each other, and which one is first takes turns, for big and small files alike, so a card that slows
down hits both. ladder.py's own check of the card's speed doesn't act here.
- Pass: the bar is met. The switch goes and the tool stays, for everyone.
- Fail: anything else. The tool, its lines in the agent and the switch are deleted. There is no third test. If the card or the network ends it
  without a verdict, the same plan may start once more; its finished runs are not looked at before.
The time is a whole run, both answers. A run stopped at the limit counts with the time it had. A timeout, giving up or a crash after the first answer is a miss.
An answer that nobody can read by code waits for the reader (Fable) and doesn't count towards a stop.
"""
import importlib.util
import json
import random
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path.cwd() / "src"), str(Path.cwd() / "bench/erg")]  # a rented card runs a copy of this file from elsewhere, in the repo's folder

MODEL = "qwen3.8:27b-q3"
ARMS = {"tool": {"MENTAT_CHART_TOOL": "1"}, "plain": {"MENTAT_CHART_TOOL": "0"}}
HOURS = 3.5
UNCLEAR = "a person has to read it"
KINDS = {  # file, one unit, the word for a machine, the measurement, its middle and spread, how people complain
    "tablets": ("tablets.csv", "batch", "machine", "hardness_n", 95, 4, "some batches are too soft"),
    "cells": ("cells.csv", "cell_batch", "station", "capacity_mah", 3000, 25, "capacity is too low on some of them"),
    "crackers": ("crackers.csv", "batch", "line", "crispness", 60, 3, "some batches aren't crisp enough"),
    "wafers": ("lots.csv", "lot", "tool", "thickness_nm", 91, 2, "thickness is low on some lots"),
}
BIG = {f"{kind}-{i}": (kind, seed, planted) for i, (kind, seed, planted) in enumerate(zip([*KINDS, *KINDS], (601, 602, 604, 605, 606, 607, 608, 609), (True, True, False, True, True, False, True, True)))}  # files that the search alone gets right
SMALL = {f"soft-{seed}": seed for seed in (311, 312, 313, 314, 316, 317)}  # 312 has no bad machine
TASKS = [t for pair in zip(BIG, [*SMALL, None, None]) for t in pair if t]
ORDER = [(arm, t) for t in TASKS for arm in (ARMS if [*(BIG if t in BIG else SMALL)].index(t) % 2 == 0 else reversed(ARMS))]
FIRST = "look at {file}, {complaint} ({y}). why is this going bad?"
LAST = "which one {word} would you check first? answer with only {how}, or none"


def demo():
    spec = importlib.util.spec_from_file_location("data_demo", "bench/ladder/data-demo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def big(task):
    """(file name, its lines, the bad (step, tool) or None, the two messages)"""
    import search_check
    kind, seed, planted = BIG[task]
    file, unit, word, y, middle, spread, complaint = KINDS[kind]
    head, rows, _, cause, _ = search_check.tablets(random.Random(seed), planted)
    at = head.index("hardness")
    head = [{"batch": unit, "hardness": y}.get(c, c.replace("tool step", f"{word} step")) for c in head]
    rows = [[*r[:at], f"{middle + spread * (float(r[at]) - 100):.2f}", *r[at + 1:]] for r in rows]
    bad = tuple(re.findall(r"\d+", cause)) or None
    return file, [head, *rows], bad, (FIRST.format(file=file, complaint=complaint, y=y), LAST.format(word=word, how=f"the step and the {word}, such as step2 T1"))


def picked(text):
    """The step and tool that a short answer names, None for none, "?" if a person has to read it."""
    text = re.sub(r"[*`_]", "", text)
    found = {(a, b) for a, b in re.findall(r"step\s*(\d+)\W+(?:\w+\W+)?T(\d+)\b", text, re.IGNORECASE)}
    return found.pop() if len(found) == 1 else None if not found and re.search(r"\b(none|no (?:machine|station|line|tool|single))\b", text, re.IGNORECASE) else "?"


def files(task, d):
    """(file name, lines, the right answer, the messages, how to read an answer)"""
    if task in BIG:
        return *big(task), picked
    rows, bad, _ = d.make(SMALL[task])
    lines = [list(rows[0]), *(list(r.values()) for r in rows)]
    return "tablets.csv", lines, bad, (FIRST.format(file="tablets.csv", complaint=KINDS["tablets"][6], y="hardness_n"), LAST.format(word="machine", how="its name")), d.named


def write(path, lines):
    path.write_text("\n".join(",".join(map(str, x)) for x in lines) + "\n")


def grade(end, said, wrote, right, read):
    """`end` for the runner: only done and timeout count, and giving up is mentat's own doing."""
    picks = [read(x[-1]) for x in (said, wrote) if x and x[-1].strip()] if end == "done" else []
    pick = right if right in picks else next((x for x in picks if x != "?"), "?")
    why = end if end != "done" else "" if pick == right else UNCLEAR if pick == "?" else f"said {pick or 'none'}"
    return {"end": "done" if end == "gave up" else end, "pass": not why, "why": why, "true": str(right or "none")}


def run(arm, task, seed, env, folder):
    d, work, began = demo(), Path.home() / "chart-work" / f"{task}-{seed}", time.monotonic()  # Qwen reads this path, so it doesn't name the arm
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    file, lines, right, d.ASKS, read = files(task, d)
    write(work / file, lines)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    shutil.move(work, folder / "work")
    used = len(re.findall(r"→ chart\(", (folder / "run.log").read_text().replace("\\u2192", "→")))
    if used and arm == "plain":
        end = "switched on"  # void: the tool was there without its switch
    row = grade(end, said, wrote, right, read) | {"asked": asked, "used": used, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answers.md").write_text("\n\n".join([f"# {task}, {arm}: {end}. True: {row['true']}. {row['why']}", *(f"## {q}\n\n{a}" for q, a in zip(d.ASKS, said, strict=False))]) + "\n")
    return row


def step(rows):
    mine = {arm: [r for r in rows if r["arm"] == arm] for arm in ARMS}
    won, open_ = ({arm: sum(f(r) for r in mine[arm]) for arm in ARMS} for f in (lambda r: r["pass"], lambda r: r["why"] == UNCLEAR))
    could = len(TASKS) - (len(mine["tool"]) - won["tool"] - open_["tool"])  # right with the tool at the most
    done = {(r["arm"], r["task"]) for r in rows}
    left = [x for x in ORDER if x not in done]
    took = {arm: statistics.median([r["wall_s"] for r in mine[arm]] or [0]) for arm in ARMS}
    slow = 10 * took["tool"] > 7 * took["plain"]  # over 70%, without rounding
    if could < 11 or won["plain"] > could or not left and slow:
        verdict = "Fail"
    elif left:
        return *left[0], 42
    else:
        verdict = "Pass" if won["tool"] >= max(11, won["plain"] + open_["plain"]) else "Open, read the unclear answers"
    told = "".join(f"\n- {r['arm']} {r['task']} {r['true']}: {r['why'] or 'right'}, tool used {r['used']} times, {r['wall_s']} s" for r in rows)
    return (f"Chart tool: {verdict}. With it {won['tool']} of {len(mine['tool'])} right, without {won['plain']} of {len(mine['plain'])}. "
            f"Median time {took['tool']:.0f} s with it, {took['plain']:.0f} s without.{told}")


def check():
    """The Python packages are there as in data-demo.py, the tool is listed for these messages, and the search alone answers every file."""
    d = demo()
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(d.VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(d.VENV / "bin/python"), "pandas", "matplotlib", "scipy", "statsmodels"], check=True)
    subprocess.run([str(d.VENV / "bin/python"), "-c", "import pandas, matplotlib.pyplot, scipy.stats, statsmodels.api"], check=True)  # slow only once
    if wrong := alone(d, d.VENV):
        raise SystemExit(f"the search alone is wrong on {wrong}")


def alone(d, folder):
    """The files that the search by itself gets wrong: nobody can ask the tool for more than that."""
    from mentat.erg import chart, tool
    wrong = []
    for task in TASKS:
        file, lines, right, asks, _ = files(task, d)
        write(folder / file, lines)
        y = re.search(r"\((\w+)\)", asks[0])[1]
        said = chart.answer(folder / file, {"chart": "why", "y": y}, folder / "home").head
        first = said.split(" than with ")[0]
        found = None if said.startswith("No step") else picked(first) if task in BIG else d.named(first)
        if (found or None) != (right or None) or not tool.wanted(folder, asks[0]):
            wrong.append(f"{task}: {right}, {said[:120]}")
    return wrong
