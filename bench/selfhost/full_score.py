"""One card's share of a full score, with why each run failed. The plans bench/ladder/full-score-{a,b,c}.py name the tasks, the first
one also holds the rule. This finds out, per run, the group it fails in and what the three planned harness steps would have acted on.

A run's line in the verdict (public, so only codes): TASK GROUP MINUTES, then the marks that aren't zero.
  pass   finished, and the checks pass
  late   the time limit came, but the code on disk was already right
  slow   the time limit came with a wrong or half-done change
  stuck  the time limit came with nothing changed
  wrong  finished by itself, with a change that fails the checks
  empty  finished by itself, with nothing changed
  halt   mentat itself ended the run: it went in circles, searched too long or used up its turns
  T  longest thought of one reply, in thousand characters (from 24.5)   C  thoughts thrown away at the limit of 32,000
  S  steps of a plan that was split because of a file over 1,500 lines   N  edits refused because a big file needs a plan first
  E  edits that failed (the text to replace wasn't there, say)           R  reads of lines that mentat had already shown it (its own guards)
"""
import json
import random
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ARGS = ["--prs", "--limit", "1800", "--hang", "600"]
LONG = 24_500  # characters of one reply's thinking, as in the test for ending a thought in the engine
EDITS = ("replace_in_file", "replace_lines", "write_file", "append_file")


def group(r: dict) -> str:
    if r["pass"]:
        return "pass"
    if r["end"] == "timeout":
        return "late" if r.get("pass_on_disk") else "slow" if r.get("changed") else "stuck"
    import run as bench
    return "halt" if bench._stop_kind(r) else "wrong" if r.get("changed") else "empty"


def marks(events: list[dict], traces: list[dict], max_files: int, big_steps: int) -> dict:
    """max_files, big_steps: a plan over these is split anyway, whatever the size of its files (src/mentat/plan.py)."""
    size = longest = cut = split = refused = failed = 0
    seen: Counter = Counter()
    for e in events:
        kind, text = e.get("type"), str(e.get("text") or "")
        if kind == "think":
            size += len(text)
            longest = max(longest, size)
        elif kind in ("tool_start", "run_start", "say", "usage"):
            size = 0
        elif kind == "info" and text.startswith("(stopped a reply that only thought"):
            size, cut = 0, cut + 1
        if kind == "plan" and e.get("big") and len(e["files"]) <= max_files and 1 < len(e["steps"]) < big_steps:
            split = max(split, len(e["steps"]))  # big only because of a huge file
        elif kind == "tool_end" and e.get("name") in EDITS and e.get("status") == "failed":
            plan_first = str(e.get("detail") or "").startswith("NOT WRITTEN") and "big file" in str(e.get("detail"))
            refused, failed = refused + plan_first, failed + (not plan_first)
    for t in traces:
        seen.update({k: n for k, n in (t.get("guards") or {}).items() if k in ("reread", "same_read")})
    return {"T": longest // 1000 if longest > LONG else 0, "C": cut, "S": split, "N": refused, "E": failed,
            "R": sum(seen.values())}


def line(row: dict) -> str:
    return " ".join([row["task"], row["group"], f"{row['wall_s'] / 60:.0f}", *(f"{k}{v}" for k, v in row["marks"].items() if v)])


def plan(model: str, hours: float, tasks: list[str]) -> dict:
    """The parts of a ladder plan. Its order is the order given: a task that usually passes goes first, so a bad card shows early."""
    ungraded: list[str] = []
    end = time.time() + hours * 3600 - 180  # just before ladder.py would give up without a verdict

    def check():
        """The box can grade: each task's check fails before the real fix and passes with it. One that can't is left out and named."""
        for task in tasks:
            try:
                p = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--prs", "--only", task],
                                   capture_output=True, text=True, timeout=2400, check=False)
                if p.returncode:
                    ungraded.append(task)
                    print(p.stdout[-2000:], p.stderr[-2000:], flush=True)
            except subprocess.TimeoutExpired:
                ungraded.append(task)
        if len(ungraded) > 1:
            raise ValueError(f"this machine can't grade {' '.join(ungraded)}")

    def run(arm, task, seed, env, folder):
        from ladder import bench_run
        try:
            row = bench_run(SimpleNamespace(MODEL=model, ARGS=ARGS), arm, task, seed, env, folder)
        except Exception as e:  # noqa: BLE001 - void, so that the card's other tasks still count
            return {"end": f"{type(e).__name__}: {e}"[:200]}
        if row["end"] not in ("done", "timeout"):
            return row  # void: the ladder runs it once more
        sys.path.insert(0, str(Path.cwd() / "src"))
        from mentat import plan as rules
        r = json.loads((folder / "summary.json").read_text())["results"][0]
        events = [json.loads(x) for x in (folder / task / "events.jsonl").read_text().splitlines()]
        return {**row, "group": group(r), "marks": marks(events, r.get("traces") or [], rules.MAX_FILES, rules.BIG_STEPS)}

    def step(rows):
        done = {r["task"] for r in rows}
        left = [t for t in tasks if t not in done and t not in ungraded]
        if left and time.time() < end:
            return "today", left[0], 42
        return ", ".join([f"{sum(r['pass'] for r in rows)} of {len(rows)}", *map(line, rows), *(f"{t} ungraded" for t in ungraded), *(f"{t} not run" for t in left)])

    return {"check": check, "run": run, "step": step}


def share(name: str) -> tuple[dict[str, str], int]:
    """The sealed tasks of one card, slot -> task, and the seed, from its run's name: code-d-42 is a fifth of the 30, code-t09-t14-42 only
    those slots (what lost cards left). Two or more, as the count of a single one would be its result. Any other name: nothing."""
    found = re.fullmatch(r"(?:gh-)?code-([a-e]|t\d\d(?:-t\d\d){1,5})-(\d+)", name)
    if not found:
        return {}, 0
    seed, asked = int(found[2]), found[1].split("-")
    tasks = [t["id"] for t in json.loads(Path(__file__).with_name("pr_tasks.json").read_text()) if t["split"] == "sealed"]
    random.Random(f"code score {seed}").shuffle(tasks)  # other cards get other tasks in the next run
    mine = {f"t{i:02}": t for i, t in enumerate(tasks, 1) if "abcde"[i % 5] == found[1] or f"t{i:02}" in asked}
    return (mine, seed) if found[1] in "abcde" or len(mine) == len(asked) else ({}, 0)  # a slot twice, or one that isn't there


def sealed(model: str, hours: float, name: str) -> dict:
    """One card's share of the code score (bench/ladder/score-code.py), by the run's name. The public log and the verdict get
    a count and no task's name or result; those stay in the encrypted files, which nobody opens (docs/self-hosting-benchmark.md)."""
    mine, seed = share(name)
    which = name.removeprefix("gh-").removeprefix("code-").removesuffix(f"-{seed}")
    parts = plan(model, hours, list(mine.values()))

    def check():
        if not mine:
            raise ValueError("the run's name has to end in a card from a to e and a seed, such as code-b-42, or in two to six slots and a seed: code-t09-t14-42")
        parts["check"]()

    def run(arm, task, seed, env, folder):
        row = parts["run"](arm, mine[task], seed, env, folder)
        if row["end"] not in ("done", "timeout"):
            return row  # void
        told = {k: v for k, v in row.items() if k not in ("pass", "category", "group", "marks", "wall_s", "tokens")}
        return told | {"end": "done", "solved": row["pass"]}  # the public log shows the end and the time: a timeout is a miss

    def step(rows):
        asked = parts["step"]([{**r, "task": mine[r["task"]], "pass": r["solved"], "group": "", "marks": {}, "wall_s": 0} for r in rows])
        if isinstance(asked, tuple):
            return "result-hidden", next(k for k, v in mine.items() if v == asked[1]), seed
        left = asked.count(" not run"), asked.count(" ungraded")
        return f"code, card {which}, seed {seed}: " + (f"{sum(r['solved'] for r in rows)} of {len(rows)}" if len(rows) > 1 else "no count, one task's would be its result") + (f", {left[0]} not run, {left[1]} can't be graded here" if any(left) else "")

    return {"check": check, "run": run, "step": step}
