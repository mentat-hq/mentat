"""A heatmap: two columns against each other, a colored cell for each pair, such as a confusion matrix. It describes and tests nothing, but what chance alone would
do stays without a color, since a table of 96 cells has a few that lie far off by luck. Of skewed readings and few a cell, one in some tables gets a color all the same."""
from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date
from statistics import NormalDist

from . import chart, columns, data, duck, spec
from .columns import MANY, Column

WIDE = 12  # columns that a table in the text has
AROUND = ("mean", "median")  # these are colored around the one of all readings, the others from low to high
SPREAD = 1.2533  # how much more a median of few readings scatters than their mean


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    """`rows`: the cells as {x, g, n, v, t}, t from -1 to 1 for the color. `heat["sides"]`: the same for each row ("x" is None), each column ("g" is None) and all of it."""
    x, g, y = d["x"], d["group"], d.get("y")
    stat, per = d.get("stat") or ("mean" if y else "count"), _step(d, table, ask) if table.columns[x].kind == "time" else ""
    counts = stat == "count"
    value = "count(*)" if counts else f"{'avg' if stat == 'mean' else stat}(y)"
    source = f"(SELECT {_named(x, table.columns[x], per)} x, {_named(g, table.columns[g])} g, {duck.name(y) + '::DOUBLE' if y and not counts else 'NULL'} y FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)})"
    got = ask(f"""SELECT x, g, count(*) n, ({value})::DOUBLE v, {'0' if counts else 'var_samp(y)'} s FROM {source} WHERE x IS NOT NULL{'' if counts else ' AND y IS NOT NULL'}
      GROUP BY GROUPING SETS ((x, g), (x), (g), ()) ORDER BY ALL""")[0]
    cells, sides = [r for r in got if r["x"] is not None and r["g"] is not None], [r for r in got if r["x"] is None or r["g"] is None]
    if not cells:
        return chart.Answer("No row is left to show.")
    held = d.get("held") or {}
    across, down = (_order(about, [*(held.get(k) or []), *(r[f] for r in cells)]) for about, k, f in ((table.columns[x], "across", "x"), (table.columns[g], "down", "g")))
    square = _square(across, down, table.columns[x], table.columns[g])
    if square:
        across = down = _order(table.columns[g], [*down, *across])
    for name, its in ((x, across), (g, down)):
        if len(its) > MANY * 1.2:  # a count of many values is a guess
            raise duck.DataError(f'{name} has {len(its):,} different values, at most {MANY} fit. Keep some of them with "where".')
    scale = _colored(stat, cells, sides, held.get("scale"), max(len(across) * len(down), *(table.columns[c].different for c in (x, g) if c != x or not per)) * held.get("times", 1), (len(across) + len(down)) * held.get("times", 1))
    return _said(d, stat, per, cells, sides, across, down, square, scale, table.columns[x])


def _named(name: str, c: Column, per: str = "") -> str:
    """A column's values as names on one line, an empty one "(empty)". Times stay a time, for they have an order."""
    col = duck.name(name)
    if c.kind == "time":
        return f"CAST({f'date_trunc({duck.text(per)}, {col})' if per else col} AS VARCHAR)"
    if c.kind == "number" and c.whole:
        col = f"CAST({col} AS HUGEINT)"  # 1.0 in one file is 1 in the other column
    return f"left(regexp_replace(coalesce(nullif(CAST({col} AS VARCHAR), ''), '(empty)'), '\\s+', ' ', 'g'), 60)"


def _step(d: dict, table: data.Table, ask: Callable) -> str:
    """The step of a time that is no more than MANY columns wide: the one asked for, or the first that fits."""
    if "step" in (held := d.get("held") or {}):  # the axis is the whole chart's, so its step is too
        return held["step"]
    c, own = table.columns[d["x"]], duck.name(d["x"])
    steps = [d["per"]] if d.get("per") else ["", *spec.WORDS["per"][(*spec.WORDS["per"], "quarter").index(c.per) + 1 if c.per else 0:]]
    used = f" AND {duck.name(d['y'])} IS NOT NULL" if d.get("y") and d.get("stat") != "count" else ""
    n = ask(f"""SELECT {', '.join(f"count(DISTINCT {f'date_trunc({duck.text(s)}, {own})' if s else own}) {duck.name(s or 'own')}" for s in steps)}
      FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)}{used}""")[0][0]
    if fits := next((s for s in steps if n[s or "own"] <= MANY), None) if steps else "":
        return fits
    if fits is None:
        raise duck.DataError(f'{d["x"]} has {n[steps[-1] or "own"]:,} {steps[-1] or "different time"}s, at most {MANY} fit. ' + ('Take a wider "per", or keep' if d.get("per") not in (None, "month") else "Keep") + ' fewer of them with "where".')
    return ""


def _order(c: Column, values: list[str]) -> list[str]:
    values, last = list(dict.fromkeys(v for v in values if v != "(empty)")), ["(empty)"] * ("(empty)" in values)
    return (sorted(values) if c.kind == "time" else columns.order(c, values)) + last


def _square(across: list[str], down: list[str], x: Column, g: Column) -> bool:
    """Whether both hold the same kind of value, as predicted and actual do: all of one are among the other's. Of numbers, which often only look alike, at least half have to be there."""
    (few, many), words = sorted(({*across} - {"(empty)"}, {*down} - {"(empty)"}), key=len), "category"
    return x.kind == g.kind != "time" and len(few) > 1 and few <= many and (x.kind == words or 2 * len(few) >= len(many))


def _colored(stat: str, cells: list[dict], sides: list[dict], held: dict | None, count: int, lines: int) -> dict:
    """Gives each cell its `t`, and returns what the colors mean: `two` around `mid`, or one from low to high."""
    row = {r["g"]: r["n"] for r in sides if r["x"] is None}
    for r in sides:
        r["t"] = None
    if stat in AROUND:
        whole = next(r for r in sides if r["x"] is None and r["g"] is None)
        known, left = sum((r["n"] - 1) * (r["s"] or 0) for r in cells), whole["n"] - len(cells)
        steady = lambda v: float(f"{v:.12g}")  # DuckDB adds up in several threads, so the last digits change from call to call
        scale = held or {"mid": steady(whole["v"]), "sd": steady((whole["s"] or 0) ** 0.5), "by": steady((known / left) ** 0.5) if left >= len(cells) else 0}  # with fewer than two readings a cell nothing says what chance does
        far = lambda n: NormalDist().inv_cdf(1 - 0.025 / max(1, n)) * scale["by"] * (SPREAD if stat == "median" else 1)
        for some, limit in ((cells, far(count)), ([r for r in sides if r is not whole], far(lines))):
            for r in some:
                off = r["v"] - scale["mid"]
                r["t"] = max(-1.0, min(1.0, off / scale["sd"])) if scale["sd"] and abs(off) > limit / r["n"] ** 0.5 else 0.0
        return {"two": True, **scale}
    for r in cells:
        r["c"] = r["n"] / row[r["g"]] if stat == "count" else r["v"]
    values = [r["c"] for r in cells]
    low, high = min(values), max(values)
    scale = held or ({"two": True, "low": -max(-low, high), "high": max(-low, high)} if low < 0 and stat != "count" else {"two": False, "low": low if stat in ("min", "max") else 0, "high": high})
    for r in cells:
        r["t"] = max(-1.0, min(1.0, r["c"] / scale["high"] if scale["two"] else (r["c"] - scale["low"]) / ((scale["high"] - scale["low"]) or 1)))
    return scale


def label(at: str, per: str) -> str:
    """A time as the text says it."""
    return at.removesuffix(" 00:00:00")[:7 if per == "month" else None]


def _days(times: list[str], per: str) -> list[str]:
    """Times as a picture says them: Aug 3, with the year where it isn't the last one's."""
    def one(at: str) -> str:
        try:
            day = date.fromisoformat(at[:10])
        except ValueError:  # Python's own dates end with the year 9999
            return at[:16]
        clock = at[11:] if at[11:] != "00:00:00" else ""
        return f"{day:%b}" + f" {day.day}" * (per != "month") + f" {day.year}" * (at[:4] != times[-1][:4]) + f" {clock.removesuffix(':00')}".rstrip()
    return list(map(one, times))


def _said(d: dict, stat: str, per: str, cells: list[dict], sides: list[dict], across: list[str], down: list[str], square: bool, scale: dict, x: Column) -> chart.Answer:
    """`what` is what the numbers are, and `heat` what its picture needs beside the cells."""
    counts, whole, short = stat == "count", next(r for r in sides if r["x"] is None and r["g"] is None), (lambda v: label(v, per)) if x.kind == "time" else str
    heads = _days(across, per) if x.kind == "time" else across
    what, by = "rows" if counts else f"{stat} {d['y']}", f"by {per or d['x']} and {d['group']}"
    ns = [r["n"] for r in cells]
    each = "" if counts else f", {min(ns):,} {f'to {max(ns):,} ' if max(ns) > min(ns) else ''}in each cell"
    top, low = max(cells, key=lambda r: r["v"]), min(cells, key=lambda r: r["v"])
    place = lambda r, short=short: f"{chart.num(r['v']) if not counts else format(r['n'], ',')} ({r['g']}, {short(r['x'])}{'' if counts or max(ns) == min(ns) else ', n = ' + format(r['n'], ',')})"
    ends = f"highest {place(top)}, lowest {place(low)}" if len(cells) > 1 else place(top)
    seen = dict(zip(across, heads)).__getitem__  # the page says a day as its axis does
    about = f"{whole['n']:,} {'rows' if counts else 'readings'}{each}. " + (f"Highest {place(top, seen)}, lowest {place(low, seen)}." if len(cells) > 1 else "")
    if counts and square:
        same = f"{100 * sum(r['n'] for r in cells if r['x'] == r['g']) / whole['n']:.0f}%"
        ends, about = f"{same} of {whole['n']:,} have the same value in both", f"{whole['n']:,} rows, {same} have the same value in both."
    title = f"{what[0].upper()}{what[1:]} {by}"
    found = chart.Answer(f"{title}: {ends}.", rows=cells, what=what, said=[about])
    found.heat = {"sides": sides, "title": title, "what": what, "x": d["x"], "group": d["group"], "stat": stat, "across": across, "down": down, "heads": heads, "per": per, "scale": scale, "digits": (digits := _digits(stat, scale)), "key": _key(stat, scale, digits)}
    say = (lambda r: f"{r['n']:,}") if counts else lambda r: chart.num(r["v"])
    if len(across) <= WIDE:
        by_place, rim = {(r["g"], r["x"]): r for r in cells}, {(r["g"], r["x"]): r for r in sides}
        cut = 30 if len({short(a)[:30] for a in across}) == len(across) else None
        found.table = [[f"{d['group']}, by {per or d['x']}", *(short(a)[:cut] for a in across), "All"]]
        found.table += [[g, *(say(by_place[g, a]) if (g, a) in by_place else "" for a in across), say(rim[g, None]) if (g, None) in rim else ""] for g in down]
        found.table.append(["All", *(say(rim[None, a]) if (None, a) in rim else "" for a in across), say(whole)])
    else:
        found.table = [[d["group"], per or d["x"], what, *([] if counts else ["readings"])], *([r["g"], short(r["x"]), say(r), *([] if counts else [f"{r['n']:,}"])] for r in sorted(cells, key=lambda r: -r["v"]))]
    found.more = [f"{whole['n']:,} {'rows' if counts else 'readings'}{each}." + (f" {gone:,} of {len(across) * len(down):,} pairs have none." if (gone := len(across) * len(down) - len(cells)) else ""),
                  "This describes the file and is no test." + (' "compare" tests whether groups differ.' if stat in AROUND else "")]
    return found


def _digits(stat: str, scale: dict) -> int:
    """As many for every cell, so that a tenth of what the colors span can be seen."""
    span = scale["sd"] if stat in AROUND else scale["high"] - scale["low"]
    return max(0, min(6, 1 - math.floor(math.log10(span)))) if span > 0 and stat != "count" else 0


def _key(stat: str, scale: dict, digits: int) -> dict:
    """What the ends of the colors say."""
    num = lambda v: f"{v:,.{digits}f}".replace("-", "\u2212")
    if stat in AROUND:
        mid = scale["mid"]
        return {"two": True, "low": f"{num(mid - scale['sd'])} or less", "high": f"{num(mid + scale['sd'])} or more", "plain": f"near {num(mid)}, could be chance" if scale["by"] else ""}
    if stat == "count":
        return {"two": False, "low": "0%", "high": f"{100 * scale['high']:.0f}% of the row's count", "plain": ""}
    return {"two": scale["two"], "low": num(scale["low"]), "high": num(scale["high"]), "plain": ""}


def plot(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict:
    """The cells by their place: [column, row, n, value, color]. `side`: one for each row, `foot`: for each column, of means and medians only."""
    p, sides = {k: v for k, v in found.heat.items() if k != "sides"}, found.heat["sides"]
    at, to = ({v: i for i, v in enumerate(p[k])} for k in ("across", "down"))
    short = lambda r: [r["n"], None if p["stat"] == "count" else float(f"{r['v']:.12g}"), None if r["t"] is None else round(r["t"], 3)]
    return p | {"cells": [[at[r["x"]], to[r["g"]], *short(r)] for r in found.rows], "side": [[to[r["g"]], *short(r)] for r in sides if r["x"] is None and r["g"] is not None],
                "foot": [[at[r["x"]], *short(r)] for r in sides if r["g"] is None and r["x"] is not None] if p["stat"] in AROUND else []}


def alike(maps: list[dict]) -> None:
    """Heatmaps side by side whose colors go from low to high get one scale. Those around a middle have it from the start."""
    if "mid" in maps[0]["scale"]:
        return
    was = [m["scale"] for m in maps]
    low, high = min(s["low"] for s in was), max(s["high"] for s in was)
    now = {"two": low < 0, "low": min(low, -high) if low < 0 else low, "high": max(high, -low)}
    digits = _digits(maps[0]["stat"], now)
    for m, s in zip(maps, was):
        for cell in m["cells"]:
            v = cell[4] * s["high"] if s["two"] else s["low"] + cell[4] * (s["high"] - s["low"])
            cell[4] = round(v / now["high"] if now["two"] else (v - now["low"]) / ((now["high"] - now["low"]) or 1), 3)
        m |= {"scale": now, "digits": digits, "key": _key(m["stat"], now, digits)}
