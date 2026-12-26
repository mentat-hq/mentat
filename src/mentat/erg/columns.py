"""What a column of a data file is: numbers and times as people and databases write them, found from text cells.

Nothing is guessed in silence: whatever could be read another way is told in a note. The computer's own time zone is never used.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from . import duck

MANY = 50  # more different values than this are no groups
_MOSTLY = 0.95  # of a column's values are numbers with decimals: the rest, such as "overload", are gaps in a measurement
_NUMBER = r"^[-+]?(\d+([.,]\d+)?|[.]\d+|\d{1,3}(,\d{3})+(\.\d+)?|\d{1,3}(\.\d{3})+,\d+)([eE][-+]?\d{1,2})?$"  # 1,234.5 and 1.234,5 too
_THOUSANDS = r"^[-+]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$"
_OFFSET = r"Z|z|UTC|GMT|[-+]\d\d(?::?\d\d)?"
_ISO = rf"^(\d{{4}}[-/]\d\d?[-/]\d\d?([ T]\d\d?:\d\d(:\d\d(\.\d+)?)?( ?({_OFFSET}))?)?|\d{{8}}T\d{{6}}({_OFFSET})?)$"
_ZONE = rf"(?::\d\d|T\d{{6}})(?:\.\d+)? ?({_OFFSET})$"
NAMES = "regexp_matches(v, '^[-+]?0\\d|^\\d+[eE]\\d+$')"  # 007 and 23E04 are names
# A cast to TIMESTAMP drops an offset without a word and one to TIMESTAMPTZ doesn't know -0500, so offsets are counted here
MACROS = f"""CREATE TEMP MACRO gap(c) AS c IS NULL OR lower(c) IN ('na','n/a','#n/a','nan','null','none','-','--','inf','+inf','-inf','infinity','-infinity');
CREATE TEMP MACRO num(c) AS TRY_CAST(CASE WHEN regexp_matches(c, '^[-+]?[0-9.]+([eE][-+]?[0-9]{{1,2}})?$') THEN c END AS DOUBLE);
CREATE TEMP MACRO big(c, comma) AS CASE WHEN regexp_matches(c, '{_NUMBER}') THEN CAST(CASE WHEN regexp_matches(c, '[.].*,')
  THEN replace(replace(c, '.', ''), ',', '.') ELSE replace(c, ',', CASE WHEN regexp_matches(c, '[.]|,.*,') THEN '' ELSE comma END) END AS DOUBLE) END;
CREATE TEMP MACRO zone(c) AS regexp_extract(c, '{_ZONE}', 1);
CREATE TEMP MACRO clock(c) AS trim(left(c, length(c) - length(zone(c))));
CREATE TEMP MACRO wall(c) AS CASE WHEN regexp_matches(c, '{_ISO}') THEN coalesce(TRY_CAST(clock(c) AS TIMESTAMP), try_strptime(clock(c), '%Y%m%dT%H%M%S')) END;
CREATE TEMP MACRO ahead(c) AS CASE WHEN regexp_matches(zone(c), '^[-+]') THEN (CASE WHEN zone(c)[1] = '-' THEN -1 ELSE 1 END)
  * (CAST(zone(c)[2:3] AS INT) * 60 + CAST('0' || replace(zone(c)[4:], ':', '') AS INT)) ELSE 0 END;
CREATE TEMP MACRO utc(c) AS wall(c) - to_minutes(ahead(c));
"""
_CLOCK = ("", " %H:%M", " %H:%M:%S", " %H:%M:%S.%f", " %I:%M %p", " %I:%M:%S %p", " %I:%M%p", " %I.%M.%S.%f %p", " %I.%M.%S %p")


@dataclass
class Column:
    kind: str  # number, time, category or text (a category with more than MANY values)
    whole: bool  # only whole numbers
    different: int
    empty: int
    low: str
    high: str
    values: list[str] | None  # all of them, for up to MANY
    zone: str = ""  # of a time, as the file says it: UTC, UTC-05:00, or nothing

    def says(self) -> str:
        """What the model reads about it."""
        gaps = f", {self.empty:,} empty" if self.empty else ""
        if self.kind == "text":
            return f"text, about {self.different:,} different{gaps}"
        if self.kind == "category":
            return f"category: {', '.join(self.values or []) or 'always empty'}{gaps}"
        return f"{'whole number' if self.whole else self.kind}, {self.low} to {self.high}{f' {self.zone}' if self.zone else ''}{gaps}"


def short(value: str | None, kind: str, whole: bool) -> str:
    if value is None:
        return ""
    if kind == "number":
        return value if whole else f"{float(value):.0f}" if 1e6 <= abs(float(value)) < 1e15 else f"{float(value):.6g}"
    return value.removesuffix(" 00:00:00")


def parts(expressions: Iterable[str], most: int = 60_000) -> list[str]:
    """Joined by commas, as many together as one SQL statement holds."""
    found, size = [[]], 0
    for e in expressions:
        size += len(e.encode()) + 1
        if size > most and found[-1]:
            found.append([])
            size = len(e.encode())
        found[-1].append(e)
    return [",".join(p) for p in found if p]


def each(cols: Iterable[str], source: str, ask: Callable, *what: str) -> dict[str, list]:
    """For each column what these aggregates say about its cells as text, v; empty cells are left out. One pass over the file, however many columns."""
    found = {}
    for part in parts(map(duck.name, cols)):
        sql = f"SELECT n, {', '.join(f'({w}) a{i}' for i, w in enumerate(what))} FROM (UNPIVOT (SELECT CAST(COLUMNS(*) AS VARCHAR) FROM (SELECT {part} FROM {source})) ON COLUMNS(*) INTO NAME n VALUE v) GROUP BY n"
        found |= {row["n"]: [row[f"a{i}"] for i in range(len(what))] for row in ask([MACROS, sql])[0]}
    return found


def read(names: list[str], source: str, european: bool, ask: Callable) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """For columns of text cells: the SQL that makes each what it is (none for text), the zone of times, and notes on what was decided."""
    fixes, zones, notes, odd = {}, {}, [], {}
    first = each(names, source, ask, "count(*) FILTER (NOT gap(v))", "count(num(v))", "count(*) FILTER (regexp_matches(v, '[.eE]') OR (num(v) IS NOT NULL AND TRY_CAST(v AS BIGINT) IS NULL))",
                 f"count(*) FILTER ({NAMES})", "any_value(v) FILTER (NOT gap(v) AND (num(v) IS NULL OR (TRY_CAST(v AS BIGINT) IS NULL AND NOT regexp_matches(v, '[.eE]'))))")
    for c in names:
        full, numbers, decimals, named, other = first.get(c, (0,) * 5)
        if full and numbers < full:
            odd[c] = other
        elif full and other:  # whole, but too long for a number: a serial
            continue
        elif full and named and named < full / 20:
            notes.append((c, f"{named:,} of {full:,} numbers look like names, such as 007 or 23E04, so it stays text"))
        elif full and not named:
            fixes[c] = f"num({duck.name(c)})" if decimals else f"TRY_CAST({duck.name(c)} AS BIGINT)"
    _numbers(list(odd), source, european, ask, fixes, notes)
    _times({c: v for c, v in odd.items() if c not in fixes}, source, european, ask, fixes, zones, notes)
    place = {c: i for i, c in enumerate(names)}
    return fixes, zones, [f"{c}: {said}" for c, said in sorted(notes, key=lambda note: place[note[0]])]


def _numbers(cols: list[str], source: str, european: bool, ask: Callable, fixes: dict, notes: list) -> None:
    """Numbers with a comma, and measurements with a word between them."""
    match = f"regexp_matches(v, '{_NUMBER}')"
    for c, (full, numbers, commas, points, thousands, zeros, word) in each(
            cols, source, ask, "count(*) FILTER (NOT gap(v))", f"count(*) FILTER ({match})", f"count(*) FILTER ({match} AND contains(v, ','))", f"count(*) FILTER ({match} AND regexp_matches(v, '[.,]'))",
            f"count(*) FILTER (regexp_matches(v, '{_THOUSANDS}'))", f"count(*) FILTER ({NAMES})", f"any_value(v) FILTER (NOT gap(v) AND NOT {match})").items():
        if not numbers or numbers < _MOSTLY * full or zeros:
            continue
        words = f"{full - numbers:,} of {full:,} values are no numbers, such as {str(word)[:30]!r}"
        if numbers < full and not points:  # may be names, such as 1207 and 1207A
            notes.append((c, f"{words}, so it stays text"))
            continue
        point = european or thousands < commas
        fixes[c] = f"big({duck.name(c)}, '{'.' if point else ''}')"
        if commas:
            notes.append((c, f"a comma was read as {'the decimal point' if point else 'thousands'}"))
        if numbers < full:
            notes.append((c, f"{words}, and count as empty"))


def _times(cols: dict[str, str], source: str, european: bool, ask: Callable, fixes: dict, zones: dict, notes: list) -> None:
    """Dates and times. All times of a file stand on one clock: the one they show if all their offsets are the same, else UTC."""
    offsets, timed = {}, []
    for c, (full, iso, clock, zoned, low, high) in each(
            [c for c, v in cols.items() if re.match(r"\d{4}[-/]\d\d?[-/]\d\d?(?!\d)|\d{8}T", v)], source, ask, "count(*) FILTER (NOT gap(v))", "count(wall(v))", "count(*) FILTER (wall(v) != CAST(wall(v) AS DATE) OR contains(v, ':'))",
            "count(*) FILTER (wall(v) IS NOT NULL AND zone(v) != '')", "min(ahead(v)) FILTER (zone(v) != '')", "max(ahead(v)) FILTER (zone(v) != '')").items():
        if iso != full:
            notes.append((c, f"{full - iso:,} of {full:,} values are no times that mentat can read, so it stays text"))
            continue
        if zoned not in (0, full):
            notes.append((c, "some of its times have a time zone and some have none, so it stays text"))
            continue
        fixes[c] = f"wall({duck.name(c)})" if clock else f"CAST(wall({duck.name(c)}) AS DATE)"
        timed += [c] if clock else []
        if zoned:
            offsets[c] = low, high
    elsewhere = any(o for both in offsets.values() for o in both)
    shared = {o for both in offsets.values() for o in both}
    if elsewhere and len(shared) > 1:
        notes += [(c, "its times have no zone, but those of another column were turned into UTC, so the two can't be compared") for c in timed if c not in offsets]
    for c, (low, high) in offsets.items():
        zones[c] = _zone(low) if len(shared) == 1 else "UTC"
        if len(shared) > 1:
            fixes[c] = f"utc({duck.name(c)})"
            if low != high:
                notes.append((c, f"its times have the offsets {_zone(low)} and {_zone(high)}{' (summer time)' if high - low == 60 else ''}, so they are shown in UTC"))
            elif low:
                notes.append((c, f"its times are at {_zone(low)} and those of another column aren't, so they are shown in UTC"))
        if low == high == 0:
            notes.append((c, "the file marks its times as UTC. Some databases do that to local times too"))
    for c, seen in cols.items():
        if not (ways := _formats(seen, european)):
            continue
        read = {how: _parse("v", f) for how, f in ways.items()}
        full, *tried = each([c], source, ask, "count(*) FILTER (NOT gap(v))", *(f"[count({x}), date_diff('day', min({x}), max({x})), count(*) FILTER ({x} != CAST({x} AS DATE))]" for x in read.values()))[c]
        fits = sorted((days, i, how, clock) for i, (how, (n, days, clock)) in enumerate(zip(ways, tried)) if n == full)
        if not fits:
            notes.append((c, f"{full - max(t[0] for t in tried):,} of {full:,} values are no dates that mentat can read, so it stays text"))
            continue
        _, _, how, clock = fits[0]  # where two fit, the one with the shorter span: 01/02 to 12/02 is a week and a half, not a year
        sql = _parse(duck.name(c), ways[how])
        fixes[c] = sql if clock else f"CAST({sql} AS DATE)"
        notes.append((c, f"read as {how}" + (f". It could also be {fits[1][2]}" if len(fits) > 1 else "")))


def _zone(minutes: int) -> str:
    return f"UTC{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02}:{abs(minutes) % 60:02}" if minutes else "UTC"


def _parse(cell: str, formats: list[str]) -> str:
    return f"try_strptime(regexp_replace({cell}, '\\s+', ' ', 'g'), [{', '.join(map(duck.text, formats))}])"


def _formats(seen: str, european: bool) -> dict[str, list[str]]:
    """The ways to read a date that isn't year first, the likelier one first."""
    if m := re.match(r"\d{1,2}([./-])\d{1,2}\1(\d{4}|\d\d)\b", seen):
        year = "%Y" if len(m[2]) == 4 else "%y"
        ways = {"day, month, year": f"%d{m[1]}%m{m[1]}{year}", "month, day, year": f"%m{m[1]}%d{m[1]}{year}"}
        if m[1] != "." and not european:
            ways = dict(reversed(ways.items()))
    elif m := re.match(r"\d{1,2}([ -])[A-Za-z]{3}\1(\d{4}|\d\d)\b", seen):  # 26-DEC-26, as Oracle writes it
        ways = {"day, month, year": f"%d{m[1]}%b{m[1]}{'%Y' if len(m[2]) == 4 else '%y'}"}
    elif re.match(r"[A-Za-z]{3} +\d{1,2},? +\d{4}\b", seen):  # Dec 26 2026  1:45AM, as SQL Server prints it
        ways = {"month, day, year": "%b %d, %Y" if "," in seen else "%b %d %Y"}
    else:
        return {}
    return {how: [date + clock for clock in _CLOCK] for how, date in ways.items()}
