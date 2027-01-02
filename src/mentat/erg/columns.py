"""What a column of a data file is: numbers and times as people and databases write them, found from text cells.

Nothing is guessed in silence: whatever could be read another way is told in a note. The computer's own time zone is never used.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from decimal import Decimal

from . import duck

HUGE = 1e60  # a number this far from 0 stands for "no value" or is broken, and the sums of its powers are more than a float holds
MANY = 53  # more different values than this are no groups; a year can have 53 weeks
_MOSTLY = 0.95  # of a column's values are numbers or dates: the rest, such as "overload" or "pending", are gaps
_NUMBER = r"^[-+]?(\d+([.,]\d+)?|[.]\d+|\d{1,3}(,\d{3})+(\.\d+)?|\d{1,3}(\.\d{3})+,\d+)([eE][-+]?\d{1,2})?$"  # 1,234.5 and 1.234,5 too
_THOUSANDS = r"^[-+]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$"
_OFFSET = r"Z|z|UTC|GMT|[-+]\d\d(?::?\d\d)?"
_ISO = rf"^(\d{{4}}[-/]\d\d?[-/]\d\d?([ T]\d\d?:\d\d(:\d\d(\.\d+)?)?( ?({_OFFSET}))?)?|\d{{8}}T\d{{6}}({_OFFSET})?)$"
_ZONE = rf"(?::\d\d|T\d{{6}})(?:\.\d+)? ?({_OFFSET})$"
_PLAIN = r"^(#[A-Z0/]+[!?]?|[^0-9]+)$"  # error and #DIV/0!, but not 1207A or >1000
_UNITED = r"^([-+]?[0-9.][0-9.,]*(?:[eE][-+]?[0-9]{1,2})?)( ?)([^0-9 .,].{0,14})$"
_ABOUT = r"^[<>~=≤≥±$€£¥]{1,2} ?[-+]?\d[\d.,]*$"  # <0.1 and $12.50
_YEAR = r"(199\d|20\d\d|2100)"
_WEEK, _MONTH, _QUARTER = rf"^{_YEAR}[- ]?(?:[KCWkcw]?[Ww]|[Ww]k)-?(\d\d?)$", rf"^{_YEAR}[-/](\d\d)$", rf"^{_YEAR}[- ]?[Qq]([1-4])$"
_ISO_LIKE = r"^(\d{4}[-/]\d\d?[-/]\d|\d{8}T)"
_OTHER_DATE = r"^(\d\d?[./ -](\d\d?|[A-Za-z]{3})[./ -]\d\d|[A-Za-z]{3} +\d\d?,? +\d{4})"
_NO_VALUE = r"^(#.*|err(or)?|overload|over|under|missing|unknown|invalid|void|empty|blank|tbd|n\.a\.?|not .*|no .*|bad|\?+|\*+|\.+|x+)$"  # words for a reading that isn't there
_ONE = r"(da|[fpnuµμmcdkMGT])?(V|A|W|Ω|[Oo]hms?|F|H|s|m|g|Pa|Hz|N|J|[lL]|K|S|T|eV|mol|bar|C)|[Vv]olts?|[Aa]mps?|°?[CF]|deg ?[CFK]?|%|percent|pct|ppm|ppb|psi|PSI|MPA|in|inch|mil|Å|[aA]ng(strom)?|min|h|hr|rpm|RPM|dB|dBm|IU|counts?|v|a|nM|sec"
UNIT = re.compile(rf"({_ONE})([/*·.^ -]?({_ONE}|sq|\d|²|³))*")
_CALENDAR = {"week": {"week", "wk", "kw", "ww", "cw", "woche", "yyyyww", "yearweek", "yyyywk"}, "month": {"month", "mon", "mth", "monat", "yyyymm", "yearmonth"}, "year": {"year", "yr", "jahr"},
             "": {"date", "datum", "period"}}
_ALONE = {"kw", "cw", "mon"}  # power_kw is no week
JOINED = re.compile(r"(?<![a-z])(lot|batch|wafer|part|job|order|serial|run)(id|no|nr|num)(?![a-z])", re.IGNORECASE)  # LOTID
NAMING = {"lot", "lots", "batch", "id", "no", "nr", "num", "number", "serial", "sn", "order", "wafer", "part", "code", "key", "item", "job", "run"}  # 20261102 is then a name made from a date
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
CREATE TEMP MACRO stem(c) AS regexp_extract(c, '{_UNITED}', 1);
CREATE TEMP MACRO monday(y, w) AS CASE WHEN w BETWEEN 1 AND 53 AND isoyear(date_trunc('week', make_date(y, 1, 4)) + to_days(7 * (w - 1))) = y THEN CAST(date_trunc('week', make_date(y, 1, 4)) + to_days(7 * (w - 1)) AS DATE) END;
CREATE TEMP MACRO of_week(c) AS monday(TRY_CAST(regexp_extract(c, '{_WEEK}', 1) AS INT), TRY_CAST(regexp_extract(c, '{_WEEK}', 2) AS INT));
CREATE TEMP MACRO of_month(c) AS CASE WHEN regexp_matches(c, '{_MONTH}') THEN CAST(try_strptime(c[1:4] || c[6:7], '%Y%m') AS DATE) END;
CREATE TEMP MACRO of_quarter(c) AS CASE WHEN regexp_matches(c, '{_QUARTER}') THEN make_date(CAST(c[1:4] AS INT), 3 * CAST(right(c, 1) AS INT) - 2, 1) END;
"""
_CLOCK = ("", " %H:%M", " %H:%M:%S", " %H:%M:%S.%f", " %I:%M %p", " %I:%M:%S %p", " %I:%M%p", " %I.%M.%S.%f %p", " %I.%M.%S %p")


FEW = 12
RANKS = [[set(rank.split("/")) for rank in words.split()] for words in (
    "very_low low/lo medium/med/mid high/hi very_high", "mon/monday tue/tues/tuesday wed/weds/wednesday thu/thur/thurs/thursday fri/friday sat/saturday sun/sunday",
    "jan/january feb/february mar/march apr/april may jun/june jul/july aug/august sep/sept/september oct/october nov/november dec/december", "q1 q2 q3 q4")]


def in_order(values: list[str]) -> tuple[list[str], bool]:
    """Step 2 before Step 10; low, medium, high where all words belong to one such row and three ranks or more occur. That is then said to be an order."""
    said = {v: v.strip().lower().replace(" ", "_") for v in values}
    sizes = {v: re.fullmatch(r"(?:(\d?)(x+))?(s|small|m|medium|l|large)", word) for v, word in said.items()}
    if all(sizes.values()):  # 3XL is XXXL
        at = {v: {"s": -1, "m": 0, "l": 1}[m[3][0]] * (1 + int(m[1] or len(m[2] or ""))) for v, m in sizes.items()}
        if len(set(at.values())) >= 3:
            return sorted(values, key=lambda v: (at[v], v)), True
    for ranks in RANKS:
        at = {v: next((i for i, rank in enumerate(ranks) if word in rank), -1) for v, word in said.items()}
        if len(set(at.values())) >= 3 and -1 not in at.values():
            return sorted(values, key=lambda v: (at[v], v)), True
    return sorted(values, key=lambda v: ([(0, int(part), "") if part.isdecimal() else (1, 0, part.lower()) for part in re.split(r"(\d+)", v) if part], v)), False


def exact(text: str) -> int | float | str:
    """A number of the file as the value of a filter. A long serial number stays text, which spec.rows compares exactly: a float, and the page's own numbers, would round it."""
    n = Decimal(text)
    if not n.is_finite() or n != n.to_integral_value():
        return float(text)
    return int(n) if abs(n) < 2**53 else str(int(n)) if abs(n) < 10**38 else float(text)  # no whole number type of a database has more digits


def order(about: Column, values: list) -> list:
    """Low before high and Step 2 before Step 10. A filter that leaves two words of a known order doesn't change it."""
    values = list(dict.fromkeys(values))
    if about.kind == "number":
        return sorted(values, key=lambda v: (float(v), Decimal(v)))  # as floats two long serial numbers can be the same
    at = {re.sub(r"\s+", " ", v)[:60]: i for i, v in enumerate(about.values or [])}
    rest = {v: i for i, v in enumerate(in_order([str(v) for v in values])[0])}
    return sorted(values, key=lambda v: (at.get(re.sub(r"\s+", " ", str(v))[:60], len(at)), rest[str(v)]))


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
    unit: str = ""  # that stood behind each number
    per: str = ""  # week, month or quarter, if its dates only name one: each stands for its first day
    ranked: bool = False  # its words have a known order, which `values` follow
    jmp: str = ""  # what JMP calls it: numbers that are ordinal or nominal there are groups. "continuous" says little, since every number starts as that
    elsewhere = ()  # no field: see Part

    @property
    def use(self) -> str:
        """What a chart can do with it: measured numbers have means and fitted lines, groups one box each. Up to FEW whole numbers are groups in their order."""
        if self.kind == "number":
            return "ordered" if self.whole and self.different <= FEW else "measured"
        return "date" if self.kind == "time" else "ordered" if self.ranked else "unordered"

    def says(self) -> str:
        """What the model reads about it."""
        gaps = (f", {self.empty:,} empty" if self.empty else "") + (f", {self.jmp} in JMP" if self.jmp in ("ordinal", "nominal") and self.kind == "number" else "")
        if self.kind == "text":
            return f"text, about {self.different:,} different{gaps}"
        if self.kind == "category":
            return f"category: {', '.join(self.values or []) or 'always empty'}{gaps}"
        return f"{'whole number' if self.whole else self.kind}{f' by {self.per}' if self.per else ''}, {self.low} to {self.high}{f' {self.zone or self.unit}' if self.zone or self.unit else ''}{gaps}"


@dataclass
class Part(Column):
    """A column as some of a file's rows hold it, such as those of one parameter."""
    elsewhere: tuple[str, ...] = ()  # the values that only the other rows have, for a filter may name them too


def held(known: dict[str, Column], rows: str, n: int, ask: Callable) -> dict[str, Column]:
    """These columns, counted in `rows`. What a column is stays as the file says it, and so do the ends of a time, since "the last 30 days" count from the file's newest."""
    asks = [f"{{'full': count({c}), 'low': min({c})::VARCHAR, 'high': max({c})::VARCHAR, 'different': approx_count_distinct({c}), 'values': {f'list(DISTINCT CAST({c} AS VARCHAR)) FILTER ({c} IS NOT NULL)' if about.values is not None else 'NULL'}}} AS {c}"
            for c, about in zip(map(duck.name, known), known.values())]
    got, found = {k: v for part in parts(asks) for k, v in ask(f"SELECT {part} FROM {rows}")[0][0].items()}, {}
    for name, c in known.items():
        r, plain = got[name], lambda x, whole=c.whole and c.kind == "number": str(int(Decimal(x))) if whole else x
        values = sorted({plain(x) for x in r["values"] or []}, key=Decimal if c.kind == "number" else (c.values or []).index) if c.values is not None else None
        ends = [short(plain(x), "number", c.whole) if x is not None else "" for x in (r["low"], r["high"])] if c.kind == "number" else [c.low, c.high] if c.kind == "time" else [r["low"] or "", r["high"] or ""]
        mine = {f.name: getattr(c, f.name) for f in fields(Column)} | {"different": min(n, r["different"]) if values is None else len(values), "empty": n - r["full"], "low": ends[0], "high": ends[1],
                                                                              "values": values if values is None or len(values) <= MANY else None}
        found[name] = Part(**mine, elsewhere=(*(x for x in c.values or [] if x not in values), *[""] * bool(c.empty and r["full"] == n)))
    return found


def calendar(name: str) -> str | None:
    """week, month or year if a column's name says so, "" if it only speaks of dates, None if of neither."""
    said = set(words(name))
    return next((unit for unit, own in _CALENDAR.items() if said & own - (_ALONE if said - own else set())), None)


def names(name: str) -> bool:
    """Whether a column says that it names things, so that 20261102 in it is a lot made on that day and no date."""
    return calendar(name) is None and bool(set(words(name)) & NAMING or JOINED.search(name))


def words(name: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[^\W\d_]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", name))]


def period(name: str, c: Column) -> str:
    """week, month or year for whole numbers that count them, such as a week of 1 to 53 without its year."""
    unit = calendar(name) if c.kind == "number" and c.whole and c.low else None
    low, high = {"week": (1, 53), "month": (1, 12), "year": (1900, 2100)}.get(unit or "", (1, 0))
    return unit if unit and low <= float(c.low) and float(c.high) <= high else ""


def as_dates(name: str, low: str, high: str) -> list[tuple[str, str, str]]:
    """What dates a whole-number column could hold, by its ends and its name, the likelier first: week, month or nothing for a day,
    an SQL condition that has to hold for all its values, and the SQL that makes them dates. Both are plain SQL, without MACROS."""
    c, said = f"CAST({duck.name(name)} AS BIGINT)", calendar(name)
    if names(name):
        return []
    if 19900101 <= float(low) and float(high) <= 21001231:
        return [("", f"try_strptime(CAST({c} AS VARCHAR), '%Y%m%d') IS NOT NULL", f"make_date({c} // 10000, {c} // 100 % 100, {c} % 100)")]
    if said is None or float(low) < 199001 or float(high) > 210053:
        return []
    monday = f"date_trunc('week', make_date({c} // 100, 1, 4)) + to_days(CAST(7 * ({c} % 100 - 1) AS INT))"
    week = ("week", f"{c} % 100 BETWEEN 1 AND 53 AND isoyear({monday}) = {c} // 100", f"CAST({monday} AS DATE)")
    month = ("month", f"{c} % 100 BETWEEN 1 AND 12", f"make_date({c} // 100, {c} % 100, 1)")
    return [week] if said == "week" else [month, week]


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


@dataclass
class Dates:
    """How many cells of a column look like dates of each sort."""
    full: int
    iso: int
    periods: int
    form: str | None  # the commonest way of the others, with 1 for every digit
    others: str


def read(names: list[str], source: str, european: bool, ask: Callable) -> tuple[dict[str, str], dict[str, dict], list[str]]:
    """For columns of text cells: the SQL that makes each what it is (none for text), its zone, unit or period, and notes on what was decided."""
    fixes, more, notes, odd, like = {}, {}, [], {}, {}
    first = each(names, source, ask, "count(*) FILTER (NOT gap(v))", "count(num(v))", "count(*) FILTER (regexp_matches(v, '[.eE]') OR (num(v) IS NOT NULL AND TRY_CAST(v AS BIGINT) IS NULL))",
                 f"count(*) FILTER ({NAMES})", "bool_or(NOT gap(v) AND num(v) IS NOT NULL AND TRY_CAST(v AS BIGINT) IS NULL AND NOT regexp_matches(v, '[.eE]'))", f"[count(*) FILTER (regexp_matches(v, '{_ISO_LIKE}')), count(*) FILTER (regexp_matches(v, '{_WEEK}|{_MONTH}|{_QUARTER}'))]", f"[mode(regexp_replace(v, '\\d', '1', 'g')) FILTER (regexp_matches(v, '{_OTHER_DATE}')), (count(*) FILTER (regexp_matches(v, '{_OTHER_DATE}')))::VARCHAR]",
                 "count(*) FILTER (abs(num(v)) >= 9e15 OR num(v) != trunc(num(v)))", f"count(*) FILTER (NOT gap(v) AND (v < ':' OR v[1] IN ({', '.join(map(duck.text, '<>~=≤≥±$€£¥'))})))")
    for c in names:
        full, numbers, decimals, named, long, dated, other, parted, opens = first.get(c, (0,) * 9)
        if full and numbers < full:
            odd[c] = Dates(full, *dated, *other)
            like |= {c: odd[c]} if 2 * opens > full else {}  # ETCH01 needs no closer look
        elif full and long:
            notes.append((c, "some of its numbers are too long to be exact, so it stays text"))
        elif full and named and named < full:
            notes.append((c, f"{named:,} of {full:,} numbers look like names, such as 007 or 23E04, so it stays text"))
        elif full and not named:
            fixes[c] = f"TRY_CAST({duck.name(c)} AS BIGINT)" if not decimals else f"num({duck.name(c)})" if parted else f"CAST(num({duck.name(c)}) AS BIGINT)"
    _numbers(like, source, european, ask, fixes, more, notes)
    _times({c: d for c, d in odd.items() if c not in fixes and (d.iso or d.periods or d.form)}, source, european, ask, fixes, more, notes)
    told = {c for c, _ in notes}
    notes += [(c, "its dates are written in different ways, so it stays text") for c, d in odd.items() if c not in fixes and c not in told and 2 * (d.iso + int(d.others)) > d.full]
    place = {c: i for i, c in enumerate(names)}
    return fixes, more, [f"{c}: {said}" for c, said in sorted(notes, key=lambda note: place[note[0]])]


def _counts(cell: str) -> list[str]:
    """What _numbers needs to know about a column, read from this part of each cell."""
    match = f"regexp_matches({cell}, '{_NUMBER}')"
    return [f"count(*) FILTER ({match})", f"count(*) FILTER ({match} AND contains({cell}, ','))", f"count(*) FILTER ({match} AND regexp_matches({cell}, '[.,]'))",
            f"count(*) FILTER (regexp_matches({cell}, '{_THOUSANDS}'))", f"count(*) FILTER ({NAMES.replace('(v,', f'({cell},')})",
            f"bool_or({match} AND NOT contains({cell}, ',') AND TRY_CAST({cell} AS BIGINT) IS NULL)"]


def _numbers(cols: dict[str, Dates], source: str, european: bool, ask: Callable, fixes: dict, more: dict, notes: list) -> None:
    """Numbers with a comma, those with a unit behind them, and measurements with a word between them."""
    match, tail = f"regexp_matches(v, '{_NUMBER}')", f"regexp_extract(v, '{_UNITED}', 3)"
    seen = each(cols, source, ask, "count(*) FILTER (NOT gap(v))", f"any_value(v) FILTER (NOT gap(v) AND NOT {match})", f"count(*) FILTER (NOT gap(v) AND regexp_matches(v, '{_PLAIN}'))",
                f"min({tail}) FILTER ({tail} != '')", f"max({tail}) FILTER ({tail} != '')", f"bool_and(regexp_extract(v, '{_UNITED}', 2) = ' ') FILTER ({tail} != '')", f"count(*) FILTER (regexp_matches(v, '{_ABOUT}'))", f"count(*) FILTER ({tail} != '')", f"any_value(v) FILTER (NOT gap(v) AND regexp_matches(v, '{_PLAIN}') AND NOT regexp_matches(lower(v), '{_NO_VALUE}'))", "approx_count_distinct(v)", *_counts("v"))
    units = [c for c, s in seen.items() if s[3] and s[3] == s[4]]
    stems = each(units, source, ask, *_counts("stem(v)")) if units else {}
    for c, (full, word, plain, unit, other, spaced, about, ended, name, different, *counts) in seen.items():
        cell, whose, said = duck.name(c), "numbers", f"{full - counts[0]:,} of {full:,} values are no numbers, such as {str(word)[:30]!r}"
        if c in stems and stems[c][0] + plain == full and stems[c][0] >= _MOSTLY * full:  # every number ends alike
            _, _, points, *_ = counts = stems[c]
            known = UNIT.fullmatch(unit)
            if unit != "%" and not (known and (points or spaced or len(unit) > 1)) and not (spaced and points):
                if points:
                    notes.append((c, f"mentat doesn't know {unit!r} behind its numbers as a unit, so it stays text"))
                continue  # 1207A and 1208A are names
            cell, whose, said = f"stem({cell})", f"numbers in {unit}", f"{plain:,} of {full:,} values are no numbers, such as {str(word)[:30]!r}"
        elif unit != other and ended > full / 2 and not cols[c].periods and all(UNIT.fullmatch(u) for u in (unit, other)):
            notes.append((c, f"its numbers have different units, such as {unit} and {other}, so it stays text"))
            continue
        numbers, commas, points, thousands, zeros, long = counts
        if not numbers or numbers < _MOSTLY * full or zeros or long and not points:
            if numbers + about > full / 2 or c in stems and (stems[c][0] + numbers) > full / 2 and UNIT.fullmatch(unit) and len(unit) > 1:
                notes.append((c, f"{zeros:,} of {full:,} values look like names, such as 007 or 23E04, so it stays text" if zeros else f"{said}, so it stays text"))
            continue
        if numbers < full and not points and (numbers + plain < full or name and different <= MANY):  # may be names, such as 1207 and 1207A, or tools 1 to 4 and "spare"
            notes.append((c, f"{said}, so it stays text"))
            continue
        point = european or thousands < commas
        fixes[c] = f"big({cell}, '{'.' if point else ''}')" if points else f"TRY_CAST(CASE WHEN regexp_matches({cell}, '{_NUMBER}') THEN {cell} END AS BIGINT)"
        if whose != "numbers":
            more[c] = {"unit": unit}
            notes.append((c, f"read as {whose}"))
        if commas:
            notes.append((c, f"a comma was read as {'the decimal point' if point else 'thousands'}"))
        if numbers < full:
            notes.append((c, f"{said}, and count as empty"))


def _gaps(c: str, read: int, full: int, word: str, notes: list) -> bool:
    """Whether nearly all of a column's cells are times. The others are told, unless most cells are something else."""
    if read < full and 2 * read >= full:
        n, few = full - read, read >= _MOSTLY * full
        notes.append((c, f"{n:,} of {full:,} values {'is no date' if n == 1 else 'are no dates'} that mentat can read, such as {str(word)[:30]!r}, {f'and count{chr(115) * (n == 1)} as empty' if few else 'so it stays text'}"))
    return read >= _MOSTLY * full


def _times(cols: dict[str, Dates], source: str, european: bool, ask: Callable, fixes: dict, more: dict, notes: list) -> None:
    """Dates and times. All times of a file stand on one clock: the one they show if all their offsets are the same, else UTC."""
    offsets, timed = {}, []
    for c, (full, iso, clock, zoned, low, high, word) in each(
            [c for c, d in cols.items() if d.iso], source, ask, "count(*) FILTER (NOT gap(v))", "count(wall(v))", "count(*) FILTER (wall(v) != CAST(wall(v) AS DATE) OR wall(v) IS NOT NULL AND contains(v, ':'))",
            "count(*) FILTER (wall(v) IS NOT NULL AND zone(v) != '')", "min(ahead(v)) FILTER (wall(v) IS NOT NULL AND zone(v) != '')", "max(ahead(v)) FILTER (wall(v) IS NOT NULL AND zone(v) != '')", "any_value(v) FILTER (NOT gap(v) AND wall(v) IS NULL)").items():
        if not _gaps(c, iso, full, word, notes):
            continue
        if zoned not in (0, iso):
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
        more[c] = {"zone": _zone(low) if len(shared) == 1 else "UTC"}
        if len(shared) > 1:
            fixes[c] = f"utc({duck.name(c)})"
            if low != high:
                notes.append((c, f"its times have the offsets {_zone(low)} and {_zone(high)}{' (summer time)' if high - low == 60 else ''}, so they are shown in UTC"))
            elif low:
                notes.append((c, f"its times are at {_zone(low)} and those of another column aren't, so they are shown in UTC"))
        if low == high == 0:
            notes.append((c, "the file marks its times as UTC. Some databases do that to local times too"))
    for c, (full, *read) in each([c for c, d in cols.items() if d.periods and c not in fixes and not names(c)], source, ask, "count(*) FILTER (NOT gap(v))",
                                 *(f"[count(of_{unit}(v))::VARCHAR, any_value(v) FILTER (NOT gap(v) AND of_{unit}(v) IS NULL), min(v) FILTER (of_{unit}(v) IS NOT NULL), min(of_{unit}(v))::VARCHAR, bool_and(TRY_CAST(right(v, 2) AS INT) = (TRY_CAST(left(v, 4) AS INT) + 1) % 100) FILTER (of_month(v) IS NOT NULL)::VARCHAR]" for unit in ("week", "month", "quarter"))).items():
        (n, word, seen, day, fiscal), unit = max(zip(read, ("week", "month", "quarter")), key=lambda r: int(r[0][0]))
        if unit == "month" and fiscal == "true" and int(n) > 1:  # 2009-10, 2010-11: a year that runs into the next
            continue
        if _gaps(c, int(n), full, word, notes):
            fixes[c], more[c] = f"of_{unit}({duck.name(c)})", {"per": unit}
            notes.append((c, first_day(unit, seen, day)))
    for c, d in cols.items():
        if c in fixes or not d.form or not (ways := _formats(d.form, european)):
            continue
        read = {how: _parse("v", f) for how, f in ways.items()}
        any_way = f"coalesce({', '.join(read.values())}, NULL)"
        full, word, together, *tried = each([c], source, ask, "count(*) FILTER (NOT gap(v))", f"any_value(v) FILTER (NOT gap(v) AND {any_way} IS NULL)", f"count({any_way})",
                                            *(f"[count({x}), date_diff('day', min({x}), max({x})), count(*) FILTER ({x} != CAST({x} AS DATE))]" for x in read.values()))[c]
        most = max(t[0] for t in tried)
        if most < together and together >= _MOSTLY * full:
            notes.append((c, "some of its dates have the day first and others the month, so it stays text"))
            continue
        if not _gaps(c, most, full, word, notes):
            continue
        fits = sorted((days, i, how, clock) for i, (how, (n, days, clock)) in enumerate(zip(ways, tried)) if n == most)
        _, _, how, clock = fits[0]  # where two fit, the one with the shorter span: 01/02 to 12/02 is a week and a half, not a year
        sql = _parse(duck.name(c), ways[how])
        fixes[c] = sql if clock else f"CAST({sql} AS DATE)"
        notes.append((c, f"read as {how}" + (f". It could also be {fits[1][2]}" if len(fits) > 1 else "")))


def first_day(unit: str, seen: str, day: str) -> str:
    return f"{seen} was read as the {unit} from {'Monday ' if unit == 'week' else ''}{day} on" if unit else f"{seen} was read as the date {day}"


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
