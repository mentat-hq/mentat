"""Do long runs still go on after the bench's status question, now that a message sent mid-run stays in the chat through a
summary (#1264)? Rule written Dec 26 2026, before any run; ends Dec 28. Fable asked for this one, nothing more.

Without a message sent mid-run the requests are the same byte for byte, so a full score would show only chance. The bench sends its
question by default, so here every run uses the changed paths. A 16k window makes the chat fill up.
- Drop: an `after` run ends on the question (steer_ends_run) or with an overflow where `before` didn't, or it passes two tasks fewer.
- Keep: neither, in the four smoke tasks, both arms.
- Says nothing: no `after` run wrote a summary after the question.
    GitHub, Actions, "evals": decision-test, plan bench/ladder/long-chats.py, tier 4060ti, cap 1
"""
import json
import subprocess
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"before": {"MENTAT_MAX_CTX": "16384"}, "after": {"MENTAT_MAX_CTX": "16384"}}
HOURS = 3.75
BEFORE = "58e28e4485a9c81b165a179906c7be5c0086f4dc"   # main, which this branch starts from
OLD = Path("/tmp/mentat-before")
TASKS = ["env-local", "checks-bash", "always-allow", "reviewer-family"]
ORDER = [(arm, t, 42) for i, t in enumerate(TASKS) for arm in (("before", "after") if i % 2 == 0 else ("after", "before"))]


def _tree(arm):
    import ladder
    return OLD if arm == "before" else ladder.HERE.parent.parent


def check():
    import ladder
    if not OLD.is_dir():
        subprocess.run(["git", "-C", str(ladder.HERE.parent.parent), "worktree", "add", "-q", "--detach", str(OLD), BEFORE], check=True)
    there = [(_tree(arm) / "src/mentat/corrections.py").exists() for arm in ("before", "after")]
    if there != [False, True]:
        raise ValueError(f"the two trees aren't before and after: {there}")


def look(path):
    asked = late = overflow = 0
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        asked = asked or e.get("type") == "steered"
        late += bool(asked and str(e.get("text") or "").startswith("Compacting"))
        overflow = overflow or "more than the" in line and "-token window" in line
    return {"asked": bool(asked), "summaries_after": late, "overflow": bool(overflow)}


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run
    args = ["--limit", "1500", "--hang", "600", "--harness", str(_tree(arm))]
    row = {**bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, task, seed, env, folder), **look(folder / task / "events.jsonl")}
    head = subprocess.run(["git", "-C", str(_tree(arm)), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    commit = row.pop("commit", None)
    if commit and not head.startswith(commit):
        row["end"] = f"ran {commit}, not {head[:9]}"
    return {**row, "end": "done"} if row["overflow"] else row   # it counts, however the run ended


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    pairs = [(got[("before", t, 42)], got[("after", t, 42)]) for t in TASKS if ("before", t, 42) in got and ("after", t, 42) in got]
    passes = [sum(bool(p[i]["pass"]) for p in pairs) for i in (0, 1)]
    late = sum(a["summaries_after"] for _, a in pairs)
    told = f"{len(pairs)} pairs, passed {passes[0]} before and {passes[1]} after, {late} summaries after the question"
    for b, a in pairs:
        if (a["overflow"] and not b["overflow"]) or (a["category"] == "steer_ends_run" and b["category"] != "steer_ends_run"):
            return f"Drop: {a['task']} ended early ({a['category']}). {told}"
    if passes[0] - passes[1] >= 2:
        return f"Drop: fewer passes. {told}"
    for k in ORDER:
        if k not in got:
            return k
    return f"Keep: {told}" if late else f"Says nothing: {told}"
