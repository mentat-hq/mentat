"""What a chart's picture is made of, as plain JSON: `Answer.plot`. Whoever draws it, the terminal (draw.py) or a page, only paints these
numbers and never looks into the file, so that all of them show the same. A plot stays small however many rows the file has.
"""
from __future__ import annotations

import datetime
import itertools
import math
import re
from collections.abc import Callable

from . import chart, columns, data, duck, heat, spec

FEW = 5  # with fewer readings each is drawn, for a box would claim more than they show
GROUPS = 20  # boxes or bars; of more only the first and the last
SPLIT = 6  # histograms, one for each group
PANELS = 3  # control charts, one for each group
SERIES = 5  # lines, or groups of points
BARS = 5, 72  # of a histogram, at least and at most
VALUES = 2000  # different ones, in which the step of a gauge is looked for
ACROSS, UP = 72, 28  # squares of a scatter plot
DOTS = 100  # places for readings far from a box
PARTS = 120  # of a line: in each its first, lowest, highest and last value are kept


def of(d: dict, found: chart.Answer, table: data.Table, ask: Callable, limits: dict | None = None) -> dict | None:
    """The plot of an answer, None if it has no picture. One that can't be made must not cost the person the answer.
    `limits`: low, target and high of y, drawn where they lie near the values."""
    if not found.table or d["chart"] not in KINDS:
        return None
    if d["chart"] in ("bar", "control", "heatmap") or d.get("stat") in ("sum", "count"):  # spec limits beside control limits would be taken for them
        limits = None
    elif d["chart"] == "line" and d.get("stat") in (None, "mean", "median") and any(r["n"] > 1 for r in found.rows):  # low and high are for single readings, and a mean inside them says little
        limits = {k: v for k, v in (limits or {}).items() if k == "target"}
    try:
        made = KINDS[d["chart"]]({**d, "limits": limits} if limits else d, table, found, ask)
    except Exception as e:  # noqa: BLE001 - said in its place
        made = {"failed": type(e).__name__}
    return made and {"kind": d["chart"], "where": spec.told(d["where"]) if d.get("where") else "", **({"limits": limits} if limits else {}), **made}


def ticks(low: float, high: float, most: int = 7) -> list[float]:
    """Round numbers for an axis from low to high, the first at or below low, the last at or above high."""
    if not high > low:
        low, high = low - (abs(low) * 0.01 or 1), high + (abs(high) * 0.01 or 1)
    elif high - low < (least := 8 * most * math.ulp(max(abs(low), abs(high)))):  # closer than a float can tell the marks apart
        low, high = low - least, high + least
    step = 10.0 ** math.floor(math.log10((high - low) / most))
    step = next(step * k for k in (1, 2, 5, 10, 20) if (high - low) / (step * k) <= most)
    first = math.floor(low / step + 1e-9)
    places = -math.floor(math.log10(step) + 1e-9)
    return [round((first + i) * step, places) for i in range(math.ceil(high / step - 1e-9) - first + 1)]


def reach(low: float, high: float, near_low: float, near_high: float) -> tuple[float, float]:
    """How far an axis goes: a few wild readings must not press all others together."""
    span = near_high - near_low
    if not span > 0:
        return low, high
    return low if low >= near_low - span else near_low - span / 2, high if high <= near_high + span else near_high + span / 2


def with_limits(low: float, high: float, limits: dict | None) -> tuple[float, float]:
    """The same axis with room for the limits. One that lies further off than all the values reach would press them together, so it stays out."""
    near = [v for v in (limits or {}).values() if low - (high - low) <= v <= high + (high - low)]
    return min([low, *near]), max([high, *near])


def _held(d: dict, what: str):
    """A part of an axis that a filter on another column leaves as it was."""
    return (d.get("held") or {}).get(what)


def _ends(c: str) -> str:
    return f"list_concat([min({c}), max({c})], quantile_cont({c}, [0.01, 0.99]))"


def _ends_of(rows: list) -> tuple[list, int]:
    """The first and the last of many, and how many are left out between them."""
    left_out = max(0, len(rows) - GROUPS)
    return (rows[:GROUPS // 2] + rows[-GROUPS // 2:] if left_out else rows), left_out


def _boxes(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict:
    rows, left_out = _ends_of(found.rows)
    fence = {r["g"]: (r["low"] - 1.5 * (r["high"] - r["low"]), r["high"] + 1.5 * (r["high"] - r["low"])) if r["n"] >= FEW else (1, 0) for r in rows}  # (1, 0): none is near
    ends = [(max(r["least"], fence[r["g"]][0]), min(r["most"], fence[r["g"]][1])) if r["n"] >= FEW else (r["least"], r["most"]) for r in rows]
    low, high = reach(min(r["least"] for r in rows), max(r["most"] for r in rows), min(e[0] for e in ends), max(e[1] for e in ends))
    marks = _held(d, "marks") or ticks(*with_limits(low, high, d.get("limits")))
    dot = (marks[-1] - marks[0]) / DOTS
    known = ", ".join(f"({duck.text(g)}, {a!r}::DOUBLE, {b!r}::DOUBLE)" for g, (a, b) in fence.items())
    got = ask(f"""SELECT g, CASE WHEN y BETWEEN a AND b THEN NULL ELSE least({DOTS}, greatest(-1, floor((y - {marks[0]!r}) / {dot!r}))) END::INT dot, count(*) n, min(y)::DOUBLE low, max(y)::DOUBLE high
      FROM (SELECT g, y::DOUBLE y FROM {chart._rows(d, table)}) JOIN (VALUES {known}) AS known(g, a, b) USING (g) WHERE y IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""")[0]
    inside = lambda r: r["low"] >= marks[0] and r["high"] <= marks[-1]
    beyond = [r for r in got if r["dot"] is not None and not inside(r)]
    ends = [r["low"] for r in beyond if r["low"] < marks[0]], [r["high"] for r in beyond if r["high"] > marks[-1]]
    apart = {g for one in (found.test.split() if found.test else None) or [] for g in one.groups}
    boxes = []
    for r in rows:
        mine = [x for x in got if x["g"] == r["g"]]
        near = next((x for x in mine if x["dot"] is None), None)
        boxes.append({"name": r["g"], "n": r["n"], "apart": r["g"] in apart, "box": near and [near["low"], r["low"], r["mid"], r["high"], near["high"]],
                      "far": [x["low"] for x in mine if x["dot"] is not None and inside(x)], "below": any(x in beyond and x["low"] < marks[0] for x in mine), "above": any(x in beyond and x["high"] > marks[-1] for x in mine)})
    return {"y": d["y"], "group": d["group"], "marks": marks, "boxes": boxes, "left_out": left_out, "beyond": sum(r["n"] for r in beyond),
            "farthest": [*map(min, filter(None, ends[:1])), *map(max, filter(None, ends[1:]))]}


def _gauge(values: list[float]) -> tuple[float, float, bool]:
    """The step of the gauge, 0 if the values show none, a value on it, and whether all values are: the largest gap between different values of which nearly all gaps are whole multiples, so that one stray value changes nothing."""
    values = sorted(values)
    near = (values[3 * len(values) // 4] - values[len(values) // 4]) * 1e-6  # 0.1 + 0.2 is no other value than 0.3
    gaps = sorted((b - a, a) for a, b in itertools.pairwise(values) if b - a > near)
    odd = max(len(gaps) // 20, 2 if len(gaps) >= 12 else 0)  # a stray value makes two gaps
    for gap, at in reversed(gaps[:odd + 1] if len(gaps) > 1 else []):  # of a larger one too many gaps are no multiple
        step = float(f"{gap:.6g}")
        if (off := sum(abs(g / step - round(g / step)) >= 0.02 for g, _ in gaps)) <= odd:
            return step, at, not off
    return 0.0, 0.0, False


def _bins(low: float, high: float, wanted: float, gauge: tuple[float, float, bool], whole: bool) -> tuple[float, float, int]:
    """Start, width and number of the bars from low to high, each about as wide as `wanted`. Never narrower than the gauge's step and always a whole multiple of it, its values in the middle:
    else every second bar stays empty, or takes two values where its neighbors take one."""
    step, first, _ = gauge
    if not high > low:
        low, high = low - (abs(low) * 0.01 or 1) * (not whole), high + (abs(high) * 0.01 or 1) * (not whole)
    wanted = min(max(wanted, (high - low) / BARS[1], step, 16 * math.ulp(max(abs(low), abs(high)))), (high - low) / BARS[0]) or 1.0
    if whole and high - low < step * columns.FEW:  # so few that each number has its own
        wanted = step
    size = wanted / (step or 1)
    ten = 10.0 ** math.floor(math.log10(size))
    ladder = [k * ten for k in (1, 2, 5, 10, 20) if not step or k * ten >= 1]  # of a gauge's steps, as they come
    at = next(i for i, k in enumerate(ladder) if k >= 0.75 * size)  # rather wider: gaps from chance mislead more than a flat top
    while at < len(ladder) - 1 and (high - low) / (ladder[at] * (step or 1)) > BARS[1] - 1:
        at += 1
    width = float(f"{ladder[at] * (step or 1):.12g}")
    from_ = step * round(first / step - round(first / step), 6) if step else 0.0  # the gauge's values may lie beside its multiples, as 0.1, 0.35 and 0.6 do
    near = lambda v: float(f"{v:.15g}")
    start = near(math.floor((low - from_) / width + 1e-9) * width + from_ - step / 2)
    return start, width, max(1, math.floor((high - start) / width + 1e-9) + 1 if step else math.ceil((high - start) / width - 1e-9))


def _histogram(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict:
    """Bars as wide as Freedman and Diaconis say, 2 middle halves over the cube root of how many readings there are, for the group in the middle of them: many readings get narrow bars, few get wide ones."""
    its = [r[0] for r in found.table[1:]] if d.get("group") else [""]
    names = _held(d, "every") or its  # charts side by side draw the same groups, the largest in all of them together, also one that this chart has no reading of
    only = lambda some: f"(SELECT g, y::DOUBLE y FROM {chart._rows(d, table)} WHERE y IS NOT NULL{' AND g IN (' + ', '.join(map(duck.text, some)) + ')' if d.get('group') else ''})"
    source, mine = only(names[:SPLIT]), only(some := [g for g in names[:SPLIT] if g in its] or its)
    about, parts = table.columns[d["y"]], _held(d, "parts") or 1
    if kept := _held(d, "bins"):
        start, width, bins, marks, wanted, step = kept
        if parts > 1 and wanted:  # each of several charts holds fewer: bars join
            join = next((k for k in (1, 2, 5, 10, 20) if k * width >= 0.75 * wanted * parts ** (1 / 3) or bins / k < 2 * BARS[0]), 20)
            width, bins = width * join, math.ceil(bins / join)
        low = marks[0]
    else:
        few = f" WHERE (SELECT approx_count_distinct(y) FROM {mine}) <= {2 * VALUES}" if table.tall else ""  # a long table's column counts the values of all its parameters
        asks = [f"SELECT {_ends('y')} e FROM {mine};"] + ([f"SELECT DISTINCT y FROM {mine}{few} LIMIT {VALUES + 1};"] if few or about.different <= VALUES else [])
        seen = ask(asks)
        low, high = with_limits(*reach(*seen[0][0]["e"]), d.get("limits"))
        marks = ticks(low, high)
        gauge = _gauge([r["y"] for r in seen[1]]) if len(seen) > 1 and len(seen[1]) <= VALUES else (0.0, 0.0, False)
        gauge = gauge if gauge[0] or not about.whole else (1.0, 0.0, True)
        spread = lambda q: 2 * (q[4] - q[2]) if q[4] - q[2] > (q[5] - q[1]) / 8 else 0.75 * (q[5] - q[1])  # a middle half that is all one value says nothing about the rest
        its = [r for r in found.rows if not d.get("group") or r["g"] in some]
        wide = sorted(w for r in its if r["n"] >= FEW and (w := (spread(r["q"]) or 3.49 * (r["s"] or 0)) * (r["n"] / parts) ** (-1 / 3)))  # a group of few or equal readings has no say
        wanted = wide[(len(wide) - 1) // 2] if wide else (high - low) * max(1, sum(r["n"] for r in its) / parts) ** (-1 / 3)
        step = gauge[0] * gauge[2]
        start, width, bins = _bins(low, high, wanted, gauge, about.whole)
    end = start + bins * width
    slip = max(width * 1e-9, 2 * math.ulp(max(abs(start), abs(end))))  # the highest reading can be the last bar's edge, give or take the last digit
    rows = ask(f"""SELECT g, CASE WHEN y BETWEEN {start - slip!r} AND {end + slip!r} THEN greatest(0, least({bins - 1}, floor((y - {start!r}) / {width!r} + 1e-9))) END::INT b, count(*) n FROM {source} GROUP BY 1, 2""")[0]
    count = {(r["g"], r["b"]): r["n"] for r in rows}
    shown = [m for m in marks if start <= m <= end and (not about.whole or m == int(m))]
    if len(shown) > 3 and 0 < end - shown[-1] < (end - start) / 10:  # its number would be pushed from the edge onto the one before
        shown.pop()
    return {"y": d["y"], "group": d.get("group"), "start": start, "width": width, "wanted": wanted, "step": step, "marks": shown or [low], "beyond": sum(n for (_, b), n in count.items() if b is None), "left_out": max(0, len(names) - SPLIT),
            "groups": [{"name": g, "n": sum(n for (of, _), n in count.items() if of == g), "counts": [count.get((g, b), 0) for b in range(bins)]} for g in names[:SPLIT]]}


_START, _CYCLE = datetime.datetime(1970, 1, 1), 146_097 * 86_400  # the calendar repeats after 400 years, which have so many seconds


def seconds(said: str) -> float:
    """A date or time as DuckDB writes it, in seconds since 1970. Python's own dates end with the year 9999 and begin with 1, a file's don't."""
    year, rest, bc = re.fullmatch(r"(\d+)(-\d\d-\d\d.*?)( \(BC\))?", said).groups()
    cycles, year = divmod((1 - int(year) if bc else int(year)) - 2000, 400)
    return (datetime.datetime.fromisoformat(f"{2000 + year}{rest}") - _START).total_seconds() + cycles * _CYCLE


def moment(t: float, form: str) -> str:
    """Such seconds as `form` says."""
    cycles, t = divmod(t, _CYCLE)
    at = _START + datetime.timedelta(seconds=t)
    year = at.year + 400 * int(cycles)
    return f"{at:{form.replace('%Y', f'{year if year > 0 else 1 - year:04}')}}" + (" (BC)" if year < 1 and "%Y" in form else "")


def _bars(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict:
    if table.columns[d["x"]].kind in ("time", "number") and (_held(d, "lines") or len({r["x"] for r in found.rows}) > GROUPS):
        return _line(d, table, found, ask)
    rows, left_out = _ends_of(found.rows)
    return {"what": found.what, "x": d["x"], "bars": [{"name": f"{r['x']} {r['g']}".strip(), "v": r["v"]} for r in rows], "left_out": left_out}


def _line(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict:
    kind, words = table.columns[d["x"]].kind, []
    if kind == "time":
        place = seconds
    elif kind == "number":
        place = float
    else:
        kind, words = "words", list(dict.fromkeys(r["x"] for r in found.rows))
        place = {x: i for i, x in enumerate(words)}.__getitem__
    lines: dict[str, list] = {}
    for r in found.rows:
        lines.setdefault(r["g"], []).append((place(r["x"]), r["v"]))
    names = sorted(sorted(lines), key=lambda g: -len(lines[g]))
    ends = [x for g in names[:SERIES] for x, _ in lines[g]]
    low, high = min(ends), max(ends)
    parts = min(PARTS, 3 * PARTS // len(names[:SERIES]))  # all lines together stay small
    values = [v for g in names[:SERIES] for _, v in lines[g]]
    places = 5 - math.floor(math.log10((max(values) - min(values)) or abs(values[0]) or 1))  # six digits of what the lines span, not of the numbers
    kept = lambda points: points if len(points) <= 4 * parts else _course(points, low, high, parts)
    return {"what": found.what, "x": d["x"], "group": d.get("group"), "along": kind, "ends": kind != "words" and _held(d, "ends") or [low, high], "words": words[:PARTS],
            "lines": [{"name": g, "points": [[x, round(float(v), places)] for x, v in kept(lines[g])]} for g in names[:SERIES]], "left_out": max(0, len(names) - SERIES)}


def _course(points: list, low: float, high: float, count: int) -> list:
    """A long line with fewer points and the same look: its peaks stay."""
    parts: dict[int, list] = {}
    for i, (x, v) in enumerate(points):
        parts.setdefault(int((x - low) / ((high - low) or 1) * count), []).append((v, i))
    return [points[i] for i in sorted({i for part in parts.values() for _, i in (min(part), max(part), min(part, key=lambda p: p[1]), max(part, key=lambda p: p[1]))})]


def _scatter(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict | None:
    time = table.columns[d["x"]].kind == "time"
    source = f"(SELECT * FROM {chart._rows(d, table, 'epoch({x})::DOUBLE' if time else '{x}::DOUBLE', '{y}::DOUBLE')} WHERE x IS NOT NULL AND y IS NOT NULL)"
    ends = {k: v for one in ask([f"SELECT {_ends('x')} x, count(*) n FROM {source};", f"SELECT {_ends('y')} y FROM {source};"]) for k, v in one[0].items()}  # one after the other: each holds all its values
    if not ends["n"]:
        return None
    low, high = _held(d, "ends") or reach(*ends["x"])
    marks, across = _held(d, "marks") or ticks(*with_limits(*reach(*ends["y"]), d.get("limits")), 5), _held(d, "across") or (([low, high] if high > low else [low - 1, high + 1]) if time else ticks(low, high))
    names = [r[0] for r in found.table[1:]] if d.get("group") else []
    cell = lambda c, m, n: f"least({n} - 1, floor(({c} - {m[0]!r}) * {n / (m[-1] - m[0])!r}))::INT"
    rows = ask(f"""SELECT a, b, sum(n)::BIGINT n, arg_max(g, n) g FROM (SELECT g, {cell('x', across, ACROSS)} a, {cell('y', marks, UP)} b, count(*) n FROM {source}
      WHERE x BETWEEN {across[0]!r} AND {across[-1]!r} AND y BETWEEN {marks[0]!r} AND {marks[-1]!r} GROUP BY ALL ORDER BY g) GROUP BY 1, 2 ORDER BY 1, 2""")[0]
    at = {g: i for i, g in enumerate(names[:SERIES])}
    return {"x": d["x"], "y": d["y"], "group": d.get("group"), "along": "time" if time else "number", "ends": [low, high], "marks": marks, "across": across, "names": names[:SERIES], "left_out": max(0, len(names) - SERIES),
            "squares": [[r["a"], r["b"], r["n"], at.get(r["g"], SERIES)] for r in rows], "beyond": ends["n"] - sum(r["n"] for r in rows)}  # column, row from below, points, the group with most of them


def _short(place: str, first: str, last: str) -> str:
    """A place on the axis, as short as it stays clear: of a time the day where the chart covers several, else the time of the day."""
    if "." in place and place.replace(".", "").removeprefix("-").isdigit():
        return chart.num(float(place))
    if len(place) < 16 or place[4:5] + place[7:8] + place[13:14] != "--:":
        return place
    return place[:10] if first[:10] != last[:10] else place[11:16 if first[:16] != last[:16] else 19]


def _control(d: dict, table: data.Table, found: chart.Answer, ask: Callable) -> dict | None:
    """One panel for each group. Its phases stand in it one after the other, each with its own limits."""
    from . import control, subgroups
    within = d.get("within")
    outside = lambda some: sum(r["out"] + r.get("out_within", 0) for r in some)
    groups: dict[str, list[dict]] = {}
    for r in found.rows:
        groups.setdefault(r["group"], []).append(r)
    able = sorted((g for g, some in groups.items() if any(r["low"] is not None for r in some)), key=lambda g: (-outside(groups[g]), g))
    shown = able[:PANELS - 1 if within else PANELS]
    if not shown:
        return None
    phases = [r for g in shown for r in groups[g]]
    source = subgroups.limited(d, table, phases) if within else control.points_of(d, table)
    rows = ask(f"SELECT * EXCLUDE x, CAST(x AS VARCHAR) place FROM {source} WHERE g IN ({', '.join(duck.text(r['g']) for r in phases)}) ORDER BY g, x")[0]
    panels = []
    for g in shown:
        some = groups[g]
        mine = [(p, r) for r in some for p in rows if p["g"] == r["g"]]
        starts = [next(i for i, (_, one) in enumerate(mine) if one is r) for r in some]
        if within:
            planes = [_control_plane("means", [(i, p["v"], p["v_low"], p["m"], p["v_high"], r["judged"]) for i, (p, r) in enumerate(mine)], some, "out", "k", 7),
                      _control_plane(subgroups.NAMES[within][0], [(i, p["w"], p["w_low"] or None, p["w_mid"], p["w_high"], r["judged_within"]) for i, (p, r) in enumerate(mine) if p["n"] > 1], some, "out_within", "pairs", 5)]
            planes = [p for p in planes if p]
        else:
            planes = [_control_plane("", [(i, p["v"], r["low"], r["m"], r["high"], r["judged"]) for i, (p, r) in enumerate(mine)], some, "out", "k", 7)]
        places = [p["place"] for p, _ in mine]
        panels.append({"name": g, "n": len(mine), "out": outside(some), "judged": any(r["judged"] for r in some), "planes": planes,
                       **({"phases": [{"name": r["phase"], "at": at, "limits": [r["low"], r["high"]] if r["low"] is not None and r["least"] == r["most"] or r["typed"] else None} for r, at in zip(some, starts)]} if d.get("phase") else {}),
                       "places": [[i / 4, _short(places[round(i * (len(places) - 1) / 4)], min(places), max(places))] for i in range(5)]})
    return {"y": d["y"], "x": d["x"], "group": d.get("group"), **({"phase": d["phase"]} if d.get("phase") else {}), "panels": panels, "left_out": len(groups) - len(panels), "left_outside": sum(outside(groups[g]) > 0 for g in able[len(shown):])}


def _control_plane(what: str, points: list[tuple], some: list[dict], out: str, of: str, least: int) -> dict | None:
    """Points with their limits: once for all, or by number beside each point where they differ. least: the rows of the smallest drawing."""
    lows, highs = [p[2] for p in points if p[2] is not None], [p[4] for p in points if p[4] is not None]
    if not highs:  # readings that are all the same, beside typed limits for the means
        return None
    judged = [r for r in some if r["judged_within" if out == "out_within" else "judged"]]
    bottom, top = min(lows, default=0), max(highs)
    low, high = reach(min(p[1] for p in points), max(p[1] for p in points), bottom, top)
    for _ in range(12):  # settles on a free row beyond each limit
        row = (high - low) / (least - 0.5)
        low, high = min(low, bottom - row) if lows else 0, max(high, top + row)
    places = 6 - math.floor(math.log10(top - bottom))
    side = lambda p: 0 if not p[5] or p[4] is None else 1 if p[1] > p[4] else -1 if p[2] is not None and p[1] < p[2] else 0
    kept = points
    if len(points) > 4 * PARTS:
        far = [p[:2] for p in points if side(p)]  # a thinned one could hide among others with wider limits
        some_of = {i for these, parts in (([p[:2] for p in points], PARTS), (far, PARTS // 2)) for i, _ in _course(these, 0, points[-1][0], parts)}
        kept = [p for p in points if p[0] in some_of]
    limits = list(dict.fromkeys(p[2:5] for p in kept))  # few, since only the size of a subgroup and the phase change them
    which = {own: i for i, own in enumerate(limits)}
    return {"what": what, "judged": bool(judged), "out": sum(r[out] for r in judged), "of": sum(r[of] for r in judged) or sum(r[of] for r in some), "limits": limits, "ends": [low, high],
            "beyond": sum(not low <= p[1] <= high for p in points), "points": [[p[0], round(p[1], places), side(p), *([which[p[2:5]]] if len(limits) > 1 else [])] for p in kept]}


KINDS = {"heatmap": heat.plot, "control": _control, "compare": _boxes, "histogram": _histogram, "bar": _bars, "line": _line, "scatter": _scatter}
