"""Control charts of single readings: is a process steady, and which points fall out of what it usually does?

The limits lie 3 spreads around the mean, and the spread comes from how far neighbours are apart (NIST/SEMATECH e-Handbook, 6.3.2.2). So the order of the
points decides, and x has to give it. They come from the readings and say nothing about good or bad parts: that is what the limits of a mentat file are for.
Limits that someone set earlier, `fixed`, count instead of them, however few the points are."""
from __future__ import annotations

import math
from collections.abc import Callable

from . import chart, data, duck

D2 = 2 / math.sqrt(math.pi)  # how far two readings are apart on average, in spreads
SPREADS = 3
FEW, ROUGH = 10, 20  # points: with fewer none is judged, and limits from fewer than ROUGH may still move a lot
WANDERS, LONG = 1.25, 50  # so much wider than neighbours tell, in so many points, hardly ever happens in a steady process
NAMED = 10  # points outside that are listed


def source_of(d: dict, table: data.Table) -> str:
    return chart._rows(d, table, f"date_trunc('{d['per']}', {{x}})" if d.get("per") else "{x}", "{y}::DOUBLE")


def points_of(d: dict, table: data.Table) -> str:
    return f"(SELECT g, x, avg(y) v, count(*) n FROM {source_of(d, table)} WHERE y IS NOT NULL AND x IS NOT NULL GROUP BY g, x)"


def fits(d: dict, table: data.Table, ask: Callable) -> dict:
    """How many rows lack a number or a place. Too many points are refused."""
    source, timed = source_of(d, table), table.columns[d["x"]].kind == "time"
    left, size = (one[0] for one in ask([f"SELECT count(*) FILTER (y IS NULL) y, count(*) FILTER (y IS NOT NULL AND x IS NULL) x FROM {source};",
                                         f"SELECT approx_count_distinct(hash(g, x)) n FROM {source} WHERE y IS NOT NULL AND x IS NOT NULL;"]))
    if size["n"] > chart.CELLS:
        raise duck.DataError(f"About {size['n']:,} points are too many for a control chart. " + ('Add "per": hour, day, week or month, or keep some rows with "where".' if timed else 'Keep some rows with "where".'))
    return left


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    if d.get("within"):
        from . import subgroups
        return subgroups.answer(d, table, ask)
    y, x, group = d["y"], d["x"], d.get("group")
    left, points = fits(d, table, ask), points_of(d, table)
    rows = ask(f"""SELECT g, count(*) k, sum(n)::BIGINT n, min(n) least, max(n) most, avg(v) m, stddev_samp(v) sd, avg(gap) gap, count(*) FILTER (gap = 0) same, max(abs(v)) size
      FROM (SELECT *, abs(v - lag(v) OVER (PARTITION BY g ORDER BY x)) gap FROM {points}) GROUP BY g ORDER BY g""")[0]
    if not rows:
        return chart.Answer(f"No row has both {y} and {x}" + (" under these filters." if d.get("where") else "."))
    for r in rows:
        r["flat"] = r["k"] > 1 and r["gap"] <= 1e-12 * r["size"]  # what is left there is only rounding
        r["sigma"] = r["gap"] / D2 if r["k"] > 1 and not r["flat"] else None
        r["low"], r["high"] = (r["m"] - SPREADS * r["sigma"], r["m"] + SPREADS * r["sigma"]) if r["sigma"] else (None, None)
        r["judged"], r["out"] = bool(r["sigma"]) and r["k"] >= FEW, 0
        set_by_hand(r, d.get("fixed"))
    judged = [r for r in rows if r["judged"]]
    out = _outside(points, judged, ask)
    for o in out:
        next(r for r in judged if r["g"] == o["g"])["out"] = o["total"]
    many = any(r["most"] > 1 for r in rows)
    found = chart.Answer(_head(y, group, rows, judged, "fixed" in d), [[group or "all", "points", *(["readings"] if many else []), "center", "lower control limit", "upper control limit", "outside"]] + [
        [r["g"] or "all", f"{r['k']:,}", *([f"{r['n']:,}"] if many else []), chart.num(r["m"]), chart.num(r["low"]), chart.num(r["high"]), f"{r['out']:,}" if r["judged"] else ""] for r in rows])
    found.rows = rows
    found.more = [*named(out, bool(group)), *_notes(d, rows, judged, many)]
    found.more += [f"Rows without {c} left out: {left[f]:,}." for f, c in (("y", y), ("x", x)) if left[f]]
    return found


def set_by_hand(r: dict, fixed: dict | None) -> None:
    """These control limits in place of those from the readings, which stay beside them as `own`."""
    if fixed:
        r["own"] = (r["low"], r["high"])
        r["low"], r["high"], r["m"], r["judged"] = fixed["low"], fixed["high"], fixed.get("center", r["m"]), True


def _outside(points: str, judged: list[dict], ask: Callable) -> list[dict]:
    """The first points beyond their limits, each with how many its group has."""
    if not judged:
        return []
    known = ", ".join(f"({duck.text(r['g'])}, {r['low']!r}::DOUBLE, {r['high']!r}::DOUBLE)" for r in judged)
    return ask(f"""SELECT g, CAST(x AS VARCHAR) place, v, v > high AS above, count(*) OVER (PARTITION BY g) AS total FROM {points} JOIN (VALUES {known}) known(g, low, high) USING (g)
      WHERE v < low OR v > high QUALIFY row_number() OVER (PARTITION BY g ORDER BY x) <= {NAMED} ORDER BY g, x""")[0]


def named(out: list[dict], split: bool) -> list[str]:
    if not out:
        return []
    shown = out[:NAMED]
    every = sum({o["g"]: o["total"] for o in out}.values())
    return ["Outside: " + ", ".join(f"{o['place'].removesuffix(' 00:00:00')}{' ' + o['g'] if split else ''} ({chart.num(o['v'])}, {'above' if o['above'] else 'below'}{' its limit ' + chart.num(o['line']) if o.get('line') is not None else ''})" for o in shown)
            + (f" and {every - len(shown):,} more" if every > len(shown) else "") + "."]


def _head(y: str, group: str | None, rows: list[dict], judged: list[dict], fixed: bool = False) -> str:
    n, out = sum(r["k"] for r in judged), sum(r["out"] for r in judged)
    if not judged:
        flat = [r for r in rows if r["flat"]]
        return (f"All points of {y} are the same{f' within each {group}' if group else ''}, so they give no control limits." if len(flat) == len(rows) else f"No {group} has points of {y} that can be judged by control limits." if flat else
                f"There are too few points of {y}{f' in any {group}' if group else ''} to tell whether one falls out: it takes {FEW}.")
    limits = f"the {'typed ' * fixed}control limits {chart.num(judged[0]['low'])} to {chart.num(judged[0]['high'])}" if not group or fixed else f"the control limits of their {group}"
    if not out and n == 1:
        return f"The only point of {y} lies within {limits}."
    if not out:
        return f"All {n:,} points of {y} lie within {limits}."
    worst = sorted((r for r in judged if r["out"]), key=lambda r: (-r["out"], r["g"]))
    where = "" if not group else ": " + ", ".join(f"{r['out']:,} in {chart.call(group, r['g'])}" for r in worst[:6]) + (f" and {sum(r['out'] for r in worst[6:]):,} in others" if len(worst) > 6 else "")
    return f"{out:,} of {n:,} points of {y} {'lies' if out == 1 else 'lie'} outside {limits}{where}."


def typed(d: dict, rows: list[dict]) -> str:
    """Where such limits come from, and what the readings themselves would give."""
    own, low, high = rows[0]["own"], d["fixed"]["low"], d["fixed"]["high"]
    size = f" for subgroups of {rows[0]['usual']:,}" if rows[0]["least"] < rows[0]["most"] and "usual" in rows[0] else ""
    would = f" These readings would give {chart.num(own[0])} to {chart.num(own[1])}{size}." if len(rows) == 1 and own[0] is not None else ""
    return (f"The control limits {chart.num(low)} to {chart.num(high)} were typed in, not worked out from these readings"
            + (f", and are the same for each {d['group']}" if d.get("group") else "") + "." + ("" if "center" in d["fixed"] else " The center is the mean of these readings.") + f"{would} They tell whether the process still is where it was when they were set, not whether parts are good: only spec limits say that.")


def _notes(d: dict, rows: list[dict], judged: list[dict], many: bool) -> list[str]:
    y, x, group = d["y"], d["x"], d.get("group")
    of = lambda some: f" in {chart.call(group, *(r['g'] for r in some[:6]))}{f' and {len(some) - 6} more' if len(some) > 6 else ''}" if group else ""
    uneven = [r for r in rows if r["most"] > r["least"]]
    fixed = "fixed" in d
    said = [f"The points follow {x}. {typed(d, rows)}" if fixed else f"The points follow {x}. The limits are the mean and {SPREADS} spreads to each side, and the spread comes from how far neighbouring points are apart. They come from these readings and tell whether "
            "the process is steady, not whether parts are good: only spec limits say that."]
    if many:
        said.append(f"Each point is the mean of all readings with the same {d.get('per') or x}, {min(r['least'] for r in rows):,} to {max(r['most'] for r in rows):,} of them. How far those are apart isn't looked at, so a single bad reading can hide; \"within\": range or sd does."
                    + (" Points from few readings scatter more than the others, so they fall outside more easily." if uneven else ""))
    if fixed:  # the rest is about limits from the readings
        return said
    if wide := [r for r in judged if r["k"] >= LONG and r["sd"] > WANDERS * r["sigma"]]:
        said.append(f"{y} wanders or jumps{of(wide)}: its points are spread {chart.num(max(r['sd'] / r['sigma'] for r in wide))} times as wide as neighbours tell. The limits are too tight for that, so points outside "
                    'show the wandering rather than single bad ones. "why" searches for what is behind it.')
    if coarse := [r for r in judged if 3 * r["same"] >= r["k"] - 1]:
        said.append(f"A third of the neighbouring points or more are equal{of(coarse)}. If {y} is rounded that coarsely, the limits are too tight.")
    if judged and not uneven and not wide and not coarse:
        said.append("Even in a steady process about 3 of 1,000 points fall outside by chance.")
    if rough := [r for r in judged if r["k"] < ROUGH]:
        said.append(f"Limits from fewer than {ROUGH} points are rough{of(rough)}.")
    if few := [r for r in rows if not r["judged"] and not r["flat"]] if group else []:
        said.append(f"Fewer than {FEW} points, so none is judged{of(few)}.")
    if flat := [r for r in rows if r["flat"]] if group else []:
        said.append(f"All points are the same, so there are no limits{of(flat)}.")
    return said
