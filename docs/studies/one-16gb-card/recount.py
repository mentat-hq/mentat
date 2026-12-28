"""Recompute the case study's model test and switch test from the two CSV files beside this script: python recount.py"""
import csv
from math import comb
from pathlib import Path

HERE = Path(__file__).parent


def rows(name):
    with open(HERE / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


print("Three models: passed, right on disk, hit the limit, tasks on both seeds, tasks at least once")
runs = rows("three-models.csv")
for model in dict.fromkeys(r["model"] for r in runs):
    mine = [r for r in runs if r["model"] == model]
    wins = {t: sum(int(r["pass"]) for r in mine if r["task"] == t) for t in {r["task"] for r in mine}}
    print(f"  {model}: {sum(wins.values())} of {len(mine)},", sum(int(r["pass_on_disk"]) for r in mine),
          sum(r["category"] == "timeout" for r in mine), sum(w == 2 for w in wins.values()), sum(w > 0 for w in wins.values()))

print("Five switches: passes with it, without it, chance of a gap this big when results are shuffled within each task")
runs = rows("five-switches.csv")
tasks = [[r for r in runs if r["task"] == t] for t in dict.fromkeys(r["task"] for r in runs)]
for switch in ("short_tool_list", "state_intent", "check_input", "choose_approach", "test_first"):
    on = sum(int(r["pass"]) for r in runs if r[switch] == "1")
    off = sum(int(r["pass"]) for r in runs if r[switch] == "0")
    odds = {0: 1.0}  # passes with the switch on -> chance: 4 of a task's 8 runs are drawn
    for task in tasks:
        k = sum(int(r["pass"]) for r in task)
        step = {}
        for total, p in odds.items():
            for hit in range(max(0, k - 4), min(4, k) + 1):
                step[total + hit] = step.get(total + hit, 0) + p * comb(k, hit) * comb(8 - k, 4 - hit) / comb(8, 4)
        odds = step
    luck = sum(p for total, p in odds.items() if abs(2 * total - on - off) >= abs(on - off))
    print(f"  {switch}: {on}, {off}, {luck:.1%}")
