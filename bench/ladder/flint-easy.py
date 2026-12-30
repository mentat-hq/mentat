"""Is Flint 1.1 faster than qwen3.8:27b-q3 in mentat on tasks that Qwen solves? (rule by Fable, Dec 30 2026, written before any run; ends Jan 6 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/flint-easy.py -f tier=4060ti -f cap=1 -f run=flint-easy

Question: does Flint 1.1 (UD-IQ3_XXS, 14.6 GB) solve Qwen's solid tasks as often and clearly faster, inside mentat, on one 16 GB card?
Bar: over 6 tasks x 2 seeds Flint passes at least as many as Qwen, and its median time per passed run is at least 30% lower. Else dropped.
Baseline: qwen3.8:27b-q3 on the same card, commit, tasks and seeds, run side by side here. No older run counts.
Code: 56dcad4

- The tasks are the guard's six solid ones (docs/self-hosting-benchmark.md), 30 minutes a run. A timeout or a wrong result is a fail.
- A run that looked at the merged fix never counts as a pass, for either model (bench/selfhost/outside.py).
- Time is run.py's wall_s: mentat's work, without loading the model or grading. The server starts anew before every run, for both.
- It stops once no result still possible could change the verdict. No retries, and nothing in mentat is tuned for Flint. Errors and crashes
  aren't results: ladder.py repeats them, and over 1 in 10 means no verdict.
- At most $3 in all. Out of time on the first card: only the missing pairs run on another one, by this same rule.
- "card" in the verdict is the most memory the card had in use, GB of 10^9 bytes. It decides nothing: a rented card has no desktop on it.
- A pass makes Flint a candidate, no more: next is a full round, and the person is asked before a default changes.

Flint's setup is flint-screen.py's: its maker's sampling, mentat's own preset with 32k context, one entry added in a copy of this commit.
Both models run from that copy.
"""
import importlib.util
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"  # the box downloads this one, check() the other
ARMS = {"qwen": {}, "flint": {}}
HOURS = 3.75  # no run starts after this
DOWNLOAD_GB = 14.7
TASKS = ("pr204", "pr261", "pr201", "pr206", "pr264", "pr326")
SEEDS = (42, 43)
FASTER, LIMIT = 0.7, 1800
# This file runs on the card as a copy elsewhere, with the repo as the working folder
_spec = importlib.util.spec_from_file_location("flint_screen", Path.cwd() / "bench/ladder/flint-screen.py")
flint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(flint)
flint.PART, flint.PARTS = "easy", {"easy": TASKS[1:]}


def check():
    """The box's setup left Qwen loaded: flint-screen's check wants the card empty."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": "src"}
    subprocess.run([sys.executable, "-m", "mentat", "engine", "stop"], env=env, check=True, timeout=120)
    for _ in range(12):
        if flint.card() <= 300:
            break
        time.sleep(5)
    flint.check()


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    flint.alive()
    flint.mentat("-m", "mentat", "engine", "stop")
    flint.mentat("-m", "mentat", "engine", "start")
    over, most = threading.Event(), [0]

    def watch():
        while not over.wait(10):
            most[0] = max(most[0], flint.card())
    threading.Thread(target=watch, daemon=True).start()
    try:
        plan = SimpleNamespace(MODEL=flint.NAME if arm == "flint" else MODEL,
                               ARGS=["--limit", str(LIMIT), "--hang", "600", "--harness", str(flint.TRIAL)])
        row = bench_run(plan, arm, task, seed, env, folder)
    finally:
        over.set()
    log = flint.server_log()
    (folder / "server.log").write_text(log.read_text(errors="replace") if log.exists() else "")
    # Other names than ladder.py's: it voids a pair whose speeds differ, and here the two models' speeds are the question
    return {**row, "tok_s": None, "pace": None, "probe": row.get("tok_s"), "gb": round(most[0] * 2**20 / 1e9, 1)}


def good(f, q):
    """The bar, on the seconds of each model's passed runs."""
    return bool(f) and len(f) >= len(q) and (not q or statistics.median(f) <= FASTER * statistics.median(q))


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    f, q = ([r["wall_s"] for r in rows if r["arm"] == arm and r["pass"]] for arm in ("flint", "qwen"))
    left = [(arm, t, s) for s in SEEDS for i, t in enumerate(TASKS) for arm in (("qwen", "flint") if (i + s) % 2 else ("flint", "qwen"))
            if (arm, t, s) not in got]
    nf, nq = (sum(x[0] == arm for x in left) for arm in ("flint", "qwen"))
    ways = [(a, b) for a in range(nf + 1) for b in range(nq + 1)]  # how many of the missing runs pass
    if not any(good(f + [0] * a, q + [LIMIT] * b) for a, b in ways):
        end = "Drop Flint 1.1"
    elif all(good(f + [LIMIT] * a, q + [0] * b) for a, b in ways):
        end = "Flint 1.1 is a candidate"
    else:
        return left[0]
    return f"{end}, after {len(rows)} of 24 runs. {says('flint', rows, f)} {says('qwen', rows, q)}"


def says(arm, rows, times):
    mine = [r for r in rows if r["arm"] == arm]
    looked = sum(r.get("category") == "looked_outside" for r in mine)
    lost = " ".join(f"{r['task']}-{r['seed']}" for r in mine if not r["pass"])
    return (f"{arm}: {len(times)} of {len(mine)} passed" + (f", median {statistics.median(times) / 60:.1f} min" if times else "")
            + f", card {max((r.get('gb') or 0 for r in mine), default=0)} GB" + (f", looked {looked}" if looked else "")
            + (f", failed {lost}" if lost else "") + ".")
