"""Which rows of a table's source a person wants, picked before it is read: [column, op, value], all of them together.

For a database the conditions go around the query, `SELECT q.* FROM (the query) q WHERE ...`, so that only those rows travel. What counts as the same text is
the database's to say: a SQL Server often takes l0005 for L0005, and shows any one of the spellings where it puts rows together (DISTINCT, GROUP BY, a view), so a
second look at them here would drop rows. Numbers and times go out a little wider than they were picked and are looked at again here (`left`), since a real and
a time with a zone mean something else there. A query of another shape is read whole, and then all of it is done here."""
from __future__ import annotations

import datetime
import re
from collections.abc import Callable, Iterable
from decimal import Decimal

from . import duck, readonly, spec
from .analysis import DATE, Bad
from .formula import near
from .inputs import LISTED, LONG, listed
from .jsl import key as plain_key

# What can stand behind SELECT, outside all brackets, and keeps a condition from going around it: it says which rows are taken, or is no single SELECT. A WITH there is a hint or ROLLUP
_WHOLE = {"union", "intersect", "except", "minus", "top", "limit", "offset", "fetch", "order", "for", "option", "sample", "tablesample"}
_TEXT = {"char", "nchar", "varchar", "nvarchar"}
_LOOSE = {"float", "real"}
_NUMBER = {"number", "int", "bigint", "smallint", "tinyint", "decimal", "numeric", "money", "smallmoney"} | _LOOSE
_TIME = {"date", "datetime", "datetime2", "smalldatetime", "datetimeoffset", "timestamp_ntz", "timestamp_ltz", "timestamp_tz"}
OPS = ("=", "!=", ">=", "<=", "in", "not in")
_WIDER = datetime.timedelta(days=2)  # a day is all of the day, and a zone moves it by up to one more

Pick = list  # [column, op, value]


def kind_of(said: str) -> str:
    """What a column is here, by the server's word for it."""
    word = re.split(r"[( ]", said.lower())[0]
    return "number" if word in _NUMBER else "time" if word in _TIME else "category"


def mine(expect: dict, name: str) -> str:
    """A column as the file calls it, if it does, however somebody typed it. Else it is one of the source's own."""
    return name if name in expect or len(same := [c for c in expect if c.lower() == name.lower()]) != 1 else same[0]


def source(want: str, columns: Iterable[str]) -> str | None:
    """The source's column that the name means: written just so, or with other capitals, or the only one that is the same without blanks and signs, as JMP finds N m by nm."""
    if want in columns:
        return want
    same = [c for c in columns if c.lower() == want.lower()]
    alike = [c for c in columns if plain_key(c) == plain_key(want)]
    return same[-1] if same else alike[0] if len(alike) == 1 else None


def check(at: str, picks: list[Pick], kinds: dict[str, str]) -> None:
    """Bad if one doesn't fit its column. Columns that aren't in `kinds` yet are looked at later."""
    for column, op, value in picks:
        if (kind := kinds.get(column)) is None:
            continue
        values = value if isinstance(value, list) else [value]
        if len(values) > (most := LISTED if kind == "category" else LONG):
            raise Bad(at, f"{column}: a filter takes {most:,} {'texts' if most == LISTED else f'{kind}s'} at most, and here are {len(values):,}.")
        if op not in OPS or op in (">=", "<=") and kind == "category":
            raise Bad(at, f"{column} counts as text here, so use = or != with it.")
        if odd := next((v for v in values if kind == "number" and spec._number(v) is None or kind == "time" and ((t := spec._time(v)) is None or t.tzinfo)), None):
            raise Bad(at, f"{column} is a {kind}, and {str(odd)[:60]} isn't. Write it like {'12.5' if kind == 'number' else '2026-01-31'}.")
        if not all(map(str, values)) and kind != "category":
            raise Bad(at, f"{column} is a {kind}, so it can't be picked by nothing.")
        if kind == "time" and op in ("in", "not in") and len({len(str(v)) == 10 for v in values}) > 1:
            raise Bad(at, f"{column}: give only days, such as 2026-01-31, or only times.")


def whole(words: list[str]) -> str:
    """The word that keeps a condition from going around this query, by its pieces, or "" if one can."""
    depth, top = 0, []
    for word in words:
        depth -= word == ")"
        if not depth:
            top.append(word)
        depth += word == "("
    return top[0] if top[:1] != ["select"] else next((w for w in top if w in _WHOLE), "")


def around(sql: str, columns: dict[str, str], picks: list[Pick], kinds: dict[str, str], taken: dict, snow: bool) -> tuple[str, dict[str, object], list[Pick]]:
    """The query with the picks around it, the inputs that this adds, and the picks that have to be looked at here again. `columns`: the result's, as the server calls
    their types. `kinds`: what each is here. `taken`: the query's own inputs."""
    name = duck.name if snow else lambda c: f"[{c.replace(']', ']]')}]"
    first = next(p for p in ("pick", "pick_", "pick__", "pick___") if not any(n.startswith(p) for n in taken))
    said, given, left = [], {}, []

    def put(value: object) -> str:
        given[f"{first}{len(given)}"] = value
        return f"@{first}{len(given) - 1}"
    for pick in picks:
        column, op, value = pick
        word, c, values = re.split(r"[( ]", columns[column].lower())[0], f"q.{name(column)}", value if isinstance(value, list) else [value]
        if word in _TEXT and kinds[column] == "category":
            some, blank = [str(v) for v in values if v != ""], "" in values  # "" stands for an empty cell
            if op in ("!=", "not in"):  # an empty cell is none of them
                said += ([f"({c} IS NULL OR {c} NOT IN ({put(some)}))"] if some else []) + [f"{c} <> ''"] * blank
            else:
                said.append(f"({' OR '.join(([f'{c} IN ({put(some)})'] if some else []) + [f'{c} IS NULL', f'{c} = {chr(39) * 2}'] * blank)})")
            continue
        left.append(pick)
        if op in ("!=", "not in"):
            continue
        if word in _NUMBER and None not in (numbers := [spec._number(v) for v in values]):
            wider = Decimal("0.000001") if word in _LOOSE else 0  # a real 0.1 is 0.100000001 there
            low, high = min(numbers) - abs(min(numbers)) * wider, max(numbers) + abs(max(numbers)) * wider
            low, high = (end if len(format(end, "f")) <= 38 else None for end in (low, high))  # no server takes a longer one
        elif word in _TIME and None not in (times := [spec._time(v) for v in values]):
            low, high = (_moved(min(times), -_WIDER), _moved(max(times), _WIDER))
        else:
            continue
        said += [f"{c} {sign} {put(end)}" for sign, end in ((">=", low), ("<=", high)) if end is not None and op in (sign, "=", "in")]
    if not said:
        return sql, {}, left
    return f"SELECT q.* FROM (\n{sql.strip().rstrip('; ' + chr(9) + chr(13) + chr(10))}\n) q WHERE {' AND '.join(said)}", given, left


def _moved(at: datetime.datetime, by: datetime.timedelta) -> datetime.datetime | None:
    try:
        return at.replace(microsecond=0) + by
    except OverflowError:
        return None


def here(picks: list[Pick], rows: str, cell: Callable[[str], tuple[str, str]]) -> str:
    """`rows`, what to read FROM, with only those that pass. `cell` gives a column's kind and the SQL of it as a person sees it."""
    if not picks:
        return rows
    cells, where, never = {}, [], []
    for column, op, value in picks:
        cells.setdefault(column, (f"mentat pick {len(cells)}", *cell(column)))
        if op == "not in" and cells[column][1] == "category":  # a long list as one
            c = duck.name(cells[column][0])
            never += [f"({c} IS NULL OR {c} NOT IN {duck.among(some)})"] if (some := [str(v) for v in value if v != ""]) else []
            never += [f"nullif({c}, '') IS NOT NULL"] if "" in value else []
            continue
        where += [[cells[column][0], "!=", v] for v in value] if op == "not in" else [[cells[column][0], op, value]]
    kinds = {name: _Kind(kind) for name, kind, _ in cells.values()}
    made = ", ".join(f"{sql} AS {duck.name(name)}" for name, _, sql in cells.values())
    return f"(SELECT * FROM (SELECT *, {made} FROM {rows}) WHERE {' AND '.join([spec.rows(where, kinds), *never])})"


class _Kind:
    """As much of a columns.Column as spec.rows asks for."""
    high = ""

    def __init__(self, kind: str):
        self.kind = kind


_WORD = re.compile(r"(?:([a-z][a-z0-9_]*)/)?(.+?)\s*(!=|>=|<=|=)(.*)", re.S)


def typed(f: dict, words: list[str], day: Callable[[str], str]) -> dict[str, list[Pick]]:
    """What a person typed, such as lot=L0001,L0002 or made>=today-30d, by table. Without a table in front, as in wafers/lot=L0001, a column counts in every table whose
    source has it. `day`: what a word like today-30d is."""
    out, sources = {}, {n: t["expect"] for n, t in f["tables"].items() if "expect" in t}
    for word in words:
        if not (m := _WORD.fullmatch(word.strip())):
            raise Bad("", f"{word} is no filter. Use =, !=, >= or <=, as in \"lot=L0001,L0002\", \"lot!=L0003\" or \"made>=2026-01-31\".")
        table, column, op, said = m.groups()
        if re.match(r"\s*[=<>!]|.*\s\w+\s*[!<>]?=", said, re.S):
            raise Bad("", f"{word} looks like more than one filter. Put each in quotes of its own, as in --only \"lot=L0001\" \"made>=2026-01-31\".")
        if table and table not in sources:
            raise Bad("", f"{word}: no table {table} is read from a file, a database or a script.{near(table, sources)}")
        uses = [table] if table else [n for n, e in sources.items() if mine(e, column) in e] or ([*sources] if len(sources) == 1 else [])
        if not uses:
            raise Bad("", f"{word}: no table says that it has a column {column}. Put the table in front, as in {next(iter(sources), 'table')}/{column}.")
        values = listed(said) or [""]
        if op in (">=", "<=") and len(values) > 1:
            raise Bad("", f"{word}: one value belongs behind {op}.")
        for n in uses:
            out.setdefault(n, []).append([column, op, values[0]] if op in (">=", "<=") else [column, "in" if op == "=" else "not in", values])
    return dated(f, out, day)


def dated(f: dict, picks: dict[str, list[Pick]], day: Callable[[str], str]) -> dict[str, list[Pick]]:
    """With the day that a word like today-30d stands for, except where the column is known to hold none."""
    def one(n: str, column: str, v: str) -> str:
        expect = f["tables"].get(n, {}).get("expect", {})
        return day(v) if DATE.fullmatch(v) and v[:1] == "t" and expect.get(mine(expect, column), {"kind": "time"})["kind"] == "time" else v
    return {n: [[c, op, [one(n, c, x) for x in v] if isinstance(v, list) else one(n, c, v)] for c, op, v in of] for n, of in picks.items()}


def told(picks: list[Pick]) -> str:
    """In words, for the line under a chart."""
    return " and ".join(f"{spec.told([[c, '=', '']])[:-8]} is not {spec.told([['x', 'in', v]])[4:]}" if op == "not in" else spec.told([[c, op, v]]) for c, op, v in picks)
