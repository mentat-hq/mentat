"""Erg's charts as rows of characters for a terminal: at most WIDE columns, only block and line characters, only the terminal's 16 colors.

Tried in GNOME Terminal, VS Code, tmux, tmux over SSH and Windows Terminal: these characters stay in their columns there.
"""
from __future__ import annotations

import datetime
import math
from collections.abc import Callable

from ..menu import cut, wide
from . import chart, data, duck, spec, stats

WIDE = 80
SIDE = 60  # squares across a wafer; two of them share a character, one above the other
APART, PLAIN, BAD, DIM = "33", "90", "91", "2"  # all grey but what stands out
RAMP = ("34", "36", "32", "33", "31")  # from low to high
FEW = 5  # with fewer readings each is drawn, for a box would claim more than they show
GROUPS = 20
HIGH = 14  # rows of a chart with a scale at its left
SERIES = ("36", "33", "35", "32", "31")  # lines or groups in one chart
ALONE = "39"  # the terminal's own text color


def picture(d: dict, table: data.Table, found: chart.Answer, ask: Callable, color: bool = True) -> str:
    """The drawing of an answer, "" if there is nothing to draw."""
    if not found.table or d["chart"] not in KINDS:
        return ""
    rows = KINDS[d["chart"]](d, table, found, ask, _paint if color else lambda code, text: text)
    if rows and d.get("where"):
        rows[0] += f", {spec.told(d['where'])}"
    return "\n".join([cut(_plain(rows[0]), WIDE), *(r.rstrip() for r in rows[1:])]) if rows else ""


def _paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if text else ""


def _plain(name: object) -> str:
    """A name from the file: a line break or a color code in it must not reach the terminal."""
    return "".join(ch if ch.isprintable() else " " for ch in str(name))


def _short(name: object, width: int) -> str:
    """Names of machines mostly differ at their end."""
    name = _plain(name)
    end = ""
    if wide(name) > width:
        while wide(name[-len(end) - 1:]) <= width // 2:
            end = name[-len(end) - 1:]
        name = cut(name, width - wide(end)) + end
    return name + " " * (width - wide(name))


def ticks(low: float, high: float, most: int = 7) -> list[float]:
    """Round numbers for an axis from low to high, the first at or below low, the last at or above high."""
    if not high > low:
        low, high = low - (abs(low) * 0.01 or 1), high + (abs(high) * 0.01 or 1)
    step = 10 ** math.floor(math.log10((high - low) / most))
    step = next(step * k for k in (1, 2, 5, 10, 20) if (high - low) / (step * k) <= most)
    first = math.floor(low / step + 1e-9)
    return [(first + i) * step for i in range(math.ceil(high / step - 1e-9) - first + 1)]


def _axis(marks: list[tuple[float, str]], room: int, left: int, paint: Callable) -> list[str]:
    """The line below a chart and its numbers: where each stands, from 0 to 1, and what it says."""
    foot, words, end = ["─"] * room, [" "] * room, -1
    for share, said in marks:
        x = min(room - 1, int(share * room))
        foot[x] = "┴"
        at = max(0, min(room - len(said), x - len(said) // 2))
        if at > end:
            words[at:at + len(said)], end = said, at + len(said)
    return [" " * left + paint(PLAIN, "└" + "".join(foot)), " " * (left + 1) + paint(PLAIN, "".join(words).rstrip())]


def _numbers(marks: list[float]) -> list[tuple[float, str]]:
    return [((m - marks[0]) / (marks[-1] - marks[0]), chart.num(round(m, 12))) for m in marks]


def _dates(low: float, high: float) -> list[tuple[float, str]]:
    """Five times from low to high, in seconds."""
    form = "%m-%d %H:%M" if high - low < 4 * 86400 else "%Y-%m-%d"
    at = [low + (high - low) * i / 4 for i in range(5)]
    return [(i / 4, f"{datetime.datetime.fromtimestamp(t, datetime.timezone.utc):{form}}") for i, t in enumerate(at)]


def _squares(color: dict, across: int, up: int, paint: Callable) -> list[str]:
    """Rows of a picture out of colored squares, (0, 0) at the bottom left, two of them in each character."""
    rows = []
    for top in range(up - 1, -1, -2):
        line = [((" ", "") if not a and not b else ("█", a) if a == b else ("▀", a) if not b else ("▄", b) if not a else ("▀", f"{a};{int(b) + 10}"))
                for a, b in ((color.get((x, top)), color.get((x, top - 1))) for x in range(across))]
        rows.append(_runs(line, paint))
    return rows


def _plane(color: dict, room: int, high: int, marks: list[float], below: list[tuple[float, str]], left: int, paint: Callable) -> list[str]:
    """Squares between a scale for y and the line for x."""
    words = {high - 1 - min(high - 1, int(share * high)): said for share, said in _numbers(marks)}
    return [f"{words.get(i, ''):>{left - 1}} " + paint(PLAIN, "┤" if i in words else "│") + row for i, row in enumerate(_squares(color, room, 2 * high, paint))] + _axis(below, room, left, paint)


def _boxes(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    source = f"(SELECT g, y::DOUBLE y FROM {chart._rows(d, table)} WHERE y IS NOT NULL AND g <> '(empty)')"
    boxes = f"""WITH r AS {source}, q AS (SELECT g, count(*) n, quantile_cont(y, [0.25, 0.5, 0.75]) q FROM r GROUP BY g),
      e AS (SELECT g, y, n, q, y BETWEEN q[1] - 1.5 * (q[3] - q[1]) AND q[3] + 1.5 * (q[3] - q[1]) AND n >= {FEW} near FROM r JOIN q USING (g))"""
    by = {r["g"]: r for r in ask(f"""{boxes} SELECT g, any_value(n) n, any_value(q) q, min(y) low, max(y) high, coalesce(min(y) FILTER (near), min(y)) near_low,
      coalesce(max(y) FILTER (near), max(y)) near_high FROM e GROUP BY g""")[0]}
    order = [r[0] for r in found.table[1:] if r[0] in by]
    left_out = len(order) - GROUPS
    order = order if left_out <= 0 else order[:GROUPS // 2] + order[-GROUPS // 2:]
    shown = [by[g] for g in order]
    low, high = min(r["near_low"] for r in shown), max(r["near_high"] for r in shown)
    marks = ticks(*_reach(min(r["low"] for r in shown), max(r["high"] for r in shown), low, high))
    name = min(16, max(wide(_plain(g)) for g in order))
    room = WIDE - name - 3
    start, scale = marks[0], 2 * room / (marks[-1] - marks[0])
    at = lambda v: min(2 * room - 1, max(0, int((v - start) * scale)))  # half a character each
    far = ask(f"""{boxes} SELECT g, least({room}, greatest(-1, floor((y - {start!r}) * {scale!r} / 2)))::INT x, count(*) n, min(y) low, max(y) high FROM e
      WHERE NOT near AND g IN ({', '.join(map(duck.text, order))}) GROUP BY 1, 2""")[0]
    beyond = [r for r in far if not (0 <= r["x"] < room or r["high"] <= marks[-1] and r["low"] >= start)]
    apart = {g for one in (found.test.split() if found.test else None) or [] for g in one.groups}
    out = [f"{d['y']} by {d['group']}"]
    for i, g in enumerate(order):
        r, line, color = by[g], [(" ", "")] * room, APART if g in apart else PLAIN
        if r["n"] >= FEW:
            first, last = at(r["near_low"]) // 2, at(r["near_high"]) // 2
            for x in range(first, last + 1):
                line[x] = ("─", color)
            line[first], line[last] = ("├", color), ("┤", color)
            q1, mid, q3 = map(at, r["q"])
            for x in range(q1 // 2, q3 // 2 + 1):
                line[x] = ("█" if 2 * x >= q1 and 2 * x + 1 <= q3 else "▐" if 2 * x < q1 else "▌", color)
            line[mid // 2] = ("┃", "")
        for f in far:
            if f["g"] == g:
                line[min(room - 1, max(0, f["x"]))] = (("<" if f["x"] < 0 else ">") if f in beyond else "·", color)
        if left_out > 0 and i == GROUPS // 2:
            out.append(paint(DIM, f"{left_out:,} groups in the middle aren't drawn"))
        out.append(_short(g, name) + " " + paint(PLAIN, "│") + _runs(line, paint))
    out += _axis(_numbers(marks), room, name + 1, paint)
    if beyond:
        ends = dict.fromkeys(chart.num(v) for v in (min(r["low"] for r in beyond), max(r["high"] for r in beyond)) if not start <= v <= marks[-1])
        out.append(paint(DIM, f"< or >: {sum(r['n'] for r in beyond):,} further out, the farthest {' and '.join(ends)}"))
    if any(by[g]["n"] < FEW for g in order):
        out.append(paint(DIM, f"under {FEW} readings: a dot for each"))
    return out


def _runs(line: list[tuple[str, str]], paint: Callable) -> str:
    """Characters with their colors, neighbours of one color together."""
    out, run, last = "", "", ""
    for ch, color in [*line, ("", "end")]:
        if color != last:
            out, run, last = out + (paint(last, run) if last else run), "", color
        run += ch
    return out


def _wafer(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    from . import wafer
    dies, places, good_is = found.map
    nx, ny = max(p[0] for p in places) + 1, max(p[1] for p in places) + 1
    most = max(nx, ny)
    side = min(SIDE, most * max(1, 28 // most))  # as wide as it is high, whatever the shape of its dies
    title = [f"{d['value']} by die"]
    if paint(BAD, "x") == "x":
        return [f"{title[0]}: the map needs colors, and NO_COLOR turns them off"]
    fails, shares = good_is is not None, good_is is not None and most > 2 * SIDE  # so many dies in one square that nearly all would hold a fail
    cells: dict[tuple, list] = {}
    if most <= side:
        span = lambda p, n: range(p * n // side, p * n // side + 1)
    else:
        span = lambda p, n: range(p * n // side, max(p * n // side + 1, (p + 1) * n // side))
    for px in range(side):
        for py in range(side):
            if got := [dies[i, j] for i in span(px, nx) for j in span(py, ny) if (i, j) in dies]:
                cells[px, py] = float(any(got)) if fails and not shares else sum(got) / len(got)
    if fails and not shares:
        color = {p: BAD if v else PLAIN for p, v in cells.items()}
        bad, good = sum(v > 0 for v in dies.values()), _plain(spec._text(good_is))
        word = "fail" if good.lower() in spec.PASSES else f"not {good}"
        key = [(BAD, f"{cut(word, 9)}: {bad:,}"), (PLAIN, f"{cut(good, 9)}: {len(dies) - bad:,}")]
        notes = [f"red if any die in it is {cut(word, 14)}"] if most > side else []
    else:
        values = sorted(cells.values())
        low, high, inner = values[0], values[-1], (values[len(values) // 20], values[-1 - len(values) // 20])
        clipped = high - low > 3 * (inner[1] - inner[0]) > 0  # one wild die would leave all others in one color
        low, high = inner if clipped else (low, high)
        say = (lambda v: f"{100 * v:.0f}%") if shares else wafer._digits([min(high, max(low, v)) for v in values])
        step = (high - low) / len(RAMP)
        color = {p: RAMP[min(4, max(0, int((v - low) / step)))] if step else RAMP[2] for p, v in cells.items()}
        key = [(RAMP[i], f"{say(low + step * i if i else values[0])} to {say(low + step * (i + 1) if i < 4 else values[-1])}") for i in range(4, -1, -1)] if step else [(RAMP[2], say(low))]
        notes = ["share of dies that fail"] if shares else ["means of neighbours"] if most > side else []
    rows = _squares(color, side, side, paint)
    said = [paint(c, "██") + " " + text for c, text in key]
    notes = [*notes, f"{cut(_plain(d['x']), 24)} to the right", f"{cut(_plain(d['y']), 24)} up", "drawn round"]
    if side + 3 + max(len(n) for n in [*notes, *(f"   {t}" for _, t in key)]) > WIDE:  # no room beside it
        return title + rows + ["  ".join(said), paint(DIM, ", ".join(notes))]
    beside = said + [""] + [paint(DIM, n) for n in notes]
    first = max(0, (len(rows) - len(beside)) // 2)
    rows += [" " * side] * (first + len(beside) - len(rows))
    return title + [r + ("   " + beside[i - first] if 0 <= i - first < len(beside) else "") for i, r in enumerate(rows)]


def _reach(low: float, high: float, near_low: float, near_high: float) -> tuple[float, float]:
    """How far an axis goes: a few wild readings must not press all others together."""
    span = near_high - near_low
    if not span > 0:
        return low, high
    return low if low >= near_low - span else near_low - span / 2, high if high <= near_high + span else near_high + span / 2


def _ends(c: str) -> str:
    return f"[min({c}), max({c}), quantile_cont({c}, 0.01), quantile_cont({c}, 0.99)]"


def _beyond(n: int, paint: Callable) -> list[str]:
    return [paint(DIM, f"{n:,} further out {'is' if n == 1 else 'are'} not drawn")] if n else []


def _histogram(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    names = [r[0] for r in found.table[1:]]
    shown = names[:6]  # the largest groups
    source = f"(SELECT g, y::DOUBLE y FROM {chart._rows(d, table)} WHERE y IS NOT NULL{' AND g IN (' + ', '.join(map(duck.text, shown)) + ')' if d.get('group') else ''})"
    marks = ticks(*_reach(*ask(f"SELECT {_ends('y')} e FROM {source}")[0][0]["e"]))
    left = max(4, *(wide(_plain(g)) for g in shown)) if d.get("group") else 0
    left = min(16, left) + 1 if left else 1
    room, step, whole = WIDE - left - 1, marks[1] - marks[0], table.columns[d["y"]].whole
    split = next(k for k in (10, 5, 4, 2, 1) if k == 1 or (len(marks) - 1) * k <= room // 2 and (not whole or step / k >= 1 and step / k == int(step / k)))
    bins = (len(marks) - 1) * split
    each = room // bins
    room = bins * each
    rows = ask(f"SELECT g, floor((y - {marks[0]!r}) / {step / split!r} + 1e-9)::BIGINT b, count(*) n FROM {source} GROUP BY 1, 2")[0]
    many = {g: sum(r["n"] for r in rows if r["g"] == g) for g in {r["g"] for r in rows}}
    share, out = {}, 0
    for r in rows:
        b = bins - 1 if r["b"] == bins and marks[-1] == marks[0] + step * (len(marks) - 1) and not whole else r["b"]
        if 0 <= b < bins:
            share[r["g"], b] = share.get((r["g"], b), 0) + r["n"] / many[r["g"]]
        else:
            out += r["n"]
    top, high = max(share.values()), 2 * (8 if len(shown) == 1 else 4)
    lines = [f"{d['y']}{' by ' + d['group'] if d.get('group') else ''}"]
    for g in shown if d.get("group") else [""]:
        color = {(b * each + x, y): PLAIN for b in range(bins) for x in range(each) for y in range(max(1, round(share[g, b] / top * high)) if (g, b) in share else 0)}
        strip = _squares(color, room, high, paint)
        lines += [(_short(g, left - 1) + " " if d.get("group") and i == len(strip) - 1 else " " * left) + paint(PLAIN, "│") + row for i, row in enumerate(strip)]
    lines += _axis(_numbers(marks), room, left, paint) + _beyond(out, paint)
    if len(shown) > 1:
        lines.append(paint(DIM, "height: share of each group's readings"))
    if len(names) > len(shown):
        lines.append(paint(DIM, f"the {len(names) - len(shown):,} smaller groups aren't drawn"))
    return lines


def _bars(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    rows, time = found.rows, table.columns[d["x"]].kind == "time"
    if (time or table.columns[d["x"]].kind == "number") and len({r["x"] for r in rows}) > GROUPS:
        return _line(d, table, found, ask, paint)
    title = [f"{found.what} by {d['x']}"]
    left_out = len(rows) - GROUPS
    shown = rows if left_out <= 0 else rows[:GROUPS // 2] + rows[-GROUPS // 2:]
    names = [_plain(f"{r['x']} {r['g']}".strip()) for r in shown]
    values = [chart.num(r["v"]) for r in shown]
    name = min(28, max(map(wide, names)))
    room = WIDE - name - 3 - max(map(len, values))
    low, high = min(0, *(r["v"] for r in shown)), max(0, *(r["v"] for r in shown))
    at = lambda v: round((v - low) / ((high - low) or 1) * 2 * room)  # half a character each
    for i, (r, label, value) in enumerate(zip(shown, names, values)):
        a, b = sorted((at(0), at(r["v"])))
        row = "".join("█" if a <= 2 * x and 2 * x + 1 < b else "▌" if a <= 2 * x < b else "▐" if a <= 2 * x + 1 < b else " " for x in range(room)).rstrip()
        if left_out > 0 and i == GROUPS // 2:
            title.append(paint(DIM, f"{left_out:,} in the middle aren't drawn"))
        title.append(_short(label, name) + " " + paint(PLAIN, "│" + row) + f" {value}")
    return title


def _legend(names: list[str], more: int, paint: Callable) -> list[str]:
    room = max(6, WIDE // max(1, len(names)) - 5)
    return ["  ".join(paint(c, "██") + " " + cut(_plain(g), room) for g, c in zip(names, SERIES))] + ([paint(DIM, f"{more:,} more groups aren't drawn")] if more > 0 else [])


def _line(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    kind, title = table.columns[d["x"]].kind, f"{found.what} by {d['x']}"
    if kind == "time":
        place = lambda r: datetime.datetime.fromisoformat(r["x"]).replace(tzinfo=datetime.timezone.utc).timestamp()
    elif kind == "number":
        place = lambda r: float(r["x"])
    else:
        order = {x: i for i, x in enumerate(dict.fromkeys(r["x"] for r in found.rows))}
        place = lambda r: order[r["x"]]
    many: dict[str, int] = {}
    for r in found.rows:
        many[r["g"]] = many.get(r["g"], 0) + 1
    names = sorted(sorted(many), key=lambda g: -many[g])[:len(SERIES)]
    if len(names) > 1 and paint(BAD, "x") == "x":
        return [f"{title}: several lines need colors, and NO_COLOR turns them off"]
    shown = [(place(r), r["v"], r["g"]) for r in found.rows if r["g"] in names]
    marks = ticks(min(p[1] for p in shown), max(p[1] for p in shown), 5)
    low, high = min(p[0] for p in shown), max(p[0] for p in shown)
    if low == high:
        low, high = low - 1, high + 1
    across = ticks(low, high) if kind == "number" else [low, high]
    left = max(len(said) for _, said in _numbers(marks)) + 1
    room, up, color = WIDE - left - 1, 2 * HIGH, {}
    at = lambda x, y: (min(room - 1, int((x - across[0]) / (across[-1] - across[0]) * room)), min(up - 1, int((y - marks[0]) / (marks[-1] - marks[0]) * up)))
    for g, code in reversed(list(zip(names, SERIES if len(names) > 1 else (ALONE,)))):  # the first one on top
        points = [at(x, y) for x, y, mine in shown if mine == g]
        for (x0, y0), (x1, y1) in zip(points, points[1:] or points):
            n = max(abs(x1 - x0), abs(y1 - y0), 1)
            for i in range(n + 1):
                color[x0 + round((x1 - x0) * i / n), y0 + round((y1 - y0) * i / n)] = code
    if kind == "number" or kind == "time":
        below = _numbers(across) if kind == "number" else _dates(low, high)
    else:
        below = [((i - low) / (high - low), cut(_plain(x), 12)) for x, i in order.items()]
    return [title] + _plane(color, room, HIGH, marks, below, left, paint) + (_legend(names, len(many) - len(names), paint) if len(many) > 1 else [])


def _scatter(d: dict, table: data.Table, found: chart.Answer, ask: Callable, paint: Callable) -> list[str]:
    time, title = table.columns[d["x"]].kind == "time", f"{d['y']} by {d['x']}"
    source = f"(SELECT * FROM {chart._rows(d, table, 'epoch({x})::DOUBLE' if time else '{x}::DOUBLE', '{y}::DOUBLE')} WHERE x IS NOT NULL AND y IS NOT NULL)"
    ends = ask(f"SELECT {_ends('x')} x, {_ends('y')} y FROM {source}")[0][0]
    low, high = _reach(*ends["x"])
    if low == high:
        low, high = low - 1, high + 1
    marks, across = ticks(*_reach(*ends["y"]), 5), [low, high] if time else ticks(low, high)
    left = max(len(said) for _, said in _numbers(marks)) + 1
    room, up = WIDE - left - 1, 2 * HIGH
    names = [r[0] for r in found.table[1:]] if d.get("group") else []
    if len(names) > 1 and paint(BAD, "x") == "x":
        return [f"{title}: several groups need colors, and NO_COLOR turns them off"]
    cell = lambda c, m, n: f"least({n} - 1, floor(({c} - {m[0]!r}) * {n / (m[-1] - m[0])!r}))::INT"
    inside = f"x BETWEEN {across[0]!r} AND {across[-1]!r} AND y BETWEEN {marks[0]!r} AND {marks[-1]!r}"
    rows = ask(f"SELECT g, {cell('x', across, room)} a, {cell('y', marks, up)} b, count(*) n FROM {source} WHERE {inside} GROUP BY ALL ORDER BY n, g")[0]
    out, color = sum(int(r[1].replace(",", "")) for r in found.table[1:]) - sum(r["n"] for r in rows), {}
    if len(names) > 1:
        codes = dict(zip(names, SERIES))
        color = {(r["a"], r["b"]): codes[r["g"]] for r in rows if r["g"] in codes}  # where groups meet, the one with most points there
        below = _legend(names[:len(SERIES)], len(names) - len(SERIES), paint)
    else:
        most = max(r["n"] for r in rows)
        steps = [1, *(math.ceil(most ** (i / 4)) for i in range(1, 4))] if most >= 20 else [1]
        color = {(r["a"], r["b"]): RAMP[sum(r["n"] >= s for s in steps) - 1] if len(steps) > 1 else ALONE for r in rows}
        below = ["  ".join(paint(RAMP[i], "██") + f" {s:,}{'' if i < 3 else ' or more'}" for i, s in enumerate(steps)) + paint(DIM, "  points in a square, from")] if len(steps) > 1 else []
    return [title] + _plane(color, room, HIGH, marks, _dates(low, high) if time else _numbers(across), left, paint) + below + _beyond(out, paint)


KINDS = {"compare": _boxes, "wafer": _wafer, "histogram": _histogram, "bar": _bars, "line": _line, "scatter": _scatter}
