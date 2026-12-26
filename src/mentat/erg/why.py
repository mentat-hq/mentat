"""The answer to "why is this going bad?" and "what is related to it?": what the search found, in sentences that a model passes on as they are."""
from __future__ import annotations

from collections.abc import Callable

from . import chart, data, duck, layout, search, spec, stats

ROWS = 12  # of the table
NAMED = 6  # columns in one sentence


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    y, about = d.get("y"), layout.read(table, ask, d.get("dates") or "")
    if not y:
        able = [n for n in about.numbers if n not in about.coded]
        if len(able) != 1:
            return chart.Answer(f"Ask the user: which measurement do you mean? {_list(able, 8)}." if able else "The file has no column of measurements.")
        y = able[0]
    rows = f"(SELECT * FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)})" if d.get("where") else table.rows_sql
    found = search.search(rows, about, y, ask, leave=tuple({w[0] for w in d.get("where") or []}))
    one = about.unit or "row"
    if not found:
        return chart.Answer(f"There are too few {'rows' if one == 'row' else f'different values of {one}'} with {y} to search for a cause: it takes {search.LEAST}, and a step or a number to look at.")
    clear, stars = found.clear(), lambda p: f"{_chance(p)}{'*' if p < stats.LIMIT else ''}"
    said = chart.Answer(_head(y, clear, found, stars), test=clear[0].test if clear else None, count=f"{found.units:,} {'rows' if one == 'row' else f'values of {one}'}")
    said.table = [["step or number", "tool", "rows" if one == "row" else one, f"mean {y}", "against those made around the same time", "p"]]
    for f in found.finds:
        for t in f.tools[:3 if f in clear else 1]:
            said.table.append([f.column, t.name, f"{t.units:,}", chart.num(t.mean), f"{'+' if t.gap > 0 else ''}{chart.num(t.gap)}", stars(t.p)])
        if not f.tools and f.line:
            said.table.append([f.column, "", f"{found.units:,}", "", f"r = {f.line.r:+.2f}", stars(f.p)])
    said.table = said.table[:ROWS + 1]
    said.more = [line for line in (*(_also(y, f, clear[0], stars) for f in clear[1:NAMED]), *_doubts(y, clear, found), _means(clear, found), *_left_out([n for n in about.names if table.columns[n].different < 0.9 * about.units], about, found, one)) if line]
    return said


def _chance(p: float) -> str:
    """The calendar is shifted some hundred times, so nothing smaller than that can be said."""
    return "p < 0.01" if p < 0.0099 else chart.chance(p)


def _list(names: list[str], most: int = NAMED) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most:,} more" if len(names) > most else "")


def _tool(y: str, f: search.Find, stars: Callable) -> str:
    """One finding. Of two tools the lower one is named, whichever was used less."""
    t = f.tools[0]
    name = lambda t: f"{f.column} {t.name}" if t.name != search.EMPTY else f"an empty {f.column}"
    if f.wild:
        return f"{y} has more far-off readings with {name(t)} than with the others: {t.far} of {t.units:,} ({stars(t.p)})"
    if len(f.tools) == 2:
        low, high = sorted(f.tools, key=lambda t: t.gap)
        return f"{y} runs {chart.short(high.gap - low.gap) if not f.test or len(f.test.means) != 2 else chart.short(abs(next(iter(f.test.pairs.values())).gap))} lower with {name(low)} than with {name(high).removeprefix(f'{f.column} ')} ({stars(t.p)})"
    return f"{y} runs {chart.short(t.gap)} {'lower' if t.gap < 0 else 'higher'} with {name(t)} than with the others around the same time ({stars(t.p)})"


def _number(y: str, f: search.Find, stars: Callable) -> str:
    if not f.line:
        return f"{y} moves with {f.column} ({stars(f.p)})"
    return f"{y} {'falls' if f.line.r < 0 else 'rises'} by {chart.short(f.line.slope)} for each 1 more of {f.column} (r = {f.line.r:.2f}, {stars(f.p)})"


def _head(y: str, clear: list[search.Find], found: search.Result, stars: Callable) -> str:
    if clear:
        f = clear[0]
        together = f" {_list([f.column, *dict.fromkeys(f.same)])} ran nearly the same rows, so nobody can tell from this file which of them it is." if f.same else ""
        return (_tool if f.tools else _number)(y, f, stars) + "." + together
    if not found.finds:
        return f"Nothing could be searched for a cause of {y}."
    f = found.finds[0]
    return f"No step, tool or number stands out behind {y}. The strongest was {f.column}{f' {f.tools[0].name}' if f.tools else ''}, {_chance(f.p)}, which is above 0.05."


def _also(y: str, f: search.Find, first: search.Find, stars: Callable) -> str:
    return "" if f.column in first.same else f"Besides, {(_tool if f.tools else _number)(y, f, stars)}."


def _doubts(y: str, clear: list[search.Find], found: search.Result) -> list[str]:
    said = [f"{f.column} looks bad too, but only because it goes with {f.behind}: with {f.behind} held fixed nothing is left of it." for f in found.finds if f.behind][:3]
    said += [f"{f.column} is nearly {y} itself (r = {f.near:.2f}): the same reading twice, or what drives it." for f in clear if f.near]
    if clear and not clear[0].tools:
        said.append(f"That doesn't show that {clear[0].column} causes it.")
    if found.copies:
        said.append(f"Left out, since they are {y} again: {_list([c for c, _ in found.copies])}.")
    if found.far >= search.WILD and not any(f.wild for f in clear):
        said.append(f"{found.far:,} readings lie far from those around them, on no step's tool more than on the others.")
    return said


def _means(clear: list[search.Find], found: search.Result) -> str:
    many = f"all {found.searched:,} columns searched" if found.searched > 1 else "the one column searched"
    if clear:
        return f"{_chance(clear[0].p)} is below 0.05, so this is significant*. It counts {many}: with the dates shifted {search.SHIFTS} times, a column came out this strong in fewer than 5 of 100. It doesn't show what went wrong there."
    size = f" A tool with a quarter of the rows would have been found from a difference of about {chart.short(found.visible)} on." if found.visible else ""
    return f"The p counts {many}, so something this strong turns up by chance alone.{size}" if found.finds else ""


def _left_out(names: list[str], about: layout.Layout, found: search.Result, one: str) -> list[str]:
    said = [f"Can't be told from time, since the tool changed fewer than {search.TURNS} times: {_list(found.turns)}."] if found.turns else []
    if found.rounds:
        said.append(f"The tools of {_list(found.rounds)} take turns in a fixed order, so a bad one there can be missed.")
    if about.split:
        said.append(f"Not searched, they differ inside one {one}: {_list(about.split)}.")
    if names:
        said.append(f"Not searched, too many different values: {_list(names)}.")
    if found.units < found.of:
        said.append(f"The search took every {round(found.of / found.units)}th of {found.of:,}.")
    if about.question:
        said.append(f'Ask the user: {about.question} Then add "dates": step, measurement or neither.')
    return said
