"""Do WIDE_DROP and DEEP_DROP (src/mentat/ctxguard.py) save time by keeping mentat's window from filling up so often, at no cost in
solved tasks? (rule by Fable, Dec 26 2026, before any run)

    GitHub, Actions, "evals": decision-test, plan bench/ladder/window.py, run NAME-CARD, tier 4060ti, cap 0.40

Both switches against none, seed 42, 30 minutes a run, a task's two runs one after the other on one card.
CARD is easy (tasks that usually pass). Only if it ends nothing: pr230, pr109, pr342 and pr150
(tasks that mostly run out of time), a card each and all at once, which takes under 1.5 hours instead of 3.
Lost seconds: reading prompts, plus replies cut off at the length limit. A drop: a prompt over 1,500 characters shorter than the one before,
or a summary.
Off and deleted, at once, over all finished pairs:
- two solved tasks fewer with the switches (net, seed 42);
- an easy task solved only without them fails with them on seeds 43 and 44 too;
- 4 cut replies more with them;
- "[N chars trimmed]", the note in an old edit call, in a line that a run with them added.
On for good, after all eight pairs: per 10 replies at least 22% fewer drops and 10% fewer lost seconds, and at most one solved task fewer.
Otherwise, or without a verdict by Dec 31 or within $1.88: off and deleted.

Fewer drops alone only show that the switches acted (31% fewer in 87 saved failed runs, replayed; 40% in 70 passed ones).
All cards together: `ladder.py bench/ladder/window.py --out all --replay ROWS`, with their rows.jsonl one after the other.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
SWITCHES = "WIDE_DROP,DEEP_DROP"
ARMS = {"none": {}, "both": {f"MENTAT_{n}": "1" for n in SWITCHES.split(",")}}
BASE = ["--prs", "--limit", "1800", "--hang", "600"]
ARGS = {"none": BASE, "both": [*BASE, "--switch", SWITCHES]}
HOURS = 1.5
CARDS = {"easy": ["pr257", "pr261", "pr264", "pr326"], **{t: [t] for t in ("pr230", "pr109", "pr342", "pr150")}}
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
CARD = OUT.rsplit("-", 1)[-1]
ALL = sum(CARDS.values(), [])
TASKS = CARDS.get(CARD) or ALL


def check():
    if CARD not in CARDS:
        raise ValueError(f"the run's name must end in one of {', '.join(CARDS)}")
    for task in TASKS:
        subprocess.run([sys.executable, "bench/selfhost/run.py", "--selftest", "--prs", "--only", task], check=True, capture_output=True, timeout=600)


def look(traces, diff=""):
    """Drops, lost seconds and cut replies of a run's workers."""
    n = {"replies": 0, "drops": 0, "lost_s": 0.0, "cut": 0, "window": 0,
         "marker": bool(re.search(r"^\+.*\[\d+ chars trimmed\]", diff, re.M))}
    for t in traces:
        if not isinstance(t, dict) or t.get("role") in ("conductor", "review"):
            continue
        chars, why = t["prompt_chars"], t["done_reasons"]
        own = {i for i in t["compactions"] if i < len(chars)}
        n["replies"] += len(chars) - len(own)
        n["drops"] += len(own) + sum(a - b > 1500 for i, (a, b) in enumerate(zip(chars, chars[1:], strict=False)) if not own & {i, i + 1})
        cut = [ms for ms, w in zip(t["eval_ms"], why, strict=False) if w == "length"]
        n["lost_s"] = round(n["lost_s"] + (sum(t["prompt_eval_ms"]) + sum(cut)) / 1000, 1)
        n["cut"] += why.count("length")
        n["window"] = t["context"]
    return n


def run(arm, task, seed, env, folder):
    from types import SimpleNamespace

    from ladder import bench_run
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder)
    if row["end"] not in ("done", "timeout"):
        return row
    diff = folder / task / "diff.patch"
    got = look(json.loads((folder / "summary.json").read_text())["results"][0].get("traces") or [], diff.read_text() if diff.exists() else "")
    if 0 < got["window"] < 24576:  # 0: the time ran out before the first record
        return {**row, "end": f"a window of {got['window']}, where the switches do nothing"}
    return {**row, **got}


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    pairs = [(got["none", t, 42], got["both", t, 42]) for t in TASKS if ("none", t, 42) in got and ("both", t, 42) in got]
    none, both = ({k: sum(p[i][k] for p in pairs) for k in ("pass", "replies", "drops", "lost_s", "cut")} for i in (0, 1))
    drops, lost_s = ([10 * x[k] / max(1, x["replies"]) for x in (none, both)] for k in ("drops", "lost_s"))
    wall = [sum(p[i]["wall_s"] for p in pairs if p[0]["pass"] and p[1]["pass"]) for i in (0, 1)]
    told = (f"{len(pairs)} pairs, none / both: solved {none['pass']} / {both['pass']}, per 10 replies {drops[0]:.2f} / {drops[1]:.2f} drops and "
            f"{lost_s[0]:.0f} / {lost_s[1]:.0f} lost seconds, {none['replies']} / {both['replies']} replies, {none['cut']} / {both['cut']} cut, "
            f"{wall[0]:.0f} / {wall[1]:.0f} s for the tasks that both solved")
    if any(r["marker"] for r in rows if r["arm"] == "both"):
        return f"Off: the note of a trimmed edit landed in a file. {told}"
    if both["cut"] - none["cut"] >= 4:
        return f"Off: too many cut replies. {told}"
    if none["pass"] - both["pass"] >= 2:
        return f"Off: two solved tasks fewer. {told}"
    for t in TASKS:
        for arm in ("none", "both") if ALL.index(t) % 2 == 0 else ("both", "none"):
            if (arm, t, 42) not in got:
                return arm, t, 42
    for a, b in pairs:
        t = a["task"]
        if t in CARDS["easy"] and a["pass"] and not b["pass"]:
            for seed in (43, 44):
                if ("both", t, seed) not in got:
                    return "both", t, seed
                if got["both", t, seed]["pass"]:
                    break
            else:
                return f"Off: {t} is lost on all three seeds. {told}"
    if CARD in CARDS:
        return f"This card ends nothing. {told}"
    saved = drops[1] <= 0.78 * drops[0] and lost_s[1] <= 0.9 * lost_s[0]
    return f"{'On' if saved else 'Off: it saves too little'}. {told}"
