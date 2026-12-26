"""How often the search for a cause blames an innocent step, and how often it finds a planted one: code alone, no model.

  uv run python bench/erg/search_check.py --empty 1000 --planted 100

Made-up tablets: 300 batches, 20 to 40 steps with 2 to 8 tools each, a blend time, and hardness. Tools change at random, in
runs, or by blocks of the calendar. Hardness drifts, jumps, or moves with the calendar of one step, and may have wild readings. Batches overtake each
other between steps by up to 60 places. Bar: at most 70 of 1,000 empty files blamed, at least 85 of 100 causes (a tool with
10 to 40% of the batches, 1.5 standard deviations low) found as the first find. Takes about 5 minutes on 4 cores.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import os
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat.erg import duck, search
from mentat.erg.layout import Layout

START = datetime.datetime(2026, 3, 1)
TREND = ("flat", "drift", "jump", "one step's calendar")
WILD = ("nothing wild", "wild readings", "a wild stretch")  # overload and the like: 3 in 100, or 3 in 10 for a fifth of the time
DATES = ("a date per step", "one date", "no date")


def tools_of(r: random.Random, order) -> list[int]:
    """Which tool of one step each batch ran on: at random, in runs, or by blocks of the calendar. `order` is how they came to it."""
    tools, how, use, now = r.randint(2, 8), r.random(), [0] * len(order), 0
    for place, i in enumerate(order):
        if how < 0.7 or how < 0.85 and r.random() < 1 / 8 or place % 40 == 0:
            now = r.randrange(tools)
        use[i] = now
    return use


def tablets(r: random.Random, planted: bool, n: int = 300) -> tuple[list[str], list[list], Layout, str, tuple]:
    steps, shuffle = r.randint(20, 40), r.choice((0, 5, 20, 60))
    trend, dates = r.choice(TREND), r.choice(DATES)
    at = [[i + r.uniform(-shuffle, shuffle) for i in range(n)] for _ in range(steps)]  # when each batch came to each step
    uses = [tools_of(r, sorted(range(n), key=at[s].__getitem__)) for s in range(steps)]
    y = [r.gauss(100, 1) for _ in range(n)]
    walk, x = [], 0.0
    for i in range(3 * n):
        x += r.gauss(0, 0.15)
        walk.append(x if trend != "jump" else 1.5 * (i > 1.6 * n))
    if trend != "flat":
        own = at[r.randrange(steps)] if trend == TREND[3] else range(n)
        y = [v + walk[int(own[i]) + n] for i, v in enumerate(y)]
    wild = r.choice(WILD)
    if wild != WILD[0]:
        y = [v + 40 * (r.random() < (0.03 if wild == WILD[1] else 0.3 * (0.5 * n <= i < 0.7 * n))) for i, v in enumerate(y)]
    cause = ""
    if planted:
        fits = [(s, t) for s in range(steps) for t in set(uses[s]) if 0.1 * n <= uses[s].count(t) <= 0.4 * n and sum(a != b for a, b in zip(uses[s], uses[s][1:])) > 60]
        s, t = r.choice(fits)
        y, cause = [v - 1.5 * (uses[s][i] == t) for i, v in enumerate(y)], f"tool step{s + 1}=T{t + 1}"
    names = [f"tool step{s + 1}" for s in range(steps)]
    clock = lambda place: (START + datetime.timedelta(hours=3 * place)).strftime("%Y-%m-%d %H:%M:%S")
    head = ["batch", *names, *(f"date step{s + 1}" for s in range(steps)), "blend_min", "hardness", "test date"]
    rows = [[f"B{i:04}", *(f"T{u[i] + 1}" for u in uses), *(clock(a[i] + 100) for a in at), f"{r.uniform(5, 15):.1f}", f"{y[i]:.3f}", clock(i + 200)] for i in range(n)]
    layout = Layout(None, n, names, ["blend_min", "hardness"], {f"tool step{s + 1}": f"date step{s + 1}" for s in range(steps)} if dates == DATES[0] else {}, None if dates == DATES[2] else "test date")
    return head, rows, layout, cause, (trend, dates, f"overtaking {shuffle}", wild)


def one(job: tuple[int, bool]) -> tuple[bool, str, str, tuple]:
    seed, planted = job
    head, rows, layout, cause, kind = tablets(random.Random(seed), planted)
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp, "t.csv")
        f.write_text("\n".join(",".join(r) for r in [head, *rows]) + "\n")
        found = search.search(f"read_csv({duck.file(f)})", layout, "hardness", lambda sql: duck.query(sql, [f]))
    clear = found.clear()
    return planted, cause, (f"{clear[0].column}={clear[0].tools[0].name}" if clear[0].tools else clear[0].column) if clear else "", kind


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--empty", type=int, default=1000)
    p.add_argument("--planted", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--engine", help="folder of mentat's engine, if not the usual one")
    a = p.parse_args()
    if a.engine:
        from mentat import engine
        engine.DIR = Path(a.engine)
    jobs = [(a.seed + i, False) for i in range(a.empty)] + [(a.seed + 100_000 + i, True) for i in range(a.planted)]
    blamed, missed, wrong, kinds = 0, 0, 0, collections.defaultdict(lambda: [0, 0])
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for planted, cause, said, kind in pool.map(one, jobs, chunksize=4):
            bad = said != cause
            blamed += not planted and bad
            missed += planted and not said
            wrong += planted and bool(said) and bad
            for k in kind:
                kinds[planted, k][0] += bad
                kinds[planted, k][1] += 1
    for (planted, k), (bad, of) in sorted(kinds.items()):
        print(f"{'cause missed or wrong' if planted else 'innocent blamed'}  {k:22} {bad:4} of {of}")
    ok = blamed <= 0.07 * a.empty and missed + wrong <= 0.15 * a.planted
    print(f"{'PASS' if ok else 'FAIL'}: {blamed} of {a.empty} empty files blamed a step; of {a.planted} planted causes {a.planted - missed - wrong} found, {wrong} wrong, {missed} missed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
