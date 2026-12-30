"""Tall tables: one row per reading, where one column says what was measured (the parameter) and another how much.

Voltage, leakage and thickness then stand in one column of numbers. A mean or a test over all of them says nothing, so a chart takes one.
Names alone don't settle it: groups of an ordinary table differ too. Where they only hint at it, the answer carries a note and nothing is refused.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from . import duck
from .columns import MANY, UNIT, Column
from .points import words

_SPELLED = ((r"\s", ""), ("^(deg|°)([CFK])$", r"\2"), ("^([munkMµμ]?)([Oo]hms?|Ω)$", r"\1Ω"), ("^[uμ](.)", r"µ\1"), ("^[Vv]olts?$", "V"), ("^[Aa]mps?$", "A"), ("^(percent|pct)$", "%"), ("^sec$", "s"), ("^hr$", "h"))  # C and degC
MOST = 100_000  # parameters
KEPT = 500  # of them with their size and unit
APART = 10  # times the spread of another: more than the groups of one measurement usually differ
FAR = 100
VALUE = {"value", "val", "result", "reading", "measurement", "measured", "meas"}
PARAMETER = {"parameter", "param", "characteristic", "property", "properties", "metric", "analyte", "kpi"}
MAYBE = {"test", "measurement", "meas", "measure", "variable", "quantity", "signal", "sensor", "attribute", "tag", "channel", "name", "key", "indicator", "feature", "dimension", "element", "compound",
         "component", "check", "item", "point", "type"}  # sensors may well be compared with each other, and a test can be one that was tried
_LABEL = {"name", "id", "no", "nr", "num", "number", "code", "type", "key", "label", "desc", "description", "txt", "text"}
_JOINED = re.compile(rf"(parameter|param|test|meas|measurement|kpi|metric)({'|'.join(_LABEL)})", re.IGNORECASE)  # TESTNAME
_VERDICT = {"pass", "passed", "fail", "failed", "ok", "nok", "good", "bad", "yes", "no", "true", "false", "y", "n", "p", "f"}
_IS_UNIT = re.compile(r"(value|val|result|test|meas|measurement|param|parameter)?(units?|uoms?|unitsofmeasure(ment)?|unitofmeasure(ment)?)")


@dataclass
class Tall:
    parameter: str
    value: list[str]
    named: list[str | int]  # a few parameters, the most frequent first
    many: int
    sure: bool  # else the readings only look as if they were of several things
    sizes: dict[str, list]  # each parameter's spread, unit, how many units it has and its middle; empty if there are too many
    also: list[str]  # columns that say it too, as a number beside a name
    by: list[str]  # the columns that together tell the readings of one parameter apart, if any do


def _said(name: str) -> set[str]:
    joined = _JOINED.fullmatch(name.strip())
    return {"meas" if w == "mea" else w for w in words(f"{joined[1]} {joined[2]}" if joined else name)}


def _unit(name: str, about: Column) -> bool:
    """A column of units. Retail and Online are business units, so the values have to look like some."""
    values = about.values or []
    return about.kind == "category" and len(values) > 1 and bool(_IS_UNIT.fullmatch(re.sub(r"[\W_]", "", name).lower())) and 2 * sum(bool(UNIT.fullmatch(v)) for v in values) >= len(values)


def _spelled(unit: str) -> str:
    """SQL for a unit in one spelling."""
    sql = f"CAST({duck.name(unit)} AS VARCHAR)"
    for old, new in _SPELLED:
        sql = f"regexp_replace({sql}, {duck.text(old)}, {duck.text(new)}, 'g')"
    return sql


def find(source: str, columns: dict[str, Column], rows: int, ask: Callable) -> Tall | None:
    said = {c: _said(c) for c in columns}
    unit = next((c for c, about in columns.items() if _unit(c, about)), "")
    numbers = [c for c, about in columns.items() if about.kind == "number"]
    told = [c for c in numbers if said[c] & VALUE and said[c] <= VALUE | PARAMETER | {"test", "numeric"}]
    decimal = [c for c in numbers if not columns[c].whole and c not in told][:8]
    if len(told) > 1:  # reading 1 and 2 of the same thing only count
        told = [c for c in told if not (columns[c].whole and columns[c].low in ("0", "1") and columns[c].different <= MANY and columns[c].high == str(int(columns[c].low) + columns[c].different - 1))]
    if len(told) > 1 or not told and not decimal:
        return None
    able = {}
    for c, about in columns.items():
        plain = said[c] <= PARAMETER | MAYBE | _LABEL
        kind = "sure" if plain and (said[c] & PARAMETER or said[c] & {"test", "measurement", "meas"} and said[c] & _LABEL) else "maybe" if plain and said[c] & MAYBE else "" if told and unit else None
        if (kind is None or c == unit or c in told or not 2 <= about.different <= min(MOST, rows / (1.5 if kind == "sure" else 3)) or {str(v).lower() for v in about.values or ["?"]} <= _VERDICT
                or not (about.kind in ("category", "text") or about.kind == "number" and about.whole and kind)):
            continue
        able[c] = kind
    seen, no = [], {"": 0, "maybe": 1, "sure": 2}
    for c, kind in sorted(able.items(), key=lambda a: -no[a[1]])[:12]:
        if not kind and seen:  # a column with a telling name goes first
            break
        coded = columns[c].kind == "number"
        for of in [told] if told else [decimal]:
            size = _sizes(source, c, of, unit, ask)
            far = [v for v, s in zip(of, size) if s["scale"] >= (FAR if kind == "sure" else 100 * FAR)] if not told else of
            s = size[0]
            named = not coded and (said[c] & PARAMETER or "type" not in said[c])  # a test_type may be a way of testing the same thing
            sure = bool(far) and (bool(s["units"]) or kind == "sure" and (s["scale"] >= APART or s["level"] or bool(named)) or kind == "maybe" and s["scale"] >= FAR) if told else bool(far)
            doubt = bool(kind) and not coded and (bool(told) and kind == "sure" or any(x["scale"] >= APART or x["gap"] for x in size))
            if sure or doubt:
                values = far if sure else [v for v, x in zip(of, size) if x["scale"] >= APART or x["gap"]] or of
                seen.append((sure, no[kind], columns[c].kind != "number", columns[c].different, c, values, kind))
    if not seen:
        return None
    sure, _, _, _, parameter, value, kind = max(seen, key=lambda s: s[:4])
    sure = sure and (bool(kind) or len(seen) == 1)  # with a unit alone to go by, a station that measures one thing looks the same
    p, v = f"CAST({duck.name(parameter)} AS VARCHAR)", duck.name(value[0])
    u = f"min({_spelled(unit)}), count(DISTINCT {_spelled(unit)})::VARCHAR" if unit else "'', '0'"
    of = ask(f"""SELECT p, s, k, many FROM (SELECT {p} p, [(quantile_cont({v}, 0.75) - quantile_cont({v}, 0.25))::DOUBLE, median({v})::DOUBLE] s, [{u}] k, count(*) n, count(*) OVER () many
      FROM {source} WHERE {v} IS NOT NULL AND {p} IS NOT NULL GROUP BY 1) ORDER BY n DESC, p LIMIT {KEPT}""")[0]
    if len(of) < 2:
        return None
    others = [c for c in able if c != parameter and able[c]]
    same = ask(f"SELECT {', '.join(f'count(DISTINCT hash({duck.name(c)}, {duck.name(parameter)})) = count(DISTINCT {duck.name(c)}) AS {duck.name(c)}' for c in others)} FROM {source} WHERE {duck.name(parameter)} IS NOT NULL")[0][0] if others else {}
    named = [int(r["p"]) if columns[parameter].kind == "number" else r["p"] for r in of[:12]]
    sizes = {r["p"]: [r["s"][0], r["k"][0], int(r["k"][1]), r["s"][1]] for r in of} if of[0]["many"] <= KEPT else {}
    return Tall(parameter, value, named, of[0]["many"], sure, sizes, [c for c, yes in same.items() if yes], _by(source, columns, rows, parameter, value[0], of[0]["p"], ask))


def _sizes(source: str, parameter: str, values: list[str], unit: str, ask: Callable) -> list[dict]:
    """For each column of numbers, how much more one parameter spreads than another, whether they lie far apart, and whether nearly all have a unit of their own."""
    p, parts = duck.name(parameter), []
    for i, c in enumerate(values):
        v = f"{duck.name(c)}::DOUBLE"
        parts.append(f"median({v}) m{i}, quantile_cont({v}, 0.75) - quantile_cont({v}, 0.25) s{i}")
    units = f"count(DISTINCT {_spelled(unit)}) u, max({_spelled(unit)}) named" if unit else "0 u, '' named"
    r = ask(f"""SELECT avg((u = 1)::INT) >= 0.9 AND count(DISTINCT named) > 1 units,
      {', '.join(f'coalesce(max(s{i}) / nullif(min(s{i}) FILTER (s{i} > 0), 0), 0) scale{i}, coalesce(max(m{i}) - min(m{i}) > {APART} * median(s{i}) AND median(s{i}) > 0, false) gap{i}, coalesce(max(abs(m{i})) >= {APART} * min(abs(m{i})), false) level{i}' for i in range(len(values)))}
      FROM (SELECT {', '.join(parts)}, {units} FROM {source} WHERE {p} IS NOT NULL GROUP BY {p})""")[0][0]
    return [{"scale": r[f"scale{i}"], "gap": r[f"gap{i}"], "level": r[f"gap{i}"] and r[f"level{i}"], "units": r["units"]} for i in range(len(values))]


def _by(source: str, columns: dict[str, Column], rows: int, parameter: str, value: str, one: str, ask: Callable) -> list[str]:
    """Told from the readings of one parameter: as few columns as it takes, from the left, where the larger piece usually stands. Times only if it takes them."""
    mine = f"(SELECT * FROM {source} WHERE CAST({duck.name(parameter)} AS VARCHAR) = {duck.text(one)} AND {duck.name(value)} IS NOT NULL)"
    able = [c for c, about in columns.items() if c not in (parameter, value) and about.different > 1 and (about.kind == "time" or (about.kind != "number" or about.whole) and about.different < 0.9 * rows)]
    able = sorted(able, key=lambda c: columns[c].kind == "time")[:16]

    def tells(sets: list[list[str]]) -> list[bool]:
        parts = ", ".join(f"count(DISTINCT hash({', '.join(map(duck.name, some))})) >= 0.99 * count(*) k{i}" for i, some in enumerate(sets))
        return list(ask(f"SELECT {parts} FROM {mine}")[0][0].values()) if sets else []
    enough = tells([able[:i + 1] for i in range(len(able))])
    if True not in enough:
        return []
    able = able[:enough.index(True) + 1]
    while len(able) > 1 and True in (less := tells([able[:i] + able[i + 1:] for i in range(len(able))])):
        able.pop(len(less) - 1 - less[::-1].index(True))
    return able


def _mixes(d: dict, tall: Tall, left: int, kept: list[str] | None) -> bool:
    """Whether the chart puts several parameters together. Side by side is fine for those of one unit and size, as three temperatures. `kept`: those that the filters leave, if known."""
    if not {d.get("x"), d.get("y"), d.get("value")} & set(tall.value) or left < 2 or d["chart"] == "bar" and d.get("stat") == "count":
        return False
    if tall.parameter not in (d.get("group"), d.get("x")):
        return True
    mine = [tall.sizes[p] for p in kept or tall.sizes if p in tall.sizes]
    spread, middle = sorted(s for s, *_ in mine if s), sorted(abs(m) for *_, m in mine)
    if not mine or len({u for _, u, *_ in mine}) > 1 or spread and spread[-1] >= APART * spread[0]:
        return True  # and a voltage of 0.5 beside 450 nm, where nothing says that both have one unit
    return not any(u for _, u, *_ in mine) and bool(spread) and middle[-1] >= APART * middle[0] and middle[-1] - middle[0] > APART * spread[len(spread) // 2]


def _list(tall: Tall) -> str:
    return ", ".join(map(str, tall.named[:8])) + (f" and {tall.many - 8:,} more" if tall.many > 8 else "")


def _keep(tall: Tall) -> str:
    return f'"where": [{json.dumps([tall.parameter, "=", tall.named[0]], ensure_ascii=False)}]'


def wrong(d: dict, tall: Tall, left: int, kept: list[str] | None) -> str:
    """What to do about a chart of several parameters at once. `left`: how many of them the filters keep."""
    if not tall.sure or not _mixes(d, tall, left, kept):
        return ""
    return (f'"{next(d[f] for f in ("y", "x", "value") if d.get(f) in tall.value)}" holds {tall.many:,} different things, "{tall.parameter}" says which: {_list(tall)}. They can\'t share a chart or a test. '
            f'Keep one, for example {_keep(tall)}. If the request doesn\'t say which one, ask.')


def note(d: dict, tall: Tall, left: int, kept: list[str] | None) -> str:
    """For the answer, where nothing is certain."""
    if not {d.get("x"), d.get("y"), d.get("value")} & set(tall.value):
        return ""
    if not tall.sure:
        return f'"{tall.parameter}" may say what was measured: {_list(tall)}. If those are different things, keep one, for example {_keep(tall)}.' if tall.parameter not in (d.get("group"), d.get("x")) and left > 1 else ""
    two = [p for p in kept or [] if tall.sizes.get(p, [0, "", 0, 0])[2] > 1]
    return f"The readings of {two[0]} come in {tall.sizes[two[0]][2]} units, and nothing converts them." if two else ""


def says(tall: Tall) -> str:
    return (f'Each row is one reading: "{tall.parameter}" says what was measured, "{tall.value[0]}" how much'
            + (f", and {', '.join(tall.by)} where it belongs" if tall.by else "") + f'. A chart takes one {tall.parameter}, with "where".')
