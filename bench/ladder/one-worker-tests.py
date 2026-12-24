"""Does a planned test file have to make mentat run step by step? (rule by Fable, Dec 23 2026, before the first run)

    python3 bench/remote/vast.py run ... --ladder bench/ladder/one-worker-tests.py

A plan that names one very large file and any second file runs step by step: a fresh worker and a full test run per step.
So a worker that plans a test for agent.py is slowed down for it. With MENTAT_ONE_WORKER_TESTS=1 a test file no longer counts as
that second file.

Rule: pr230 (its fix is in agent.py), with the switch ("on") and without ("off"), worker at medium in both arms.
A first try on Dec 23 was stopped on request before it had a result, and none of its runs count here.
- A run counts only if the fix could matter in it: its accepted plan names agent.py plus test files only, at most 3 files and under 6 steps.
  Otherwise both arms are the same program. Such a run is kept in the table and left out of the sums.
- Each arm runs seeds 42, 43, 44, 45 in turn until two of its runs count. An arm without two by then: no verdict, the case is too rare.
- A counted "on" run fails or times out: dropped, stop.
- Then kept only if "on" takes at most 70% of the time of "off" (a failed or timed-out "off" run counts as 30 minutes, and is named).
- A counted "on" run without a test in its diff: dropped, stop. (That it wasn't run step by step is checked in its plan.)
It can't show a saving on other tasks. Kept = on for good, dropped = deleted, each in its own pull request.
"""
import json
import os
import re
import sys
from pathlib import Path

TEST = re.compile(r"(^|/)tests?/|(^|/)test_[^/]+$")
TEST_IN_DIFF = re.compile(r"^\+\+\+ b/(tests?/|(.*/)?test_[^/]+$)", re.M)
MODEL = "qwen3.8:27b-q3"
OFF = ["--prs", "--limit", "1800", "--hang", "600", "--reviewer", "off"]
ARGS = {"on": [*OFF, "--switch", "ONE_WORKER_TESTS"], "off": OFF}  # run.py turns a switch off unless it is named here
MEDIUM = {"MENTAT_WORKER_EFFORT": "medium"}
ARMS = {"on": {**MEDIUM, "MENTAT_ONE_WORKER_TESTS": "1"}, "off": MEDIUM}
HOURS = 3.75  # a job ends after 5 hours: 30 minutes of setup, a last run of 30, grading and copying
SEEDS = (42, 43, 44, 45)


def folder(r):
    return Path(sys.argv[sys.argv.index("--out") + 1]) / f"{r['n']:03}-{r['arm']}-{r['task']}-{r['seed']}" / r["task"]


def counts(r):
    """Could the fix matter in this run? Read from the plan that mentat accepted, not from the result."""
    events = folder(r) / "events.jsonl"
    plans = [e for line in events.read_text().splitlines() if '"plan"' in line
             for e in [json.loads(line)] if e.get("type") == "plan" and not e.get("done")]
    if not plans:
        return False
    files, steps = plans[-1]["files"], plans[-1]["steps"]
    code = [f for f in files if not TEST.search(Path(f).name if Path(f).is_absolute() else f)]
    matters = len(code) == 1 and code[0].endswith("mentat/agent.py") and 2 <= len(files) <= 3 and 2 <= len(steps) < 6
    if matters and plans[-1]["big"] != (r["arm"] == "off"):
        raise ValueError(f"run {r['n']}: big is {plans[-1]['big']} in arm {r['arm']}, the fix isn't applied")
    return matters


def step(rows):
    good = {arm: [r for r in rows if r["arm"] == arm and counts(r)] for arm in ARMS}
    if any(not r["pass"] for r in good["on"]):
        return "Dropped: a run with the fix failed"
    if any(not TEST_IN_DIFF.search((folder(r) / "diff.patch").read_text(errors="replace")) for r in good["on"]):
        return "Dropped: a run with the fix planned a test and left it out"
    tried = {arm: sum(r["arm"] == arm for r in rows) for arm in ARMS}
    short = [arm for arm in ARMS if len(good[arm]) < 2]
    if any(tried[arm] == len(SEEDS) for arm in short):
        return f"No verdict: only {len(good['on'])} and {len(good['off'])} runs planned a test, the case is too rare here"
    if short:
        first = ("on", "off") if len(rows) % 4 in (0, 3) else ("off", "on")
        arm = min(short, key=lambda a: (tried[a], first.index(a)))
        return arm, "pr230", SEEDS[tried[arm]]
    secs = {arm: sum(r["wall_s"] if r["pass"] else 1800 for r in good[arm]) for arm in ARMS}
    share, lost = secs["on"] / secs["off"], sum(not r["pass"] for r in good["off"])
    word = "Kept" if share <= 0.7 else "Dropped: too little time saved"
    return (f"{word}: {secs['on'] / 60:.1f} minutes with the fix, {secs['off'] / 60:.1f} without ({lost} of 2 failed, counted as 30 each), {share:.0%}")


def check():
    root = next(p for p in [Path.cwd(), *Path.cwd().parents, Path("/root/mentat")] if (p / "src/mentat/plan.py").is_file())
    sys.path.insert(0, str(root / "src"))
    from mentat import plan
    big = {}
    for arm, env in ARMS.items():
        os.environ.pop("MENTAT_ONE_WORKER_TESTS", None)
        os.environ.update({k: v for k, v in env.items() if k == "MENTAT_ONE_WORKER_TESTS"})
        p = plan.parse("src/mentat/agent.py, tests/test_agent.py", "Agent", "1. fix\n2. add a test")
        assert plan.check(p, lambda rel: root / rel)[0]
        big[arm] = p.big
    assert big == {"on": False, "off": True}, big
