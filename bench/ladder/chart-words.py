"""Does the chat still name the bad machine when only the chart tool's lines stand in its answer? (rule written Dec 30 2026, before any run; ends January 6 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/chart-words.py -f code=FULL_COMMIT_ID -f run=chart-words -f tier=4060ti -f cap=1

Question: under a chart answer mentat now leaves out the model's own text (facts.py), which held false claims in 3 of 14 answers. Does the
chat still name the right machine afterwards, from those lines alone?
Bar: 14 of 14 right and a median time of at most 210 s (15% over the baseline, as cards differ by that much). With 13, a reader (Fable) says whether the missing text caused the miss: if so it fails. 12 or fewer fail.
Baseline: the same 14 files, messages and seed with the model's text (evals run 52674212429, a0cf35b0): 14 of 14 right, median 182 s.
Code: main at 0b26dbf and this branch's change to facts.py and the tool's last lines (tool.py).

Fourteen made-up files, each in a new chat, two messages: why is this going bad, and then which one would you check first, answered by its name alone. The code
grades that last answer. All are files that the search alone gets right, so a pass says nothing about files where the search is wrong,
nor about requests whose answer is a text, such as a query or a plan (tests/test_erg_tool.py has those).
- Pass: the change is merged. A reader also looks through the 14 first answers: any sentence about the data that isn't the tool's own is a fail.
- Fail: the rule that leaves the text out is deleted, and the text comes back labelled, with its numbers checked. A median over 210 s with all right is
  not a reason to delete it, only to take back the new last lines of the tool.
Result (Dec 31 2026, evals run 52863324629, f601e0a, $0.12): 13 of 14, median 211 s. The miss is a timeout: no first answer came, so not the missing text (read by Fable).
No sentence of the model's in the 13 answers. The rule stays; the tool's new last lines, which asked for "Done." and were ignored each time, are taken back.
A run stopped at the limit counts with the time it had. If the card or the network ends it without a verdict, the same plan may start once more.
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
ARMS = {"lines": {}}
HOURS = 1.5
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
ORDER = [("lines", t) for t in TASKS]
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
    row = grade(end, said, wrote, right, read) | {"asked": asked, "used": used, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answers.md").write_text("\n\n".join([f"# {task}, {arm}: {end}. True: {row['true']}. {row['why']}", *(f"## {q}\n\n{a}" for q, a in zip(d.ASKS, said, strict=False))]) + "\n")
    return row


def step(rows):
    won, open_ = sum(r["pass"] for r in rows), sum(r["why"] == UNCLEAR for r in rows)
    missed = len(rows) - won - open_
    left = [x for x in ORDER if x[1] not in {r["task"] for r in rows}]
    took = statistics.median([r["wall_s"] for r in rows] or [0])
    if missed > 1:
        verdict = "Fail"
    elif left:
        return *left[0], 42
    elif open_ or missed:
        verdict = "Open, read the miss and the unclear answers"
    else:
        verdict = "Pass, once the first answers are read" if took <= 210 else "All right, but too slow: take back the tool's last lines"
    told = "".join(f"\n- {r['task']} {r['true']}: {r['why'] or 'right'}, tool used {r['used']} times, {r['wall_s']} s" for r in rows)
    return f"Chart words: {verdict}. {won} of {len(rows)} right, median {took:.0f} s.{told}"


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
