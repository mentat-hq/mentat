"""What a chart shows, as a small JSON object that Qwen or another agent writes: its fields, what is wrong with one, and its rows as SQL.

PAGE is all a model needs to read. With a longer one, which also had pictures, Qwen wrote 40 of 40 right at the first try (Dec 26 2026).
"""
from __future__ import annotations

import datetime
import difflib
import json
import math
import re
from decimal import Decimal, InvalidOperation

from . import duck, tall
from .columns import HUGE, MANY, Column

PAGE = """Describe the chart as one JSON object. mentat computes it, so never compute or invent numbers.
"chart" is one of:
  compare    a number per group, to see whether groups differ. Mean, median and spread per group with the fitting test. Needs y and group.
             Add x (a time or a second category) to compare within each day, shift or batch.
  scatter    one number against another. Needs x and y. group looks at each group by itself.
  histogram  how the values of one number are distributed. Needs y. group splits it.
  bar        one bar per category. Needs x. Counts rows, or give y and stat. group splits the bars.
  heatmap    a colored cell for each pair of two categories, such as a confusion matrix. Needs x (across) and group (down). Counts rows, or give y and stat. A time on x takes per.
  line       a number over time. Needs x and y. group gives one line each.
  control    a control chart (SPC): is a process steady, and which points fall out? Needs x (a time) and y. group gives each its own limits.
             For XBar/R add "within": "range", for XBar/S "within": "sd": a subgroup is then all readings with the same x (a lot is fine) or the same "per".
             Its limits come from the readings, never from a spec. For spec limits take histogram, or bar with "where" to count the rows beyond a limit.
  why        what is behind a number that goes bad, or what is related to it. Searches every step, tool and number of the
             file. Needs y only. If the request says that one group is off ("why is y low on A"), take compare instead.
             "Only A" is a filter: stay with why and put A in "where".
Fields: "chart", "y", "x", "group" as above, always column names from the list, and if needed
  "stat": mean, median, min, max, sum or count (bar and line; mean if left out)
  "per": hour, day, week or month (line, bar and control over time)
  "where": rows to keep, a list of [column, op, value] with op =, !=, <, <=, >, >= or in; every one has to hold; dates as 2026-01-31
Leave out what isn't needed. "Why is y low on group A" compares A with the other groups, so don't filter to A.
If a column the request needs is missing, or two columns could be meant, reply {"ask": "a short question"} instead.
Example: {"chart": "compare", "y": "width_um", "group": "line", "where": [["shift", "=", "night"]]}
Example for "why is the width low on line 3": {"chart": "compare", "y": "width_um", "group": "line"}
"""
NEEDS = {"compare": ("y", "group"), "scatter": ("x", "y"), "histogram": ("y",), "bar": ("x",), "heatmap": ("x", "group"), "line": ("x", "y"), "why": (), "control": ("x", "y")}
MAY = {"why": ("y", "dates"), "compare": ("x", "per", "unit"), "scatter": ("group", "fit"), "histogram": ("group",), "bar": ("y", "stat", "group", "per"), "heatmap": ("y", "stat", "per"), "line": ("group", "stat", "per"), "control": ("group", "per", "within", "fixed", "phase")}
WORDS = {"stat": ("mean", "median", "min", "max", "sum", "count"), "per": ("hour", "day", "week", "month"), "dates": ("step", "measurement", "neither"), "within": ("range", "sd"), "fit": ("least squares", "orthogonal")}
OPS = ("=", "!=", "<", "<=", ">", ">=", "in")
HAND = ("within", "last")  # of dates, and only by hand in the Chart Builder: in one of several [from, to], and the last n days of the file
LISTED = 150
KEPT = 6  # values of a filter in a sentence
STEPS = ((3, "hour"), (62, "day"), (800, "week"))  # the first whose days hold the file's, so that a line has some 10 to 100 points
Columns = dict[str, Column]


def listed(columns: Columns, room: int = 0) -> str:
    """The columns, as the model reads them: the first LISTED of a very wide file, or as many as fit in `room` characters, told more briefly to get more in."""
    for most in (300, 100, 50, 0):
        lines = [f"  {name}: {c.says()[:most]}" if most else f"  {name}" for name, c in list(columns.items())[:None if room else LISTED]]
        if not room or sum(map(len, lines)) + len(lines) <= room:
            break
    while room and lines and sum(map(len, lines)) + len(lines) > room:
        del lines[len(lines) * 9 // 10:]
    return "\n".join(lines) + (f"\n  and {len(columns) - len(lines):,} more" if len(columns) > len(lines) else "")


def problem(d: object, columns: Columns, long: tall.Tall | None = None) -> str:
    """What is wrong with this description, said so that a model can fix it; empty if nothing is."""
    if not isinstance(d, dict):
        return "The description is one JSON object."
    chart = d.get("chart")
    if not isinstance(chart, str) or chart not in NEEDS:
        return f'"chart" can\'t be {json.dumps(chart)}. It is one of: {", ".join(NEEDS)}.'
    for f in NEEDS[chart]:
        if d.get(f) is None:
            return f'"{chart}" needs "{f}"' + (f": {', '.join(WORDS[f])}." if f in WORDS else ", a column name.")
    for f, v in d.items():
        if v is not None and f not in ("chart", "where") and (wrong := _field(chart, f, v, columns)):
            return wrong
    counting = chart in ("bar", "heatmap")
    counts = counting and d.get("stat") == "count"  # a count needs no number
    if (y := d.get("y")) and columns[y].kind != "number" and not counts:
        return f'"y" has to be a number, {y} is {_a(columns[y])}.' + (' To count rows leave "y" out.' if counting else "")
    if counting and not y and d.get("stat") not in (None, "count"):
        return f'"stat": {d["stat"]} needs "y", a number. To count rows leave "stat" out.'
    if chart == "scatter" and columns[d["x"]].kind not in ("number", "time"):
        return f'"x" of a scatter has to be a number or a time, {d["x"]} is {_a(columns[d["x"]])}. "compare" takes it as "group".'
    if chart == "heatmap" and columns[d["group"]].kind == "time":
        return f'"group" of a heatmap has to be a category, {d["group"]} is a time. Put it on "x".'
    if chart == "control" and not d.get("within") and columns[d["x"]].kind not in ("number", "time"):
        return f'"x" of a control chart has to be a number or a time, which puts the points in order, {d["x"]} is {_a(columns[d["x"]])}.'
    if chart == "control" and "fixed" in d and (wrong := fixed_wrong(d["fixed"], d.get("within"), d.get("phase"))):
        return wrong
    if (chart == "line" or d.get("per")) and not d.get("x"):
        return '"per" needs "x", a time.'
    if (chart == "line" or d.get("per")) and columns[d["x"]].kind != "time" and (d.get("per") or not columns[d["x"]].whole):  # a line goes along weeks 1 to 53 too
        return f'"x" has to be a time for {"a line" if chart == "line" else "per"}, {d["x"]} is {_a(columns[d["x"]])}.' + (' Use "bar".' if chart == "line" else ' Leave "per" out.')
    if d.get("per") and (own := columns[d["x"]].per) and WORDS["per"].index(d["per"]) < (*WORDS["per"], "quarter").index(own):
        return f'{d["x"]} only says the {own}, so "per" can\'t be {d["per"]}. Leave "per" out.'
    where = [] if d.get("where") is None else d["where"]
    if wrong := _where(where, columns):
        return wrong
    if long and (wrong := tall.wrong(d, long, *parameters(where, long, columns))):
        return wrong
    if d.get("phase") and d["phase"] in (d.get("group"), d["x"], d["y"]):
        return f'"phase": {d["phase"]} already is another part of this chart. A phase is a stretch with control limits of its own, such as before and after a change.'
    for f in ("group", "phase", "x"):
        col = d.get(f)
        if col and (f != "x" or chart in ("compare", "bar", "heatmap") and columns[col].kind != "time") and _left(where, col, columns) > MANY:
            return f'"{f}": {col} has about {columns[col].different:,} different values, at most {MANY} fit. Take another column, or keep some of them with "where".'
    return ""


def step(c: Column) -> str:
    """The "per" that suits a time column's reach, "" if its own dates are that coarse already."""
    try:
        days = (datetime.datetime.fromisoformat(c.high) - datetime.datetime.fromisoformat(c.low)).days
    except (TypeError, ValueError):
        return ""
    per = next((name for most, name in STEPS if days < most), "month")
    return "" if c.per and WORDS["per"].index(per) <= (*WORDS["per"], "quarter").index(c.per) else per


def _a(c: Column) -> str:
    return {"number": "a number", "time": "a time"}.get(c.kind, "text")


def _near(word: object, words: list[str]) -> str:
    low = {w.lower(): w for w in words}
    close = difflib.get_close_matches(str(word).lower(), low, 3, 0.7)
    if len(close) == 1:
        return f" Did you mean {low[close[0]]}?"
    if close:
        return f" Did you mean {' or '.join(low[c] for c in close)}?"
    return f" There are: {', '.join(words[:40])}{f' and {len(words) - 40:,} more' if len(words) > 40 else ''}."


def _field(chart: str, f: str, v: object, columns: Columns) -> str:
    takes = NEEDS[chart] + MAY[chart]
    if f not in takes:
        return f'"{chart}" has no "{f}". It takes: {", ".join(takes)}, where.' + (' Leave "group" out to search everything. Only if the request says that one group is off, take "compare".' if (chart, f) == ("why", "group") else "")
    if f == "unit":
        missing = next((c for c in (v if isinstance(v, list) and v else [v]) if not isinstance(c, str) or c not in columns and v != "reading"), None)
        return "" if missing is None else f'"unit": there is no column {json.dumps(missing)}.{_near(missing, list(columns))} It names what holds readings together, such as a lot, or is "reading" to count each one.'
    if f != "fixed" and not isinstance(v, str):
        return f'"{f}" takes one name, not {json.dumps(v)}.'
    if f == "fixed":
        return ""  # fixed_wrong() looks at it once the rest is known to be right
    if f in WORDS:
        return "" if v in WORDS[f] else f'"{f}" can\'t be {json.dumps(v)}. It is one of: {", ".join(WORDS[f])}.'
    return "" if v in columns else f'"{f}": there is no column {json.dumps(v)}.{_near(v, list(columns))}'


def same(typed: object, name: str) -> bool:
    """Whether a phase in `fixed` is the one of this name: 1, "1" and 1.0 are."""
    if " ".join(str(typed).split())[:60] == name:
        return True
    try:
        return Decimal(str(typed).strip()) == Decimal(name.strip())
    except InvalidOperation:
        return False


def fixed_wrong(v: object, within: str | None, phase: str | None = None) -> str:
    """What is wrong with control limits that someone typed in, beside those of `within`: one set, or with phases a list of them."""
    if phase:
        if not isinstance(v, list) or not v or not all(isinstance(one, dict) and type(one.get("phase")) in (str, int, float) for one in v):
            return '"fixed" is a list with "phase": [{"phase": "before", "low": 45, "high": 55}, ...]. A phase without limits there gets them from its readings.'
        if any(same(a["phase"], str(b["phase"])) for i, a in enumerate(v) for b in v[:i]):
            return '"fixed" names a phase twice.'
        return next((f'{wrong} That is phase {json.dumps(one["phase"])}.' for one in v if (wrong := fixed_wrong({k: x for k, x in one.items() if k != "phase"}, within))), "")
    if not isinstance(v, dict) or not v.keys() <= {"low", "center", "high", "within"} or "within" in v and not isinstance(v["within"], dict):
        return '"fixed" holds the control limits to use: {"low": 45, "center": 50, "high": 55}. "center" can be left out' + (', and "within" can hold those of the ' + ("ranges" if within == "range" else "standard deviations") + "." if within else ".")
    if "within" in v and not within:
        return '"fixed": its "within" needs "within": range or sd.'
    for at, one, needs in (('"fixed"', {k: x for k, x in v.items() if k != "within"}, ("low", "high")), *([('"within" in "fixed"', v["within"], ("high",))] if "within" in v else [])):
        if missing := next((k for k in needs if k not in one), None):
            return f'{at} needs "{missing}", a number.'
        if odd := next((k for k, x in one.items() if k not in ("low", "center", "high") or type(x) not in (int, float) or not abs(x) < HUGE), None):  # NaN isn't below it either
            return f'{at}: "{odd}" can\'t be {json.dumps(one[odd])}. It takes "low", "center" and "high", each a number.'
        told = [one[k] for k in ("low", "center", "high") if k in one]
        if at != '"fixed"' and (min(told) < 0 or not one["high"]):
            return f"{at}: how far readings lie apart is never below 0, so \"high\" has to be above it."
        if any(a >= b for a, b in zip(told, told[1:])):
            return f'{at}: "low" has to be below "high"' + (', and "center" between them.' if "center" in one else ".")
    return ""


def _where(where: object, columns: Columns) -> str:
    """What is wrong with the rows to keep."""
    if not isinstance(where, list) or not all(isinstance(w, list) and len(w) == 3 for w in where):
        return '"where" is a list of [column, op, value], for example [["shift", "=", "night"]].'
    for col, op, v in where:
        if not isinstance(col, str) or col not in columns:
            return f'"where": there is no column {json.dumps(col)}.{_near(col, list(columns))}'
        if op in HAND and columns[col].kind == "time":
            if not _by_hand(op, v, columns[col]):
                return f'"where": {json.dumps([col, op, v])} doesn\'t work.'
            continue
        values = v if isinstance(v, list) else [v]
        if op not in OPS or (op == "in") != isinstance(v, list) or not values or any(x is None or isinstance(x, (list, dict)) for x in values):
            return f'"where": {json.dumps([col, op, v])} doesn\'t work. op is one of {", ".join(OPS)}; "in" takes a list, the others one value.'
        c = columns[col]
        for x in values:
            if c.kind == "time" and (at := _time(x)) and at.tzinfo:
                return f'"where": write {json.dumps(x)} without a zone. The times of {col} are {c.zone or "as the file shows them, without a zone"}.'
            if c.kind == "number" and _number(x) is None or c.kind == "time" and _time(x) is None:
                return f'"where": {col} is {_a(c)}, {json.dumps(x)} isn\'t. Write it like {"2026-01-31" if c.kind == "time" else "12.5"}.'
            if c.values is not None and c.kind == "category" and op in ("=", "!=", "in") and _text(x) not in (*c.values, *c.elsewhere) and not (_text(x) == "" and (c.empty or op in ("!=", "in"))):
                return f'"where": {col} never is {json.dumps(x)}.{_near(x, c.values)}'
        if c.kind == "time" and len({len(str(x)) == 10 for x in values}) > 1:
            return f'"where": {json.dumps(values)} mixes days and times. Give only days, such as 2026-01-31, or only times.'
    for col, _, _ in where:  # once every filter is known to be right
        c = columns[col]
        if c.values is not None and not _left(where, col, columns) and not _empties(where, col, c) and not (c.elsewhere and (c.kind == "time" or any(_passes(where, col, x, c) for x in c.elsewhere))):
            return f'"where": no row is left, every filter has to hold at once. For several values of {col} use "in".'
    return ""


def _by_hand(op: str, v: object, c: Column) -> bool:
    day = lambda x: isinstance(x, str) and len(x) == 10 and _time(x) is not None
    if op == "last":
        return type(v) is int and 1 <= v <= 36_525 and day(str(c.high)[:10])
    return isinstance(v, list) and 1 <= len(v) <= 500 and all(isinstance(r, list) and len(r) == 2 and all(map(day, r)) and r[0] <= r[1] for r in v)


def _number(x: object) -> Decimal | None:
    """Exact, since a serial number of 18 digits is no float."""
    return Decimal(str(x)) if not isinstance(x, bool) and re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]{1,3})?", str(x)) and math.isfinite(float(str(x))) else None


def _time(x: object) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(x)) if re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(x)) else None
    except ValueError:
        return None


def _text(x: object) -> str:
    return json.dumps(x) if isinstance(x, bool) else str(x)


TESTS = {"=": lambda x, v: x == v, "!=": lambda x, v: x != v, "in": lambda x, v: x in v, "<": lambda x, v: x < v, "<=": lambda x, v: x <= v,
         ">": lambda x, v: x > v, ">=": lambda x, v: x >= v}


def parameters(where: list, long: tall.Tall, columns: Columns) -> tuple[int, list[str] | None]:
    """How many parameters of a tall table pass the filters, and which, where that is known."""
    c, ops = columns[long.parameter], {op for name, op, _ in where if name == long.parameter}
    left = min(_left(where, other, columns) for other in (long.parameter, *long.also))
    kept = [_text(x) for x in c.values if _passes(where, long.parameter, x, c)] if c.values is not None else None
    if kept is not None and left < len(kept):  # a filter on the column beside it
        kept = None
    return left + (1 if ops and _empties(where, long.parameter, c) else 0), kept


def _empties(where: list, col: str, c: Column) -> bool:
    """Whether the empty cells of a column of words pass the filters on it: "" stands for them, and none is before or after a word."""
    return bool(c.kind == "category" and c.empty) and all(op in ("=", "!=", "in") for name, op, _ in where if name == col) and _passes(where, col, "", c)


def _passes(where: list, col: str, x: object, c: Column) -> bool:
    same = _number if c.kind == "number" else _text
    return all(TESTS[op](same(x), [same(y) for y in v] if op == "in" else same(v)) for name, op, v in where if name == col)


def _left(where: list, col: str, columns: Columns) -> int:
    """How many different values of a column pass the filters on it; for one with many values a guess."""
    c, mine = columns[col], [(op, v) for name, op, v in where if name == col]
    if c.values is None or c.kind == "time":
        return min([c.different, *(len(v) if op == "in" else 1 for op, v in mine if op in ("=", "in"))])
    return sum(_passes(where, col, x, c) for x in c.values)


def told(where: list) -> str:
    """The rows to keep, in words for a person. One line, however long a name or a list is."""
    short = lambda x: " ".join(_text(x).split())[:60] or "empty"
    value = lambda v: " or ".join(map(short, v[:KEPT])) + (f" or {len(v) - KEPT:,} more" if len(v) > KEPT else "")
    spans = lambda op, v: f"last {v:,} day{'s' * (v != 1)}" if op == "last" else f"{len(v):,} date ranges" if len(v) > KEPT else " or ".join(f"{a} to {b}" if a != b else a for a, b in v)
    return " and ".join(f"{short(c)} {spans(op, v)}" if op in HAND else f"{short(c)} {'=' if op == 'in' else op} {value(v if op == 'in' else [v])}" for c, op, v in where)


def rows(where: list | None, columns: Columns) -> str:
    """The rows to keep, as an SQL condition. The description has been checked by problem()."""
    said = ["true"]
    for col, op, v in where or []:
        c, values = columns[col], v if op == "in" else [v]
        name = duck.name(col)
        if op in HAND:
            if c.kind != "time" or not _by_hand(op, v, c):
                raise duck.DataError("the filter hasn't been checked")
            day = f"CAST({name} AS DATE)"
            spans = " OR ".join(f"{day} BETWEEN DATE '{a}' AND DATE '{b}'" for a, b in v) if op == "within" else ""
            said.append(f"({spans})" if spans else f"{day} > DATE '{str(c.high)[:10]}' - {v}")
            continue
        if c.kind == "number":
            if any(_number(x) is None for x in values):
                raise duck.DataError("the filter hasn't been checked")
            told = [str(x) for x in values]  # as written: a serial number of 18 digits is no float
        elif c.kind == "time":
            if any((at := _time(x)) is None or at.tzinfo for x in values):
                raise duck.DataError("the filter hasn't been checked")
            days = all(len(str(x)) == 10 for x in values)  # a day is the whole day: up to the 30th has all of the 30th
            name = f"CAST({name} AS {'DATE' if days else 'TIMESTAMP'})"
            told = [f"{'DATE' if days else 'TIMESTAMP'} '{_time(x):{'%Y-%m-%d' if days else '%Y-%m-%d %H:%M:%S.%f'}}'" for x in values]
        else:
            if op not in OPS:
                raise duck.DataError("the filter hasn't been checked")
            name, texts = f"CAST({name} AS VARCHAR)", [_text(x) for x in values]
            if op in ("=", "!=", "in") and "" in texts:  # '' stands for an empty cell, as in steps.py
                some = [duck.text(x) for x in texts if x != ""]
                blank = f"nullif({name}, '') IS {'NOT ' if op == '!=' else ''}NULL"
                said.append(f"({blank} OR {name} IN ({', '.join(some)}))" if some else blank)
                continue
            told = [duck.text(x) for x in texts]
        if op not in OPS:
            raise duck.DataError("the filter hasn't been checked")
        said.append(f"{name} IN ({', '.join(told)})" if op == "in" else f"{name} {'IS DISTINCT FROM' if op == '!=' else op} {told[0]}")
    return " AND ".join(said)
