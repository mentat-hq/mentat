"""Can mentat now fix the two bugs that its first self-fix trial left open? (issue 297; rule by Fable, Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/self-fix-check.py -f run=NAME-BUG -f tier=4060ti -f cap=0.40

BUG, the end of the run's name, is deselect or marker: one card each, both started together on the same commit of main
(bench/selfhost/self_fix.py). In the first trial all six tries on them ran out of 15 minutes; one had the right fix on disk 5 seconds late.
A bug gets up to 2 tries of 30 minutes, the benchmark's usual limit, each from a fresh copy. The second gets a note, written by this
file, on what the one before did and had in mind. Nobody watches, helps or edits a run. A try passes when mentat ends by itself in time, the
hidden test passes and mentat's own tests still do. main holds both fixes by now, so a try that looks outside its own copy fails.
- Both fixed: a new trial starts, on the three newest small bugs that a merged pull request fixed together with a test.
- Otherwise: one more check, only after another improvement was kept (split plans, files hidden from view, thoughts dropped).
- $0.75 at most for both. A bug whose card broke before a try, or whose tries all
ended in an engine error, has no result and may start again once within that money.
These two bugs were used to improve mentat, so a pass opens the trial and says nothing about new bugs.

ON THIS BRANCH ONLY (Dec 26 2026, asked for by the maintainer; rule written before the runs): the worker thinks at low, not at medium.
At medium the last check (main a2843110) fixed neither bug: 0 of 4 tries, 3 of them out of time.
- A first try that changed no file ends its bug at once.
- No bug fixed: low is dropped for these bugs.
- A bug fixed: the same bug once more at medium on the same main, since main also got three fixes (#1324) after the last check. Medium fixes
  it too: low is dropped. Medium misses it: low goes on to a paired test on the benchmark's tasks, where it was slower on Dec 24 (53 against 38 minutes).
- $0.80 at most for low, $0.40 for each medium run after it.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
ARMS = {"mentat": {}}
HOURS = 2  # 2 tries of 30 minutes, each with up to 9 of grading, and half an hour of checks before them
TRIES, LIMIT = 2, 1800
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
BUG = next((b for b in ("deselect", "marker") if OUT.endswith(f"-{b}")), "")  # the folder has the run's name
ROOT = Path.cwd()


def check():
    """On the card, before the first try: the hidden test fails on the bug and passes with a known fix, and mentat's own tests pass."""
    if not BUG:
        raise ValueError("the run's name must end in -deselect or -marker")
    if not shutil.which("jq"):  # a card has none, and one of mentat's own tests needs it
        subprocess.run("apt-get update -qq && apt-get install -y -qq jq", shell=True, check=True, capture_output=True)
    said = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--only", f"self-{BUG}"], capture_output=True, text=True)
    if said.returncode or f"ok   self-{BUG}:" not in said.stdout:
        raise ValueError(said.stdout[-600:])


def step(rows, bug=BUG):
    if rows and rows[-1]["pass"]:
        return f"{bug} fixed on try {len(rows)}"
    if len(rows) >= TRIES or rows and rows[-1].get("changed") == 0:
        return f"{bug} not fixed ({' '.join(str(r.get('category')) for r in rows)})"
    return "mentat", f"self-{bug}", len(rows) + 1


def shortened(diff, room=3000):
    """Something of every changed file, tests last: a long first file must not push the others out."""
    parts = sorted((p for p in re.split(r"(?m)^(?=diff --git )", diff) if p.strip()), key=lambda p: p.startswith("diff --git a/tests/"))
    out = []
    for i, part in enumerate(parts):
        share = room // (len(parts) - i)
        out.append(part if len(part) <= share else part[:share] + "\n(cut)\n")
        room -= min(len(part), share)
    return "".join(out).strip()


def note(folder, arm, task, seed):
    """What the try before did and had in mind. It never says what the hidden test looks at."""
    before = sorted(folder.parent.glob(f"*-{arm}-{task}-{seed - 1}")) if seed > 1 else []
    if not before:
        return ""
    r, old = json.loads((before[-1] / "summary.json").read_text())["results"][0], before[-1] / task  # a void try is made again: the last counts
    if looked_outside(old / "events.jsonl"):
        return ""  # what it saw must not reach the next try
    late = r["end"] == "timeout"
    how = {"done": "it finished"}.get(r["end"], f"it ran out of time after {LIMIT // 60} minutes" if late else "it stopped before it was finished")
    lines = [f"An earlier try at this failed: {how}. You start again from the original code.",
             f"It had changed {', '.join(r['changed'][:4])}." if r["changed"] else "It had changed no file yet."]
    broke = [x.split(" - ")[0].removeprefix("FAILED ") for x in (old / "check.log").read_text().splitlines()
             if x.startswith("FAILED ") and "test_self_" not in x]
    if broke := [t for t in broke if t.split("::")[0] not in r["changed"]]:  # a test it wrote itself is no test of the project
        lines.append(f"These tests of the project failed afterwards: {', '.join(broke[:4])}.")
    elif r["changed"] and r["end"] == "done" and not r["task_ok"]:
        lines.append("The bug was still there, at least in one of the cases described above.")
    if late:
        lines.append("It was only unfinished: its idea may be right. Once you know the fix, make the edit and test it.")
    if diff := (old / "diff.patch").read_text().strip():
        lines.append(f"Its change, unchecked:\n{shortened(diff)}")
    elif thoughts := thinking(old / "events.jsonl"):
        lines.append(f"The end of its thoughts, unchecked:\n{thoughts[-1500:]}")
    return "\n".join(lines).replace("`", "")  # mentat reads a name in backticks as one that the task asks for


def events(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def thinking(path):
    return "".join(str(e.get("text") or "") for e in events(path) if e.get("type") == "think").strip()


def looked_outside(path):
    """Did it reach for the fixed code? Its copy is in /tmp. A command must not name the home folder (apart from hidden folders such as
    ~/.cache), where main and the results are, or the ways from the copy's git into main. No output may hold a path of main's code either."""
    home = re.escape(str(ROOT.parent))
    asked = re.compile(rf"(?:{home}|\$\{{?HOME\}}?)(?![\w-]|/\.)|(?<![\w/])~/(?!\.)|\bcd ~|{re.escape(str(ROOT))}(?![\w-])"
                       r"|selfhost/hidden|self_fix|info/alternates|git fsck|--batch-all-objects")
    got = re.compile(rf"{re.escape(str(ROOT))}/(?:src|bench|tests|\.git)/|{home}/results/")
    return any((got if e.get("type") == "tool_output" else asked).search(json.dumps(e))
               for e in events(path) if e.get("type") in ("tool_start", "approve_command", "tool_output"))


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    args = ["--limit", str(LIMIT), "--hang", "600", "--no-steer", "--note", note(folder, arm, task, seed)]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, task, seed, env, folder)
    if results := json.loads((folder / "summary.json").read_text()).get("results"):
        row["changed"] = len(results[0]["changed"])
    if looked_outside(folder / task / "events.jsonl"):
        row |= {"pass": False, "category": "looked_outside"}
    return {**row, "end": "done", "how": row["end"]} if row["end"] in ("hang", "crash", "error", "cancelled") else row
