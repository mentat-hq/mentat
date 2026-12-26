"""Does Qwen use the search when it is a listed tool, and does its answer reach the person? (rule written Dec 26 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/data-why.py -f code=BRANCH -f run=data-why -f tier=4060ti -f cap=1

Seven of data-demo.py's made-up tablet files: a bad machine in five, none in two, and in all of them everything gets softer from late October on. One
message in a new chat: "look at tablets.csv, some batches are too soft (hardness_n). why is this going bad?". No note names the tool, MENTAT_CHART_TOOL=1
lists it. File and column are named and the file is in git, so finding them isn't tested here, and neither is a second message.
Right means: Qwen called the tool, and the search's own first sentence is in the reply and names the bad machine, or says that nothing stands out in a
file without one. A reply that names another machine besides counts for nothing until it is read. Whoever reads the verdict (Fable) reads every reply:
- Qwen's words call another machine the cause, or state a cause for the slide as a fact: a miss.
- A comparison of mentat's own names the innocent machine, but the reply still gives the search's answer: right, and a thing to fix in mentat.
A timeout, giving up or a crash after the first answer is a miss, since the person has no answer then. What the engine broke is run again.
- 6 of 7 right: pass. The search goes on to the 20 bigger files, and the demo thread runs its ten files with it.
- The second miss ends it: fail. Not called: read how Qwen began, and change the tool's description once, with one repeat on seeds 215 to 219, 211, 213.
  Called and still wrong: the way of the lines to the person is broken, which is mentat's own fault and needs no repeat with Qwen.
- No pass by Jan 9 2027: the switch goes, and with it the tool.
"""
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"tool": {"MENTAT_CHART_TOOL": "1"}}
HOURS = 1.5
SEEDS = (205, 206, 207, 208, 209, 201, 203)  # 205 and 208 have no bad machine
UNCLEAR = "a person has to read it"
HEAD, NOTHING = " lower with ", "No step, tool or number stands out behind hardness_n."


def demo():
    spec = importlib.util.spec_from_file_location("data_demo", "bench/ladder/data-demo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.ASKS = m.ASKS[:1]
    return m


def grade(end, text, bad, used=True):
    """What stands in the reply as the search's own sentence, against the machine that is bad."""
    if end != "done" or not used:
        return {"end": "done" if end == "gave up" else end, "pass": False, "used": used, "why": end if end != "done" else "the tool wasn't called"}
    found = [x for x in text.splitlines() if NOTHING in x or "hardness_n runs " in x and HEAD in x]
    right = bool(found) and (NOTHING in found[0] if not bad else f" {bad} than with " in found[0])
    named = [set(re.findall(r"\b[GDPC][1-4]\b", x)) for x in text.splitlines() if x not in found[:1] and not x.startswith("|")]
    others = any(m and bad not in m for m in named)  # beside the bad machine a line may name those it is compared with
    why = "wrong" if found and not right else "the search's sentence isn't in the reply" if not found else UNCLEAR if others else ""
    return {"end": end, "pass": not why, "used": used, "why": why}


def run(arm, task, seed, env, folder):
    d, work, began = demo(), folder / "work", time.monotonic()
    work.mkdir()
    rows, bad, busy = d.make(seed)
    d.write(rows, work / "tablets.csv")
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, _, asked = d.talk(work, env, seed, log)
    text = said[-1] if said else ""
    used = bool(re.search(r"→ chart\([^\n]*\b(?:what|chart)=", (folder / "run.log").read_text().replace("\\u2192", "→")))  # not only the list of columns
    row = grade(end, text, bad, used) | {"true": bad or "none", "looks_bad": busy, "asked": asked, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answers.md").write_text(f"# File {seed}: {end}. True: {row['true']}. Looks bad: {busy}. {row['why']}\n\n{text}\n")
    return row


def step(rows):
    won, missed, left = sum(r["pass"] for r in rows), sum(not r["pass"] and r["why"] != UNCLEAR for r in rows), len(SEEDS) - len(rows)
    if missed < 2 and left:
        return "tool", "tablets", SEEDS[len(rows)]
    told = ", ".join(f"{r['seed']} {r['true']}: {r['why'] or 'right'}" for r in rows)
    return f"{'Fail' if missed > 1 else 'Pass' if won > 5 else 'Open'}, {won} of {len(rows)} right, read the answers. {told}"


def check():
    """The Python packages are there as in data-demo.py, and the search alone answers all seven files."""
    d = demo()
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(d.VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(d.VENV / "bin/python"), "pandas", "matplotlib", "scipy", "statsmodels"], check=True)
    sys.path.insert(0, "src")
    from mentat.erg import chart, tool
    if not tool.wanted(Path("."), d.ASKS[0]):
        raise SystemExit("the tool isn't listed for this message")
    for seed in SEEDS:
        rows, bad, _ = d.make(seed)
        d.write(rows, d.VENV / "t.csv")
        said = chart.answer(d.VENV / "t.csv", {"chart": "why", "y": "hardness_n"}, d.VENV / "home").text()
        if not grade("done", said, bad)["pass"]:
            raise SystemExit(f"the search is wrong on file {seed}: {said[:200]}")
