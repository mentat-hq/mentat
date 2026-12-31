"""How often a comparison of groups calls out a difference that isn't there, and how often it sees one that is: code alone, no model.

  uv run python bench/erg/compare_check.py --runs 400

Made-up files of the kinds that fool a plain ANOVA: wafers of one lot, one operator's readings, times to the minute that hardly ever
repeat while everything drifts, shifts and lots together. Bar for every kind: at most 7.5% false alarms (5% is what p < 0.05 promises,
and 400 runs scatter by 1.1), and a planted difference seen at least as often as KINDS says. Takes about 40 minutes on 4 cores.
"""
from __future__ import annotations

import argparse
import datetime
import math
import os
import random
import sys
import tempfile
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat.erg import chart

START = datetime.datetime(2026, 3, 1)


def lots(r: random.Random, gap: float, per: int = 6, size: int = 25, spread: float = 1.0) -> Iterator[dict]:
    """Every tool has lots of its own."""
    for t in range(3):
        for k in range(per):
            level = r.gauss(gap * (t == 0), spread)
            for i in range(size):
                yield {"tool": f"T{t}", "lot": f"L{t}{k}", "wafer": i + 1, "y": level + r.gauss(0, 1)}


def operators(r: random.Random, gap: float) -> Iterator[dict]:
    """The same operators and the same lots on every tool."""
    who, what = [r.gauss(0, 0.5) for _ in range(4)], [[r.gauss(gap * (t == 0), 1) for _ in range(8)] for t in range(3)]
    for t in range(3):
        for k in range(8):
            for i in range(12):
                yield {"tool": f"T{t}", "lot": f"L{t}{k}", "operator": f"O{i % 4}", "y": what[t][k] + who[i % 4] + r.gauss(0, 1)}


def minutes(r: random.Random, gap: float) -> Iterator[dict]:
    """Days have a level of their own, and one tool runs more often late than early."""
    level = [d * 0.1 + r.gauss(0, 0.5) for d in range(20)]
    for _ in range(300):
        t, d = r.randrange(4), r.randrange(20)
        if t == 0 and r.random() < 0.6:
            d = r.randrange(10, 20)
        yield {"tool": f"T{t}", "at": f"{START + datetime.timedelta(days=d, minutes=r.randrange(1440)):%Y-%m-%d %H:%M}", "y": level[d] + gap * (t == 0) + r.gauss(0, 1)}


def long_lots(r: random.Random, gap: float) -> Iterator[dict]:
    """Each lot runs for four days, one after another on every tool."""
    for t in range(3):
        for k in range(5):
            level = r.gauss(gap * (t == 0), 1)
            for i in range(20):
                yield {"tool": f"T{t}", "lot": f"L{t}{k}", "at": f"{START + datetime.timedelta(days=4 * k + i // 5):%Y-%m-%d}", "y": level + r.gauss(0, 0.5)}


def shifts(r: random.Random, gap: float) -> Iterator[dict]:
    for t in range(3):
        for s in range(2):
            for _ in range(6):
                yield {"tool": f"T{t}", "at": ("day", "night")[s], "y": 3 * s + gap * (t == 0) + r.gauss(0, 1)}


def lots_in_shifts(r: random.Random, gap: float) -> Iterator[dict]:
    for t in range(3):
        for s in range(2):
            for k in range(4):
                level = r.gauss(3 * s + gap * (t == 0), 1)
                for _ in range(10):
                    yield {"tool": f"T{t}", "at": ("day", "night")[s], "lot": f"L{t}{s}{k}", "y": level + r.gauss(0, 1)}


def days(r: random.Random, gap: float) -> Iterator[dict]:
    """Tools react to each day in their own way, so the readings of one day say little."""
    for d in range(6):
        for t in range(3):
            level = r.gauss(d + gap * (t == 0), 0.7)
            for _ in range(8):
                yield {"tool": f"T{t}", "at": f"{START + datetime.timedelta(days=d):%Y-%m-%d}", "y": level + r.gauss(0, 1)}


def lots_in_batches(r: random.Random, gap: float) -> Iterator[dict]:
    for t in range(3):
        for b in range(4):
            batch = r.gauss(gap * (t == 0), 1)
            for k in range(3):
                level = r.gauss(batch, 1)
                for i in range(9):
                    yield {"tool": f"T{t}", "batch": f"B{t}{b}", "lot": f"L{t}{b}{k}", "operator": f"O{i % 3}", "y": level + r.gauss(0, 1)}


def center_and_edge(r: random.Random, gap: float) -> Iterator[dict]:
    """Every wafer has readings of both, so its readings in one zone are no wafer of their own."""
    for t in range(3):
        for w in range(6):
            level = r.gauss(gap * (t == 0), 1)
            for i in range(10):
                yield {"tool": f"T{t}", "wafer": f"W{t}{w}", "at": ("center", "edge")[i % 2], "y": level + i % 2 + r.gauss(0, 0.5)}


def every_operator(r: random.Random, gap: float) -> Iterator[dict]:
    """Every operator works on every tool."""
    who = [r.gauss(0, 1) for _ in range(5)]
    for t in range(3):
        for i in range(30):
            yield {"tool": f"T{t}", "operator": f"O{i % 5}", "y": who[i % 5] + gap * (t == 0) + r.gauss(0, 1)}


def numbered_operators(r: random.Random, gap: float) -> Iterator[dict]:
    """Operators 1 to 5 are other people on every tool."""
    for t in range(3):
        for o in range(5):
            level = r.gauss(gap * (t == 0), 1)
            for _ in range(6):
                yield {"tool": f"T{t}", "operator": o + 1, "y": level + r.gauss(0, 1)}


def own_lots(r: random.Random, gap: float, many: int = 2, tools: int = 2, per: int = 4, person: float = 2.0, habit: float = 0.0) -> Iterator[dict]:
    """The same operators work on every tool, each with lots of their own. `habit`: how much their way of working differs from tool to tool."""
    who = [r.gauss(0, person) for _ in range(many)]
    for t in range(tools):
        for o in range(many):
            ways = r.gauss(0, habit)
            for k in range(per):
                level = who[o] + ways + r.gauss(gap * (t == 0), 2)
                for _ in range(4):
                    yield {"tool": f"T{t}", "operator": f"O{o}", "lot": f"L{t}{o}{k}", "y": level + r.gauss(0, 0.5)}


def wild(make, share: float = 0.03, only: str = "", far: float = 40):
    """The same file with a few readings far off, up or down, on all tools or on one."""
    def made(r: random.Random, gap: float) -> Iterator[dict]:
        for row in make(r, gap):
            hit = r.random() < share and (not only or row["tool"] == only)
            yield row | {"y": row["y"] + (r.choice((-far, far)) if not only else far) * hit}
    return made


def skewed(r: random.Random, gap: float) -> Iterator[dict]:
    """Many small readings and a long tail, two tools, everything drifts. None of it is wild."""
    for i in range(300):
        t = r.randrange(2)
        yield {"tool": f"T{t}", "y": math.exp(r.gauss(0.002 * i + gap * (t == 0), 0.8))}


# With 2 operators a quarter of the files look as if the gaps change by chance, whatever the gap, and those are seldom clear
KINDS = {  # rows, a gap to plant, and how often it has to be seen
    "6 lots a tool": (lots, 2.5, 0.85),
    "3 lots a tool": (lambda r, gap: lots(r, gap, 3), 4, 0.7),
    "lots that don't differ": (lambda r, gap: lots(r, gap, spread=0), 0.8, 0.85),
    "operators and lots": (operators, 2, 0.7),
    "times to the minute": (minutes, 0.7, 0.8),
    "lots of 4 days": (long_lots, 2.5, 0.7),
    "2 shifts": (shifts, 1.6, 0.85),
    "lots in 2 shifts": (lots_in_shifts, 2, 0.7),
    "6 days": (days, 2, 0.8),
    "lots inside batches": (lots_in_batches, 4, 0.8),
    "every operator, all tools": (every_operator, 1.2, 0.8),
    "numbered operators": (numbered_operators, 3, 0.8),
    "2 operators' own lots": (own_lots, 5, 0.6),
    "own lots, operators alike": (lambda r, gap: own_lots(r, gap, person=0), 5, 0.6),
    "own lots, 3 operators": (lambda r, gap: own_lots(r, gap, 3, 3, 3), 5, 0.8),
    "own lots, small habits": (lambda r, gap: own_lots(r, gap, 4, 2, 2, habit=1), 5, 0.65),
    "center and edge": (center_and_edge, 2.5, 0.8),
    "wild, one by one": (wild(lambda r, gap: ({"tool": f"T{i % 4}", "y": r.gauss(gap * (i % 4 == 0), 1)} for i in range(240))), 0.8, 0.85),
    "wild, 6 lots a tool": (wild(lots), 2.5, 0.8),
    "wild, to the minute": (wild(minutes), 0.8, 0.8),
    "wild, every operator": (wild(every_operator), 1.4, 0.8),
    "wild on one tool": (wild(lambda r, gap: ({"tool": f"T{i % 4}", "y": r.gauss(gap * (i % 4 == 0), 1)} for i in range(160)), 0.05, "T1"), 0.8, 0.85),
    "skewed": (skewed, 0.4, 0.8),
}


def one(job: tuple[int, str, bool, str]) -> bool:
    seed, kind, planted, engine = job
    if engine:
        from mentat import engine as home
        home.DIR = Path(engine)
    make, gap, _ = KINDS[kind]
    rows = list(make(random.Random(seed), gap if planted else 0))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp, "t.csv")
        f.write_text("\n".join([",".join(rows[0]), *(",".join(map(str, r.values())) for r in rows)]) + "\n")
        found = chart.answer(f, {"chart": "compare", "y": "y", "group": "tool"} | ({"x": "at"} if "at" in rows[0] else {}), Path(tmp, "home"))
    return found.test is not None and found.test.p < 0.05


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--runs", type=int, default=400)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--engine", default="", help="folder of mentat's engine, if not the usual one")
    p.add_argument("--only", default="", help="kinds whose name holds this")
    a = p.parse_args()
    ok = True
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for kind, (_, _, bar) in ((k, v) for k, v in KINDS.items() if a.only in k):
            false = sum(pool.map(one, [(a.seed + i, kind, False, a.engine) for i in range(a.runs)], chunksize=4)) / a.runs
            seen = sum(pool.map(one, [(a.seed + i, kind, True, a.engine) for i in range(a.runs // 4)], chunksize=4)) / (a.runs // 4)
            good = false <= 0.075 and seen >= bar
            ok &= good
            print(f"{'ok  ' if good else 'FAIL'} {kind:24} false alarms {false:6.1%}   planted difference seen {seen:4.0%} (bar {bar:.0%})", flush=True)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
