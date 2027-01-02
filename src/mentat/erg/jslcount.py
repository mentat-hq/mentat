"""How much of a JMP script there is, in steps, and how much of it stands in its mentat file. Counted from the script's own statements, so it is the same each time.

A step gets data, changes it, works out a statistic, draws a chart or writes a file. Comments, windows, prints, names and selections are none. What the
converter left out always counts as one, whatever it is, so a file that lacks something of a step never gets 100%. Nobody here can run JMP: the count says
what was carried over, never that results match."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .jsl import Node, Script
from .jslbase import CHANGES, HOLDERS, MAKES, STARTS, Found
from .jslcharts import NO_CHART, PLATFORMS

_CHOOSES = {"selectwhere", "clearselect", "invertrowselection", "setname", "include", "runscript", "datafilter"}  # no change by themselves
_WRITES = {"save", "saveas", "savedatabase", "savepicture", "savepdf", "savetextfile", "saveinteractivehtml"}
_WORKS_OUT = {"summarize", "quantile", "colquantile", "colmean", "colmedian", "colstddev", "colsum", "colminimum", "colmaximum", "colmin", "colmax", "colnumber", "colrank"}
_MORE = {"newtable", "sort", "sortbycolumn"}
WORDS = (_MORE | STARTS | MAKES | CHANGES | PLATFORMS | NO_CHART | _WRITES | _WORKS_OUT) - _CHOOSES
_HOLD = HOLDERS | {"if", "for", "while", "foreach", "function", "expr", "try", "eval", "match", "choose", "local", "newwindow", "buttonbox"}  # each part can be a statement
NAMED = 5  # lines in the sentence. The list below it has all


def _filters(node: Node) -> bool:
    """A filter that starts with some rows chosen. The file has the filter and asks a person which rows count, so it is never more than a part."""
    return any(n.calls("addfilter") and any(p.calls("where") for p in n.all()) for n in node.all())


def _acts(node: Node) -> bool:
    if node.kind == "send":
        if node.parts[-1].calls("datafilter", "addfilter"):
            return _filters(node)
        return node.parts[-1].kind in ("call", "name") and node.parts[-1].key in WORDS
    if node.kind == "sign" and node.said in ("=", "||=", "+=", "-=", "*=", "/="):  # :x[3] = 5
        to = node.parts[0].parts[0] if node.parts[0].kind == "index" else node.parts[0]
        return to.kind == "column" and not to.parts
    return node.calls(*WORDS)


def steps(node: Node, also: Iterable[int] = (), top: Node | None = None, now: bool = False) -> dict[int, Node]:
    """By where it starts, each statement in it that is a step, those in loops, functions and buttons too, but not the two last ones if it is about `now`.
    `also`: where something starts that makes its statement one."""
    top = top or node
    if _acts(node) or node.start in also and node.kind == "call":
        return {top.start: top}
    out: dict[int, Node] = {}
    for part in () if now and node.calls("function", "expr", "buttonbox") else node.parts:
        out |= steps(part, also, part if node.kind == "block" or node.calls(*_HOLD) else top, now)
    return out


def of_script(script: Script, also: Iterable[int] = ()) -> dict[int, Node]:
    return {at: one for node in script.statements for at, one in steps(node, also).items()}


@dataclass
class Count:
    all: int
    part: list[str]  # lines, as Found.where says them
    lost: list[str]

    def __str__(self) -> str:
        over = self.all - len(self.lost)
        said = f"{over} of {self.all} step{'s' * (self.all != 1)} converted" + f" ({100 * over // self.all}%)" * (bool(self.lost) or not self.part)
        if self.part:
            said += f", {len(self.part)} of them only in part: {lines(self.part)}"
        return said + "." + f" Left out: {lines(self.lost)}." * bool(self.lost)


def lines(which: list[str]) -> str:
    """"line 4", "lines 4, 7, 9", or with the file where it is an included one: "line 4, line 2 of limits.jsl"."""
    which = list(dict.fromkeys(which))
    more = f" and {len(which) - NAMED} more" if len(which) > NAMED else ""
    which = which[:NAMED]
    plain = len(which) > 1 and not any(" of " in one for one in which)
    return "lines " * plain + ", ".join(one.removeprefix("line " * plain) for one in which) + more


def count(found: Found, file: dict) -> Count | None:
    """How many steps of the script `file` has. None where that can't be told: a part of the script isn't there, or is made while it runs."""
    if found.uncounted or not found.script:
        return None
    line = found.script.line
    lost = {at: one for node in found.skipped for at, one in (steps(node) or {node.start: node}).items()}
    there: dict[int, Node] = {}
    by: dict[int, Node] = {}  # the statement that was run for each
    for node in found.ran:
        if not any(node.start <= one.start and one.end <= node.end and one is not node for one in found.ran):  # around others: those count
            there |= (new := steps(node, now=True))
            by |= dict.fromkeys(new, node)
    made: dict[int, list[bool]] = {}  # by where its statement starts, whether each table, step and chart that it made is still in the file
    for key, at in found.starts.items():
        if isinstance(key, tuple):
            kind, name, *step = key
            made.setdefault(at, []).append(name in file["charts"] if kind == "chart" else name in file["tables"] and (not step or step[0] in [s["id"] for s in file["tables"][name].get("steps", [])]))
    gone = found.tables.keys() - file["tables"].keys()
    short = {found.starts.get(said) for said in found.left_out}
    part = {}
    for at, node in there.items():
        own = by[at].start if line(by[at]) == line(node) else None
        kept = made.get(own, [not gone])  # one that made nothing of its own, such as a limit: of which table isn't known here
        if not any(kept):
            lost[at] = node
        elif not all(kept) or own is not None and own in short or _filters(node):
            part[at] = node
    part = {at: node for at, node in part.items() if at not in lost}
    total = there.keys() | lost.keys()
    return Count(len(total), *([found.where(line(which[at])) for at in sorted(which)] for which in (part, lost))) if total else None
