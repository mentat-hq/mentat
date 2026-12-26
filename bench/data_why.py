#!/usr/bin/env python3
"""why FILE.csv COLUMN: which machine, step or number goes with a low or high COLUMN.

A stand-in for the search that mentat's data analysis gets, only for bench/ladder/data-demo.py: does Qwen use such an answer and believe it?
Same idea as that search: each batch against the ones around it, and a cut-off from results shifted along the calendar. Only for that test's files.
It goes when the real one is on main.
"""
import csv
import math
import random
import statistics as st
import sys

NEAR, SHIFTS = 10, 100


def gap(off, on):
    """(how far the batches in `on` are from the rest, the same in units of its error)"""
    a, b = [v for v, x in zip(off, on, strict=True) if x], [v for v, x in zip(off, on, strict=True) if not x]
    g = st.fmean(a) - st.fmean(b)
    return g, abs(g) / math.sqrt(st.pvariance(off) * (1 / len(a) + 1 / len(b)))


def slide(y):
    """(first batch of a slide that lasts to the end, its depth there): flat, then a straight line down or up."""
    best = None
    for k in range(30, len(y) - 30, 5):
        x = [max(0, i - k) for i in range(len(y))]
        mx, my = st.fmean(x), st.fmean(y)
        b = sum((p - mx) * (q - my) for p, q in zip(x, y, strict=True)) / sum((p - mx) ** 2 for p in x)
        left = sum((q - my - b * (p - mx)) ** 2 for p, q in zip(x, y, strict=True))
        best = min(best or (left, k, b * x[-1]), (left, k, b * x[-1]))
    return best[1:]


def main(path, column):
    with open(path, newline="") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: r["test_date"])
    y = [float(r[column]) for r in rows]
    off = [v - st.median(y[max(0, i - NEAR):i] + y[i + 1:i + NEAR + 1]) for i, v in enumerate(y)]
    steps = [c for c in rows[0] if c + "_date" in rows[0]]
    kinds = [c for c in rows[0] if c != column and not c.endswith("_date") and c != "batch"]
    numbers = [c for c in kinds if c not in steps and len({r[c] for r in rows}) > 20]
    groups = {}
    for c in kinds:
        if c in numbers:
            mid = st.median(float(r[c]) for r in rows)
            groups[c, f"above {mid:g}"] = [float(r[c]) > mid for r in rows]
        else:
            groups |= {(c, name): [r[c] == name for r in rows] for name in sorted({r[c] for r in rows})}
    shifts = random.Random(1).sample(range(NEAR, len(y) - NEAR), SHIFTS)
    highest = sorted(max(gap(off[s:] + off[:s], on)[1] for on in groups.values()) for s in shifts)
    cut = highest[int(0.95 * len(highest))]
    found = sorted(((*gap(off, on), c, name) for (c, name), on in groups.items()), key=lambda x: (-round(x[1], 6), sum(groups[x[2:]])))  # of two alone, the one with fewer batches is the odd one
    k, depth = slide(y)
    print(f"{column} in {path}: {len(y)} batches, {', '.join(kinds)} searched.\n"
          f"Every batch is compared with the {2 * NEAR} made around the same time, so a machine isn't blamed for running in a bad week.\n")
    g, score, c, name = found[0]
    clear = score > cut
    if clear:
        on = groups[c, name]
        early, late = gap(off[:k], on[:k])[0], gap(off[k:], on[k:])[0]
        along = "all along" if min(early / g, late / g) > 0.5 else "but not all along"
        print(f"Stands out: {c} {name}. Its {sum(on)} batches are {abs(g):.1f} {'lower' if g < 0 else 'higher'} than the others made around the same time, "
              f"{along}: {early:+.1f} until {rows[k]['test_date'][:10]}, {late:+.1f} after. Chance: under 5 in 100 for a gap this big anywhere in the file.")
    else:
        print("Nothing stands out: no machine, step or number goes with it.")
    seen = cut * st.pstdev(off) / math.sqrt(len(y) * 3 / 16)
    print(f"Searched too, nothing found: {', '.join(x for x in kinds if not clear or x != c)}. A gap of about {seen:.1f} on a quarter of the batches would have shown.\n")
    moved = [st.fmean(y[i] for i in range(k, len(y)) if on[i]) - st.fmean(y[i] for i in range(k) if on[i]) for (c, _), on in groups.items() if c in steps]
    alike = "Every machine moves that way" if max(moved) < 0 or min(moved) > 0 else "Not every machine moves that way"
    print(f"Over time, apart from that: {'down' if depth < 0 else 'up'} by about {abs(depth):.0f} from about {rows[k]['test_date'][:10]} to the end. "
          f"{alike}, by {min(map(abs, moved)):.0f} to {max(map(abs, moved)):.0f} on average. This search can't say why.")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: why FILE.csv COLUMN")
    main(*sys.argv[1:])
