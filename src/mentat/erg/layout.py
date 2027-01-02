"""What the columns of a process table mean: which are steps with their tools, which are measurements, which date belongs to
which step, and what counts as one unit (a batch, a lot, or simply a row).

Names decide which date goes with which step, the data can only rule a pair out. When two would fit, `question` holds one
short question, and until it is answered those steps go by the date of the whole row.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from . import columns, duck
from .columns import MANY
from .data import Table
from .jmp import MARK

_DATE = {"date", "time", "dt", "ts", "timestamp", "datetime", "day", "at", "on"}
ROLE = {"tool", "tools", "eqp", "equipment", "machine", "chamber", "recipe", "id", "name", "entity", "operator", "used"}
START = {"in", "start", "started", "begin", "from"}
END = {"out", "end", "ended", "finish", "finished", "stop", "to"}
_MEASURED = {"meas", "measure", "measured", "measurement", "test", "tested", "result", "sample", "sampled", "value", "val"}
_BUSINESS = {"created", "updated", "modified", "inserted", "loaded", "released", "received", "shipped", "packed", "delivered", "planned", "due", "ordered", "expiry", "expires", "expired"}  # dates of the whole row
_CALENDAR = {"day", "week", "month", "quarter", "year", "hour", "shift"}
_WORD = re.compile(r"[^\W\d_]+|\d+")
UNIT = 1.5  # readings per unit at least, else every row is its own
_ANYWAY = 0.9  # a column that so many groups of rows picked at random would share says nothing about a unit


@dataclass
class Layout:
    unit: str | None  # the column that names what was processed as one, or None: each row
    units: int
    steps: list[str]  # text columns with 2 to MANY values, or one and gaps: tools, machines, material lots
    numbers: list[str]
    dates: dict[str, str]  # step or number: the date it goes by
    row_date: str | None  # the date of the whole row
    split: list[str] = field(default_factory=list)  # steps that differ inside one unit, not searched
    coded: list[str] = field(default_factory=list)  # of the numbers: whole ones with few values, such as press 1 to 5, or settings such as 3.3 V. Searched as tools too
    names: list[str] = field(default_factory=list)  # text with more than MANY values, not searched
    averaged: list[str] = field(default_factory=list)  # whole numbers that differ inside one unit, so their mean is searched
    repeats: str = ""  # a name that stands on several rows and wasn't taken as the unit
    question: str = ""

    def says(self) -> str:
        """The lines that a model reads about it."""
        said = [f"{self.units:,} units, one per {self.unit}" if self.unit else "each row counts as one unit"]
        if with_date := [s for s in self.steps if s in self.dates and s not in self.split]:
            said.append("steps with their date: " + _short([f"{s} ({self.dates[s]})" for s in with_date]))
        if bare := [s for s in self.steps if s not in self.dates and s not in self.split]:
            said.append(f"steps without a date of their own{f', they go by {self.row_date}' if self.row_date else ''}: " + _short(bare))
        if self.numbers:
            said.append("numbers: " + _short([f"{n} ({self.dates[n]})" if n in self.dates else n for n in self.numbers]))
        if self.split:
            said.append(f"not searched, they differ inside one {self.unit}: " + _short(self.split))
        if self.names:
            said.append(f"not searched, more than {MANY} different values: " + _short(self.names))
        return "\n".join(said)


def _short(names: list[str], most: int = 12) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most:,} more" if len(names) > most else "")


def words(name: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(re.sub(r"([a-z])([A-Z])", r"\1 \2", name))]


def key(name: str) -> tuple[tuple[str, ...], str]:
    """What a name is about, without the words for date, tool and start or end; and which of the two it is."""
    said = words(name)
    side = "end" if END & set(said) else "start" if START & set(said) else ""
    return tuple(w.lstrip("0") or "0" if w.isdigit() else w for w in said if w not in _DATE | ROLE | START | END), side


def _stem(words: tuple[str, ...]) -> tuple[str, ...]:
    """MIXED_AT is about the MIXER, "dried at" about the dryer."""
    return tuple(re.sub(r"(?<=\w{3})((ed|er|or|ing|ion|e)(?=(ed|er|or|ing|ion|e)*$))+$", "", re.sub("i(ed|er|es)$", "y", w)) for w in words)


def pair(order: list[str], steps: list[str], numbers: list[str], dates: list[str], answered: str = "") -> tuple[dict[str, str], str | None, str]:
    """Which date each step and number goes by, the date of the whole row, and the question if names leave two open.
    `order` is all columns as they stand in the file; `answered` is "step", "measurement" or "neither"."""
    keys = {c: key(c)[0] for c in [*steps, *numbers, *dates]}
    found, row, open_ = {}, [], []
    stems = {c: _stem(k) for c, k in keys.items()}
    same = {d: [c for c in [*steps, *numbers] if keys[c] == keys[d] and keys[d]] or [c for c in steps if stems[c] == stems[d] and keys[d] and not set(keys[d]) <= _MEASURED] for d in dates}
    for d in sorted(dates, key=lambda d: (not same[d], {"end": 0, "": 1, "start": 2}[key(d)[1]])):  # the same name first, the end of a step before its start
        k = keys[d]
        fits = same[d] or [c for c in [*steps, *numbers] if len(k) == 1 and k[0].isdigit() and keys[c][-1:] == k]
        if not k or not fits and set(k) <= _MEASURED:
            row.append(d)
        elif not same[d] and {c in steps for c in fits} == {True, False}:  # date 1 beside step 1 and measurement 1
            i = order.index(d)
            near = [c for c in fits if abs(order.index(c) - i) == 1]
            if answered in ("step", "measurement"):
                fits = [c for c in fits if (c in steps) == (answered == "step")]
            elif near and len({c in steps for c in near}) == 1:
                fits = [c for c in fits if (c in steps) == (near[0] in steps)]
            else:
                if not answered:
                    open_.append((d, next(c for c in fits if c in steps), next(c for c in fits if c in numbers)))
                fits = []
        for c in fits:
            found.setdefault(c, d)
    apart = {order.index(d) - order.index(c) for c, d in found.items()}
    if len(found) > 1 and len(apart) == 1 and set(found) <= set(steps) and not open_:  # MIXER, MIXED_AT, COATER, COATED_AT, RACK, FORMED_AT: every step has its date beside it
        for d in dates:
            c = order[at] if 0 <= (at := order.index(d) - min(apart)) < len(order) else None
            if d not in found.values() and d not in row and not _BUSINESS & set(keys[d]) and c in steps and c not in found and keys[c]:
                found[c] = d
    question = ""
    if open_:
        d, step, number = open_[0]
        more = f" The answer is used for {open_[1][0]}{f' to {open_[-1][0]}' if len(open_) > 2 else ''} too." if len(open_) > 1 else ""
        question = f'Is "{d}" the time of "{step}" or of "{number}"?{more}'
    return found, row[0] if row else dates[0] if len(dates) == 1 else None, question


def read(table: Table, ask: Callable, answered: str = "") -> Layout:
    """The layout of this file. `ask` runs SQL on it."""
    of = table.columns
    names = [c for c, about in of.items() if c != MARK and about.different + (about.kind == "category" and about.different > 0 and about.empty > 0) > 1]  # "yes" or nothing tells two apart
    steps = [c for c in names if of[c].kind == "category"]
    dates = [c for c in names if of[c].kind == "time"]
    numbers = [c for c in names if of[c].kind == "number"]
    coded = [n for n in numbers if of[n].different <= MANY and (of[n].jmp in ("ordinal", "nominal") or (of[n].whole or of[n].unit and not of[n].jmp) and not _MEASURED & set(key(n)[0]))]
    unit, units, split, repeats = _unit(table, steps, coded, ask)
    if unit:
        steps, numbers = [s for s in steps if s != unit], [n for n in numbers if n != unit]
    averaged = [n for n in coded if n in split]
    split = [s for s in split if s not in coded]
    coded = [n for n in coded if n != unit and n not in averaged]
    many = [c for c, about in of.items() if not unit and about.kind in ("text", "category") and about.different > MANY and table.rows / about.different >= UNIT]
    found, row, question = pair(list(of), steps + coded, [n for n in numbers if n not in coded], dates, answered)
    pairs = list(found.items())
    empty = {}
    for part in columns.parts(f"[count({duck.name(c)}) FILTER ({duck.name(d)} IS NULL), count({duck.name(c)})] AS p{i}" for i, (c, d) in enumerate(pairs)):
        empty |= ask(f"SELECT {part} FROM {table.rows_sql}")[0][0]
    for i, (c, _) in enumerate(pairs):
        without, full = empty[f"p{i}"]
        if without > full / 2:  # most rows have the tool but not the date, so they don't belong together
            del found[c]
    return Layout(unit, units, steps, numbers, found, row, split, coded, [c for c in names if of[c].kind == "text" and c != unit], averaged, repeats or max(many, key=lambda c: of[c].different, default=""), question)


def _unit(table: Table, steps: list[str], coded: list[str], ask: Callable) -> tuple[str | None, int, list[str], str]:
    """The coarsest name inside which nearly all steps stay the same, and which columns don't. If there is none, one inside which some do. The readings of one unit resemble
    each other, so they count once. Numbers that may be names have no say in it, since a tablet's number differs inside a batch.
    Only where all tools are numbers they are asked, and then fewer than half of them may differ. A week isn't a lot.
    A whole number whose name doesn't say that it names something may be a sensor: only columns that chance wouldn't keep the same have a say in it,
    and its rows have to stand together. Where some tools are text, they may also lie apart if the tools don't go by its size."""
    ids = [c for c, about in table.columns.items() if (about.kind != "time" and about.kind != "number" or about.whole)
           and about.different >= 20 and table.rows / about.different >= UNIT]
    told, part = (steps, 1 / 5) if steps else ([c for c in coded if not _CALENDAR & set(words(c))], 0.49)
    if not steps:
        ids = [c for c in ids if not _CALENDAR & set(words(c))]
    some_stay, usual = "", {}
    told = told[::max(1, len(told) // 200)]
    for c in sorted(ids, key=lambda c: table.columns[c].different)[:12]:
        few = [s for s in told if s != c]  # 200 steps tell it as well as 5,000
        if bare := table.columns[c].kind == "number" and not columns.names(c):
            usual = usual or _usual(table, told, ask)
            size = (table.rows - table.columns[c].empty) / table.columns[c].different
            few = [s for s in few if usual[s] ** (size * (1 - table.columns[s].empty / table.rows)) < _ANYWAY]
        others = few + [s for s in [*steps, *coded] if s != c and s not in few]
        units, differ = 0, []
        for i in [*range(0, len(few), 100), *range(len(few), len(others), 100)]:
            if i == len(few) and len(differ) > len(few) * part:
                break
            some = [duck.name(s) for s in others[i:min(i + 100, len(few)) if i < len(few) else i + 100]]
            row = ask(f"""SELECT count(*) units, [{", ".join(f"avg((lo{j} = hi{j})::INT)" for j in range(len(some)))}] same
              FROM (SELECT {", ".join(f"min({s}) lo{j}, max({s}) hi{j}" for j, s in enumerate(some))} FROM {table.rows_sql} WHERE {duck.name(c)} IS NOT NULL GROUP BY {duck.name(c)})""")[0][0]
            units, differ = row["units"], differ + [s for s, same in zip(others[i:], row["same"]) if (same or 0) < 0.99]
        if few and len(set(differ) & set(few)) <= len(few) * part:
            if bare and not (_together(table, c, ask) or steps and not _by_size(table, c, [s for s in few if s not in differ], ask)):
                some_stay = some_stay or c
                continue
            return c, units, differ, ""
        some_stay = some_stay or (c if set(few) - set(differ) else "")
    return None, table.rows, [], some_stay


def _usual(table: Table, names: list[str], ask: Callable) -> dict[str, float]:
    """How much of each column is its most frequent value."""
    of = {}
    for part in columns.parts(f"list_max(map_values(histogram({duck.name(s)}))) / count({duck.name(s)}) AS u{i}" for i, s in enumerate(names)):
        of |= ask(f"SELECT {part} FROM {table.rows_sql}")[0][0]
    return {s: of[f"u{i}"] or 1 for i, s in enumerate(names)}


def _together(table: Table, c: str, ask: Callable) -> bool:
    """Whether the rows of one value mostly follow each other in the file: a lot's do, a sensor's readings jump about."""
    sql = f"SELECT {duck.name(c)} c, lag({duck.name(c)}) OVER (ORDER BY {duck.name(table.row)}) before FROM {table.rows_sql} WHERE {duck.name(c)} IS NOT NULL"
    about = table.columns[c]
    return ask(f"SELECT avg((c <> before)::INT) jumps FROM ({sql})")[0][0]["jumps"] < (1 + about.different / (table.rows - about.empty)) / 2  # small lots change often too


def _by_size(table: Table, c: str, steps: list[str], ask: Callable) -> bool:
    """Whether the tools change only where the numbers make their widest jumps: a pressure around the set point of each recipe does that. Lots don't, also when a tool keeps
    several in a row, and taking such a lot for a sensor would make each of its rows evidence of its own."""
    sql = f"SELECT {duck.name(c)} c, [{', '.join(f'min({duck.name(s)})' for s in steps)}] s FROM {table.rows_sql} WHERE {duck.name(c)} IS NOT NULL GROUP BY 1"
    sql = f"SELECT c - lag(c) OVER (ORDER BY c) jump, s IS DISTINCT FROM lag(s) OVER (ORDER BY c) moved FROM ({sql})"
    return bool(ask(f"SELECT min(jump) FILTER (moved) > max(jump) FILTER (NOT moved) wide FROM ({sql}) WHERE jump IS NOT NULL")[0][0]["wide"])
