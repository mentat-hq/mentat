"""Placeholders: numbers such as -999 that programs write where there is no value. They count as empty, and a note says so."""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable

from . import duck

SAMPLE = 100_000  # rows, to see where the other values lie
SAMPLE = 100_000  # rows, to see where the other values lie
LEAST = 20  # readings: of fewer nobody can tell which one is far from the rest
SKEW = 1.5  # times as wide above the median as below: then the readings are looked at as logarithms, if all are above 0
AT_ONCE = 50  # columns in one question
CODES = sorted({s * v for v in (999.9, 999.99, 9999.9, 9999.99, *(10 ** n - 1 for n in range(3, 8))) for s in (1, -1)} | {-99})  # what programs write for "no value"; a FLOAT holds each


def coded(low: str, high: str) -> list[float]:
    """Which placeholders the lowest and the highest value of a column could be."""
    return [code for code in CODES if any(math.isclose(float(v), code, rel_tol=1e-7) for v in (low, high))]


def _is(column: str, codes: Iterable[float]) -> str:
    return f"({column})::FLOAT IN ({', '.join(f'{c!r}::FLOAT' for c in codes)})"


def placeholders(ends: dict[str, list[float]], source: str, ask: Callable) -> dict[str, tuple[str, str]]:
    """For number columns with what coded() says of them: the SQL test for a placeholder, and the note about it. Only a code that comes back and lies farther from
    the other values than those lie from each other: 9999 can be a real reading."""
    found, names = {}, list(ends)
    for start in range(0, len(names), AT_ONCE):
        some = names[start:start + AT_ONCE]
        cols = [duck.name(c) for c in some]
        told = ", ".join(f"""{{n: count({c}) FILTER (NOT {_is(c, CODES)}), many: count(DISTINCT {c}) FILTER (NOT {_is(c, CODES)}), q: quantile_cont({c}::DOUBLE, [0.02, 0.5, 0.98]) FILTER (NOT {_is(c, CODES)}),
          codes: list(DISTINCT {c}::FLOAT::VARCHAR) FILTER ({_is(c, CODES)})}} c{i}""" for i, c in enumerate(cols))
        rests = list(ask(f"SELECT {told} FROM (SELECT {', '.join(cols)} FROM {source} USING SAMPLE {SAMPLE} ROWS (reservoir, 1))")[0][0].values())  # under so many, all
        maybe = [sorted({*ends[c], *map(float, rest["codes"] or [])}) for c, rest in zip(some, rests)]
        each = [", ".join(f"count(*) FILTER ({_is(c, [v])})" for v in vs) for c, vs in zip(cols, maybe)]
        counts = ask(f"SELECT {', '.join(f'[{n}] c{i}' for i, n in enumerate(each))} FROM {source}")[0][0].values()
        for c, rest, vs, many in zip(some, rests, maybe, counts):
            codes = sorted(({"v": v, "n": n} for v, n in zip(vs, many) if n > 1), key=lambda r: (-r["n"], r["v"]))
            if rest["n"] >= LEAST and rest["many"] >= LEAST // 2 and (seen := [r for r in codes if _far(r["v"], *rest["q"])]):
                said, n = " or ".join(f"{r['v']:.10g}" for r in seen), sum(r["n"] for r in seen)
                found[c] = _is("{}", [r["v"] for r in seen]), f"{c}: {n:,} of its values are {said}, far from all others, which mostly stands for a missing value"
    return found


def _far(v: float, low: float, mid: float, high: float) -> bool:
    if v > 0 and low > 0 and high - mid > SKEW * (mid - low):
        v, low, high = math.log(v), math.log(low), math.log(high)
    return v > high + (high - low) or v < low - (high - low)
