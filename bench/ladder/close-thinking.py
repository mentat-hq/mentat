"""Does ending a long thought in the engine beat throwing it away? (rule by Fable, Dec 25 2026, before any run; ends Dec 28)

mentat stops a worker's reply that has thought for 32,000 characters and drops all of it. The "close" arm (MENTAT_CLOSE_THINKING=1) lets
llama.cpp end the thought after num_predict - 3,000 tokens, about 24,500 characters. The reply goes on with the thought in view.
In 139 saved runs the old way hit 29 of them, and 49 of 52 hits came before the first edit.

Only a run that thinks that long says anything, so the off arm goes first, on the tasks that hit most. A run of it with a reply over
24,500 characters of thinking gets its twin, the same task and seed with "close". A twin without an ended thought doesn't count.
A run of a pair is good when a file is edited within 300 s of its first such thought, whether or not the edit is right.
Passes are no measure: these runs hardly ever pass.
- Keep: 4 pairs, "close" is good and "off" is not in at least 3, never the other way round, and 80% of the ended thoughts go on to a
  tool call. By chance alone that happens in about 1 of 20 tests. Then pr201, pr204 and pr206 must still pass before it is on by default.
- Drop: as soon as that can't be reached any more.
- No verdict, and dropped as too rare: 8 off runs with fewer than 2 pairs, or the runs or hours are used up.
One 4060 Ti, $0.70 at most.
"""
import json
import re
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"off": {}, "close": {"MENTAT_CLOSE_THINKING": "1"}}
HOURS = 3.75
LIMIT = 1200  # seconds a run: a first long thought came after 262 to 839
ARGS = ["--prs", "--limit", str(LIMIT), "--hang", "600", "--no-steer"]
ORDER = [(task, seed) for seed in (42, 43, 44) for task in ("pr230", "pr143", "pr146", "pr248")]
LONG, ENDED_LONG, SOON = 24500, 20000, 300  # characters of thinking; an ended thought may be shorter when the prompt is long
PAIRS, WINS = 4, 3
EDITS = ("replace_in_file", "replace_lines", "write_file", "append_file")
ENDED = re.compile(r"\(ended a thought of (\d+) characters; then (a tool call|text|nothing)\)")


def check():
    """The switch must reach the request, and the engine must know the field: an unknown one would be ignored without a word."""
    import os
    import sys
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, llamacpp, llm, toolfmt
    engine.start()
    os.environ["MENTAT_CLOSE_THINKING"] = "1"
    try:
        _, extra = toolfmt.worker_extra("medium")
    finally:
        del os.environ["MENTAT_CLOSE_THINKING"]
    tool = {"type": "function", "function": {"name": "read_file", "description": "Read a file", "parameters": {
        "type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}
    ask = [{"role": "user", "content": "A date parser in src/app.py fails on leap years. Compare ten ways it could fail, each in detail, "
                                       "before you do anything. Then open the file."}]
    ended = acted = 0
    for seed in range(5):
        room = llamacpp.CLOSE_ROOM + llamacpp.CLOSE_MIN
        body = llm.body(MODEL, ask, 32768, tools=[tool], options=llm.chat_options(32768, num_predict=room, seed=seed), **extra)
        reply = llm.chat(body, 600)["message"]
        thought = reply.get("thinking") or ""
        ended += toolfmt.CLOSE_NOTE in thought
        acted += toolfmt.CLOSE_NOTE in thought and bool(reply.get("tool_calls"))
        if len(thought) > llamacpp.CLOSE_MIN * 6:
            raise ValueError(f"the engine let a thought run on for {len(thought)} characters")
    if ended < 3 or acted < ended - 1:  # too few ended thoughts would prove nothing, and end as "too rare" after all the money
        raise ValueError(f"{ended} of 5 thoughts were ended, {acted} of them went on to a tool call")


def look(path):
    """What a run's events say: when its first long thought was over, whether an edit followed soon, and how ended thoughts went on."""
    size, last, first, good, went = 0, 0.0, None, False, []
    for line in path.read_text().splitlines() if path.exists() else []:
        e = json.loads(line)
        kind, t = e.get("type"), float(e.get("t") or 0)
        if kind == "think":
            size, last = size + len(str(e.get("text") or "")), t
            if size > LONG and first is None:
                first = t
        elif kind == "info" and (m := ENDED.match(str(e.get("text") or ""))):
            went.append(m[2])
            if first is None and int(m[1]) >= ENDED_LONG:
                first = last  # when the thought was over: this line comes only after the tool call is written
            size = 0
        elif kind in ("tool_start", "run_start", "say", "usage") or str(e.get("text") or "").startswith("(stopped a reply that only"):
            size = 0
        if kind == "tool_end" and e.get("name") in EDITS and e.get("status") == "ok" and first is not None and t - first <= SOON:
            good = True
    if first is not None and first > LIMIT - SOON:
        first = None  # too late in the run to see what follows
    return {"long_at": first, "good": good, "went": went}


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run  # the script that runs this plan
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder)
    return {**row, **look(folder / task / "events.jsonl")}


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    pairs, offs, went = [], 0, []
    for task, seed in ORDER:
        wins = sum(c["good"] and not o["good"] for o, c in pairs)
        if len(pairs) >= PAIRS or any(o["good"] and not c["good"] for o, c in pairs) or len(pairs) - wins > PAIRS - WINS:
            break
        if offs >= 8 and len(pairs) < 2:
            return f"No verdict, too rare: {len(pairs)} pairs in {offs} runs. Dropped"
        off = got.get(("off", task, seed))
        if off is None:
            return "off", task, seed
        offs += 1
        if off["long_at"] is None:
            continue
        close = got.get(("close", task, seed))
        if close is None:
            return "close", task, seed
        went += close["went"]
        if close["long_at"] is not None and close["went"]:
            pairs.append((off, close))
    else:
        if len(pairs) < PAIRS:
            return f"No verdict, too rare: {len(pairs)} pairs in {offs} runs. Dropped"
    wins = sum(c["good"] and not o["good"] for o, c in pairs)
    lost = sum(o["good"] and not c["good"] for o, c in pairs)
    acted = went.count("a tool call")
    said = f"better in {wins}, worse in {lost} of {len(pairs)} pairs; {acted} of {len(went)} ended thoughts went on to a tool call"
    return f"{'Keep' if wins >= WINS and not lost and acted >= 0.8 * len(went) else 'Drop'}: {said}"
