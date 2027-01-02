"""May a small edit to a huge file go in without a plan first? (rule by Fable, Jan 2 2027, before any run; ends Jan 9)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/huge-small.py -f run=huge-small-CARD -f tier=4060ti -f cap=0.80
    python3 bench/selfhost/ladder.py bench/ladder/huge-small.py --out DIR --replay ROWS_A ROWS_B ROWS_C        the verdict; CARD is a, b or c

Question: today every edit to a file over 1,500 lines is refused until a plan is accepted. With HUGE_SMALL an edit of at most 40 lines goes in,
    as it already does in files of 500 to 1,500 lines. Does that break anything?
Bar: 7 tasks on seeds 42 and 43, 14 runs a side. Keep if the idea is right at most 1 run less often than today and no task is broken (today 2 of 2,
    the idea 0 of 2 and wrong on seed 44 too). Delete otherwise, and also if the idea acted in under 7 of its 14 runs.
Baseline: the same tasks and seeds without the switch, on the same card
Code: 1024511

Right: the checks pass on the files as they are when the run ends or its 30 minutes are over. Acted: such an edit went in with no plan accepted before.
Why: in the 21 practice runs of Jan 2 (0.2.1512) 8 edits in 7 runs were refused, all small. All 8 fitted their file and compiled. The same file's
next good edit came within two minutes or so in five runs, 563 s later in pr332 and never in the 1,020 s that pr150 had left.
The odds, simulated: a harmless change is kept in 74%, one that breaks a solid task in 13 to 18%, one that loses 10 points everywhere in 50%.
So this guards against breakage and is no proof that the change helps or is harmless.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path[:0] = [str(Path.cwd() / "bench" / "selfhost"), str(Path.cwd() / "src")]

MODEL = "qwen3.8:27b-q3"
HOURS = 3.5
ARMS = {"today": {}, "idea": {"MENTAT_HUGE_SMALL": "1"}}
LIMITS = ["--prs", "--limit", "1800", "--hang", "600"]
ARGS = {"today": LIMITS, "idea": [*LIMITS, "--switch", "HUGE_SMALL"]}
CARDS = {"a": ["pr204", "pr206", "pr264", "pr257"], "b": ["pr107", "pr332"], "c": ["pr150"]}
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
MINE = next((tasks for card, tasks in CARDS.items() if f"huge-small-{card}" in OUT), sum(CARDS.values(), []))


def check():
    from mentat import plan
    big = Path("src/mentat/agent.py")
    small = {"path": str(big), "old": "a", "new": "b"}
    if not plan.needs_plan(big, "replace_in_file", small):
        raise ValueError("today's side doesn't ask for a plan")
    os.environ["MENTAT_HUGE_SMALL"] = "1"
    free = not plan.needs_plan(big, "replace_in_file", small)
    del os.environ["MENTAT_HUGE_SMALL"]
    if not free:
        raise ValueError("the switch changes nothing")
    for task in MINE:
        p = subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--prs", "--only", task],
                           capture_output=True, text=True, timeout=2400, check=False)
        if p.returncode:
            raise ValueError(f"this machine can't grade {task}: {p.stdout[-300:]}")


def acted(events, lines):
    """Edits that went into a file over 1,500 lines before any plan was accepted, and those refused for want of one."""
    from mentat import plan
    went = refused = 0
    planned, path = False, ""
    for e in events:
        if e.get("type") == "tool_start":
            path = str(e.get("detail") or "")
        elif e.get("type") == "tool_end":
            text = str(e.get("detail") or "")
            planned = planned or (e.get("name") == "submit_plan" and text.startswith("plan accepted"))
            if e.get("name") in plan.EDIT_TOOLS:
                refused += text.startswith("NOT WRITTEN") and "big file" in text
                went += not planned and e.get("status") == "ok" and lines(path) > plan.HUGE_FILE
    return went, refused


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder)
    if row["end"] not in ("done", "timeout"):
        return row
    r = json.loads((folder / "summary.json").read_text())["results"][0]
    base = next(t["base"] for t in json.loads(Path("bench/selfhost/pr_tasks.json").read_text()) if t["id"] == task)

    def lines(path):
        return subprocess.run(["git", "show", f"{base}:{path}"], capture_output=True, text=True, check=False).stdout.count("\n")
    went, refused = acted([json.loads(x) for x in (folder / task / "events.jsonl").read_text().splitlines()], lines)
    return {**row, "right": bool(r["pass"] or r.get("pass_on_disk")), "went": went, "refused": refused}


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    for seed in (42, 43):
        for i, task in enumerate(MINE):
            for arm in ("today", "idea") if (i + seed) % 2 else ("idea", "today"):
                if (arm, task, seed) not in got:
                    return arm, task, seed
    right = {arm: {t: sum(got[arm, t, s]["right"] for s in (42, 43)) for t in MINE} for arm in ARMS}
    broken = []
    for task in MINE:
        if right["today"][task] == 2 and not right["idea"][task]:
            if ("idea", task, 44) not in got:
                return "idea", task, 44
            broken += [task] * (not got["idea", task, 44]["right"])
    idea = [got["idea", t, s] for t in MINE for s in (42, 43)]
    sums = {arm: sum(right[arm].values()) for arm in ARMS}
    acts = sum(r["went"] > 0 for r in idea)
    told = (f"right {sums['idea']} against {sums['today']} of {len(idea)}, acted in {acts}, broken: {' '.join(broken) or 'none'}. Idea, today: "
            + ", ".join(f"{t} {right['idea'][t]} {right['today'][t]}" for t in MINE))
    if len(MINE) < len(sum(CARDS.values(), [])):
        return f"Card done: {told}"
    return f"{'Keep' if sums['idea'] >= sums['today'] - 1 and not broken and acts >= 7 else 'Delete'}: {told}"
