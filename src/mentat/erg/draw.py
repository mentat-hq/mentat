"""Paints a chart's plot (plot.py) as rows of characters for a terminal: only block and line characters, only the terminal's 16 colors.

Tried in GNOME Terminal, VS Code, tmux, tmux over SSH and Windows Terminal: these characters stay in their columns there.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from ..menu import cut, wide
from . import chart, plot, wafer
from .wafer import plain as _plain

WIDE, NARROW = 80, 40  # columns at most, and what a chart needs
APART, PLAIN, BAD, DIM = "33", "90", "91", "2"  # all grey but what stands out
RAMP = ("34", "36", "32", "33", "31")  # from low to high
SERIES = ("36", "33", "35", "32", "31")  # lines or groups in one chart
ALONE = "39"  # the terminal's own text color
HIGH = plot.UP // 2  # rows of a chart with a scale at its left
AIRY = 8  # up to so many boxes or bars have an empty row between them, or grey ones become one block
NO_PICTURE = {"why": "a search through the whole file answers in sentences; the comparison it names has a picture"}


def paint(p: dict, width: int = WIDE, color: bool = True) -> str:
    """The rows of a plot, never wider than the window. One that can't be drawn says so: its sentences come after it."""
    width = min(WIDE, width)
    if p.get("failed"):
        return _say(DIM, color)(f"This chart couldn't be drawn ({p['failed']}).")
    if width < NARROW:
        return _say(DIM, color)(cut("The chart needs a wider window.", width))
    try:
        rows = PAINTERS[p["kind"]](p, width, (lambda code, text: f"\033[{code}m{text}\033[0m" if text else "") if color else lambda code, text: text)
    except Exception as e:  # noqa: BLE001 - said in its place
        return paint({"failed": type(e).__name__}, width, color)
    rows += _limits(p, width, (lambda code, text: f"\033[{code}m{text}\033[0m" if text else "") if color else lambda code, text: text) if p.get("limits") and len(rows) > 1 else []
    rows[0] = cut(_plain(rows[0] + (f", {p['where']}" if p["where"] else "")), width)
    return "\n".join(r.rstrip() for r in rows)


def _say(code: str, color: bool) -> Callable:
    return lambda text: f"\033[{code}m{text}\033[0m" if color else text


def _short(name: object, width: int) -> str:
    """Names of machines mostly differ at their end."""
    name = _plain(name)
    end = ""
    if wide(name) > width:
        while wide(name[-len(end) - 1:]) <= width // 2:
            end = name[-len(end) - 1:]
        name = cut(name, width - wide(end)) + end
    return name + " " * (width - wide(name))


def _folded(parts: list[tuple[str, str]], width: int, paint: Callable) -> list[str]:
    """A legend: color and words, as many on a row as fit."""
    rows, used = [""], 0
    for code, words in parts:
        words = cut(words, width - 3)
        need = 3 + wide(words) + (2 if used else 0)
        if used + need > width:
            rows, used, need = [*rows, ""], 0, 3 + wide(words)
        rows[-1] += ("  " if used else "") + paint(code, "██") + " " + words
        used += need
    return rows


def _numbers(marks: list[float], start: float | None = None, end: float | None = None) -> list[tuple[float, str]]:
    """Where each number stands, from 0 to 1, and how it is written: with the digits that tell it from the next one."""
    start, end = marks[0] if start is None else start, marks[-1] if end is None else end
    step = marks[1] - marks[0] if len(marks) > 1 else 0
    places = max(0, -math.floor(math.log10(step) + 1e-9)) if step else 0
    said = (lambda m: f"{m:,.{places}f}") if places <= 6 and max(map(abs, marks)) < 1e9 else chart.num
    if len({*map(said, marks)}) < len({*marks}):  # large and close together
        said = lambda m: f"{m:,.{min(places, 6)}f}"
    return [((m - start) / (end - start), said(m).replace("-0", "0") if not m else said(m)) for m in marks]


def _dates(low: float, high: float) -> list[tuple[float, str]]:
    """Five times from low to high, in seconds."""
    form = "%H:%M:%S" if high - low < 3600 else "%m-%d %H:%M" if high - low < 4 * 86400 else "%Y-%m-%d"
    return [(i / 4, plot.moment(low + (high - low) * i / 4, form)) for i in range(5)] if high > low else [(0.5, plot.moment(low, "%Y-%m-%d %H:%M"))]


def _axis(marks: list[tuple[float, str]], room: int, left: int, paint: Callable) -> list[str]:
    """The line below a chart and its numbers."""
    foot, words, end = ["─"] * room, [" "] * room, -1
    for share, said in marks:
        x = min(room - 1, int(share * room))
        foot[x], said = "┴", said[:room]
        at = max(0, min(room - len(said), x - len(said) // 2))
        if at > end:
            words[at:at + len(said)], end = said, at + len(said)
    return [" " * left + paint(PLAIN, "└" + "".join(foot)), " " * (left + 1) + paint(PLAIN, "".join(words).rstrip())]


def _runs(line: list[tuple[str, str]], paint: Callable) -> str:
    """Characters with their colors, neighbours of one color together."""
    out, run, last = "", "", ""
    for ch, color in [*line, ("", "end")]:
        if color != last:
            out, run, last = out + (paint(last, run) if last else run), "", color
        run += ch
    return out


LIMITS = {"low": BAD, "target": PLAIN, "high": BAD}


def _marked(p: dict, start: float, end: float) -> list[tuple[float, str]]:
    """Where the limits stand that the axis reaches, from 0 to 1, and their colors."""
    return [((p["limits"][k] - start) / (end - start), code) for k, code in LIMITS.items() if k in p.get("limits", {}) and start <= p["limits"][k] <= end]


def _limits(p: dict, width: int, paint: Callable) -> list[str]:
    """What the lines of the limits say, below the chart."""
    if p["kind"] == "histogram":
        first, last = p["start"], p["start"] + p["width"] * _bins(p, width)[1]
    else:
        first, *_, last = p.get("marks") or plot.ticks(*plot.with_limits(min(ends := [v for one in p["lines"] for _, v in one["points"]]), max(ends), p["limits"]), 5)
    far = {k: " (below the chart)" if p["limits"][k] < first else " (above the chart)" if p["limits"][k] > last else "" for k in p["limits"]}
    if p["kind"] in ("histogram", "compare"):
        far = {k: said.replace("below", "left of").replace("above", "right of") for k, said in far.items()}
    said = [(k, f"{k} {chart.num(p['limits'][k])}", far[k]) for k in LIMITS if k in p["limits"]]
    row, used = "", 0
    for k, words, away in said:
        used += len(words + away) + (2 if used else 0)
        row += ("  " if row else "") + paint(LIMITS[k], words) + paint(DIM, away)
    return [paint(DIM, "limits: ") + row] if used + 8 <= width else [paint(LIMITS[k], words) + paint(DIM, away) for k, words, away in said]


def _squares(color: dict, across: int, up: int, paint: Callable, under: dict | None = None) -> list[str]:
    """Rows of a picture out of colored squares, (0, 0) at the bottom left, two of them in each character. `under`: what an empty character shows instead, by column and row from above."""
    rows = []
    for i, top in enumerate(range(up - 1, -1, -2)):
        line = [((under or {}).get((x, i), (" ", "")) if not a and not b else ("█", a) if a == b else ("▀", a) if not b else ("▄", b) if not a else ("▀", f"{a};{int(b) + 10}"))
                for x, a, b in ((x, color.get((x, top)), color.get((x, top - 1))) for x in range(across))]
        rows.append(_runs(line, paint))
    return rows


def _plane(color: dict, room: int, marks: list[tuple[float, str]], below: list[tuple[float, str]], left: int, paint: Callable, limits: list[tuple[float, str]] = (), high: int = HIGH) -> list[str]:
    """Squares between a scale for y and the line for x."""
    words = {high - 1 - min(high - 1, int(share * high)): said for share, said in marks}
    under = {(x, high - 1 - min(high - 1, int(share * high))): ("─", code) for share, code in limits for x in range(0, room, 2 if code == PLAIN else 1)}
    return [f"{words.get(i, ''):>{left - 1}} " + paint(PLAIN, "┤" if i in words else "│") + row for i, row in enumerate(_squares(color, room, 2 * high, paint, under))] + _axis(below, room, left, paint)


def _beyond(n: int, paint: Callable) -> list[str]:
    return [paint(DIM, f"{n:,} further out {'is' if n == 1 else 'are'} not drawn")] if n else []


def _colorless(paint: Callable) -> bool:
    return paint(APART, "x") == "x"


def _boxes(p: dict, width: int, paint: Callable) -> list[str]:
    boxes, marks = p["boxes"], p["marks"]
    name = min(16, max(wide(_plain(b["name"])) for b in boxes))
    room = width - name - 3
    at = lambda v: min(2 * room - 1, max(0, int((v - marks[0]) / (marks[-1] - marks[0]) * 2 * room)))  # half a character each
    out, limits = [f"{p['y']} by {p['group']}"], _marked(p, marks[0], marks[-1])
    between = [(" ", "")] * room
    for share, code in limits:
        between[min(room - 1, int(share * room))] = ("│", code)
    for i, b in enumerate(boxes):
        line, color = [(" ", "")] * room, APART if b["apart"] else PLAIN
        for share, code in limits:
            line[min(room - 1, int(share * room))] = ("│", code)
        if b["box"]:
            low, q1, mid, q3, high = map(at, b["box"])
            line[low // 2:high // 2 + 1] = [("─", color)] * (high // 2 - low // 2 + 1)
            line[low // 2], line[high // 2] = ("├", color), ("┤", color)
            for x in range(q1 // 2, q3 // 2 + 1):
                line[x] = ("█" if 2 * x >= q1 and 2 * x + 1 <= q3 else "▐" if 2 * x < q1 else "▌", color)
            line[mid // 2] = ("┃", "")
        for v in b["far"]:
            line[at(v) // 2] = ("·", color)
        if b["below"]:
            line[0] = ("<", color)
        if b["above"]:
            line[-1] = (">", color)
        if p["left_out"] and i == len(boxes) // 2:
            out.append(paint(DIM, f"{p['left_out']:,} groups in the middle aren't drawn"))
        elif i and len(boxes) <= AIRY:
            out.append(" " * (name + 1) + paint(PLAIN, "│") + _runs(between, paint))
        out.append(_short(b["name"], name) + " " + paint(PLAIN, "│") + _runs(line, paint))
    out += _axis(_numbers(marks), room, name + 1, paint)
    if p["beyond"]:
        said = f"< or >: {p['beyond']:,} further out", f"the farthest {' and '.join(map(chart.num, p['farthest']))}"
        out += [paint(DIM, row) for row in ([", ".join(said)] if len(", ".join(said)) <= width else said)]
    if any(not b["box"] for b in boxes):
        out.append(paint(DIM, f"under {plot.FEW} readings: a dot for each"))
    return out


def _bins(p: dict, width: int) -> tuple[int, int, int]:
    """The width of the names, how many bins the axis covers, and how many of them share a column: as many in every one, or an even course gets peaks."""
    left = min(16, max(4, *(wide(_plain(g["name"])) for g in p["groups"]))) + 1 if p["group"] else 1
    some = math.ceil(len(p["groups"][0]["counts"]) / (width - left - 1))
    return left, math.ceil(len(p["groups"][0]["counts"]) / some) * some, some


def _histogram(p: dict, width: int, paint: Callable) -> list[str]:
    groups, (left, every, some) = p["groups"], _bins(p, width)
    bins = every // some
    each = (width - left - 1) // bins
    room = each * bins
    share = lambda g, x: sum(g["counts"][x // each * some:(x // each + 1) * some]) / g["n"] if g["n"] else 0
    top, high = max(share(g, x) for g in groups for x in range(room)), 2 * (8 if len(groups) == 1 else 4)
    lines = [f"{p['y']}{' by ' + p['group'] if p['group'] else ''}"]
    for g in groups:
        color = {(x, y): PLAIN for x in range(room) if (s := share(g, x)) for y in range(max(1, round(s / top * high)))}
        under = {(min(room - 1, int(s * room)), i): ("│", code) for s, code in _marked(p, p["start"], p["start"] + p["width"] * bins * some) for i in range(high // 2)}
        strip = _squares(color, room, high, paint, under)
        lines += [(_short(g["name"], left - 1) + " " if p["group"] and i == len(strip) - 1 else " " * left) + paint(PLAIN, "│") + row for i, row in enumerate(strip)]
    lines += _axis(_numbers(p["marks"], p["start"], p["start"] + p["width"] * bins * some), room, left, paint)
    lines.append(paint(DIM, f"highest: {top:.0%} of its group" if len(groups) > 1 else f"highest: {round(top * groups[0]['n']):,} of {groups[0]['n']:,}"))
    lines += _beyond(p["beyond"], paint)
    return lines + ([paint(DIM, f"the {p['left_out']:,} smaller groups aren't drawn")] if p["left_out"] else [])


def _bars(p: dict, width: int, paint: Callable) -> list[str]:
    if "lines" in p:
        return _line(p, width, paint)
    values = [chart.num(b["v"]) for b in p["bars"]]
    name = min(28, width // 3, max(wide(_plain(b["name"])) for b in p["bars"]))
    room = width - name - 3 - max(map(len, values))
    low, high = min(0, *(b["v"] for b in p["bars"])), max(0, *(b["v"] for b in p["bars"]))
    at = lambda v: round((v - low) / ((high - low) or 1) * 2 * room)  # half a character each
    out = [f"{p['what']} by {p['x']}"]
    for i, (b, value) in enumerate(zip(p["bars"], values)):
        first, end = sorted((at(0), at(b["v"])))
        row = "".join("█" if first <= 2 * x and 2 * x + 1 < end else "▌" if first <= 2 * x < end else "▐" if first <= 2 * x + 1 < end else " " for x in range(room)).rstrip()
        if p["left_out"] and i == len(values) // 2:
            out.append(paint(DIM, f"{p['left_out']:,} in the middle aren't drawn"))
        elif i and len(values) <= AIRY:
            out.append(" " * (name + 1) + paint(PLAIN, "│"))
        out.append(_short(b["name"], name) + " " + paint(PLAIN, "│" + row) + f" {value}")
    return out


def _legend(p: dict, names: list[str], width: int, paint: Callable) -> list[str]:
    return _folded([(c, _plain(g)) for g, c in zip(names, SERIES)], width, paint) if p["group"] else []


def _line(p: dict, width: int, paint: Callable) -> list[str]:
    title, lines, (low, high) = f"{p['what']} by {p['x']}", p["lines"], p["ends"]
    if len(lines) > 1 and _colorless(paint):
        return [f"{title}: several lines need colors, and NO_COLOR turns them off"]
    values = [v for one in lines for _, v in one["points"]]
    marks = plot.ticks(*plot.with_limits(min(values), max(values), p.get("limits")), 5)
    if p["along"] == "number":
        across = plot.ticks(low, high)
        start, end, below = across[0], across[-1], _numbers(across)
    else:
        start, end = (low, high) if high > low else (low - 1, high + 1)
        below = _dates(low, high) if p["along"] == "time" else [((i - start) / (end - start), cut(_plain(x), 12)) for i, x in enumerate(p["words"])]
    scale = _numbers(marks)
    left = max(len(said) for _, said in scale) + 1
    room, up, color = width - left - 1, 2 * HIGH, {}
    at = lambda x, y: (min(room - 1, int((x - start) / (end - start) * room)), min(up - 1, int((y - marks[0]) / (marks[-1] - marks[0]) * up)))
    for one, code in reversed(list(zip(lines, SERIES if len(lines) > 1 else (ALONE,)))):  # the first one on top
        points = [at(x, y) for x, y in one["points"]]
        for (x0, y0), (x1, y1) in zip(points, points[1:] or points):
            n = max(abs(x1 - x0), abs(y1 - y0), 1)
            for i in range(n + 1):
                color[x0 + round((x1 - x0) * i / n), y0 + round((y1 - y0) * i / n)] = code
    more = [paint(DIM, f"{p['left_out']:,} more groups aren't drawn")] if p["left_out"] else []
    return [title, *_plane(color, room, scale, below, left, paint, _marked(p, marks[0], marks[-1])), *(_legend(p, [one["name"] for one in lines], width, paint) if len(lines) > 1 else []), *more]


def _close(apart: float, far: float) -> Callable[[float], str]:
    """How to write numbers that lie this close together, so that they differ."""
    places = max(0, 2 - math.floor(math.log10(apart)))
    if places > 9 or far >= 1e12:
        return lambda v: f"{v:.10g}" if far > 1e4 * apart else chart.num(v)
    return lambda v: (s.rstrip("0").rstrip(".") if "." in (s := f"{v:,.{places}f}") else s)


def _control(p: dict, width: int, paint: Callable) -> list[str]:
    """The points in their order, each as far from the next. What lies outside is an x, so that it shows without colors too."""
    out, alone = [f"control chart of {p['y']} by {p['x']}"], len(p["panels"]) == 1
    for one in p["panels"]:
        planes, last = one["planes"], max(1, one["n"] - 1)
        phases = one.get("phases", [])
        rows = [HIGH if alone else HIGH // 2] if len(planes) == 1 else [9, 6] if alone else [7, 5]
        scales = [_control_scale(plane, high) for plane, high in zip(planes, rows)]
        left = max(len(said) for words in scales for said in words.values()) + 1
        room = width - left - 1
        for k, (plane, high, words) in enumerate(zip(planes, rows, scales)):
            tells = ("too few points to judge" if not plane["what"] else "too few to judge") if not plane["judged"] else f"{plane['out']:,} of {plane['of']:,} outside"
            tells = f"{plane['what']}: {tells}" if plane["what"] else tells
            if p["group"] and not k:
                out += [""] * (one is not p["panels"][0]) + [paint(APART if one["out"] else "", cut(_plain(one["name"]), width - len(tells) - 2)) + paint(DIM, f"  {tells}")]
            elif plane["what"] or not plane["judged"]:
                out.append(paint(DIM, cut(tells, width)))
            starts = [min(room - 1, int(ph["at"] / last * room)) for ph in phases]
            if phases and not k:
                out.append(" " * (left + 1) + "".join(_phase(p["phase"], ph, end - at, paint) for ph, at, end in zip(phases, starts, [*starts[1:], room])))
            color, under = _control_marks(plane, high, room, last, starts[1:])
            squares = _squares(color, room, 2 * high, paint, under)
            out += [f"{words.get(high - 1 - i, ''):>{left - 1}} " + paint(PLAIN, "┤" if high - 1 - i in words else "│") + row for i, row in enumerate(squares)]
        places = [(share, cut(_plain(said), 16)) for share, said in one["places"]]
        out += _axis(places if sum(wide(said) + 3 for _, said in places) <= room else places[::2], room, left, paint)
        out += [paint(DIM, cut(f"{plane['what']}{': ' * bool(plane['what'])}{plane['beyond']:,} at the edge {'lies' if plane['beyond'] == 1 else 'lie'} further out", width)) for plane in planes if plane["beyond"]]
    lines = "lines: control limits and center" if not p.get("phase") else "lines: control limits and center of each phase" if width >= 46 else "lines: limits and center of each phase"
    out.append(paint(DIM, lines))
    if any(one["out"] for one in p["panels"]):
        key = paint(APART, "x") + paint(DIM, " outside")
        out = [*out[:-1], out[-1] + "  " + key] if width >= len(lines) + 11 else [*out, key]
    if p["left_out"]:
        out.append(paint(DIM, f"{p['left_out']:,} more group{'s aren' if p['left_out'] > 1 else ' isn'}'t drawn"))
    if p["left_outside"]:
        out.append(paint(DIM, f"with points outside: {p['left_outside']:,} of them"))
    return out


def _phase(column: str, phase: dict, room: int, paint: Callable) -> str:
    """The name of a phase over its points, and its control limits, as far as there is room."""
    name = _plain(phase["name"])
    said = called if wide(called := chart.call(_plain(column), name)) < room else name if wide(name) < room else cut(name, room - 1) if room > 3 else ""
    ends = f"  {chart.num(phase['limits'][0])} to {chart.num(phase['limits'][1])}" if phase["limits"] else ""
    ends = ends if wide(said) + len(ends) < room else ""
    return said + paint(DIM, ends) + " " * (room - wide(said) - len(ends))


def _control_row(plane: dict, v: float, n: int) -> int:
    bottom, top = plane["ends"]
    return max(0, min(n - 1, int((v - bottom) / (top - bottom) * n)))


def _control_scale(plane: dict, high: int) -> dict[int, str]:
    """The numbers beside the rows: those of the limits, and others where there is room."""
    (bottom, top), limits = plane["ends"], [v for v in plane["limits"][0] if v is not None] if len(plane["limits"]) == 1 else []
    said = _close(max(limits) - min(limits) if limits else top - bottom, max(abs(bottom), abs(top)))
    words = {_control_row(plane, v, high): said(v) for v in limits}
    marks = plot.ticks(bottom, top, high // 2)
    if not limits and sum(bottom <= v <= top for v in marks) < 2:  # one number is no scale
        marks = plot.ticks(bottom, top, high)
    for mark in ([0] if not bottom and plane["what"] else []) + marks:
        if bottom <= mark <= top and not {(row := _control_row(plane, mark, high)) - 1, row, row + 1} & words.keys() or not mark and not bottom and row not in words:
            words[row] = said(mark)
    return words


def _control_marks(plane: dict, high: int, room: int, last: int, starts: list[int]) -> tuple[dict, dict]:
    """The squares of the points inside, and below them the lines and what lies outside."""
    at = lambda i: min(room - 1, int(i / last * room))
    points = [(at(i), v, far, *[None if limit is None else _control_row(plane, limit, high) for limit in plane["limits"][own[0] if own else 0]]) for i, v, far, *own in plane["points"]]
    color, under, k = {}, {}, 0
    for x in range(room):
        while k + 1 < len(points) and points[k + 1][0] <= x:
            k += 1
        same = sum(at <= x for at in starts) == sum(at <= points[k][0] for at in starts)  # a phase without points has no lines
        for y, code in zip(points[k][3:], (1, 2, 1)):
            if same and y is not None and x % code == 0:
                under[x, high - 1 - y] = ("─", PLAIN)
    for x in starts:  # where a phase begins
        under |= {(x, y): ("┊", DIM) for y in range(high)}
    for (x, v, far, low, _, top), (_, _, _, *own) in zip(points, plane["points"]):
        if not far:  # on its side of the limits, however coarse the rows
            y, (least, _, most) = _control_row(plane, v, 2 * high), plane["limits"][own[0] if own else 0]
            inside = most is not None and (least is None or least <= v) and v <= most  # too few to judge can lie outside too
            color[x, max(0 if low is None else 2 * low + 1, min(2 * top, y)) if inside else y] = ALONE
    for x, v, far, low, _, top in points:
        if far:
            y = max(_control_row(plane, v, high), top + 1) if far > 0 else min(_control_row(plane, v, high), low - 1)
            color.pop((x, 2 * y), None), color.pop((x, 2 * y + 1), None)
            under[x, high - 1 - y] = ("x", APART)
    return color, under


def _scatter(p: dict, width: int, paint: Callable) -> list[str]:
    title, several, scale = f"{p['y']} by {p['x']}", len(p["names"]) > 1, _numbers(p["marks"])
    if several and _colorless(paint):
        return [f"{title}: several groups need colors, and NO_COLOR turns them off"]
    left = max(len(said) for _, said in scale) + 1
    room = min(plot.ACROSS, width - left - 1)
    many: dict[tuple, tuple] = {}
    for x, y, n, group in p["squares"]:
        at = x * room // plot.ACROSS, y
        many[at] = max(many.get(at, (0, 0)), (n, group)) if several else (many.get(at, (0, 0))[0] + n, group)
    steps, most = [1], max(n for n, _ in many.values())
    if several:
        color = {at: (*SERIES, PLAIN)[group] for at, (_, group) in many.items()}
        key = _legend(p, p["names"], width, paint)
        key += [paint(DIM, f"grey: {p['left_out']:,} more groups")] if p["left_out"] else []
    else:
        if most >= 20 and not _colorless(paint):
            steps += [math.ceil(most ** (i / 4)) for i in range(1, 4)]
        color = {at: RAMP[sum(n >= s for s in steps) - 1] if len(steps) > 1 else ALONE for at, (n, _) in many.items()}
        key = [paint(DIM, "points per square:"), *_folded([(RAMP[i], f"{s:,} or more" if i == 3 else f"from {s:,}") for i, s in enumerate(steps)], width, paint)] if len(steps) > 1 else []
    below = _dates(*p["ends"]) if p["along"] == "time" else _numbers(p["across"])
    return [title, *_plane(color, room, scale, below, left, paint, _marked(p, p["marks"][0], p["marks"][-1])), *key, *_beyond(p["beyond"], paint)]


def _wafer(p: dict, width: int, paint: Callable) -> list[str]:
    title = f"{p['value']} by die"
    if _colorless(paint):
        return [f"{title}: the map needs colors, and NO_COLOR turns them off"]
    grid, fails = p["squares"], p["good"] is not None and not p["shares"]
    nx, ny = len(grid[0]), len(grid)
    most = max(nx, ny)
    side = min(width, most * max(1, 28 // most))  # as wide as it is high, whatever the shape of its dies
    span = lambda at, n: range(at * n // side, max(at * n // side + 1, (at + 1) * n // side))
    cells = {}
    for x in range(side):
        for y in range(side):
            if got := [grid[j][i] for i in span(x, nx) for j in span(y, ny) if grid[j][i] is not None]:
                cells[x, y] = max(got) if fails else sum(got) / len(got)
    if fails:
        good = _plain(p["good"])
        word = "fail" if good.lower() in wafer.PASSES else f"not {good}"
        color = {at: BAD if v else PLAIN for at, v in cells.items()}
        key = [(BAD, f"{cut(word, 9)}: {p['fails']:,}"), (PLAIN, f"{cut(good, 9)}: {p['dies'] - p['fails']:,}")]
        notes = [f"red if any die in it is {cut(word, 14)}"] if p["shrunk"] or side < most else []
    else:
        first, low, high, last = p["ends"]
        step = (high - low) / len(RAMP)
        say = (lambda v: f"{100 * v:.0f}%") if p["shares"] else chart.num if p["digits"] is None else lambda v: f"{v:,.{p['digits']}f}"
        color = {at: RAMP[min(4, max(0, int((v - low) / step)))] if step else RAMP[2] for at, v in cells.items()}
        key = [(RAMP[i], f"{say(low + step * i if i else first)} to {say(low + step * (i + 1) if i < 4 else last)}") for i in range(4, -1, -1)] if step else [(RAMP[2], say(low))]
        notes = ["share of dies that fail"] if p["shares"] else ["means of neighbours"] if p["shrunk"] or side < most else []
    rows = _squares(color, side, side, paint)
    notes += [f"{cut(_plain(p['x']), 24)} to the right", f"{cut(_plain(p['y']), 24)} up", "drawn round"]
    if side + 3 + max(wide(n) for n in [*notes, *(f"   {words}" for _, words in key)]) > width:  # no room beside it
        return [title, *rows, *_folded(key, width, paint), *(paint(DIM, cut(n, width)) for n in ([", ".join(notes)] if wide(", ".join(notes)) <= width else notes))]
    beside = [paint(c, "██") + " " + words for c, words in key] + [""] + [paint(DIM, n) for n in notes]
    first = max(0, (len(rows) - len(beside)) // 2)
    rows += [" " * side] * (first + len(beside) - len(rows))
    return [title] + [r + ("   " + beside[i - first] if 0 <= i - first < len(beside) else "") for i, r in enumerate(rows)]


def _heat(p: dict, width: int, paint: Callable) -> list[str]:
    """The numbers of the cells, in the color of those that are high or low. What doesn't fit side by side stands in the table."""
    say = lambda cell: f"{cell[-3]:,}" if cell[-2] is None else f"{cell[-2]:,.{p['digits']}f}"
    code = lambda t: PLAIN if t is None or abs(t) < 1 / 3 else ("1;" if abs(t) > 2 / 3 else "") + (RAMP[0] if t < 0 or not p["key"]["two"] else RAMP[3])
    cells, side = {(j, i): more for i, j, *more in p["cells"]}, {j: more for j, *more in p["side"]}
    heads = list(map(_plain, p["heads"]))
    name = min(20, max(wide(_plain(g)) for g in p["down"]))
    short = next((n for n in (7, 12, 20) if len({cut(h, n) for h in heads}) == len(heads)), 30)  # no two alike
    wides = [max(min(short, wide(h)), *(len(say(cells[j, i])) for j in range(len(p["down"])) if (j, i) in cells), 1) for i, h in enumerate(heads)]
    most, last, used = len(heads), max(3, *(len(say(c)) for c in side.values())), 0
    for i, w in enumerate(wides):
        used += w + 2
        if name + used + last + 2 > width:
            most = i
            break
    rows = [" " * name + "".join("  " + " " * (w - wide(h := cut(one, w))) + paint(DIM, h) for one, w in zip(heads[:most], wides)) + "  " + paint(DIM, "All".rjust(last))]
    for j, g in enumerate(p["down"]):
        rows.append(_short(g, name) + "".join("  " + (paint(code(cells[j, i][-1]), say(cells[j, i]).rjust(w)) if (j, i) in cells else " " * w) for i, w in enumerate(wides[:most])) + "  " + (paint(PLAIN, say(side[j]).rjust(last)) if j in side else ""))
    key = [(RAMP[0], p["key"]["low"]), (RAMP[3], p["key"]["high"])] if p["key"]["two"] else [(RAMP[0], f"up to {p['key']['high']}")]
    gone = [paint(DIM, f"{len(heads) - most:,} more columns don't fit here")] if most < len(heads) else []
    return [p["title"], *rows, *gone, *([] if _colorless(paint) else _folded(key, width, paint))]


PAINTERS = {"heatmap": _heat, "control": _control, "compare": _boxes, "wafer": _wafer, "histogram": _histogram, "bar": _bars, "line": _line, "scatter": _scatter}
