"""Does mentat still solve its tasks when the conductor has a slot of its own? (rule written Dec 25 2026, before any run)

The second slot (MENTAT_SECOND_SLOT=1) takes 6k of the worker's 32k context. The conductor's answers were measured already: 7 to 9 s
beside a worker, not 15. This asks only what the smaller context costs. qwen3.8:27b-q3, seed 42, 30 minutes a task, nobody types.

The 14 tasks that passed in the full score of Dec 25 (one slot, 14 of 21) run with two slots, the quickest first; a task that failed there
can't show a loss. A task that fails runs once more with one slot, on the same card and commit. A lost task fails with two and passes with one.
- Drop: 4 lost tasks. The slot's code is deleted.
- Keep: fewer than 4, as soon as 4 can't be reached any more. The slot is on by default for 16 GB cards.
- Time is up (3.5 h): with 11 or more tasks decided, 3 lost ones drop it and fewer keep it. With under 11, no verdict.
Why 4: if a task that passed once passes again in 85 of 100 runs (a guess: few were ever repeated), 14 tasks lose 1 or 2 by luck alone,
and 4 or more in 1 of 10 tests; at 70 of 100 in 1 of 3. If two slots passed only 60 of 100, 4 or more would show in 3 of 4 tests, at 75
of 100 only in 1 of 3. So Keep means that no big loss was seen, not that there is none.
A task that fails with one slot too says something about the card or main, not about the slot: 4 such tasks end it without a verdict.
One 4060 Ti, $0.80 at most.
"""
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
ARMS = {"one": {}, "two": {"MENTAT_SECOND_SLOT": "1"}}
HOURS = 3.75
SEED, LOST = 42, 4
ARGS = ["--prs", "--limit", "1800", "--hang", "600"]
TASKS = ["pr204", "pr257", "pr264", "pr49", "pr342", "pr326", "pr206", "pr201", "pr255", "pr109", "pr143", "pr261", "pr250", "pr230"]
LOG = Path.home() / ".local/share/mentat/engine/server.log"
END = time.time() + 3.5 * 3600


def check():
    """The switch must change the server and the worker's window on this card."""
    import os
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, hardware
    tier = hardware.detect()
    for on, slots, context in (("", "parallel = 1\n", "32768"), ("1", "parallel = 2\n", "26624")):
        os.environ["MENTAT_SECOND_SLOT"] = on
        hardware.apply_env(tier)
        if slots not in engine.preset([], tier) or os.environ["MENTAT_MAX_CTX"] != context:
            raise ValueError(f"the switch does nothing here: {tier}")


def run(arm, task, seed, env, folder):
    if (Path.home() / ".cache/mentat/gpu-run.sh").exists():
        raise ValueError("not on a shared machine: this restarts the engine under other chats")
    from ladder import bench_run
    with (folder / "engine.log").open("w") as log:  # the server reads the number of slots only when it starts
        for do in ("stop", "start"):
            subprocess.run([sys.executable, "-m", "mentat", "engine", do], env={**env, "PYTHONPATH": str(Path.cwd() / "src")},
                           stdout=log, stderr=log, timeout=180, check=False)
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder)
    row["probe"] = row.pop("tok_s", None)  # a fresh server's probe jumps between 50 and 200 with its drafts: no reason to void a pair
    if ("n_slots = 2" in LOG.read_text(errors="replace")) != (arm == "two"):  # the model's own lines, so only after the run
        return {**row, "end": "the server had the wrong number of slots"}
    return row


def step(rows):
    got = {(r["arm"], r["task"]): r["pass"] for r in rows}
    lost, both, left = [], [], []
    for task in TASKS:
        two, one = got.get(("two", task)), got.get(("one", task))
        if two is None:
            left.append(task)
        elif not two and one is None:
            return "one", task, SEED
        elif not two:
            (lost if one else both).append(task)
    said = (f"{len(TASKS) - len(left) - len(lost) - len(both)} of {len(TASKS) - len(left)} tasks pass with two slots; "
            f"lost: {' '.join(lost) or 'none'}; failed with one slot too: {' '.join(both) or 'none'}")
    if len(lost) >= LOST:
        return f"Drop: {said}"
    if len(both) >= LOST:
        return f"No verdict, today's code or this card fails them too: {said}"
    if len(lost) + len(left) < LOST:
        return f"Keep: {said}"
    if time.time() > END:
        return f"{'No verdict' if len(left) > 3 else 'Drop' if len(lost) > 2 else 'Keep'}, time is up: {said}"
    return "two", left[0], SEED
