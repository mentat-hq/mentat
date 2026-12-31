"""Wild readings, far from the rest of their group. Two or three of them hide a clear difference between tools.

One may be real, so none is ever left out: it counts as CLIP spreads from the median of its group and no more, as in the search (search.py), and the answer says how many there are and where. bench/erg/compare_check.py counts false alarms and misses.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from . import duck
from .missing import LEAST, SKEW
from .search import CLIP, FAR

SORTED, STEPS, SAMPLE = 1_000_000, 256, 250_000


def wild(source: str, ask: Callable) -> tuple[str, dict[str, int], list[str]]:
    """For rows with a group g and a reading y: `source` with the wild readings held in, how many each group has, and the groups with a reading
    that looks wild but too few to tell. The source comes back as it was if there are none."""
    def seen(of: str) -> dict[str, dict]:
        read = f"(SELECT g, {of} y FROM {source} WHERE y IS NOT NULL AND g <> '(empty)')"  # mad(y) beside the quantiles would hold all readings twice
        return {r["g"]: r for r in ask([f"CREATE TEMP TABLE mid AS SELECT g, count(*) n, min(y)::DOUBLE least, quantile_cont(y, [0.1, 0.2, 0.5, 0.8, 0.9]) q FROM {read} GROUP BY g HAVING count(*) >= 5;",
                                        f"""SELECT g, any_value(n) n, any_value(least) least, any_value(q) q, greatest(1.4826 * median(abs(y - q[3])), (any_value(q)[4] - any_value(q)[2]) / 1.68) s
          FROM {read} JOIN mid USING (g) GROUP BY g ORDER BY g;"""])[0]}
    rows, logs = seen("y::DOUBLE"), {}
    if rows and min(r["least"] for r in rows.values()) > 0 and sum(r["n"] * (r["q"][4] - r["q"][2]) for r in rows.values()) > SKEW * sum(r["n"] * (r["q"][2] - r["q"][0]) for r in rows.values()):
        logs = seen("ln(y::DOUBLE)")  # a long tail upwards is usual there
    rows = {g: r for g, r in rows.items() if r["s"] > 0}  # where most are equal, nothing says how far is far
    if not rows:
        return source, {}, []

    def known(by: int, some: dict[str, dict]) -> str:
        ends = {g: (r["q"][2] - by * r["s"], r["q"][2] + by * r["s"]) for g, r in some.items()}
        ends |= {g: (a, max(b, math.exp(min(logs[g]["q"][2] + by * logs[g]["s"], 700)))) for g, (a, b) in ends.items() if logs}
        return ", ".join(f"({duck.text(g)}, {a!r}::DOUBLE, {b!r}::DOUBLE)" for g, (a, b) in ends.items())
    far = {r["g"]: r["n"] for r in ask(f"SELECT g, count(*) n FROM {source} JOIN (VALUES {known(FAR, rows)}) far(g, a, b) USING (g) WHERE y < a OR y > b GROUP BY g ORDER BY n DESC, g")[0]}
    enough = {g: r for g, r in rows.items() if r["n"] >= LEAST}
    few, far = sorted(g for g in far if g not in enough), {g: n for g, n in far.items() if g in enough}
    if not far:
        return source, {}, few
    held = "CASE WHEN y < a THEN a WHEN y > b THEN b ELSE y END"  # least() and greatest() would make a reading of an empty cell
    return f"(SELECT x, {held} AS y, g, h, i FROM {source} LEFT JOIN (VALUES {known(CLIP, enough)}) held(g, a, b) USING (g))", far, few


def most(far: dict[str, int], sizes: dict[str, int]) -> str:
    """The group that has more of the wild readings than chance would give it, "" if none."""
    n, every = sum(far.values()), sum(sizes.values())
    g = max(far, key=lambda g: far[g] / sizes[g])
    share = sizes[g] / every
    chance = math.fsum(math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(share) + (n - k) * math.log1p(-share)) for k in range(far[g], n + 1)) if share < 1 else 1
    return g if chance * len(sizes) < 0.05 else ""


def ranks(source: str, ask: Callable) -> str:
    """`source` with each reading's place in the order of all of them, where a wild one is only the next. In a large file the place
    is one of about STEPS, told from some of the rows: sorting all of them takes gigabytes."""
    rows = ask(f"SELECT count(y) n FROM {source}")[0][0]["n"]  # those that a filter leaves, not all of the file
    if rows <= SORTED:
        return f"(SELECT x, CASE WHEN y IS NOT NULL THEN rank() OVER (ORDER BY y) + (count(*) OVER (PARTITION BY y) - 1) / 2 END::DOUBLE AS y, g, h, i FROM {source})"
    ends = ask(f"SELECT quantile_disc(y::DOUBLE, [{', '.join(str(i / STEPS) for i in range(1, STEPS))}]) e FROM {source} WHERE y IS NOT NULL AND hash(i) % {max(1, rows // SAMPLE)} = 0")[0][0]["e"] or []
    first = {end: i for i, end in reversed(list(enumerate(ends, 1)))}  # many equal readings take several steps, and stand in their middle
    steps = sorted(first.items())
    places = [0, *(i for _, i in steps), STEPS]

    def place(low: int, high: int) -> str:
        if low == high:
            return repr((places[low] + places[low + 1]) / 2)
        middle = (low + high) // 2
        return f"CASE WHEN y < {steps[middle][0]!r} THEN {place(low, middle)} ELSE {place(middle + 1, high)} END"
    return f"(SELECT x, CASE WHEN y IS NOT NULL THEN {place(0, len(steps))} END::DOUBLE AS y, g, h, i FROM {source})"
