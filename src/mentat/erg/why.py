"""The answer to "why is this going bad?" and "what is related to it?": what the search found, in sentences that a model passes on as they are."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, replace

from . import chart, columns, data, duck, layout, search, slide, spec, stats

ROWS = 12  # of the table
DRAWN = 5_000_000  # rows: the search takes a part of more, a chart reads them all, about 5 s a million
NAMED = 6  # columns in one sentence


def answer(d: dict, table: data.Table, ask: Callable) -> chart.Answer:
    y, about = d.get("y"), layout.read(table, ask, d.get("dates") or "")
    if not y:
        able = [n for n in about.numbers if len(set(table.columns[n].values or "ab")) > 1]
        if len(able) != 1:
            return chart.Answer(f"{chart.ASK}which measurement do you mean? {_list(able, 8)}." if able else "The file has no column of measurements.")
        y = able[0]
        if wrong := spec.problem(d | {"y": y}, table.columns, table.tall):
            raise duck.DataError(wrong)
        d["y"] = y  # the caller tells what was changed in this column
    rows = f"(SELECT * FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)})" if d.get("where") else table.rows_sql
    rows, about, held = _with_y(rows, y, about, d, table, ask)
    fixed = tuple({c for c, op, v in d.get("where") or [] if op == "=" or op == "in" and len(v) == 1})
    found = search.search(rows, about, y, ask, leave=fixed)
    one = about.unit or "row"
    if not found and not [c for c in (*about.steps, *about.coded, *about.numbers) if c not in (y, *fixed, *about.split)]:
        return chart.Answer(f"The file has no step, tool or number besides {y} that could be searched for a cause.")
    if not found:
        return chart.Answer(f"There are too few {'rows' if one == 'row' else f'different values of {one}'} with {y} to search for a cause: it takes {search.LEAST}.")
    clear, stars = found.clear(), lambda p: f"{_chance(p)}{'*' if p < stats.LIMIT else ''}"
    said = chart.Answer(_head(y, clear, found, stars), test=clear[0].test if clear else None, count=f"{found.units:,} {_many(one)}")
    said.table = [["step or number", "tool", "rows" if one == "row" else one, f"mean {y}", "against those made around the same time", "p"]]
    for f in found.finds:
        for t in f.tools[:3 if f in clear else 1]:
            said.table.append([f.column, t.name, f"{t.units:,}", chart.num(t.mean), f"{'+' if t.gap > 0 else ''}{chart.num(t.gap)}", stars(t.p)])
        if not f.tools and f.line:
            said.table.append([f.column, "", f"{f.units:,}", "", f"r = {f.line.r:+.2f}", stars(f.p)])
    said.table = said.table[:ROWS + 1] if len(said.table) > 1 else []
    said.rows = [{"column": f.column, "p": f.p, "tools": [asdict(t) for t in f.tools[:3]], "line": asdict(f.line) if f.line else None} for f in found.finds]
    broken = [c for c in (y, *about.numbers) if max(abs(float(table.columns[c].low or 0)), abs(float(table.columns[c].high or 0))) >= columns.HUGE]
    moved = slide.find(rows, about, y, ask, leave=fixed, known=clear)
    said.shows = _shows(d, clear, moved, about, table, ask)
    said.more = [line for line in (*(_also(y, f, {s for g in clear[:i] for s in g.same}, stars) for i, f in enumerate(clear[:NAMED]) if i), _slides(y, moved, clear, "tools and settings" if about.coded else "tools"), *_doubts(y, clear, found, one), f"Numbers too far from 0 to be real count as empty: {_list(broken)}." if broken else "", _means(clear, found, one), *_left_out([c for c in about.averaged if c != y], [s for s in about.split if s not in fixed], [n for n in about.names if held[n].different < 0.9 * about.units], about, found, one, about.dates.get(y) or about.row_date)) if line]
    if not about.dates and not about.row_date:  # the order of the file is all there is
        near = lambda text: text.replace("around the same time", "close by in the file").replace("with the dates shifted", "with the order shifted").replace("those made close", "those close")
        said.head, said.table[:1], said.more = near(said.head), [[near(c) for c in row] for row in said.table[:1]], [near(line) for line in said.more]
    return said


def _with_y(rows: str, y: str, about: layout.Layout, d: dict, table: data.Table, ask: Callable) -> tuple[str, layout.Layout, dict[str, columns.Column]]:
    """Wafers that stand once in the file, and the few with `y` at four sites: in the whole file no wafer repeats, so the four would pass for independent.
    Where the rows with `y` alone have a unit, only they are searched, by it. Else all stays as it is: a batch may have its tools on other rows than its `y`.
    So it does where the file's unit repeats on the rows with `y`, or brings others to them. A run number that stands on one reading each does neither, and the wafer counts."""
    where, same = d.get("where") or [], (rows, about, table.columns)
    if not where and not table.columns[y].empty:
        return same
    has = search.sane(y)
    mine = f"(SELECT * FROM {rows} WHERE {has} IS NOT NULL)"
    n = ask(f"SELECT count(*) n FROM {mine}")[0][0]["n"]
    if not n or n == table.rows:
        return same
    if unit := about.unit and duck.name(about.unit):
        its = ask(f"SELECT count(*) units, sum(y)::BIGINT n, count(*) FILTER (y < n) mixed FROM (SELECT count({has}) y, count(*) n FROM {rows} WHERE {unit} IS NOT NULL GROUP BY {unit} HAVING y > 0)")[0][0]
        if its["mixed"] > its["units"] / 100 or (its["n"] or 0) >= layout.UNIT * its["units"]:
            return same
    held = columns.held(table.columns, mine, n, ask)
    its = layout.read(replace(table, rows_sql=mine, rows=n, columns=held), ask, d.get("dates") or "")
    if its.unit in (None, about.unit) or held[its.unit].kind == "number" and not columns.names(its.unit):  # a pressure stays the same too while the recipe does
        return same
    if any(c != (table.tall and table.tall.parameter) for c, *_ in where) and table.rows >= layout.UNIT * table.columns[its.unit].different:
        return same  # a lot with several chambers is no unit, and keeping the wafers of one chamber doesn't make it one
    return mine, its, held


def _shows(d: dict, clear: list[search.Find], moved: slide.Slide | None, about: layout.Layout, table: data.Table, ask: Callable) -> tuple[dict, chart.Answer] | None:
    """The chart that shows the first sentence, for the search draws none: without it the person saw whichever chart the model asked for beside it.
    None if no chart says the same, since one that contradicts the answer is worse than none."""
    y, f = d["y"], clear[0] if clear else None
    if table.rows > DRAWN:
        return None
    when = next((c for c in (about.dates.get(f.column) if f else None, about.dates.get(y), about.row_date) if c and table.columns[c].kind == "time"), None)
    if f and f.tools:
        first = {"chart": "compare", "y": y, "group": f.column}
        able = [first | {"x": when}, first] if when else [first]  # within the same days first, as the search does: a tool that ran in a bad week looks guilty
    elif f:
        able = [{"chart": "scatter", "x": f.column, "y": y}]
    else:
        able = [{"chart": "line", "x": when, "y": y} | ({"per": per} if (per := spec.step(table.columns[when])) else {})] if moved and moved.dated and when else []
    for one in able:
        one |= {"where": d["where"]} if d.get("where") else {}
        try:
            said = None if spec.problem(one, table.columns, table.tall) else chart.KINDS[one["chart"]](one, table, ask)
            if said and (not f or _agrees(f, said)):
                return one, said
        except (duck.DataError, ArithmeticError):
            continue
    return None


def _agrees(f: search.Find, said: chart.Answer) -> bool:
    """Whether the chart's own title points at the same tool on the same side, or in the same direction."""
    if not f.tools:
        return any(r.get("p", 1) < stats.LIMIT and f.line and r["r"] * f.line.r > 0 for r in said.rows)
    t, test = f.tools[0], said.test
    if f.wild or not test or test.p >= stats.LIMIT or t.name not in (solid := test.solid()):
        return False
    solid, side = sorted(solid, key=test.means.get), "below" if t.gap < 0 else "above"
    if t.name != solid[0 if t.gap < 0 else -1]:
        return False
    apart = test.split() if len(solid) > 2 else []
    return not apart or t.name in apart[0].groups and apart[0].side == side


def _chance(p: float) -> str:
    """The calendar is shifted some hundred times, so nothing smaller than that can be said."""
    return "p < 0.01" if p < 0.0099 else chart.chance(p)


def _many(one: str) -> str:
    return "rows" if one == "row" else f"values of {one}"


def _list(names: list[str], most: int = NAMED) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most:,} more" if len(names) > most else "")


def _and(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _two(f: search.Find) -> list[search.Tool]:
    """The two tools that ran nearly all batches, the lower one first, if they lie apart. Nobody can tell then which of them is off."""
    a, b = f.tools[0], max(f.tools[1:], key=lambda t: t.units, default=None)
    return sorted((a, b), key=lambda t: t.gap) if b and a.gap * b.gap < 0 and a.units + b.units >= 0.9 * sum(t.units for t in f.tools) else []


def _name(f: search.Find, t: search.Tool) -> str:
    return f"{f.column} {t.name}" if t.name != search.EMPTY else f"an empty {f.column}"


def _tool(y: str, f: search.Find, stars: Callable) -> str:
    """One finding. Of two tools the lower one is named, whichever was used less."""
    t = f.tools[0]
    if f.wild:
        return f"{y} has more values far off with {_name(f, t)} than with the others: {t.far} of {t.units:,} ({stars(t.p)})"
    if two := _two(f):
        low, high = two
        return f"{y} runs {chart.short(high.gap - low.gap if not f.test else f.test.means[high.name] - f.test.means[low.name])} lower with {_name(f, low)} than with {_name(f, high).removeprefix(f'{f.column} ')} ({stars(t.p)})"
    return f"{y} runs {chart.short(t.gap)} {'lower' if t.gap < 0 else 'higher'} with {_name(f, t)} than with the others around the same time ({stars(t.p)})"


def _number(y: str, f: search.Find, stars: Callable) -> str:
    if not f.line:
        return f"{y} moves with {f.column} ({stars(f.p)})"
    return f"{y} {'falls' if f.line.r < 0 else 'rises'} by {chart.short(f.line.slope)} for each 1 more of {f.column} (r = {f.line.r:.2f}, {stars(f.p)})"


def _head(y: str, clear: list[search.Find], found: search.Result, stars: Callable) -> str:
    if clear:
        f = clear[0]
        return (_tool if f.tools else _number)(y, f, stars) + "." + _together(f)
    if found.same:
        return f"{y} is the same everywhere."
    if not found.finds:
        return f"Nothing could be searched for a cause of {y}."
    f = found.finds[0]
    return f"No step, tool or number stands out behind {y}. The strongest was {f.column}{f' {f.tools[0].name}' if f.tools else ''}, {_chance(f.p)}, which is above 0.05."


def _also(y: str, f: search.Find, told: set[str], stars: Callable) -> str:
    part = f" It goes with {' and '.join(f.maybe)}, so it may add to that or only go along." if f.maybe else ""
    return "" if f.column in told else f"Besides, {(_tool if f.tools else _number)(y, f, stars)}.{_together(f)}{part}"


def _together(f: search.Find) -> str:
    return f" {(_and if len(f.same) < NAMED else _list)([f.column, *dict.fromkeys(f.same)])} go together almost everywhere, so nobody can tell from this file which of them it is." if f.same else ""


def _slides(y: str, found: slide.Slide | None, clear: list[search.Find], tools: str) -> str:
    """What the search leaves out on purpose: everything gets lower together."""
    if not found:
        return ""
    since = "from the start" if not found.start else f"from around {found.start}" if found.dated else f"from around place {found.start}"
    said = f"{'Apart from that, ' if clear else ''}{y} {'also ' if clear else ''}{'falls' if found.size < 0 else 'rises'} {'over time' if found.dated else 'along the file'}: by about {chart.short(found.size)} {since} to the end"
    if (many := found.clear + len(found.unsure)) > 1 and found.clear > len(found.unsure):
        said += f", on all {many} {tools} that ran before and after" if not found.unsure else f", clearly on {found.clear} of the {many} {tools} that ran before and after, not clearly on {_list(found.unsure, 3)}"
        if clear and not found.changed:  # "no single tool explains it" beside a bad machine was read as "it's not a machine"
            return f"{said}. This file doesn't show why. That is a separate finding: {_still(y, clear[0])}.{_along(found)}"
        said += "" if found.changed else ", so no single tool explains it"
    said += f". {_list(found.changed, 3)} changed over the same time, so this file can't tell whether that is the reason." if found.changed else ". This file doesn't show why."
    return said + _along(found)


def _still(y: str, f: search.Find) -> str:
    """The first finding again, short, with the tool that _tool() names."""
    if not f.tools:
        return f"{y} still moves with {f.column}"
    if f.wild:
        return f"{y} still has more values far off with {_name(f, f.tools[0])}"
    if two := _two(f):
        return f"{y} is still lower with {_name(f, two[0])} than with {_name(f, two[1]).removeprefix(f'{f.column} ')}"
    return f"{y} is still {'lower' if f.tools[0].gap < 0 else 'higher'} with {_name(f, f.tools[0])} than with the others"


def _along(found: slide.Slide) -> str:
    return f" {_list(found.along, 3)} moved over the same time, which is worth a look but proves nothing." if found.along else ""


def _doubts(y: str, clear: list[search.Find], found: search.Result, one: str) -> list[str]:
    said = [f"{f.column} stands out too, but only because it goes with {f.behind}: with {_and([f.behind, *f.held])} held fixed nothing is left of it." for f in found.finds if f.behind][:3]
    said += [f"{f.column} is nearly {y} itself (r = {f.near:.2f}): the same reading twice, or what drives it." for f in clear if f.near]
    if clear and not clear[0].tools:
        said.append(f"That doesn't show that {clear[0].column} causes it.")
    if found.copies:
        said.append(f"Left out, since they are {y} again: {_list([c for c, _ in found.copies])}.")
    odd = [f for f in found.finds if f.odd and not f.behind]
    said += [f"Of the {found.far:,} {_many(one)} that lie far from those around them, {f.odd.far:,} are with {f.column} {f.odd.name}, more than its share." for f in odd if not f.wild][:3]
    if found.far >= search.WILD and not odd:
        said.append(f"{found.far:,} {_many(one)} lie far from those around them, and no tool has clearly more of them than the others.")
    return said


def _means(clear: list[search.Find], found: search.Result, one: str) -> str:
    many = f"all {found.searched:,} columns searched" if found.searched > 2 else "both columns searched" if found.searched == 2 else "the one column searched"
    if clear:
        return f"{_chance(clear[0].p)} is below 0.05, so this is significant*. It counts {many}: with the dates shifted {found.shifts} times, a column came out this strong in fewer than 5 of 100. It doesn't show what went wrong there."
    size = f" A tool with a quarter of the {_many(one)} would have been found from a difference of about {chart.short(found.visible)} on." if found.visible else ""
    return f"The p counts {many}, so something this strong turns up by chance alone.{size}" if found.finds else ""


def _left_out(averaged: list[str], split: list[str], names: list[str], about: layout.Layout, found: search.Result, one: str, dated: str | None) -> list[str]:
    said = [f"Can't be told from time, since the tool changed fewer than {search.TURNS} times: {_list(found.turns)}."] if found.turns else []
    if found.rounds:
        said.append(f"The tools of {_list(found.rounds)} take turns in a fixed order, so a bad one there can be missed.")
    if found.steady:
        said.append(f"Can't be told from time, since {'it goes' if len(found.steady) == 1 else 'they go'} one way all along: {_list(found.steady)}.")
    if averaged:
        said.append(f"Searched only by the mean of each {one}, since the values differ inside one: {_list(averaged)}.")
    if found.undated:
        said.append(f"{found.undated:,} {_many(one)} have no {dated} and stand where they are in the file. If the file isn't in order of time, a cause among them can be missed or wrongly blamed.")
    if about.repeats:
        said.append(f"Each row counted on its own, though {about.repeats} stands on several. If rows with the same {about.repeats} belong together, the p is too small and the difference may be too.")
    if split:
        said.append(f"Not searched, since the values differ inside one {one}: {_list(split)}.")
    if names:
        said.append(f"Not searched, too many different values: {_list(names)}.")
    if found.units < found.of:
        said.append(f"The search took {found.units:,} of {found.of:,} {_many(one)}, evenly spread.")
    if about.question:
        said.append(f'Ask the user: {about.question} Then add "dates": "step", "measurement" or "neither".')
    return said
