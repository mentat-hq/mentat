"""The charts of an answer on mentat's page. The answer keeps only what each one shows: the file, the chart's description and how the file
was. The numbers are computed when the person opens one, so neither the chat's file nor a message to the page grows with them."""
from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from . import facts
from .erg import chart, control, data, duck, plot, spec

DRAWS = {"compare", "line", "control"}  # the kinds that the page can paint (ui/src/chart)
WHOLE = 256_000_000  # bytes of a file that is compared by what is in it: a copy, or git, gives the same data a new time
PER = ((3, "hour"), (62, "day"), (800, "week"))  # the first whose days hold the file's, so that a line has some 10 to 100 points
SECONDS = {"hour": 3600, "day": 86400, "week": 7 * 86400, "month": 30.4 * 86400, "quarter": 91.3 * 86400}
ONE = threading.Lock()  # one at a time: each may take gigabytes


def stamp(p: Path) -> list:
    try:
        now = p.stat()
        return [now.st_size, now.st_mtime_ns]
    except OSError:
        return []


def mark(p: Path, read: list | None = None) -> list:
    """What tells later whether the file is still the same. `read`: its stamp when it was read; a file written since then counts as another one."""
    if read and stamp(p) != read:
        return [*read, ""]
    try:
        was = p.stat()
        said = ""
        if was.st_size <= WHOLE:
            with p.open("rb") as f:
                said = hashlib.file_digest(f, "blake2b").hexdigest()[:32]
        return [was.st_size, was.st_mtime_ns, said]
    except OSError:
        return []


def _changed(p: Path, was: object) -> bool:
    if not isinstance(was, list) or len(was) != 3:
        return False
    now = p.stat()
    if [now.st_size, now.st_mtime_ns] == was[:2]:
        return False
    return now.st_size != was[0] or not was[2] or mark(p)[2:] != was[2:]


def keep(entry: dict, drawn: dict | None) -> None:
    """The action log's line of an answer also says which chart it is (workspace.py, `drawn`)."""
    if entry.get("kind") == "chart" and drawn:
        entry["drawn"] = drawn


def shown(actions: list[dict]) -> list[dict]:
    """The charts behind the lines of an answer."""
    drawn = {a["lines"]: a["drawn"] for a in actions if a.get("kind") == "chart" and a.get("lines") and a.get("drawn")}
    return [{**drawn[lines], "head": lines.split("\n")[0]} for lines in facts.answers(actions)[0] if lines in drawn]


def message(ui, agent, conductor, msg: dict) -> None:
    """The page's chart_open {id, path, what, was}. Runs beside a task, so that a chart opens while mentat works."""
    said: dict = {}
    try:
        p = _file(agent, conductor, str(msg.get("path") or ""))
        with ONE:
            said = numbers(p, msg.get("what"), agent.ws._data_copies()) | {"changed": _changed(p, msg.get("was"))}
    except (duck.DataError, PermissionError) as e:
        said["why"] = str(e)
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said["why"] = f"This chart couldn't be drawn ({type(e).__name__})."
    ui.emit({"type": "chart_shown", "id": msg.get("id"), **said})


def _file(agent, conductor, name: str) -> Path:
    """The file, if mentat may read it without a question: in the worktree if it has one, else in the project."""
    tree = getattr(conductor, "worktree", None)
    for root in ([tree.root] if tree is not None else []) + [agent.ws.root]:
        p = (root / Path(name).expanduser()).resolve()
        if p.is_file():
            try:
                agent.access.check(p, SimpleNamespace(approve_access=lambda *_: ""))
            except PermissionError:
                raise PermissionError(f"mentat may not read {p.name} on its own. Ask about it in the chat again.") from None
            return p
    raise duck.DataError(f"{Path(name).name} isn't there any more.")


def numbers(path: Path, what: object, home: Path | None = None, stopped: Callable[[], bool] = lambda: False) -> dict:
    """What the page paints: the answer's sentence and its plots as plot.py makes them. A comparison also gets its course over time, on the same axis."""
    if not isinstance(what, dict) or what.get("chart") not in DRAWS:
        raise duck.DataError("mentat's page can't draw this kind of chart yet.")
    table = data.table(path, home, stopped)
    found = chart.answer(table, what, home, stopped, picture=True)
    if not found.plot or found.plot.get("failed"):
        raise duck.DataError(found.head if what["chart"] == "control" and not found.plot else "This chart couldn't be drawn.")
    if what["chart"] == "control":
        about = next((line for line in found.more if line.startswith(("Each point is ", "A subgroup is "))), f"The points follow {what['x']}.")
        return {"title": found.head, "about": about.split(" of them. ")[0] + " of them." if " of them. " in about else about,
                "control": _named(what, table, _third(what, table, found, stopped), stopped)}
    said: dict = {"title": found.head, "about": found.said[0].split(". ")[0].rstrip(".") + "." if found.said else ""}
    if what["chart"] == "line":
        values = [v for one in found.plot["lines"] for _, v in one["points"]]
        return said | {"line": _over(found.plot, plot.ticks(min(values), max(values)), what.get("per") or table.columns[what["x"]].per)}
    ends = {r["g"]: (r["least"], r["most"]) for r in found.rows}
    said["compare"] = found.plot | {"boxes": [b | {"ends": ends[b["name"]]} for b in found.plot["boxes"]]}  # the whiskers stop before the readings far out
    if course := _course(what, table, found.plot, home, stopped):
        said["line"] = course
    return said


def _third(what: dict, table: data.Table, found: chart.Answer, stopped: Callable[[], bool]) -> dict:
    """The control charts. Of subgroups the terminal has room for two groups, the page shows one at a time and takes a third."""
    made, outside = found.plot, lambda r: r["out"] + r.get("out_within", 0)
    left = [r for r in found.rows if r["low"] is not None and r["g"] not in {p["name"] for p in made["panels"]}]
    if not left or len(made["panels"]) >= plot.PANELS:
        return made
    most = min(left, key=lambda r: (-outside(r), r["g"]))
    try:
        more = plot.KINDS["control"](what, table, SimpleNamespace(rows=[r for r in found.rows if r["g"] == most["g"]]), lambda sql: duck.query(sql, table.files, stopped=stopped))
    except Exception:  # noqa: BLE001  (then with two)
        return made
    if [p["name"] for p in more["panels"]] != [most["g"]]:
        return made
    return made | {"panels": made["panels"] + more["panels"], "left_out": made["left_out"] - 1, "left_outside": made["left_outside"] - (outside(most) > 0)}


def _named(what: dict, table: data.Table, made: dict, stopped: Callable[[], bool]) -> dict:
    """Also where each drawn point stands, by its number: its day or batch, which the page says under the pointer."""
    names = ", ".join(duck.text(p["name"]) for p in made["panels"])
    try:
        rows = duck.query(f"SELECT g, CAST(x AS VARCHAR) place FROM {control.points_of(what, table)} WHERE g IN ({names}) ORDER BY g, x", table.files, stopped=stopped)[0]
    except duck.DataError:
        rows = []
    panels = []
    for p in made["panels"]:
        its, drawn = [r["place"] for r in rows if r["g"] == p["name"]], sorted({one[0] for plane in p["planes"] for one in plane["points"]})
        panels.append(p | {"at": {i: its[i].removesuffix(" 00:00:00") for i in drawn} if len(its) == p["n"] else {}})
    return made | {"panels": panels}


def _course(what: dict, table: data.Table, boxes: dict, home: Path | None, stopped: Callable[[], bool]) -> dict | None:
    """The groups' means over time, None if the file has no time, or several and the description names none."""
    times = [n for n, c in table.columns.items() if c.kind == "time"]
    x = what.get("x") if what.get("x") in times else times[0] if len(times) == 1 else None
    if x is None:
        return None
    d = {"chart": "line", "x": x, "y": what["y"], "group": what["group"], "where": what.get("where") or []}
    if per := _per(table.columns[x]):
        d["per"] = per
    try:
        line = chart.answer(table, d, home, stopped, picture=True).plot
    except duck.DataError:
        return None
    try:
        drawn = {one["name"] for one in (line or {}).get("lines", [])}
        if odd := [b["name"] for b in boxes["boxes"] if b["apart"] and b["name"] not in drawn]:  # it draws the groups with the most points, and the odd one often has few
            few = [*odd, *(one["name"] for one in (line or {}).get("lines", []))][:plot.SERIES]
            values = [float(g) if table.columns[what["group"]].kind == "number" else g for g in few]
            again = chart.answer(table, d | {"where": [*d["where"], [what["group"], "in", values]]}, home, stopped, picture=True).plot
            if again and again.get("lines"):
                line = again | {"where": boxes["where"], "left_out": len(drawn) + (line or {}).get("left_out", 0) - len(again["lines"])}
    except duck.DataError:
        pass  # then without the odd one's
    if not line or not line.get("lines"):
        return None
    return _over(line, boxes["marks"], per or table.columns[x].per)


def _over(line: dict, marks: list[float], per: str) -> dict:
    """The line on an axis with these marks. `per` and `long`: what each point is the mean of, and its seconds, since the page draws the point in its middle."""
    return line | {"marks": marks, "per": per if per in SECONDS else "", "long": SECONDS.get(per, 0),
                   "beyond": sum(not marks[0] <= v <= marks[-1] for one in line["lines"] for _, v in one["points"])}


def _per(c) -> str:
    try:
        days = (datetime.fromisoformat(c.high) - datetime.fromisoformat(c.low)).days
    except (TypeError, ValueError):
        return ""
    per = next((name for most, name in PER if days < most), "month")
    return "" if c.per and spec.WORDS["per"].index(per) <= (*spec.WORDS["per"], "quarter").index(c.per) else per
