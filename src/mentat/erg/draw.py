"""Erg's charts as rows of characters for a terminal: at most WIDE columns, only block and line characters, only the terminal's 16 colors.

Tried in GNOME Terminal, VS Code, tmux, tmux over SSH and Windows Terminal: these characters stay in their columns there.
"""
from __future__ import annotations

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


def _axis(marks: list[float], room: int, left: int, paint: Callable) -> list[str]:
    """The line below a chart and its numbers."""
    foot, words, end = ["─"] * room, [" "] * room, -1
    for m in marks:
        x = min(room - 1, int((m - marks[0]) / (marks[-1] - marks[0]) * room))
        foot[x], said = "┴", chart.num(round(m, 12))
        at = max(0, min(room - len(said), x - len(said) // 2))
        if at > end:
            words[at:at + len(said)], end = said, at + len(said)
    return [" " * left + paint(PLAIN, "└" + "".join(foot)), " " * (left + 1) + paint(PLAIN, "".join(words).rstrip())]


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
    span = high - low  # one wild reading must not press all boxes flat
    marks = ticks(max(min(r["low"] for r in shown), low - span), min(max(r["high"] for r in shown), high + span))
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
    out += _axis(marks, room, name + 1, paint)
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
    rows = []
    for top in range(side - 1, -1, -2):
        row = ""
        for px in range(side):
            a, b = color.get((px, top)), color.get((px, top - 1))
            row += (" " if not a and not b else paint(a, "█") if a == b else paint(a, "▀") if not b else paint(b, "▄") if not a else paint(f"{a};{int(b) + 10}", "▀"))
        rows.append(row)
    said = [paint(c, "██") + " " + text for c, text in key]
    notes = [*notes, f"{cut(_plain(d['x']), 24)} to the right", f"{cut(_plain(d['y']), 24)} up", "drawn round"]
    if side + 3 + max(len(n) for n in [*notes, *(f"   {t}" for _, t in key)]) > WIDE:  # no room beside it
        return title + rows + ["  ".join(said), paint(DIM, ", ".join(notes))]
    beside = said + [""] + [paint(DIM, n) for n in notes]
    first = max(0, (len(rows) - len(beside)) // 2)
    rows += [" " * side] * (first + len(beside) - len(rows))
    return title + [r + ("   " + beside[i - first] if 0 <= i - first < len(beside) else "") for i, r in enumerate(rows)]


KINDS = {"compare": _boxes, "wafer": _wafer}
