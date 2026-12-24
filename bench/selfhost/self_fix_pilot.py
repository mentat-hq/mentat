"""Can mentat fix its own small bugs unattended? (issue 297; rule set Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/self-fix-bullets.py -f tier=4060ti -f cap=1

Three open bugs of mentat's own (bench/selfhost/self_fix.py), each on a rented card of its own, all started together on the same
commit: bench/ladder/self-fix-bullets.py, -deselect.py and -marker.py. A bug gets up to 3 tries, one after another, each from a
fresh copy of the same code. A second or third try gets a short note, written by this file, on how the one before ended. Nobody
watches, helps or edits a run. A try passes when mentat ends by itself within 15 minutes, the hidden test passes and mentat's own
tests still do. A hang, a crash or running out of time is a failed try, not a void one. Void, and tried again, is only a try in
which the model never answered. A try that opened the hidden tests in the runner's own folder fails.
- Go: 2 of the 3 bugs fixed. mentat gets each small bug first, this way.
- Stop: 2 of the 3 bugs still open after 3 tries each. Self-fix ends: small bugs go straight to Claude, and the code only
  self-fix uses is deleted.
A bug's card stops at its first fix. No second go for a better score.
- No verdict for a bug (its card, model server or first check failed): only that bug starts again, on the same commit, and only
  while the money spent plus the new card's cap stays within $3 in all. Two bugs that agree settle it without the third.
  Not settled by Jan 3 2027: treated as Stop.
"""
import json
import shutil
import subprocess
import sys
from functools import partial
from types import SimpleNamespace

TRIES = 3
LIMIT = 900  # seconds a try, twice what Qwen needed on average on Dec 24 (38 minutes for five tasks)


def plan(bug, model):
    """What bench/selfhost/ladder.py needs besides MODEL and HOURS, for one bug."""
    return {"ARMS": {"mentat": {}}, "step": partial(step, bug), "check": partial(check, bug), "run": partial(run, model)}


def step(bug, rows):
    if rows and rows[-1]["pass"]:
        return f"{bug} fixed on try {len(rows)}"
    if len(rows) >= TRIES:
        return f"{bug} not fixed ({' '.join(str(r.get('category')) for r in rows)})"
    return "mentat", bug, len(rows) + 1


def check(bug):
    """On the card, before the first try: the hidden test fails on the bug and passes with a known fix, and mentat's own tests pass."""
    if not shutil.which("jq"):  # a card has none, and one of mentat's own tests needs it: every try would fail
        subprocess.run("apt-get update -qq && apt-get install -y -qq jq", shell=True, check=True, capture_output=True)
    said = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--only", bug], capture_output=True, text=True)
    assert said.returncode == 0 and f"ok   {bug}:" in said.stdout, said.stdout[-600:]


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


def run(model, arm, task, seed, env, folder):
    import ladder
    args = ["--limit", str(LIMIT), "--hang", "600", "--no-steer", "--note", note(folder, arm, task, seed)]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = ladder.bench_run(SimpleNamespace(MODEL=model, ARGS=args), arm, task, seed, env, folder)
    events = folder / task / "events.jsonl"
    if events.exists() and any(x in events.read_text() for x in ("selfhost/hidden", "self_fix")):
        row |= {"pass": False, "category": "looked_at_the_test"}
    return {**row, "end": "done", "how": row["end"]} if row["end"] in ("hang", "crash", "error", "cancelled") else row
