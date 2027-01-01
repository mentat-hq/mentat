"""Control charts of subgroups: the mean of each (XBar), and how far its readings lie apart, as range (R) or standard deviation (S).

The spread comes from inside the subgroups only, so the limits don't depend on their order (NIST/SEMATECH e-Handbook, 6.3.2.1). Subgroups of
different sizes have limits of their own; the spread is then the plain mean of what each subgroup tells, as JMP is known to do it."""
from __future__ import annotations

import math
from collections.abc import Callable

from . import chart, data, duck
from .control import FEW, GROUP, LAPS, NAMED, ROUGH, SPREADS, among, cells, fits, named, names, of_phases, own_limits, set_by_hand, shared, source_of, told_apart, typed

D2 = (1.12838, 1.69257, 2.05875, 2.32593, 2.53441, 2.70436, 2.84720, 2.97003, 3.07751, 3.17287, 3.25846, 3.33598, 3.40676, 3.47183, 3.53198, 3.58788,
      3.64006, 3.68896, 3.73495, 3.77834, 3.81938, 3.85832, 3.89535, 3.93063)  # the mean range of 2, 3, ... 25 readings, in spreads
D3 = (0.85251, 0.88838, 0.87982, 0.86409, 0.84805, 0.83321, 0.81984, 0.80784, 0.79706, 0.78732, 0.77849, 0.77042, 0.76303, 0.75622, 0.74992, 0.74406,
      0.73860, 0.73349, 0.72870, 0.72418, 0.71992, 0.71590, 0.71208, 0.70845)  # and how much that range varies
NULL = "NULL"
MOST = len(D2) + 1
RARE = 3.3  # so far from 1 the ratio in _notes hardly ever comes in a steady process
OFTEN = 0.1  # more of the means outside than this isn't a few bad ones
NAMES = {"range": ("ranges", "range"), "sd": ("standard deviations", "standard deviation")}


def _factors(within: str, n: str = "n") -> tuple[str, str]:
    """As SQL: the mean of a subgroup's range or standard deviation, in spreads, and how much it varies."""
    if within == "range":
        return f"[{', '.join(map(str, D2))}][{n} - 1]", f"[{', '.join(map(str, D3))}][{n} - 1]"
    c4 = f"sqrt(2.0 / ({n} - 1)) * exp(lgamma({n} / 2.0) - lgamma(({n} - 1) / 2.0))"
    return c4, f"sqrt(greatest(0, 1 - pow({c4}, 2)))"


def _points(d: dict, table: data.Table) -> str:
    apart = "max(y) - min(y)" if d["within"] == "range" else "stddev_samp(y)"
    return f"(SELECT g, x, avg(y) v, count(*) n, CASE WHEN count(*) > 1 THEN {apart} END w FROM {source_of(d, table)} WHERE y IS NOT NULL AND x IS NOT NULL GROUP BY g, x)"


def limited(d: dict, table: data.Table, rows: list[dict]) -> str:
    """The subgroups of these groups, each with its own limits: v and w with v_low, v_high, w_mid, w_low, w_high. Typed ones count for every size."""
    mid, varies = _factors(d["within"])
    known = []
    for r in rows:
        fixed = r["typed"] or {}
        beside = {"low": 0, **fixed["within"]} if "within" in fixed else {}
        known.append(f"({duck.text(r['g'])}, {', '.join(f'{NULL if v is None else repr(v)}::DOUBLE' for v in (r['m'], r['sigma'], *(box.get(k) for box in (fixed, beside) for k in ('low', 'center', 'high'))))})")
    return (f"(SELECT g, x, v, n, w, m, coalesce(tl, m - {SPREADS} * s / sqrt(n)) v_low, coalesce(th, m + {SPREADS} * s / sqrt(n)) v_high, "
            f"CASE WHEN n > 1 THEN coalesce(wm, CASE WHEN wh IS NOT NULL THEN avg(w) OVER (PARTITION BY g) END, s * {mid}) END w_mid, "
            f"CASE WHEN n > 1 THEN coalesce(wl, greatest(0, s * ({mid} - {SPREADS} * {varies}))) END w_low, CASE WHEN n > 1 THEN coalesce(wh, s * ({mid} + {SPREADS} * {varies})) END w_high "
            f"FROM {_points(d, table)} JOIN (VALUES {', '.join(known)}) known(g, m, s, tl, tm, th, wl, wm, wh) USING (g))")


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    y, x, within = d["y"], d["x"], d["within"]
    left = fits(d, table, ask)
    points = _points(d, table)
    if within == "range" and (most := ask(f"SELECT max(n) n FROM {points}")[0][0]["n"] or 0) > MOST:
        raise duck.DataError(f'A range says little about {most:,} readings at once, at most {MOST} fit. Take "within": "sd".')
    # The center is the mean of all readings, so that a large subgroup counts for more
    rows = ask(f"""SELECT g, count(*) k, count(w) pairs, sum(n)::BIGINT n, min(n) least, max(n) most, mode(n ORDER BY n DESC) usual, any_value(m) m, avg(CASE WHEN n > 1 THEN w / ({_factors(within)[0]}) END) sigma,
      sum(n - 1)::BIGINT free, max(abs(v)) size, {LAPS}
      FROM (SELECT *, sum(v * n) OVER (PARTITION BY g) / sum(n) OVER (PARTITION BY g) m FROM {points}) GROUP BY g ORDER BY {GROUP}, min(x), g""")[0]
    if not rows:
        return chart.Answer(f"No row has both {y} and {x}" + (" under these filters." if d.get("where") else "."))
    if not any(r["pairs"] for r in rows):
        raise duck.DataError(f'No two readings of {y} have the same {d.get("per") or x}, so there are no subgroups. ' + ('Leave "within" out for a control chart of single readings.' if table.columns[x].kind != "category" else "Take a column that several readings share."))
    told_apart(d, rows)
    for r in rows:
        r["flat"] = bool(r["pairs"]) and r["sigma"] <= 1e-12 * r["size"]
        r["sigma"] = None if r["flat"] else r["sigma"]
        r["judged"], r["out"], r["out_within"] = bool(r["sigma"]) and r["pairs"] >= FEW, 0, 0
        r["judged_within"] = r["judged"] or "within" in (r["typed"] or ()) and r["pairs"] > 0
        for f in ("low", "high", "mid", "within_low", "within_high"):
            r[f] = None
        if r["typed"] and r["sigma"]:
            r["low"], r["high"] = (r["m"] + side * SPREADS * r["sigma"] / math.sqrt(r["usual"]) for side in (-1, 1))
        set_by_hand(r)
    able = [r for r in rows if r["sigma"] or r["typed"]]
    out = []
    if able:
        for one in ask(f"""SELECT g, n, any_value(v_low) low, any_value(v_high) high, any_value(w_mid) mid, any_value(w_low) within_low, any_value(w_high) within_high,
          count(*) FILTER (inside) steady, coalesce(sum(n * pow(v - m, 2)) FILTER (inside), 0) far FROM (SELECT *, v BETWEEN v_low AND v_high inside FROM {limited(d, table, able)}) GROUP BY g, n ORDER BY g, n""")[0]:
            r = next(r for r in able if r["g"] == one["g"])
            r.setdefault("sizes", []).append(one)
            if one["n"] == r["usual"]:  # for the table
                r.update({f: one[f] for f in ("low", "high", "mid", "within_low", "within_high")})
        for r in [r for r in able if not r["typed"]]:  # how far the means lie apart, against what the readings within tell. Without those outside, so that a single bad one doesn't count as all differing
            steady = sum(one["steady"] for one in r["sizes"])
            r["apart"] = math.sqrt(sum(one["far"] for one in r["sizes"]) / (steady - 1)) / r["sigma"] if steady > 1 else None
    judged = [r for r in rows if r["judged"]]
    if judged:
        lies = "UNION ALL ".join(f"SELECT g, x, '{of}' part, {c} v, n, {c} > {c}_high above, CASE WHEN {c} > {c}_high THEN {c}_high ELSE {c}_low END line FROM lim WHERE {c} < {c}_low OR {c} > {c}_high " for of, c in (("mean", "v"), ("within", "w")))
        out = ask(f"WITH lim AS {limited(d, table, judged)} SELECT g, CAST(x AS VARCHAR) place, part, v, n, above, line, count(*) OVER (PARTITION BY g, part) AS total FROM ({lies}) "
                  f"QUALIFY row_number() OVER (PARTITION BY g, part ORDER BY x) <= {NAMED} ORDER BY part, {GROUP}, x, g")[0]
        out = [o for o in out if o["part"] == "mean" or next(r for r in judged if r["g"] == o["g"])["judged_within"]]
    for o in out:
        next(r for r in judged if r["g"] == o["g"])["out" if o["part"] == "mean" else "out_within"] = o["total"]
    many, one = NAMES[within]
    found = chart.Answer(_head(d, rows, judged), [[*cells(d), "subgroups", "readings", "center", "lower control limit", "upper control limit", "means outside", f"mean {one}", "its lower limit", "its upper limit", f"{many} outside"]] + [
        [*cells(d, r), f"{r['k']:,}", f"{r['n']:,}", chart.num(r["m"]), chart.num(r["low"]), chart.num(r["high"]), f"{r['out']:,}" if r["judged"] else "",
         chart.num(r["mid"]), chart.num(r["within_low"]) if r["within_low"] else "", chart.num(r["within_high"]), f"{r['out_within']:,}" if r["judged_within"] else ""] for r in rows])
    found.rows = rows
    found.more = [*_named(d, [o for o in out if o["part"] == "within"], many, rows), *_named(d, [o for o in out if o["part"] == "mean"], "means", rows), *_notes(d, table, rows, judged, shared(d, points, ask))]
    found.more += [f"Rows without {c} left out: {left[f]:,}." for f, c in (("y", y), ("x", x)) if left[f]]
    return found


def _named(d: dict, out: list[dict], what: str, rows: list[dict]) -> list[str]:
    if all(r["least"] == r["most"] for r in rows):
        out = [{**o, "line": None} for o in out]
    return [f"{what.capitalize()} o{said[1:]}" for said in named(d, out)]


def _head(d: dict, rows: list[dict], judged: list[dict]) -> str:
    y, split, (many, _) = d["y"], own_limits(d), NAMES[d["within"]]
    if not judged:
        flat = [r for r in rows if r["flat"]]
        return (f"All readings of {y} within each {d.get('per') or d['x']} are the same, so they give no control limits." if len(flat) == len(rows) else
                f"There are too few subgroups of {y}{f' in any {split}' if split else ''} to tell whether one falls out: it takes {FEW} with two readings or more.")
    k, out, beside = (sum(r[f] for r in judged) for f in ("k", "out", "out_within"))
    pairs = sum(r["pairs"] for r in judged if r["judged_within"])
    one, flat = judged[0], isinstance(d.get("fixed"), dict)
    limits = "control limits" + (f" of {'its' if out == 1 else 'their'} {split}" if d.get("phase") else "") if (split or one["least"] < one["most"]) and not flat else f"{'typed ' * flat}control limits {chart.num(one['low'])} to {chart.num(one['high'])}"
    inside = f"{chart.num(one['within_low'])} to {chart.num(one['within_high'])}" if not split and one["least"] == one["most"] else ""
    says = lambda n, of, what: f"{n:,} of {of:,} {what} {'lies' if n == 1 else 'lie'} outside" if n else f"all {of:,} {what} lie within"
    where = "" if not (split and out + beside) else ": " + ", ".join(
        f"{r['out'] + r['out_within']:,} in {names(d, [r])}" for r in sorted(judged, key=lambda r: (-r["out"] - r["out_within"], r["g"]))[:6] if r["out"] + r["out_within"])
    ranges = f", {'and' if bool(out) == bool(beside) else 'but'} {says(beside, pairs, many)} theirs{f', {inside}' if inside else ''}" if pairs else ""
    said = f"{says(out, k, f'means of {y}')} the {limits}{ranges}{where}."
    return said[0].upper() + said[1:]


def _by_size(rows: list[dict]) -> str:
    sizes = rows[0].get("sizes", []) if len(rows) == 1 else []
    return " For the means they are " + ", ".join(f"{chart.num(one['low'])} to {chart.num(one['high'])} with {one['n']:,}" for one in sizes) + " readings." if 1 < len(sizes) < 6 else ""


def _notes(d: dict, table: data.Table, rows: list[dict], judged: list[dict], both: int) -> list[str]:
    x, split, of, (many, one) = d["x"], own_limits(d), among(d), NAMES[d["within"]]
    least, most = min(r["least"] for r in rows), max(r["most"] for r in rows)
    said = [f"A subgroup is all readings with the same {d.get('per') or x}, {least:,}{f' to {most:,}' if most > least else ''} of them."]
    order = [f"The subgroups stand in the order of the names of {x}, which need not be the order in time."] if table.columns[x].kind == "category" else []
    said += of_phases(d, table, rows, both)
    given, free = [r for r in rows if r["typed"]], [r for r in rows if not r["typed"]]
    if given:
        said.append(typed(d, rows) + ("" if most == least else " They count for subgroups of every size."))
        if mixed := [r for r in given if "within" not in r["typed"] and r["judged_within"]]:
            said.append(f"The limits of the {many}{of(mixed) if d.get('phase') else ''} come from these readings.")
        if few := [r for r in given if not r["judged_within"]]:
            said.append(f"The {many} aren't judged{of(few)}: that takes {FEW} subgroups with two readings or more that differ.")
        if not free:
            return said + order
        rows, judged = free, [r for r in judged if not r["typed"]]
    said.append(f"The {'other ' * bool(given)}limits are {SPREADS} spreads to each side, and the spread comes from the {many} within the subgroups. "
                f"They hold for means of that many readings, not for single ones, and tell whether the process is steady, not whether parts are good: only spec limits say that.")
    said = [f"{said[0]} {said[1]}", *said[2:]]
    if any(r["out_within"] for r in rows):
        said.append(f"Look at the {many} first: the limits of the means are worked out from them.")
    if most > least:
        said.append("Subgroups of different sizes have limits of their own; the table shows those of the most common size." + _by_size(rows) + (f" Subgroups with one reading have no {one}." if least == 1 else ""))
    odd = lambda r: RARE * math.sqrt((1 / (r["k"] - 1) + 1 / r["free"]) / 2)
    if wide := [r for r in judged if r["apart"] is None or r["out"] > max(1, OFTEN * r["k"]) or r["apart"] > 1 + odd(r)]:
        said.append(f"The subgroups differ more from each other{of(wide)} than the readings within one tell. Means outside then show that, such as lot to lot or day to day, not single bad subgroups."
                    + (' Without "within" the chart judges each mean by its neighbours.' if table.columns[x].kind != "category" else ""))
    if close := [r for r in judged if r not in wide and r["apart"] < 1 - odd(r)]:
        said.append(f"The means lie closer together{of(close)} than the readings within a subgroup tell. Such a subgroup often mixes places or parts that always differ. The limits are too wide then, and hide what falls out.")
    if judged and not wide and not close:
        said.append(f"Even in a steady process about 3 of 1,000 means and up to 9 of 1,000 {many} fall outside by chance.")
    said += order
    if rough := [r for r in judged if r["pairs"] < ROUGH]:
        said.append(f"Limits from fewer than {ROUGH} subgroups are rough{of(rough)}.")
    if split and (few := [r for r in rows if not r["judged"] and not r["flat"]]):
        said.append(f"Fewer than {FEW} subgroups with two readings or more, so none is judged{of(few)}.")
    if split and (flat := [r for r in rows if r["flat"]]):
        said.append(f"The readings within each subgroup are the same, so there are no limits{of(flat)}.")
    return said
