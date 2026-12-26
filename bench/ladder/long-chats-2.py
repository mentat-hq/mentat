"""Does a worker still go on with its task after a summary that keeps the bench's status question word for word (#1264)?
Rule written Dec 26 2026, before the run; ends Dec 28. Fable's follow-up to long-chats, which reached no summary; the last one.

The code with the fix alone, on the task that runs longest, 16k window, summaries from 60% of it on so that they do happen.
- Drop (only the part that keeps messages through a summary): the run ends by itself, unsolved, with no tool call after a summary.
- Keep: it goes on with a tool call after each one.
- Says nothing: no summary after the question. The fix then goes in on its tests, with both results quoted.
    GitHub, Actions, "evals": decision-test, plan bench/ladder/long-chats-2.py, tier 4060ti, cap 1
"""
import json
import os
import subprocess
import sys

MODEL = "qwen3.8:27b-q3"
ARMS = {"after": {"MENTAT_MAX_CTX": "16384", "MENTAT_COMPACT_AT": "0.6"}}
HOURS = 1.0
ORDER = [("after", "always-allow", 42)]


def check():
    import ladder
    src = ladder.HERE.parent.parent / "src"
    asks = "from mentat import agent, corrections; print(agent.compact_at(), callable(corrections.after_summary))"
    env = {**os.environ, **ARMS["after"], "PYTHONPATH": str(src)}
    said = subprocess.run([sys.executable, "-c", asks], env=env, capture_output=True, text=True, check=True).stdout.strip()
    if said != "0.6 True":
        raise ValueError(f"not the code or the setting to test: {said}")


def look(path):
    asked, went_on = False, []   # for each summary after the question: did a tool call follow?
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        asked = asked or e.get("type") == "steered"
        if asked and str(e.get("text") or "").startswith("Compacting"):
            went_on.append(False)
        elif went_on and e.get("type") == "tool_start":
            went_on[-1] = True
    return {"summaries_after": len(went_on), "went_on": sum(went_on), "last_went_on": bool(went_on and went_on[-1])}


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=["--limit", "1500", "--hang", "600"]), arm, task, seed, env, folder)
    return {**row, **look(folder / task / "events.jsonl")}


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    if ORDER[0] not in got:
        return ORDER[0]
    r = got[ORDER[0]]
    told = f"{r['summaries_after']} summaries after the question, a tool call after {r['went_on']}, {r['category']}"
    if not r["summaries_after"]:
        return f"Says nothing: {told}"
    if not r["last_went_on"] and not r["pass"] and r["end"] == "done":
        return f"Drop: {told}"
    return f"Keep: {told}"
