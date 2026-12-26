"""What the trend and box chart needs, counted by DuckDB, and the page that shows it in a browser.

The page holds its drawing code (page.js, built from ui/src/chart) and the numbers, and may load nothing. It lies beside the
data copies in ~/.local/share/mentat/data/pages/: some rows of the file are in it, so it stays on this computer.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import html
import itertools
import json
import re
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from . import columns, data, stats

if TYPE_CHECKING:
    from .chart import Answer
    from .columns import Column

DOTS = 4000  # readings drawn at most, spread evenly over groups and times
LIT = 2000  # marked readings drawn at most
FAR = 40  # readings beyond the whiskers, per group
PLACES = 60  # different times that each get a point of their own on the trend; with more, one point stands for a stretch of time
BOX = 5  # readings for a box; fewer are drawn as they are
_MINUTE, _DAY = 60_000, 86_400_000
STRETCHES = {"a second": 1000, "5 seconds": 5000, "15 seconds": 15_000, "a minute": _MINUTE, "5 minutes": 5 * _MINUTE, "15 minutes": 15 * _MINUTE, "an hour": 60 * _MINUTE, "3 hours": 180 * _MINUTE, "6 hours": 360 * _MINUTE,
             "12 hours": 720 * _MINUTE, "a day": _DAY, "2 days": 2 * _DAY, "a week": 7 * _DAY, "2 weeks": 14 * _DAY, "4 weeks": 28 * _DAY, "12 weeks": 84 * _DAY, "about a year": 364 * _DAY, "about 4 years": 1456 * _DAY}
HERE = Path(__file__).parent


def compare(d: dict, table: data.Table, rows: str, ask: Callable, found: Answer, like: dict | None = None) -> dict:
    """The numbers of the chart, as ui/src/chart/chart.ts names them. `rows` gives x, y, g and i. `like` is this chart without its filter:
    its groups, places, axes and stretches of time stay, so that a filter moves nothing. Only a y axis that would hide the boxes that are left gets longer."""
    timed = bool(d.get("x")) and table.columns[d["x"]].kind == "time"
    old = like and like["x"]
    keep = f"CREATE TEMP TABLE r AS SELECT i, {'epoch_ms(x)' if timed else 'x::VARCHAR'} AS x, y::DOUBLE AS y, g FROM {rows} WHERE y IS NOT NULL AND g <> '(empty)';"
    near = f"x BETWEEN {old['range'][0]} AND {old['range'][1]}" if timed and old else "low = high OR x BETWEEN low - 20 * (high - low) AND high + 20 * (high - low)" if timed else "x IS NOT NULL"  # a date like 9999-12-31 must not squeeze the rest
    span = ask([keep, f"""SELECT {'min(x) FILTER (ok)::BIGINT a, max(x) FILTER (ok)::BIGINT b, ' if timed else ''}count(DISTINCT x) FILTER (ok) n, count(*) FILTER (ok) placed, count(*) readings, count(DISTINCT g) k
      FROM (SELECT x, g, ({near}) ok FROM r{', (SELECT quantile_cont(x, 0.25) low, quantile_cont(x, 0.75) high FROM r)' if timed else ''});"""])[-1][0]
    if not span["readings"]:
        return {}
    said, each = _stretch(span) if timed else ("", 0)
    if like:
        each = like["each"]
        said = next((n for n, ms in STRETCHES.items() if ms == each), "about 20 years" if each else "")
    place = f"(floor((x - {4 * _DAY}) / {each})::BIGINT * {each} + {4 * _DAY + each // 2})" if each else "x"  # from a Monday on
    placed = "" if not d.get("x") else f" WHERE x BETWEEN {span['a']} AND {span['b']}" if timed and span["placed"] else " WHERE x IS NOT NULL"
    fences = """CREATE TEMP TABLE q AS SELECT {0} g, count(*) n, avg(y) mean, var_samp(y) v, quantile_cont(y, 0.25) a, median(y) mid, quantile_cont(y, 0.75) b FROM r GROUP BY ALL;
      CREATE TEMP TABLE w AS SELECT {1} g, min(y) FILTER (y >= a - 1.5 * (b - a)) low, max(y) FILTER (y <= b + 1.5 * (b - a)) high FROM r JOIN q USING ({1} g) GROUP BY ALL;"""
    cells = f"CREATE TEMP TABLE c AS SELECT {place if d.get('x') else 0} p, g, avg(y) mean, count(*) n, quantile_cont(y, 0.25) a, quantile_cont(y, 0.75) b FROM r{placed} GROUP BY ALL;"
    # the scale: all whiskers and every shifted batch or day, and as far beyond as readings go, up to a quarter. One wild reading must not flatten the chart
    ends = f"(SELECT min(low) low, max(high) high, (max(high) - min(low)) / 4 room FROM (SELECT low, high FROM w UNION ALL SELECT a, b FROM c WHERE n >= {BOX}))"
    parts = [keep, fences.format("", ""), cells, "SELECT * FROM q JOIN w USING (g) ORDER BY g;",
             f"SELECT g, y, (hash(i) % 1000) / 1000 - 0.5 side, count(*) OVER (PARTITION BY g) out FROM r JOIN q USING (g) JOIN w USING (g) WHERE y < low OR y > high OR n < {BOX} QUALIFY row_number() OVER (PARTITION BY g ORDER BY hash(i)) <= {FAR};",
             f"SELECT min(low) inner_low, max(high) inner_high, min(y) least, max(y) most, min(y) FILTER (y >= low - room) low, max(y) FILTER (y <= high + room) high FROM r, {ends};",
             "SELECT p, g, mean, n FROM c ORDER BY p, g;",
             f"SELECT x, {place if d.get('x') else 0} p, y, g, (hash(i) % 1000) / 1000 - 0.5 side FROM r{placed} ORDER BY row_number() OVER (PARTITION BY p, g ORDER BY hash(i)), hash(i) LIMIT {DOTS};" if d.get("x") else "SELECT 0 WHERE false;"]
    if d.get("x") and not timed:
        parts += ["DROP TABLE q; DROP TABLE w;", fences.format("x,", "x,"), "SELECT * FROM q JOIN w USING (x, g) ORDER BY x, g;"]
    got = ask(parts)
    groups, far, (ends,), trend, dots = got[:5]
    by = {g["g"]: g for g in groups}
    if like:
        names = [g["name"] for g in like["groups"]]
        names += [g for g in by if g not in names]
    elif len(groups) > 4 and table.columns[d["group"]].use == "unordered":
        names = [g["g"] for g in sorted(groups, key=lambda g: -g["mean"])]
    else:
        names = _order(table.columns[d["group"]], [g["g"] for g in groups])
    groups = [by.get(g) or {"g": g, "n": 0, "mean": None} for g in names]
    tones = [g["tone"] for g in like["groups"]] if like and d.get("x") and len(names) == len(like["groups"]) <= 4 else _tones(names, found.test, bool(d.get("x")))  # a color each, or for what the title names
    at = {g: i for i, g in enumerate(names)}
    room = (ends["high"] - ends["low"] or abs(ends["high"]) or 1) * 0.03
    y = [ends["low"] - room, ends["high"] + room]
    if like:
        y = like["y"] if like["y"][0] <= ends["inner_low"] and ends["inner_high"] <= like["y"][1] else [min(y[0], like["y"][0]), max(y[1], like["y"][1])]
    test = found.test
    out = {
        "yName": d["y"], "groupName": d["group"], "y": y, "x": None, "each": each, "points": not d.get("x") or timed or bool(d.get("points")), "dots": [], "cells": [], "below": 0, "above": 0,
        "mean": sum(g["n"] * g["mean"] for g in by.values()) / span["readings"], "test": _test(found), "pairs": _pairs(test, at) if test else [],
        "groups": [{"name": g["g"], "n": g["n"], "mean": test.means.get(g["g"], g["mean"]) if test else g["mean"], **_range(test, g["g"]), "tone": tone, "box": [g["low"], g["a"], g["mid"], g["b"], g["high"]] if g["n"] >= BOX else None,
                    "out": max([f["out"] for f in far if f["g"] == g["g"]], default=0) if g["n"] >= BOX else 0, "far": [[f["y"], f["side"]] for f in far if f["g"] == g["g"]],
                    "trend": [[t["p"], t["mean"], t["n"]] for t in trend if t["g"] == g["g"]] if timed else []} for g, tone in zip(groups, tones)]}
    out["title"], out["about"] = _words(d, found, span, said)
    out["below"], out["above"] = ask([keep, f"SELECT count(*) FILTER (y < {y[0]!r}) a, count(*) FILTER (y > {y[1]!r}) b FROM r;"])[-1][0].values() if y[0] > ends["least"] or y[1] < ends["most"] else (0, 0)
    if not d.get("x") or not span["placed"]:
        return out
    places = sorted({t["p"] for t in trend}) if timed else _order(table.columns[d["x"]], [t["p"] for t in trend])
    if old and not timed:
        places = old["places"] + [p for p in places if p not in old["places"]]
    if timed:
        slot = 0 if each or len(places) < 2 else statistics.median(b - a for a, b in itertools.pairwise(places))  # readings of one time stand side by side, group by group
        edge = slot * 0.6 or (span["b"] - span["a"]) * 0.015
        out["x"] = {"name": d["x"], "range": [span["a"] - edge, span["b"] + edge], "places": None, "slot": slot}
        if old:
            slot, out["x"] = old["slot"], old
        for g in out["groups"] if each else []:  # the first and last stretch are cut off where the data ends
            g["trend"] = [[(max(p - each / 2, span["a"]) + min(p + each / 2, span["b"])) / 2, *more] for p, *more in g["trend"]]
    else:
        slot, number = 1, {p: i for i, p in enumerate(places)}
        out["x"] = {"name": d["x"], "range": [-0.5, len(places) - 0.5], "places": places, "slot": slot}
        out["cells"] = [[number[c["x"]], at[c["g"]], [c["low"], c["a"], c["mid"], c["b"], c["high"]] if c["n"] >= BOX else [c["mid"]] * 5, c["n"]] for c in got[5]]
    for r in dots:
        if y[0] <= r["y"] <= y[1]:
            out["dots"] += [_beside(r["x"] if timed else number[r["x"]], slot, at[r["g"]], r["side"], len(names)), r["y"], at[r["g"]]]
    return out


def _beside(x: float, slot: float, group: int, side: float, groups: int) -> float:
    """Where a reading stands: in its group's part of the room that its time or category has."""
    return round(x + slot * (((group + 0.5 + side * 0.7) / groups - 0.5) * 0.84), 3)


def marked(p: dict, timed: bool, rows: str, ask: Callable) -> dict:
    """The readings of `rows` as a second layer over the picture `p` of the same chart, in the places they have there. Nothing is tested: they were picked by eye."""
    at, x = {g["name"]: i for i, g in enumerate(p["groups"])}, p["x"]
    number = {name: i for i, name in enumerate(x["places"] or [])} if x else {}
    keep = f"CREATE TEMP TABLE r AS SELECT i, {'epoch_ms(x)' if timed else 'x::VARCHAR'} AS x, y::DOUBLE AS y, g FROM {rows} WHERE y IS NOT NULL AND g <> '(empty)';"
    counts, drawn = ask([keep, "SELECT g, count(*) n FROM r GROUP BY g;", f"SELECT x, y, g, (hash(i) % 1000) / 1000 - 0.5 side FROM r WHERE y BETWEEN {p['y'][0]!r} AND {p['y'][1]!r} ORDER BY hash(i), i LIMIT {LIT};"])
    found = {r["g"]: r["n"] for r in counts}
    points = []
    for r in (r for r in drawn if r["g"] in at):
        place = r["x"] if timed else number.get(r["x"])
        there = x and place is not None and x["range"][0] <= place <= x["range"][1]
        points.append([_beside(place, x["slot"], at[r["g"]], r["side"], len(at)) if there else None, r["y"], at[r["g"]], r["side"]])
    return {"n": [found.get(g, 0) for g in at], "points": points}


def _order(about: Column, values: list) -> list:
    """Low before high and Step 2 before Step 10. A filter that leaves two words of a known order doesn't change it."""
    values = list(dict.fromkeys(values))
    if about.kind == "number":
        return sorted(values, key=float)
    at = {re.sub(r"\s+", " ", v)[:60]: i for i, v in enumerate(about.values or [])}
    rest = {v: i for i, v in enumerate(columns.in_order([str(v) for v in values])[0])}
    return sorted(values, key=lambda v: (at.get(re.sub(r"\s+", " ", str(v))[:60], len(at)), rest[str(v)]))


def _range(test: stats.Groups | None, g: str) -> dict:
    """The standard error of a group's mean, and how far its 95% range goes to each side. By its own spread alone both are too rough to show with few points."""
    known = test and g in test.errors and test.counts.get(g, stats.FEW) >= stats.FEW
    return {"error": test.errors[g][0], "reach": test.reach(g)} if known else {"error": None, "reach": None}


def _test(found: Answer) -> dict | None:
    """The table under the picture, as it is written."""
    from .chart import chance, num
    if not (test := found.test):
        return None
    return {"name": test.test, "clear": test.p < stats.LIMIT, "said": found.said, "pairs": f"{test.adjust}: each p already allows for all {len(test.pairs):,} pairs." if len(test.pairs) > 1 else "",
            "cells": [["F", num(test.f)], ["groups df", num(test.df[0])], ["error df", num(test.df[1])], *([["explained", f"{test.share:.0%}"]] if test.share is not None else []), ["p", chance(test.p)[2:].lstrip("= ")]]}


def _pairs(test: stats.Groups, at: dict[str, int]) -> list:
    """Every two groups, the largest difference first: the higher one, the lower one, the difference, p as written, and whether it is clear."""
    from .chart import chance
    clear = set(test.clear())
    every = [(a, b) if one.gap >= 0 else (b, a) for (a, b), one in test.pairs.items()]
    return [[at[a], at[b], test.pair(a, b).gap, chance(test.pair(a, b).p)[2:].lstrip("= "), (a, b) in clear] for a, b in sorted(every, key=lambda pair: -test.pair(*pair).gap)]


def _tones(names: list[str], test: stats.Groups | None, lines: bool) -> list[int]:
    """1 is the warm color, for what stands apart, 0 grey. Up to four groups with lines have a color each, else only those that the title names."""
    ends = [one.groups for one in test.split()] if test else []
    if not ends and test and not (lines and len(names) <= 4):
        ends = [[g] for g in next((pair for pair in test.clear() if set(pair) <= set(test.solid())), ())]
    tones = {g: i for i, groups in enumerate(ends, 1) for g in groups[:1 if lines and len(names) <= 4 else None]}
    if lines and len(names) <= 4:
        free = iter([i for i in (2, 3, 4, 1) if i not in tones.values()])
        return [tones.get(g) or next(free) for g in names]
    return [tones.get(g, 0) for g in names]


def _stretch(span: dict) -> tuple[str, int]:
    """How much time one point of a trend stands for: 0 if each time can have its own, else so that a point has about 6 readings, at least 6 and at most 40 points."""
    if span["n"] <= PLACES and span["readings"] >= 3 * span["n"] * span["k"]:
        return "", 0
    points = min(40, max(6, span["readings"] / span["k"] / 6))
    return next(((n, ms) for n, ms in STRETCHES.items() if (span["b"] - span["a"]) / ms <= points), ("about 20 years", 7280 * _DAY))


def _words(d: dict, found: Answer, span: dict, stretch: str) -> tuple[str, str]:
    from .chart import news
    title = news(d, found.test, found.same, found.moves, found.out) if found.test else found.head.rstrip(".")
    kept = "".join(f"{c} {op} {', '.join(map(str, v)) if isinstance(v, list) else v}, " for c, op, v in d.get("where") or [])
    about = f"{kept}{found.count}" + (f" ({DOTS:,} drawn)" if d.get("x") and span["placed"] > DOTS else "") + (f", a line's point is the mean of {stretch}." if stretch else ".")
    if d.get("x") and (lost := span["readings"] - span["placed"]):
        about += f" {lost:,} without {d['x']}, or with one far off, {'are' if lost > 1 else 'is'} only in the boxes on the right." if span["placed"] else f" No reading has a value of {d['x']}."
    return title, about


def save(picture: dict, key: str, home: Path | None = None) -> Path:
    """The page as a file. The same chart of the same file is written over, `key` says which it is; pages not made again for as long as data copies are kept go away."""
    folder = (home or data.folder()) / "pages"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in folder.glob("*.html"):
        with contextlib.suppress(FileNotFoundError):  # another chat may tidy up too
            if time.time() - old.stat().st_mtime > data.KEEP * _DAY / 1000:
                old.unlink()
    code = (HERE / "page.js").read_text(encoding="utf-8")
    fill = {"hash": base64.b64encode(hashlib.sha256(code.encode()).digest()).decode(), "title": html.escape(picture["title"]), "code": code,
            "picture": json.dumps(picture, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")}  # no text of the file can end the script
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m[1]], (HERE / "page.html").read_text(encoding="utf-8"))
    file = folder / f"{hashlib.sha256(key.encode('utf-8', 'surrogateescape')).hexdigest()[:12]}.html"
    file.write_text(page, encoding="utf-8")
    file.chmod(0o600)
    return file
