"""Do our own tests grade the five human requests? No model runs. (rule by Fable, Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/human-proof.py -f run=human-proof -f model=qwen3.5:4b -f tier=low -f cap=0.30

For each case (bench/selfhost/human.py): our tests fail on the bug by what they assert, and pass twice with the project's own fix. The tests
that the project has for the changed package pass before and after. The model that the card's setup loads is never asked anything.
- Fewer than four cases proven: the set is dropped, and we look at the person's own messages instead.
- Otherwise the unproven case is left out of bench/ladder/human-requests.py, and mentat may be tested. No test is changed after a model has run.
One corrected version of our tests may be proven again, if a mistake of ours broke them.
"""
import json
import subprocess
import sys
from pathlib import Path

MODEL = "qwen3.5:4b"
ARMS = {"proof": {}}
HOURS = 1.5
NEED = 4
sys.path.insert(0, str(Path.cwd() / "bench/selfhost"))
CASES = [c["id"] for c in json.loads(Path("bench/selfhost/human_tasks.json").read_text())]


def check():
    import human
    if not human.rented():
        raise ValueError("this runs an outside project's code: only on a rented card")
    human.install_go()


def run(arm, task, seed, env, folder):
    import human
    try:
        why = human.prove(human.CASES[task], folder)
    except (OSError, subprocess.SubprocessError) as e:  # the download or the build: void, and tried again
        (folder / "error.log").write_text(f"{e}\n{getattr(e, 'stdout', '')}\n{getattr(e, 'stderr', '')}")
        return {"end": f"{type(e).__name__}: {str(e)[:200]}"}
    (folder / "summary.json").write_text(json.dumps({"why": why}))  # the card's watchdog reads it as progress
    return {"end": "done", "pass": not why, "why": why}


def step(rows):
    good, bad = [r["task"] for r in rows if r["pass"]], [r for r in rows if not r["pass"]]
    told = "".join(f"\n- {r['task']}: {r.get('why')}" for r in bad)
    if len(CASES) - len(bad) < NEED:
        return f"Drop the set: {len(bad)} cases can't be graded.{told}"
    if left := CASES[len(rows):]:
        return "proof", left[0], 0
    return f"{len(good)} cases proven: {' '.join(good)}.{told}"
