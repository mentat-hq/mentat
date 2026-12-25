"""One card's share of a full score, with why each run failed. The plans bench/ladder/full-score-{a,b,c}.py name the tasks, the first
one also holds the rule. This finds out, per run, the group it fails in and what the three planned harness steps would have acted on.

A run's line in the verdict (public, so only codes): TASK GROUP MINUTES, then the marks that aren't zero.
  pass   finished, and the checks pass
  late   the time limit came, but the code on disk was already right
  slow   the time limit came with a wrong or half-done change
  stuck  the time limit came with nothing changed
  wrong  finished by itself, with a change that fails the checks
  empty  finished by itself, with nothing changed
  T  longest thought of one reply, in thousand characters (from 24.5)   C  thoughts thrown away at the limit of 32,000
  S  steps of a plan that was split because of a file over 1,500 lines   N  edits refused because a big file needs a plan first
  E  edits that failed (the text to replace wasn't there, say)           R  reads of the same place in a file, from the third on
"""
import json
import subprocess
import sys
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
    return "wrong" if r.get("changed") else "empty"


def marks(events: list[dict], max_files: int, big_steps: int) -> dict:
    """max_files, big_steps: a plan over these is split anyway, whatever the size of its files (src/mentat/plan.py)."""
    size = longest = cut = split = refused = failed = 0
    reads: Counter = Counter()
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
        elif kind == "info" and text.startswith("→ read_file("):  # this line has the lines asked for, tool_start only the path
            reads[text] += 1
        elif kind == "tool_end" and e.get("name") in EDITS and e.get("status") == "failed":
            plan_first = str(e.get("detail") or "").startswith("NOT WRITTEN") and "big file" in str(e.get("detail"))
            refused, failed = refused + plan_first, failed + (not plan_first)
    return {"T": longest // 1000 if longest > LONG else 0, "C": cut, "S": split, "N": refused, "E": failed,
            "R": sum(n - 2 for n in reads.values() if n > 2)}


def line(row: dict) -> str:
    return " ".join([row["task"], row["group"], f"{row['wall_s'] / 60:.0f}", *(f"{k}{v}" for k, v in row["marks"].items() if v)])


def plan(model: str, tasks: list[str]) -> dict:
    """The parts of a ladder plan. Its order is the order given: a task that usually passes goes first, so a bad card shows early."""
    ungraded: list[str] = []

    def check():
        """The box can grade: each task's check fails before the real fix and passes with it. One that can't is left out and named."""
        for task in tasks:
            try:
                p = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--prs", "--only", task],
                                   capture_output=True, text=True, timeout=600)
                if p.returncode:
                    ungraded.append(task)
                    print(p.stdout[-2000:], p.stderr[-2000:], flush=True)
            except subprocess.TimeoutExpired:
                ungraded.append(task)
        if len(ungraded) > 1:
            raise ValueError(f"this machine can't grade {' '.join(ungraded)}")

    def run(arm, task, seed, env, folder):
        from ladder import bench_run
        row = bench_run(SimpleNamespace(MODEL=model, ARGS=ARGS), arm, task, seed, env, folder)
        if row["end"] not in ("done", "timeout"):
            return row  # void: the ladder runs it once more
        sys.path.insert(0, str(Path.cwd() / "src"))
        from mentat import plan as rules
        r = json.loads((folder / "summary.json").read_text())["results"][0]
        events = [json.loads(x) for x in (folder / task / "events.jsonl").read_text().splitlines()]
        return {**row, "group": group(r), "marks": marks(events, rules.MAX_FILES, rules.BIG_STEPS)}

    def step(rows):
        done = {r["task"] for r in rows}
        left = [t for t in tasks if t not in done and t not in ungraded]
        if left:
            return "today", left[0], 42
        return ", ".join([f"{sum(r['pass'] for r in rows)} of {len(rows)}", *map(line, rows), *(f"{t} ungraded" for t in ungraded)])

    return {"check": check, "run": run, "step": step}
