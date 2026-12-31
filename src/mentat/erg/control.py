"""Control charts of single readings: is a process steady, and which points fall out of what it usually does?

The limits lie 3 spreads around the mean, and the spread comes from how far neighbours are apart (NIST/SEMATECH e-Handbook, 6.3.2.2). So the order of the
points decides, and x has to give it. They come from the readings and say nothing about good or bad parts: that is what the limits of a mentat file are for.
Limits that someone set earlier, `fixed`, count instead of them, however few the points are."""
from __future__ import annotations

import math
from collections.abc import Callable

from . import chart, data, duck, spec
from .columns import MANY

D2 = 2 / math.sqrt(math.pi)  # how far two readings are apart on average, in spreads
SPREADS = 3
FEW, ROUGH = 10, 20  # points: with fewer none is judged, and limits from fewer than ROUGH may still move a lot
WANDERS, LONG = 1.25, 50  # so much wider than neighbours tell, in so many points, hardly ever happens in a steady process
BETWEEN = "chr(31)"  # as SQL: a group, its phase and how often that one came before are one name, g, with this between them
ALL_PHASES = 200  # rows of a table that can still be read
GROUP = f"split_part(g, {BETWEEN}, 1)"
LAPS = f"min(x) < max(max(x)) OVER (PARTITION BY {GROUP} ORDER BY min(x), g ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) laps"  # begins before an earlier phase ends
NAMED = 10  # points outside that are listed


def source_of(d: dict, table: data.Table) -> str:
    x = f"date_trunc('{d['per']}', {{x}})" if d.get("per") else "{x}"
    if not d.get("phase"):
        return chart._rows(d, table, x, "{y}::DOUBLE")
    rows, run = chart._rows(d, table, x, "{y}::DOUBLE", chart.named(d["phase"])), "0"
    if table.columns[d["x"]].kind != "category":  # one that comes back once others came in between is a phase of its own. Phases side by side, such as the places of a mold at each hour, are not
        run = "run"
        rows = f"""(SELECT * FROM {rows} LEFT JOIN (SELECT g, h, x, sum(coalesce(jump, 0)) OVER (PARTITION BY g, h ORDER BY x)::BIGINT run FROM (SELECT *, (k - lag(k) OVER (PARTITION BY g, h ORDER BY x) > 1)::INT jump
          FROM (SELECT *, dense_rank() OVER (PARTITION BY g ORDER BY x) k FROM (SELECT DISTINCT g, h, x FROM {rows} WHERE x IS NOT NULL AND y IS NOT NULL)))) USING (g, h, x))"""
    return f"(SELECT * REPLACE (g || {BETWEEN} || h || {BETWEEN} || {run} AS g) FROM {rows})"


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
    y, x = d["y"], d["x"]
    left, points = fits(d, table, ask), points_of(d, table)
    rows = ask(f"""SELECT g, count(*) k, sum(n)::BIGINT n, min(n) least, max(n) most, avg(v) m, stddev_samp(v) sd, avg(gap) gap, count(*) FILTER (gap = 0) same, max(abs(v)) size, {LAPS}
      FROM (SELECT *, abs(v - lag(v) OVER (PARTITION BY g ORDER BY x)) gap FROM {points}) GROUP BY g ORDER BY {GROUP}, min(x), g""")[0]
    if not rows:
        return chart.Answer(f"No row has both {y} and {x}" + (" under these filters." if d.get("where") else "."))
    told_apart(d, rows)
    for r in rows:
        r["flat"] = r["k"] > 1 and r["gap"] <= 1e-12 * r["size"]  # what is left there is only rounding
        r["sigma"] = r["gap"] / D2 if r["k"] > 1 and not r["flat"] else None
        r["low"], r["high"] = (r["m"] - SPREADS * r["sigma"], r["m"] + SPREADS * r["sigma"]) if r["sigma"] else (None, None)
        r["judged"], r["out"] = bool(r["sigma"]) and r["k"] >= FEW, 0
        set_by_hand(r)
    judged = [r for r in rows if r["judged"]]
    out = _outside(points, judged, ask)
    for o in out:
        next(r for r in judged if r["g"] == o["g"])["out"] = o["total"]
    many = any(r["most"] > 1 for r in rows)
    found = chart.Answer(_head(d, rows, judged), [[*cells(d), "points", *(["readings"] if many else []), "center", "lower control limit", "upper control limit", "outside"]] + [
        [*cells(d, r), f"{r['k']:,}", *([f"{r['n']:,}"] if many else []), chart.num(r["m"]), chart.num(r["low"]), chart.num(r["high"]), f"{r['out']:,}" if r["judged"] else ""] for r in rows])
    found.rows = rows
    found.more = [*named(d, out), *_notes(d, table, rows, judged, many, shared(d, points, ask))]
    found.more += [f"Rows without {c} left out: {left[f]:,}." for f, c in (("y", y), ("x", x)) if left[f]]
    return found


def told_apart(d: dict, rows: list[dict]) -> None:
    """Which group, which phase, and the control limits typed for it."""
    fixed, count = d.get("fixed"), {}
    for r in rows:
        r["group"], r["phase"] = _split(r["g"])
        count[r["group"]] = count.get(r["group"], 0) + 1
        r["typed"] = next((one for one in fixed if spec.same(one["phase"], r["g"].split("\x1f")[1])), None) if isinstance(fixed, list) else fixed
    if d.get("phase") and (most := max(count.values())) > MANY:
        raise duck.DataError(f'{d["phase"]} makes {most:,} phases{" in one " + d["group"] if d.get("group") else ""}, at most {MANY} fit. A phase is a stretch of {d["x"]}. For values that take turns name {d["phase"]} as "group".')
    if d.get("phase") and len(rows) > ALL_PHASES:
        raise duck.DataError(f'{len(rows):,} phases over all {d["group"]} are too many, at most {ALL_PHASES} fit. Keep some with "where".')


def _split(g: str) -> tuple[str, str]:
    """The group and the phase in it; "old (2)" is its second stretch."""
    group, phase, run = [*g.split("\x1f"), "", ""][:3]
    return group, f"{phase} ({int(run) + 1})" if run not in ("", "0") else phase


def names(d: dict, rows: list[dict]) -> str:
    """Groups and phases for a sentence: "P2 and P4", "phases 1 and 2", "P2 phase 1"."""
    if not (d.get("group") and d.get("phase")):
        return chart.call(d.get("group") or d["phase"], *(r["group"] or r["phase"] for r in rows))
    said = [f"{chart.call(d['group'], r['group'])} {chart.call(d['phase'], r['phase'])}" for r in rows]
    return ", ".join(said[:-1]) + " and " + said[-1] if len(said) > 1 else said[0]


def among(d: dict) -> Callable[[list[dict]], str]:
    """Says in which groups or phases something is so, or nothing if there is only one."""
    return lambda some: f" in {names(d, some[:6])}{f' and {len(some) - 6} more' if len(some) > 6 else ''}" if own_limits(d) else ""


def own_limits(d: dict) -> str:
    """What has control limits of its own: "tool", "phase", "tool and phase"."""
    return " and ".join(d[f] for f in ("group", "phase") if d.get(f))


def cells(d: dict, r: dict | None = None) -> list[str]:
    """The first cells of a row of the table, or of its head."""
    if not r:
        return [d[f] for f in ("group", "phase") if d.get(f)] or ["all"]
    return [r[f] for f in ("group", "phase") if d.get(f)] or ["all"]


def set_by_hand(r: dict) -> None:
    """Typed control limits in place of those from the readings, which stay beside them as `own`."""
    if fixed := r["typed"]:
        r["own"] = (r["low"], r["high"])
        r["low"], r["high"], r["m"], r["judged"] = fixed["low"], fixed["high"], fixed.get("center", r["m"]), True


def _outside(points: str, judged: list[dict], ask: Callable) -> list[dict]:
    """The first points beyond their limits, each with how many its group has."""
    if not judged:
        return []
    known = ", ".join(f"({duck.text(r['g'])}, {r['low']!r}::DOUBLE, {r['high']!r}::DOUBLE)" for r in judged)
    return ask(f"""SELECT g, CAST(x AS VARCHAR) place, v, v > high AS above, count(*) OVER (PARTITION BY g) AS total FROM {points} JOIN (VALUES {known}) known(g, low, high) USING (g)
      WHERE v < low OR v > high QUALIFY row_number() OVER (PARTITION BY g ORDER BY x) <= {NAMED} ORDER BY {GROUP}, x, g""")[0]


def named(d: dict, out: list[dict]) -> list[str]:
    if not out:
        return []
    shown = out[:NAMED]
    called = lambda g: "".join(f" {chart.call(d[f], name) if f == 'phase' else name}" for f, name in zip(("group", "phase"), _split(g)) if d.get(f))
    every = sum({o["g"]: o["total"] for o in out}.values())
    return ["Outside: " + ", ".join(f"{o['place'].removesuffix(' 00:00:00')}{called(o['g'])} ({chart.num(o['v'])}, {'above' if o['above'] else 'below'}{' its limit ' + chart.num(o['line']) if o.get('line') is not None else ''})" for o in shown)
            + (f" and {every - len(shown):,} more" if every > len(shown) else "") + "."]


def _head(d: dict, rows: list[dict], judged: list[dict]) -> str:
    y, split, fixed = d["y"], own_limits(d), isinstance(d.get("fixed"), dict)
    n, out = sum(r["k"] for r in judged), sum(r["out"] for r in judged)
    if not judged:
        flat = [r for r in rows if r["flat"]]
        return (f"All points of {y} are the same{f' within each {split}' if split else ''}, so they give no control limits." if len(flat) == len(rows) else f"No {split} has points of {y} that can be judged by control limits." if flat else
                f"There are too few points of {y}{f' in any {split}' if split else ''} to tell whether one falls out: it takes {FEW}.")
    limits = f"the {'typed ' * fixed}control limits {chart.num(judged[0]['low'])} to {chart.num(judged[0]['high'])}" if not split or fixed else f"the control limits of {'its' if out == 1 and d.get('phase') else 'their'} {split}"
    if not out and n == 1:
        return f"The only point of {y} lies within {limits}."
    if not out:
        return f"All {n:,} points of {y} lie within {limits}."
    worst = sorted((r for r in judged if r["out"]), key=lambda r: (-r["out"], r["g"]))
    where = "" if not split else ": " + ", ".join(f"{r['out']:,} in {names(d, [r])}" for r in worst[:6]) + (f" and {sum(r['out'] for r in worst[6:]):,} in others" if len(worst) > 6 else "")
    return f"{out:,} of {n:,} points of {y} {'lies' if out == 1 else 'lie'} outside {limits}{where}."


def typed(d: dict, rows: list[dict]) -> str:
    """Where such limits come from, and what the readings themselves would give."""
    given = [r for r in rows if r["typed"]]
    size = f" for subgroups of {rows[0]['usual']:,}" if rows[0]["least"] < rows[0]["most"] and "usual" in rows[0] else ""
    would = f" These readings would give {chart.num(rows[0]['own'][0])} to {chart.num(rows[0]['own'][1])}{size}." if len(rows) == 1 and rows[0]["own"][0] is not None else ""
    if d.get("phase"):
        said, center = f"The control limits{among(d)(given)} were", " Where no center was typed, it is the mean of the readings."
    else:
        said, center = f"The control limits {chart.num(given[0]['low'])} to {chart.num(given[0]['high'])} were", " The center is the mean of these readings."
    return (f"{said} typed in, not worked out from these readings" + (f", and are the same for each {d['group']}" if d.get("group") and not d.get("phase") else "") + "."
            + (center if any("center" not in r["typed"] for r in given) else "") + f"{would} They tell whether the process still is where it was when they were set, not whether parts are good: only spec limits say that.")


def shared(d: dict, points: str, ask: Callable) -> int:
    """How many places on x have points of several phases, such as the day of the change."""
    return ask(f"SELECT count(*) n FROM (SELECT x FROM {points} GROUP BY {GROUP}, x HAVING count(*) > 1)")[0][0]["n"] if d.get("phase") else 0


def of_phases(d: dict, table: data.Table, rows: list[dict], both: int) -> list[str]:
    """What has to be known of phases."""
    if not d.get("phase"):
        return []
    said = [f"The phases follow each other by their first {d['x']}." + (f" One that comes back later is a phase of its own, such as {names(d, back[:1])}." if (back := [r for r in rows if r["g"].split("\x1f")[2] != "0"]) else "")]
    if both:
        said.append(f"{both:,} {d.get('per') or d['x']}{'' if both == 1 else ' values' if not d.get('per') else 's'} {'has' if both == 1 else 'have'} readings of several phases. Each phase counts only its own.")
    if table.columns[d["x"]].kind != "category" and (over := [r for r in rows if r["laps"]]):
        said.append(f"These begin before an earlier phase ends: {names(d, over)}. The picture shows one after the other all the same.")
    if missing := [one["phase"] for one in d.get("fixed") or [] if not any(r["typed"] is one for r in rows)]:
        said.append(f"Control limits were typed in for {chart.call(d['phase'], *map(str, missing))} too, but there are no readings of it.")
    return said


def _notes(d: dict, table: data.Table, rows: list[dict], judged: list[dict], many: bool, both: int) -> list[str]:
    y, x, split, of = d["y"], d["x"], own_limits(d), among(d)
    uneven = [r for r in rows if r["most"] > r["least"]]
    free = [r for r in rows if not r["typed"]]
    said = [f"The points follow {x}.", *of_phases(d, table, rows, both), *([typed(d, rows)] if len(free) < len(rows) else [])]
    if free:
        said.append(f"The {'other ' * (len(free) < len(rows))}limits are the mean and {SPREADS} spreads to each side, and the spread comes from how far neighbouring points are apart. They come from these readings and tell whether "
                    "the process is steady, not whether parts are good: only spec limits say that.")
    said = [f"{said[0]} {said[1]}", *said[2:]]
    if many:
        said.append(f"Each point is the mean of all readings with the same {d.get('per') or x}, {min(r['least'] for r in rows):,} to {max(r['most'] for r in rows):,} of them. How far those are apart isn't looked at, so a single bad reading can hide; \"within\": range or sd does."
                    + (" Points from few readings scatter more than the others, so they fall outside more easily." if uneven else ""))
    if not free:  # the rest is about limits from the readings
        return said
    rows, judged = free, [r for r in judged if not r["typed"]]
    if wide := [r for r in judged if r["k"] >= LONG and r["sd"] > WANDERS * r["sigma"]]:
        said.append(f"{y} wanders or jumps{of(wide)}: its points are spread {chart.num(max(r['sd'] / r['sigma'] for r in wide))} times as wide as neighbours tell. The limits are too tight for that, so points outside "
                    'show the wandering rather than single bad ones. "why" searches for what is behind it.')
    if coarse := [r for r in judged if 3 * r["same"] >= r["k"] - 1]:
        said.append(f"A third of the neighbouring points or more are equal{of(coarse)}. If {y} is rounded that coarsely, the limits are too tight.")
    if judged and not uneven and not wide and not coarse:
        said.append("Even in a steady process about 3 of 1,000 points fall outside by chance.")
    if rough := [r for r in judged if r["k"] < ROUGH]:
        said.append(f"Limits from fewer than {ROUGH} points are rough{of(rough)}.")
    if few := [r for r in rows if not r["judged"] and not r["flat"]] if split else []:
        said.append(f"Fewer than {FEW} points, so none is judged{of(few)}.")
    if flat := [r for r in rows if r["flat"]] if split else []:
        said.append(f"All points are the same, so there are no limits{of(flat)}.")
    return said
