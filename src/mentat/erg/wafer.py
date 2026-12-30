"""Where on a wafer dies fail, or how a measurement lies across it. The numbers per die, and the sentences about them.

A wafer is taken as round: it reaches from the first to the last die both ways, whatever the shape of its dies.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable

from . import chart, data, duck, spec

INNER, OUTER = 0.4, 0.85  # of the radius: what counts as the center, and from where on it's the edge
SHUFFLES = 99
RARE = 0.0005  # how seldom chance may do as much in one of the seven parts
CLEAR = 3.5  # the same for measurements, in standard errors
APART = 0.5  # of the spread from die to die: how far the highest and the lowest part are apart to be named
MOST = 5_000  # fails to shuffle; with more it takes seconds
DENSE = 0.25  # of the dies: with more fails large groups form by chance, and hide a clear patch


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    value, x, y = d["value"], duck.name(d["x"]), duck.name(d["y"])
    good, where = spec.passing(d, table.columns), d.get("where") or []
    what = f"CASE WHEN {spec.rows([[value, '!=', good]], table.columns)} THEN 1 ELSE 0 END" if good is not None else duck.name(value)
    kept = f"{duck.name(value)} IS NOT NULL AND {spec.rows(where, table.columns)}"
    # every place counts for how far the wafer reaches, also one without a value or left out by its place or value: else a half-tested wafer has its center elsewhere
    rows = ask(f"""SELECT {x}::BIGINT x, {y}::BIGINT y, count(CASE WHEN {kept} THEN 1 END) n, avg(CASE WHEN {kept} THEN {what} END)::DOUBLE v FROM {table.rows_sql}
      WHERE {spec.rows([w for w in where if w[0] not in (d['x'], d['y'], value)], table.columns)} AND {x} IS NOT NULL AND {y} IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""")[0]
    across, up = _steps([r["x"] for r in rows]), _steps([r["y"] for r in rows])
    places = {(across[r["x"]], up[r["y"]]): (r["x"], r["y"]) for r in rows}
    rows = [r for r in rows if r["n"]]
    if not rows:
        return chart.Answer(f"No row has a die's place and {value}" + (" under these filters." if where else "."))
    dies = {(across[r["x"]], up[r["y"]]): r["v"] for r in rows}
    readings, most = sum(r["n"] for r in rows), max(r["n"] for r in rows)
    parts = zones(dies, places, d["x"], d["y"])
    if good is None:
        say, means = _digits(list(dies.values())), {name: sum(dies[p] for p in at) / len(at) for name, at in parts.items() if at}
        head, named = _across(value, dies, parts, means, say)
        found = chart.Answer(head, [["part of the wafer", "dies", f"mean {value}"]] + [
            [name, f"{len(at):,}", say(means[name])] for name, at in parts.items() if at])
        found.more.append("Not tested: neighbouring dies resemble each other, so small gaps between the parts mean little." if named else
                          "No part stands out from the others by much, compared with how single dies scatter. A streak or a small spot can still be there.")
    else:
        fails = sum(r["n"] * r["v"] for r in rows)
        found = chart.Answer(f"{fails:,.0f} of {readings:,} {('die' if most == 1 else 'reading') + 's' * (readings != 1)} fail{'s' * (readings == 1)} ({_share(fails, readings)}).", [["part of the wafer", "dies", "fail"]] + [
            [name, f"{len(at):,}", _share(sum(dies[p] for p in at), len(at))] for name, at in parts.items() if at])
        found.more.append(f"Every {value} except {spec._text(good)} counts as a fail.")
        if most == 1:
            if uneven := _uneven(dies, parts):
                found.head = f"{found.head[:-1]}: {uneven}, more than chance makes."
            _together(d, {p for p, v in dies.items() if v}, list(dies), places, found)
    found.map = dies, places, good
    if most > 1:
        found.more.append(f'Up to {most:,} readings per die, averaged for each die, and no test for patterns. To see one wafer alone, keep it with "where".')
    return found


def _share(some: float, of: int) -> str:
    return f"{100 * some / of:.1f}%"


def _steps(places: list[int]) -> dict[int, int]:
    """Counts places in dies: they may be numbered in steps of 2, or be mm rounded to 7, 15 and 22."""
    places = sorted(set(places))
    gaps = [b - a for a, b in zip(places, places[1:])]
    at, out = 0, dict.fromkeys(places[:1], 0)
    for p, gap in zip(places[1:], gaps):
        at += max(1, round(gap / min(gaps)))
        out[p] = at
    return out


def zones(dies: dict, places: Iterable, x: str, y: str) -> dict[str, list]:
    """The dies of each part of a wafer that reaches over all these places."""
    xs, ys = [p[0] for p in places], [p[1] for p in places]
    cx, cy, rx, ry = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs) + 1) / 2, (max(ys) - min(ys) + 1) / 2
    far = {p: (((p[0] - cx) / rx) ** 2 + ((p[1] - cy) / ry) ** 2) ** 0.5 for p in dies}
    return {"center": [p for p in dies if far[p] <= INNER], "between": [p for p in dies if INNER < far[p] < OUTER], "edge": [p for p in dies if far[p] >= OUTER],
            f"low {x} half": [p for p in dies if p[0] < cx], f"high {x} half": [p for p in dies if p[0] > cx],
            f"low {y} half": [p for p in dies if p[1] < cy], f"high {y} half": [p for p in dies if p[1] > cy]}


def _where(name: str) -> str:
    return {"between": "between center and edge", "edge": "at the edge"}.get(name, f"in the {name}")


def _across(value: str, dies: dict, parts: dict, means: dict, say: Callable) -> tuple[str, bool]:
    """The first sentence, and whether it names a highest and a lowest part."""
    n = len(dies)
    mean = sum(dies.values()) / n
    head, spread = f"{value} is {say(mean)} on average over {n:,} die{'s' * (n > 1)}", (sum((v - mean) ** 2 for v in dies.values()) / n) ** 0.5
    low, high = min(means, key=means.__getitem__), max(means, key=means.__getitem__)
    if means[high] - means[low] <= spread * max(APART, CLEAR * (1 / len(parts[low]) + 1 / len(parts[high])) ** 0.5):
        return f"{head}.", False
    return f"{head}: highest {_where(high)} ({say(means[high])}), lowest {_where(low)} ({say(means[low])}).", True


def digits(values: list) -> int | None:
    """How many digits after the point tell these values apart: 100.05, not 100, where they scatter by 1. None: as chart.num writes them."""
    mean = sum(values) / len(values)
    wide = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
    return max(0, 2 - math.floor(math.log10(wide))) if 1e-4 < wide < 1e6 else None


def _digits(values: list) -> Callable:
    n = digits(values)
    return chart.num if n is None else lambda v: f"{v:,.{n}f}"


def _uneven(dies: dict, parts: dict) -> str:
    """The part whose dies fail more often than those elsewhere by more than chance does, in words."""
    n, fails, best, said = len(dies), round(sum(dies.values())), RARE, ""
    for name, at in parts.items():
        m, mine = len(at), round(sum(dies[p] for p in at))
        if min(m, n - m) >= 5 and mine * n > m * fails and (p := _draw(n, fails, m, mine)) < best:
            best, said = p, f"{_share(mine, m)} {_where(name)} against {_share(fails - mine, n - m)} elsewhere"
    return said


def _draw(n: int, fails: int, m: int, mine: int) -> float:
    """How often m of n dies, drawn blindly, hold at least this many of the fails."""
    ways = lambda a, b: math.lgamma(a + 1) - math.lgamma(b + 1) - math.lgamma(a - b + 1)
    return sum(math.exp(ways(fails, k) + ways(n - fails, m - k) - ways(n, m)) for k in range(max(mine, m - n + fails), min(m, fails) + 1))


def groups(fails: set) -> list[list]:
    """Fails that touch, corners included, the largest group first."""
    left, out = set(fails), []
    while left:
        group = [left.pop()]
        for x, y in group:
            near = left & {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
            left -= near
            group += near
        out.append(group)
    return sorted(out, key=lambda g: (-len(g), min(g)))


def _together(d: dict, fails: set, every: list, places: dict, found: chart.Answer) -> None:
    """Whether more fails touch than chance would do: a scratch, a ring and a patch all make one large group."""
    if len(fails) < 3:
        return
    if len(fails) > DENSE * len(every) or len(fails) > MOST:
        found.more.append("Not tested: whether the fails that touch each other make a pattern. " + (
            f"With over {DENSE:.0%} failing, large groups form by chance." if len(fails) > DENSE * len(every) else f"With over {MOST:,} fails it takes too long."))
        return
    group, r = groups(fails)[0], random.Random(1)
    chance = [len(groups(set(r.sample(every, len(fails))))[0]) for _ in range(SHUFFLES)]
    if len(group) > max(chance):
        xs, ys = [places[p][0] for p in group], [places[p][1] for p in group]
        found.head += f" {len(group):,} of the fails touch each other in one group, larger than chance makes."
        found.more.append(f"That group reaches from {d['x']} {min(xs)} to {max(xs)} and {d['y']} {min(ys)} to {max(ys)}. "
                          f"The same fails, shuffled over the wafer {SHUFFLES} times, made no group above {max(chance):,}.")
    else:
        found.more.append(f"The largest group of fails that touch has {len(group):,} dies, no more than chance makes: shuffled over the wafer {SHUFFLES} times, "
                          f"they made one as large {sum(n >= len(group) for n in chance)} times. A loose ring or line can still be there.")
