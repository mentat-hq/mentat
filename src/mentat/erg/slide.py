"""Does a measurement fall or rise as time goes on, on all tools? The search leaves that out on purpose, since it holds each batch against the ones around it.

What the search did find is taken off first. Batches that only wander look like a slide often enough, and so does a jump. So the
course is cut into BLOCKS stretches: flat up to some day and then steadily off has to fit them all, and clearly better than a jump
does. tests/test_erg_slide.py and bench/erg/slide_check.py check it. Wandering that happens to go one way still passes at times.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from . import duck, search
from .layout import Layout

LEAST = 200  # batches, with fewer a slide can't be told from wandering
MOST = 2000  # from more one is drawn out of every k
BLOCKS = 20
SIZE = 1.5  # spreads from the start of the slide to the end, at least
REST = 2.0  # what the stretches may lie off the course, against 1 by chance alone
JUMP = 0.2  # how much worse a jump has to fit
SURE = 3  # standard errors for "this tool falls too"
ALONG = 0.6  # correlation from which a number goes along with the slide
COUNTER = 0.99  # and with the place: a run number or a week, which says nothing


@dataclass
class Slide:
    size: float  # from its start to the end, below 0 if it falls
    start: str  # the day, or the place in the file if there is no date. Empty: from the first batch on
    dated: bool
    clear: int  # tools on which it is clear, of those that ran before it and in it
    unsure: list[str]  # the others of those, "step tool"
    changed: list[str]  # steps whose tools changed over the same time, so that they can be the reason
    along: list[str]  # numbers that moved over the same time, the closest first


def find(rows: str, layout: Layout, y: str, ask: Callable, leave: tuple[str, ...] = (), known: list[search.Find] | tuple = ()) -> Slide | None:
    """None if there is no clear slide, or if it is only there with one tool. `known` is what the search found."""
    unit = duck.name(layout.unit) if layout.unit else "row_number() OVER ()"
    date = layout.dates.get(y) or layout.row_date
    base = f"""CREATE TEMP TABLE unit AS SELECT k, y, day, row_number() OVER (ORDER BY day, begun) - 1 u FROM (SELECT k, avg(y)::DOUBLE y, min(day) AS day, min(num) AS begun FROM
      (SELECT {unit} k, {_without(y, known)} y, {duck.name(date) if date else 'NULL::TIMESTAMP'} AS day, row_number() OVER () AS num FROM {rows}) WHERE y IS NOT NULL AND k IS NOT NULL{' AND day IS NOT NULL' if date else ''} GROUP BY k);
      CREATE TEMP TABLE size AS SELECT count(*) of, greatest(1, ceil(count(*) / {MOST}.0))::BIGINT thin FROM unit;
      DELETE FROM unit USING size WHERE NOT ({search.drawn('u', 'thin', 'of')});"""
    got = ask(f"{base} SELECT y, strftime(day, '%Y-%m-%d') AS day, u + 1 AS place FROM unit ORDER BY u")[-1]
    if len(got) < LEAST or not (course := _course([r["y"] for r in got])):
        return None
    start, power, size, middles, wide, told, begun = course
    n = len(got)
    first = n * start // BLOCKS
    steps = [c for c in [*layout.steps, *layout.coded] if c not in (y, *leave, *layout.split)]
    every = steps + [c for c in layout.numbers if c not in (y, *leave)]
    if not every:
        return None
    edges = f"[{', '.join(f'{m!r}::DOUBLE' for m in middles)}][least({BLOCKS}, p * {BLOCKS} // {n} + 1)]"
    sql = [f"""{base} CREATE TEMP TABLE course AS SELECT k, greatest(0, (p - {first}) / {n - first}.0) ** {power} h, least(greatest(y, {edges} - {wide!r}), {edges} + {wide!r}) v, p
      FROM (SELECT *, row_number() OVER (ORDER BY u) - 1 p FROM unit);
      CREATE TEMP TABLE told (c INT, lev VARCHAR, x DOUBLE, h DOUBLE, v DOUBLE, p BIGINT);"""]
    for some in search._parts(every):
        inner = ", ".join(f"{duck.name(every[i]) if i < len(steps) else search.sane(every[i])} c{i}" for i in some)
        part = ", ".join(f"min(CAST(c{i} AS VARCHAR)) c{i}" if i < len(steps) else f"avg(c{i})::DOUBLE c{i}" for i in some)
        cells = ", ".join(f"{{c: {i}, lev: {f'coalesce(c{i}, {duck.text(search.EMPTY)})' if i < len(steps) else 'NULL::VARCHAR'}, x: {'NULL::DOUBLE' if i < len(steps) else f'c{i}'}}}" for i in some)
        sql.append(f"INSERT INTO told SELECT c, lev, x, h, v, p FROM (SELECT h, v, p, unnest([{cells}], recursive := true) FROM (SELECT k, {part} FROM (SELECT {unit} k, {inner} FROM {rows}) GROUP BY k) JOIN course USING (k));")
    sql.append(f"""SELECT c, lev, count(*) n, count(*) FILTER (h > 0) late, sum(h)::DOUBLE h, sum(v)::DOUBLE v, sum(h * h)::DOUBLE hh, sum(h * v)::DOUBLE hv, sum(v * v)::DOUBLE vv FROM told WHERE c < {len(steps)} GROUP BY c, lev;
      SELECT c FROM told WHERE c >= {len(steps)} AND x IS NOT NULL GROUP BY c HAVING min(x) < max(x) AND min(h) < max(h) AND abs(corr(x, h)) >= {ALONG} AND abs(corr(x, p)) < {COUNTER} ORDER BY abs(corr(x, h)) DESC, c;""")
    tools, along = ask(sql)[-2:]
    clear, unsure, changed = 0, [], []
    for c in range(len(steps)):
        mine = [r for r in tools if r["c"] == c]
        total = {k: sum(r[k] for r in mine) for k in ("n", "late", "h", "v", "hh", "hv", "vv")}
        hh, hv = (sum(r[k] - r["h"] * r[k[1]] / r["n"] for r in mine) for k in ("hh", "hv"))
        only = False
        for r in mine:
            own, others = _slope(r), _slope({k: total[k] - r[k] for k in total})
            if others and others[0] / size < 0.5 and own and own[0] / size > 1:  # with the others alone there is none
                return None
            only |= not others and r["late"] > total["late"] / 2 and len(mine) > 1
            if own and (own[0] / size) > SURE * own[1] / abs(size):
                clear += 1
            elif own:
                unsure.append(f"{steps[c]} {r['lev']}")
        if only or hv / size < 0.5 * hh:  # with the same tool, little is left of it
            changed.append(steps[c])
    at = got[int(n * begun / BLOCKS)]
    return Slide(told, "" if begun < 0.5 else at["day"] if date else str(at["place"]), bool(date), clear, unsure, changed, [every[r["c"]] for r in along])


def _without(y: str, known: list[search.Find] | tuple) -> str:
    """The measurement with what the search found taken off, as SQL."""
    off, seen = "", set()
    for f in known:
        name = duck.name(f.column)
        if f.column in seen or f.wild:
            continue
        seen |= {f.column, *f.same}
        if f.line and not f.tools:
            x = search.sane(f.column)
            off += f" - coalesce(({x} - avg({x}) OVER ()) * {f.line.slope!r}::DOUBLE, 0)"  # around its mean, since rows without it keep their level
        elif f.test:
            off += f" - CASE coalesce(CAST({name} AS VARCHAR), {duck.text(search.EMPTY)}) {' '.join(f'WHEN {duck.text(t)} THEN {m!r}::DOUBLE' for t, m in f.test.means.items())} ELSE 0 END"
    return f"({search.sane(y)}{off})"


def _course(y: list[float]) -> tuple[int, float, float, list[float], float, float, float] | None:
    """The stretch where the slide begins, its shape, its size, for clipping the middle of each stretch and the distance from it, and the size and the start to tell."""
    n = len(y)
    parts = [y[n * i // BLOCKS:n * (i + 1) // BLOCKS] for i in range(BLOCKS)]
    middles = [statistics.median(p) for p in parts]
    wide = search.CLIP * 1.4826 * statistics.median(abs(v - m) for p, m in zip(parts, middles) for v in p)
    if not wide:
        return None
    parts = [[max(m - wide, min(m + wide, v)) for v in p] for p, m in zip(parts, middles)]
    means, sizes = [statistics.fmean(p) for p in parts], [len(p) for p in parts]
    noise = sum((v - m) ** 2 for p, m in zip(parts, means) for v in p) / (n - BLOCKS)

    def fit(shape: list[float]) -> tuple[float, float]:
        """What is left over, and the size."""
        mid, mean = sum(w * h for w, h in zip(sizes, shape)) / n, sum(w * m for w, m in zip(sizes, means)) / n
        size = sum(w * (h - mid) * (m - mean) for w, h, m in zip(sizes, shape, means)) / sum(w * (h - mid) ** 2 for w, h in zip(sizes, shape))
        return sum(w * (m - mean - size * (h - mid)) ** 2 for w, h, m in zip(sizes, shape, means)) / noise / (BLOCKS - 4), size
    # steady, or fast at first; of those that fit about as well, the middle is told
    fits = [(*fit([max(0, (k + 0.5 - c) / (BLOCKS - c)) ** p for k in range(BLOCKS)]), c, p) for c in range(BLOCKS * 4 // 5 + 1) for p in (1, 0.5)]
    rest, size, start, power = min(fits)
    weights = [math.exp((rest - f[0]) * (BLOCKS - 4) / 2) for f in fits]
    about = [sum(w * f[i] for w, f in zip(weights, fits)) / sum(weights) for i in (1, 2)]
    jump = min(fit([float(k >= c) for k in range(BLOCKS)])[0] for c in range(1, BLOCKS))
    return (start, power, size, middles, wide, *about) if abs(size) >= SIZE * math.sqrt(noise) and rest < REST and jump - rest > JUMP else None


def _slope(r: dict) -> tuple[float, float] | None:
    """Of the measurement along the slide, with its standard error. None if there are too few batches before or in it."""
    n = r["n"]
    if r["late"] < 5 or n - r["late"] < 5 and r["hh"] - r["h"] ** 2 / n < 0.5:
        return None
    hh, hv, vv = r["hh"] - r["h"] ** 2 / n, r["hv"] - r["h"] * r["v"] / n, r["vv"] - r["v"] ** 2 / n
    return (hv / hh, math.sqrt(max(0.0, vv - hv * hv / hh) / (n - 2) / hh)) if hh > 1e-9 else None
