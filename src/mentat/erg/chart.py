"""From a chart's description to its numbers and the sentences about them. Agents and the terminal read the text; picture.py draws the same numbers.

Nothing here is worked out by the model: the test is chosen by what the data looks like, and every p says what it means.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import data, duck, picture, spec, stats

SHOWN = 20  # rows of a table in the text
CELLS = 200_000  # groups times shared times


@dataclass
class Answer:
    head: str  # the one sentence that answers the question
    table: list[list[str]] = field(default_factory=list)  # the first row names the columns
    more: list[str] = field(default_factory=list)  # what the test says, and what was decided on the way
    test: stats.Groups | None = None
    said: list[str] = field(default_factory=list)  # those of `more` that explain the test
    page: Path | None = None  # the picture, to open in a browser

    def text(self) -> str:
        rows = self.table[:SHOWN + 1] if len(self.table) <= SHOWN + 1 else [*self.table[:SHOWN // 2 + 1], *self.table[-SHOWN // 2:]]
        grid = [f"| {' | '.join(c.replace('|', '/') for c in r)} |" for r in rows]
        if grid:
            grid.insert(1, "|" + " --- |" * len(rows[0]))
        left = [f"{len(self.table) - len(rows):,} rows in the middle aren't listed."] if len(self.table) > len(rows) else []
        return "\n\n".join(p for p in (self.head, "\n".join(grid), "\n".join(left + self.more)) if p)


def answer(path: str | Path, description: str | dict | None = None, home: Path | None = None, stopped: Callable[[], bool] = lambda: False,
           say: Callable[[str], None] = lambda text: None, draw: bool = False) -> Answer:
    """The text for one chart, and with `draw` its picture, or what is in the file if there is no description. Raises DataError with a sentence that says how to fix it."""
    table = data.table(path, home, stopped, say)
    notes = [f"Note: {n}." for n in table.notes[:8]] + ([f"Note: {len(table.notes) - 8} more columns were changed like these."] if len(table.notes) > 8 else [])
    if not description:
        return Answer(f"{Path(path).name}: {table.rows:,} rows, {len(table.columns):,} columns\n{spec.listed(table.columns)}" + "".join(f"\n{n}" for n in notes))
    try:
        d = json.loads(description) if isinstance(description, str) else description
    except ValueError as e:
        raise duck.DataError(f"The description is one JSON object, and this isn't valid JSON: {e}.") from None
    if isinstance(d, dict) and isinstance(d.get("ask"), str):
        return Answer(f"Ask the user: {d['ask']}")
    if wrong := spec.problem(d, table.columns):
        raise duck.DataError(wrong)
    used = {d.get(f) for f in ("x", "y", "group")} | {w[0] for w in d.get("where") or []}

    def ask(sql):
        return duck.query(sql, table.files, stopped=stopped, say=say)
    found = KINDS[d["chart"]](d, table, ask)
    found.more += [f"Note: {n}." for n in table.notes if n.split(": ")[0] in used or ": " not in n]
    if draw and d["chart"] != "compare":
        found.more.append("Only compare has a picture so far, this one is text.")
    elif draw:
        try:
            drawn = picture.compare(d, table, _rows(d, table), ask, found)
            found.page = picture.save(drawn, f"{table.source}\n{json.dumps(d, sort_keys=True)}", home) if drawn else None
        except (duck.DataError, OSError, ValueError, ArithmeticError, LookupError) as e:  # the numbers above hold all the same
            found.more.append(f"The picture couldn't be drawn: {e}")
    return found


# ---- how numbers and chances are written ----

def num(x: float | None) -> str:
    """Four digits that matter, and no more."""
    if x is None:
        return ""
    if x == 0 or not math.isfinite(x):
        return "0" if x == 0 else str(x)
    digits = max(0, 3 - math.floor(math.log10(abs(x))))
    if digits > 9 or abs(x) >= 1e15:
        return re.sub(r"\.?0*e([+-])0*", r"e\1", f"{x:.3e}")
    said = f"{x:,.{digits}f}"
    return said.rstrip("0").rstrip(".") if "." in said else said


def chance(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {math.floor(p * 1000) / 1000 if p < stats.LIMIT else p:.3f}" if p < 0.1 else f"p = {p:.2f}"


def short(x: float) -> str:
    return num(float(f"{abs(x):.3g}"))


def _often(p: float) -> str:
    return "less than once in 1,000 tries" if p < 0.001 else f"about {max(1, round(p * 1000))} times in 1,000" if p < 0.01 else f"about {max(1, round(p * 100))} times in 100"


def _rows(d: dict, table: data.Table, x: str = "{x}", y: str = "{y}") -> str:
    """The rows to look at under names of our own, x, y and g: a file's own column called x or n must not get in the way."""
    of = {f: duck.name(d[f]) if d.get(f) else "NULL" for f in ("x", "y")}
    g = f"left(regexp_replace(coalesce(CAST({duck.name(d['group'])} AS VARCHAR), '(empty)'), '\\s+', ' ', 'g'), 60)" if d.get("group") else "''"
    return f"(SELECT {x.format(**of)} AS x, {y.format(**of)} AS y, {g} AS g FROM (SELECT * FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)}))"


# ---- groups ----

def _compare(d: dict, table: data.Table, ask: Callable) -> Answer:
    rows = ask(f"""SELECT g, count(*) n, avg(y)::DOUBLE m, coalesce(var_samp(y), 0)::DOUBLE v, median(y)::DOUBLE mid, quantile_cont(y, 0.25)::DOUBLE low,
      quantile_cont(y, 0.75)::DOUBLE high FROM {_rows(d, table)} WHERE y IS NOT NULL AND g <> '(empty)' GROUP BY 1 ORDER BY m DESC, 1""")[0]
    if not rows:
        return Answer(f"No row has both {d['y']} and {d['group']}" + (" under these filters." if d.get("where") else "."))
    found = Answer("", [[d["group"], "readings", "mean", "median", "middle half", "spread (SD)"]] + [
        [r["g"], f"{r['n']:,}", num(r["m"]), num(r["mid"]), f"{num(r['low'])} to {num(r['high'])}", num(math.sqrt(r["v"])) if r["n"] > 1 else ""] for r in rows])
    few = [r["g"] for r in rows if r["n"] < 2]
    groups = {r["g"]: (r["n"], r["m"], r["v"]) for r in rows if r["n"] > 1}
    if len(groups) < 2:
        found.head = f"There is nothing to compare: {'only ' + rows[0]['g'] + ' is left' if len(rows) == 1 else 'fewer than two groups have two readings or more'}."
        return found
    test, how, moved = _over(d, table, ask, groups) if d.get("x") else (None, "", None)
    test = test or stats.welch(groups)
    if moved is not None or how.startswith("The groups were"):  # the test knows means over the shared times, the table those over all readings
        same = f" within the same {d['x']}"
    else:
        same = ""
    found.test, test.counts = test, {r["g"]: r["n"] for r in rows}
    found.head, letters = _headline(d, test, same), test.letters()
    if letters:
        found.table[0].append("same letter = can't be told apart")
        for r, line in zip(rows, found.table[1:]):
            line.append(letters.get(r["g"], ""))
    solid, equal = test.solid(), [r["g"] for r in rows if r["n"] > 1 and not r["v"]]
    small = [g for g in groups if g not in solid]
    found.said = [verdict(d["group"], test) + (f" {how}" if how else "")] + [moved] * bool(moved) + (
        [f"Under {stats.FEW} readings, so the headline doesn't rest on them: {call(d['group'], *small[:10])}."] if small else []) + (
        [f"All readings are the same in {call(d['group'], *equal[:10])}, so chance looks smaller there than it may be."] if equal else []) + (
        [f"Only one reading, too few to test: {call(d['group'], *few[:10])}."] if few else [])
    found.more += [found.said[0], *pairs(test), *found.said[1:]]
    return found


def _over(d: dict, table: data.Table, ask: Callable, groups: dict) -> tuple[stats.Groups | None, str, str | None]:
    """Groups that were measured at the same times or batches are compared within each of them."""
    named = ", ".join(map(duck.text, groups))
    cells = ask(f"""WITH cells AS (SELECT g, x, count(*) n, avg(y)::DOUBLE m, coalesce(var_samp(y), 0)::DOUBLE v FROM {_rows(d, table)} WHERE y IS NOT NULL AND x IS NOT NULL AND g IN ({named}) GROUP BY 1, 2)
      SELECT * FROM cells QUALIFY count(*) OVER (PARTITION BY x) = {len(groups)} ORDER BY x, g LIMIT {CELLS + 1}""")[0]
    names, places = sorted(groups), list(dict.fromkeys(c["x"] for c in cells))
    if len(cells) > CELLS:
        return None, f"They share too many values of {d['x']} to compare within each, so all readings were compared at once.", None
    if len(places) < 2:
        return None, f"The groups don't share values of {d['x']}, so all readings were compared at once.", None
    by = {(c["g"], c["x"]): (c["n"], c["m"], c["v"]) for c in cells}
    test = stats.blocks({g: [by[g, p][1] for p in places] for g in names})
    test.test = f"ANOVA within each {d['x']}"
    how = f"The groups were compared within each of the {len(places):,} values of {d['x']} they share."
    each = stats.changes(by) if len(cells) <= 20_000 else None
    moved = None
    if each and each[2] < stats.LIMIT:
        moved = f"The gaps between the groups aren't the same at every {d['x']} ({chance(each[2])}*), so look at them there too."
    return test, how, moved


def call(group: str, *names: str) -> str:
    """Names for a sentence: "P2 and P4", or "code 4, 8 and 15" where a bare number wouldn't say what it is."""
    names = sorted(names, key=lambda g: (0, float(g), g) if re.fullmatch(r"\d+(\.\d+)?", g) else (1, 0, g))
    said = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return said if all(re.search(r"[^\W\d_]", g) for g in names) else f"{group} {said}"


def news(d: dict, test: stats.Groups, more: str = "") -> str:
    """What the comparison found, in a few words, `more` right after them. It rests on groups with enough readings, and claims only what the pairs support."""
    group, solid, clear = d["group"], test.solid(), test.clear()
    if test.p >= stats.LIMIT:
        return f"The groups of {group} can't be told apart in {d['y']}{more}"
    thin = any(test.counts.get(g, stats.FEW) < stats.FEW for g in solid)
    but = f" (some have under {stats.FEW} readings)" if thin else ""
    if split := test.split():
        rest = f"every other {group}"
        if len(solid) < len(test.means):
            rest, but = "the rest", f" (groups with under {stats.FEW} readings left out)"

        def told(one):
            who = call(group, *one.groups) if len(one.groups) <= 8 else f"{len(one.groups)} of the {len(test.means)} groups of {group}"
            if one.gap is None:
                return f"{who} {'is' if len(one.groups) == 1 else 'are each'} clearly {one.side} most others"
            return f"{who} {'runs' if len(one.groups) == 1 else 'run'} {short(one.gap)} or more {one.side}"
        said = f"{told(split[0])} {rest} in {d['y']}{more}" + "".join(f", {told(one)}" for one in split[1:]) + but
        return said[0].upper() + said[1:] if group.isalpha() and said.startswith(f"{group} ") else said
    if pair := next((p for p in clear if set(p) <= set(solid)), None):
        return f"{call(group, pair[0])} runs {short(test.pair(*pair).gap)} above {call(group, pair[1])} in {d['y']}{more}{but}"
    return f"{d['y']} differs between the groups of {group}{more}, but no single pair {'with enough readings ' if clear else ''}is clear"


def _headline(d: dict, test: stats.Groups, same: str) -> str:
    solid = set(test.solid())
    if not test.split() and (pair := next((p for p in test.clear() if set(p) <= solid), None)):
        low, high = test.span(*pair)
        same += f", 95% range {num(low)} to {num(high)}"
    said, p = news(d, test, same), chance(test.p) + "*" * (test.p < stats.LIMIT)
    return f"{said[:-1]}, {p})." if re.search(r"readings( left out)?\)$", said) else f"{said} ({p})."


def verdict(group: str, test: stats.Groups) -> str:
    if test.p >= stats.LIMIT:
        return (f"{test.test}: {chance(test.p)} is above 0.05, so this is not significant. If all groups had the same mean, a difference this big would turn up "
                f"{_often(test.p)}. That doesn't prove that they are the same.")
    small = ""
    if test.share is not None and test.share < 0.05:
        small = f" Significant but small: {group} explains {'under 1' if test.share < 0.01 else round(test.share * 100)}% of the variation."
    return f"{test.test}: {chance(test.p)} is below 0.05, so this is significant*. If all groups had the same mean, a difference this big would turn up {_often(test.p)}.{small}"


def pairs(test: stats.Groups) -> list[str]:
    solid = test.solid()
    clear = [pair for pair in test.clear() if set(pair) <= set(solid)]
    told = clear[:6]
    if not told or len(test.means) < 3:
        return []
    said = []
    for a, b in told:
        low, high = test.span(a, b)
        said.append(f"- {a} is {num(test.pair(a, b).gap)} above {b} (95% range {num(low)} to {num(high)}, {chance(test.pair(a, b).p)}*)")
    rest = f", the {len(told)} largest of {len(clear)}" if len(clear) > len(told) else ""
    few = f" between groups with {stats.FEW} readings or more" if len(solid) < len(test.means) else ""
    return [f"Pairs that differ{rest}{few}; each p already allows for all {len(test.pairs):,} pairs ({'Games-Howell' if test.share is not None else 'Tukey'}):", *said]


# ---- numbers against numbers, and one number alone ----

def _scatter(d: dict, table: data.Table, ask: Callable) -> Answer:
    time = table.columns[d["x"]].kind == "time"
    rows = ask(f"""SELECT g, count(*) n, stddev_samp(x)::DOUBLE sx, stddev_samp(y)::DOUBLE sy, CASE WHEN min(x) < max(x) AND min(y) < max(y) THEN corr(y, x) END r
      FROM {_rows(d, table, "(epoch({x}) / 86400)::DOUBLE" if time else "{x}::DOUBLE", "{y}::DOUBLE")} WHERE x IS NOT NULL AND y IS NOT NULL GROUP BY 1 ORDER BY n DESC, 1""")[0]
    lines = [(r, stats.line(r["n"], r["sx"], r["sy"], r["r"]) if r["n"] > 2 and r["r"] is not None else None) for r in rows]
    step, many = " per day" if time else f" per 1 {d['x']}", len(lines)
    ps = [None if one is None or time else min(1.0, one.p * many) for _, one in lines]  # a p for each group has to allow for all of them
    found = Answer("", [[d.get("group") or "all", "points", "r", f"{d['y']}{step}", *([] if time else ["95% range", "p"])]] + [
        [r["g"] or "all", f"{r['n']:,}", *((f"{one.r + 0:.2f}".replace("-0.00", "0.00"), num(one.slope), *([] if time else [f"{num(one.low)} to {num(one.high)}", chance(p) + "*" * (p < stats.LIMIT)])) if one
          else ("", "", *([] if time else ["", "too few or all the same"])))] for (r, one), p in zip(lines, ps)])
    both = [(r, one, p) for (r, one), p in zip(lines, ps) if one]
    clear = [b for b in both if b[2] is not None and b[2] < stats.LIMIT]
    if not both:
        found.head = f"There are too few different values to say whether {d['y']} moves with {d['x']}."
    elif time:
        going = [(r, one) for r, one, _ in both if one.p * many < stats.LIMIT]  # what even this lenient test can't see is no trend
        found.head = f"{d['y']} shows no clear trend over {d['x']}." if not going else f"{d['y']} on average per day: " + ", ".join(
            f"{r['g'] + ' ' if r['g'] else ''}{'up' if one.slope > 0 else 'down'} {num(abs(one.slope))}" for r, one in going[:6]) + "."
        found.more.append("No p here: neighbours in time resemble each other, so a straight line through them looks surer than it is.")
    elif not clear:
        found.head = f"{d['y']} doesn't clearly move with {d['x']}" + (f" ({chance(both[0][2])})." if many == 1 else " in any group.")
        found.more.append(f"{chance(min(b[2] for b in both))} is above 0.05, so this is not significant.")
    else:
        found.head = f"{d['y']} moves with {d['x']}: " if many > 1 else ""
        found.head += "; ".join(f"{r['g'] + ' ' if r['g'] else d['y'] + ' '}{'rises' if one.r > 0 else 'falls'} by {num(abs(one.slope))}{step} (r = {one.r:.2f}, {chance(p)}*)" for r, one, p in clear[:6]) + "."
        found.more.append(f"{chance(max(c[2] for c in clear))} is below 0.05, so this is significant*{f'. It allows for all {many} groups' if many > 1 else ''}. That doesn't show that {d['x']} causes it.")
    return found


def _histogram(d: dict, table: data.Table, ask: Callable) -> Answer:
    rows = ask(f"""SELECT g, count(y) n, count(*) - count(y) gaps, avg(y)::DOUBLE m, stddev_samp(y)::DOUBLE s, quantile_cont(y::DOUBLE, [0, 0.01, 0.25, 0.5, 0.75, 0.99, 1])::DOUBLE[] q
      FROM {_rows(d, table)} GROUP BY 1 ORDER BY n DESC, 1""")[0]
    gaps, rows = sum(r["gaps"] for r in rows), [r for r in rows if r["n"]]
    if not rows:
        return Answer(f"No row has a value of {d['y']}" + (" under these filters." if d.get("where") else "."))
    found = Answer("", [[d.get("group") or "all", "values", "mean", "spread (SD)", "lowest", "1%", "25%", "median", "75%", "99%", "highest"]] + [
        [r["g"] or "all", f"{r['n']:,}", num(r["m"]), num(r["s"]), *map(num, r["q"])] for r in rows])
    r = rows[0]
    found.head = f"Half of the {d['y']} values{' of ' + r['g'] if r['g'] else ''} lie between {num(r['q'][2])} and {num(r['q'][4])}, the median is {num(r['q'][3])}."
    if gaps:
        found.more.append(f"Rows without a value of {d['y']}: {gaps:,}.")
    return found


def _bar(d: dict, table: data.Table, ask: Callable) -> Answer:
    stat = d.get("stat") or ("mean" if d.get("y") else "count")
    along = table.columns[d["x"]].kind in ("time", "number")  # in the order of x, else the highest first
    value = "count(*)" if stat == "count" else f"{'avg' if stat == 'mean' else stat}(y)"
    rows = ask(f"""SELECT CAST(place AS VARCHAR) x, * EXCLUDE (place) FROM (SELECT x place, g, ({value})::DOUBLE v, {'count(*)' if stat == 'count' else 'count(y)'} n
      FROM {_rows(d, table, f"date_trunc('{d['per']}', {{x}})" if d.get("per") else "{x}")} WHERE x IS NOT NULL GROUP BY 1, 2 HAVING v IS NOT NULL) ORDER BY {'place, g' if along else 'v DESC, place, g'} LIMIT {CELLS + 1}""")[0]
    if len(rows) > CELLS:
        raise duck.DataError(f"{d['x']} has too many different values to show each." + (' Add "per": hour, day, week or month.' if table.columns[d["x"]].kind == "time" else ' Take "scatter".'))
    if not rows:
        return Answer("No row is left to show.")
    what, split = "rows" if stat == "count" else f"{stat} of {d['y']}", bool(d.get("group"))
    for r in rows:
        r["x"] = r["x"].removesuffix(" 00:00:00")
    top, low = max(rows, key=lambda r: r["v"]), min(rows, key=lambda r: r["v"])
    ends = [f"{num(r['v'])} ({r['x']}{', ' + r['g'] if split else ''})" for r in (top, low)]
    found = Answer(f"{what[0].upper()}{what[1:]}: " + (f"all the same, {num(top['v'])}." if top["v"] == low["v"] else f"highest {ends[0]}, lowest {ends[1]}."))
    groups, week = sorted({r["g"] for r in rows}), d["x"] + (", week from" if d.get("per") == "week" else "")
    if split and len(groups) <= 8:  # one column per group, so that a row can be read across
        by = {(r["x"], r["g"]): num(r["v"]) for r in rows}
        body = [[x[:60], *(by.get((x, g), "") for g in groups)] for x in dict.fromkeys(r["x"] for r in rows)]
        found.table = [[week, *(f"{what}, {g}" if g == groups[0] else g for g in groups)]]
    else:
        body = [[r["x"][:60], *([r["g"]] if split else []), num(r["v"]), *([] if stat == "count" else [f"{r['n']:,}"])] for r in rows]
        found.table = [[week, *([d["group"]] if split else []), what, *([] if stat == "count" else ["readings"])]]
    if along and len(body) > SHOWN:
        found.more.append(f"{SHOWN} of {len(body):,} are listed, evenly spread.")
        body = [body[round(i * (len(body) - 1) / (SHOWN - 1))] for i in range(SHOWN)]
    found.table += body
    return found


def _wafer(d: dict, table: data.Table, ask: Callable) -> Answer:
    raise duck.DataError("Wafer maps can't be drawn yet. A histogram of the same column shows how its values are spread.")


KINDS = {"compare": _compare, "scatter": _scatter, "histogram": _histogram, "bar": _bar, "line": _bar, "wafer": _wafer}
