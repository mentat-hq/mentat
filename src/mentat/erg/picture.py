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

from . import data, stats

DOTS = 4000  # readings drawn at most, spread evenly over groups and times
FAR = 40  # readings beyond the whiskers, per group
PLACES = 60  # different times that each get a point of their own on the trend; with more, one point stands for a stretch of time
BOX = 5  # readings for a box; fewer are drawn as they are
_MINUTE, _DAY = 60_000, 86_400_000
STRETCHES = {"a second": 1000, "5 seconds": 5000, "15 seconds": 15_000, "a minute": _MINUTE, "5 minutes": 5 * _MINUTE, "15 minutes": 15 * _MINUTE, "an hour": 60 * _MINUTE, "3 hours": 180 * _MINUTE, "6 hours": 360 * _MINUTE,
             "12 hours": 720 * _MINUTE, "a day": _DAY, "2 days": 2 * _DAY, "a week": 7 * _DAY, "2 weeks": 14 * _DAY, "4 weeks": 28 * _DAY, "12 weeks": 84 * _DAY, "about a year": 364 * _DAY, "about 4 years": 1456 * _DAY}
HERE = Path(__file__).parent


def compare(d: dict, table: data.Table, rows: str, ask: Callable, test: stats.Groups | None) -> dict:
    """The numbers of the chart, as ui/src/chart/chart.ts names them. `rows` gives x, y and g."""
    timed = bool(d.get("x")) and table.columns[d["x"]].kind == "time"
    keep = f"CREATE TEMP TABLE r AS SELECT row_number() OVER () AS i, {'epoch_ms(x)' if timed else 'x'} AS x, y::DOUBLE AS y, g FROM {rows} WHERE y IS NOT NULL AND g <> '(empty)';"
    near = "low = high OR x BETWEEN low - 20 * (high - low) AND high + 20 * (high - low)" if timed else "x IS NOT NULL"  # a date like 9999-12-31 must not squeeze the rest
    span = ask([keep, f"""SELECT {'min(x) FILTER (ok)::BIGINT a, max(x) FILTER (ok)::BIGINT b, ' if timed else ''}count(DISTINCT x) FILTER (ok) n, count(*) FILTER (ok) placed, count(*) readings, count(DISTINCT g) k
      FROM (SELECT x, g, ({near}) ok FROM r{', (SELECT quantile_cont(x, 0.25) low, quantile_cont(x, 0.75) high FROM r)' if timed else ''});"""])[-1][0]
    if not span["readings"]:
        return {}
    said, each = _stretch(span) if timed else ("", 0)
    place = f"(floor((x - {4 * _DAY}) / {each})::BIGINT * {each} + {4 * _DAY + each // 2})" if each else "x"  # from a Monday on
    placed = "" if not d.get("x") else f" WHERE x BETWEEN {span['a']} AND {span['b']}" if timed and span["placed"] else " WHERE x IS NOT NULL"
    fences = """CREATE TEMP TABLE q AS SELECT {0} g, count(*) n, avg(y) mean, quantile_cont(y, 0.25) a, median(y) mid, quantile_cont(y, 0.75) b FROM r GROUP BY ALL;
      CREATE TEMP TABLE w AS SELECT {1} g, min(y) FILTER (y >= a - 1.5 * (b - a)) low, max(y) FILTER (y <= b + 1.5 * (b - a)) high FROM r JOIN q USING ({1} g) GROUP BY ALL;"""
    cells = f"CREATE TEMP TABLE c AS SELECT {place if d.get('x') else 0} p, g, avg(y) mean, count(*) n, quantile_cont(y, 0.25) a, quantile_cont(y, 0.75) b FROM r{placed} GROUP BY ALL;"
    # the scale: all whiskers and every shifted batch or day, and as far beyond as readings go, up to a quarter. One wild reading must not flatten the chart
    ends = f"(SELECT min(low) low, max(high) high, (max(high) - min(low)) / 4 room FROM (SELECT low, high FROM w UNION ALL SELECT a, b FROM c WHERE n >= {BOX}))"
    parts = [keep, fences.format("", ""), cells, "SELECT * FROM q JOIN w USING (g) ORDER BY g;",
             f"SELECT g, y, (hash(i) % 1000) / 1000 - 0.5 side, count(*) OVER (PARTITION BY g) out FROM r JOIN q USING (g) JOIN w USING (g) WHERE y < low OR y > high OR n < {BOX} QUALIFY row_number() OVER (PARTITION BY g ORDER BY hash(i)) <= {FAR};",
             f"SELECT min(y) least, max(y) most, min(y) FILTER (y >= low - room) low, max(y) FILTER (y <= high + room) high FROM r, {ends};",
             "SELECT p, g, mean, n FROM c ORDER BY p, g;",
             f"SELECT x, {place if d.get('x') else 0} p, y, g, (hash(i) % 1000) / 1000 - 0.5 side FROM r{placed} ORDER BY row_number() OVER (PARTITION BY p, g ORDER BY hash(i)), hash(i) LIMIT {DOTS};" if d.get("x") else "SELECT 0 WHERE false;"]
    if d.get("x") and not timed:
        parts += ["DROP TABLE q; DROP TABLE w;", fences.format("x,", "x,"), "SELECT * FROM q JOIN w USING (x, g) ORDER BY x, g;"]
    got = ask(parts)
    groups, far, (ends,), trend, dots = got[:5]
    names = [g["g"] for g in groups]
    if len(names) > 4:
        groups.sort(key=lambda g: -g["mean"])
        names = [g["g"] for g in groups]
    at = {g: i for i, g in enumerate(names)}
    room = (ends["high"] - ends["low"] or abs(ends["high"]) or 1) * 0.03
    y = [ends["low"] - room, ends["high"] + room]
    letters, gaps = (test.letters() or {}, test.gaps()) if test and test.p < stats.LIMIT else ({}, {})
    apart = test.apart() if test else None
    out = {
        "yName": d["y"], "y": y, "x": None, "each": each, "stands": at[apart[0]] if apart else -1, "colored": _colored(names, letters, gaps, test, apart), "points": not d.get("x") or timed or bool(d.get("points")), "dots": [], "cells": [], "below": 0, "above": 0,
        "groups": [{"name": g["g"], "n": g["n"], "mean": g["mean"], "box": [g["low"], g["a"], g["mid"], g["b"], g["high"]] if g["n"] >= BOX else None,
                    "out": max([f["out"] for f in far if f["g"] == g["g"]], default=0) if g["n"] >= BOX else 0, "far": [[f["y"], f["side"]] for f in far if f["g"] == g["g"]],
                    "letter": letters.get(g["g"], ""), "gap": gaps.get(g["g"]), "trend": [[t["p"], t["mean"], t["n"]] for t in trend if t["g"] == g["g"]] if timed else []} for g in groups]}
    out["title"], out["about"] = _words(d, test, apart, span, said)
    out["below"], out["above"] = ask([keep, f"SELECT count(*) FILTER (y < {y[0]!r}) a, count(*) FILTER (y > {y[1]!r}) b FROM r;"])[-1][0].values() if y[0] > ends["least"] or y[1] < ends["most"] else (0, 0)
    if not d.get("x") or not span["placed"]:
        return out
    places = sorted({t["p"] for t in trend})
    if timed:
        slot = 0 if each or len(places) < 2 else statistics.median(b - a for a, b in itertools.pairwise(places))  # readings of one time stand side by side, group by group
        edge = slot * 0.6 or (span["b"] - span["a"]) * 0.015
        out["x"] = {"name": d["x"], "range": [span["a"] - edge, span["b"] + edge], "places": None}
        for g in out["groups"] if each else []:  # the first and last stretch are cut off where the data ends
            g["trend"] = [[(max(p - each / 2, span["a"]) + min(p + each / 2, span["b"])) / 2, *more] for p, *more in g["trend"]]
    else:
        slot, number = 1, {p: i for i, p in enumerate(places)}
        out["x"] = {"name": d["x"], "range": [-0.5, len(places) - 0.5], "places": [str(p) for p in places]}
        out["cells"] = [[number[c["x"]], at[c["g"]], [c["low"], c["a"], c["mid"], c["b"], c["high"]] if c["n"] >= BOX else [c["mid"]] * 5, c["n"]] for c in got[5]]
    for r in dots:
        if y[0] <= r["y"] <= y[1]:
            beside = slot * (((at[r["g"]] + 0.5 + r["side"] * 0.7) / len(names) - 0.5) * 0.84)
            out["dots"] += [round((r["x"] if timed else number[r["x"]]) + beside, 3), r["y"], at[r["g"]]]
    return out


def _colored(names: list[str], letters: dict, gaps: dict, test: stats.Groups | None, apart: tuple[str, str] | None) -> list[int]:
    """Up to four groups have a color each. With more, those the title names come first, then those that share no letter with the most, the furthest first."""
    if len(names) <= 4:
        return list(range(len(names)))
    if not letters:
        return []
    order = sorted(test.means, key=test.means.get)
    said = apart[:1] if apart else (order[-1], order[0])
    common = statistics.mode("".join(letters.values()))
    rest = sorted((g for g in letters if g not in said and common not in letters[g]), key=lambda g: -abs(gaps[g]))
    return sorted(names.index(g) for g in [*said, *rest][:4])


def _stretch(span: dict) -> tuple[str, int]:
    """How much time one point of a trend stands for: 0 if each time can have its own, else so that a point has about 6 readings, at least 6 and at most 40 points."""
    if span["n"] <= PLACES and span["readings"] >= 3 * span["n"] * span["k"]:
        return "", 0
    points = min(40, max(6, span["readings"] / span["k"] / 6))
    return next(((n, ms) for n, ms in STRETCHES.items() if (span["b"] - span["a"]) / ms <= points), ("about 20 years", 7280 * _DAY))


def _short(x: float) -> str:
    from .chart import num
    return num(float(f"{abs(x):.3g}"))


def _words(d: dict, test: stats.Groups | None, apart: tuple[str, str] | None, span: dict, stretch: str) -> tuple[str, str]:
    from .chart import chance
    order = sorted(test.means, key=test.means.get) if test else []

    def call(g):
        return g if re.search(r"[^\W\d_]", g) else f"{d['group']} {g}"  # "25 runs above 1" needs to say 25 of what
    clear = bool(test) and test.p < stats.LIMIT
    if not test:
        title = f"{d['y']} by {d['group']}"
    elif not clear:
        title = f"No {d['group']} stands out"
    elif apart:
        gap = test.gaps()[apart[0]]
        title = f"{call(apart[0])} runs {_short(gap)} {'above' if gap > 0 else 'below'} the middle of the others"
    elif test.pair(order[0], order[-1]).p < stats.LIMIT:
        title = f"{call(order[-1])} runs {_short(test.pair(order[-1], order[0]).gap)} above {call(order[0])}"
    else:
        title = f"{d['y']} differs by {d['group']}"
    kept = "".join(f"{c} {op} {', '.join(map(str, v)) if isinstance(v, list) else v}, " for c, op, v in d.get("where") or [])
    about = f"{kept}{span['readings']:,} reading{'s' * (span['readings'] > 1)}" + (f" ({DOTS:,} drawn)" if d.get("x") and span["placed"] > DOTS else "") + (f", a line's point is the mean of {stretch}." if stretch else ".")
    if test:
        within = f" within the same {d['x']}" if test.test.startswith("ANOVA within") else ""
        about += f" {'Groups differ' if clear else 'No clear difference'}{within}, {chance(test.p)}." + (" Same letter: no clear difference." if clear and len(order) > 2 and test.letters() else "")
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
