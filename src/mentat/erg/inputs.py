"""What a person fills in for a query, such as dates, a tool or a list of lots, bound to it as parameters.

The query names them: `made >= @from AND lot IN (@lots)`. A value never becomes a part of the query's text, so nothing that somebody types
can change what the query does, and readonly.py's check of the text covers all of it. Only a list changes the text, by one more name per value.

A list of more than LONG values goes out as one text, since no server takes so many names, and a query with 100,000 values written into it takes minutes or
fails. SQL Server gets a temporary table of it that only this connection sees (on a real one it was ten times faster than unpacking the text within the query).
Snowflake unpacks the text itself, as fast as with a table there, so nothing is made in the account (snowonly.py)."""
from __future__ import annotations

import datetime
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from xml.sax.saxutils import quoteattr

from .readonly import ReadError, one, pieces

Value = str | int | float | Decimal | datetime.date  # a datetime is a date too
_TEXT, _WIDE = "varchar(8000)", "nvarchar(4000)"
MOST = 2090  # values that go one by one. SQL Server takes 2,100 with its own: room for other inputs beside a list of LONG
LONG, LISTED, LETTERS = 2000, 100_000, 4_000_000  # values from which a list goes as one text, the most of one, and the letters of all long ones of a query
_NO_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def listed(text: str) -> list[str]:
    """What somebody typed as several values."""
    return list(dict.fromkeys(one for part in re.split(r"[,;\t\r\n]", text) if (one := part.strip())))


@dataclass(frozen=True)
class Bound:
    sql: str
    types: str  # "@from date, @lots#1 varchar(8000)", as sp_executesql and DESCRIBE want them
    values: dict[str, str]  # all as text, which the server reads by these types: no language of a computer or a sign-in changes a date
    look: tuple[str, str]  # the query and its types for DESCRIBE, which knows no temporary table: one value stands there for each long list
    lists: dict[str, tuple[str, str]] = field(default_factory=dict)  # a temporary table for each long list: the type of its column, and the values as XML, which every SQL Server can read

    def make(self) -> str:
        """Makes the tables. By itself and without a parameter: one made beside a parameter is gone when that statement ends."""
        return "; ".join(f"CREATE TABLE {table} (v {kind} COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY)" for table, (kind, _) in self.lists.items())

    def fill(self, sign: str) -> list[str]:
        """Fills them, a statement for each, which takes its values."""
        return [f"SET NOCOUNT ON; DECLARE @x xml = {sign}; INSERT {table} SELECT DISTINCT n.value('@v', '{kind}') COLLATE DATABASE_DEFAULT FROM @x.nodes('/l/v') AS t(n)" for table, (kind, _) in self.lists.items()]

    def call(self, sign: str) -> str:
        """The statement that runs the query. `sign` is the driver's own for a parameter, {} its number: the query, the types, then each value."""
        return f"EXEC sys.sp_executesql {sign.format(0)}, {sign.format(1)}" + "".join(f", {name} = {sign.format(i)}" for i, name in enumerate(self.values, 2))


def bind(sql: str, inputs: Mapping[str, Value | list[Value]] | None = None) -> Bound:
    """The query, if it is one SELECT, with its inputs. Every @name in it needs one, and every input has to be in it."""
    sql = one(sql)
    types, values, out, look, seen, lists, at, used = {}, {}, [], [], {}, {}, 0, {}
    spots = list(places(sql, list(pieces(sql)), inputs))
    far = long({name: value for _, _, name, value in spots})
    for start, end, name, value in spots:
        if name in far:
            if name not in used:
                used[name] = f"#mentat_list{len(lists) + 1}"
                lists[used[name]], seen[f"@{name}#1"] = _table(name, value)
            out += [sql[at:start], f"SELECT v FROM {used[name]}"]
            look += [sql[at:start], f"@{name}#1"]
            at = end
            continue
        every = {f"@{name}#{n}": v for n, v in enumerate(value, 1)} if isinstance(value, (list, tuple)) else {f"@{name}": value}  # no input's own name holds a #
        if name not in used:
            kinds = {key: typed(name, v) for key, v in every.items()}
            wide = any(kind == _WIDE for kind, _ in kinds.values())  # one lot with an odd letter: the server would widen the others anyway
            for key, (kind, text) in kinds.items():
                types[key], values[key] = _WIDE if wide and kind == _TEXT else kind, text
        used[name] = ""
        out += [sql[at:start], ", ".join(every)]
        look += out[-2:]
        at = end
    if len(values) > MOST:
        raise ReadError(f"The inputs have {len(values):,} values together, and a query takes {MOST:,}.")
    said, known = (", ".join(f"{name} {kind}" for name, kind in some.items()) for some in (types, types | seen))
    return Bound("".join([*out, sql[at:]]), said, values, ("".join([*look, sql[at:]]), known), lists)


def long(given: Mapping[str, object]) -> set[str]:
    """The lists that go as one text: the long ones, and of several that are too many together all but the short ones."""
    lists = {n: v for n, v in given.items() if isinstance(v, (list, tuple))}
    few = LONG if len(given) - len(lists) + sum(map(len, lists.values())) <= MOST else MOST - LONG
    far = {n for n, v in lists.items() if len(v) > few and all(isinstance(x, str) for x in v)}
    if sum(len(x) for n in far for x in lists[n]) > LETTERS:
        raise ReadError(f"The lists are too long together: {LETTERS:,} letters fit. Put the values into a table of the database, and let the query read it.")
    return far


def _table(name: str, value: list[str]) -> tuple[tuple[str, str], str]:
    """The type of the column and its values for the temporary table of a long list, and the type that one of the values would have in the query."""
    if max(map(len, value)) > 400:  # SQL Server's index takes 900 bytes, and a letter can take four
        raise ReadError(f"In a list this long each value has at most 400 characters, and one of {name} has more.")
    wide = _WIDE if any(typed(name, v)[0] == _WIDE for v in value) else _TEXT
    if any(map(_NO_XML.search, value)):
        raise ReadError(f"The list {name} holds a character that the database can't take.")
    most = max(len(v.encode("utf-16-le")) // 2 for v in value) or 1
    return (f"{wide.partition('(')[0]}({most})", f"<l>{''.join(f'<v v={quoteattr(v)}/>' for v in value)}</l>"), wide


def places(sql: str, found: list[tuple[int, int, str]], inputs: Mapping | None) -> Iterator[tuple[int, int, str, Value | list[Value]]]:
    """Where the query, taken apart into `found`, names an input: from, to, its name and its value. Says what doesn't fit."""
    given, used, before = {}, set(), ["", ""]
    for name, value in (inputs or {}).items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,99}", name) or name.lower() in given:
            raise ReadError(f"An input can't be called {name!r}. Use letters, digits and _, and each name once.")
        given[name.lower()] = value
    for i, (start, end, word) in enumerate(found):
        if word.startswith("@") and not word.startswith("@@"):
            name = word[1:]
            if name not in given:
                raise ReadError(f"The query asks for {sql[start:end]}, and there is no input of that name.")
            value = given[name]
            if isinstance(value, (list, tuple)):
                if before != ["in", "("] or [w for *_, w in found[i + 1:i + 2]] != [")"]:
                    raise ReadError(f"@{name} is a list. Write IN (@{name}) in the query.")
                if not value:
                    raise ReadError(f"The list {name} is empty. Give at least one.")
                if len(value) > (most := LISTED if all(isinstance(v, str) for v in value) else MOST):
                    raise ReadError(f"The list {name} has {len(value):,} values, and a query takes {most:,}.")
            used.add(name)
            yield start, end, name, value
        before = [before[1], word]
    if left := [name for name in given if name not in used]:
        raise ReadError(f"The query doesn't use the input {left[0]}. Write @{left[0]} in it, without quotes.")


def typed(name: str, value: Value) -> tuple[str, str]:
    """The type that the value would have if it stood in the query, and its text. A date gets its own type, since '2026-01-02' can be read as February 1."""
    if isinstance(value, str):
        try:
            if len(value.encode("utf-16-le")) <= 8000:
                return (_TEXT if value.isascii() else _WIDE), value  # nvarchar for all would keep some servers from using an index
        except UnicodeError:
            raise ReadError(f"The input {name} holds a character that the database can't take.") from None
        raise ReadError(f"The input {name} is too long. About 4,000 characters fit.")
    if isinstance(value, datetime.datetime) and not value.tzinfo:
        if value.microsecond:  # a datetime column rounds to 1/300 s, and then neither = nor <= finds the row that a person sees
            raise ReadError(f"The input {name} has parts of a second. Give whole seconds.")
        return "datetime2(7)", value.isoformat()
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return "date", value.isoformat()
    if isinstance(value, int) and not isinstance(value, bool) and -2**63 <= value < 2**63:
        return "int" if -2**31 <= value < 2**31 else "bigint", str(value)
    if isinstance(value, (float, Decimal)) and (number := Decimal(float.__repr__(value) if isinstance(value, float) else value)).is_finite():
        text = format(number, "f")
        whole, _, rest = text.lstrip("-").partition(".")
        if (digits := len(whole.lstrip("0") + rest) or 1) <= 38:
            return f"decimal({digits}, {len(rest)})", text
    raise ReadError(f"The input {name} is no text, number or date that the database can take.")
