"""Placeholders: numbers such as -999 that programs write where there is no value. They count as empty, and a note says so."""
from __future__ import annotations

import math
import struct
from collections.abc import Callable, Iterable

from . import columns, duck

SAMPLE = 100_000  # rows, to see where the other values lie
LEAST = 20  # readings: of fewer nobody can tell which one is far from the rest
SKEW = 1.5  # times as wide above the median as below: then the readings are looked at as logarithms, if all are above 0
AT_ONCE = 50  # columns in one question
NEAR = 0.1  # of a code: other readings this close to it make it one of them, unless the code comes more often
CODES = sorted({s * v for v in (999.9, 999.99, 9999.9, 9999.99, *(10 ** n - 1 for n in range(3, 8))) for s in (1, -1)} | {-99})  # what programs write for "no value"
_NUMBERS = {"no", "nr", "num", "number", "code", "key", "sn"}  # behind another word: lot_number_old, not num_defects


def named(name: str) -> bool:
    """Whether a column's name says it holds names or dates, not readings: wafer, lot_id, run_no, but not wafer_thickness or run_temp."""
    words = columns.words(name)
    if len(words) > 1 and len(words[-1]) == 1:  # wafer_a
        words = words[:-1]
    if not words:
        return False
    last = words[-1]
    return last in columns.NAMING or "id" in words or bool(_NUMBERS & set(words[1:])) or bool(columns.JOINED.search(name)) or columns.calendar(last if len(words) == 1 else f"x_{last}") is not None


def possible(low: str, high: str) -> list[float]:
    """Which placeholders lie between a column's lowest and highest value."""
    return [code for code in CODES if float(low) <= code <= float(high) or any(math.isclose(float(v), code, rel_tol=1e-6) for v in (low, high))]


def _is(column: str, codes: Iterable[float]) -> str:
    """Exactly the code, also as a FLOAT keeps it: 999.9 is 999.9000244140625 there. 9999998.7 is no 9999999."""
    each = dict.fromkeys(x for c in codes for x in (float(c), struct.unpack("f", struct.pack("f", c))[0]))
    return f"({column})::DOUBLE IN ({', '.join(f'{x!r}::DOUBLE' for x in each)})"


def placeholders(ends: dict[str, tuple[str, str]], source: str, ask: Callable) -> dict[str, tuple[str, str]]:
    """For number columns with their lowest and highest value: the SQL test for a placeholder, and the note about it. Only a code that comes back and lies
    farther from the other values than those lie from each other: 9999 can be a real reading."""
    def counted(tests: dict[str, list[str]]) -> dict[str, list[int]]:
        got = {}
        for part in columns.parts(f"[{', '.join(f'count(*) FILTER ({t})' for t in ts)}] AS {duck.name(c)}" for c, ts in tests.items()):
            got |= ask(f"SELECT {part} FROM {source}")[0][0]
        return got
    codes = {c: found for c, (low, high) in ends.items() if (found := possible(low, high))}
    many = counted({c: [_is(duck.name(c), found)] for c, found in codes.items()})
    codes = {c: found for c, found in codes.items() if many[c][0] > 1}
    each = counted({c: [_is(duck.name(c), [v]) for v in found] for c, found in codes.items()})
    hits = {c: some for c, found in codes.items() if (some := sorted(((v, n) for v, n in zip(found, each[c]) if n > 1), key=lambda r: (-r[1], r[0])))}
    far, names = {}, list(hits)
    for start in range(0, len(names), AT_ONCE):
        some = names[start:start + AT_ONCE]
        cols = [duck.name(c) for c in some]
        told = ", ".join(f"{{n: count({c}) FILTER ({no}), many: count(DISTINCT {c}) FILTER ({no}), q: quantile_cont({c}::DOUBLE, [0.02, 0.5, 0.98]) FILTER ({no})}} c{i}"
                         for i, c in enumerate(cols) for no in (f"NOT {_is(c, CODES)}",))
        rests = ask(f"SELECT {told} FROM (SELECT {', '.join(cols)} FROM {source} USING SAMPLE {SAMPLE} ROWS (reservoir, 1))")[0][0].values()  # under so many, all
        for c, rest in zip(some, rests):
            if rest["n"] >= LEAST and rest["many"] >= LEAST // 2 and (seen := [r for r in hits[c] if _far(r[0], *rest["q"])]):
                far[c] = seen, rest["q"]
    # where other readings lie even farther out, a price of 999 is as real as they are: then only a code below 0 among readings above it counts, if it stands out
    around = counted({c: [f"NOT {_is(duck.name(c), CODES)} AND {duck.name(c)}::DOUBLE {test}" for v, _ in seen for test in (f"{'<' if v < mid else '>'} {v!r}", f"BETWEEN {v - abs(v) * NEAR!r} AND {v + abs(v) * NEAR!r}")]
                      for c, (seen, (_, mid, _)) in far.items()})
    found = {}
    for c, (seen, (low, _, _)) in far.items():
        beyond, near = around[c][::2], around[c][1::2]
        seen = [(v, n) for (v, n), out, by in zip(seen, beyond, near) if not out or v < 0 <= low and n > by]
        if seen:
            said = " or ".join(f"{v:.10g}" for v, _ in seen)
            found[c] = _is("{}", [v for v, _ in seen]), f"{c}: {sum(n for _, n in seen):,} of its values are {said}, far from all others, which mostly stands for a missing value"
    return found


def _far(v: float, low: float, mid: float, high: float) -> bool:
    if v > 0 and low > 0 and high - mid > SKEW * (mid - low):
        v, low, high = math.log(v), math.log(low), math.log(high)
    return v > high + (high - low) or v < low - (high - low)
