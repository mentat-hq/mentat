"""Formulas in a mentat file: `100 * [good] / [total]`, `if([nm] > {high}, 'out', 'in')`.

A small closed language with its own parser: columns stand in [brackets], inputs in {braces}, texts in 'quotes', and there are the FUNCTIONS below.
Nothing of a formula ever reaches Python or a database as text. What can't be right for any data (a mean of a text, days between a time with a zone
and one without) is refused before there is any data."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from . import spec

NUMBER, TEXT, TRUTH = ("number", ""), ("category", ""), ("truth", "")
Type = tuple[str, str]  # number, category, time or truth; and for a time "zone", "" (it has none) or "any" (a day that somebody fills in fits both)
CALENDAR = ("year", "month", "day", "hour")
FUNCTIONS = ("abs", "day", "days", "exp", "find", "hour", "if", "is_empty", "join", "later", "length", "ln", "lower", "match", "month", "number", "part", "power", "round", "sqrt", "start", "trim", "upper", "word", "year")
SINCE = {"exp": 3, "find": 3, "power": 3, "later": 6, "start": 6}  # the format of the file that has it first
UNITS = ("second", "minute", "hour", "day", "week", "month", "quarter", "year")
DAYS = UNITS[3:]  # those that a day without an hour can be moved by
DEEP, LONG = 60, 20_000
_TOKEN = re.compile(r"""(?a)\s*(?:(?P<number>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)|(?P<word>[A-Za-z_]\w*)|'(?P<text>(?:[^']|'')*)'"""
                    r"""|\[(?P<column>[^\[\]]*)\]|\{(?P<input>[^{}]*)\}|(?P<mark><=|>=|!=|[-+*/()=<>,]))""")
MARK = re.compile(r"(?a)\{([A-Za-z_]\w*)\}")  # an input in a text. Other braces are only braces
_ROWS = (("or",), ("and",), ("=", "!=", "<", "<=", ">", ">="), ("+", "-"), ("*", "/"))  # what binds least comes first
_SAY = {"number": "a number", "category": "a text", "time": "a time", "truth": "a comparison"}


class FormulaError(ValueError):
    """What is wrong, in one sentence, so that a person or a model can mend it."""


@dataclass(frozen=True)
class Node:
    what: str  # number, text, column, input, call or op ("not" and "-" with one part too)
    value: str | float
    type: Type
    parts: tuple[Node, ...] = ()
    deep: int = 1


def tokens(text: str) -> list[tuple[str, str, int, int]]:
    """(what, value, start, end) of each piece."""
    out, at, end = [], 0, len(text.rstrip())
    if end > LONG:
        raise FormulaError(f"The formula is too long, at most {LONG:,} characters.")
    while at < end:
        m = _TOKEN.match(text, at)
        if not m:
            left = text[at:].lstrip()
            why = {"'": "A quote isn't closed.", "[": "A [ isn't closed.", "{": "A { isn't closed."}.get(left[0], "Columns stand in [brackets] and texts in 'quotes'.")
            raise FormulaError(f"A formula can't hold {left[:20]!r}. {why}")
        if m.lastgroup == "text" and MARK.search(m["text"]):
            raise FormulaError("An input can't stand inside quotes. Take the quotes away.")
        out.append((m.lastgroup, m[m.lastgroup], m.end() - len(m[0].lstrip()), m.end()))
        at = m.end()
    return out


def since(text: str) -> int:
    """The format of the file that first has all functions in it. A text that is no formula has none."""
    try:
        return max((SINCE.get(value, 1) for what, value, *_ in tokens(text) if what == "word"), default=1)
    except FormulaError:
        return 1


def renamed(text: str, what: str, old: str, new: str) -> str:
    """The formula with a column or an input under its new name. A text in quotes that reads the same stays."""
    for kind, value, start, end in reversed(tokens(text)):
        if kind == what and value == old:
            text = text[:start + 1] + new + text[end - 1:]
    return text


def alike(a: Type, b: Type) -> Type | None:
    """What two values have in common that are held against each other, or None if they can't be."""
    if a[0] != b[0] or a[1] != b[1] and "any" not in (a[1], b[1]):
        return None
    return b if a[1] == "any" else a


def parse(text: str, columns: Mapping[str, Type], inputs: Mapping[str, Type]) -> Node:
    """The formula as a tree. Every column and input in it has to be there."""
    p = _Parser(tokens(text), columns, inputs)
    node = p.row(0, 0)
    if p.at < len(p.tokens):
        two = " Write a < b and b < c instead of a < b < c." if p.next() in _ROWS[2] else ""
        raise FormulaError(f"{p.tokens[p.at][1]!r} is one too many, or a sign is missing before it.{two}")
    return node


class _Parser:
    def __init__(self, found: list, columns: Mapping[str, Type], inputs: Mapping[str, Type]):
        self.tokens, self.columns, self.inputs, self.at = found, columns, inputs, 0

    def next(self) -> str:
        """The word or sign that comes next. For anything else, a text 'or' too, it is empty."""
        what, value, *_ = self.tokens[self.at] if self.at < len(self.tokens) else ("", "")
        return value if what in ("word", "mark") else ""

    def take(self, sign: str) -> None:
        if self.next() != sign:
            raise FormulaError(f"A {sign} is missing" + (f" before {self.tokens[self.at][1]!r}." if self.at < len(self.tokens) else " at the end."))
        self.at += 1

    def limit(self, deep: int) -> None:
        if deep > DEEP:
            raise FormulaError("The formula is nested too deep. Make two columns of it.")

    def node(self, what: str, value: str, kind: Type, *parts: Node) -> Node:
        deep = 1 + max((p.deep for p in parts), default=0)
        self.limit(deep)
        return Node(what, value, kind, parts, deep)

    def row(self, level: int, deep: int) -> Node:
        """Everything on one level of _ROWS, from left to right."""
        self.limit(deep)
        if level == len(_ROWS):
            return self.one(deep)
        if level == 2 and self.next() == "not":
            self.at += 1
            return self.node("op", "not", TRUTH, self.has("not", TRUTH, self.row(2, deep + 1)))
        left = self.row(level + 1, deep)
        while (sign := self.next()) in _ROWS[level]:
            self.at += 1
            left = self.both(sign, level, left, self.row(level + 1, deep))
            if level == 2:
                break
        return left

    def both(self, sign: str, level: int, a: Node, b: Node) -> Node:
        if level != 2:
            need = TRUTH if level < 2 else NUMBER
            return self.node("op", sign, need, self.has(sign, need, a), self.has(sign, need, b))
        self.same(sign, a, b)
        if a.type == TRUTH or a.type == TEXT and sign not in ("=", "!="):
            raise FormulaError(f"{sign} can't compare {_SAY[a.type[0]]} with another.")
        return self.node("op", sign, TRUTH, a, b)

    def has(self, who: str, need: Type, node: Node) -> Node:
        if node.type != need:
            tip = f" Write [{node.value}] = 1." if need == TRUTH and node.what == "column" and node.type == NUMBER else ""
            raise FormulaError(f"{who} needs {_SAY[need[0]]}, and {_named(node)} is {_SAY[node.type[0]]}.{tip}")
        return node

    def same(self, who: str, a: Node, b: Node) -> Type:
        if kind := alike(a.type, b.type):
            return kind
        if a.type[0] == b.type[0]:
            without, has = (a, b) if b.type[1] else (b, a)
            raise FormulaError(f'{who}: {_named(without)} has no zone and {_named(has)} has one, so the time between them could be hours off. Say in "expect" which zone it is in.')
        raise FormulaError(f"{who} needs two of a kind, and {_named(a)} is {_SAY[a.type[0]]}, {_named(b)} {_SAY[b.type[0]]}.")

    def one(self, deep: int) -> Node:
        self.limit(deep)
        if self.at == len(self.tokens):
            raise FormulaError("The formula ends too early.")
        what, value, *_ = self.tokens[self.at]
        self.at += 1
        if what == "number":
            if not float(value) <= 1e60:
                raise FormulaError(f"{value[:20]} is too large a number.")
            return self.node(what, float(value), NUMBER)
        if what == "text":
            return self.node(what, value.replace("''", "'"), TEXT)
        if what in ("column", "input"):
            known = self.columns if what == "column" else self.inputs
            if value not in known:
                raise FormulaError(f"There is no {what} {value}.{near(value, known)}")
            if known[value][0] == "list":
                raise FormulaError(f"{{{value}}} is a list, and a formula needs one value.")
            return self.node(what, value, known[value])
        if value == "(":
            inside = self.row(0, deep + 1)
            self.take(")")
            return inside
        if value == "-":
            return self.node("op", "-", NUMBER, self.has("-", NUMBER, self.one(deep + 1)))
        if what == "word" and self.next() == "(" and value in FUNCTIONS:
            self.at += 1
            parts = [self.row(0, deep + 1)]
            while self.next() == ",":
                self.at += 1
                parts.append(self.row(0, deep + 1))
            self.take(")")
            return self.node("call", value, self.call(value, parts), *parts)
        raise FormulaError(f"A formula can't hold {value!r} there. Columns stand in [brackets], texts in 'quotes', functions are {', '.join(FUNCTIONS)}, each with (.")

    def call(self, name: str, parts: list[Node]) -> Type:
        """What the function gives, once its parts are right."""
        n = len(parts)
        takes = {"round": (1, 2), "part": (3, 3), "join": (2, 100), "days": (2, 2), "if": (3, 3), "match": (4, 2000), "word": (3, 3), "power": (2, 2), "find": (2, 2), "start": (2, 2), "later": (3, 3)}.get(name, (1, 1))
        if not takes[0] <= n <= takes[1] or name == "match" and n % 2:
            raise FormulaError({"part": "part takes a text, where to start and how many characters: part([lot], 1, 3).", "days": "days takes two times: days([later], [earlier]).",
                                "if": "if takes a comparison and two values: if([a] > 1, 'high', 'low').", "join": "join takes two or more parts: join([tool], ' ', [step]).",
                                "power": "power takes a number and its power: power([x], 4).", "find": "find takes a text and what to look for in it: find([die], 'Y').", "word": "word takes a text, which word and what stands between them: word([lot], 1, '-').", **{f: f"{f} takes one time: {f}([made])." for f in CALENDAR},
                                "start": "start takes a time and a unit: start([made], 'week').", "later": "later takes a time, how many and a unit: later([made], 3, 'day').",
                                "match": "match takes a value, pairs, and what holds for the rest: match([type], 'P', 'Production', 'Other')."}.get(name, f"{name} takes one number."
                                if name in ("abs", "exp", "ln", "sqrt", "round") else f"{name} takes one value."))
        if name in ("abs", "exp", "ln", "power", "sqrt", "round"):
            for p in parts:
                self.has(name, NUMBER, p)
            return NUMBER
        if name == "is_empty":
            return TRUTH
        if name in CALENDAR:
            if parts[0].type[0] != "time":
                raise FormulaError(f"{name} takes a time, and {_named(parts[0])} is {_SAY[parts[0].type[0]]}.")
            return NUMBER
        if name == "days":
            if any(p.type[0] != "time" for p in parts):
                raise FormulaError("days takes two times: days([later], [earlier]).")
            self.same("days", *parts)
            return NUMBER
        if name in ("start", "later"):
            time, unit = parts[0], parts[-1]
            if time.type[0] != "time":
                raise FormulaError(f"{name} takes a time first, and {_named(time)} is {_SAY[time.type[0]]}.")
            if name == "later":
                self.has("later", NUMBER, parts[1])
            units = DAYS if time.type[1] == "any" else UNITS  # a day that somebody fills in has no hours
            if name == "start":
                units = (*units, "sunday")
            if unit.what != "text" or unit.value not in units:
                raise FormulaError(f"{name} needs its unit in quotes, one of {', '.join(units)}.")
            return time.type
        if name == "word" and (parts[2].what != "text" or not parts[2].value):
            raise FormulaError("word needs what stands between the words as a text in quotes: word([lot], 1, '-').")
        if name in ("part", "join", "word", "find", "upper", "lower", "trim", "length", "number"):
            for p in parts[:1] if name in ("part", "word") else parts:
                if p.type[0] not in ("category", "number"):
                    raise FormulaError(f"{name} takes texts and numbers, and {_named(p)} is {_SAY[p.type[0]]}.")
            for p in {"part": parts[1:], "word": parts[1:2]}.get(name, ()):
                self.has(name, NUMBER, p)
            return NUMBER if name in ("find", "length", "number") else TEXT
        if name == "if":
            self.has("if", TRUTH, parts[0])
            gives = parts[1:]
        else:
            key = parts[0]
            for p in parts[1:-1:2]:
                self.same("match", key, p)
                key = p if key.type[1] == "any" else key
            gives = [*parts[2:-1:2], parts[-1]]
        first = gives[0]
        for p in gives[1:]:
            self.same(name, first, p)
            first = p if first.type[1] == "any" else first
        return first.type


def _named(n: Node) -> str:
    """The piece of a formula, for a sentence about it."""
    if n.what == "number":
        return f"{n.value:g}"
    return {"column": f"[{n.value}]", "input": f"{{{n.value}}}", "text": f"'{str(n.value)[:30]}'", "call": f"{n.value}(...)"}.get(n.what, f"what {n.value} gives")


def near(word: object, words: Iterable[str]) -> str:
    """The word that was meant, or what there is."""
    return spec._near(word, sorted(words)) if words else " There are none."
