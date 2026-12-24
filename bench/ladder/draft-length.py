"""Does Qwen still solve its solid tasks when llama.cpp drafts 6 tokens ahead, not 3? (rule written Dec 24 2026, before the first run)

    python3 bench/remote/vast.py run ... --ladder bench/ladder/draft-length.py

This is the guard step of docs/self-hosting-benchmark.md for an idea that only saves time. The saving was measured before, on odin, with
3, 4 and 6 side by side: 6 wrote code 16.8% and thought 18.0% faster than 3, about 12% of a whole task by estimate.
One arm, on the branch that has 6: the six tasks that Qwen solves on main (5 of them 3 of 3 on Dec 23, pr261 2 of 3), shortest first, seed 42.
- A task that fails or times out runs again at once on seeds 43 and 44, until it passes. Passed once: not broken.
- A task that fails all three: stop. "Not yet" names it. It is broken, and 3 stays, unless today's main fails it on the same three seeds too.
- All six passed at least once: 6 is kept.
- No verdict (the engine keeps crashing, or time runs out): 3 stays.
After "Not yet": the same task on main, seeds 42 to 44, before anything else.
It leaves out two parts of the guard step: main runs only after a "Not yet", and the saving isn't checked here, because one task's time
swings 2-3x between seeds. The saving rests on the speed test alone.
"""
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARGS = ["--prs", "--limit", "1800", "--hang", "600", "--reviewer", "off"]
ARMS = {"six": {}}
HOURS = 3.75  # a job ends after 5 hours: 30 minutes of setup, a last run of 30, grading and copying
TASKS = ("pr204", "pr201", "pr206", "pr326", "pr264", "pr261")
SEEDS = (42, 43, 44)


def step(rows):
    got = {(r["task"], r["seed"]): r["pass"] for r in rows}
    for task in TASKS:
        for seed in SEEDS:
            if (task, seed) not in got:
                return "six", task, seed
            if got[task, seed]:
                break
        else:
            return f"Not yet: {task} failed on all three seeds with 6. 3 stays unless main fails it on the same seeds"
    first = sum(got[t, 42] for t in TASKS)
    return f"Kept: all six solid tasks pass with 6, {first} of 6 on the first try, {len(rows)} runs"


def check():
    root = next(p for p in (Path.cwd(), *Path.cwd().parents, Path("/root/mentat")) if (p / "src/mentat/engine.py").is_file())
    sys.path.insert(0, str(root / "src"))
    from mentat import engine, hardware
    assert "spec-draft-n-max = 6" in engine.preset([MODEL], hardware.detect()), "this code doesn't draft 6 ahead"
    assert "spec-draft-n-max = 6" in (engine.DIR / "models.ini").read_text(), "the running engine doesn't draft 6 ahead"
