"""Does a push to edit help a worker that plans the same fix until the time is up? (switch EDIT_PUSH, off; ends Dec 29; rule from the study
of 59 timed-out runs by Fable and Gemini, written Dec 25 2026 before any run)

After 40,000 characters of thinking without a saved edit, the worker gets a note, no thinking, and only the reading, planning and editing
tools, until its first edit or for 5 replies (src/mentat/editpush.py). Everything else is today's mentat with qwen3.8:27b-q3.

Two rounds with two 4060 Ti cards each, 4 runs of at most 30 minutes a card, about $1 in all, $2 at most. The name's end says which part:
    GitHub, Actions, "evals": decision-test, plan bench/ladder/edit-push.py, run NAME-r1a (r1b; then r2a, r2b), tier 4060ti, cap 0.40
Each card tells, for the stuck tasks (all but pr201): P runs pushed, E of them with an edit saved within 5 minutes of the push, R of them
with the right code on disk at the end. A pushed run that the time limit cuts off sooner than that, without an edit, counts for neither; one
that mentat ends itself without an edit is a miss. Add both cards up:
- After round 1, delete it if fewer than two thirds of P edited (without a push 14 of 48 did). 3 misses settle that. P under 4 of 8 runs:
  it acts too rarely, delete it too.
- After round 2, delete it if E is under two thirds of P over both rounds, if R is 0, or if pr201 failed 2 of its pushed runs. It passes today, after a
  thought of 32,000 characters and more (13 minutes on Dec 25). Under 2 pushed runs of it: say that harm wasn't tested.
- Otherwise it is on for good, and the third self-fix check (bench/ladder/self-fix-check.py) follows.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"push": {"MENTAT_EDIT_PUSH": "1"}}
HOURS = 2  # no run starts after this; the price limit is worked out from it, so a longer one refuses every card at this cap
PARTS = {"r1a": [("pr332", 42), ("pr248", 42), ("pr107", 42), ("self-marker", 42)],
         "r1b": [("self-marker", 43), ("pr107", 43), ("pr248", 43), ("pr332", 43)],
         "r2a": [("pr201", 42), ("pr201", 43), ("pr107", 44), ("pr410", 42)],
         "r2b": [("pr201", 44), ("pr201", 45), ("pr410", 43), ("pr107", 45)]}
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
PART = next((p for p in PARTS if f"-{p}" in OUT), "")  # the folder has the run's name
SOON = 300
EDITS = ("replace_in_file", "replace_lines", "write_file", "append_file")


def args(task):
    return [*(["--no-steer"] if task.startswith("self-") else ["--prs"]), "--limit", "1800", "--hang", "600", "--switch", "EDIT_PUSH"]


def check():
    if not PART:
        raise ValueError(f"the run's name must end in one of {' '.join(PARTS)}")
    if not shutil.which("jq"):  # a card has none, and one of mentat's own tests needs it
        subprocess.run("apt-get update -qq && apt-get install -y -qq jq", shell=True, check=True, capture_output=True)


def look(path, cut):
    """Was the worker pushed, and did an edit follow in time? None: the time limit cut the run off too soon to tell."""
    events = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    at = next((e["t"] for e in events if e.get("type") == "info" and str(e.get("text")).startswith("(no edit after ")), None)
    if at is None:
        return {"pushed": False, "edited": None}
    edit = any(e.get("type") == "tool_end" and e.get("name") in EDITS and e.get("status") == "ok" and at <= e["t"] <= at + SOON for e in events)
    return {"pushed": True, "edited": edit or (None if cut and events[-1]["t"] <= at + SOON else False)}


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run  # the script that runs this plan
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args(task)), arm, task, seed, env, folder)
    row |= look(folder / task / "events.jsonl", row["end"] == "timeout")
    if row["end"] in ("done", "timeout"):
        r = json.loads((folder / "summary.json").read_text())["results"][0]
        row["right"] = bool(r["pass"] or r.get("pass_on_disk"))
    return row


def step(rows):
    stuck = [r for r in rows if r["task"] != "pr201" and r["edited"] is not None]
    edits, safe = sum(r["edited"] for r in stuck), [r for r in rows if r["task"] == "pr201" and r["pushed"]]
    told = (f"{PART}: P {len(stuck)}, E {edits}, R {sum(r['right'] for r in stuck)}, pr201 pushed {len(safe)} and failed {sum(not r['pass'] for r in safe)}. "
            + ", ".join(f"{r['task']} {r['seed']} {'pushed' if r['pushed'] else 'not pushed'}{' edited' if r['edited'] else ''}"
                        f" {'pass' if r['pass'] else 'right' if r['right'] else 'fail'}" for r in rows))
    if len(stuck) - edits >= 3:
        return f"Delete: 3 pushed runs made no edit in time. {told}"
    if sum(not r["pass"] for r in safe) == 2:
        return f"Delete: pr201 failed twice after a push. {told}"
    left = PARTS[PART][len(rows):]
    return ("push", *left[0]) if left else f"Add up the two cards. {told}"
