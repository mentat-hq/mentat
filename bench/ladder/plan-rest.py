"""Should a worker that already changed every planned file finish the plan itself? (the bar was set Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/plan-rest.py -f tier=4060ti -f cap=1

Today a big plan gets a fresh worker for each step. In the person's own try the first worker had done all three, and the next two
spent over 2 minutes looking that up. Arm "rest" is this commit: the first worker compares the plan with its edits, does what is
missing and ends the plan (`take_rest` in src/mentat/plan.py). Arm "main" is the main it starts from. Both run on one card, seed 42,
on tasks where saved runs split the plan; in pr49 a later worker did real work.
- Keep: it applied in 3 tasks, or in 2 of all five, no task was lost twice, and those tasks took less time in sum.
- Drop: a task that passes on main fails on this commit on seed 42 and again on seed 43, or it applied in fewer than 2 of the five
  tasks, or it saved no time.
Then this file goes, whatever the verdict.
"""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
ARMS = {"main": {}, "rest": {}}
HOURS = 3.5
MAIN = "7e37a87270f866f84b85b0394cce8a23cc858a97"  # the main that this commit starts from
TASKS = ["pr206", "pr204", "pr49", "pr230", "pr150"]
ROOT = Path.cwd()
TREE = ROOT.parent / "mentat-main"


def check():
    if not TREE.exists():
        subprocess.run(["git", "fetch", "-q", "origin", MAIN], check=True)
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(TREE), MAIN], check=True)
    if "def take_rest" in (TREE / "src/mentat/plan.py").read_text() or "def take_rest" not in (ROOT / "src/mentat/plan.py").read_text():
        raise ValueError("the two arms don't run the two versions")


def lost(rows, task, seed):
    got = {r["arm"]: r["pass"] for r in rows if (r["task"], r["seed"]) == (task, seed)}
    return got.get("main") is True and got.get("rest") is False


def step(rows):
    done = {(r["arm"], r["task"], r["seed"]) for r in rows}
    used = []
    for i, task in enumerate(TASKS):
        for seed in (42, 43):
            if seed == 43 and not lost(rows, task, 42):
                break
            for arm in ("main", "rest") if i % 2 == 0 else ("rest", "main"):
                if (arm, task, seed) not in done:
                    return arm, task, seed
        if lost(rows, task, 42) and lost(rows, task, 43):
            return f"Drop: {task} lost on both seeds"
        pair = {r["arm"]: r for r in rows if (r["task"], r["seed"]) == (task, 42)}
        if pair["rest"]["applied"]:
            used.append(pair)
        if len(used) == 3:
            break
    before, after = (round(sum(p[arm]["wall_s"] for p in used)) for arm in ("main", "rest"))
    says = f"applied in {len(used)} tasks, {before} s before and {after} s after"
    return f"{'Keep' if len(used) >= 2 and after < before else 'Drop'}: {says}"


def run(arm, task, seed, env, folder):
    from ladder import bench_run
    harness = TREE if arm == "main" else ROOT
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=["--prs", "--limit", "1800", "--hang", "600", "--harness", str(harness)]),
                    arm, task, seed, env, folder)
    if row.pop("commit", None) is None:
        return row  # no summary: void
    result = json.loads((folder / "summary.json").read_text())["results"][0]
    return {**row, "applied": sum((t.get("guards") or {}).get("plan_rest", 0) for t in result.get("traces") or () if isinstance(t, dict))}


sys.path.insert(0, str(ROOT / "bench/selfhost"))
