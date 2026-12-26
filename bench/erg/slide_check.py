"""How often `mentat chart` says that a measurement slides on all tools when it only wanders, and how often it finds a real slide: code alone, no model.

  uv run python bench/erg/slide_check.py --empty 1000 --planted 100

The made-up tablets of search_check.py with 300 batches, whose hardness wanders slowly or fast, jumps once, or has one tool that goes bad late
or slides alone. A real slide is 2 standard deviations, starts anywhere in the first 70% of the batches and is steady or fast at first. Bar, written
before the first run: at most 70 of 1,000 files without a slide are said to have one, at least 85 of 100 slides are found, with the right direction.
Dec 26 2026: the first count (--seed 0) failed, 27 of 1,000 and 78 of 100. With REST and JUMP looser, set on files 500000 to 700199, new ones passed
(--seed 2000000): 36 of 1,000 and 93 of 100. After Fable's review, --seed 3000000: 33 and 97. Slow wandering is the weak spot, up to 12 of 100 of those files,
and of slides that wander as well (--both) only 44 of 100 are found.
"""
from __future__ import annotations

import argparse
import collections
import os
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import search_check
from mentat.erg import duck, slide

EMPTY = ("flat", "wanders 0.03", "wanders 0.06", "wanders 0.1", "wanders 0.15", "jumps", "one tool goes bad late", "one tool slides")
PLANTED = ("steady slide", "slide, fast at first")
BOTH = "steady slide that wanders 0.06"  # beside the bar, --both


def one(job: tuple[int, bool, bool]) -> tuple[bool, str, bool]:
    seed, planted, both = job
    r = random.Random(f"slide {seed}")
    while True:  # hardness is made here, the rest of the file there
        head, rows, layout, _, kind = search_check.tablets(r, False)
        if kind[2] != "overtaking 60":  # else the slide itself is mixed up
            break
    n, kind = len(rows), BOTH if both else r.choice(PLANTED if planted else EMPTY)
    y, way = [r.gauss(100, 1) for _ in rows], r.choice((-1, 1))
    if planted:
        begin, power = r.uniform(0, 0.7) * n, 0.5 if kind == PLANTED[1] else 1
        y = [v + way * 2 * (max(0, i - begin) / (n - begin)) ** power for i, v in enumerate(y)]
    if "wanders" in kind:
        x = 0.0
        for i in range(n):
            x += r.gauss(0, float(kind.split()[-1]))
            y[i] += x
    elif kind != "flat" and not planted:
        begin, size, tool = r.uniform(0.2, 0.9) * n, r.choice((1, 1.5, 2, 3)), r.choice([row[1] for row in rows])
        y = [v + way * size * (i >= begin) * (kind == "jumps" or (rows[i][1] == tool) * (1 if "late" in kind else (i - begin) / (n - begin))) for i, v in enumerate(y)]
    at = head.index("hardness")
    for row, v in zip(rows, y):
        row[at] = f"{v:.3f}"
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp, "t.csv")
        f.write_text("\n".join(",".join(row) for row in [head, *rows]) + "\n")
        found = slide.find(f"read_csv({duck.file(f)})", layout, "hardness", lambda sql: duck.query(sql, [f]))
    return planted, kind, bool(found) and (not planted or found.size * way > 0)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--empty", type=int, default=1000)
    p.add_argument("--planted", type=int, default=100)
    p.add_argument("--both", type=int, default=0)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    jobs = [(a.seed + i, False, False) for i in range(a.empty)] + [(a.seed + 100_000 + i, True, i >= a.planted) for i in range(a.planted + a.both)]
    kinds = collections.defaultdict(lambda: [0, 0])
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for planted, kind, said in pool.map(one, jobs, chunksize=4):
            kinds[planted, kind][0] += said
            kinds[planted, kind][1] += 1
    for (planted, kind), (said, of) in sorted(kinds.items()):
        print(f"{'slide found' if planted else 'slide said where none is'}  {kind:24} {said:4} of {of}")
    wrong, found = (sum(said for (planted, kind), (said, _) in kinds.items() if planted is which and kind != BOTH) for which in (False, True))
    ok = wrong <= 0.07 * a.empty and found >= 0.85 * a.planted
    print(f"{'PASS' if ok else 'FAIL'}: {wrong} of {a.empty} files without a slide are said to have one, {found} of {a.planted} slides found")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
