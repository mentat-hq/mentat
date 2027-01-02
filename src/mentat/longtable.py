"""A long table in the Chart Builder: one row per reading, a column says what was measured. Each parameter stands in the list like a column of its own and nobody
pivots anything. A description keeps to the file's own columns: it names the one with the readings and keeps the rows of one parameter, as mentat would write it itself."""
from __future__ import annotations

import json
from dataclasses import fields, replace
from decimal import Decimal

from .erg import columns, data, duck, spec

MOST = 2000  # parameters in the list, those with the most readings first
GOES, ALONE = "it goes on y or x", "it goes on split only"
_listed: dict[str, dict[str, tuple[object, columns.Column, int]]] = {}  # of the last few files
_parts: dict[str, data.Table] = {}  # and the rows of the parameters drawn last


def _version(table: data.Table) -> str:
    return json.dumps([[[str(f), *(f.stat().st_mtime_ns, f.stat().st_size)] for f in table.files], table.rows_sql])


def parameters(table: data.Table) -> dict[str, tuple[object, columns.Column, int]]:
    """Each parameter by the name that it has in the list: how the file says it, what its readings are, and how many. None if a row holds several numbers about its reading."""
    if not (table.tall and table.tall.sure and len(table.tall.value) == 1):
        return {}
    key = _version(table)
    if (found := _listed.get(key)) is None:
        of, p, v = table.columns[table.tall.parameter], duck.name(table.tall.parameter), duck.name(table.tall.value[0])
        got = {r["p"]: r for r in duck.query(f"""SELECT CAST({p} AS VARCHAR) p, count(*) n, min({v})::VARCHAR low, max({v})::VARCHAR high, approx_count_distinct({v}) different, bool_and({v} = trunc({v}) AND abs({v}) < 9e15) whole
          FROM {table.rows_sql} WHERE CAST({p} AS VARCHAR) <> '' AND {v} IS NOT NULL GROUP BY 1 ORDER BY n DESC, 1 LIMIT {MOST}""", table.files)[0]}
        found, taken = {}, {c.lower() for c in [*table.columns, table.row]}
        for r in (got[one] for one in columns.order(of, list(got))):
            name = f"{table.tall.parameter} {r['p']}" if of.kind == "number" else r["p"]
            while name.lower() in taken:  # DuckDB doesn't tell capitals apart
                name += f" ({table.tall.parameter})"
            taken.add(name.lower())
            ends = [str(int(Decimal(x))) if r["whole"] else x for x in (r["low"], r["high"])]
            found[name] = (float(r["p"]) if of.kind == "number" else r["p"], columns.Column("number", r["whole"], min(r["n"], r["different"]), 0, *(columns.short(x, "number", r["whole"]) for x in ends), None), r["n"])
        _listed[key] = found
        for old in list(_listed)[:-4]:
            _listed.pop(old, None)  # several charts are counted at once
    return found


def of(table: data.Table, name: str) -> data.Table:
    """The rows of one parameter, and its readings under its name. Each column is told as these rows hold it: with the whole table's number of wafers, the repeated readings of a few would pass for independent ones."""
    key = json.dumps([_version(table), name])
    if (found := _parts.pop(key, None)) is None:
        (value, about, n), long = parameters(table)[name], table.tall
        v = duck.name(long.value[0])
        rows = f"(SELECT * EXCLUDE ({v}), {v} AS {duck.name(name)} FROM {table.rows_sql} WHERE {v} IS NOT NULL AND {spec.rows([[long.parameter, '=', value]], table.columns)})"
        held = {c: x for c, x in table.columns.items() if c != long.value[0]} | {name: replace(about, values=[] if about.different <= columns.MANY * 1.2 else None)}
        found = replace(table, rows_sql=rows, rows=n, columns=_held(held, rows, n, table.files), notes=[x for x in table.notes if x.split(": ")[0] != long.value[0]], tall=None)
    _parts[key] = found  # the one used last goes last
    for old in list(_parts)[:-60]:
        _parts.pop(old, None)
    return found


def _held(known: dict[str, columns.Column], rows: str, n: int, files: list) -> dict[str, columns.Column]:
    """These columns, counted in `rows`. What a column is stays as the file says it, and so do the ends of a time, since "the last 30 days" count from the file's newest."""
    asks = [f"{{'full': count({c}), 'low': min({c})::VARCHAR, 'high': max({c})::VARCHAR, 'different': approx_count_distinct({c}), 'values': {f'list(DISTINCT CAST({c} AS VARCHAR)) FILTER ({c} IS NOT NULL)' if about.values is not None else 'NULL'}}} AS {c}"
            for c, about in zip(map(duck.name, known), known.values())]
    got, found = {k: v for part in columns.parts(asks) for k, v in duck.query(f"SELECT {part} FROM {rows}", files)[0][0].items()}, {}
    for name, c in known.items():
        r, plain = got[name], lambda x, whole=c.whole and c.kind == "number": str(int(Decimal(x))) if whole else x
        values = sorted({plain(x) for x in r["values"] or []}, key=Decimal if c.kind == "number" else (c.values or []).index) if c.values is not None else None
        ends = [columns.short(plain(x), "number", c.whole) if x is not None else "" for x in (r["low"], r["high"])] if c.kind == "number" else [c.low, c.high] if c.kind == "time" else [r["low"] or "", r["high"] or ""]
        mine = {f.name: getattr(c, f.name) for f in fields(columns.Column)} | {"different": min(n, r["different"]) if values is None else len(values), "empty": n - r["full"], "low": ends[0], "high": ends[1],
                                                                              "values": values if values is None or len(values) <= columns.MANY else None}
        found[name] = columns.Part(**mine, elsewhere=(*(x for x in c.values or [] if x not in values), *[""] * bool(c.empty and r["full"] == n)))
    return found


def _renamed(what: dict, old: str, new: str) -> dict:
    return {k: new if k in ("y", "x") and v == old else [[new if w[0] == old else w[0], *w[1:]] for w in v] if k == "where" else v for k, v in what.items()}


def taken(table: data.Table, what: dict) -> tuple[data.Table, dict, str]:
    """A description of one parameter as one of a table that has only this, and its name. All others stay as they are."""
    long, where = table.tall, what.get("where") or []
    if not long or not long.sure or [what.get("x"), what.get("y")].count(long.value[0]) != 1 or long.parameter in [what.get(f) for f in ("x", "y", "group", "split", "phase")] or spec._where(where, table.columns):
        return table, what, ""
    mine = [w for w in where if w[0] == long.parameter]
    value = mine[0][2][0] if len(mine) == 1 and mine[0][1] == "in" and len(mine[0][2]) == 1 else mine[0][2] if len(mine) == 1 and mine[0][1] == "=" else None
    same = lambda a, b: spec._number(a) == spec._number(b) if table.columns[long.parameter].kind == "number" else spec._text(a) == spec._text(b)
    name = next((n for n, (p, *_) in parameters(table).items() if same(p, value)), "") if value is not None else ""
    if not name:
        return table, what, ""
    rest = [w for w in where if w[0] != long.parameter]
    return of(table, name), _renamed({k: v for k, v in what.items() if k != "where"} | ({"where": rest} if rest else {}), long.value[0], name), name


def written(table: data.Table, what: dict, name: str) -> dict:
    """And back: with the file's own columns."""
    return _renamed(what | {"where": [[table.tall.parameter, "=", parameters(table)[name][0]], *(what.get("where") or [])]}, name, table.tall.value[0]) if name else what


def apart(table: data.Table, what: dict) -> bool:
    """One chart per parameter: nothing is compared across them, and each has axes of its own."""
    return bool(parameters(table) and what.get("split") == table.tall.parameter and table.tall.value[0] in (what.get("y"), what.get("x")))


def opens(table: data.Table, what: dict, name: str) -> bool:
    """Whether the builder can show this chart: not if its readings are of several parameters, or of one that isn't in the list."""
    return not parameters(table) or bool(name) or apart(table, what) or table.tall.value[0] not in (what.get("y"), what.get("x"))


def says(table: data.Table, what: dict, name: str) -> dict:
    """For the page (ui/src/app/building.ts): which of the file's columns the chart's parameter stands for. No name: one chart for each."""
    return {"long": {"name": name, "column": table.tall.parameter, "value": table.tall.value[0]}} if name or apart(table, what) else {}


def units(table: data.Table, name: str) -> str:
    """Nothing converts a parameter that comes in two units."""
    value = parameters(table)[name][0] if name else ""
    its = table.tall.sizes.get(f"{value:.0f}" if isinstance(value, float) else value, []) if name else []
    return f"Its readings come in {its[2]} units, and nothing converts them." if its and its[2] > 1 else ""
