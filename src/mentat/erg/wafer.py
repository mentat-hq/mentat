"""`/wafer FILE [wafer] [column]`: a wafer map by name, without the model. Which columns to take, the numbers per die, the sentences about them
and what the picture shows (draw.py paints it). Where the file leaves a choice it asks, with a command to copy.

It draws, counts and averages, and never says what is a pattern: a first version did, and called chance one on 4 of 1,200 random wafers.
A wafer is taken as round: it reaches from the first to the last die both ways, whatever the shape of its dies.
"""
from __future__ import annotations

import math
import re
import shlex
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from . import chart, columns, data, duck, spec

INNER, OUTER = 0.4, 0.85  # of the radius: what counts as the center, and from where on it's the edge
WILD = 5  # times the middle half: a die so far from it is named, since it pulls the means
SIDE = 60  # squares across a wafer
ACROSS = 1_000  # dies from one side of a wafer to the other, at most
FULL = 0.2  # of the grid of rows and columns has a die: a round wafer fills three quarters, scattered places next to nothing
PASSES = ("pass", "passed", "good", "ok")
LISTED = 12  # names in a question
USAGE = "/wafer needs a file: /wafer lots.csv, or /wafer lots.csv 3 thickness for wafer 3 and that column."
_AXIS = re.compile(r"(die|chip|pos|coord)?(x|y|col|column|row)(die|chip|pos|coord|loc|idx|index)?")
_ID = {"id", "no", "nr", "num", "number", "name", "scribe"}
_SPOT = {"die", "chip", "site", "mm", "um", "pos", "coord", "loc", "reticle", "shot", "field", "center", "abs", "rel", "stage", "wafer"}  # x and y with one of these are a place, ovl_x is a measurement
READS = ("first", "last", "all")


def plain(text: object) -> str:
    """Names and values come from the file: a line break or a code in them must not reach the terminal."""
    return "".join(ch if ch.isprintable() else " " for ch in str(text))


# ---- which columns

@dataclass
class Pick:
    """What was typed after the file: names of columns, wafers or lots, `pass=VALUE`, and which reading of a die counts."""
    path: Path
    file: str
    words: list[str]
    rest: list[str]  # names of columns, wafers and lots, in their order
    named: list[str]
    good: list[str]
    read: str

    def ask(self, question: str, *more: str) -> duck.DataError:
        """The question, and the command that answers it."""
        return duck.DataError(f"{question} For example: /wafer {shlex.join([self.file, *self.words, *more])}")


def typed(line: str, root: Path, home: Path | None = None, say: Callable[[str], None] = lambda text: None, stopped: Callable[[], bool] = lambda: False) -> chart.Answer:
    """The answer to what stands after /wafer. Raises DataError with a question or with what is wrong."""
    try:
        found = _typed(line, root, home, lambda text: say(plain(text)), stopped)
    except duck.DataError as e:
        raise duck.DataError(plain(e)) from None
    found.head, found.more, found.table = plain(found.head), [*map(plain, found.more)], [[*map(plain, r)] for r in found.table]
    return found


def _typed(line: str, root: Path, home: Path | None, say: Callable[[str], None], stopped: Callable[[], bool]) -> chart.Answer:
    try:
        words = shlex.split(line)
    except ValueError:  # an apostrophe in a name
        words = line.split()
    if not words:
        raise duck.DataError(USAGE)
    path = root / Path(words[0]).expanduser()
    table = data.table(path, home, stopped, say)
    name = _finder(table.columns)
    good = [w[5:] for w in words[1:] if w.lower().startswith("pass=")]
    reads = [w.lower() for w in words[1:] if w.lower() in READS and not name(w)]
    rest = [w for w in words[1:] if not w.lower().startswith("pass=") and w.lower() not in reads]
    pick = Pick(path, words[0], words[1:], rest, [c for w in rest if (c := name(w))], good, reads[-1] if reads else "")
    return answer(pick, table, lambda sql: duck.query(sql, table.files, stopped=stopped, say=say))


def _finder(cols: spec.Columns) -> Callable[[str], str | None]:
    low = {c.lower(): c for c in cols}
    return lambda word: word if word in cols else low.get(word.lower())


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower())


def pairs(cols: spec.Columns) -> list[tuple[str, str]]:
    """Columns whose names differ only in x and y, or col and row: die_x and die_y, DieCol and DieRow."""
    found: dict[tuple, dict[str, str]] = {}
    for c, about in cols.items():
        words = _words(c)
        at = [(i, m) for i, w in enumerate(words) if (m := _AXIS.fullmatch(w))]
        if about.kind == "number" and len(at) == 1:
            i, m = at[0]
            kind, numbers = ("xy", m[2]) if m[2] in "xy" else ("grid", "x" if m[2] in ("col", "column") else "y"), re.sub(r"\D+", " ", c)
            found.setdefault((*words[:i], m[1], kind[0], m[3], *words[i + 1:], numbers), {}).setdefault(kind[1], c)
    return [(p["x"], p["y"]) for p in found.values() if len(p) == 2]


def _place(pick: Pick, cols: spec.Columns) -> tuple[str, str]:
    """The two columns with a die's place. Those that were typed count first, then those that speak of dies."""
    able, named = pairs(cols), pick.named
    if whole := [p for p in able if {*p} <= {*named}]:
        return whole[0]
    dies = [p for p in able if re.search("die|chip", p[0].lower())]
    if len(best := dies or able) == 1:
        return best[0]
    if not able and len(named) > 1 and all(cols[c].kind == "number" for c in named[:2]):
        return named[0], named[1]
    if best:
        raise pick.ask(f"Which columns hold a die's place: {_or([f'{x} and {y}' for x, y in best])}?", *best[0])
    raise duck.DataError(f"No two columns of {pick.path.name} are named like a die's place, such as die_x and die_y. Type them after the file, x first. It has: {_list(cols)}.")


def _names(cols: spec.Columns, *words: str) -> list[str]:
    """Columns that name a wafer or a lot, such as wafer, WaferID and lot_no, not wafer_temp."""
    whole = {w + n for w in words for n in ("", *_ID)}
    return [c for c in cols if (said := {*_words(c)}) & whole and said <= whole | _ID | {"lot", "wafer"}]


def _value(pick: Pick, cols: spec.Columns, place: tuple[str, str], taken: set[str]) -> str:
    named = [c for c in pick.named if c not in place and c not in taken]
    if len(named) > 1:
        raise duck.DataError(f"One map shows one column, not {_and(named)}.")
    if named:
        if cols[named[0]].kind not in ("number", "category"):
            raise duck.DataError(f"{named[0]} is {spec._a(cols[named[0]])}. A map takes numbers, bins, or passes and fails.")
        return named[0]
    away = {*place, *taken, *(c for p in pairs(cols) for c in p if {*_words(c)} - {"x", "y", "col", "row", "column"} <= _SPOT)}
    able = [c for c, about in cols.items() if c not in away and (
        about.kind == "number" and (_bins(c) or not columns.names(c)) or about.kind == "category" and _passing(about))]
    able = [c for c in able if cols[c].different > 1 or cols[c].kind == "category"] or able
    if len(able) == 1:
        return able[0]
    if able:
        raise pick.ask(f"Which column: {_list(able)}?", able[0])
    others = [c for c in cols if c not in away and cols[c].kind in ("number", "category")]
    raise duck.DataError(f"{pick.path.name} has no column with a measurement, bins, or passes and fails." + (f" Type the one to map after the file: {_list(others)}." if others else ""))


def _passing(c: columns.Column) -> list[str]:
    """The values of a good die, if the words say it, in every spelling: PASS and Pass."""
    values = c.values or []
    return [v for v in values if v.lower() in PASSES] or [v for v in values if v.lower() == "p" and {x.lower() for x in values} <= {"p", "f"}]


def _bins(name: str) -> bool:
    """hard_bin, HBIN and SortBin, not cabin_temp or bin_size."""
    return bool(re.search(r"(^|[^a-z])(soft|hard|sort|[sh])?bin(_?(no|num|number|code|id))?($|[^a-z_])", re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower()))


def _good(pick: Pick, value: str, c: columns.Column, commonest: Callable[[], str]) -> list[str]:
    """What a good die has in this column, nothing for a measurement."""
    codes = c.kind == "category" or c.whole and (_bins(value) or {*(c.values or ["?"])} <= {"0", "1"})
    if not codes:
        if pick.good:
            raise duck.DataError(f"pass= is for bins or passes and fails, and {value} is a measurement.")
        return []
    known, good = c.values or [], []
    for word in pick.good:
        whole = [v for v in known if _same(v, word)]
        for w in [word] if whole or "," not in word else word.split(","):
            same = [v for v in known if _same(v, w)]
            if not same and (known or spec._number(w) is None):
                raise duck.DataError(f"{value} never is {w}. It has: {_list(known)}.")
            good += [v for v in same or [w] if v not in good]
    if good:
        return good
    if c.kind == "category" and (words := _passing(c)):
        return words
    if c.kind == "number" and _bins(value) and _said(commonest()) == "1":
        return ["1"]  # the usual bin of good dies, and most dies are in it; the answer says so
    raise pick.ask(f"Which {value} does a good die have: {_or(known) if known else f'{c.low} to {c.high}'}? Several go like pass=1,2.", f"pass={(known or [c.low])[0]}")


def _which(pick: Pick, dims: list[str], table: data.Table, ask: Callable) -> tuple[list[tuple], list[tuple[str, str]]]:
    """The wafers of the file that fit what was typed, and the filters that say so. `dims`: the columns that tell them apart."""
    name, typed = _finder(table.columns), []  # which columns a value may stand in, and the value
    of = {**{c.lower(): [c] for c in dims}, **{w: _names({c: table.columns[c] for c in dims}, w) or dims[:1] * (w == "wafer") for w in ("wafer", "lot", "batch") if not name(w)}}
    words = iter([*pick.rest, None])
    for word in words:
        if word is None or word.lower() not in of:
            if word and not name(word):
                typed.append((dims, word, ""))
        elif (after := next(words)) is not None:  # "lot 2" is the lot, whatever wafers are called
            typed.append((of[word.lower()], after, word))
    if not dims:
        if typed:
            raise duck.DataError(f"There is no column {typed[0][1]}, and none that names a wafer or a lot. {pick.path.name} has: {_list(table.columns)}.")
        return [()], []
    has = ask(f"SELECT DISTINCT {', '.join(f'{duck.name(c)}::VARCHAR AS c{i}' for i, c in enumerate(dims))} FROM {table.rows_sql} ORDER BY ALL LIMIT 200000")[0]
    rows, kept = [tuple(r.values()) for r in has], []
    for may, word, label in sorted(typed, key=lambda t: not t[2]):
        fit = [i for i, c in enumerate(dims) if c in may and c not in {k for k, _ in kept} and any(_same(r[i], word) for r in rows)]
        if not fit:
            some = [f"{c} has {_list(_sorted({_said(r[i]) for r in rows if r[i] is not None}))}" for i, c in enumerate(dims) if c in may and c not in {k for k, _ in kept}]
            raise duck.DataError(f"Nothing here is called {label and label + ' '}{word}" + (f": {', '.join(some)}." if some else "."))
        if len({tuple(_same(r[i], word) for r in rows) for i in fit}) > 1:
            told = [w for x in pick.words for w in ((dims[fit[0]], x) if x == word else (x,))]
            raise duck.DataError(f"Is {word} the {' or the '.join(dims[i] for i in fit)}? For example: /wafer {shlex.join([pick.file, *told])}")
        i = fit[0]
        value = next(r[i] for r in rows if _same(r[i], word))
        rows = [r for r in rows if r[i] == value]
        kept.append((dims[i], value))
    return rows, kept


def _same(value: str | None, word: str) -> bool:
    """Wafer 3 is also called 03, 3.0 and #3."""
    if value is None:
        return False
    a, b = spec._number(value), spec._number(word.lstrip("#"))
    return plain(value).lower() == word.lower() or a is not None and a == b


def _said(value: str) -> str:
    return re.sub(r"\.0+$", "", value) if spec._number(value) is not None else value


def _sorted(values: Iterable[str]) -> list[str]:
    return sorted(values, key=lambda v: (n is None, n or 0, v) if (n := spec._number(v)) is not None else (True, 0, v))


def _list(names: Iterable[str]) -> str:
    names = [" ".join(str(n).split())[:60] for n in names]
    return ", ".join(names[:LISTED]) + (f" and {len(names) - LISTED:,} more" if len(names) > LISTED else "")


def _or(names: list[str]) -> str:
    return " or ".join(names) if len(names) < 4 else _list(names)


def _and(names: list[str]) -> str:
    return " and ".join(names)


# ---- the numbers and what they say

def answer(pick: Pick, table: data.Table, ask: Callable) -> chart.Answer:
    cols, long = table.columns, table.tall
    if not any(c.kind == "number" for c in cols.values()):
        raise duck.DataError(f"{pick.path.name} has no numbers, so no places of dies.")
    x, y = place = _place(pick, cols)
    wafers, lots = _names(cols, "wafer", "wfr"), _names(cols, "lot", "batch")
    lots = [c for c in lots if c not in wafers]
    if not wafers:
        wafers = [c for c in cols if {"slot"} <= {*_words(c)} <= {"slot"} | _ID or _words(c) == ["slotid"]]
    what = [long.parameter] if long and long.sure and long.parameter not in (*wafers, *lots, *place) else []
    dims = [*wafers, *lots, *what]
    rows, kept = _which(pick, dims, table, ask)

    def one(names: list[str]) -> None:
        for i, c in enumerate(dims):
            left = _sorted({_said(r[i]) for r in rows if r[i] is not None})
            if c in names and len(left) > 1:
                raise pick.ask(f"Which {c}: {_list(left)}?", left[0])
    one([*wafers, *lots])
    blank = [c for i, c in enumerate(dims) if c in (*wafers, *lots) and any(r[i] is not None for r in rows) and any(r[i] is None for r in rows)]
    rows = [r for r in rows if all(r[dims.index(c)] is not None for c in blank)]
    value = _value(pick, cols, place, {*dims, *(long.also if long else ())})
    if what and value in long.value:
        one(what)
    good = _good(pick, value, cols[value], lambda: ask(f"SELECT mode({duck.name(value)})::VARCHAR AS m FROM {table.rows_sql}")[0][0]["m"] or "")
    where = [[c, "=", _said(v)] for c, v in kept]
    held = " AND ".join(["true", *(f"{duck.name(c)}::VARCHAR = {duck.text(v)}" for c, v in kept)])
    named = " AND ".join(f"{duck.name(c)} IS NOT NULL" for c in blank) or "true"
    v = duck.name(value)
    if cols[value].kind == "number":
        number = f"CASE WHEN {v} IN ({', '.join(str(spec._number(g)) for g in good)}) THEN 0 ELSE 1 END" if good else v
    else:
        number = f"CASE WHEN {v}::VARCHAR IN ({', '.join(map(duck.text, good))}) THEN 0 ELSE 1 END"
    usable = f"{v} IS NOT NULL" + ("" if good else f" AND abs({v}) < {columns.HUGE!r}")
    how = {"first": "arg_min({}, {})", "last": "arg_max({}, {})"}.get(pick.read, "avg({})").format(f"CASE WHEN {usable} THEN {number} END", duck.name(table.row))
    got, count = ask([f"""SELECT {duck.name(x)}::DOUBLE x, {duck.name(y)}::DOUBLE y, count(CASE WHEN {usable} THEN 1 END) n, ({how})::DOUBLE v
      FROM {table.rows_sql} WHERE {held} AND {named} AND {duck.name(x)} IS NOT NULL AND {duck.name(y)} IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2 LIMIT {ACROSS * ACROSS + 1};""",
                      f"SELECT count(*) FILTER ({named} AND {v} IS NOT NULL AND NOT ({usable}))::BIGINT far, count(*) FILTER (NOT ({named}))::BIGINT unnamed FROM {table.rows_sql} WHERE {held};"])
    across, up = _steps([r["x"] for r in got]), _steps([r["y"] for r in got])
    # every place counts for how far the wafer reaches, also one without a value: else a half-tested wafer has its center elsewhere
    places = {(across[r["x"]], up[r["y"]]): (r["x"], r["y"]) for r in got}
    wide, high = max(across.values(), default=0) + 1, max(up.values(), default=0) + 1
    if max(wide, high) > ACROSS or len(places) < len(got) or len(places) < FULL * wide * high and any(v % 1 for r in got for v in (r["x"], r["y"])):
        raise duck.DataError(f"The places in {x} and {y} don't lie in rows and columns as the dies of one wafer do, so there is no map of them.")
    got = [r for r in got if r["n"]]
    of = spec.told(where) if where else ""
    if not got:
        raise duck.DataError(f"No row has a die's place and {value}" + (f" for {of}." if of else "."))
    dies, most = {(across[r["x"]], up[r["y"]]): r["v"] for r in got}, max(r["n"] for r in got)
    if most > 1 and not pick.read:
        raise pick.ask(f"Some dies have up to {most:,} readings of {value}{'' if wafers else ', and no column names the wafer'}. Which count: the first or the last in the file, or the mean of all?", "last")
    found = _says(value, good, dies, places, (x, y))
    if most > 1:
        found.head += f" Of up to {most:,} readings per die {'their mean counts' if pick.read == 'all' else f'the {pick.read} in the file counts'}."
    if of:
        found.head = f"{of}: {found.head}"
    if far := count[0]["far"]:
        found.more.append(f"Left out: {far:,} reading{'s' * (far > 1)} too large to be real.")
    if unnamed := count[0]["unnamed"]:
        found.more.append(f"Left out: {unnamed:,} row{'s' * (unnamed > 1)} without {_or(blank)}.")
    found.plot = {"kind": "wafer", "where": of, **_plot(dies, places, good, value, x, y)}
    order = sorted(dies.values())
    low, high = order[len(order) // 4], order[-1 - len(order) // 4]
    if not good and high > low and (odd := [v for v in order if not low - WILD * (high - low) <= v <= high + WILD * (high - low)]):  # -999 for a missing one
        found.head += f" {len(odd):,} {'die lies' if len(odd) == 1 else 'dies lie'} far from the others, such as {chart.num(max(odd, key=lambda v: abs(v - low)))}, and {'counts' if len(odd) == 1 else 'count'} in every mean."
    found.more += [f"Note: {n}." for n in table.notes if n.split(": ")[0] in (x, y, value) or ": " not in n]
    return found


def _says(value: str, good: list[str], dies: dict, places: dict, place: tuple[str, str]) -> chart.Answer:
    n, whole, parts = len(dies), sum(dies.values()), {name: at for name, at in zones(dies, places, *place).items() if at}
    if not good:
        say = _digits(list(dies.values()))
        return chart.Answer(f"{value} is {say(whole / n)} on average over {n:,} die{'s' * (n > 1)}.", [["part of the map", "dies", f"mean {value}"]] + [
            [name, f"{len(at):,}", say(sum(dies[p] for p in at) / len(at))] for name, at in parts.items()])
    bad = sum(v > 0 for v in dies.values())
    if any(0 < v < 1 for v in dies.values()):
        head = f"{bad:,} of {n:,} dies failed at least once, {_share(whole, n)} of a die's readings on average."
    else:
        head = f"{bad:,} of {n:,} die{'s' * (n > 1)} fail{'s' * (n == 1)} ({_share(bad, n)}), so {_share(n - bad, n)} yield."
    return chart.Answer(f"{head} Every {value} except {' and '.join(good)} counts as a fail.", [["part of the map", "dies", "fail"]] + [
        [name, f"{len(at):,}", _share(sum(dies[p] for p in at), len(at))] for name, at in parts.items()])


def said(found: chart.Answer) -> str:
    """The answer for a terminal, its table in straight columns."""
    from ..menu import wide as cell_width  # prompt_toolkit's, which the page does without
    wide = [max(map(cell_width, column)) for column in zip(*found.table)]
    rows = [first + " " * (wide[0] - cell_width(first)) + "".join("  " + " " * (w - cell_width(c)) + c for c, w in zip(rest, wide[1:])) for first, *rest in found.table]
    return "\n\n".join(p for p in (found.head, "\n".join(rows), "\n".join(found.more)) if p)


def _share(some: float, of: int) -> str:
    return f"{100 * some / of:.1f}%"


def _steps(places: list[float]) -> dict[float, int]:
    """Counts places in dies: they may be numbered in steps of 2, or be mm such as 7.25 or, rounded, 7, 15 and 22."""
    places = sorted(set(places))
    same = (places[-1] - places[0]) * 1e-6 if places else 0  # 0.1 + 0.2 is no other place than 0.3
    gaps = [b - a for a, b in zip(places, places[1:])]
    least = min((g for g in gaps if g > same), default=1)
    small = [g for g in gaps if same < g <= 1.5 * least + same]  # rounded pitch between 2 and 3 mixes gaps of 2 and 3, while missing dies leave 2*least or more
    step = sum(small) / len(small) if small else 1
    at, out = 0, dict.fromkeys(places[:1], 0)
    for p, gap in zip(places[1:], gaps):
        at += max(1, round(gap / step)) if gap > same else 0
        out[p] = at
    return out


def zones(dies: dict, places: Iterable, x: str, y: str) -> dict[str, list]:
    """The dies of each part of a wafer that reaches over all these places."""
    xs, ys = [p[0] for p in places], [p[1] for p in places]
    cx, cy, rx, ry = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs) + 1) / 2, (max(ys) - min(ys) + 1) / 2
    far = {p: (((p[0] - cx) / rx) ** 2 + ((p[1] - cy) / ry) ** 2) ** 0.5 for p in dies}
    return {"center, inner 40%": [p for p in dies if far[p] <= INNER], "ring around it": [p for p in dies if INNER < far[p] < OUTER], "edge, outer 15%": [p for p in dies if far[p] >= OUTER],
            f"low {x} half": [p for p in dies if p[0] < cx], f"high {x} half": [p for p in dies if p[0] > cx],
            f"low {y} half": [p for p in dies if p[1] < cy], f"high {y} half": [p for p in dies if p[1] > cy]}


def digits(values: list) -> int | None:
    """How many digits after the point tell these values apart: 100.05, not 100, where they scatter by 1. None: as chart.num writes them."""
    mean = sum(values) / len(values)
    wide = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
    return max(0, 2 - math.floor(math.log10(wide))) if 1e-4 < wide < 1e6 else None


def _digits(values: list) -> Callable:
    n = digits(values)
    return chart.num if n is None else lambda v: f"{v:,.{n}f}"


def _plot(dies: dict, places: dict, good: list[str], value: str, x: str, y: str) -> dict:
    """What a picture of it shows, as plain JSON like the plots of plot.py: at most SIDE squares each way, the lowest row first."""
    across, up = (max(p[i] for p in places) + 1 for i in (0, 1))
    wide, high = min(SIDE, across), min(SIDE, up)
    cells: dict[tuple, list] = {}
    for (i, j), v in dies.items():
        cells.setdefault((i * wide // across, j * high // up), []).append(v)
    means = {at: sum(v) / len(v) for at, v in cells.items()}
    values = sorted(means.values())
    inner = values[len(values) // 20], values[-1 - len(values) // 20]
    low, top = inner if values[-1] - values[0] > 3 * (inner[1] - inner[0]) > 0 else (values[0], values[-1])  # one wild die would leave all others in one color
    places_after = digits([min(top, max(low, v)) for v in values])
    exact = (lambda v: float(f"{v:.6g}")) if places_after is None or good else lambda v: round(v, places_after + 1)
    return {"x": x, "y": y, "value": value, "good": " or ".join(good) or None, "dies": len(dies), "fails": sum(v > 0 for v in dies.values()) if good else None,
            "shrunk": max(across, up) > SIDE, "shares": bool(good) and max(across, up) > 2 * SIDE,  # so many dies in one square that nearly all would hold a fail
            "ends": [values[0], low, top, values[-1]], "digits": places_after,
            "squares": [[exact(means[i, j]) if (i, j) in means else None for i in range(wide)] for j in range(high)]}

