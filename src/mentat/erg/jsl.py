"""A JMP script (JSL) as a tree: calls, messages, columns, texts, numbers. Grammar only; jslread.py says what a script does.

It cuts the script with scrub.py's code and takes only a script that scrub.clean() has been through. A part that isn't understood becomes a node
of the kind "unread" and the rest is read on. Nothing here runs a script."""
from __future__ import annotations

import bisect
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .scrub import _Script, _Unclear, clean

DEEP = 60  # brackets and signs inside each other; no script that people write has more
_SIGNS = {"=": 1, "||=": 1, "+=": 1, "-=": 1, "*=": 1, "/=": 1, "=>": 1, "|": 2, "&": 3, "==": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
          "<<": 5, "||": 6, "+": 7, "-": 7, "*": 8, "/": 8, "^": 10}
_JOINED = {"||", "+", "*", "&", "|"}  # a long row of these is one node, not a deep tree


class JslError(ValueError):
    """Says in one sentence why a script can't be read."""


class _Bad(Exception):
    pass


@dataclass(slots=True)
class Node:
    """`kind`: text, number, name, column (parts: its table, if named), call, apply (a call of a result), send (a message, parts: to what, message;
    one part if it is an option), sign (an operator), index, list, matrix, block (statements), missing, nothing, unread."""
    kind: str
    said: str
    parts: list[Node] = field(default_factory=list)
    start: int = 0
    end: int = 0
    deep: int = 1

    @property
    def key(self) -> str:
        return key(self.said)

    def calls(self, *names: str) -> bool:
        return self.kind == "call" and (not names or self.key in names)

    def all(self) -> Iterator[Node]:
        waiting = [self]
        while waiting:
            yield (node := waiting.pop())
            waiting += reversed(node.parts)


def key(name: str) -> str:
    """To JMP, New Column and newcolumn are one name."""
    return re.sub(r"\s+", "", name).lower()


class Script:
    def __init__(self, text: str, base: int = 0, above: int = 0):
        """`text` may still hold passwords: they are taken out first. One that another script includes counts its letters from `base` on, and its lines from `above` on."""
        safe = clean(text)
        if safe is None:
            raise JslError("The script speaks of a password in a way that mentat can't take out for sure, so it isn't read.")
        self.text, self.hidden, self.base, self.above = safe, safe != text, base, above
        self.included: list[Script] = []
        try:
            self.cut = _Script(safe)
        except (_Unclear, LookupError):
            raise JslError("The script can't be read: a bracket, a quote or a comment in it has no end.") from None
        self.lines = [m.end() for m in re.finditer("\n", safe)]
        self.tokens, self.level = self.cut.tokens, 0
        self.starts = [base + t.start for t in self.tokens]
        self.loosely: dict[tuple[int, int], tuple[set[str], list[str]]] = {}
        whole = self._block(0, len(self.tokens))
        self.statements = whole.parts if whole.kind == "block" else [whole] if whole.kind != "nothing" else []

    def include(self, text: str) -> Script:
        """Another script whose nodes this one can tell of too."""
        last = self.included[-1] if self.included else self
        self.included.append(script := Script(text, last.base + len(last.text) + 1, last.above + len(last.lines) + 1))
        return script

    def _of(self, node: Node) -> Script:
        return next((s for s in reversed(self.included) if s.base <= node.start), self)

    def line(self, node: Node) -> int:
        of = self._of(node)
        return of.above + bisect.bisect(of.lines, node.start - of.base) + 1

    def source(self, node: Node, most: int = 160) -> str:
        """The statement for a person to read, without comments and without its texts: nobody can tell which of them is a name to sign in with."""
        if (of := self._of(node)) is not self:
            return of.source(node, most)
        out, end, long = [], node.start - self.base, 0
        first = bisect.bisect_left(self.starts, node.start)
        for i in range(first, bisect.bisect_left(self.starts, node.end, first)):
            t = self.tokens[i]
            out += [" "] * (t.start > end) + ['"…"' if t.kind == "s" and re.search(r"\w", t.text) else self.text[t.start:t.end]]
            end, long = t.end, long + len(out[-1])
            if long > most:
                break
        said = " ".join("".join(out).split())
        return said if len(said) <= most else said[:most - 1] + "…"

    def loose(self, node: Node) -> tuple[set[str], list[str]]:
        """Of a part without grammar: the names in it, and those that get a value, in their order."""
        if (of := self._of(node)) is not self:
            return of.loose(node)
        if (known := self.loosely.get((node.start, node.end))) is not None:
            return known
        first, names, sets = bisect.bisect_left(self.starts, node.start), set(), []
        for i in range(first, bisect.bisect_left(self.starts, node.end, first)):
            if self.tokens[i].kind == "n":
                names.add(key(self._spelled(i)))
            elif self._is(i, "=", "||=", "+=", "-=", "*=", "/="):
                at = i - 1
                while self._is(at, "]"):
                    at = self.cut.opened[at] - 1
                if at >= first and self.tokens[at].kind == "n":
                    sets.append(key(self._spelled(at)))
        self.loosely[node.start, node.end] = names, sets
        return names, sets

    def size(self, node: Node) -> int:
        """Its words and signs."""
        starts = self._of(node).starts
        return bisect.bisect_left(starts, node.end) - bisect.bisect_left(starts, node.start)

    def _is(self, i: int, *signs: str) -> bool:
        return self.cut._is(i, *signs)

    def _node(self, kind: str, said: str, parts: list[Node], first: int, behind: int) -> Node:
        node = Node(kind, said, parts, self.starts[first], self.base + self.tokens[behind - 1].end, 1 + max((p.deep for p in parts), default=0))
        if node.deep > 2 * DEEP:
            raise _Bad
        return node

    def _block(self, i: int, end: int) -> Node:
        """Statements with ; between them. One alone is itself."""
        first, parts = i, []
        while i < end:
            if (stop := min(self.cut.ends[i], end)) > i:
                parts.append(self._whole(i, stop))
            i = stop + 1
        if not parts:
            return Node("nothing", "")
        return parts[0] if len(parts) == 1 else Node("block", "", parts, self.starts[first], parts[-1].end, 1 + max(p.deep for p in parts))

    def _whole(self, i: int, stop: int) -> Node:
        """One expression, which has to end at `stop`. If it doesn't, or isn't understood, only this one is unread."""
        try:
            node, at = self._expression(i, 0, stop)
            if at == stop:
                return node
        except _Bad:
            pass
        return Node("unread", "", [], self.starts[i], self.base + self.tokens[stop - 1].end)

    def _inside(self, opener: int) -> list[Node]:
        """What stands in a bracket, with commas between."""
        end, first, parts = self.cut.close[opener], opener + 1, []
        i = first
        while i < end:
            i = self.cut.ends[i]
            if i >= end or self._is(i, ","):
                parts.append(self._block(first, min(i, end)))
                first = i + 1
            i += 1
        if first < end:  # it ends with a ;
            parts.append(self._block(first, end))
        while parts and parts[-1].kind == "nothing":
            parts.pop()
        return parts

    def _expression(self, i: int, least: int, stop: int) -> tuple[Node, int]:
        self.level += 1
        try:
            if self.level > DEEP or i >= stop:
                raise _Bad
            return self._more(*self._first(i, stop), i, least, stop)
        finally:
            self.level -= 1

    def _first(self, i: int, stop: int) -> tuple[Node, int]:
        t = self.tokens[i]
        if t.kind == "s":
            return self._node("text", t.text, [], i, i + 1), i + 1
        if t.kind == "d":
            if i + 1 < stop and self.tokens[i + 1].kind == "n" and self.tokens[i + 1].start == t.end:  # a date, such as 01Jan2026
                raise _Bad
            if not re.fullmatch(r"\d{1,40}\.?\d{0,40}([eE][+-]?\d{1,2})?", t.text):
                raise _Bad
            return self._node("number", t.text, [], i, i + 1), i + 1
        if t.kind == "n":
            if self._is(i + 1, "("):
                behind = self.cut.close[i + 1] + 1
                return self._node("call", self._spelled(i).replace("-", ""), self._inside(i + 1), i, behind), behind
            return self._node("name", self._spelled(i), [], i, i + 1), i + 1
        if t.text in "([{":
            behind = self.cut.close[i] + 1
            if t.text == "[":
                return self._node("matrix", "", [], i, behind), behind
            parts = self._inside(i)
            if t.text == "{":
                return self._node("list", "", parts, i, behind), behind
            if len(parts) != 1:
                raise _Bad
            return parts[0], behind
        if t.text == ":":
            at = i + 2 if self._is(i + 1, ":") else i + 1  # ::x is a variable of all scripts
            if at < stop and self.tokens[at].kind in "ns":  # :"a b" is a column too
                sharp = at == i + 1 and self.tokens[at].kind == "n" and self._is(at + 1, "#") and '"' not in self.text[self.tokens[at].start:self.tokens[at].end]  # :Test # is a column
                said = self._spelled(at) + sharp * f"{' ' * (self.tokens[at + 1].start > self.tokens[at].end if sharp else 0)}#"
                return self._node("column" if at == i + 1 else "name", "::" * (at > i + 1) + said, [], i, at + 1 + sharp), at + 1 + sharp
        if t.text in ("-", "!", "+", "<<"):
            node, at = self._expression(i + 1, 9 if t.text != "<<" else 6, stop)
            return self._node(*(("send", "") if t.text == "<<" else ("sign", t.text)), [node], i, at), at
        if t.text == "." and i + 1 < stop and self.tokens[i + 1].kind == "d" and self.tokens[i + 1].start == t.end:
            if not re.fullmatch(r"\d{1,40}([eE][+-]?\d{1,2})?", self.tokens[i + 1].text):
                raise _Bad
            return self._node("number", f".{self.tokens[i + 1].text}", [], i, i + 2), i + 2
        if t.text == ".":
            return self._node("missing", "", [], i, i + 1), i + 1
        raise _Bad

    def _more(self, left: Node, i: int, first: int, least: int, stop: int) -> tuple[Node, int]:
        joined = ""  # the sign that `left` was made with here, so that a || b || c is one node, and (a || b) stays its own
        while i < stop:
            t = self.tokens[i]
            if t.kind != "o":
                raise _Bad
            if t.text in "([" and least <= 11:
                behind = self.cut.close[i] + 1
                left, i, joined = self._node("apply" if t.text == "(" else "index", "", [left, *self._inside(i)], first, behind), behind, ""
            elif t.text == ":" and i + 1 < stop and self.tokens[i + 1].kind == "n" and not self._is(i - 1, ":"):
                left, i, joined = self._node("column", self._spelled(i + 1), [left], first, i + 2), i + 2, ""
            elif t.text in "+-" and self._is(i + 1, t.text) and i + 2 == stop:
                left, i = self._node("sign", t.text * 2, [left], first, stop), stop
            else:
                rank = _SIGNS.get(t.text)
                if rank is None:
                    raise _Bad
                if rank < least:
                    break
                right, at = self._expression(i + 1, rank if rank in (1, 10) else rank + 1, stop)
                if t.text in _JOINED and joined == t.text:
                    left.parts.append(right)
                    left.end, left.deep = right.end, max(left.deep, right.deep + 1)
                elif rank == 4 and joined in ("<", "<=") and t.text in ("<", "<="):  # a <= b < c
                    left = self._node("sign", "&", [left, self._node("sign", t.text, [left.parts[1], right], first, at)], first, at)
                elif rank == 4 and (joined == "&&" or _SIGNS.get(joined) == 4):
                    raise _Bad
                else:
                    left = self._node("send" if t.text == "<<" else "sign", t.text, [left, right], first, at)
                i, joined = at, t.text if left.said == t.text else "&&"
        return left, i

    def _spelled(self, i: int) -> str:
        """A name as the script writes it: also Name("a b") and "a b"n."""
        t = self.tokens[i]
        raw = self.text[t.start:t.end]
        if '"' in raw:
            raw = raw[raw.index('"') + 1:raw.rindex('"')].replace('\\!"', '"')
        return " ".join(raw.split())
