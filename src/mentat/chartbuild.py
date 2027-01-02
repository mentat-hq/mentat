"""Behind the Chart Builder on mentat's page: what each column of a file can do, and for a set of places (y, x, group, split) the kinds of chart that
fit, why the others don't, and the numbers of one. What fits is spec.problem()'s word. Here are only the few that a person reads, and the steps of a time."""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from . import chartchip, chartfilter, chartpage, chartsplit, longtable, tablepage
from .erg import chart, data, duck, spec
from .erg.columns import MANY, Column
from .erg.control import FEW
from .erg.plot import GROUPS

PLACES = ("y", "x", "group", "split")
NEEDS = {"trend": "needs y and group", "line": "needs a date on x", "scatter": "needs two numbers", "histogram": "takes one number", "bar": "needs text or date",
         "control": "needs a date on x", "heatmap": "needs x and group"}  # in the order in which the first that fits is drawn
EACH = "reading"  # the step that leaves every reading a point of its own
STEPS = (EACH, *spec.WORDS["per"])
DRAWN = 2000  # with more points than this each step is as full as the next, and single readings of a big file take long
_newest: dict[str, object] = {}  # of the questions of which only the last counts


def newest(msg: dict) -> object:
    """Marks a question as the newest of its kind. Where the messages are read, for threads may start in another order."""
    mine = object()
    _newest[str(msg.get("type"))] = mine
    return mine


def start(ui, agent, conductor, msg: dict) -> None:
    """What the page asks about charts and tables, each in a thread of its own. A chart that was made only goes into the chat."""
    if msg.get("type") == "chart_made":
        chartchip.made(ui, agent, msg, conductor)
        return
    if str(msg.get("type")).startswith("table_"):
        tablepage.start(ui, agent, conductor, msg)
        return
    if str(msg.get("type")).startswith("analysis_"):
        from . import analysispage  # not at the start: it needs what Windows' own Python, which runs the setup, doesn't have
        analysispage.start(ui, agent, conductor, msg)
        return
    answer, more = (chartpage.message, ()) if msg.get("type") == "chart_open" else (message, (newest(msg),))
    threading.Thread(target=answer, args=(ui, agent, conductor, msg, *more), daemon=True).start()


ASKS = {"chart_build": ({"type": "chart_built"}, lambda p, msg, home, stopped: built(p, msg, home, stopped)), "chart_file": ({"type": "chart_columns"}, lambda p, msg, home, stopped: file(p, home)),
        "chart_filter": ({"type": "chart_counts"}, lambda p, msg, home, stopped: chartfilter.counted(p, msg, home, stopped))}


def message(ui, agent, conductor, msg: dict, mine: object) -> None:
    """The page's chart_file {id, path}, chart_build {id, path, at, kind, per, by, sort, fit, where, course} and chart_filter {id, path, where, cards}. A newer one of the last two ends one
    that still counts: that one says `dropped`."""
    kind = str(msg.get("type"))
    stopped = lambda: kind != "chart_file" and _newest.get(kind) is not mine
    said: dict = {}
    try:
        p, home = chartpage._file(agent, conductor, str(msg.get("path") or "")), agent.ws._data_copies()
        with chartpage.ONE:
            if not stopped():
                said = ASKS[kind][1](p, msg, home, stopped)
    except (duck.DataError, PermissionError) as e:
        said["why"] = str(e)
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said["why"] = f"This chart couldn't be drawn ({type(e).__name__})."
    if stopped():
        said = {"dropped": True}
    ui.emit({**ASKS[kind][0], "id": msg.get("id"), **said})


def file(path: Path, home: Path | None = None) -> dict:
    """Its columns. `no`: why one can't go on a place. `first`: the places where a click puts it, the likeliest first; split is only chosen. `of`, in a long table: "one" for a parameter, which stands
    here like a column, and "all" for the column that names them. `long`: how many there are, if the file is such a table."""
    table, found = data.table(path, home), []
    its, long = longtable.parameters(table), table.tall
    known = table.columns | {name: c for name, (_, c, _) in its.items()}
    most = max((n for *_, n in its.values()), default=table.rows)
    for name, c in known.items():
        if its and name == long.value[0]:  # all of them mixed
            continue
        no = {p: why for p in PLACES if (why := _no(p, name, known, most if its and name != long.parameter else table.rows))}
        if name in its:
            no |= dict.fromkeys(("group", "split"), longtable.GOES)
        elif its and name == long.parameter:
            no |= dict.fromkeys(("y", "x", "group"), longtable.ALONE)
        order = {"number": ("y", "x", "group"), "time": ("x",)}.get(c.kind, ("group", "x")) if "split" in no or not its or name != long.parameter else ("split",)
        found.append({**({"of": "one"} if name in its else {"of": "all"} if its and name == long.parameter else {}), "name": name, "kind": {"number": "number", "time": "time"}.get(c.kind, "words"), "low": c.low, "high": c.high, "different": c.different, "no": no, "first": [p for p in order if p not in no]})
    return {"rows": table.rows, "columns": found, "kinds": NEEDS, **({"long": long.many} if its else {})}


def _no(place: str, name: str, columns: dict[str, Column], rows: int) -> str:
    """Why this column can't go on this place, in a few words."""
    c = columns[name]
    if not c.different:
        return "it is empty"
    if place == "split":
        return chartsplit.no(name, c, rows)
    if place == "y":
        return "y needs a number" if spec.problem({"chart": "histogram", "y": name}, columns) else ""
    if place == "x" and c.kind in ("number", "time"):
        return ""
    if place == "group" and (c.kind == "time" or c.kind == "number" and not (c.whole and c.different <= MANY or c.jmp in ("ordinal", "nominal"))):
        return "group needs text"
    return f"{c.different:,} values, at most {MANY} fit" if spec.problem({"chart": "bar", "x": name}, columns) else ""


def _described(kind: str, y: str | None, x: str | None, group: str | None, columns: dict[str, Column]) -> dict | None:
    """The places as a description of this kind, None if they don't make one. What they hold is for spec.problem()."""
    timed, number = (columns[x].kind == k if x else False for k in ("time", "number"))
    d = {"y": y, "x": x, "group": group}
    if kind == "trend" and y and (group and (timed or not x) or x and not group and not timed and not number):
        d = {"y": y, "x": x if group else None, "group": group or x}
    elif kind == "histogram" and (y and not x or number and not y):
        d = {"y": y or x, "group": group}
    elif kind == "bar" and (group and not x):
        d = {"y": y, "x": group}
    elif not (kind in ("line", "scatter", "control") and y and x or kind == "bar" and x or kind == "heatmap" and x and group) or kind == "control" and not (timed or number and columns[x].whole):
        return None
    return {"chart": "compare" if kind == "trend" else kind, **{k: v for k, v in d.items() if v}}


def holds(table: data.Table, d: dict) -> bool:
    """Whether the places can say this chart. They would make another kind of a comparison that also names a column without dates."""
    return d.get("x") not in table.columns or _described("trend" if d["chart"] == "compare" else d["chart"], d.get("y"), d["x"], d.get("group"), table.columns) is not None


def _steps(y: str | None, x: str, group: str | None, where: list, table: data.Table, ask: Callable) -> dict[str, int]:
    """The steps of a time, from every reading to months, and how many points the longest group then has. Of steps that cut the readings alike only the widest stays."""
    own = table.columns[x].per
    able = [EACH, *STEPS[(*STEPS, "quarter").index(own) if own else 1:]]
    cut = {s: "x" if s == EACH else f"date_trunc('{s}', x)" for s in able}
    wider = [(s, w) for i, s in enumerate(able) for w in able[i + 1:]]
    counts = ", ".join([*(f"count(DISTINCT {cut[s]}) {duck.name(s)}" for s in able), *(f"count(DISTINCT ({cut[s]}, {cut[w]})) {duck.name(s + ' ' + w)}" for s, w in wider if (s, w) == ("week", "month"))])
    rows = f"{chart._rows({'x': x, 'y': y, 'group': group, 'where': where}, table)} WHERE x IS NOT NULL{' AND y IS NOT NULL' if y else ''}"
    seen = ask(f"SELECT {counts} FROM {rows}")[0][0]
    most = ask(f"SELECT {', '.join(f'max({duck.name(s)}) {duck.name(s)}' for s in able)} FROM (SELECT g, {', '.join(f'count(DISTINCT {cut[s]}) {duck.name(s)}' for s in able)} FROM {rows} GROUP BY g)")[0][0] if group else seen
    alike = lambda s, w: seen[s] == seen[w] == seen.get(f"{s} {w}", seen[s])  # a week can lie in two months, all else lies in one
    return {s: most[s] for s in able if seen[s] > 1 and not any(alike(s, w) for a, w in wider if a == s)}


def built(path: Path, msg: dict, home: Path | None = None, stopped: Callable[[], bool] = lambda: False) -> dict:
    """`long`: which parameter of a long table is drawn. `kinds`: each with why it doesn't fit, or nothing. `kind`: the one asked for, else the first that fits. `steps`: the choices for its time, none where
    they would change nothing. `per`: the step that is drawn. `rows`: how many of the file's `where` leaves. `what`: the chart's description, to open it again. And the numbers, as for a chart of an answer."""
    full, at = data.table(path, home, stopped), msg.get("at") if isinstance(msg.get("at"), dict) else {}
    y, x, group, split = (at.get(p) or None for p in PLACES)
    table, its, long = full, [n for n in (y, x) if isinstance(n, str) and n not in full.columns and n in longtable.parameters(full)], full.tall
    if len(its) > 1 or its and split == long.parameter:
        raise duck.DataError(f"A chart takes one {long.parameter} at a time.")
    if its:
        table = longtable.of(full, its[0])
    elif longtable.parameters(full) and split == long.parameter and not y:
        y, table = long.value[0], replace(full, tall=None)  # a chart for each, so they are not mixed
    for p, name in (("y", y), ("x", x), ("group", group), ("split", split)):
        if name is not None and (not isinstance(name, str) or name not in table.columns):
            raise duck.DataError(f"There is no column {name} any more.")
        if name and (no := _no(p, name, table.columns, table.rows)):
            raise duck.DataError(f"{name}: {no}.")
    if not (y or x or group or split):
        raise duck.DataError("No column has been chosen yet.")
    where, ask = msg.get("where") or [], lambda sql: duck.query(sql, table.files, stopped=stopped)
    if wrong := spec._where(where, table.columns):
        raise duck.DataError(wrong)
    timed = bool(x) and table.columns[x].kind == "time"
    one = [w for w in where if table.tall and w[0] in (table.tall.parameter, *table.tall.also)]
    steps = _steps(y, x, group, one, table, ask) if timed else {}  # of all rows, so that no filter changes the step
    groups = table.columns[group].different if group and x else 1
    able = {"trend": [s for s, n in steps.items() if s != EACH], "line": [s for s, n in steps.items() if s != EACH or n <= DRAWN], "control": [s for s, n in steps.items() if n >= FEW and (s != EACH or n <= DRAWN)],
            "bar": [s for s, n in steps.items() if (s != EACH or len(steps) == 1) and n * groups <= GROUPS or (s != EACH or table.columns[x].per == "quarter") and n > GROUPS and not y]}  # more bars than that are drawn as lines, and with a y that is what "line" does
    if timed and group:  # the columns of a heatmap are those of all groups together
        able["heatmap"] = [s for s, n in _steps(y, x, None, one, table, ask).items() if s != EACH and n <= MANY]
    if steps and not able["trend"]:  # all within an hour
        able["trend"] = able["line"]
    kinds, described = {}, {}
    for kind, needs in NEEDS.items():
        d = _described(kind, y, x, group, table.columns)
        if timed and not y and kind in ("line", "control"):
            needs = "needs a number on y"
        elif y and group and kind == "trend":
            needs = "needs a date on x, or nothing"
        elif kind == "bar" and x and table.columns[x].kind == "number":
            needs = f"{table.columns[x].different:,} values, at most {GROUPS} fit"
        elif kind == "heatmap" and group and x and not timed and table.columns[x].different > MANY:
            needs = f"{table.columns[x].different:,} values, at most {MANY} fit"
        wrong = needs if d is None or spec.problem(d, table.columns) else spec.problem(d | {"where": where}, table.columns)
        if not wrong and kind == "control" and group and split:
            wrong = "group or split, not both"
        if not wrong and spec.problem(d | {"where": where}, table.columns, table.tall):  # its sentence is for a model
            wrong = f"needs one {table.tall.parameter}"
        numbered = not timed and bool(x) and table.columns[x].kind == "number"  # of these, too, more than GROUPS bars are a line
        if not wrong and kind == "bar" and x and (not able["bar"] if timed and steps else not timed and (groups > 1 or numbered) and table.columns[x].different * groups > GROUPS):
            wrong = f"more than {GROUPS} bars"
        if not wrong and kind == "heatmap" and timed and not able["heatmap"]:
            wrong = f"more than {MANY} columns"
        kinds[kind], described[kind] = wrong, d
    asked = msg.get("kind") if isinstance(msg.get("kind"), str) else ""
    kind = asked if kinds.get(asked) == "" else next((k for k, wrong in kinds.items() if not wrong), None)
    said = {"kind": kind, "kinds": kinds, **longtable.says(full, {"y": y, "split": split}, its[0] if its else ""), "steps": [], "per": None, "of": table.rows, "rows": ask(f"SELECT count(*) n FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)}")[0][0]["n"] if where else table.rows}
    if kind is None:
        return said
    if kind == "trend" and timed and msg.get("course") is True:  # the chart came without a date: that only draws the course, and the test stays the chart's
        described[kind].pop("x")
    d, per = described[kind] | ({"where": where} if where else {}), None
    if kind == "scatter" and msg.get("fit") == "orthogonal":
        d["fit"] = "orthogonal"
    if split:
        d |= {"split": split} | {f: msg[f] for f in ("by", "sort") if isinstance(msg.get(f), str) and msg[f]}
    if timed and kind in ("trend", "line", "bar", "control", "heatmap"):
        fine = said["steps"] = able[kind]
        usual = spec.step(table.columns[x]) or table.columns[x].per
        if kind == "control" and EACH in fine:  # its points are single readings unless someone wants means
            first = EACH
        else:
            first = next((s for s in fine if usual in STEPS and STEPS.index(s) >= STEPS.index(usual)), fine[-1] if fine else usual if usual in STEPS and kind != "control" else None)
        per = said["per"] = msg.get("per") if msg.get("per") in fine else first
        if len(fine) < 2:
            said["steps"] = []
        if per and per != EACH and kind != "trend":  # the test between groups finds its own step: by month it has too few points and sees no difference
            d["per"] = per
    d = longtable.written(full, d, its[0] if its else "")
    try:
        return said | {"what": d} | chartfilter.numbers(path, d, home, stopped, (per if timed else "") if kind == "trend" else None)
    except duck.DataError as e:  # the kinds and steps still hold, such as with too few points for control limits
        return said | {"why": str(e)}
