"""Picks the moments of keep-thinking.py from unpacked results, by the rule in its header:

    python3 bench/moments/keep-thinking-pick.py RUN_FOLDER...     folders with events.jsonl and requests.jsonl, one a try
"""
import json
import runpy
import sys
from pathlib import Path

P = runpy.run_path(str(Path(__file__).parents[1] / "ladder" / "keep-thinking.py"), run_name="pick")
ctxguard, moment, KEEP, CAL = P["ctxguard"], P["moment"], P["KEEP"], P["CAL"]
from mentat import editpush, requestlog  # noqa: E402  (the plan sets the path)


def paid(today, full, tools):
    """Today's request with the newest thinking back, and as many of the oldest whole outputs hidden as that costs."""
    idea = [{**m, "thinking": full[i]} if i in full else dict(m) for i, m in enumerate(today)]
    stays = ctxguard.newest_thinking(idea, KEEP)
    for i, m in enumerate(idea):
        ctxguard._pop_thinking(m, stays.get(i, 0))
    most = ctxguard.estimate(today, tools, CAL)
    last = max(i for i, m in enumerate(idea) if m["role"] == "assistant")
    for i, m in enumerate(idea):
        if ctxguard.estimate(idea, tools, CAL) <= most:
            return idea
        if m["role"] == "tool" and i < last:
            ctxguard._mask_tool_msg(m, fact_fn=P["fact"])
    return idea if ctxguard.estimate(idea, tools, CAL) <= most else None


picked = []
for d in map(Path, sys.argv[1:]):
    events = [json.loads(line) for line in (d / "events.jsonl").read_text().splitlines()]
    rows = list(requestlog.read((d / "requests.jsonl").read_text().splitlines()))
    stop = min((e["t"] for e in events if e["type"] in ("edit", "plan")), default=1e9)
    full, fit = {}, []
    for r in rows:
        body = r["body"]
        ms = P["ours"](body["messages"])
        if len(ms) <= 2:  # a new worker, or a chat that was summed up
            full = {}
            continue
        if r["t"] - rows[0]["t"] >= stop or any(editpush.NOTE in str(m["content"]) for m in ms):
            break
        for i, m in enumerate(ms):
            if len(m.get("thinking") or "") > len(full.get(i, "")):
                full[i] = m["thinking"]
        seen = sum(len(m.get("thinking") or "") for m in ms)
        if ms[-1]["role"] == "tool" and seen < 1000 and sum(map(len, full.values())) - seen >= 1500 and (idea := paid(ms, full, body["tools"])):
            fit.append([body, {**body, "messages": P["sent"](idea)}])
    take = fit if len(fit) <= 4 else [fit[round(k * (len(fit) - 1) / 3)] for k in range(4)]
    print(d, len(fit), "fit,", len(take), "taken")
    picked += [b for pair in take for b in pair]
moment.save(P["SAVED"], picked)
print(len(picked) // 2, "moments,", P["SAVED"].stat().st_size, "bytes")
