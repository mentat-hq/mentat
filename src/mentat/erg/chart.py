"""From a chart's description to its numbers and the sentences about them. Agents and the terminal read the text.

Nothing here is worked out by the model: the test is chosen by what the data looks like, and every p says what it means.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

from . import columns, data, duck, fit, odd, points, spec, stats, tall

SHOWN = 20  # rows of a table in the text
ASK = "Ask the user: "  # how an answer starts that is a question
CELLS = 200_000  # groups times shared times
MOMENTS, PART = odd.SORTED, 64  # with more different times than this one in PART is looked at, for each would need its own place in memory


@dataclass
class Answer:
    head: str  # the one sentence that answers the question
    table: list[list[str]] = field(default_factory=list)  # the first row names the columns
    more: list[str] = field(default_factory=list)  # what the test says, and what was decided on the way
    test: stats.Groups | None = None
    said: list[str] = field(default_factory=list)  # those of `more` that explain the test
    count: str = ""  # how many readings there are, and how many of them the test used
    same: str = ""  # " within the same day", if so
    out: list[str] = field(default_factory=list)  # groups that are in the table but not in the test
    rows: list[dict] = field(default_factory=list)  # what the table was made of: groups, or the x, g and v of bars and lines
    what: str = ""  # what v is
    heat: dict = field(default_factory=dict)  # of a heatmap: what its picture needs beside the cells
    plot: dict | None = None  # what its picture shows (plot.py), if asked for
    shows: tuple[dict, Answer] | None = None  # the chart of another kind that shows what this answer says, as its description and its own answer (why.py)
    moves: bool = False  # the gaps between the groups depend on x, which matters more than their average
    used: tuple[int, str] | None = None  # how many readings were compared within x, and the SQL that picks them out of rows called r

    def text(self) -> str:
        rows = self.table[:SHOWN + 1] if len(self.table) <= SHOWN + 1 else [*self.table[:SHOWN // 2 + 1], *self.table[-SHOWN // 2:]]
        grid = [f"| {' | '.join(c.replace('|', '/') for c in r)} |" for r in rows]
        if grid:
            grid.insert(1, "|" + " --- |" * len(rows[0]))
        left = [f"{len(self.table) - len(rows):,} rows in the middle aren't listed."] if len(self.table) > len(rows) else []
        return "\n\n".join(p for p in (self.head, "\n".join(grid), "\n".join(left + self.more)) if p)


def answer(path: str | Path | data.Table, description: str | dict | None = None, home: Path | None = None, stopped: Callable[[], bool] = lambda: False,
           say: Callable[[str], None] = lambda text: None, room: int = 0, picture: bool = False, limits: dict | None = None, held: dict | None = None) -> Answer:
    """The text for one chart, or what is in the file if there is no description, in about `room` characters.
    `picture`: also with what a picture of it shows, `limits` of y in it. `held`: what stays as it was before a filter (chartfilter.py): the axes, and
    in `picks` how many choices of groups there were. Raises DataError with a sentence that says how to fix it."""
    table = path if isinstance(path, data.Table) else data.table(path, home, stopped, say)
    notes = [f"Note: {n}." for n in table.notes[:8]] + ([f"Note: {len(table.notes) - 8} more columns were changed like these."] if len(table.notes) > 8 else [])
    if not description:
        rest = (f"\n{tall.says(table.tall)}" if table.tall and table.tall.sure else "") + (f"\n{table.holds}" if table.holds else "") + "".join(f"\n{n[:300] if room else n}" for n in notes)
        return Answer(f"{Path(table.source).name}: {table.rows:,} rows, {len(table.columns):,} columns\n{spec.listed(table.columns, room and max(1, room - len(rest) - 100))}{rest}")
    try:
        d = json.loads(description) if isinstance(description, str) else description
    except ValueError as e:
        raise duck.DataError(f"The description is one JSON object, and this isn't valid JSON: {e}.") from None
    if isinstance(d, dict) and isinstance(d.get("ask"), str):
        return Answer(ASK + d["ask"])
    if wrong := spec.problem(d, table.columns, table.tall):
        raise duck.DataError(wrong)

    def ask(sql):
        return duck.query(sql, table.files, stopped=stopped, say=say)
    _huge(d, table, ask)
    if held:
        d = d | {"held": held}
    try:
        found = KINDS[d["chart"]](d, table, ask)
    except ArithmeticError:
        raise duck.DataError(f"The numbers of {d.get('y') or d.get('x')} are too large or too far apart to compute with. Keep the plausible ones with \"where\".") from None
    if picture and not found.head.startswith(ASK):
        from . import plot
        found.plot = plot.of(*(found.shows or (d, found)), table, ask, limits)
    if d.get("where") and not found.head.startswith(ASK):  # in the first sentence: an answer about a part stood below the whole file's and seemed to contradict it
        found.head = f"This covers only the rows with {spec.told(d['where'])}. {found.head}"
    used = {d.get(f) for f in ("x", "y", "group", "phase")} | {w[0] for w in d.get("where") or []}
    found.more += [f"Note: {n}." for n in table.notes if n.split(": ")[0] in used or ": " not in n]
    if table.tall and (odd := tall.note(d, table.tall, *spec.parameters(d.get("where") or [], table.tall, table.columns))):
        found.more.append(f"Note: {odd}")
    if d["chart"] == "compare" and not d.get("x") and any(c.kind == "time" for c in table.columns.values()):
        found.more.append('This compares whole groups, whenever their rows were made. "why" compares rows or batches with those made around the same time.')
    return found


def _huge(d: dict, table: data.Table, ask: Callable) -> None:
    """One 1e308 among the readings leaves no mean and no spread, so the answer says how to leave it out."""
    for c in dict.fromkeys(d[f] for f in ("y", "x") if d.get(f)):
        about = table.columns[c]
        if about.kind != "number" or max(abs(float(about.low or 0)), abs(float(about.high or 0))) < columns.HUGE:
            continue
        one = ask(f"SELECT min({duck.name(c)})::DOUBLE low, max({duck.name(c)})::DOUBLE high FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)}")[0][0]
        low, high = one["low"] or 0, one["high"] or 0
        if out := [[c, op, end] for op, end, far in (("<", columns.HUGE, high >= columns.HUGE), (">", -columns.HUGE, low <= -columns.HUGE)) if far]:
            raise duck.DataError(f"{c} goes from {num(low)} to {num(high)}, and numbers that far from 0 mostly stand for a missing value. "
                                 f'To leave them out add to "where": {", ".join(map(json.dumps, out))}.')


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
    """Rounded, but never up to the limit: 0.0497 as 0.050 would look like it isn't below 0.05."""
    return "p < 0.001" if p < 0.001 else f"p = {min(p, 0.049) if p < stats.LIMIT else p:.3f}" if p < 0.1 else f"p = {p:.2f}"


def short(x: float) -> str:
    return num(float(f"{abs(x):.3g}"))


def _often(p: float) -> str:
    if p < 0.001:
        return "less than once in 1,000 tries"
    n, of = (round(p * 1000), "1,000") if p < 0.01 else (round(p * 100), "100")
    return f"about {'once' if n == 1 else f'{n} times'} in {of}"


def named(column: str) -> str:
    """The values of a column as names on one line, as SQL."""
    return f"left(regexp_replace(coalesce(CAST({duck.name(column)} AS VARCHAR), '(empty)'), '\\s+', ' ', 'g'), 60)"


def _rows(d: dict, table: data.Table, x: str = "{x}", y: str = "{y}", h: str = "NULL") -> str:
    """The rows to look at under names of our own, x, y, g, what holds readings together, h, and the row in the file, i: a file's own column called x or n must not get in the way."""
    of = {f: duck.name(d[f]) if d.get(f) else "NULL" for f in ("x", "y")}
    g = named(d["group"]) if d.get("group") else "''"
    return f"(SELECT {x.format(**of)} AS x, {y.format(**of)} AS y, {g} AS g, {h} AS h, {duck.name(table.row)} AS i FROM (SELECT * FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)}))"


# ---- groups ----

def _compare(d: dict, table: data.Table, ask: Callable, read: str = "", again: points.Points | None = None) -> Answer:
    """`read`: "full" takes wild readings as they are, "ranks" takes each reading's place in the order of all. Else both are done beside it if there are wild ones.
    `again`: what counts as one point, where it is known from the rows that are compared."""
    group, held = d["group"], again or points.find(d, table.columns, table.rows, lambda h: _rows(d, table, h=h), ask)
    if held.within:
        found = _compare(d | {"x": held.within, "unit": held.by or "reading"}, table, ask, read)
        if not found.same:
            return _compare(d | {"unit": held.within}, table, ask, read)
        if found.test:
            line = f'If the same {held.within} means something else in every {group}, add "unit": "{held.within}".'
            found.said.insert(2, line)
            found.more.append(line)
        return found
    given, asked, d = d, d.get("unit"), d | ({"unit": held.by} if held.by and d.get("x") and points.person(d["x"]) else {})
    parts, by = [f"CAST({duck.name(c)} AS VARCHAR)" for c in held.by], " and ".join(held.by)
    source = _rows(d, table, h=f"CASE WHEN {' OR '.join(f'{p} IS NULL' for p in parts)} THEN uuid()::VARCHAR ELSE [{', '.join(parts)}]::VARCHAR END") if parts else _rows(d, table)
    kept, far, thin_far = odd.wild(source, ask) if not read else (odd.ranks(source, ask) if read == "ranks" else source, {}, [])
    point = f"(SELECT g, h, avg(y)::DOUBLE y FROM {kept} WHERE y IS NOT NULL GROUP BY 1, 2)" if parts else kept
    every = _rows(d, table, h=f"[{', '.join(parts)}]") if parts else source
    left, rows = ask([f"SELECT count(*) FILTER (y IS NULL) y, count(*) FILTER (y IS NOT NULL AND g = '(empty)') g, count(*) FILTER (y IS NOT NULL AND g <> '(empty)' AND ({' OR '.join(f'h[{i}] IS NULL' for i in range(1, len(parts) + 1)) or 'false'})) h FROM {every};", f"""SELECT * FROM
      (SELECT g, n, q[2]::DOUBLE mid, q[1]::DOUBLE low, q[3]::DOUBLE high, least, most FROM (SELECT g, count(*) n, {'[0, 0, 0]' if read == 'ranks' else 'quantile_cont(y, [0.25, 0.5, 0.75])'} q, min(y)::DOUBLE least, max(y)::DOUBLE most FROM {source} WHERE y IS NOT NULL AND g <> '(empty)' GROUP BY 1))
      JOIN (SELECT g, count(*) k, avg(y)::DOUBLE m, coalesce(var_samp(y), 0)::DOUBLE v FROM {point} WHERE y IS NOT NULL GROUP BY 1) USING (g) ORDER BY m DESC, g;"""])
    if not rows:
        return Answer(f"No row has both {d['y']} and {group}" + (" under these filters." if d.get("where") else "."))
    readings, counted, few = sum(r["n"] for r in rows), sum(r["k"] for r in rows), [r["g"] for r in rows if r["k"] < 2]
    each, by = by or "reading", by if counted < readings else ""
    groups = {r["g"]: (r["k"], r["m"], r["v"]) for r in rows if r["k"] > 1}
    found = Answer("", out=few, count=f"{readings:,} reading{'s' * (readings > 1)}" + (f", {counted:,} points" if by else ""))
    notes = [f"Rows without {c} left out: {left[0][f]:,}." for f, c in (("y", d["y"]), ("g", group)) if left[0][f]]
    means = {r["g"]: r["m"] for r in rows}
    if held.alone:
        found.head = f"Each {group} has only one {by}, so nobody can tell whether the {group} or the {by} makes a difference in {d['y']}."
        notes.insert(0, '"unit": "reading" compares the readings all the same.')
    elif len(groups) < 2:
        found.head = f"There is nothing to compare: {'only ' + rows[0]['g'] + ' is left' if len(rows) == 1 else 'fewer than two groups have two ' + ('points' if by else 'readings') + ' or more'}."
    else:
        test, how, found.same = _over(d, table, ask, kept, bool(by), groups, found) if d.get("x") else (None, "", "")
        if found.same is None:  # the lots, or the operators, go on over several x
            found = _compare({f: v for f, v in d.items() if f not in ("x", "per")} | ({"unit": asked or held.by} if asked or again else {}), table, ask, read)
            found.said.insert(1, how)
            found.more.append(how)
            return found
        if d.get("x") and not (again or held.by or asked or read):  # the rows that drop out of a comparison within x must not hide those that repeat: wafers that stand once do
            n, where = found.used or (table.rows - table.columns[d["x"]].empty, "x IS NOT NULL")
            if n < (readings if test else table.rows):
                again = points.find(d, table.columns, table.rows, lambda h: f"(WITH r AS {_rows(d, table, h=h)} SELECT * FROM r WHERE {where})", ask, table.rows - n if test else 0)
                if again.by and not again.alone:
                    return _compare(given, table, ask, read, again)
        if not test and d.get("x") and points.holds(d["x"]) and not asked:  # every lot ran on one tool only
            found = _compare({f: v for f, v in d.items() if f not in ("x", "unit")} | ({} if points.person(d["x"]) else {"unit": d["x"]}), table, ask, read)
            found.said.insert(1, line := f"No {d['x']} is shared by the groups, so they can't be compared within one.")
            found.more.append(line)
            return found
        sizes = sorted(n for n, _, _ in groups.values())
        thin = by and sizes[len(sizes) // 2] < stats.FEW and sizes[-1] <= 2 * sizes[0]  # too few points to know each group's own spread; with uneven groups one shared spread misleads
        unsure = [g for g, (n, _, _) in groups.items() if n < 3 or n < stats.FEW and 4 * n <= sizes[-2]] if not test and not thin and sum(n >= stats.FEW for n in sizes) > 1 else []
        found.out = found.out + unsure  # so few hardly show a group's own spread, and beside large groups they would hide what those show
        test = found.test = test or (stats.pooled if thin else stats.welch)({g: v for g, v in groups.items() if g not in unsure})
        if found.test.of == "means":  # one per day and group, whatever the readings of a day belong to
            by, held.said, found.count = "", [], found.count.replace(f", {counted:,} points", "")
        if far:  # a gap has to be clear in the order of the readings too: many wild ones on one tool move even a mean that holds them in
            full, ranks = (_compare(given, table, ask, kind, replace(held)).test for kind in ("full", "ranks"))
            test.agree(ranks)
        test.of, means = "points" if by else "readings", means | test.means
        if (picks := (d.get("held") or {}).get("picks", 1)) > 1 and not read:  # which groups to compare was chosen after a look at all of them
            test.times(picks)
            found.same += f", all {picks:,} choices of groups counted"
        rows.sort(key=lambda r: (-means[r["g"]], r["g"]))
        found.head = _headline(d, test, found)
        if far and (g := odd.most(far, {r["g"]: r["n"] for r in rows})):
            found.head += f" {call(group, g)} has {far[g]:,} of the {sum(far.values()):,} wild readings, more than its share, so look at those too."
        equal, small = [g for g, (_, _, v) in groups.items() if not v and g not in unsure], [g for g, n in test.counts.items() if n < stats.FEW and g not in test.solid()]
        one = test.of[:-1]
        found.said = [verdict(group, test)] + ([_wild(group, far, full)] if far else []) + [held.first] * bool(held.first) + [how] * bool(how) + (
            [f"{readings:,} readings count as {counted:,} points: one mean per {', '.join(held.by)} and {group}, because readings of the same {by} resemble each other." + (f" {left[0]['h']:,} without {' or '.join(held.by)} count one by one." if left[0]["h"] else "")] if by else []) + held.said + (
            [f"Under {stats.FEW} {one}s, so the headline doesn't rest on them: {call(group, *small[:10])}."] if small else []) + (
            [f"All {one}s are the same in {call(group, *equal[:10])}, so chance looks smaller there than it may be."] if equal else []) + (
            [f"Only one {each}, too few to test: {call(group, *few[:10])}."] if few else []) + (
            [f"Under {stats.FEW} {one}s, too few to test beside the others: {call(group, *unsure[:10])}."] if unsure else [])
    found.rows = rows
    letters = found.test.letters() if found.test else None
    found.table = [[group, "readings", *(["points"] if by else []), "mean, wild ones held in" if far else "mean", "median", "middle half", "spread (SD)", *(["same letter = can't be told apart"] if letters else [])]] + [
        [r["g"], f"{r['n']:,}", *([f"{r['k']:,}"] if by else []), num(means[r["g"]]), num(r["mid"]), f"{num(r['low'])} to {num(r['high'])}", num(math.sqrt(r["v"])) if r["k"] > 1 else "", *([letters.get(r["g"], "")] if letters else [])] for r in rows]
    if thin_far and found.test:
        found.said.append(f"Some readings in {call(group, *thin_far[:10])} lie far from the rest there, but under {odd.LEAST} readings are too few to tell whether they are wild, so they count in full.")
    found.said += notes
    found.more += [*found.said[:1], *(pairs(found.test) if found.test else []), *found.said[1:]]
    return found


def _wild(group: str, far: dict[str, int], plain: stats.Groups | None) -> str:
    """Where the wild readings are, what was done about them, and what the test gives without that."""
    n, first = sum(far.values()), list(far.items())[:6]
    where = f" in {call(group, *far)}" if len(far) == 1 else ": " + ", ".join(f"{k:,} in {call(group, g)}" for g, k in first) + (f" and {n - sum(k for _, k in first):,} in others" if len(far) > 6 else "")
    return (f"{n:,} wild reading{'s lie' if n > 1 else ' lies'} far from the rest of the same {group}{where}. Nothing was left out, but no reading counts for more than "
            f"{odd.CLIP} spreads from the middle of its {group}, also in the mean and the SD: a few wild ones can hide or make a difference. The p is the larger of this test's and of the same test on ranks."
            + (f" With every reading in full the test gives {chance(plain.p)}." if plain else ""))


GRAINS = ("", "hour", "day", "week", "month")


def _over(d: dict, table: data.Table, ask: Callable, source: str, held: bool, groups: dict, found: Answer) -> tuple[stats.Groups | None, str, str | None]:
    """Groups that were measured at the same times or in the same categories are compared within each of them. Times are cut to hours, days and
    so on until the groups share at least half of the readings: exact minutes are hardly ever the same. Test, how it was done and " within the same day",
    or None for that if what counts as one point goes on over several x, and only a comparison without x is fair."""
    x, timed, names = d["x"], table.columns[d["x"]].kind == "time", sorted(groups)
    grains = [d["per"]] if d.get("per") else GRAINS if timed else ("",)
    cut = {g: f"date_trunc('{g}', x)" if g else "x" for g in grains}
    mine = f"{source} WHERE y IS NOT NULL AND x IS NOT NULL AND g IN ({', '.join(map(duck.text, names))})"
    every = ask(f"SELECT count(*) n FROM {source} WHERE y IS NOT NULL AND g IN ({', '.join(map(duck.text, names))})")[0][0]["n"]
    part = {g: PART if not g and min(every, table.columns[x].different) > MOMENTS else 1 for g in cut}

    def places(g: str, of: int) -> str:
        return f"""SELECT '{g}' grain, count(*) * {of} places, coalesce(sum(n), 0)::BIGINT * {of} n FROM
          (SELECT count(*) n FROM {mine}{f' AND hash(x) % {of} = 0' if of > 1 else ''} GROUP BY {cut[g]} HAVING count(DISTINCT g) = {len(names)})"""
    shared = {r["grain"]: r for r in ask(" UNION ALL ".join(places(g, part[g]) for g in cut))[0]}
    fits = [g for g in cut if shared[g]["places"] > 1 and 2 * shared[g]["n"] >= every]
    grain = next((g for g in fits if (g == fits[0] or shared[g]["places"] >= stats.FEW) and not (held and _spans(mine, cut[g], ask))), None)  # two months say less than thirty lots
    if fits and grain is None:  # center and edge of one wafer are no two wafers, and a lot that ran for ten days is no ten lots
        return None, f"What counts as one point has several {'times' if timed else 'values'} of {x}, so its mean over them was compared, not each {x} by itself" + (
            ": if all groups drift over time, part of a difference can come from that." if timed else "."), None
    if grain is None and len(names) > 2:  # a tool that ran one batch must not stop the others from being compared within theirs
        for few in dict.fromkeys(tuple(r["g"] for r in rows if 4 * r["n"] <= max(4, *(r["n"] for r in rows))) for rows in ask([
                f"SELECT g, count(DISTINCT {at}) n FROM {mine} GROUP BY g ORDER BY g;" for at in cut.values()])):
            lone = list(few)
            if not lone or len(names) - len(lone) < 2:
                continue
            found.out = found.out + lone
            test, how, same = _over(d, table, ask, source, held, {g: v for g, v in groups.items() if g not in lone}, found)
            if test:
                return test, f"{how} Too few {'times' if timed else 'values'} of {x}, so left out of the test: {call(d['group'], *lone[:10])}.", same
            found.out = found.out[:-len(lone)]
    if grain is None or shared[grain]["places"] * len(names) > CELLS:
        most = max((r for r in shared.values() if r["places"] > 1), key=lambda r: r["n"], default={"n": 0, "grain": None})
        some = f"Only {'about ' if part.get(most['grain'], 1) > 1 else ''}{most['n']:,} of {every:,} readings have a value of {x} that all groups share" if grain is None and most["n"] else f"The groups don't share values of {x}" if grain is None else f"They share too many values of {x}"
        return None, f"{some}, so all {'points' if held else 'readings'} were compared at once" + (": if all of them drift over time, part of a difference can come from that." if timed else "."), ""
    if part[grain] > 1:  # few enough to count them all
        shared[grain] = ask(places(grain, 1))[0][0]
    level = timed or points.level(x)  # days and lots have a level of their own; shifts come back and mean the same each time
    cells = ask(f"""SELECT g, p, count(*) n, avg(y)::DOUBLE m, coalesce(var_samp(y), 0)::DOUBLE v FROM (SELECT g, {cut[grain]} p, {'avg(y)' if held else 'y'}::DOUBLE y FROM {mine}{' GROUP BY 1, 2, h' if held else ''})
      GROUP BY 1, 2 QUALIFY count(*) OVER (PARTITION BY p) = {len(names)} ORDER BY p, g""")[0]
    by, places = {(c["g"], str(c["p"])): (c["n"], c["m"], c["v"]) for c in cells}, list(dict.fromkeys(str(c["p"]) for c in cells))
    word = f"{grain}s" if grain else f"values of {x}"
    used = f"{shared[grain]['n']:,} of {every:,} readings" if shared[grain]["n"] < every else f"all {every:,} readings"
    if shared[grain]["n"] < every:
        found.count += f", {shared[grain]['n']:,} compared"
    mine_too = mine.removeprefix(f"{source} WHERE ")
    found.used = shared[grain]["n"], f"{mine_too} AND {cut[grain]} IN (SELECT {cut[grain]} FROM r WHERE {mine_too} GROUP BY 1 HAVING count(DISTINCT g) = {len(names)})"
    how = f"The groups were compared within each of the {len(places):,} {word} they share, with {used}."
    each = stats.changes(by) if len(cells) <= 20_000 else None
    # A person works much the same on every tool, so the lots each one ran are compared, unless the gaps seem to change from one to the next
    test, crew = None if level else stats.inside(by), points.person(x) and d.get("unit", "reading") != "reading"
    if crew and ask(f"SELECT count(*) n FROM (SELECT 1 FROM {mine} GROUP BY g, h HAVING count(DISTINCT x) > 1)")[0][0]["n"]:
        crew = False  # a lot that several operators measured
    if crew and each and (pooled := stats.inside(by)):
        lots = [sum(n for (g, _), (n, _, _) in by.items() if g == name) for name in names]
        if table.columns[x].kind == "number" and table.columns[x].low == "1":
            crew = False
            how += f" {x} 1 may be someone else in each {d['group']}, so each {x} counts once."
        elif max(lots) >= 2 * min(lots):  # one shared spread would mislead
            how += f" One {d['group']} has far fewer {'points' if held else 'readings'} than another, so each {x} counts once."
        elif each[2] >= stats.ALIKE:
            test = pooled
            how += f" The gaps look the same for each {x} ({chance(each[2])}), so every {'point' if held else 'reading'} counts."
        elif each[2] >= stats.LIMIT:
            how += f" The gaps may change with {x}, which so few {'points' if held else 'readings'} can't rule out ({chance(each[2])}), so each {x} counts once."
            if pooled.p < stats.LIMIT:
                how += f" If every {x} works the same in each {d['group']}: {news(d, pooled)} ({chance(pooled.p)})."
    if not test:
        test = stats.blocks({g: [by[g, p][1] for p in places] for g in names})
        test.of = "means"
    test.test = f"ANOVA within each {grain or x}"
    if each and each[2] < stats.LIMIT:
        found.moves = crew or not level
        how += f" The gaps between the groups aren't the same at every {grain or x} ({chance(each[2])}*), so look at them there too."
    return test, how, f" within the same {grain or x}"


def _spans(mine: str, at: str, ask: Callable) -> bool:
    """Whether what counts as one point often goes on over several of these times or values. Then neighbouring ones share a lot, and are no evidence of their own."""
    seen = ask(f"SELECT count(*) FILTER (n > 1) many, count(*) n FROM (SELECT count(DISTINCT {at}) n FROM {mine} GROUP BY g, h)")[0][0]
    return seen["many"] > 0.1 * seen["n"]


def call(group: str, *names: str) -> str:
    """Names for a sentence: "P2 and P4", or "codes 4, 8 and 15" where a bare number wouldn't say what it is."""
    names = sorted(names, key=lambda g: (0, Decimal(g), g) if re.fullmatch(r"\d+(\.\d+)?", g) else (1, 0, g))
    said = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    if all(re.search(r"[^\W\d_]", g) for g in names):
        return said
    if len(names) > 1 and group.isalpha():
        group = f"{group[:-1]}ies" if re.search("[^aeiou]y$", group) else f"{group}es" if group.endswith(("s", "x", "ch", "sh")) else f"{group}s"
    return f"{group} {said}"


def news(d: dict, test: stats.Groups, more: str = "", moves: bool = False, out: list[str] | tuple = ()) -> str:
    """What the comparison found, in a few words, `more` right after them. It rests on groups with enough readings, and claims only what the pairs support."""
    group, solid, clear = d["group"], test.solid(), test.clear()
    gone = f" ({call(group, *out) if len(out) < 4 else f'{len(out)} groups'} left out)" if out else ""
    if test.p >= stats.LIMIT:
        return f"The gaps in {d['y']} between the groups of {group} change with {d['x']}, on average none stands out" if moves else f"The groups of {group} can't be told apart in {d['y']}{more}{gone}"
    more += f" on average, but the gaps change with {d['x']}" if moves else ""
    thin = any(test.counts.get(g, stats.FEW) < stats.FEW for g in solid)
    but = f" (some have under {stats.FEW} {test.of})" if thin else ""
    if split := test.split():
        others = [g for g in solid if g not in split[0].groups]
        rest = f"every other {group}" if not out else call(group, *others) if len(others) < 4 else "the rest"
        if len(solid) < len(test.means):
            rest, but = "the rest", f" (groups with under {stats.FEW} {test.of} left out)"

        def told(one):
            who = call(group, *one.groups) if len(one.groups) <= 8 else f"{len(one.groups)} of the {len(test.means)} groups of {group}"
            if one.gap is None:
                return f"{who} {'is' if len(one.groups) == 1 else 'are each'} clearly {one.side} most others"
            return f"{who} {'runs' if len(one.groups) == 1 else 'run'} {short(one.gap)} or more {one.side}"
        said = f"{told(split[0])} {rest} in {d['y']}{more}" + "".join(f", {told(one)}" for one in split[1:]) + but + gone
        return said[0].upper() + said[1:] if group.isalpha() and re.match(rf"{group}(e?s)? |{group[:-1]}ies ", said) else said
    if pair := next((p for p in clear if set(p) <= set(solid)), None):
        return f"{call(group, pair[0])} runs {short(test.pair(*pair).gap)} above {call(group, pair[1])} in {d['y']}{more}{but}{gone}"
    return f"{d['y']} differs between the groups of {group}{more}, but no single pair {f'with enough {test.of} ' if clear else ''}is clear{gone}"


def _headline(d: dict, test: stats.Groups, found: Answer) -> str:
    same, solid = found.same, set(test.solid())
    if not test.split() and (pair := next((p for p in test.clear() if set(p) <= solid), None)):
        low, high = test.span(*pair)
        same += f", 95% range {num(low)} to {num(high)}"
    said, p = news(d, test, same, found.moves, found.out), chance(test.p) + "*" * (test.p < stats.LIMIT)
    return f"{said[:-1]}, {p})." if re.search(r"((readings|points)|left out)\)$", said) else f"{said} ({p})."


def verdict(group: str, test: stats.Groups) -> str:
    if test.picks > 1:
        sure = test.p < stats.LIMIT
        return (f"{test.test}: {chance(test.alone)} alone, times {test.picks:,} choices of groups {chance(test.p)}, which is {'below' if sure else 'above'} 0.05, so this is {'significant*' if sure else 'not significant'}. "
                "Which groups to compare was picked after a look at all of them, so p counts every choice.")
    if test.p >= stats.LIMIT:
        least = test.least()
        return (f"{test.test}: {chance(test.p)} is above 0.05, so this is not significant. If all groups had the same mean, a difference this big would turn up "
                f"{_often(test.p)}. That doesn't prove that they are the same" + (f": with this data a gap has to be about {num(least)} or more to be clear." if least > 1e-9 * max(map(abs, test.means.values())) else "."))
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
    few = f" between groups with {stats.FEW} {test.of} or more" if len(solid) < len(test.means) else ""
    return [f"Pairs that differ{rest}{few}; each p already allows for all {len(test.pairs):,} pairs ({test.adjust}):", *said]


# ---- numbers against numbers, and one number alone ----

def _scatter(d: dict, table: data.Table, ask: Callable) -> Answer:
    day = table.columns[d["x"]].kind == "time"
    time = day or bool(columns.period(d["x"], table.columns[d["x"]]))  # a week as a number is a time as well
    source = _rows(d, table, "(epoch({x}) / 86400)::DOUBLE" if day else "{x}::DOUBLE", "{y}::DOUBLE")
    rows = ask(f"""SELECT g, count(*) n, stddev_samp(x)::DOUBLE sx, stddev_samp(y)::DOUBLE sy, CASE WHEN min(x) < max(x) AND min(y) < max(y) THEN corr(y, x) END r,
      avg(x) mx, avg(y) my, min(x) x0, max(x) x1, min(y) y0, max(y) y1 FROM {source} WHERE x IS NOT NULL AND y IS NOT NULL GROUP BY 1 ORDER BY n DESC, 1""")[0]
    lines = [(r, stats.line(r["n"], r["sx"], r["sy"], r["r"]) if r["n"] > 2 and r["r"] is not None else None) for r in rows]
    step, many = " per day" if day else f" per 1 {d['x']}", len(lines)
    every = max(many, (d.get("held") or {}).get("groups", 0))  # also those that a filter took out after a look
    ps = [None if one is None or time else min(1.0, one.p * every) for _, one in lines]  # a p for each group has to allow for all of them
    found = Answer("", [[d.get("group") or "all", "points", "r", f"{d['y']}{step}", *([] if time else ["95% range", "p"])]] + [
        [r["g"] or "all", f"{r['n']:,}", *((f"{one.r + 0:.2f}".replace("-0.00", "0.00"), num(one.slope), *([] if time else [f"{num(one.low)} to {num(one.high)}", chance(p) + "*" * (p < stats.LIMIT)])) if one
          else ("", "", *([] if time else ["", "too few or all the same"])))] for (r, one), p in zip(lines, ps)])
    found.rows = [r | ({"r": one.r, "slope": one.slope} | ({} if time else {"low": one.low, "high": one.high, "p": p}) if one else {}) for (r, one), p in zip(lines, ps)]
    both = [(r, one, p) for (r, one), p in zip(lines, ps) if one]
    clear = [b for b in both if b[2] is not None and b[2] < stats.LIMIT]
    if not both:
        found.head = f"There are too few different values to say whether {d['y']} moves with {d['x']}."
    elif time:
        going = [(r, one) for r, one, _ in both if one.p * many < stats.LIMIT]  # what even this lenient test can't see is no trend
        found.head = f"{d['y']} shows no clear trend over {d['x']}." if not going else f"{d['y']} on average{step}: " + ", ".join(
            f"{r['g'] + ' ' if r['g'] else ''}{'up' if one.slope > 0 else 'down'} {num(abs(one.slope))}" for r, one in going[:6]) + "."
        found.more.append("No p here: neighbours in time resemble each other, so a straight line through them looks surer than it is.")
    elif not clear:
        found.head = f"{d['y']} doesn't clearly move with {d['x']}" + (f" ({chance(both[0][2])})." if many == 1 else " in any group.")
        found.more.append(f"{chance(min(b[2] for b in both))} is above 0.05, so this is not significant.")
    else:
        found.head = f"{d['y']} moves with {d['x']}: " if many > 1 else ""
        found.head += "; ".join(f"{r['g'] + ' ' if r['g'] else d['y'] + ' '}{'rises' if one.r > 0 else 'falls'} by {num(abs(one.slope))}{step} (r = {one.r:.2f}, {chance(p)}*)" for r, one, p in clear[:6]) + "."
        found.more.append(f"{chance(max(c[2] for c in clear))} is below 0.05, so this is significant*{f'. It allows for all {every} groups' if every > 1 else ''}. That doesn't show that {d['x']} causes it.")
    if d.get("fit") == "orthogonal" and not time:
        _orthogonal(d, found, source, ask)
    return found


def _orthogonal(d: dict, found: Answer, source: str, ask: Callable) -> None:
    """The same answer with the line for two readings of one thing (fit.py)."""
    x, y, able = d["x"], d["y"], [r for r in found.rows if fit.clear(r)]
    if why := ("they lie apart, so they hardly have one scale" if (d.get("held") or {}).get("apart", fit.apart(found.rows)) else f"a filter on {x} itself would tilt it" if fit.cut(d) else ""):
        found.more.append(f"An orthogonal line is for two readings of one thing. With {x} and {y} {why}, so this is least squares.")
        return
    found.what = "orthogonal"
    if not able:
        return
    its = fit.orthogonal(source, ask)
    for r in able:
        r["orthogonal"] = its.get(r["g"])
    drawn = [(r, r["orthogonal"]) for r in able if r["orthogonal"]]
    as_sure = lambda o, a, v: f"{v:,.{max(0, min(1 - math.floor(math.log10(o[a + 'high'] - o[a + 'low'] or 1e-9)), 3 - math.floor(math.log10(max(abs(o[a + 'low']), abs(o[a + 'high'])) or 1))))}f}"  # as many digits as its range allows, four at most
    upto = lambda o, a="": f"{as_sure(o, a, o[a + 'low'])} to {as_sure(o, a, o[a + 'high'])}"
    if not drawn:
        found.head = f"{y} moves with {x}, but " + (f"an orthogonal line takes {fit.LEAST} readings." if max(r["n"] for r in able) < fit.LEAST else "too unsteadily for an orthogonal line.")
        return
    slope = lambda o: as_sure(o, "", o["slope"])
    found.head = f"{y} {'rises' if drawn[0][1]['slope'] > 0 else 'falls'} by {slope(drawn[0][1]).lstrip('-')} per 1 {x} (orthogonal)." if len(found.rows) == 1 else f"{y} per 1 {x} (orthogonal): " + ", ".join(f"{r['g']} {slope(o)}" for r, o in drawn[:6]) + "."
    found.table = [[d.get("group") or "all", "points", "r", f"{y} per 1 {x}", "95% range", "offset", f"{y} reads more by", "95% range"]] + [
        [r["g"] or "all", f"{r['n']:,}", f"{r['r']:.2f}", *((slope(o), upto(o), num(o["offset"]), as_sure(o, "more_", o["more"]), upto(o, "more_")) if (o := r.get("orthogonal")) else [""] * 5)] for r in found.rows]
    if len(found.rows) == 1:
        o = drawn[0][1]
        more = as_sure(o, "more_", abs(o["more"])) + (" higher" if o["more"] > 0 else " lower")
        found.said = [f"Slope {slope(o)} ({upto(o)})."] + [f"{y} reads {'as high as ' + x + ' on average' if o['more_low'] <= 0 <= o['more_high'] else more} ({upto(o, 'more_')})."] * (o["slope"] > 0)
    found.more = [*found.said, "An orthogonal line takes the errors of both columns as equal."] + found.more[1:]


def _histogram(d: dict, table: data.Table, ask: Callable) -> Answer:
    rows = ask(f"""SELECT g, count(y) n, count(*) - count(y) gaps, avg(y)::DOUBLE m, stddev_samp(y)::DOUBLE s, quantile_cont(y::DOUBLE, [0, 0.01, 0.25, 0.5, 0.75, 0.99, 1])::DOUBLE[] q
      FROM {_rows(d, table)} GROUP BY 1 ORDER BY n DESC, 1""")[0]
    gaps, rows = sum(r["gaps"] for r in rows), [r for r in rows if r["n"]]
    if not rows:
        return Answer(f"No row has a value of {d['y']}" + (" under these filters." if d.get("where") else "."))
    found = Answer("", [[d.get("group") or "all", "values", "mean", "spread (SD)", "lowest", "1%", "25%", "median", "75%", "99%", "highest"]] + [
        [r["g"] or "all", f"{r['n']:,}", num(r["m"]), num(r["s"]), *map(num, r["q"])] for r in rows])
    found.rows, r = rows, rows[0]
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
    if table.columns[d["x"]].use == "ordered" and not along:
        at = {v: i for i, v in enumerate(columns.order(table.columns[d["x"]], [r["x"] for r in rows]))}
        rows.sort(key=lambda r: (at[r["x"]], r["g"]))
    what, split = "rows" if stat == "count" else f"{stat} of {d['y']}", bool(d.get("group"))
    for r in rows:
        r["x"] = r["x"].removesuffix(" 00:00:00")
    top, low = max(rows, key=lambda r: r["v"]), min(rows, key=lambda r: r["v"])
    ends = [f"{num(r['v'])} ({r['x']}{', ' + r['g'] if split else ''})" for r in (top, low)]
    found = Answer(f"{what[0].upper()}{what[1:]}: " + (f"all the same, {num(top['v'])}." if top["v"] == low["v"] else f"highest {ends[0]}, lowest {ends[1]}."))
    found.rows, found.what = rows, what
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


def _why(d: dict, table: data.Table, ask: Callable) -> Answer:
    from . import why  # it writes with the words of this file
    return why.answer(d, table, ask)


def _control(d: dict, table: data.Table, ask: Callable) -> Answer:
    from . import control
    return control.answer(d, table, ask)


def _heat(d: dict, table: data.Table, ask: Callable) -> Answer:
    from . import heat
    return heat.answer(d, table, ask)


KINDS = {"why": _why, "heatmap": _heat, "control": _control, "compare": _compare, "scatter": _scatter, "histogram": _histogram, "bar": _bar, "line": _bar}
