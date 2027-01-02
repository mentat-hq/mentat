"""Runs a mentat file: its inputs, its tables and then its charts. Only what changed since the last time is worked out again.

Each table lies as a Parquet copy beside those of the data files (data.once), under a name made of its hash, those of the tables it is made from and
the state of its source. So a changed step works out its own table and the ones after it, an undo finds the older copy, and one table that fails
leaves the others standing. A new kind of source is one more function in SOURCES."""
from __future__ import annotations

import calendar
import contextlib
import datetime
import json
import re
import unicodedata
import zoneinfo
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from . import chart, columns, data, duck, fetched, pick, script, spec
from .analysis import DATE, Bad, _digest, _is_day, needs, shape, table_hashes
from .formula import MARK, near
from .inputs import LISTED, listed
from .readonly import pieces
from .steps import STOP, ZONED, Steps, clock, view

FORMAT = 1  # of the kept tables: a higher one works all of them out again, as after a change to steps.py, formula.py or spec.rows
VERSIONS = 8  # of a table that stay, so that undoing a few changes costs nothing
DRAWN = 500  # charts that a Run remembers
_STOPPED = re.compile(rf"{STOP} ([a-z0-9_]+) ([0-9]+)(?: ([a-z]+))?")
_OFFSET = re.compile(r"UTC(?:([-+])(\d\d):(\d\d))?")
_SAY = {"number": "a number", "time": "a time", "category": "a text", "text": "a text"}


@dataclass
class Result:
    """What came out. A table or chart is either in `tables` or `charts`, or in `wrong` with the reason."""
    values: dict[str, object]  # each input as it was used, None for one that means all
    tables: dict[str, data.Table] = field(default_factory=dict)
    charts: dict[str, chart.Answer] = field(default_factory=dict)
    titles: dict[str, str] = field(default_factory=dict)
    under: dict[str, str] = field(default_factory=dict)  # mentat's own line under each chart: source, inputs, rows, steps
    said: dict[str, list[str]] = field(default_factory=dict)  # for each table what its source and steps did to the rows
    wrong: dict[str, str] = field(default_factory=dict)  # by path, tables/wafers or charts/yield
    made: list[str] = field(default_factory=list)  # tables that were worked out now
    drawn: list[str] = field(default_factory=list)  # and charts
    scripts: dict[str, str] = field(default_factory=dict)  # the SHA-256 of each script that made a table
    what: dict[str, dict] = field(default_factory=dict)  # each chart's description with the inputs filled in
    empty: dict[str, list[str]] = field(default_factory=dict)  # of each list, the values that no row has. An input that isn't in it is one that this can't be said of


# ---- inputs ----
def filled_in(f: dict, given: Mapping[str, object] | None = None, today: datetime.date | None = None) -> dict[str, object]:
    """What each input is in this run: what the person gave, else its start. None means all."""
    given, asked = dict(given or {}), {i["name"]: i for i in f.get("inputs", [])}
    if odd := next((n for n in given if n not in asked), None):
        raise Bad("inputs", f"there is no input {odd}.{near(odd, asked)}")
    day = today or this_day(f)
    return {n: _value(i, given.get(n, i["start"]), day) for n, i in asked.items()}


def this_day(f: dict) -> datetime.date:
    """Today, where the file's clocks are."""
    return datetime.datetime.now(zoneinfo.ZoneInfo(f["zone"]) if "zone" in f else None).date()


def _value(i: dict, v: object, today: datetime.date) -> object:
    at, kind = f"inputs/{i['name']}", i["type"]
    if "empty" in i and (v is None or v == i["empty"]):
        return None
    if kind == "date":
        v = v.isoformat() if type(v) is datetime.date else v
        if not isinstance(v, str) or not DATE.fullmatch(v) or v[0].isdigit() and not _is_day(v):
            raise Bad(at, f"{i['ask']}: a day belongs here, such as 2026-01-31 or today-30d.")
        return v if v[0].isdigit() else _ago(v, today, at)
    if kind == "number":
        if type(v) not in (int, float) or not abs(v) <= 1e60:
            raise Bad(at, f"{i['ask']}: a number belongs here.")
        return int(v) if v == int(v) and abs(v) < 2**53 else v
    if kind == "choice":
        if not any(v == c and type(v) is not bool and isinstance(v, str) == isinstance(c, str) for c in i["choices"]):
            raise Bad(at, f"{i['ask']}: {json.dumps(v, ensure_ascii=False, default=str)[:60]} is none of its choices.")
        return v
    if kind == "list":
        found = listed(v) if isinstance(v, str) else v if isinstance(v, list) else [None]
        if any(not isinstance(one, str) or len(one) > 300 or "\0" in one for one in found) or len(found) > LISTED:
            raise Bad(at, f"{i['ask']}: texts with commas between them belong here, at most {LISTED:,} and each at most 300 characters.")
        if not found:
            raise Bad(at, f"{i['ask']}: give at least one, or several with commas between them.")
        return found
    if not isinstance(v, str) or len(v) > 300 or "\0" in v:
        raise Bad(at, f"{i['ask']}: a text of at most 300 characters belongs here.")
    return v


def brief(values: list[str]) -> str:
    """A list for a title or the line under a chart."""
    return ", ".join(values) if len(values) <= 20 else f"{', '.join(values[:3])} and {len(values) - 3:,} more"


def _without_rows(f: dict, name: str, out: Result, stopped: Callable[[], bool]) -> list[str] | None:
    """The values of a list that no row has, in any table whose query picks rows by it. None where that can't be told: a wrong "no rows" is worse than none."""
    left, uses = list(out.values[name]), [n for n, t in f["tables"].items() if f"{{{name}}}" in json.dumps(t, ensure_ascii=False)]
    for n in uses:
        if n not in out.tables or not (column := _picked(f["tables"][n], name)):
            return None
        plain = "lower(ltrim(trim(CAST({} AS VARCHAR)), '0'))".format  # a server may take l0102 and 102 for L0102 and 0102
        file, has = out.tables[n].files[0], duck.name(column)
        both = f"WITH l AS ({duck.listing(out.values[name])}), h AS (SELECT DISTINCT {has} AS v FROM read_parquet({duck.file(file)}) WHERE {has} IS NOT NULL) SELECT v FROM {{}} WHERE {plain('v')} NOT IN (SELECT {plain('v')} FROM {{}}){{}};"
        try:
            others, none = duck.query(both.format("h", "l", " LIMIT 1") + both.format("l", "h", ""), [file], stopped=stopped)
        except duck.DataError:
            return None
        if others:
            return None  # the column holds something else than what the list was compared with, or the server compares in another way
        none = {row["v"] for row in none}
        left = [v for v in left if v in none]
    return left if uses else None


def _picked(t: dict, name: str) -> str:
    """The column of a table that its query compares with a list. "" if the list is used in another way, or rows can be missing for another reason."""
    if "sql" not in t["from"] or any(s["step"] != "add" for s in t.get("steps", [])):
        return ""
    sql, found = MARK.sub(r"@\1", "\n".join(t["from"]["sql"])), set()
    parts = list(pieces(sql))
    words = [w for *_, w in parts]
    if {"group", "top", "limit", "offset", "fetch", "having", "qualify", "sample", "tablesample", "row_number"} & {*words}:
        return ""
    for i in (i for i, w in enumerate(words) if w == f"@{name}"):
        before = words[:i - 3]  # of lot IN (, which analysis.py made sure of
        if before[-1:] == ["."]:
            before = before[:-2]  # the w of w.lot
        if before[-1:] not in (["where"], ["and"], ["or"], ["on"], ["("]):
            return ""
        found.add(sql[parts[i - 3][0]:parts[i - 3][1]].strip('[]"').casefold())
    columns = [c for c, e in t.get("expect", {}).items() if e["kind"] == "category" and e.get("column", c).casefold() in found]
    return columns[0] if len(found) == len(columns) == 1 else ""


def _ago(said: str, today: datetime.date, at: str) -> str:
    """today-3m is the same day three months before, or the last of a shorter month."""
    n, unit = (int(said[6:-1]), said[-1]) if said != "today" else (0, "d")
    try:
        if unit in "dw":
            return (today - datetime.timedelta(days=n * (7 if unit == "w" else 1))).isoformat()
        months = today.year * 12 + today.month - 1 - n * (12 if unit == "y" else 1)
        year, month = months // 12, months % 12 + 1
        return datetime.date(year, month, min(today.day, calendar.monthrange(year, month)[1])).isoformat()
    except (ValueError, OverflowError):
        raise Bad(at, f"{said} is before the first year.") from None


# ---- sources: what tells its state, and the function that reads it ----
Source = tuple[object, Callable[[], data.Table]]


def _file(run: Run, source: dict, plan: Steps, at: str) -> Source:
    try:
        path = run.find(source["file"])
        was = path.stat()
    except OSError:
        raise Bad(at, f"there is no file {source['file']} beside the mentat file.") from None
    return [data.FORMAT, str(path.resolve()), was.st_size, was.st_mtime_ns], lambda: _read(run, path, was.st_size)


def _read(run: Run, path: Path, size: int) -> data.Table:
    if run.most is not None and size > run.most and not data.kept_file(path, run.home):
        raise data.Wait
    return data.table(path, run.home, run.stopped, run.say)


SOURCES: dict[str, Callable[[Run, dict, Steps, str], Source]] = {"file": _file, "database": fetched.source, "script": script.source}


def _expected(at: str, t: dict, name: str, got: data.Table, zone: str, ask: Callable, picks: Iterable[pick.Pick] = ()) -> tuple[str, dict[str, str], list[str]]:
    """The source's columns under the file's names and as what the file says they are, or Bad with all that doesn't fit; which column of the source each is, and notes."""
    wrong, picked, sql, ends, clocks = [], {}, {}, {}, {}
    for c, e in t["expect"].items():
        want = e.get("column", c)
        if (source := pick.source(want, got.columns)) is None:
            wrong.append(f"there is no column {want}.{near(want, got.columns)}")
            continue
        picked[c], about = source, got.columns[source]
        try:
            sql[c] = _as(e, about, duck.name(source), got.rows, zone)
        except ValueError as no:
            note = next((f" ({n.split(': ', 1)[1]})" for n in got.notes if n.startswith(f"{source}: ")), "")
            wrong.append(f"{want} {no}{note}.")
            continue
        if e.get("zone", "offset") != "offset" and got.columns[source].empty < got.rows:  # where the clocks change, one time on them is two moments or none
            shown = f"CAST({duck.name(source)} AS TIMESTAMP)"
            clocks[c] = f"count(*) FILTER ({clock(sql[c], e['zone'])} != {shown} OR {shown} IN ({', '.join(clock(f'{sql[c]} {sign} to_hours(1)', e['zone']) for sign in '+-')})) AS {duck.name(c)}"
        if "min" in e or "max" in e:
            out = " OR ".join(f"{sql[c]} {op} {e[k]!r}" for k, op in (("min", "<"), ("max", ">")) if k in e)
            ends[c] = f"[count(*) FILTER ({out}), min({sql[c]}), max({sql[c]})] AS {duck.name(c)}"
    for part in columns.parts(ends.values()):
        for c, (n, least, most) in ask(f"SELECT {part} FROM {got.rows_sql}", got.files)[0][0].items():
            if n:
                e = t["expect"][c]
                wrong.append(f"{c} goes from {chart.num(float(least))} to {chart.num(float(most))}, and {int(n):,} of its values aren't " + " and ".join(
                    f"{say} {e[k]:g}" for k, say in (("min", "at least"), ("max", "at most")) if k in e) + ".")
    if wrong:
        raise Bad(at, f"{name} isn't what this file expects: " + " ".join(wrong[:5]) + (f" And {len(wrong) - 5} more." if len(wrong) > 5 else ""))
    back = {source: c for c, source in picked.items()}

    def cell(name: str) -> tuple[str, str]:  # as the file says, or as it is there
        c = name if name in sql else back.get(name)
        if c:
            e, x = t["expect"][c], sql[c]
        elif (source := pick.source(name, got.columns)) is None:
            raise Bad(at, f"there is no column {name}.{near(name, got.columns)}")
        else:
            about = got.columns[source]
            e = {"kind": "category" if about.kind == "text" else about.kind} | ({"zone": "offset"} if about.zone else {})
            x = _as(e, about, duck.name(source), got.rows, zone)
        return e["kind"], clock(x, zone) if "zone" in e else x
    for p in picks:
        pick.check(at, [p], {p[0]: cell(p[0])[0]})
    notes = [n for n in got.notes if ": " not in n] + [f"{back[n.split(': ')[0]]}: {n.split(': ', 1)[1]}" for n in got.notes if n.split(": ")[0] in back]
    odd = ask(f"SELECT {', '.join(clocks.values())} FROM {got.rows_sql}", got.files)[0][0] if clocks else {}
    notes += [f"{c}: {n:,} of its times fall in the hour that the clocks skip or show twice, so they can be an hour off" for c, n in odd.items() if n]
    return f"SELECT {', '.join(f'{x} AS {duck.name(c)}' for c, x in sql.items())} FROM {pick.here(list(picks), got.rows_sql, cell)}", picked, notes


def _as(e: dict, about: columns.Column, x: str, rows: int, zone: str) -> str:
    """The column x as what the file expects, or ValueError with what it is instead."""
    kind = "category" if about.kind == "text" else about.kind
    whole = about.whole and all(-2**63 <= Decimal(v or 0) < 2**63 for v in (about.low, about.high)) if kind == "number" else False
    if about.empty == rows:
        return f"CAST(NULL AS {'DOUBLE' if e['kind'] == 'number' else 'VARCHAR' if e['kind'] == 'category' else 'TIMESTAMP WITH TIME ZONE' if 'zone' in e else 'TIMESTAMP'})"
    if e["kind"] == "category" and kind == "number" and whole:  # lot 1207 is a name
        return f"CAST(CAST({x} AS BIGINT) AS VARCHAR)"
    if e["kind"] != kind:
        raise ValueError(f"is {_SAY[kind]} there and not {_SAY[e['kind']]}")
    if kind == "number":
        if e.get("unit") and about.unit and _unit(e["unit"]) != _unit(about.unit):
            raise ValueError(f"is in {about.unit} there and not in {e['unit']}")
        return f"CAST({x} AS {'BIGINT' if whole else 'DOUBLE'})"
    if kind == "category":
        return f"nullif(CAST({x} AS VARCHAR), '')"
    if "zone" not in e:
        if about.zone:
            raise ValueError(f'has times with a zone, {about.zone}. Add "zone": "offset" to it')
        return x
    if e["zone"] != "offset":
        if about.zone:
            raise ValueError(f'has its own zone there, {about.zone}, so "zone" has to be "offset"')
        return clock(f"CAST({x} AS TIMESTAMP)", e["zone"])
    if not (m := _OFFSET.fullmatch(about.zone)):
        raise ValueError("has times without an offset there. Say which zone they are in")
    minutes = (int(m[2]) * 60 + int(m[3])) * (-1 if m[1] == "-" else 1) if m[1] else 0
    return clock(f"(CAST({x} AS TIMESTAMP) - to_minutes({minutes}))", "UTC")


def _unit(said: str) -> str:
    return re.sub(r"\s", "", unicodedata.normalize("NFKC", said))  # two letters look like µ


# ---- the run ----
class Run:
    """Runs one mentat file as often as it changes. `folder` is where it lies, with its data files; `home` keeps the tables, as for data.table. `ways`: who signs in to a database.
    `find`: where a data file of this name is, if the files may be read only after a check. `most`: nobody asked for this run, so it reads only files up to so many bytes and no database, and raises
    data.Wait if that isn't enough. What earlier runs kept counts as read."""

    def __init__(self, folder: Path, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None,
                 ways: fetched.Ways | None = None, find: Callable[[str], Path] | None = None, most: int | None = None):
        self.folder, self.home, self.stopped, self.say, self.ways = Path(folder), home, stopped, say, ways or fetched.Ways()
        self.find, self.most = find or (lambda name: self.folder / name), most
        self.kept: dict[str, chart.Answer] = {}
        self.looks = False  # only for the columns of the queries: look()
        self.fetched: set[str] = set()  # queries that this run has asked already
        self.scripts: dict[str, dict[str, data.Table | str]] = {}  # what each script that ran gave, or why it gave nothing

    def go(self, f: dict, given: Mapping[str, object] | None = None, charts: Iterable[str] | None = None, picture: bool = False, today: datetime.date | None = None,
           picks: Mapping[str, list[pick.Pick]] | None = None) -> Result:
        """`given`: inputs that the person filled in. `charts`: only these, such as one page's, with the tables they need; else all. `picks`: for a table with a source, which
        of that source's rows it starts from (pick.py). Bad if nothing can run."""
        shape(f)
        self.fetched.clear()
        self.scripts.clear()
        self.hashes: dict[str, str] = {}
        self.picks = {n: [[pick.mine(f["tables"].get(n, {}).get("expect", {}), c), *p] for c, *p in of] for n, of in (picks or {}).items() if of}
        for n, of in self.picks.items():
            if "expect" not in f["tables"].get(n, {}):
                raise Bad(f"tables/{n}", "only a table that comes from a file, a database or a script can be filtered as it is read.")
            pick.check(f"tables/{n}", of, {c: e["kind"] for c, e in f["tables"][n]["expect"].items()})
        self.ready: dict[str, tuple[str, Path]] = {}  # the tables so far, with their keys, for a script
        if f.get("open"):
            raise Bad("open", f"these questions have to be answered first: {' '.join(f['open'])}")
        values = filled_in(f, given, today)
        plan, hashes, out, keys = Steps(f, values), table_hashes(f, values), Result(values), {}
        wanted = list(f["charts"] if charts is None else dict.fromkeys(charts))
        if odd := next((n for n in wanted if n not in f["charts"]), None):
            raise Bad("charts", f"there is no chart {odd}.{near(odd, f['charts'])}")
        used = set(f["tables"]) if charts is None else set().union(*(_from(f, f["charts"][n]["table"]) for n in wanted))
        for n in (n for n in plan.order if n in used):
            at = f"tables/{n}"
            if cause := next((x for x in plan.order if x in needs(f["tables"][n]) and f"tables/{x}" in out.wrong), None):
                out.wrong[at] = out.wrong[f"tables/{cause}"]
                continue
            try:
                self._table(f, n, plan, hashes, keys, out)
            except (Bad, duck.DataError) as e:
                self._go_on()
                out.wrong[at] = str(e) if isinstance(e, Bad) else str(Bad(at, str(e)))
        for n in wanted:
            at = f"charts/{n}"
            if why := out.wrong.get(f"tables/{f['charts'][n]['table']}"):
                out.wrong[at] = why
                continue
            try:
                self._chart(f, n, plan, keys, out, picture)
            except duck.DataError as e:
                self._go_on()
                out.wrong[at] = str(Bad(at, str(e)))
        out.scripts = self.hashes
        for i in f.get("inputs", []):
            if i["type"] == "list" and not self.picks and (none := _without_rows(f, i["name"], out, self.stopped)) is not None:
                out.empty[i["name"]] = none
        return out

    def look(self, f: dict, given: Mapping[str, object] | None = None) -> None:
        """Asks each database which columns its queries have, and for no row. fetched.known then tells them. Bad says why one couldn't."""
        shape(f)
        self.picks, self.looks = {}, True
        plan = Steps(f, filled_in(f, given))
        for n in (n for n in plan.order if "database" in f["tables"][n]["from"]):
            with contextlib.suppress(fetched.Looked):
                fetched.source(self, f["tables"][n]["from"], plan, f"tables/{n}")

    def _go_on(self) -> None:
        if self.stopped():
            raise duck.DataError("stopped")

    def _table(self, f: dict, n: str, plan: Steps, hashes: dict[str, str], keys: dict[str, str], out: Result) -> None:
        at, t, work, others = f"tables/{n}", f["tables"][n], plan.work[n], {x: out.tables[x] for x in sorted(needs(f["tables"][n]))}
        if work.unfit:
            raise Bad(at, work.unfit)
        kind = next((k for k in SOURCES if k in t["from"]), "")
        state, read = SOURCES[kind](self, t["from"], plan, at) if kind else (None, None)
        keys[n] = _digest([FORMAT, duck.VERSION, hashes[n], state, {x: keys[x] for x in others}, *([picks] if (picks := self.picks.get(n)) else [])])

        def make(tmp: Path, to: Path, ask: Callable) -> dict:
            out.made.append(n)
            files, before, said, when = [o.files[0] for o in others.values()], {}, [], 0
            if read:
                got = read()
                rows, picked, said = _expected(at, t, t["from"].get("writes") or t["from"][kind], got, plan.zone, ask, got.left if kind == "database" else picks or ())
                files += got.files
                when = got.read
                before = {(n, "", c): got.columns[source] for c, source in picked.items()}
            else:
                rows = f"SELECT * FROM {view(t['from']['table'])}"
            before |= {origin: o.columns[c] for x, o in others.items() for c, origin in plan.cols[x].items()}
            views = [f"CREATE TEMP VIEW {view(x)} AS SELECT * FROM read_parquet({duck.file(o.files[0])});" for x, o in others.items()]
            save = f"COPY (SELECT {', '.join(map(duck.name, plan.cols[n]))} FROM s{work.last}) TO {duck.text(to)} (FORMAT parquet, COMPRESSION zstd);"
            try:
                found = ask([*views, f"CREATE TEMP VIEW s0 AS {rows};", *work.parts, save], files, write=to)
            except duck.DataError as e:
                if not (m := _STOPPED.search(str(e))):
                    raise
                raise Bad(f"{at}/steps/{m[1]}", plan.stopped(n, m[1], int(m[2]), m[3] or "")) from None
            said += [s for rows in found for row in rows if "step" in row and (s := plan.told(n, row))]
            return _about(f, n, plan, to, before, ask) | {"said": said, "read": when}
        out.tables[n] = data.once(keys[n], f"{f['id']}/{n}", make, self.home, self.stopped, self.say, fetched.VERSIONS if any("database" in f["tables"][x]["from"] for x in _from(f, n)) else VERSIONS)
        out.said[n] = out.tables[n].said
        self.ready[n] = keys[n], out.tables[n].files[0]

    def _chart(self, f: dict, n: str, plan: Steps, keys: dict[str, str], out: Result, picture: bool) -> None:
        c = f["charts"][n]
        name, d, table = c["table"], dict(c["chart"]), out.tables[c["table"]]
        shown = {i["name"]: i["empty"] if out.values[i["name"]] is None else brief(v) if isinstance(v := out.values[i["name"]], list) else str(v) for i in f.get("inputs", [])}
        out.titles[n] = MARK.sub(lambda m: shown[m[1]], c["title"])
        out.under[n] = _under(f, n, plan, out.tables, shown, self.picks)
        if "where" in d:
            d["where"] = [[k, op, v] for k, op, of in d["where"] if (v := plan.filled(of)) is not None]
        out.what[n], limits = d, f.get("limits", {}).get(name, {})
        if not table.rows:
            raise duck.DataError(f"no row is left in {name}.")
        key = _digest([keys[name], d, limits if d.get("chart") == "why" and not d.get("y") else limits.get(d.get("y"), {}), picture])
        if key not in self.kept:
            found = chart.answer(table, d, self.home, self.stopped, self.say, picture=picture, limits=limits.get(d.get("y"), {}))
            if limit := limits.get(d.get("y"), {}):  # why without y picks its y inside answer()
                found.more.append(self._outside(table, d, limit))
            out.drawn.append(n)
            self.kept[key] = found
            while len(self.kept) > DRAWN:
                del self.kept[next(iter(self.kept))]
        out.charts[n] = self.kept[key]

    def _outside(self, table: data.Table, d: dict, limit: dict) -> str:
        """How many readings lie beyond the limits. The chart's own numbers don't show them."""
        y = duck.name(d["y"])
        beyond = " OR ".join(f"{y} {op} {limit[k]!r}" for k, op in (("low", "<"), ("high", ">")) if k in limit) or "false"
        row = duck.query(f"SELECT count(*) FILTER ({beyond}) AS n, count({y}) AS of_all FROM {table.rows_sql} WHERE {spec.rows(d.get('where'), table.columns)}", table.files, stopped=self.stopped, say=self.say)[0][0]
        said = ", ".join(f"{k} {limit[k]:g}" for k in ("low", "target", "high") if k in limit)
        return f"{'Spec limits' if d['chart'] == 'control' else 'Limits'} of {d['y']}: {said}." + (f" {row['n']:,} of {row['of_all']:,} values are outside." if "low" in limit or "high" in limit else "")


def _from(f: dict, table: str) -> set[str]:
    """This table and all that it is made from."""
    return {table}.union(*(_from(f, x) for x in needs(f["tables"][table])))


def _about(f: dict, n: str, plan: Steps, file: Path, before: dict, ask: Callable) -> dict:
    """What data.once keeps about a finished table. Times show the file's own clock, and a column that no step made keeps its unit and what JMP said about it."""
    origins, fixes, more = plan.cols[n], {}, {}
    for c, origin in origins.items():
        if plan.kinds[origin] == ZONED:
            fixes[c], more[c] = clock(duck.name(c), plan.zone), {"zone": plan.zone}
        elif origin in before and plan.kinds[origin][0] == "number":
            unit = f["tables"][origin[0]]["expect"][origin[2]].get("unit") if not origin[1] else ""
            more[c] = {"unit": unit or before[origin].unit, "jmp": before[origin].jmp}
    about = data._about(f"read_parquet({duck.file(file)})", file, fixes, more, [], ask, known=True)
    for c, origin in origins.items():
        ranked, of = before.get(origin), about["columns"][c]
        if ranked and ranked.ranked and of["values"] and set(of["values"]) <= set(ranked.values or []):
            of["values"].sort(key=ranked.values.index)
            of["ranked"] = True
    return about | {"direct": False}


def _under(f: dict, n: str, plan: Steps, tables: dict[str, data.Table], shown: dict[str, str], picks: Mapping[str, list[pick.Pick]]) -> str:
    """mentat's own line under a chart."""
    table = tables[f["charts"][n]["table"]]
    lineage = [x for x in plan.order if x in _from(f, f["charts"][n]["table"])]
    names = list(dict.fromkeys(s.get("file") or f"{s.get('script') or s['database']} ({fetched.when(tables[x].read)})" for x in lineage if "table" not in (s := f["tables"][x]["from"])))
    places = (f"charts/{n}", *(f"tables/{x}" for x in lineage))
    used = {which for at, (what, which), _ in plan.refs if what == "input" and any(at == p or at.startswith(f"{p}/") for p in places)}
    steps = sum(len(f["tables"][x].get("steps", [])) for x in lineage)
    return " ".join([f"From {' and '.join(filter(None, [', '.join(names[:-1]), names[-1]]))}.", *(f"{i['ask'].rstrip(' ?:.')}: {shown[i['name']]}." for i in f.get("inputs", []) if i["name"] in used),
                     *(f"Only {pick.told(picks[x])}." for x in lineage if x in picks),
                     f"{table.rows:,} row{'s' * (table.rows != 1)}{f' after {steps} step{chr(115) * (steps != 1)}' if steps else ''}."])
