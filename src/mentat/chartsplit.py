"""One chart for each value of a column, or for each week or month: the Chart Builder's place "split". Every small chart has the axes of the whole and a p of its own,
times the number of charts that could be tested, so that a photo of one says what it is worth. Over them stands one test, within each value."""
from __future__ import annotations

import copy
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import chartfilter, chartpage, longtable
from .erg import chart, columns, control, data, dots, duck, fit, heat, plot, spec, stats, together

FIELDS = ("split", "by", "sort")  # what a description has besides the chart's own: the column, the step of a date, and "own" for the column's order
UNITS = ("week", "month", "year")
SINGLE = 120  # dots that each chart keeps at least of very many
FEW = stats.FEW  # with fewer readings in a group a chart compares nothing


def units(c: columns.Column) -> dict[str, int]:
    """The steps of a date that can have a chart each, and about how many of them there are."""
    try:
        low, high = (date.fromisoformat(str(x)[:10]) for x in (c.low, c.high))
    except ValueError:  # Python's own dates end with the year 9999
        return {}
    return {u: n for u in UNITS[{"month": 1, "quarter": 2}.get(c.per, 0):] if 1 < (n := chartfilter._pieces(low, high, u)) <= columns.MANY}


def no(name: str, c: columns.Column, rows: int) -> str:
    """Why this column can't be split by, in a few words."""
    if c.kind == "time":
        return "" if units(c) else "it has only one week, or too many"
    if c.kind == "number" and not (c.whole and c.different <= columns.MANY):
        return "split needs text or a date"
    if c.different > 1 and 2 * c.different > rows:
        return f"about 1 row per {name}"
    return f"{c.different:,} values, at most {columns.MANY} fit" if c.different > columns.MANY else ""


def _word(one: str) -> bool:
    """A name that a sentence can count."""
    return one.isalpha() and len(one) > 2


def _many(one: str, n: int) -> str:
    """ "4 presses", "1 week", or "4 values of tool_id". """
    if not _word(one):
        return f"{n:,} value{'s' * (n != 1)} of {one}"
    return f"{n:,} {one}" if n == 1 else f"{n:,} {_plural(one)}"


def _plural(one: str) -> str:
    if not _word(one):
        return f"values of {one}"
    return f"{one[:-1]}ies" if re.search("[^aeiou]y$", one) else f"{one}es" if one.endswith(("s", "x", "ch", "sh")) else f"{one}s"


def _pieces(split: str, by: str, table: data.Table, ask: Callable) -> list[tuple[str, list, str]]:
    """Each value's name over its chart, the filter that keeps its rows, and its name in a sentence. In the column's own order."""
    c, key = table.columns[split], duck.name(split)
    if c.kind == "time":
        rows = ask(f"SELECT DISTINCT CAST(CAST(date_trunc('{by}', {key}) AS DATE) AS VARCHAR) d FROM {table.rows_sql} WHERE {key} IS NOT NULL ORDER BY 1")[0]
        found = []
        for at in (date.fromisoformat(r["d"]) for r in rows):
            name = chartfilter._day(str(at), str(c.high)) if by == "week" else f"{at:%b}" + f" {at.year}" * (str(at.year) != str(c.high)[:4]) if by == "month" else str(at.year)
            found.append((name, [split, "within", [[str(at), str(chartfilter._next(at, by) - chartfilter.timedelta(1))]]], f"the week from {name}" if by == "week" else name))
        return found
    values = c.values if c.values is not None else [r["v"] for r in ask(f"SELECT DISTINCT CAST({key} AS VARCHAR) v FROM {table.rows_sql} WHERE {key} IS NOT NULL")[0]]
    said = [(chart.call(split, v), [split, "=", float(v) if c.kind == "number" else v]) for v in columns.order(c, values)]
    return [(name, one, name) for name, one in said + [("(empty)", [split, "=", ""])] * bool(c.kind == "category" and c.empty)]


def numbers(path: Path, what: dict, table: data.Table, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, per: str | None = None) -> dict:
    """What the page paints: the sentence over all charts, and `split` with one chart for each value that has rows."""
    split, own = what["split"], longtable.apart(table, what)
    d, c = {k: v for k, v in what.items() if k not in FIELDS}, table.columns.get(split)
    where = d.get("where") or []
    if c is None:
        raise duck.DataError(f"There is no column {split} any more.")
    if wrong := no(split, c, table.rows) or spec._where(where, table.columns):
        raise duck.DataError(wrong if wrong.startswith('"') else f"{split}: {wrong}.")
    timed = c.kind == "time"
    able = units(c) if timed else {}
    by = what.get("by") if what.get("by") in able else next(iter(able), "")
    one, ask = by or ("parameter" if own else split), lambda sql: duck.query(sql, table.files, stopped=stopped)
    every = [p for p in _pieces(split, by, table, ask) if not own or p[1][2] != ""]  # a reading without its parameter is none
    known = _counted(d, split, by, table, ask, own)
    pieces = [(name, keep, said, known["rows"][_key(keep)]) for name, keep, said in every if known["rows"].get(_key(keep))]
    if not pieces:
        raise duck.DataError("No row fits all of these filters.")
    held = chartfilter._axes(path, d | {"where": where}, replace(table, tall=None) if own else table, home, stopped, per, every=True)
    if own:  # only the axis and the groups that they have in common
        held = {k: v for k, v in held.items() if k not in ("marks", "bins", *(("across", "step") if d.get("x") == table.tall.value[0] else ()))}
    held |= {"dots": max(SINGLE, dots.MOST // len(pieces)), "parts": 1 if own else len(pieces)} | ({"every": known["groups"]} if known["groups"] else {})
    if d["chart"] == "scatter" and table.columns[d["x"]].kind == "number":  # one answer for all of them, so that they show the same fit
        x, y = duck.name(d["x"]), duck.name(d["y"])
        ends = ask(f"SELECT min({x}) x0, max({x}) x1, min({y}) y0, max({y}) y1 FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)} AND {x} IS NOT NULL AND {y} IS NOT NULL")[0]
        held["apart"] = fit.apart(ends)
    if d["chart"] == "heatmap" and not own:  # and the same colors around the same middle, with every chart's cells counted
        whole_ = chartpage.numbers(path, d | {"where": where}, home, stopped, per, table=table)["heat"]["scale"]
        held |= {"times": len(pieces)} | ({"scale": whole_} if "mid" in whole_ else {})
    test = _Test(d, table, known, chartfilter._picks(d | {"where": where}, table), _plural(one) if known["tests"] != 1 else one)
    jobs = [lambda p=p: _small(path, d, where, p, table, own, home, stopped, per, held, test) for p in pieces]
    whole = None
    some = own or any(w[0] == split for w in where)  # these values were picked after a look, so no test speaks for all of them
    if d["chart"] == "compare" and not some:
        over = {k: v for k, v in d.items() if k not in ("x", "per")} | {"x": split, "where": where} | ({"per": by} if timed else {})
        jobs.append(lambda: _whole(over, table, home, stopped))
    got = together.run(jobs, stopped)
    if d["chart"] == "compare" and not some:
        whole = got.pop()
    tiles = [{"name": name, "key": _key(keep), **one} for (name, keep, *_), one in zip(pieces, got) if isinstance(one, dict)]
    if not tiles:
        raise got[0]
    lost = [f"{said} can't be drawn: {str(one).removeprefix(f'In {said}: ')}".rstrip(".") + "." for (_, _, said, _), one in zip(pieces, got) if not isinstance(one, dict)]
    _share(tiles, held, table.columns.get(d.get("group")), own, table.columns.get(d.get("x")))
    sort = _sorted(tiles, d["chart"], replace(c, kind="text") if own else c, timed, what.get("sort"))
    if sort["on"]:
        tiles.sort(key=lambda t: t["at"])
    if maps := [t["heat"] for t in tiles if "heat" in t]:
        known["colors"] = chartpage.colored(maps[0]["key"]) if not own else ""
    said = _each(d, table, tiles, len(every) - len(pieces)) if own else _says(d, tiles, whole, one, len(every) - len(pieces), known)
    said["about"] = " ".join(filter(None, [said["about"], *lost[:2], f"{len(lost) - 2:,} more can't be drawn." if len(lost) > 2 else ""]))
    grains = {t.get("grain") for t in tiles if t.get("grain")}
    tested = any(t["raw"] is not None for t in tiles)
    first = "most outside first" if d["chart"] == "control" else "most significant first"
    parts = [f"p in each chart{f' per {next(iter(grains))}' if len(grains) == 1 and next(iter(grains)) in spec.WORDS['per'] else ''} {test.times()}"] if tested else [f"each {one}"] if d["chart"] != "control" else []
    rows, drawn = sum(t["rows"] for t in tiles), [f for t in tiles if (f := t.get("scatter", {}).get("fit")) and f["lines"]]
    inside = {"file": path.name, "key": "", "sure": False, "why": "", "test": drawn[0]["name"] if drawn else known.get("colors", ""), "pair": [], "r": {}, "filters": chartfilter._told(where, table.columns), **said.pop("inside", {}),
              "parts": [*parts, *([first] if sort["on"] else [])], "star": any(t["inside"]["sure"] for t in tiles), "of": f"{rows:,} {known['unit']}{'s' * (rows != 1)}"}
    for i, t in enumerate(tiles):
        rank = f"{_nth(i + 1)} of {len(tiles)} by {'points outside' if d['chart'] == 'control' else 'p'}" if sort["on"] and (t["raw"] is not None or d["chart"] == "control" and t["at"][0] <= 0) else f"{i + 1} of {len(tiles)}"
        alone = [f"p {test.times()}, alone {_bare(t['raw'])}"] if t["raw"] is not None else []
        t["inside"] |= {"parts": [f"{'' if t['name'].startswith(one + ' ') else one + ' '}{t['name']}, {rank}", *alone], "filters": inside["filters"]}
        for k in ("raw", "at", "grain", "rows", "medians", "key", "r", "bar"):
            t.pop(k, None)
    return said | {"inside": inside, "split": {"of": split, "by": by, "units": list(able) if len(able) > 1 else [], "sort": sort, "own": own, "tiles": tiles}} | ({"whole": held["names"]} if held.get("names") else {})


def _key(keep: list) -> str:
    """How a piece is called in the counts: a week by its first day."""
    return keep[2][0][0] if keep[1] == "within" else f"{keep[2]:.0f}" if isinstance(keep[2], float) else str(keep[2])


def _counted(d: dict, split: str, by: str, table: data.Table, ask: Callable, own: bool) -> dict:
    """`rows`: how many of each value the chart can use, `middle` their median of y. `able`: the values whose chart can be tested. `groups`: of a histogram. `tests`: how many p there are to
    allow for, also in charts that a filter on the split column took out, for those were picked after a look."""
    y, x, key = d.get("y"), d.get("x"), duck.name(split)
    k = f"CAST(CAST(date_trunc('{by}', {key}) AS DATE) AS VARCHAR)" if by else f"CAST(CAST({key} AS HUGEINT) AS VARCHAR)" if table.columns[split].kind == "number" else f"coalesce(CAST({key} AS VARCHAR), '')"
    used = " AND ".join([f"{duck.name(f)} IS NOT NULL" for f in (y, None if d["chart"] == "compare" or d["chart"] == "heatmap" and table.columns[x].kind != "time" else x) if f] or ["true"])
    some = f"{used} AND {key} IS NOT NULL" if by else f"{used} AND {k} <> ''" if own else used
    where, scatter = d.get("where") or [], d["chart"] == "scatter"
    g = chart.named(d["group"]) if d.get("group") else "''"
    free = [w for w in where if w[0] != split and not (scatter and w[0] == d.get("group"))]
    least, named = (3, "true") if scatter else (FEW, "g <> '(empty)'")  # a line of the rows without a group counts too

    def groups(rows: list) -> str:
        return f"SELECT k, count(*) groups, min(n) least, count(*) FILTER (n >= {least}) enough FROM (SELECT {k} k, {g} g, count(*) n FROM {table.rows_sql} WHERE {spec.rows(rows, table.columns)} AND {some} GROUP BY 1, 2) WHERE {named} GROUP BY 1"
    asks = [f"SELECT {k} k, count(*) n{f', median({duck.name(y)})::DOUBLE mid' if y else ''} FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)} AND {some} GROUP BY 1;"]
    if d["chart"] == "histogram" and d.get("group"):  # the largest first, as in a chart of its own
        rows, every = ask([*asks, f"SELECT {g} g, count(*) n FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)} AND {some} GROUP BY 1 ORDER BY n DESC, 1;"])
        got = [rows]
    else:
        got, every = ask([*asks, groups(where) + ";", groups(free) + ";"] if d["chart"] in ("compare", "scatter") else asks), []
    fits = lambda r: r["groups"] > 1 and r["least"] >= least
    able = {r["k"] for r in got[1] if fits(r)} if len(got) > 1 else set()
    tests = 0 if len(got) < 2 else sum(r["enough"] for r in got[2]) if scatter else max(len(able), sum(map(fits, got[2])))
    return {"rows": {r["k"]: r["n"] for r in got[0]}, "middle": {r["k"]: r.get("mid") for r in got[0]}, "able": able, "tests": tests, "groups": [r["g"] for r in every], "unit": "reading" if y else "row"}


class _Test:
    """How the p of one small chart is told. It counts every chart, and every choice of groups if a filter left some out."""

    def __init__(self, d: dict, table: data.Table, known: dict, picks: dict, many: str):
        self.d, self.able, self.picks = d, known["able"], 1 if d["chart"] == "scatter" else picks.get("picks", 1)  # of lines every one is counted, also those that a filter took out
        self.n = max(1, known["tests"])
        self.what = f"{self.n:,} groups" if d["chart"] == "scatter" and d.get("group") else f"{self.n:,} {many}"
        self.choice = f"{self.picks:,} {'pairs' if picks and spec._left(d.get('where') or [], d['group'], table.columns) == 2 else 'choices'}" if self.picks > 1 else ""

    def times(self) -> str:
        return "\u00d7 " + (f"{self.choice} \u00d7 " if self.choice else "") + self.what

    def counted(self) -> str:
        return f"all {self.choice} and {self.what}" if self.choice else f"all {self.what}"

    def why(self, raw: float, p: float) -> str:
        return f"{chart.chance(raw)} alone, times {self.choice + ' and ' if self.choice else ''}{self.what}: {_chance(p)}."


def _chance(p: float) -> str:
    return "p > 0.99" if p >= 0.995 else chart.chance(p)  # 1.00 sounds like "identical"


def _bare(p: float) -> str:
    return chart.chance(p).removeprefix("p ").removeprefix("= ")


def _nth(n: int) -> str:
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _small(path: Path, d: dict, where: list, piece: tuple, table: data.Table, own: bool, home: Path | None, stopped: Callable[[], bool], per: str | None, held: dict, test: _Test) -> dict:
    """One value's chart. `say`: what stands over it at the right, `n` at the left. `raw`: its p before it is rounded and multiplied."""
    _, keep, here, rows = piece
    what, kind = d | {"where": [*where, keep]}, d["chart"]
    if own:
        full = table
        table, what, name = longtable.taken(full, what)
        what = {"where": []} | what
        if what["where"]:  # its axis stays under a filter, as everywhere
            held = held | {k: v for k, v in chartfilter._axes(path, what, table, home, stopped, per).items() if k in ("marks", "bins")}
    y, x, into = what.get("y"), what.get("x"), "" if own else f"In {here}, "  # a parameter is named as y already
    told: dict = {"raw": None, "say": "", "sure": False, "because": "", "r": "", "rows": rows}

    def says(found: chart.Answer) -> None:
        chartfilter._says(what, found)
        if kind == "bar":
            told["bar"] = {f"{r['x']} {r['g']}".strip(): (r["x"], r["g"]) for r in found.rows}
        if kind == "compare" and not any(w[0] == y for w in where):
            if len(found.rows) < 2:
                found.head = f"{into.replace(chr(44), chr(58))}{found.head}"
                return
            told["medians"] = {r["g"]: (r["n"], r["mid"]) for r in found.rows}
            _compared(found, _key(keep) in test.able)
        elif kind == "scatter" and not any(w[0] == y for w in where):
            _linked(found)
        else:
            found.head = f"{into.replace(chr(44), chr(58))}{found.head}"

    def _compared(found: chart.Answer, able: bool) -> None:
        raw, group = found.test if able else None, d["group"]
        if raw is None:
            found.test, told["say"] = None, "too few to compare"
            found.head, found.said = f"Too few readings to compare in {here}.", [f"It takes {FEW} in every group, and two groups."]
        else:
            test_ = found.test = copy.deepcopy(raw)
            test_.times(test.n * test.picks)
            lost, same = raw.p < stats.LIMIT <= test_.p, found.same
            text = chart.news(what, raw if lost else test_, same, found.moves, found.out)
            text = text[0].lower() + text[1:] if into and (text.startswith("The ") or text.lower().startswith(group.lower()) and not text.startswith(group)) else text
            found.head = f"{into}{text}, but that isn't clear once {test.counted()} are counted ({_chance(test_.p)}; alone {_bare(raw.p)})." if lost else f"{into}{text} ({_chance(test_.p)}{'*' * (test_.p < stats.LIMIT)}, {test.counted()} counted).".replace(", all 1 " + test.what[2:] + " counted", "")
            found.said = [test.why(raw.p, test_.p), *found.said[1:]]
            told.update(raw=raw.p, say=_chance(test_.p) + "*" * (test_.p < stats.LIMIT), sure=test_.p < stats.LIMIT, because=found.said[0], grain=test_.test.removeprefix("ANOVA within each ") if " within each " in test_.test else "")
        apart = {g for one in (found.test.split() if found.test else None) or [] for g in one.groups}
        for box in (found.plot or {}).get("boxes", []):
            box["apart"] = not own and box["name"] in apart

    def _linked(found: chart.Answer) -> None:
        told["r"] = next((f"{r['r'] + 0:.2f}" for r in found.rows if "slope" in r), "")
        lines = [(stats.line(r["n"], r["sx"], r["sy"], r["r"]).p, r) for r in found.rows if "p" in r]
        for raw, r in lines:
            r["p"] = min(1.0, raw * test.n)
        if not lines:
            found.head = f"{into.replace(chr(44), chr(58))}{found.head}"
            if not any("slope" in r for r in found.rows):
                told["say"] = "too few to compare"
            elif len(found.rows) == 1:  # along a time, where r has no p
                told["say"] = f"r = {found.rows[0]['r']:.2f}"
            return
        raw, best = min(lines, key=lambda one: (one[0], -abs(one[1]["r"])))
        p, who, r = best["p"], f" most clearly for {best['g']}" if best["g"] else "", f"r = {best['r'] + 0:.2f}".replace("-0.00", "0.00").replace("-", "\u2212")
        end = f"{r}, {_chance(p)}; alone {_bare(raw)})." if raw < stats.LIMIT <= p else f"{r}, {_chance(p)}{'*' * (p < stats.LIMIT)}, {test.counted()} counted)."
        goes = f"{y} {'rises' if best['r'] > 0 else 'falls'} with {x}{who}" if raw < stats.LIMIT else f"{y} doesn't clearly move with {x}"
        found.head = f"{into}{goes}{f', but that isn{chr(39)}t clear once {test.counted()} are counted' if raw < stats.LIMIT <= p else ''} ({end}"
        found.more = [test.why(raw, p)]
        told.update(raw=raw, sure=p < stats.LIMIT, because=found.more[0], say=f"{best['g']} {r}".strip() + "*" * (p < stats.LIMIT))
    said = chartpage.numbers(path, what, home, stopped, per, held, says, table)
    said["inside"]["key"] = said["inside"]["key"].replace("p = 1.00", "p > 0.99")
    if said["inside"]["test"].endswith(f", p \u00d7 {test.n * test.picks:,}"):  # the next part of the line says it in words
        said["inside"]["test"] = said["inside"]["test"].rsplit(",", 1)[0]
    n = f"{rows:,} {'reading' if d.get('y') else 'row'}{'s' * (rows != 1)}"
    if kind == "control":
        plane = said["control"]["panels"][0]["planes"][0] if said["control"]["panels"] else None
        n = f"{plane['out']:,} of {plane['of']:,} outside" if plane and plane["judged"] else "too few points to judge"
        told["at"] = (-plane["out"], -plane["out"] / max(1, plane["of"])) if plane and plane["judged"] else (1, 0)
    else:
        told["at"] = (2 if told["raw"] is None else told["raw"],)
    if own and (units := longtable.units(full, name)):
        said["about"] = f"{said.get('about') or ''} {units}".strip()
        told["mixed"] = f"{name}'s readings come{units.removeprefix('Its readings come')}"
    return said | told | {"n": n, "few": "" if kind == "control" else f"n = {rows:,}"}


def _whole(d: dict, table: data.Table, home: Path | None, stopped: Callable[[], bool]) -> chart.Answer:
    picks = chartfilter._picks(d, table)
    found = chart.answer(table, d, home, stopped, held=picks or None)
    chartfilter._says(d, found)
    return found


def _share(tiles: list[dict], held: dict, group: columns.Column | None, own: bool, x: columns.Column | None) -> None:
    """What all of them have in common besides the axes of the whole: the room of a line's means and of control limits, a place for each box and bar, the tallest column."""
    if lines := [t["line"] for t in tiles if t.get("line") and "compare" not in t and not own]:
        ends = [m for one in lines for m in (one["marks"][0], one["marks"][-1])]
        marks = held.get("marks") or lines[0]["marks"]
        if not marks[0] <= min(ends) <= max(ends) <= marks[-1]:
            values = [v for one in lines for its in one["lines"] for _, v in its["points"]]
            marks = plot.ticks(min(values), max(values))
        for one in lines:
            one["marks"] = marks
    if planes := [p for t in tiles if "control" in t for panel in t["control"]["panels"] for p in panel["planes"] if not own]:
        ends = [min(p["ends"][0] for p in planes), max(p["ends"][1] for p in planes)]
        for p in planes:
            p["ends"], p["beyond"] = ends, sum(not ends[0] <= at[1] <= ends[1] for at in p["points"])
    if group and (dotted := [t["scatter"] for t in tiles if "scatter" in t]):  # one order of the groups, for their colors go by it
        found = {n for one in dotted for n in one["names"]}
        names = [n for n in held.get("names", []) if n in found]
        names += [n for one in dotted for n in one["names"] if n not in names]
        names = list(dict.fromkeys(names))
        for one in dotted:
            at = {i: names.index(n) for i, n in enumerate(one["names"])}
            one["dots"]["points"] = [[p[0], p[1], at.get(p[2], len(names)), *p[3:]] for p in one["dots"]["points"]]
            one["names"] = names
    if (maps := [t["heat"] for t in tiles if "heat" in t]) and not own:
        heat.alike(maps)
        for t in tiles:
            t["inside"]["test"] = chartpage.colored(t["heat"]["key"])
    if boxes := [t["compare"] for t in tiles if "compare" in t]:
        names = list(dict.fromkeys(b["name"] for one in boxes for b in one["boxes"]))
        for one in boxes:
            one["names"] = names
    if bars := [t["bars"] for t in tiles if "bars" in t]:
        values, names = [b["v"] for one in bars for b in one["bars"]], list(dict.fromkeys(b["name"] for one in bars for b in one["bars"]))
        if x and (x.kind in ("time", "number") or x.use == "ordered"):  # as in a chart of its own. Plain words have no order, so there the first chart's stands
            of = {n: at for t in tiles for n, at in t["bar"].items()}
            words = [] if x.kind in ("time", "number") else columns.order(x, [of[n][0] for n in names])
            place = plot.seconds if x.kind == "time" else Decimal if x.kind == "number" else words.index
            names.sort(key=lambda n: (place(of[n][0]), of[n][1]))
        for one in bars:
            one["names"] = names
            one |= {} if own else {"ends": [min(0, *values), max(0, *values)]}
    if group and (rows := [t["histogram"] for t in tiles if "histogram" in t]):  # all have the same
        names = [g["name"] for g in rows[0]["groups"]]
        names = columns.in_order(names)[0] if group.kind == "number" else columns.order(group, names)
        for one in rows:
            one["groups"].sort(key=lambda g: names.index(g["name"]))
    if groups := [(t["histogram"], [n for g in t["histogram"]["groups"] for n in g["share" if t["histogram"]["group"] else "counts"]]) for t in tiles if "histogram" in t and not own]:
        for one, _ in groups:
            one["most"] = max(n for _, its in groups for n in its)


def _sorted(tiles: list[dict], kind: str, c: columns.Column, timed: bool, asked: object) -> dict:
    """Whether the charts with the smallest p stand first. What has an order of its own, such as weeks, keeps it."""
    if timed or c.kind == "number" or c.use == "ordered":
        return {"own": True, "can": False, "on": False, "says": ""}
    can = any(t["raw"] is not None for t in tiles) or kind == "control" and any(t["at"][0] <= 0 for t in tiles)
    return {"own": False, "can": can, "on": can and asked != "own", "says": "No test to sort by" if not can else "Most outside first" if kind == "control" else "Most significant first"}


def _says(d: dict, tiles: list[dict], whole: object, one: str, gone: int, known: dict) -> dict:
    """The sentence over all charts, and the line under it: what they show."""
    n, y, kind = len(tiles), d.get("y"), d["chart"]
    of = lambda k: _many(one, k)
    gone_ = f" {of(gone)} {'has' if gone == 1 else 'have'} no rows left." if gone else ""
    if kind == "compare":
        return _over(d, tiles, whole, one, gone_)
    if kind == "control":
        judged = [p for t in tiles for p in t["control"]["panels"][0]["planes"] if p["judged"]]
        if not judged:
            return {"title": f"Every {one} has too few points to tell whether one falls out: it takes {control.FEW}.", "about": gone_.strip()}
        out, points, hit, few = sum(p["out"] for p in judged), sum(p["of"] for p in judged), sum(p["out"] > 0 for p in judged), n - len(judged)
        luck = round(points * 0.0027)
        by_itself = any(w[0] == y for w in d.get("where") or [])
        return {"title": f"{out:,} of {points:,} points lie outside" + (f", in {hit} of {of(n)}." if out else " their limits." if points != 1 else "."),
                "about": (f"Filtered by {y} itself, so these limits aren't the process's." if by_itself else f"About {luck:,} would by chance." if luck else "Fewer than 1 would be expected by chance.")
                + (f" {of(few)} {'has' if few == 1 else 'have'} too few points to judge." if few else "") + gone_, "inside": {"key": f"{out:,} of {points:,} outside"}}
    if kind == "scatter" and (rs := [r for t in tiles for r in t["inside"]["r"].values()] or [t["r"] for t in tiles if t.get("r")]):
        values = [float(re.search(r"-?\d\.\d+", r)[0]) for r in rs]
        tested = any(t["raw"] is not None for t in tiles)
        return {"title": f"r of {y} and {d['x']} lies between {min(values):.2f} and {max(values):.2f} in {of(sum(t['say'] != 'too few to compare' for t in tiles))}.".replace("-", "\u2212"),
                "about": ("Each chart shows the clearest of its groups." if tested and d.get("group") else "No one test for all of them, each r has its own." if tested else "This describes the charts and is no test.") + gone_}
    values = sorted((known["middle"][t["key"]] if y else t["rows"], t["name"]) for t in tiles)
    what, num = f"Median of {y}" if y else "Rows", chart.num if y else "{:,}".format
    (low, where_low), (high, where_high) = values[0], values[-1]
    return {"title": f"{what}: {num(high)} ({where_high})." if n == 1 else f"{what} per {one if _word(one) else 'value of ' + one}: highest {num(high)} ({where_high}), lowest {num(low)} ({where_low}).", "about": "This describes the charts and is no test." + gone_}


def _each(d: dict, table: data.Table, tiles: list[dict], gone: int) -> dict:
    """One chart per parameter."""
    its = {u for p, (_, u, *_) in table.tall.sizes.items() if u}
    axis = "axis" if d["chart"] == "histogram" else "x axis" if d.get("x") == table.tall.value[0] else "y axis"
    return {"title": f"{_many('parameter', len(tiles))}, each with its own {axis}.", "about": f"They {'have different units' if len(its) > 1 else 'are different things'}, so nothing is compared across them."
            + "".join(f" {t.pop('mixed')}" for t in tiles if "mixed" in t)
            + (f" {_many('parameter', gone)} {'has' if gone == 1 else 'have'} no rows left." if gone else "")}


def _over(d: dict, tiles: list[dict], whole: object, one: str, gone: str) -> dict:
    """Of groups: one test for all charts, and then in how many of them the same group is lowest or highest."""
    seen, full = "", [sorted((mid, g) for g, (_, mid) in t["medians"].items()) for t in tiles if len(t.get("medians") or {}) > 1 and min(n for n, _ in t["medians"].values()) >= FEW]
    few = sum("medians" in t for t in tiles) - len(full)
    each = one if _word(one) else f"value of {one}"
    if full:
        ends = [(sum(its[at][1] == g for its in full), word, g) for at, word in ((0, "lowest"), (-1, "highest")) for g in sorted({its[at][1] for its in full})]
        k, word, g = max(ends, key=lambda e: e[0])
        seen = f"{chart.call(d['group'], g)} has the {word} median in {k} of {_many(one, len(full))}" + (f", {_many(one, few)} with fewer than {FEW} readings in a group left out." if few else ".")
    elif few:
        seen = f"Every {each} has too few readings in a group to say which is lowest."
    if not isinstance(whole, chart.Answer):
        picked = "" if not full or not any(t["raw"] is not None for t in tiles) else f" No one test for the {_plural(one)} that were picked, each chart has its own p."
        return {"title": seen or f"{d['y']} by {d['group']}, one chart per {each}.", "about": (gone + picked).strip()}
    test = whole.test
    if not test:
        return {"title": whole.head, "about": " ".join(filter(None, [*whole.said[:1], seen])) + gone}
    alone = f" No single {each} is clear alone, all of them together are." if test.p < stats.LIMIT and any(t["raw"] is not None for t in tiles) and not any(t["sure"] for t in tiles) else ""
    return {"title": whole.head.replace("p = 1.00", "p > 0.99"), "about": (seen + gone + alone).strip(),
            "inside": {"key": f"all {_plural(one)} {_chance(test.p)}{'*' * (test.p < stats.LIMIT)}", "sure": test.p < stats.LIMIT, "why": whole.said[0].replace("p = 1.00", "p > 0.99")}}
