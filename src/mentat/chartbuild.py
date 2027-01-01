"""Behind the Chart Builder on mentat's page: what each column of a file can do, and for a set of places (y, x, group) the kinds of chart that
fit, why the others don't, and the numbers of one. What fits is spec.problem()'s word. Here are only the few that a person reads, and the steps of a time."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import chartpage
from .erg import chart, data, duck, spec
from .erg.columns import FEW, MANY, Column
from .erg.plot import GROUPS

PLACES = ("y", "x", "group")
NEEDS = {"trend": "needs y and group", "line": "needs a date on x", "scatter": "needs two numbers", "histogram": "takes one number", "bar": "needs text or date",
         "control": "needs a date"}  # in the order in which the first that fits is drawn
STEPS = spec.WORDS["per"]
_newest: list[object] = [None]


def message(ui, agent, conductor, msg: dict) -> None:
    """The page's chart_file {id, path} and chart_build {id, path, at, kind, per, where}. A newer chart_build ends one that still counts: that one says `dropped`."""
    build, mine = msg.get("type") == "chart_build", object()
    if build:
        _newest[0] = mine
    stopped = lambda: build and _newest[0] is not mine
    said: dict = {}
    try:
        p, home = chartpage._file(agent, conductor, str(msg.get("path") or "")), agent.ws._data_copies()
        with chartpage.ONE:
            if not stopped():
                said = built(p, msg, home, stopped) if build else file(p, home)
    except (duck.DataError, PermissionError) as e:
        said["why"] = str(e)
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said["why"] = f"This chart couldn't be drawn ({type(e).__name__})."
    if stopped():
        said = {"dropped": True}
    ui.emit({"type": "chart_built", "id": msg.get("id"), **said} if build else {"type": "chart_columns", "id": msg.get("id"), **said})


def file(path: Path, home: Path | None = None) -> dict:
    """Its columns. `no`: why one can't go on a place. `first`: the places where a click puts it, the likeliest first."""
    table, found = data.table(path, home), []
    for name, c in table.columns.items():
        no = {p: why for p in PLACES if (why := _no(p, name, table.columns))}
        order = {"number": ("y", "x", "group"), "time": ("x",)}.get(c.kind, ("group", "x"))
        found.append({"name": name, "kind": {"number": "number", "time": "time"}.get(c.kind, "words"), "low": c.low, "high": c.high, "different": c.different, "no": no, "first": [p for p in order if p not in no]})
    return {"rows": table.rows, "columns": found}


def _no(place: str, name: str, columns: dict[str, Column]) -> str:
    """Why this column can't go on this place, in a few words."""
    c = columns[name]
    if not c.different:
        return "it is empty"
    if place == "y":
        return "y needs a number" if spec.problem({"chart": "histogram", "y": name}, columns) else ""
    if place == "x" and c.kind in ("number", "time"):
        return ""
    if place == "group" and (c.kind == "time" or c.kind == "number" and not (c.whole and c.different <= FEW or c.jmp in ("ordinal", "nominal"))):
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
    elif not (kind in ("line", "scatter", "control") and y and x or kind == "bar" and x) or kind == "control" and not (timed or number and columns[x].whole):
        return None
    return {"chart": "compare" if kind == "trend" else kind, **{k: v for k, v in d.items() if v}}


def _steps(y: str | None, x: str, where: list, table: data.Table, ask: Callable) -> dict[str, int]:
    """How many hours, days, weeks and months with readings there are, without those that the column doesn't tell apart. Of two steps that cut the readings alike only the wider stays."""
    own = table.columns[x].per
    able = STEPS[(*STEPS, "quarter").index(own) if own else 0:]
    if not able:
        return {}
    counts = ", ".join(f"count(DISTINCT date_trunc('{s}', x)) {duck.name(s)}" for s in able)
    seen = ask(f"SELECT {counts} FROM {chart._rows({'x': x, 'y': y, 'where': where}, table)} WHERE x IS NOT NULL{' AND y IS NOT NULL' if y else ''}")[0][0]
    return {s: n for s, n in seen.items() if n > 1 and n not in [seen[wider] for wider in able[able.index(s) + 1:]]}


def built(path: Path, msg: dict, home: Path | None = None, stopped: Callable[[], bool] = lambda: False) -> dict:
    """`kinds`: each with why it doesn't fit, or nothing. `kind`: the one asked for, else the first that fits. `steps`: the choices for its time, none where
    they would change nothing. `per`: the step that is drawn. `rows`: how many of the file's `where` leaves. And the numbers, as for a chart of an answer."""
    table, at = data.table(path, home, stopped), msg.get("at") if isinstance(msg.get("at"), dict) else {}
    y, x, group = (at.get(p) or None for p in PLACES)
    for p, name in (("y", y), ("x", x), ("group", group)):
        if name is not None and (not isinstance(name, str) or name not in table.columns):
            raise duck.DataError(f"There is no column {name} any more.")
        if name and (no := _no(p, name, table.columns)):
            raise duck.DataError(f"{name}: {no}.")
    if not (y or x or group):
        raise duck.DataError("No column has been chosen yet.")
    where, ask = msg.get("where") or [], lambda sql: duck.query(sql, table.files, stopped=stopped)
    if wrong := spec._where(where, table.columns):
        raise duck.DataError(wrong)
    timed = bool(x) and table.columns[x].kind == "time"
    steps = _steps(y, x, where, table, ask) if timed else {}
    groups = table.columns[group].different if group and x else 1
    fine = [s for s, n in steps.items() if n * groups <= GROUPS or n > GROUPS and not y]  # more bars than that are drawn as lines, and with a y that is what "line" does
    kinds, described = {}, {}
    for kind, needs in NEEDS.items():
        d = _described(kind, y, x, group, table.columns)
        if timed and not y and kind in ("line", "control"):
            needs = "needs a number on y"
        elif y and group and kind == "trend":
            needs = "needs a date on x, or nothing"
        elif kind == "bar" and x and table.columns[x].kind == "number":
            needs = f"{table.columns[x].different:,} values, at most {MANY} fit"
        wrong = needs if d is None or spec.problem(d, table.columns) else spec.problem(d | {"where": where}, table.columns, table.tall)  # of a tall table its whole sentence
        if not wrong and kind == "bar" and x and (not fine if timed and steps else not timed and groups > 1 and table.columns[x].different * groups > GROUPS):
            wrong = f"more than {GROUPS} bars"
        kinds[kind], described[kind] = wrong, d
    kind = msg.get("kind") if kinds.get(msg.get("kind")) == "" else next((k for k, wrong in kinds.items() if not wrong), None)
    said = {"kind": kind, "kinds": kinds, "steps": [], "per": None, "of": table.rows, "rows": ask(f"SELECT count(*) n FROM {table.rows_sql} WHERE {spec.rows(where, table.columns)}")[0][0]["n"] if where else table.rows}
    if kind is None:
        return said
    d, per = described[kind] | ({"where": where} if where else {}), None
    if timed and kind in ("trend", "line", "bar", "control"):
        said["steps"] = able = fine if kind == "bar" else list(steps)
        usual = chartpage._per(table.columns[x]) or table.columns[x].per
        per = said["per"] = msg.get("per") if msg.get("per") in able else next((s for s in able if usual in STEPS and STEPS.index(s) >= STEPS.index(usual)), able[-1] if able else usual if usual in STEPS else None)
        if len(able) < 2:
            said["steps"] = []
        if per and kind != "trend":  # the test between groups finds its own step: by month it has too few points and sees no difference
            d["per"] = per
    try:
        return said | chartpage.numbers(path, d, home, stopped, (per if timed else "") if kind == "trend" else None)
    except duck.DataError as e:  # the kinds and steps still hold, such as with too few points for control limits
        return said | {"why": str(e)}
