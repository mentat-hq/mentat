"""Filters by hand in the Chart Builder. What a filter must not move: an axis keeps its range unless its own column is filtered, colors stay with their
value, and a p counts the groups that were filtered out first. And what the page's cards show: how many rows each value, bar or day has under the other filters."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from . import chartpage, longtable
from .erg import chart, columns, data, duck, plot, spec

SEEN = 200  # values that a card lists
MOST, LONG = 500, 12_000  # values that a search may keep, and their letters: a comparison writes its filters several times into one question of 128 KB
BARS, PIECES = 20, 130  # bars of a number, and of dates at most
UNITS = ("day", "week", "month", "year")
_whole: dict[str, dict] = {}  # the last charts without filters, for their axes
_ends: dict[str, dict[str, tuple[str, str]]] = {}  # exact low and high of decimal columns, where Column.low is rounded


def numbers(path: Path, what: dict, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, per: str | None = None) -> dict:
    """The numbers of a chart that was made in the builder."""
    if not isinstance(what, dict):
        raise duck.DataError("mentat's page can't draw this kind of chart yet.")
    full = data.table(path, home, stopped)
    table, what, name = longtable.taken(full, what)
    said = _numbers(path, what, table, home, stopped, per)
    if units := longtable.units(full, name):
        said["about"] = f"{said['about']} {units}".strip()
    return said


def _numbers(path: Path, what: dict, table: data.Table, home: Path | None, stopped: Callable[[], bool], per: str | None) -> dict:
    if what.get("split"):
        from . import chartsplit
        return chartsplit.numbers(path, what, table, home, stopped, per)
    if not what.get("where"):
        return chartpage.numbers(path, what, home, stopped, per, table=table)
    if wrong := spec._where(what["where"], table.columns):
        raise duck.DataError(wrong)
    held = _axes(path, what, table, home, stopped, per) | _picks(what, table)
    said = chartpage.numbers(path, what, home, stopped, per, held, lambda found: _says(what, found), table)
    if held.get("picks", 1) > 1:  # a p that was multiplied up to 1 says nothing about how alike they are
        over = lambda text: text.replace("p = 1.00", "p > 0.99")
        said |= {"title": over(said["title"]), "about": over(said["about"]), "inside": said["inside"] | {"key": over(said["inside"]["key"]), "why": over(said["inside"]["why"])}}
    if said.get("inside", {}).get("sure") and (one := _one_of(what, table)):
        said["about"], said["inside"]["why"] = f"{said['about']} {one}", f"{said['inside']['why']} {one}"
    if said.get("inside"):
        said["inside"]["filters"] = _told(what["where"], table.columns)
    return said | {"whole": held["names"]} if held.get("names") else said


def _axes(path: Path, what: dict, table: data.Table, home: Path | None, stopped: Callable[[], bool], per: str | None, every: bool = False) -> dict:
    """The axes of this chart without the filters on other columns. `every`: also where no filter is on another one."""
    tall, held = {table.tall.parameter, *table.tall.also} if table.tall else set(), {}
    for axis in ("x", "y", *["group"] * (what["chart"] == "heatmap")):
        its = chartpage.along(what, table) if axis == "x" and what["chart"] == "compare" else what.get(axis)
        own = [w for w in what["where"] if w[0] in tall or its and w[0] == its]
        if own == what["where"] and not every:  # no filter on another column: this axis is the chart's own
            continue
        key = json.dumps([str(path), chartpage.stamp(path), {**what, "where": own}, per, table.rows_sql, table.tall is None], default=str)
        if (found := _whole.pop(key, None)) is None:
            try:
                found = _drawn(chartpage.numbers(path, {k: v for k, v in what.items() if k != "where"} | ({"where": own} if own else {}), home, stopped, per, table=table))
            except duck.DataError:
                if stopped():
                    raise
                found = {}  # no chart without the filters, such as with numbers too large for one
        _whole[key] = found  # the one used last goes last
        for old in list(_whole)[:-120]:
            _whole.pop(old, None)  # several charts are counted at once
        held |= {k: v for k, v in found.items() if k in ("names", "lines", *{"x": ("ends", "across", "step"), "y": ("marks", "bins"), "group": ("down",)}[axis])}
    return held


def _drawn(said: dict) -> dict:
    line, got = said.get("line"), {}
    if c := said.get("compare"):
        got = {"marks": c["marks"], "names": [b["name"] for b in c["boxes"]]}
    elif line:
        got = {"marks": line["marks"], "names": [one["name"] for one in line["lines"]] + ["more"] * line["left_out"]}
    elif s := said.get("scatter"):
        got = {"marks": s["marks"], "across": s["across"], "names": s["names"] + ["more"] * s["left_out"]} | ({"ends": s["ends"]} if s["along"] == "time" else {})
    elif h := said.get("histogram"):
        got = {"bins": [h["start"], h["width"], len(h["groups"][0]["counts"]), h["marks"], h["wanted"], h["step"]]} if h["groups"] else {}
    elif h := said.get("heat"):
        got = {"across": h["across"], "down": h["down"], "step": h["per"]}
    return got | ({"lines": True} if line and not said.get("compare") else {}) | ({"ends": line["ends"]} if line and line["along"] != "words" else {})


def _picks(what: dict, table: data.Table) -> dict:
    """If a filter on the groups themselves left some out: how many groups there were, and how many choices of them p has to count. Never more than all pairs, since those cover any choice."""
    g = what.get("group")
    if not g or not any(w[0] == g for w in what["where"]):
        return {}
    every, left = max(1, table.columns[g].different), max(1, spec._left(what["where"], g, table.columns))
    return {"groups": every, "picks": max(1, min(math.comb(every, left), math.comb(every, 2)))}


def _one_of(what: dict, table: data.Table) -> str:
    """Who steps through the values of a column looks at many charts."""
    for name in dict.fromkeys(w[0] for w in what["where"]):
        c = table.columns[name]
        if name != what.get("group") and c.kind == "category" and c.different > 1 and spec._left(what["where"], name, table.columns) == 1:
            return f"This is 1 of {c.different:,} values of {name}: even when nothing differs, about 1 in 20 such charts looks significant."
    return ""


def _told(where: list, known: spec.Columns) -> list[str]:
    """Each column's filter in the words of its chip (ui/src/app/filtering.ts, told), for the line inside the chart."""
    said = []
    for name in dict.fromkeys(w[0] for w in where):
        mine, short = [w for w in where if w[0] == name], lambda x, c=known[name]: _day(str(x), c.high) if c.kind == "time" else (v if isinstance(v := columns.exact(str(x)), str) else chart.num(float(v))) if c.kind == "number" else spec._text(x) or "(empty)"
        if len(mine) == 1 and mine[0][1] in spec.HAND:
            _, op, v = mine[0]
            said.append(f"{name} last {v:,} day{'s' * (v != 1)}" if op == "last" else f"{name}: {len(v):,} date ranges" if len(v) > 2 else f"{name} {', '.join(short(a) if a == b else f'{short(a)} to {short(b)}' for a, b in v)}")
            continue
        ends = {op: short(v) for _, op, v in mine if op in (">=", "<=")}
        if len(ends) == len(mine):
            low, high = ends.get(">="), ends.get("<=")
            said.append(f"{name} {low if low == high else f'{low} to {high}' if low and high else f'from {low}' if low else f'up to {high}'}")
        elif len(mine) == 1 and mine[0][1] in ("in", "="):
            some = mine[0][2] if isinstance(mine[0][2], list) else [mine[0][2]]
            said.append(f"{name}: {len(some):,} values" if len(some) > 3 else f"{name} {', '.join(map(short, some))}")
        else:
            said.append(spec.told(mine))
    return said


def _day(at: str, newest: str) -> str:
    try:
        day = date.fromisoformat(at[:10])
    except ValueError:
        return at[:16]
    return f"{day:%b} {day.day}" + f" {day.year}" * (at[:4] != newest[:4]) + f" {at[11:16]}".rstrip()


def _says(what: dict, found: chart.Answer) -> None:
    """The chips say which rows are left, so the sentence doesn't. And what may not be claimed isn't."""
    kind, y = what["chart"], what.get("y")
    found.head = found.head.removeprefix(f"This covers only the rows with {spec.told(what['where'])}. ")
    by_itself = any(w[0] == y for w in what["where"])
    if kind == "compare" and len(found.rows) == 1:
        r = found.rows[0]
        found.head = f"{y} of {chart.call(what['group'], r['g'])}: median {chart.num(r['mid'])}, half lies between {chart.num(r['low'])} and {chart.num(r['high'])}."
        found.said = ["One group is left, so nothing is compared."]
    elif kind == "compare" and by_itself:
        some = ", ".join(f"{r['g']} {chart.num(r['mid'])}" for r in sorted(found.rows, key=lambda r: _order(r["g"]))[:6])
        found.head = f"Median of {y}: {some}" + (f" and {len(found.rows) - 6:,} more groups." if len(found.rows) > 6 else ".")
        found.said = [f"Filtered by {y} itself, so nothing is compared."]
    elif kind == "scatter" and by_itself:
        found.head = f"{y} against {what['x']}, {sum(r['n'] for r in found.rows):,} readings."
        found.said, found.rows = [f"Filtered by {y} itself, so no link is judged."], [{"g": r["g"], "n": r["n"]} for r in found.rows]
    elif kind == "control" and by_itself:
        found.head = f"Filtered by {y} itself, so these limits aren't the process's."
        return
    else:
        return
    found.test = None
    for box in (found.plot or {}).get("boxes", []):
        box["apart"] = False


def _order(name: str) -> list:
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", name) if part]


# ---- The cards ----

def counted(path: Path, msg: dict, home: Path | None = None, stopped: Callable[[], bool] = lambda: False) -> dict:
    """`rows`: how many are left, `of`: how many there are. `take`: the parameter of a long table that is drawn. `cards`: for each column asked about {column, unit, find, list} what its card shows under the other filters."""
    table, where = data.table(path, home, stopped), msg.get("where") or []
    if isinstance(take := msg.get("take"), str) and take in longtable.parameters(table):  # the chart shows this parameter, so its readings are counted
        table = longtable.of(table, take)
    if wrong := spec._where(where, table.columns):
        raise duck.DataError(wrong)
    cards = msg.get("cards") if isinstance(msg.get("cards"), list) else []
    ends = _ranges(cards, table, stopped)
    asks, makes = [f"SELECT count(*) n FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)};"], []
    for card in cards:
        name = card.get("column") if isinstance(card, dict) else None
        if name not in table.columns:
            continue
        others = spec.rows([w for w in where if w[0] != name], table.columns)
        make = {"number": lambda n, t, o, c, m: _number(n, t, o, c, m, ends.get(n)), "time": _time}.get(table.columns[name].kind, _words)
        sql, read = make(name, table, others, card, [w for w in where if w[0] == name])
        makes.append((name, read, sql is not None))
        asks += [sql + ";"] if sql else []
    got = duck.query(asks, table.files, stopped=stopped)
    left, rest = got[0][0]["n"], iter(got[1:])
    return {"rows": left, "of": table.rows, "cards": {name: read(next(rest) if asked else []) for name, read, asked in makes}}


def _words(name: str, table: data.Table, others: str, card: dict, mine: list) -> tuple[str | None, Callable]:
    c, v = table.columns[name], f"coalesce(CAST({duck.name(name)} AS VARCHAR), '')"
    found = card.get("find") if isinstance(card.get("find"), str) else ""
    terms = list(dict.fromkeys(t for t in (one.strip().lower() for one in re.split(r"[\r\n\t,;]+", found)) if t))[:2 * MOST]
    whole, chosen = len(terms) > 1 or card.get("list") is True, [spec._text(x) for _, op, x1 in mine if op in ("=", "in") for x in (x1 if op == "in" else [x1])]
    if terms:
        some = f"contains(lower({v}), {duck.text(found.strip().lower())})" + (f" OR lower({v}) IN ({', '.join(map(duck.text, terms))})" if whole else "")  # a name can have a comma of its own
    elif c.values is None:  # too many to list: those that are kept
        some = f"{v} IN ({', '.join(map(duck.text, chosen))})" if chosen else ""
    else:
        some = "true"
    if not some:
        return None, lambda rows: {"values": [], "found": 0, "different": c.different}

    def read(rows: list[dict]) -> dict:
        n = {r["v"]: r["n"] for r in rows if r["v"] != "" or c.empty}
        names = columns.order(c, [x for x in n if x != ""]) + [""] * ("" in n)
        said = {"values": [[x, n[x]] for x in names[:SEEN]], "found": len(names), "different": c.different}
        if terms:
            have = {x.lower() for x in names}
            fits = len(names) <= MOST and sum(map(len, names)) <= LONG
            said |= {"keep": names if fits else None, "missing": [t for t in terms if t not in have] if whole and not any(found.strip().lower() in x for x in have) else [] if whole else [] if names else terms}
        return said
    return f"SELECT {v} v, count(*) FILTER ({others}) n FROM {table.rows_sql} WHERE {some} GROUP BY 1 ORDER BY 1 LIMIT {MOST + 1}", read


def _clean(v: str | None) -> str:
    if not v:
        return ""
    s = re.sub(r"(\.\d*?)0+$", r"\1", v).removesuffix(".") if "e" not in v.lower() else v
    return "0" if s == "-0" else s


def _ranges(cards: list, table: data.Table, stopped: Callable[[], bool]) -> dict[str, tuple[str, str]]:
    """The file's own ends for decimal columns: Column.low and Column.high are rounded for reading."""
    cols = list(dict.fromkeys(n for c in cards if isinstance(c, dict) and (n := c.get("column")) in table.columns
                              and table.columns[n].kind == "number" and not table.columns[n].whole and table.columns[n].different))
    if not cols:
        return {}
    key = json.dumps([[[str(f), *chartpage.stamp(f)] for f in table.files], table.rows_sql])
    known = _ends.setdefault(key, {})
    if missing := [n for n in cols if n not in known]:
        sql = [f"SELECT {part} FROM {table.rows_sql};" for part in columns.parts(f"[min({duck.name(n)})::VARCHAR, max({duck.name(n)})::VARCHAR] AS {duck.name(n)}" for n in missing)]
        for rows in duck.query(sql, table.files, stopped=stopped):
            known |= {n: (_clean(pair[0]), _clean(pair[1])) for n, pair in rows[0].items()}
    for old in list(_ends)[:-8]:
        _ends.pop(old, None)
    return known


def _number(name: str, table: data.Table, others: str, card: dict, mine: list, ends: tuple[str, str] | None = None) -> tuple[str | None, Callable]:
    c = table.columns[name]
    low_s, high_s = ends or (c.low, c.high)
    said = {"low": low_s, "high": high_s, "whole": c.whole}
    if not low_s or not high_s:
        return None, lambda rows: said | {"edges": [], "counts": []}
    low, high = float(low_s), float(high_s)
    if not abs(low) < columns.HUGE or not abs(high) < columns.HUGE:
        return None, lambda rows: said | {"edges": [], "counts": []}
    edges = [low + i for i in range(int(high - low) + 2)] if c.whole and high - low < BARS and max(abs(low), abs(high)) < 9e15 else plot.ticks(low, high, BARS)  # a bar for each
    step, bars = edges[1] - edges[0], len(edges) - 1
    near = max(1e-9, 4 * math.ulp(max(abs(low), abs(high))) / step)  # a value on an edge starts its bar, also where the values differ only in their last digits
    at = f"least({bars - 1}, greatest(0, floor(({duck.name(name)}::DOUBLE - {edges[0]!r}) / {step!r} + {near!r})))::INT"

    def read(rows: list[dict]) -> dict:
        n = {r["b"]: r["n"] for r in rows}
        return said | {"edges": edges, "counts": [n.get(i, 0) for i in range(bars)]}
    return f"SELECT {at} b, count(*) n FROM {table.rows_sql} WHERE {duck.name(name)} IS NOT NULL AND {others} GROUP BY 1", read


def _first(day: date, unit: str) -> date:
    return day - timedelta(day.weekday()) if unit == "week" else day.replace(day=1) if unit == "month" else day.replace(month=1, day=1) if unit == "year" else day


def _next(day: date, unit: str) -> date:
    return day + timedelta(7 if unit == "week" else 1) if unit in ("day", "week") else _first(day + timedelta(32 if unit == "month" else 366), unit)


def _pieces(low: date, high: date, unit: str) -> int:
    first, last = _first(low, unit), _first(high, unit)
    return {"day": (last - first).days, "week": (last - first).days // 7, "month": (last.year - first.year) * 12 + last.month - first.month, "year": last.year - first.year}[unit] + 1


def _clock(name: str, table: data.Table, others: str, low: datetime, high: datetime) -> tuple[str, Callable] | None:
    """Of times that all lie on one day: its hours, or the minutes of one hour."""
    if low.date() != high.date() or low.replace(second=0, microsecond=0) == high.replace(second=0, microsecond=0):
        return None
    unit = "hour" if low.hour != high.hour else "minute"
    first, last = (getattr(t, unit) for t in (low, high))
    starts = [low.replace(second=0, microsecond=0, **({"hour": i, "minute": 0} if unit == "hour" else {"minute": i})) for i in range(first, last + 1)]
    step = timedelta(hours=1) if unit == "hour" else timedelta(minutes=1)

    def read(rows: list[dict]) -> dict:
        n = {r["b"]: r["n"] for r in rows}
        return {"low": str(low), "high": str(high), "units": [unit], "unit": unit, "starts": [f"{t:%Y-%m-%d %H:%M}" for t in starts],
                "ends": [f"{t + step - timedelta(microseconds=1):%Y-%m-%d %H:%M:%S.%f}" for t in starts], "counts": [n.get(i, 0) for i in range(first, last + 1)]}
    return f"SELECT date_part('{unit}', {duck.name(name)}::TIMESTAMP)::INT b, count(*) n FROM {table.rows_sql} WHERE {duck.name(name)} IS NOT NULL AND {others} GROUP BY 1", read


def _time(name: str, table: data.Table, others: str, card: dict, mine: list) -> tuple[str | None, Callable]:
    c = table.columns[name]
    try:
        if short := _clock(name, table, others, *(datetime.fromisoformat(x) for x in (c.low, c.high))):
            return short
        low, high = (datetime.fromisoformat(x).date() for x in (c.low, c.high))
        able = {u: n for u in UNITS if 1 <= (n := _pieces(low, high, u)) <= PIECES}
        able = {u: n for u, n in able.items() if n > 1} or able
    except (TypeError, ValueError, OverflowError):  # Python's own dates end with the year 9999, a file's don't
        able = {}
    if c.per:  # dates that only name a week have no days
        able = {u: n for u, n in able.items() if UNITS.index(u) >= ({"week": 1, "month": 2}.get(c.per, 3))} or able
    if not able:
        return None, lambda rows: {"low": c.low, "high": c.high, "units": [], "unit": "", "starts": [], "ends": [], "counts": []}
    usual = next((u for u in reversed(able) if able[u] >= 8), next(iter(able)))
    unit = card.get("unit") if card.get("unit") in able else usual
    starts = [_first(low, unit)]
    while len(starts) < able[unit]:
        starts.append(_next(starts[-1], unit))

    def read(rows: list[dict]) -> dict:
        n = {str(r["d"])[:10]: r["n"] for r in rows}
        return {"low": str(low), "high": str(high), "units": list(able), "unit": unit, "starts": [str(d) for d in starts],
                "ends": [str(_next(d, unit) - timedelta(1)) for d in starts], "counts": [n.get(str(d), 0) for d in starts]}
    return f"SELECT CAST(date_trunc('{unit}', {duck.name(name)}) AS DATE) d, count(*) n FROM {table.rows_sql} WHERE {duck.name(name)} IS NOT NULL AND {others} GROUP BY 1", read
