"""The small bars over the columns of a table (tablepage.py): how often each value is in the file, or each stretch of a number or a date."""
from __future__ import annotations

import math

from .erg.columns import Column

BARS, VALUES = 20, 32  # of a number or a date, and of words, one each
SAMPLE, STRETCHES = 100_000, 20  # rows that the quarters come from in a larger file, from so many places in it


def bars(ask, columns: dict[int, Column], rows: int) -> dict[int, dict | None]:
    """By the number of a column: {counts, values} for words, {counts, from, step, below, above} for the rest, and a date's `unit`, the seconds that its edges
    are whole in. None: too many words, or nothing to count. ask: duck.Kept.ask, where the table is t and its columns are c0, c1 and so on."""
    out: dict[int, dict | None] = dict.fromkeys(columns)
    of = {i: _value(c, i) for i, c in columns.items() if c.kind in ("number", "time") and c.different}
    if of:
        part = "" if rows <= SAMPLE else "WHERE " + " OR ".join(f"n BETWEEN {a} AND {a + SAMPLE // STRETCHES - 1}" for a in (rows * k // STRETCHES for k in range(STRETCHES)))
        [[row]] = ask("SELECT " + ", ".join(f"quantile_cont({v},[0.25,0.75]) q{i}" for i, v in of.items()) + f" FROM t {part}")
        near = {i: _near(v, row[f"q{i}"]) for i, v in of.items()}
        [[row]] = ask("SELECT " + ", ".join(f"[min({v}) {near[i]},max({v}) {near[i]}] e{i}, bool_and({v}%86400=0) d{i}" for i, v in of.items()) + " FROM t")
        edges = {i: _edges(columns[i], *row[f"e{i}"], bool(row[f"d{i}"])) for i in of if None not in row[f"e{i}"] and math.isfinite(row[f"e{i}"][1] - row[f"e{i}"][0])}
        for (i, e), got in zip(edges.items(), _each(ask, [_sql(columns[i], i, e) for i, e in edges.items()]), strict=True):
            n = e.pop("bars")
            e.pop("top")
            counts = {r["b"]: r["n"] for r in got}
            out[i] = {**e, "counts": [counts.get(b, 0) for b in range(1, n + 1)], "below": counts.get(0, 0), "above": counts.get(n + 1, 0)}
    words = {i: c.values for i, c in columns.items() if i not in of and c.values and len(c.values) <= VALUES}
    for (i, values), got in zip(words.items(), _each(ask, [f"SELECT c{i}::VARCHAR v, count(*) n FROM t WHERE c{i} IS NOT NULL GROUP BY 1" for i in words]), strict=True):
        counts = {r["v"]: r["n"] for r in got}
        out[i] = {"values": [v[:80] for v in values], "counts": [counts.get(v, 0) for v in values]}
    return out


def _each(ask, questions: list[str]) -> list[list[dict]]:
    return ask(";".join(questions)) if questions else []


def _value(c: Column, i: int) -> str:
    return f"epoch(c{i}::TIMESTAMP)" if c.kind == "time" else f"c{i}::DOUBLE"


def _near(v: str, quarters: list[float | None] | None) -> str:
    """Far readings would press all others into one bar, so what lies beyond three times the middle half's width goes into one of its own at each end."""
    q1, q3 = quarters or (None, None)
    if q1 is None or q3 is None or not q3 > q1 or not math.isfinite(3 * (q3 - q1)):
        return ""
    return f"FILTER ({v} BETWEEN {q1 - 3 * (q3 - q1)!r} AND {q3 + 3 * (q3 - q1)!r})"


def _edges(c: Column, a: float, b: float, days: bool) -> dict:
    """a, b: the ends of the near readings. days: its dates have no clock."""
    step, unit = (b - a) / BARS, 0
    if c.kind == "time":
        unit = next((u for u in (86400, 3600, 60) if step >= u or (u == 86400 and days)), 1)
    elif c.whole:
        unit = 1
    if not unit:  # its last bar holds its high end too
        return {"from": a, "step": step, "bars": BARS, "top": math.nextafter(b, math.inf)} if step > 0 and a + step > a else {"from": a, "step": 0, "bars": 1, "top": math.nextafter(b, math.inf)}
    a = math.floor(a / unit) * unit
    step = max(1, math.ceil((math.floor(b / unit) * unit + unit - a) / unit / BARS)) * unit
    n = int((b - a) // step) + 1
    return {"from": a, "step": step, "bars": n, "top": max(a + n * step, math.nextafter(b, math.inf)), **({"unit": unit} if c.kind == "time" else {"whole": True})}


def _sql(c: Column, i: int, e: dict) -> str:
    bar = f"1+floor((v-({e['from']!r}))/{e['step']!r})" if e["step"] else "1"
    return f"SELECT (CASE WHEN v<{e['from']!r} THEN 0 WHEN v>={e['top']!r} THEN {e['bars'] + 1} ELSE least({e['bars']},{bar}) END)::UTINYINT b, count(*) n FROM (SELECT {_value(c, i)} v FROM t) WHERE v IS NOT NULL GROUP BY 1"
