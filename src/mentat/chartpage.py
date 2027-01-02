"""The charts of an answer on mentat's page. The answer keeps only what each one shows: the file, the chart's description and how the file
was. The numbers are computed when the person opens one, so neither the chat's file nor a message to the page grows with them."""
from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

from . import facts
from .erg import chart, columns, control, data, dots, duck, fit, plot, spec, stats

DRAWS = {"compare", "line", "control", "histogram", "bar", "scatter", "heatmap"}  # the kinds that the page can paint (ui/src/chart)
WHOLE = 256_000_000  # bytes of a file that is compared by what is in it: a copy, or git, gives the same data a new time
SECONDS = {"hour": 3600, "day": 86400, "week": 7 * 86400, "month": 30.4 * 86400, "quarter": 91.3 * 86400}
BUILDS = {"chart", "y", "x", "group", "where", "per", "split", "by", "sort", "fit"}  # all that the Chart Builder can say of a chart. It would lose the rest, such as phases
COLORS = 4  # groups with a color of their own in a scatter plot (ui/src/chart/plain.ts)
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
    """The page's chart_open {id, path, what, was, step, made}. Runs beside a task, so that a chart opens while mentat works."""
    from . import chartbuild, chartfilter, longtable
    said: dict = {}
    try:
        p = _file(agent, conductor, str(msg.get("path") or ""))
        with ONE:
            what, step = msg.get("what"), msg.get("step")
            made = chartfilter.numbers if msg.get("made") is True else numbers  # by hand, in the builder
            said = made(p, what, agent.ws._data_copies(), per=step if isinstance(step, str) else None) | {"changed": _changed(p, msg.get("was"))}
        if not set(what) - BUILDS:
            table = data.table(p, agent.ws._data_copies())
            one, d, name = longtable.taken(table, what)
            said |= {"builder": True} | longtable.says(table, what, name) if longtable.opens(table, what, name) and chartbuild.holds(one, d) else {}
    except (duck.DataError, PermissionError) as e:
        said["why"] = str(e)
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said["why"] = f"This chart couldn't be drawn ({type(e).__name__})."
    ui.emit({"type": "chart_shown", "id": msg.get("id"), **said})


def _file(agent, conductor, name: str, folders: bool = False) -> Path:
    """The file, if mentat may read it without a question: in the worktree if it has one, else in the project."""
    tree = getattr(conductor, "worktree", None)
    for root in ([tree.root] if tree is not None else []) + [agent.ws.root]:
        p = (root / Path(name).expanduser()).resolve()
        if p.is_file() or folders and p.is_dir():
            try:
                agent.access.check(p, SimpleNamespace(approve_access=lambda *_: ""))
            except PermissionError:
                raise PermissionError(f"mentat may not read {p.name} on its own. Ask about it in the chat again.") from None
            return p
    raise duck.DataError(f"{Path(name).name} isn't there any more.")


def numbers(path: Path, what: object, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, per: str | None = None,
            held: dict | None = None, says: Callable[[chart.Answer], None] = lambda found: None, table: data.Table | None = None) -> dict:
    """What the page paints: the answer's sentence and its plots as plot.py makes them. A comparison also gets its course over time, on the same axis.
    `per`: the step of that course if it isn't the test's, "reading" for a point each, "" for no course.
    `table`: of a long one the rows of one parameter (longtable.py).
    `held`, `says`: under a filter by hand the axes that stay, and what the answer may say (chartfilter.py)."""
    if not isinstance(what, dict) or what.get("chart") not in DRAWS:
        raise duck.DataError("mentat's page can't draw this kind of chart yet.")
    table = table or data.table(path, home, stopped)
    found = chart.answer(table, what, home, stopped, picture=True, held=held)
    says(found)
    if not found.plot or found.plot.get("failed"):
        raise duck.DataError(found.head if not found.plot else "This chart couldn't be drawn.")
    if what["chart"] == "control":
        about = next((line for line in found.more if line.startswith(("Each point is ", "A subgroup is "))), f"The points follow {what['x']}.")
        return {"title": found.head, "inside": _inside(path, what, found), "about": about.split(" of them. ")[0] + " of them." if " of them. " in about else about,
                "control": _named(what, table, found, _third(what, table, found, stopped), stopped)}
    if what["chart"] == "heatmap":
        return {"title": found.plot["title"], "about": found.said[0], "inside": _inside(path, what, found), "heat": found.plot}
    said: dict = {"title": found.head, "inside": _inside(path, what, found), "about": found.said[0].split(". ")[0].rstrip(".") + "." if found.said else ""}
    if what["chart"] == "histogram":
        groups = [g | {"share": [round(100 * n / g["n"], 3) if g["n"] else 0 for n in g["counts"]]} for g in found.plot["groups"]]  # in %
        return said | {"histogram": found.plot | {"whole": table.columns[what["y"]].whole, "groups": groups}}
    if what["chart"] == "scatter":
        across = found.plot["across"] if found.plot["along"] == "number" else found.plot["ends"]
        single = dots.of(what, table, across, found.plot["marks"], found.plot["names"], lambda sql: duck.query(sql, table.files, stopped=stopped), most=(held or {}).get("dots", dots.MOST))
        its = _lines(what, found, across, (held or {}).get("apart"))
        return (_fitted(said, found, its["fit"]) if its else said) | {"scatter": {k: v for k, v in found.plot.items() if k != "squares"} | {"across": across, "dots": single} | its}
    if "bars" in found.plot:
        return said | {"bars": found.plot}
    if "lines" in found.plot:  # also bars, if there are many along a time or a number
        values = [v for one in found.plot["lines"] for _, v in one["points"]]
        marks = (held or {}).get("marks") or plot.ticks(min(values), max(values))  # a mean of fewer readings can lie beyond those of all
        return said | {"line": _over(found.plot, marks if marks[0] <= min(values) and max(values) <= marks[-1] else plot.ticks(min(*values, marks[0]), max(*values, marks[-1])), what.get("per") or table.columns[what["x"]].per)}
    ends = {r["g"]: (r["least"], r["most"]) for r in found.rows}
    said["compare"] = found.plot | {"boxes": [b | {"ends": ends[b["name"]]} for b in found.plot["boxes"]]}  # the whiskers stop before the readings far out
    if per != "" and (course := _course(what, table, found.plot, home, stopped, per or what.get("per"), held)):
        said["line"] = course | _single(what, table, found.plot, course, stopped, (held or {}).get("dots", dots.MOST))
    return said


def _lines(what: dict, found: chart.Answer, across: list[float], apart: bool | None) -> dict:
    """The lines of a scatter plot of two numbers, which fit they are, and why there is no switch to the other one. `apart`: as all charts side by side have it."""
    tested = any("p" in r for r in found.rows)
    if found.plot["along"] == "time" or not tested and any("slope" in r for r in found.rows):  # weeks as numbers are a time as well
        return {}
    kind, names = "orthogonal" if found.what == "orthogonal" else "least squares", found.plot["names"][:COLORS] if found.plot["group"] else []
    made = fit.lines(found.rows, names, across, found.plot["marks"], kind) if tested else []
    no = ("Not under a filter on y" if any(w[0] == what["y"] for w in what.get("where") or []) else "No clear relation to fit" if not any(map(fit.clear, found.rows))
          else "Needs both on one scale" if (fit.apart(found.rows) if apart is None else apart) else "Not under a filter on x" if fit.cut(what) else "")
    return {"fit": {"kind": kind, "name": fit.NAMES[kind] if made else "orthogonal: no clear direction" if kind == "orthogonal" and not no else "", "lines": made, "no": no,
                    "equal": kind == "orthogonal" and any(one["ends"][1][1] > one["ends"][0][1] for one in made)}}


def _fitted(said: dict, found: chart.Answer, its: dict) -> dict:
    """The line over the plot names the fit. Of least squares alone it says r\u00b2, which is that fit's own number."""
    inside, name = dict(said["inside"]), its["name"]
    if its["kind"] == "orthogonal":
        inside |= {"why": "An orthogonal line takes the errors of both columns as equal."} if name else {}
        said = said | {"about": " ".join([*found.said, *["Dashed: equal."] * its["equal"]]) if its["lines"] else said["about"] if not found.said else ""}
    if found.plot["group"]:
        inside["test"] = name
    elif its["kind"] == "orthogonal" and name:
        inside |= {"key": name, "sure": False}
    elif inside["key"]:  # none where no link is judged
        r = next(r["r"] for r in found.rows if "r" in r)
        inside["key"] = f"{name + ' \u00b7 ' if name else ''}r\u00b2 = {r * r:.2f}, {inside['key'].split(', ', 1)[1]}"
    return said | {"inside": inside}


def _inside(path: Path, what: dict, found: chart.Answer) -> dict:
    """What the line inside the chart says (ui/src/chart/note.ts), for a photo of the chart alone. `of` counts what the test used."""
    kind, rows, test = what["chart"], found.rows, found.test
    said = {"file": path.name, "key": "", "sure": False, "why": "", "test": "", "of": "", "filters": [f"only {spec.told([one])}" for one in what.get("where") or []], "pair": [], "r": {}}
    star = lambda p: "*" * (p < stats.LIMIT)
    if kind == "control":
        given = [r["typed"] and (not what.get("within") or "within" in r["typed"]) for r in rows]
        return said | {"test": "typed limits" if all(given) else "some limits typed" if any(r["typed"] for r in rows) else "limits at 3 sigma"}
    n, points = sum(r["n"] for r in rows), ""
    if kind == "compare" and test:
        part, used = re.search(r"([\d,]+) compared", found.count), [r for r in rows if r["g"] in test.means]  # of those with a day or batch that all groups have
        n = int(part[1].replace(",", "")) if part else sum(r["n"] for r in used)
        points = f", {sum(r['k'] for r in used):,} points" if test.of == "points" else ""
        held = any("wild ones held in" in name for name in found.table[0])
        # over all the boxes that the p is about: the one pair that is clear has a p of its own
        said |= {"key": chart.chance(test.p) + star(test.p), "sure": test.p < stats.LIMIT, "why": " ".join(found.said[:1 + held]), "test": test.test + ", wild ones held in" * held + f", p \u00d7 {test.picks:,}" * (test.picks > 1), "pair": list(test.means)}
    elif kind == "scatter":
        known = [r for r in rows if "slope" in r]  # the others are too few for a line
        r_of = lambda r: f"r = {r['r'] + 0:.2f}".replace("-0.00", "0.00")
        p = [r["p"] for r in known if "p" in r]  # none along a time
        said |= {"sure": any(one < stats.LIMIT for one in p), "why": found.more[0] if p else ""}
        if what.get("group"):
            said["r"] = {r["g"]: r_of(r) + star(r.get("p", 1)) for r in known}
        elif known:
            said["key"] = r_of(known[0]) + (f", {chart.chance(p[0])}{star(p[0])}" if p else "")
    elif kind == "histogram" and not what.get("group"):
        said["key"] = f"median {chart.num(rows[0]['q'][3])}"
    elif kind == "heatmap":
        said["test"] = colored(found.plot["key"])
    elif kind in ("bar", "line"):
        said["test"] = f"{found.what} per {what['per']}" if what.get("per") else found.what if found.what != "rows" else ""
    return said | {"of": f"{n:,} {'row' if found.what == 'rows' else 'reading'}{'s' * (n != 1)}{points}"}


def colored(key: dict) -> str:
    """What the colors of a heatmap mean, for a photo of it alone."""
    return f"blue {key['low']}, orange {key['high']}" if key["two"] else f"pale {key['low']}, blue {key['high']}"


def _single(what: dict, table: data.Table, boxes: dict, course: dict, stopped: Callable[[], bool], most: int) -> dict:
    """The readings behind the trend, for its switch. Their groups are numbered as the boxes are."""
    d = {"x": course["x"], "y": what["y"], "group": what["group"], "where": what.get("where") or []}
    ends = [course["ends"][0], course["ends"][1] + 1.05 * course["long"]]  # a month can be longer than `long` says
    try:
        return {"dots": dots.of(d, table, ends, boxes["marks"], [b["name"] for b in boxes["boxes"]], lambda sql: duck.query(sql, table.files, stopped=stopped), only=True, most=most)}
    except duck.DataError:
        return {}  # then without the switch


def _third(what: dict, table: data.Table, found: chart.Answer, stopped: Callable[[], bool]) -> dict:
    """The control charts. Of subgroups the terminal has room for two groups, the page shows one at a time and takes a third."""
    made, groups = found.plot, {}
    for r in found.rows:  # one for each phase
        groups.setdefault(r["group"], []).append(r)
    outside = lambda g: sum(r["out"] + r.get("out_within", 0) for r in groups[g])
    left = [g for g, some in groups.items() if any(r["low"] is not None for r in some) and g not in {p["name"] for p in made["panels"]}]
    if not left or len(made["panels"]) >= plot.PANELS:
        return made
    most = min(left, key=lambda g: (-outside(g), g))
    try:
        more = plot.KINDS["control"](what, table, SimpleNamespace(rows=groups[most]), lambda sql: duck.query(sql, table.files, stopped=stopped))
    except Exception:  # noqa: BLE001  (then with two)
        return made
    if [p["name"] for p in more["panels"]] != [most]:
        return made
    return made | {"panels": made["panels"] + more["panels"], "left_out": made["left_out"] - 1, "left_outside": made["left_outside"] - (outside(most) > 0)}


def _named(what: dict, table: data.Table, found: chart.Answer, made: dict, stopped: Callable[[], bool]) -> dict:
    """Also where each drawn point stands, by its number: its day or batch, which the page says under the pointer. And what is written over a phase."""
    drawn = {p["name"] for p in made["panels"]}
    parts = [r["g"] for r in found.rows if r["group"] in drawn]
    try:
        rows = duck.query(f"SELECT g, CAST(x AS VARCHAR) place FROM {control.points_of(what, table)} WHERE g IN ({', '.join(map(duck.text, parts))}) ORDER BY g, x", table.files, stopped=stopped)[0]
    except duck.DataError:
        rows = []
    places: dict[str, list[str]] = {}
    for r in rows:
        places.setdefault(r["g"], []).append(r["place"])
    panels = []
    for p in made["panels"]:
        its = [place for r in found.rows if r["group"] == p["name"] for place in places.get(r["g"], [])]
        some = sorted({one[0] for plane in p["planes"] for one in plane["points"]})
        phases = [{"at": ph["at"], "says": chart.call(what["phase"], ph["name"]), "limits": " to ".join(map(chart.num, ph["limits"])).replace("-", "\u2212") if ph["limits"] else ""} for ph in p.get("phases", [])]
        panels.append(p | {"at": {i: its[i].removesuffix(" 00:00:00") for i in some} if len(its) == p["n"] else {}} | ({"phases": phases} if phases else {}))
    return made | {"panels": panels}


def along(what: dict, table: data.Table) -> str | None:
    """The date of a comparison's course: the description's, or else the file's only one."""
    times = [n for n, c in table.columns.items() if c.kind == "time"]
    return what["x"] if what.get("x") in times else times[0] if len(times) == 1 else None


def _course(what: dict, table: data.Table, boxes: dict, home: Path | None, stopped: Callable[[], bool], per: str | None = None, held: dict | None = None) -> dict | None:
    """The groups' means over time, None if the file has no time, or several and the description names none."""
    x = along(what, table)
    if x is None:
        return None
    d = {"chart": "line", "x": x, "y": what["y"], "group": what["group"], "where": what.get("where") or []}
    if (per := per or spec.step(table.columns[x])) and per != "reading":
        d["per"] = per
    try:
        line = chart.answer(table, d, home, stopped, picture=True, held=held).plot
    except duck.DataError:
        return None
    try:
        drawn = {one["name"] for one in (line or {}).get("lines", [])}
        number = table.columns[what["group"]].kind == "number"
        if odd := [b["name"] for b in boxes["boxes"] if b["apart"] and b["name"] not in drawn and not (number and b["name"] == "(empty)")]:  # it draws the groups with the most points, and the odd one often has few
            few = [*odd, *(one["name"] for one in (line or {}).get("lines", []))][:plot.SERIES]
            values = [columns.exact(g) for g in few if g != "(empty)"] if number else few
            again = chart.answer(table, d | {"where": [*d["where"], [what["group"], "in", values]]}, home, stopped, picture=True, held=held).plot
            if again and again.get("lines"):
                line = again | {"where": boxes["where"], "left_out": len(drawn) + (line or {}).get("left_out", 0) - len(again["lines"])}
    except duck.DataError:
        pass  # then without the odd one's
    if not line or not line.get("lines"):
        return None
    return _over(line, boxes["marks"], (per if per != "reading" else "") or table.columns[x].per)


def _over(line: dict, marks: list[float], per: str) -> dict:
    """The line on an axis with these marks. `per` and `long`: what each point is the mean of, and its seconds, since the page draws the point in its middle."""
    return line | {"marks": marks, "per": per if per in SECONDS else "", "long": SECONDS.get(per, 0),
                   "beyond": sum(not marks[0] <= v <= marks[-1] for one in line["lines"] for _, v in one["points"])}
