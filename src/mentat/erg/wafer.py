"""Where on a wafer dies fail, or how a measurement lies across it. The numbers per die, and the sentences about them.

A wafer is taken as round: it reaches from the first to the last die both ways, whatever the shape of its dies.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable

from . import chart, data, duck, spec

INNER, OUTER = 0.4, 0.85  # of the radius: what counts as the center, and from where on it's the edge
SHUFFLES = 99
CLEAR = 3.5  # standard deviations: seven parts are looked at
MOST = 5_000  # fails to shuffle; with more it takes seconds


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    value, x, y = d["value"], duck.name(d["x"]), duck.name(d["y"])
    good = spec.passing(d, table.columns)
    what = f"avg(CASE WHEN {spec.rows([[value, '!=', good]], table.columns)} THEN 1 ELSE 0 END)" if good is not None else f"avg({duck.name(value)})"
    rows = ask(f"""SELECT {x}::BIGINT x, {y}::BIGINT y, count(*) n, ({what})::DOUBLE v FROM {table.rows_sql}
      WHERE {spec.rows(d.get('where'), table.columns)} AND {x} IS NOT NULL AND {y} IS NOT NULL AND {duck.name(value)} IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""")[0]
    if not rows:
        return chart.Answer(f"No row has a die's place and {value}" + (" under these filters." if d.get("where") else "."))
    dies = {(r["x"], r["y"]): r["v"] for r in rows}
    readings, most = sum(r["n"] for r in rows), max(r["n"] for r in rows)
    parts = zones(dies)
    if good is None:
        say, means = _digits(list(dies.values())), {name: sum(dies[p] for p in at) / len(at) for name, at in parts.items() if at}
        found = chart.Answer(_across(value, dies, means, say), [["part of the wafer", "dies", f"mean {value}"]] + [
            [name, f"{len(at):,}", say(means[name])] for name, at in parts.items() if at])
        found.more.append("Not tested: neighbouring dies resemble each other, so small gaps between the parts mean little.")
    else:
        fails = sum(r["n"] * r["v"] for r in rows)
        found = chart.Answer(f"{fails:,.0f} of {readings:,} {'dies' if most == 1 else 'readings'} fail ({_share(fails, readings)}).", [["part of the wafer", "dies", "fail"]] + [
            [name, f"{len(at):,}", _share(sum(dies[p] for p in at), len(at))] for name, at in parts.items() if at])
        found.more.append(f"Every {value} except {spec._text(good)} counts as a fail.")
        if most == 1:
            if uneven := _uneven(dies, parts):
                found.head = f"{found.head[:-1]}: {uneven}, more than chance makes."
            _together(d, {p for p, v in dies.items() if v}, list(dies), found)
    if most > 1:
        found.more.append(f'Up to {most:,} readings per die, averaged for each die. To see one wafer alone, keep it with "where".')
    return found


def _share(some: float, of: int) -> str:
    return f"{100 * some / of:.1f}%"


def zones(dies: dict) -> dict[str, list]:
    """The dies of each part of the wafer."""
    xs, ys = [p[0] for p in dies], [p[1] for p in dies]
    cx, cy, rx, ry = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs) + 1) / 2, (max(ys) - min(ys) + 1) / 2
    far = {p: (((p[0] - cx) / rx) ** 2 + ((p[1] - cy) / ry) ** 2) ** 0.5 for p in dies}
    return {"center": [p for p in dies if far[p] <= INNER], "between": [p for p in dies if INNER < far[p] < OUTER], "edge": [p for p in dies if far[p] >= OUTER],
            "low x half": [p for p in dies if p[0] < cx], "high x half": [p for p in dies if p[0] > cx],
            "low y half": [p for p in dies if p[1] < cy], "high y half": [p for p in dies if p[1] > cy]}


def _where(name: str) -> str:
    return {"between": "between center and edge", "edge": "at the edge"}.get(name, f"in the {name}")


def _across(value: str, dies: dict, means: dict, say: Callable) -> str:
    head = f"{value} is {say(sum(dies.values()) / len(dies))} on average over {len(dies):,} dies"
    low, high = min(means, key=means.__getitem__), max(means, key=means.__getitem__)
    return f"{head}." if say(means[low]) == say(means[high]) else f"{head}: highest {_where(high)} ({say(means[high])}), lowest {_where(low)} ({say(means[low])})."


def _digits(values: list) -> Callable:
    """Writes means of these values with the digits that tell them apart: 100.05, not 100, where they scatter by 1."""
    mean = sum(values) / len(values)
    wide = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
    if not wide or not 1e-4 < wide < 1e6:
        return chart.num
    return lambda v: f"{v:,.{max(0, 2 - math.floor(math.log10(wide)))}f}"


def _uneven(dies: dict, parts: dict) -> str:
    """The part whose dies fail more often than those elsewhere by more than chance does, in words."""
    n, fails, best, said = len(dies), sum(dies.values()), CLEAR, ""
    for name, at in parts.items():
        m, mine = len(at), sum(dies[p] for p in at)
        spread = (m * fails * (n - fails) * (n - m) / (n * n * max(n - 1, 1))) ** 0.5  # of a draw without putting back
        if min(m, n - m) >= 5 and spread and (mine - m * fails / n) / spread > best:
            best, said = (mine - m * fails / n) / spread, f"{_share(mine, m)} {_where(name)} against {_share(fails - mine, n - m)} elsewhere"
    return said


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


def _together(d: dict, fails: set, every: list, found: chart.Answer) -> None:
    """Whether more fails touch than chance would do: a scratch, a ring and a patch all make one large group."""
    if len(fails) < 3 or 2 * len(fails) > len(every) or len(fails) > MOST:
        return
    group, r = groups(fails)[0], random.Random(1)
    chance = sorted(len(groups(set(r.sample(every, len(fails))))[0]) for _ in range(SHUFFLES))
    as_large = sum(n >= len(group) for n in chance)
    xs, ys = [p[0] for p in group], [p[1] for p in group]
    at = f"from {d['x']} {min(xs)} to {max(xs)} and {d['y']} {min(ys)} to {max(ys)}"
    if as_large < 0.05 * (SHUFFLES + 1) - 1:
        found.head += f" {len(group):,} of the fails touch each other in one group, larger than chance makes."
        found.more.append(f"That group reaches {at}. The same fails, shuffled over the wafer {SHUFFLES} times, made no group above {chance[-1]:,}." if not as_large else
                          f"That group reaches {at}. The same fails, shuffled over the wafer {SHUFFLES} times, made one as large {as_large} times.")
    else:
        found.more.append(f"The largest group of fails that touch has {len(group):,} dies, no more than chance makes: shuffled over the wafer {SHUFFLES} times, they made one as large {as_large} times. "
                          "A loose ring or line can still be there.")
