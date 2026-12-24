"""Recompute the study's main numbers from runs.csv alone: python3 recount.py"""
import csv
from collections import Counter
from math import comb
from pathlib import Path
from statistics import median

rows = list(csv.DictReader((Path(__file__).parent / "runs.csv").open()))
R = {(r["arm"], r["task"], r["seed"]): r for r in rows}
tasks = sorted({r["task"] for r in rows}, key=int)
full = [t for t in tasks if all((a, t, s) in R for a in "mo" for s in ("42", "43"))]
print("rows", len(rows), "tasks", len(tasks), "in both arms on both seeds", len(full), "left out", set(tasks) - set(full))
for key in ("pass", "on_disk"):
    got = {(a, w): {t for t in full if w(R[(a, t, s)][key] == "1" for s in ("42", "43"))} for a in "mo" for w in (all, any)}
    for w in (all, any):
        m, o = got["m", w], got["o", w]
        won, lost = o - m, m - o
        n, k = len(won) + len(lost), max(len(won), len(lost))
        p1 = sum(comb(n, i) for i in range(k, n + 1)) / 2**n if n else 1
        print(key, "both seeds" if w is all else "either seed", "mentat", len(m), "OpenCode", len(o), "won", sorted(won, key=int),
              "lost", sorted(lost, key=int), f"sign test one-sided {p1:.3f} two-sided {min(1, 2 * p1):.3f}")
for a, name in (("m", "mentat"), ("o", "OpenCode")):
    for label, rs in (("20 tasks", [r for r in rows if r["arm"] == a and r["task"] in full]), ("all runs", [r for r in rows if r["arm"] == a])):
        ok = [r for r in rs if r["pass"] == "1"]
        wall, tok = [float(r["wall_s"]) for r in rs], [int(r["tokens"]) for r in rs]
        print(name, label, len(rs), "runs, passes", len(ok), {s: sum(r["seed"] == s for r in ok) for s in ("42", "43")},
              "on disk", sum(r["on_disk"] == "1" for r in rs), "median s", round(median(wall), 1),
              "median s of passes", round(median(float(r["wall_s"]) for r in ok), 1), "min per pass", round(sum(wall) / 60 / len(ok), 1),
              "tokens per pass", round(sum(tok) / len(ok)), "at the limit", sum(r["end"] == "timeout" for r in rs),
              dict(Counter(r["category"] for r in rs if r["pass"] == "0")),
              "median calls", median(int(r["model_calls"]) for r in rs), "summaries", sum(int(r["summaries"]) for r in rs))
