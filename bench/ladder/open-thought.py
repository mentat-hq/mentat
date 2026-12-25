"""Does mentat still work normally when a tool call that begins inside an unfinished thought isn't run? (rule written Dec 25 2026,
before any run; ends Dec 28)

mentat asks for such a reply again. That costs time whenever a model skips the end of its thought before a call it means.
qwen3.8:27b-q3 passed the five quick tasks in the full score of Dec 25 (seed 42). pr410 is about call formats, so it thinks about them.
- Drop: a run ends because every try was rejected, a quick task fails after a rejection, or more than 2% of the replies with a call
  in the five quick tasks were rejected.
- Keep: none of that in the five quick tasks and three runs of pr410. Whether pr410 passes is only told: it failed on Dec 25.
The question `mentat doctor --speed` asks comes first. One 4060 Ti, $1 at most:
    GitHub, Actions, "evals": decision-test, plan bench/ladder/open-thought.py, tier 4060ti, cap 1, pr N
"""
import json
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.75  # no run starts after this
ARGS = ["--prs", "--limit", "1800", "--hang", "600"]
QUICK = ["pr204", "pr257", "pr264", "pr49", "pr326"]
ORDER = [(task, 42) for task in QUICK] + [("pr410", seed) for seed in (42, 43, 44)]
REJECTED = "(the model's tool call began inside its thinking"
GAVE_UP = "it began inside an unfinished thought"  # the error itself is only seen when no try is left


def check():
    import sys
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine
    engine.start()
    if not engine.check(MODEL)["tools"]:
        raise ValueError("Drop: the question of `mentat doctor --speed` got no valid tool call")


def look(path):
    """Replies with a tool call, replies rejected, and whether a run gave up on them."""
    calls = rejected = 0
    new, gave_up = True, False
    for line in path.read_text().splitlines() if path.exists() else []:
        e = json.loads(line)
        kind, text = e.get("type"), str(e.get("text") or "")
        if kind in ("think", "usage", "say"):
            new = True
        elif kind == "tool_start":
            calls, new = calls + new, False
        elif kind == "info" and text.startswith(REJECTED):
            rejected += 1
        gave_up = gave_up or GAVE_UP in line
    return {"calls": calls, "rejected": rejected, "gave_up": gave_up}


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run  # the script that runs this plan
    row = {**bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder), **look(folder / task / "events.jsonl")}
    return {**row, "end": "done"} if row["gave_up"] else row  # it counts, however the run ended


def step(rows):
    got = {(r["task"], r["seed"]): r for r in rows}
    quick = [got[k] for k in ORDER if k in got and k[0] in QUICK]
    calls, rejected = sum(r["calls"] for r in quick), sum(r["rejected"] for r in quick)
    told = f"{rejected} rejected and {calls} good replies with a call in {len(quick)} quick tasks"
    lost = [r["task"] for r in quick if not r["pass"]]
    told += f", not passed: {' '.join(lost) or 'none'}"
    for r in rows:
        if r["gave_up"]:
            return f"Drop: {r['task']} gave up after rejected calls. {told}"
        if r["task"] in QUICK and not r["pass"] and r["rejected"]:
            return f"Drop: {r['task']} failed after a rejected call. {told}"
    if len(quick) == len(QUICK) and rejected > 0.02 * (calls + rejected):
        return f"Drop: too many. {told}"
    for task, seed in ORDER:
        if (task, seed) not in got:
            return "today", task, seed
    hard = [r for r in rows if r["task"] not in QUICK]
    return f"Keep: {told}. pr410: {' '.join(str(r['rejected']) for r in hard)} rejected, {sum(bool(r['pass']) for r in hard)} of {len(hard)} passed"
