"""Can mentat fix its own small bugs unattended? (issue 297; rule set Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/self-fix.py -f tier=4060ti -f cap=1

Three open bugs of mentat's own (bench/selfhost/self_fix.py), up to 3 tries each, on one rented card. Every try starts from a
fresh copy of the same commit. A second or third try gets a short note, written by this file, on how the one before ended.
Nobody watches, helps or edits a run. A try passes when mentat ends by itself within 15 minutes, the hidden test passes and
mentat's own tests still do. A hang, a crash or running out of time is a failed try, not a void one. Void, and tried again, is only a try in which the model
never answered. A try that opened the hidden tests in the runner's own folder fails.
- Go: 2 of the 3 bugs fixed. mentat gets each small bug first, this way.
- Stop: 2 of the 3 bugs still open after 3 tries each. Self-fix ends: small bugs go straight to Claude, and the code only
  self-fix uses is deleted.
Every bug gets its first try before any gets a second. The test ends as soon as the rule is settled. No second go for a better score.
- No verdict (the card, the model server or the check before the first try failed): started again, at most 3 starts in all, so
  $3. Still none by Jan 3 2027: treated as Stop.
"""
import json
import subprocess
import sys
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
ARMS = {"mentat": {}}
BUGS = ["self-bullets", "self-deselect", "self-marker"]
TRIES, NEED = 3, 2
LIMIT = 900  # seconds a try, twice what Qwen needed on average on Dec 24 (38 minutes for five tasks)
HOURS = 3.75  # at most 7 tries of 15 minutes, each with up to 9 of grading, and half an hour of checks before them


def step(rows):
    tries = {b: [r for r in rows if r["task"] == b] for b in BUGS}
    fixed = [b for b in BUGS if any(r["pass"] for r in tries[b])]
    lost = [b for b in BUGS if b not in fixed and len(tries[b]) >= TRIES]
    if len(fixed) >= NEED or len(lost) > len(BUGS) - NEED:
        said = [f"{b} fixed on try {len(tries[b])}" if b in fixed else
                f"{b} not fixed ({' '.join(str(r.get('category')) for r in tries[b])})" for b in BUGS]
        return ("Go" if len(fixed) >= NEED else "Stop") + f": {len(fixed)} of {len(BUGS)} fixed. {', '.join(said)}"
    bug = next((b for b in BUGS if not tries[b]), None) or next(b for b in BUGS if b not in fixed + lost)
    return "mentat", bug, len(tries[bug]) + 1


def check():
    """On the card, before the first try: each hidden test fails on the bug and passes with a known fix, and mentat's own tests pass."""
    said = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--only", ",".join(BUGS)], capture_output=True, text=True)
    assert said.returncode == 0 and said.stdout.count("\nok ") + said.stdout.startswith("ok ") == len(BUGS), said.stdout[-600:]


def note(folder, arm, task, seed):
    """How the try before ended, in up to three lines. It never says what the hidden test looks at."""
    before = sorted(folder.parent.glob(f"*-{arm}-{task}-{seed - 1}")) if seed > 1 else []
    if not before:
        return ""
    r = json.loads((before[-1] / "summary.json").read_text())["results"][0]  # a void try is made again, so the last one counted
    log = (before[-1] / task / "check.log").read_text()
    broke = [x.split(" - ")[0].removeprefix("FAILED ") for x in log.splitlines() if x.startswith("FAILED ") and "test_self_" not in x]
    how = {"done": "it finished", "timeout": f"it ran out of time after {LIMIT // 60} minutes"}.get(r["end"], "it stopped before it was finished")
    lines = [f"An earlier try at this failed: {how}. You start again from the original code.",
             f"It changed {', '.join(r['changed'][:4])}." if r["changed"] else "It changed no file."]
    if broke:
        lines.append(f"These tests of the project failed afterwards: {', '.join(broke[:4])}.")
    elif r["changed"] and not r["task_ok"]:
        lines.append("The bug was still there, at least in one of the cases described above.")
    return "\n".join(lines)


def run(arm, task, seed, env, folder):
    sys.path.insert(0, "bench/selfhost")
    import ladder
    args = ["--limit", str(LIMIT), "--hang", "600", "--no-steer", "--note", note(folder, arm, task, seed)]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = ladder.bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, task, seed, env, folder)
    events = folder / task / "events.jsonl"
    if events.exists() and any(x in events.read_text() for x in ("selfhost/hidden", "self_fix")):
        row |= {"pass": False, "category": "looked_at_the_test"}
    return {**row, "end": "done", "how": row["end"]} if row["end"] in ("hang", "crash", "error", "cancelled") else row
