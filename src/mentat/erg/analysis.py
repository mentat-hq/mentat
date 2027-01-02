"""One analysis as a file, NAME.mentat: where the data comes from, what it asks, the steps, the charts and their pages.

It is JSON and never holds data rows, a password, who signs in, or code. A whole file can be checked without its data: every name in it is followed to
what it stands for, with its kind and its zone. What isn't known is refused, never skipped."""
from __future__ import annotations

import datetime
import functools
import hashlib
import json
import os
import re
import secrets
import unicodedata
import zoneinfo
from collections.abc import Callable
from pathlib import Path

from . import address, formula, readonly, spec
from .columns import Column
from .formula import MARK, NUMBER, TEXT, TRUTH, Type, near

FORMAT, MOST_BYTES = 11, 1024 * 1024  # an older mentat refuses a file with a higher format and says that it needs an update
STATS = ("count", "sum", "mean", "median", "min", "max", "sd")
CHARTS_A_PAGE, PAGES, LISTED = 6, 6, 2000
FILTERS = {"pick": ("category", "number"), "search": ("category",), "range": ("number",), "dates": ("time",)}  # and the kinds of column that each takes
KEPT = ("now", "today")  # no input can be called that
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
DATE = re.compile(r"today(?:-[0-9]{1,4}[dwmy])?|[0-9]{4}-[0-9]{2}-[0-9]{2}")
DATABASE = re.compile(r"(sqlserver|snowflake|postgres)/([A-Za-z0-9_$#,.\\-]{1,120})/([\w$# .-]{1,128})")
# Where other databases end a text or a comment elsewhere than SQL Server, whose rules readonly.py knows: an input could then stand inside one
_UNSURE = re.compile(r"""(?s)\\|//|\$\w*\$|\[[^\[\]'"]*['"]|/\*(?:(?!\*/|/\*).)*/\*""")
# For a password or key in a query (_sql_secret): NAME=VALUE, a VALUE that is only an input, the comments, texts and quoted names, and a column compared with a text
_SQL_PAIR = re.compile(rf"(?im)(?<![\w-])({address._SECRET})[\"'\]]?\s*:?=\s*((?:{address._WRAPPED})?[^\n;]*)")
_SQL_SAYS = re.compile(rf"(?im)(?<![\w-])({address._SECRET})[\"'\]]?\s*:(?![:=/])[^\S\n]*({address._WRAPPED}|[^\s;,]+)([^\n;,]*)")  # NAME: VALUE
_SQL_PLACE = re.compile(rf"(?i)(?:\{{[a-z][a-z0-9_]{{0,39}}\}}|@@?[A-Za-z_][A-Za-z0-9_]*|(?:[\w\[\]\"]+\.)+[\[\"]?{address._SECRET}[\]\"]?)(?:\s+(?:and|or)\b|\s*$)")
_SQL_PART = re.compile(r"""(?s)/\*(?P<cbody>(?:(?!\*/).)*)(?:\*/|$)|(?P<line>(?:--|//)[^\n]*(?:\n[^\S\n]*(?:--|//)[^\n]*)*)|(?P<text>(?:(?<![A-Za-z0-9_])[NnEe])?'(?P<sbody>(?:[^']|'')*)(?:'|$)|\$\$(?P<dbody>(?:(?!\$\$).)*)(?:\$\$|$))|(?P<name>"(?P<qbody>(?:[^"]|"")*)(?:"|$)|\[(?P<bbody>(?:[^\]]|\]\])*)(?:\]|$))""")
_SQL_LOGIN = r"(?:[\w-]*(?:password|passwd|passphrase)|pwd)"  # not every _SECRET: a column such as account_key or token is often compared with a text
_SQL_EQ = re.compile(rf"(?i)(?:(?<![\w-]){_SQL_LOGIN}[\"'\]]?\s*=\s*'x'|'x'\s*=\s*(?:[\w.\[\]\"]*\.)?[\"'\[]?{_SQL_LOGIN}(?![\w-]))")
_SQL_TYPE = re.compile(r"(?i)(?:n?(?:var)?char2?|n?text|(?:tiny|small|big)?int(?:2|4|8|16|32|64|128|256)?|integer|string|(?:var)?binary|number|numeric|decimal|date|datetime2?|timestamp(?:_?(?:ltz|ntz|tz))?|bool(?:ean)?|bit|float(?:4|8|32|64)?|double|uuid)(?:\(\d[\d, ]*\)?)?|(?-i:\$[A-Z_][A-Z0-9_]*|\$\{[A-Z_][A-Z0-9_]*\})|<[a-z_ -]+>")  # or a place to fill in
_DEVICE = r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)"
STEPS_IN_ALL, SAID = 300, 700
Shape = Callable[[object, str], None]
Origin = tuple[str, str, str]  # where a column was made: table, step ("" is the source), its name there


class Bad(ValueError):
    """What is wrong and where, in one sentence, so that a person or a model can mend it. `at` is the part's path; `idle`: nothing uses it."""

    def __init__(self, at: str, what: str, idle: bool = False):
        said = " ".join((f"{at[:200]}: {what}" if at else what).split())
        super().__init__(said if len(said) <= SAID else said[:SAID] + "…")
        self.at, self.idle = at, idle


# ---- what each part has to look like ----
def _brief(x: object) -> str:
    said = json.dumps(x, ensure_ascii=False)
    return said if len(said) <= 60 else said[:60] + "…"


def _text(most: int = 300, least: int = 1, lines: bool = False) -> Shape:
    def look(x: object, at: str) -> None:
        if not isinstance(x, str) or not least <= len(x) <= most or least and not x.strip():
            raise Bad(at, f"a text of at most {most:,} characters belongs here, not {_brief(x)}.")
        if "\n" in x and not lines:
            raise Bad(at, "this has to be one line.")
    return look


def _like(rx: str, say: str) -> Shape:
    def look(x: object, at: str) -> None:
        if not isinstance(x, str) or not re.fullmatch(rx, x):
            raise Bad(at, f"{_brief(x)} can't be used here. {say}")
    return look


def _of(*words: object) -> Shape:
    def look(x: object, at: str) -> None:
        if not any(x is w or type(x) is type(w) and x == w for w in words):
            raise Bad(at, f"{_brief(x)} can't be used here. It is one of: {', '.join(map(str, words))}.")
    return look


def _number(x: object, at: str) -> None:
    if type(x) not in (int, float):
        raise Bad(at, f"a number belongs here, not {_brief(x)}.")


def _whole(least: int, most: int = 1_000_000) -> Shape:
    def look(x: object, at: str) -> None:
        if type(x) is not int or not least <= x <= most:
            raise Bad(at, f"a whole number from {least} to {most:,} belongs here, not {_brief(x)}.")
    return look


def _list(shape: Shape, least: int = 0, most: int = 2000, once: bool = True) -> Shape:
    def look(x: object, at: str) -> None:
        if not isinstance(x, list) or not least <= len(x) <= most:
            raise Bad(at, f"a list of {least} to {most:,} belongs here, not {_brief(x)}.")
        for i, one in enumerate(x, 1):
            shape(one, f"{at}/{i}")
        if once and len({json.dumps(one, sort_keys=True) for one in x}) < len(x):
            raise Bad(at, "something stands there twice.")
    return look


def _named(shape: Shape, least: int = 0, most: int = 100) -> Shape:
    def look(x: object, at: str) -> None:
        if not isinstance(x, dict) or not least <= len(x) <= most:
            raise Bad(at, f"{least} to {most:,} things by name belong here, not {_brief(x)}.")
        for name, one in x.items():
            _name(name, f"{at}/{name}" if at else name)
            shape(one, f"{at}/{name}")
    return look


def _object(need: dict[str, Shape], may: dict[str, Shape] | None = None) -> Shape:
    shapes = {**need, **(may or {})}

    def look(x: object, at: str) -> None:
        if not isinstance(x, dict):
            raise Bad(at, f"an object with {', '.join(shapes)} belongs here, not {_brief(x)}.")
        if odd := [k for k in x if k not in shapes]:
            raise Bad(at, f"there is no {_brief(odd[0])} here. It takes: {', '.join(shapes)}.")
        if missing := [k for k in need if k not in x]:
            raise Bad(at, f'"{missing[0]}" is missing.')
        for k, one in x.items():
            shapes[k](one, f"{at}/{k}" if at else k)
    return look


def _items(key: str, shape: Callable[[dict], Shape], most: int) -> Shape:
    """A list whose things are found by a name of their own."""
    def look(x: object, at: str) -> None:
        if not isinstance(x, list) or len(x) > most:
            raise Bad(at, f"a list of at most {most} belongs here, not {_brief(x)}.")
        seen = set()
        for i, one in enumerate(x, 1):
            if not isinstance(one, dict) or key not in one:
                raise Bad(f"{at}/{i}", f'an object with "{key}", its name, belongs here, not {_brief(one)}.')
            _name(one[key], f"{at}/{i}/{key}")
            if one[key] in seen:
                raise Bad(f"{at}/{one[key]}", "this name is there twice.")
            seen.add(one[key])
            shape(one)(one, f"{at}/{one[key]}")
    return look


def _scalar(x: object, at: str) -> None:
    if type(x) not in (str, int, float):
        raise Bad(at, f"a text or a number belongs here, not {_brief(x)}.")


def _condition(x: object, at: str) -> None:
    if not isinstance(x, list) or len(x) != 3:
        raise Bad(at, 'a condition is [column, op, value], such as ["tool", "=", "CVD-1"].')
    _text()(x[0], at)
    _of(*spec.OPS)(x[1], at)
    (_list(_scalar, 1) if x[1] == "in" else _scalar)(x[2], at)


def _stat(x: object, at: str) -> None:
    if not isinstance(x, list) or not x or x[0] not in STATS or len(x) not in ((1, 2) if x[0] == "count" else (2,)) or not isinstance(x[-1], str):
        raise Bad(at, f'["count"] for rows or [stat, column] belongs here, and stat is one of {", ".join(STATS)}. Not {_brief(x)}.')


def _by(field: str, shapes: dict[str, Shape], say: str) -> Callable[[dict], Shape]:
    """The shape that one field of a thing decides."""
    def pick(x: dict) -> Shape:
        kind = x.get(field)
        if not isinstance(kind, str) or kind not in shapes:
            return lambda _, at: _raise(at, f'"{field}" can\'t be {_brief(kind)}. {say} {", ".join(shapes)}.')
        return shapes[kind]
    return pick


def _raise(at: str, what: str) -> None:
    raise Bad(at, what)


def _database(x: object, at: str) -> None:
    """Only the name that address.py gives, so that a server can't be written in two ways or in letters that look alike."""
    m = DATABASE.fullmatch(x) if isinstance(x, str) else None
    try:
        if m and m[1] == "postgres":  # its database names tell Plant from plant
            if not address._HOST.fullmatch(m[2]):
                raise address.AddressError(f"{address._short(m[2])} can't be the name of a Postgres server.")
            name = f"postgres/{m[2].rstrip('.').lower()}/{address._database(m[3])}"
        else:
            name = m and (address._sqlserver(m[2], m[3]) if m[1] == "sqlserver" else address._snowflake(f"{m[2]}/{m[3]}").address).name
    except address.AddressError as e:
        raise Bad(at, str(e)) from None
    if not m or name != x:
        raise Bad(at, f"{_brief(x)} can't be used here. " + (f"Write it as {name}." if m else "It is written like sqlserver/fab-sql01/fab, with no sign-in. The kinds are sqlserver, snowflake and postgres."))


def _source(x: object, at: str) -> None:
    kinds = [k for k in ("file", "database", "table", "script") if isinstance(x, dict) and k in x]
    if len(kinds) != 1:
        raise Bad(at, "a file, a database with sql, a script with what it writes, or another table belongs here, and only one of them.")
    {"file": _object({"file": _file}), "table": _object({"table": _name}), "script": _object({"script": _script, "writes": _written}, {"reads": _list(_file, 0, 50), "tables": _list(_name, 1, 20)}), "database": _object({
        "database": _database, "sql": _list(_text(4000, 0, lines=True), 1, 2000, False)})}[kinds[0]](x, at)
    if kinds[0] == "database" and _sql_secret(x["sql"]):
        raise Bad(at, "the query holds a password or key.")
    if kinds[0] == "script" and {x["script"], x["writes"]} & {*x.get("reads", [])}:
        raise Bad(at, "a script can't read itself or what it writes.")
    if kinds[0] == "script" and (two := {f"{n}.parquet" for n in x.get("tables", [])} & {x["script"], x["writes"], *x.get("reads", [])}):
        raise Bad(at, f"{min(two)} is there twice: a table in \"tables\" gets that name.")


def _sql_secret(sql: list[str]) -> bool:
    """Whether a query holds a password or key in a comment, text, quoted name or URL, before SELECT/WITH, or as password = 'text'."""
    def said(s: str, text: bool = False) -> bool:
        """NAME: VALUE, which can also be a sentence about a column: `password: when it was changed`, `token: varchar`."""
        for name, value, more in _SQL_SAYS.findall(s):
            bare, login, alone = address._bare(value), re.fullmatch(_SQL_LOGIN, name, re.I), not more.strip(" \t.*")
            if re.search(r"[^\W_]", bare) and not _SQL_PLACE.match(value) and not _SQL_TYPE.fullmatch(value) and (bare != value or not text and (login and alone or re.search(r"\d", bare) and (login or alone))):
                return True
        return False

    def paired(s: str) -> bool:
        values = [m[2].strip() for m in _SQL_PAIR.finditer(s)]
        return any(re.search(r"[^\W_]", address._bare(v)) and not _SQL_PLACE.match(v) for v in values)  # password=% only looks for one

    if address.without_password(". " + " ".join(sql))[1]:
        return True
    whole, pos, code = "\n".join(sql), 0, []
    for m in _SQL_PART.finditer(whole):
        code.append(whole[pos : m.start()])
        pos = m.end()
        kind = next(k for k in ("line", "cbody", "dbody", "sbody", "qbody", "bbody") if m[k] is not None)
        body = re.sub(r"(?m)^[^\S\n]*(?:--|//)", "", m[0]) if kind == "line" else m[kind]
        if mark := {"sbody": "'", "qbody": '"', "bbody": "]"}.get(kind):
            body = body.replace(mark * 2, mark)
        if paired(body) or said(body, kind in ("sbody", "dbody")):
            return True
        code.append(("'x'" if body else "''") if m["text"] is not None else m[0] if m["name"] is not None else " ")
    text = "".join([*code, whole[pos:]])
    first = re.split(r"(?i)\b(?:select|with)\b", text, maxsplit=1)[0]
    return paired(first) or said(first) or bool(_SQL_EQ.search(text))


def _input(x: dict) -> Shape:
    kind = x.get("type")
    one = {"date": _like(DATE.pattern, "A date is written like 2026-01-31, today or today-30d (d, w, m or y)."), "number": _number, "list": _list(_text(300), 0, LISTED)}.get(kind if isinstance(kind, str) else "", _scalar if kind == "choice" else _text(least=0))
    start = (lambda v, at: None if v is None else one(v, at)) if "empty" in x else one
    return _object({"name": _name, "ask": _text(), "type": _of("date", "number", "text", "choice", "list"), "start": start, **({"choices": _list(_scalar, 1, 500)} if kind == "choice" else {})}, {} if kind == "list" else {"empty": _text()})


_name = _like(NAME.pattern, "A name has small letters, digits and _ only, starts with a letter and has at most 40 of them. What people read goes in a title or label.")
_file = _like(rf"""(?!\.|{_DEVICE})[^/\\:*?\[\]<>|"\n]{{1,200}}(?<![. ])""", "Only a file's own name belongs here, without its folder and without * ? [ ] < > | or quotes.")
_script = lambda x, at: (_file(x, at), _like(r".+\.(py|ipynb)", "A script is a .py or .ipynb file.")(x, at))  # noqa: E731
_written = lambda x, at: (_file(x, at), _like(r".+\.(csv|tsv|parquet)", "A script writes a .csv, .tsv or .parquet file.")(x, at))  # noqa: E731
_columns, _any_columns, _where = _list(_text(), 1), _list(_text()), _list(_condition, 1, 50, False)
_EXPECT = {"number": _object({"kind": _text()}, {"column": _text(), "unit": _text(40), "min": _number, "max": _number}), "category": _object({"kind": _text()}, {"column": _text()}),
           "time": _object({"kind": _text()}, {"column": _text(), "zone": _text(60)})}
_expect = _by("kind", _EXPECT, "It is one of:")
STEPS: dict[str, tuple[dict[str, Shape], dict[str, Shape]]] = {
    "keep": ({"where": _where}, {"why": _text()}),
    "leave_out": ({"where": _where, "why": _text()}, {}),
    "add": ({"column": _name, "as": _text(formula.LONG, lines=True)}, {}),
    "group": ({"by": _any_columns, "columns": _named(_stat, 1, 500)}, {}),
    "running": ({"column": _name, "how": _of("sum", "mean", "range"), "of": _text(), "along": _columns, "within": _any_columns}, {"over": _whole(1)}),
    "last": ({"n": lambda x, at: (_like(MARK.pattern, "It is a whole number, or an input in braces.") if isinstance(x, str) else _whole(1))(x, at), "of": _columns, "by": _text()}, {}),
    "join": ({"with": _name, "link": _name, "take": _any_columns, "unmatched": _of("keep", "drop")}, {}),
    "append": ({"with": _name}, {}),
    "stack": ({"columns": _columns, "name": _name, "value": _name}, {}),
    "split": ({"column": _text(), "value": _text(), "columns": _named(_scalar, 1, 500), "stat": _of(*STATS)}, {})}
_step = _by("step", {verb: _object({"id": _name, "step": _text(), **need}, may) for verb, (need, may) in STEPS.items()}, "The steps are:")
_table = _object({"from": _source}, {"expect": _named(lambda x, at: _expect(x)(x, at) if isinstance(x, dict) else _raise(at, 'an object with "kind" belongs here.'), 1, 500), "steps": _items("id", _step, 200), "labels": _named(_text(), 0, 800)})
_limit = _object({}, {"low": _number, "high": _number, "target": _number})
_page = _object({"id": _name, "title": _text(), "rows": _list(_list(_name, 0, CHARTS_A_PAGE), 0, CHARTS_A_PAGE, False)})
PARTS: dict[str, Shape] = {
    "mentat": _whole(1, FORMAT), "id": _like("[a-z0-9]{10}", "It is ten small letters and digits."), "version": _whole(1, 10**9), "name": _text(), "tables": _named(_table, 1), "charts": _named(_object({
        "title": _text(), "table": _name, "chart": lambda x, at: None if isinstance(x, dict) else _raise(at, f"an object that describes the chart belongs here, not {_brief(x)}.")}), 0, CHARTS_A_PAGE * PAGES),
    "menu": _text(), "came_from": _object({"file": _file, "sha256": _like("[0-9a-f]{64}", "It is the SHA-256 of the script's cleaned text.")}, {"script": _text()}), "zone": _text(60),
    "inputs": _items("name", _input, 50), "links": _named(_object({"columns": _named(_columns)}, {"ignore": _list(_of("case", "spaces", "zeros"))})), "limits": _named(_named(_limit, 0, 500)),
    "filters": _items("id", lambda _: _object({"id": _name, "table": _name, "column": _text(), "as": _of(*FILTERS)}), 50), "pages": _items("id", lambda _: _page, PAGES),
    "left_out": _list(_text(1000), 0, 500), "open": _list(_text(1000), 0, 500)}
_NEED = ("mentat", "id", "version", "name", "tables", "charts")
_whole_file = _object({k: PARTS[k] for k in _NEED}, {k: look for k, look in PARTS.items() if k not in _NEED})


def plain(x: object, at: str = "", deep: int = 0, secrets_too: bool = True) -> None:
    """Only what JSON can hold, in sizes that make sense, with no letter that hides something and (`secrets_too`) no password."""
    if deep > 12:
        raise Bad(at, "this is nested too deep.")
    if isinstance(x, str):
        if len(x) > formula.LONG:
            raise Bad(at, f"this text is too long, at most {formula.LONG:,} characters.")
        if odd := next((c for c in x if c not in "\t\n\u200c\u200d" and unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp")), ""):
            raise Bad(at, f"the character U+{ord(odd):04X} can't stand in a mentat file.")
        if secrets_too and not re.fullmatch(r"tables/[^/]+/from/sql/[0-9]+", at) and address.without_password(x)[1]:  # _source looks at a query
            raise Bad(at, "this looks like a password or key, and a mentat file never holds one. mentat asks for the sign-in itself.")
    elif isinstance(x, dict):
        for k, v in x.items():
            plain(k, at, deep + 1, secrets_too)
            plain(v, f"{at}/{k}" if at else str(k), deep + 1, secrets_too)
    elif isinstance(x, list):
        for i, v in enumerate(x, 1):
            plain(v, f"{at}/{i}", deep + 1, secrets_too)
    elif type(x) in (int, float) and not abs(x) <= 1e60:
        raise Bad(at, "this number is too large.")


def shape(f: object) -> None:
    """Whether every part looks as it should, whatever its names stand for."""
    plain(f)
    if not isinstance(f, dict) or type(f.get("mentat")) is not int:
        raise Bad("", "This is no mentat file.")
    if f["mentat"] > FORMAT:
        raise Bad("", "This file was made by a newer mentat. Update mentat to open it.")
    _whole_file(f, "")
    if sum(len(t.get("steps", [])) for t in f["tables"].values()) > STEPS_IN_ALL:
        raise Bad("tables", f"at most {STEPS_IN_ALL} steps fit in a file.")


# ---- what the names stand for ----
class Walk:
    """Follows every name of a file that has the right shape, or says which one leads nowhere.

    order: the tables, each after those it is made from. cols: table -> column at its end -> where that was made. kinds: of each such place.
    refs: (path of what uses it, (what, which), a function that writes a new name there)."""

    def __init__(self, f: dict):
        self.f, self.order = f, []
        self.cols: dict[str, dict[str, Origin]] = {}
        self.kinds: dict[Origin, Type] = {}
        self.refs: list[tuple[str, tuple[str, object], Callable[[str], None]]] = []
        self.inputs: dict[str, Type] = {i["name"]: self._input(i) for i in f.get("inputs", [])}
        if "zone" in f:
            _zone(f["zone"], "zone")
        left = dict.fromkeys(f["tables"])
        while left:
            if not (ready := [n for n in left if not needs(f["tables"][n]) & left.keys()]):
                raise Bad(f"tables/{next(iter(left))}", f"these tables wait for each other: {', '.join(left)}.")
            for n in ready:
                self._table(n, f["tables"][n])
                self.order.append(n)
                del left[n]
        self._links()
        self._limits_and_filters()
        self._charts()
        used = {which for _, (what, which), _ in self.refs if what == "input"}
        if idle := next((n for n in self.inputs if n not in used), None):
            raise Bad(f"inputs/{idle}", "this is asked and used nowhere.", idle=True)

    def _input(self, i: dict) -> Type:
        at = f"inputs/{i['name']}"
        if i["name"] in KEPT:
            raise Bad(at, "this name has a meaning of its own. Take another one.")
        if i["type"] == "date" and i["start"] and i["start"][0].isdigit() and not _is_day(i["start"]):
            raise Bad(at, f"there is no day {i['start']}.")
        if i["type"] != "choice":
            return {"date": ("time", "any"), "number": NUMBER, "text": TEXT, "list": ("list", "")}[i["type"]]
        kinds = {type(c) is str for c in i["choices"] if c != i.get("empty")}
        if len(kinds) != 1:
            raise Bad(at, "the choices have to be all texts or all numbers.")
        if i["start"] is not None and i["start"] not in i["choices"] and i["start"] != i.get("empty"):
            raise Bad(at, f"the start {_brief(i['start'])} is none of its choices.")
        return TEXT if kinds == {True} else NUMBER

    # -- one name --
    def _ref(self, at: str, what: str, which: object, box: dict | list, key: object) -> None:
        self.refs.append((at, (what, which), lambda new: box.__setitem__(key, new)))

    def _key(self, at: str, what: str, which: object, box: dict) -> None:
        """A name that is itself a key: the new one takes its place in the order."""
        old = at.rsplit("/", 1)[1]
        self.refs.append((at, (what, which), lambda new: rekey(box, old, new)))

    def _marks(self, at: str, box: dict | list, key: object, now: bool = False) -> None:
        for n in dict.fromkeys(MARK.findall(box[key])):
            if now and n == "now":  # when the run began, the same for every database
                continue
            if n not in self.inputs:
                raise Bad(at, f"there is no input {n}.{near(n, self.inputs)}")
            self.refs.append((at, ("input", n), lambda new, n=n: box.__setitem__(key, box[key].replace(f"{{{n}}}", f"{{{new}}}"))))

    def _column(self, at: str, table: str, cols: dict[str, Origin], box: dict | list, key: object) -> Type:
        name = box[key]
        if name not in cols:
            raise Bad(at, f"{table} has no column {_brief(name)}.{near(name, cols)}")
        self._ref(at, "column", cols[name], box, key)
        return self.kinds[cols[name]]

    def _other(self, at: str, box: dict, key: str) -> dict[str, Origin]:
        if box[key] not in self.cols:
            raise Bad(at, f"there is no table {box[key]}.{near(box[key], self.f['tables'])}")
        self._ref(at, "table", box[key], box, key)
        return self.cols[box[key]]

    def _new(self, at: str, cols: dict[str, Origin], name: str, step: str, kind: Type) -> None:
        if name in cols:
            raise Bad(at, f"there is already a column {name}.")
        cols[name] = origin = (at.split("/")[1], step, name)
        self.kinds[origin] = kind

    def _number(self, at: str, name: str, kind: Type) -> None:
        if kind != NUMBER:
            raise Bad(at, f"this needs a number, and {name} is a {'text' if kind == TEXT else kind[0]}.")

    def _rows(self, at: str, table: str, cols: dict[str, Origin], rows: list) -> list:
        """The conditions with something of the right kind for each input, so that spec.py can check them as it does for a chart."""
        out = []
        for w in rows:
            kind, value = self._column(at, table, cols, w, 0), w[2]
            if kind == TEXT and w[1] in ("<", "<=", ">", ">="):
                raise Bad(at, f"{w[0]} is a category, and {w[1]} would go by its letters, where 10 comes before 5. Use =, != or in.")
            if isinstance(value, list) and any(isinstance(v, str) and MARK.search(v) for v in value):
                raise Bad(at, "an input can't stand in a list of values.")
            if isinstance(value, str) and MARK.search(value):
                self._marks(at, w, 2)
                if not MARK.fullmatch(value):
                    raise Bad(at, f"an input stands alone in a condition, not in {_brief(value)}.")
                has = self.inputs[value[1:-1]]
                if not formula.alike(kind, has):
                    raise Bad(at, f"{w[0]} is a {kind[0]} and the input {value} a {has[0]}.")
                value = {"time": "2026-01-31", "number": 1}.get(has[0], "x")
            out.append([w[0], w[1], value])
        return out

    def _known(self, cols: dict[str, Origin]) -> dict[str, Column]:
        """The columns as spec.py knows them. How many values one has comes out only with the data."""
        return {c: Column(self.kinds[o][0], self.kinds[o] == NUMBER, 1, 0, "", "", None) for c, o in cols.items()}

    def _where(self, at: str, table: str, cols: dict[str, Origin], rows: list) -> None:
        if wrong := spec._where(self._rows(at, table, cols, rows), self._known(cols)):
            raise Bad(at, wrong)

    def _same(self, at: str, a: tuple[str, Type], b: tuple[str, Type]) -> None:
        if a[1][0] != b[1][0]:
            raise Bad(at, f"{a[0]} is a {a[1][0]} and {b[0]} a {b[1][0]}.")
        if a[1] != b[1]:
            raise Bad(at, f"one of {a[0]} and {b[0]} has a zone and the other has none.")

    # -- the parts --
    def _table(self, name: str, t: dict) -> None:
        at, source = f"tables/{name}", t["from"]
        if "table" in source:
            if "expect" in t:
                raise Bad(at, '"expect" is only for a file, a database or a script.')
            cols = dict(self._other(at, source, "table"))
        else:
            if "expect" not in t:
                raise Bad(at, '"expect" is missing, with every column that is used later.')
            if "sql" in source:
                self._query(at, source)
            for other in source.get("tables", []):  # no ref: a new name for that table would need one in the script too
                if other not in self.cols:
                    raise Bad(at, f"there is no table {other}.{near(other, self.f['tables'])}")
            cols = {}
            for c, e in t["expect"].items():
                if e.get("min", -1e99) > e.get("max", 1e99):
                    raise Bad(at, f"min of {c} is above its max.")
                if "zone" in e:
                    if "zone" not in self.f:
                        raise Bad("zone", f'{c} of {name} has a zone, so the file needs "zone" too: the one that times are shown in.')
                    if e["zone"] != "offset":  # each value brings its own
                        _zone(e["zone"], at)
                self._new(at, cols, c, "", ("time", "zone") if "zone" in e else (e["kind"], ""))
        for s in t.get("steps", []):
            cols = getattr(self, f"_{s['step']}")(f"{at}/steps/{s['id']}", name, cols, s) or cols
        for c in list(t.get("labels", {})):
            if c not in cols:
                raise Bad(f"{at}/labels/{c}", f"there is no such column.{near(c, cols)}")
            self._key(f"{at}/labels/{c}", "column", cols[c], t["labels"])
        self.cols[name] = cols

    def _query(self, at: str, source: dict) -> None:
        """Each input has to be a value of its own there, as inputs.py will bind it. For SQL Server the whole query is checked already here."""
        sql, whole = source["sql"], "\n".join(source["sql"])
        for i in range(len(sql)):
            self._marks(at, sql, i, now=True)
        bound, asked = MARK.sub(r"@\1", whole), [f"@{n}" for n in MARK.findall(whole)]
        try:
            found = [w for *_, w in readonly.pieces(bound) if w.startswith("@") and not w.startswith("@@")]
            if source["database"].startswith("sqlserver/"):
                readonly.one(bound)
            elif asked and (odd := _UNSURE.search(whole)):
                raise Bad(at, f"beside {_brief(odd[0][:20])} mentat can't be sure yet that an input doesn't stand inside a text or comment. Write the query without it.")
        except readonly.ReadError as e:
            raise Bad(at, str(e)) from None
        words = [w for *_, w in readonly.pieces(bound)]
        for i, w in enumerate(words):
            if self.inputs.get(w[1:] if w[:1] == "@" else "", ("",))[0] == "list" and (words[max(i - 2, 0):i] != ["in", "("] or words[i + 1:i + 2] != [")"]):
                raise Bad(at, f"{{{w[1:]}}} is a list, and it stands in a query only as IN ({{{w[1:]}}}).")
        if found != asked:
            raise Bad(at, "an input stands in {braces} by itself, not inside quotes, brackets or a comment, and the query holds no other @name.")

    def _keep(self, at: str, name: str, cols: dict, s: dict) -> None:
        self._where(at, name, cols, s["where"])

    _leave_out = _keep

    def _add(self, at: str, name: str, cols: dict, s: dict) -> None:
        try:
            kind = formula.parse(s["as"], {c: self.kinds[o] for c, o in cols.items()}, self.inputs).type
        except formula.FormulaError as e:
            raise Bad(at, str(e)) from None
        if kind[1] == "any":
            raise Bad(at, "a day that is filled in can't be a column by itself.")
        for what, n in dict.fromkeys(t[:2] for t in formula.tokens(s["as"]) if t[0] in ("column", "input")):
            self.refs.append((at, (what, cols[n] if what == "column" else n), lambda new, what=what, n=n: s.__setitem__("as", formula.renamed(s["as"], what, n, new))))
        self._new(at, cols, s["column"], s["id"], NUMBER if kind == TRUTH else kind)  # yes and no are 1 and 0

    def _group(self, at: str, name: str, cols: dict, s: dict) -> dict:
        for i in range(len(s["by"])):
            self._column(at, name, cols, s["by"], i)
        out = {c: cols[c] for c in s["by"]}
        for c, how in s["columns"].items():
            kind = self._column(at, name, cols, how, 1) if len(how) == 2 else NUMBER
            self._new(at, out, c, s["id"], self._gives(at, how[0], how[-1], kind))
        return out

    def _gives(self, at: str, stat: str, name: str, kind: Type) -> Type:
        if stat in ("min", "max") and kind != TEXT:
            return kind
        if stat != "count":
            self._number(at, name, kind)
        return NUMBER

    def _running(self, at: str, name: str, cols: dict, s: dict) -> None:
        if s["how"] != "sum" and "over" not in s:
            raise Bad(at, f'{s["how"]} needs "over", how many rows it looks back.')
        self._number(at, s["of"], self._column(at, name, cols, s, "of"))
        for names in (s["along"], s["within"]):
            for i in range(len(names)):
                self._column(at, name, cols, names, i)
        self._new(at, cols, s["column"], s["id"], NUMBER)

    def _last(self, at: str, name: str, cols: dict, s: dict) -> None:
        for i in range(len(s["of"])):
            self._column(at, name, cols, s["of"], i)
        self._column(at, name, cols, s, "by")
        if isinstance(s["n"], str):
            self._marks(at, s, "n")
            self._number(at, s["n"], self.inputs[s["n"][1:-1]])

    def _join(self, at: str, name: str, cols: dict, s: dict) -> None:
        other, links = self._other(at, s, "with"), self.f.get("links", {})
        if s["link"] not in links:
            raise Bad(at, f"there is no link {s['link']}.{near(s['link'], links)}")
        link = links[s["link"]]["columns"]
        for table, has in ((name, cols), (s["with"], other)):
            if table not in link:
                raise Bad(at, f"the link {s['link']} doesn't name {table}.")
            if missing := [c for c in link[table] if c not in has]:
                raise Bad(at, f"{table} has no column {missing[0]} there, which the link {s['link']} names.{near(missing[0], has)}")
        if len(link[name]) != len(link[s["with"]]):
            raise Bad(at, f"the link {s['link']} names {len(link[name])} columns of {name} and {len(link[s['with']])} of {s['with']}.")
        for a, b in zip(link[name], link[s["with"]], strict=True):
            self._same(at, (a, self.kinds[cols[a]]), (b, self.kinds[other[b]]))
        for i, c in enumerate(list(s["take"])):
            self._column(at, s["with"], other, s["take"], i)
            if c in cols:
                raise Bad(at, f"there is already a column {c}.")
            cols[c] = other[c]

    def _append(self, at: str, name: str, cols: dict, s: dict) -> None:
        other = self._other(at, s, "with")
        if odd := sorted(cols.keys() ^ other.keys()):
            raise Bad(at, f"{name} and {s['with']} need the same columns, and {odd[0]} is only in one.")
        for c in cols:
            self._same(at, (f"{c} of {name}", self.kinds[cols[c]]), (f"{c} of {s['with']}", self.kinds[other[c]]))

    def _stack(self, at: str, name: str, cols: dict, s: dict) -> None:
        kinds = [(c, self._column(at, name, cols, s["columns"], i)) for i, c in enumerate(list(s["columns"]))]
        for one in kinds[1:]:
            self._same(at, kinds[0], one)
        for c, _ in kinds:
            del cols[c]
        self._new(at, cols, s["name"], s["id"], TEXT)
        self._new(at, cols, s["value"], s["id"], kinds[0][1])

    def _split(self, at: str, name: str, cols: dict, s: dict) -> None:
        by, value = self._column(at, name, cols, s, "column"), self._column(at, name, cols, s, "value")
        if s["column"] == s["value"]:
            raise Bad(at, "column and value are the same one.")
        if wrong := spec._where([[s["column"], "in", list(s["columns"].values())]], self._known(cols)):
            raise Bad(at, wrong)
        if by[0] == "time":
            raise Bad(at, f"{s['column']} is a time, and only a text or a number can be split.")
        kind = self._gives(at, s["stat"], s["value"], value)
        del cols[s["column"]], cols[s["value"]]
        for c in s["columns"]:
            self._new(at, cols, c, s["id"], kind)

    def _links(self) -> None:
        for n, one in self.f.get("links", {}).items():
            first = None
            for t in list(one["columns"]):
                at, names = f"links/{n}/columns/{t}", one["columns"][t]
                if t not in self.cols:
                    raise Bad(at, f"there is no table {t}.{near(t, self.cols)}")
                self._key(at, "table", t, one["columns"])
                for i, c in enumerate(list(names)):
                    if c not in self.cols[t]:
                        raise Bad(at, f"{t} has no column {_brief(c)} at its end. A link's columns have to last through all steps, so a group belongs in a table of its own.")
                    self._column(at, t, self.cols[t], names, i)
                first = first or (t, list(names))
                if len(names) != len(first[1]):
                    raise Bad(at, f"{t} and {first[0]} need equally many columns.")
                for a, b in zip(names, first[1], strict=True):
                    self._same(at, (f"{a} of {t}", self.kinds[self.cols[t][a]]), (f"{b} of {first[0]}", self.kinds[self.cols[first[0]][b]]))

    def _limits_and_filters(self) -> None:
        limits = self.f.get("limits", {})
        for t in list(limits):
            if t not in self.cols:
                raise Bad(f"limits/{t}", f"there is no such table.{near(t, self.cols)}")
            self._key(f"limits/{t}", "table", t, limits)
            for c, of in list(limits[t].items()):
                at = f"limits/{t}/{c}"
                if c not in self.cols[t]:
                    raise Bad(at, f"{t} has no such column.{near(c, self.cols[t])}")
                self._number(at, c, self.kinds[self.cols[t][c]])
                if not of or not of.get("low", -1e99) <= of.get("target", of.get("low", -1e99)) <= of.get("high", 1e99):
                    raise Bad(at, "it needs a low, high or target, in that order of size: low, target, high.")
                self._key(at, "column", self.cols[t][c], limits[t])
        for s in self.f.get("filters", []):
            at = f"filters/{s['id']}"
            self._other(at, s, "table")
            kind = self._column(at, s["table"], self.cols[s["table"]], s, "column")
            if kind[0] not in FILTERS[s["as"]]:
                raise Bad(at, f"{s['column']} is a {kind[0]}. As {' or '.join(a for a, kinds in FILTERS.items() if kind[0] in kinds)} it can be a filter.")

    def _charts(self) -> None:
        if self.f["mentat"] < (least := format_of(self.f)):
            raise Bad("mentat", f"with what this file holds it has to be {least}, so that an older mentat says that it needs an update.")
        for n, c in self.f["charts"].items():
            at, d = f"charts/{n}", c["chart"]
            cols = self._other(at, c, "table")
            self._marks(at, c, "title")
            if empty := [k for k, v in d.items() if v is None]:
                raise Bad(at, f'"{empty[0]}" is empty. Leave it out.')
            if "where" in d:
                _list(_condition, 0, 50, False)(d["where"], at)
            if wrong := spec.problem(d | ({"where": self._rows(at, c["table"], cols, d["where"])} if "where" in d else {}), self._known(cols)):
                raise Bad(at, wrong)
            for k in ("x", "y", "group", "phase"):
                if k in d:
                    self._column(at, c["table"], cols, d, k)
            for box, k in ([(d["unit"], i) for i in range(len(d["unit"]))] if isinstance(d.get("unit"), list) else [(d, "unit")] if "unit" in d else []):
                if box[k] in cols:  # else it is "reading"
                    self._column(at, c["table"], cols, box, k)
        placed = set()
        for p in self.f.get("pages", []):
            at = f"pages/{p['id']}"
            for row in p["rows"]:
                for n in row:
                    if n not in self.f["charts"]:
                        raise Bad(at, f"there is no chart {n}.{near(n, self.f['charts'])}")
                    if n in placed:
                        raise Bad(at, f"the chart {n} stands on the pages twice.")
                    placed.add(n)
            if sum(map(len, p["rows"])) > CHARTS_A_PAGE:
                raise Bad(at, f"at most {CHARTS_A_PAGE} charts fit on a page.")
        if self.f.get("pages") and (missing := next((n for n in self.f["charts"] if n not in placed), None)):
            raise Bad(f"charts/{missing}", "it stands on no page.")


def format_of(f: dict) -> int:
    """The lowest format that has all that is in this file, so that an older mentat still opens what it can."""
    if any(c["chart"].get("chart") == "heatmap" for c in f["charts"].values()):
        return 11
    sources = [t.get("from", {}) for t in f["tables"].values()]
    if any("tables" in s for s in sources):
        return 10
    if any("fit" in c["chart"] for c in f["charts"].values()):
        return 8
    if any("script" in s for s in sources):
        return 7
    steps = [s for t in f["tables"].values() for s in t.get("steps", [])]
    words = max((formula.since(s["as"]) for s in steps if s["step"] == "add"), default=1)
    if words > 5:
        return words
    if any({"fixed", "phase"} & c["chart"].keys() for c in f["charts"].values()):
        return 5
    if any(i["type"] == "list" for i in f.get("inputs", [])):
        return 4
    if words > 2 or any(how[0] == "count" and len(how) == 2 for s in steps if s["step"] == "group" for how in s["columns"].values()):
        return 3
    return 2 if any(c["chart"].get("chart") == "control" for c in f["charts"].values()) else 1


def rekey(box: dict, old: str, new: str) -> None:
    items = [(new if k == old else k, v) for k, v in box.items()]
    box.clear()
    box.update(items)


def needs(t: dict) -> set[str]:
    """The tables that this one is made from."""
    return {x for x in (t["from"].get("table"), *t["from"].get("tables", []), *(s.get("with") for s in t.get("steps", []))) if x}


@functools.cache
def _zones() -> set[str]:
    return zoneinfo.available_timezones() - {"localtime", "Factory"}  # these two differ from computer to computer


def _zone(zone: str, at: str) -> None:
    if zone not in _zones():
        raise Bad(at, f"there is no zone {_brief(zone)}. Write one like America/New_York." if _zones() else "this computer has no list of time zones. Install tzdata.")


def _is_day(text: str) -> bool:
    try:
        return bool(datetime.date.fromisoformat(text))
    except ValueError:
        return False


# ---- the file ----
def check(f: object) -> Walk:
    """What the file's names stand for, or Bad."""
    shape(f)
    return Walk(f)


def parse(data: bytes) -> dict:
    """The analysis in these bytes, or Bad."""
    def once(pairs: list[tuple[str, object]]) -> dict:
        out = dict(pairs)
        if len(out) < len(pairs):  # another program could take the other one
            keys = [k for k, _ in pairs]
            raise Bad("", f"{_brief(next(k for k in keys if keys.count(k) > 1))} stands there twice in one place.")
        return out
    if len(data) > MOST_BYTES:
        raise Bad("", "This is too large for a mentat file, which never holds data. At most 1 MB.")
    try:
        f = json.loads(data.decode("utf-8"), object_pairs_hook=once)
    except Bad:
        raise
    except (ValueError, RecursionError):
        raise Bad("", "This is no mentat file, or a damaged one.") from None
    check(f)
    return f


def read(path: Path) -> dict:
    with path.open("rb") as file:
        return parse(file.read(MOST_BYTES + 1))


def text(f: dict) -> str:
    """The file as it is written: always the same for the same analysis, and one thing a line, so that two versions can be compared."""
    check(f)
    return json.dumps(f, ensure_ascii=False, indent=2) + "\n"


def write(path: Path, f: dict) -> None:
    """All of it or nothing, also when the computer stops in the middle."""
    data = text(f).encode()
    if len(data) > MOST_BYTES:
        raise Bad("", "This is too large for a mentat file. At most 1 MB.")
    new = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with new.open("xb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)


def _digest(x: object) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _without(box: dict[str, dict], key: str) -> dict:
    return {n: {k: v for k, v in one.items() if k != key} for n, one in box.items()}


def _said(x: object) -> object:
    """Without the parts that are empty, which mean the same as none."""
    if isinstance(x, list):
        return [_said(v) for v in x]
    return {k: v for k, one in x.items() if (v := _said(one)) not in ([], {})} if isinstance(x, dict) else x


def meaning(f: dict) -> str:
    """The hash that trust in a file hangs on: over all that decides its numbers or that a person was shown before the yes. Its name, titles, labels, pages
    and the order of filters and of what a link ignores aren't in it. For a checked file."""
    left = {k: v for k, v in f.items() if k not in ("id", "version", "name", "menu", "pages")}
    links = {n: one | {"ignore": sorted(one.get("ignore", []))} for n, one in f.get("links", {}).items()}
    return _digest(_said(left | {"charts": _without(f["charts"], "title"), "tables": _without(f["tables"], "labels"), "links": links, "filters": sorted(f.get("filters", []), key=lambda s: s["id"])}))


def table_hashes(f: dict, values: dict[str, object]) -> dict[str, str]:
    """One for each table, over its own part, what it is made from, the inputs it uses, its links and the zone. While it stays the same, the table needn't be
    read or worked out again. `values`: what each input is in this run."""
    w, out = Walk(f), {}
    for n in w.order:
        t, me = {k: v for k, v in f["tables"][n].items() if k != "labels"}, f"tables/{n}"
        asked = {which: values[which] for at, (what, which), _ in w.refs if what == "input" and (at == me or at.startswith(f"{me}/"))}
        links = {s["id"]: [f["links"][s["link"]]["columns"][x] for x in (n, s["with"])] + sorted(f["links"][s["link"]].get("ignore", [])) for s in t.get("steps", []) if s["step"] == "join"}
        out[n] = _digest([t, asked, links, f.get("zone"), {x: out[x] for x in needs(t)}])
    return out
