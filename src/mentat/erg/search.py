"""Which step, tool or number goes with a measurement: the first round of "why is this going bad?" and "what is related to it?".

Batches made one after another resemble each other, so a tool that happened to run in a bad week looks guilty. Two things
guard against that. Every batch is held against the ones around it, in the order of that step's own date. And the results
are shifted along the calendar SHIFTS times: a find counts only if fewer than 5% of the shifts give one as strong, over all
columns at once. tests/test_erg_search.py checks it, bench/erg/search_check.py counts false alarms and misses.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from . import duck, stats
from .layout import Layout

SHIFTS = 300
NEAR = 10  # batches before and after that one is held against
LEAST = 60  # batches, to search at all
FEW = 3  # batches on a tool, to judge it
TURNS = 20  # changes of tool along the way: with fewer it can't be told from time
MOST = 20_000  # batches for the search; from more every k-th is taken
CELLS = 2_500_000  # batches times columns, about a minute: with over 125 columns fewer batches
ROUND = 20  # tools that take turns: with more, fewer than 5% of the shifts look the same
ALIKE = 0.85  # correlation from which two tools ran the same batches
KEPT = 12  # columns to say more about
EMPTY = "(empty)"


@dataclass
class Tool:
    name: str
    units: int
    mean: float
    gap: float  # to the others around the same time
    score: float
    p: float  # over all columns and tools searched


@dataclass
class Find:
    column: str
    p: float
    score: float
    tools: list[Tool]  # the farthest from the others first; empty for a number
    test: stats.Groups | None = None  # the second round, on the differences to the batches around
    line: stats.Line | None = None  # for a number
    same: list[str] = field(default_factory=list)  # columns that go with the same batches, so that nobody can tell which it is


@dataclass
class Result:
    units: int
    searched: int  # columns
    finds: list[Find]  # the strongest first, the clear ones and the best of the rest
    turns: list[str]  # columns that change too seldom to be told from time
    visible: float  # the gap that a tool with a quarter of the batches needs to be found
    of: int  # batches in all; more than `units` if only every k-th was taken
    rounds: list[str]  # steps whose tools take turns so evenly (1, 2, 3, 1, 2, 3) that a shifted calendar looks the same: a cause there can be missed

    def clear(self) -> list[Find]:
        return [f for f in self.finds if f.p < stats.LIMIT]


def search(rows: str, layout: Layout, y: str, ask: Callable, leave: tuple[str, ...] = ()) -> Result | None:
    """Looks through all steps and numbers of `rows`, an SQL source. None if there are too few batches. `leave` names columns to leave out."""
    steps = [c for c in [*layout.steps, *layout.coded] if c not in (y, *leave, *layout.split)]
    every = steps + [c for c in layout.numbers if c not in (y, *leave)]
    key = duck.name(layout.unit) if layout.unit else "row_number() OVER ()"
    counted = ask(f"SELECT count(DISTINCT k) n FROM (SELECT {key} k, {duck.name(y)} y FROM {rows}) WHERE y IS NOT NULL")[0][0]["n"]
    thin = max(1, -(-counted // min(MOST, max(1000, CELLS // max(1, len(every))))))
    n = -(-counted // thin)
    if n < LEAST or not every:
        return None
    dates = list(dict.fromkeys(layout.dates[c] for c in every if c in layout.dates))
    offsets = [0, *random.Random(1).sample(range(NEAR, n - NEAR), min(SHIFTS, n - 2 * NEAR))]
    of = {c: dates.index(layout.dates[c]) + 1 if c in layout.dates else 0 for c in every}  # the order a column goes by, 0 is that of the row
    row = duck.name(layout.dates.get(y) or layout.row_date) if layout.dates.get(y) or layout.row_date else "NULL::TIMESTAMP"
    sql = [f"""CREATE TEMP TABLE unit AS SELECT k, y, day, (place // {thin})::INT u FROM (SELECT *, row_number() OVER (ORDER BY day, begun) - 1 place FROM
      (SELECT k, avg(y)::DOUBLE y, min(day) AS day, min(num) AS begun FROM (SELECT {key} k, {duck.name(y)} y, {row} AS day, row_number() OVER () AS num FROM {rows}) WHERE y IS NOT NULL AND k IS NOT NULL GROUP BY k)) WHERE place % {thin} = 0;
      CREATE TEMP TABLE path AS SELECT 0 o, u, u pos FROM unit;
      CREATE TEMP TABLE told (c INT, o INT, u INT, lev VARCHAR, x DOUBLE);"""]
    for some in _parts(dates):
        cells, part = ", ".join(f"{duck.name(dates[i])} d{i}" for i in some), ", ".join(f"min(d{i}) d{i}" for i in some)
        # a batch without a date for the step stands right behind the one before it: the row's own clock may be weeks off
        sql.append(f"""INSERT INTO path SELECT o, u, row_number() OVER (PARTITION BY o ORDER BY d, u) - 1 FROM (SELECT o, u, coalesce(last_value(d IGNORE NULLS) OVER
          (PARTITION BY o ORDER BY u), first_value(d IGNORE NULLS) OVER (PARTITION BY o ORDER BY u ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING)) d FROM (SELECT u, unnest([{", ".join(f"{{o: {i + 1}, d: d{i}::TIMESTAMP}}" for i in some)}], recursive := true) FROM (SELECT k, {part} FROM (SELECT {key} k, {cells} FROM {rows}) GROUP BY k) JOIN unit USING (k)));""")
    for some in _parts(every):
        inner = ", ".join(f"{duck.name(every[i])} c{i}" for i in some)
        part = ", ".join(f"min(CAST(c{i} AS VARCHAR)) c{i}" if i < len(steps) else f"avg(c{i})::DOUBLE c{i}" for i in some)
        cells = ", ".join(f"{{c: {i}, o: {of[every[i]]}, lev: {f'coalesce(c{i}, {duck.text(EMPTY)})' if i < len(steps) else 'NULL::VARCHAR'}, x: {'NULL::DOUBLE' if i < len(steps) else f'c{i}'}}}" for i in some)
        sql.append(f"INSERT INTO told SELECT c, o, u, lev, x FROM (SELECT u, unnest([{cells}], recursive := true) FROM (SELECT k, {part} FROM (SELECT {key} k, {inner} FROM {rows}) GROUP BY k) JOIN unit USING (k));")
    sums = ", ".join(f"sum(w * s{i})" for i in range(len(offsets)))
    sql.append(f"""CREATE TEMP TABLE line AS SELECT o, u, pos, v - avg(v) OVER (PARTITION BY o) v FROM (SELECT o, u, pos, y - median(y) OVER
        (PARTITION BY o ORDER BY pos ROWS BETWEEN {NEAR} PRECEDING AND {NEAR} FOLLOWING EXCLUDE CURRENT ROW) v FROM path JOIN unit USING (u));
      CREATE TEMP TABLE spread AS SELECT o, stddev_pop(v) sd FROM line GROUP BY o;
      CREATE TEMP TABLE cell AS SELECT *, sum(turn) OVER (PARTITION BY c) < {TURNS} seldom FROM (SELECT c, o, u, pos, lev, x,
          CASE WHEN lev IS NOT NULL THEN 1 ELSE coalesce((place - avg(place) OVER one) / nullif(stddev_pop(place) OVER one * sqrt(count(x) OVER one / {n}.0), 0), 0) END w,
          CASE WHEN lev IS NULL THEN {TURNS} ELSE (lev <> lag(lev) OVER (PARTITION BY c ORDER BY pos))::INT END turn
        FROM (SELECT *, CASE WHEN x IS NOT NULL THEN rank() OVER (PARTITION BY c ORDER BY x) END place FROM told JOIN path USING (o, u)) WINDOW one AS (PARTITION BY c));
      CREATE TEMP TABLE shifted AS SELECT o, u, {", ".join(f"vs[(pos + {off}) % {n} + 1] s{i}" for i, off in enumerate(offsets))} FROM line JOIN (SELECT o, list(v ORDER BY pos) vs FROM line GROUP BY o) USING (o);
      CREATE TEMP TABLE scored AS WITH sums AS (SELECT c, lev, any_value(o) o, count(*) m, [{sums}] s FROM cell JOIN shifted USING (o, u) WHERE NOT seldom GROUP BY c, lev HAVING lev IS NULL OR m BETWEEN {FEW} AND {n - FEW}),
          r AS (SELECT c, lev, unnest(range({len(offsets)})) i, unnest(s) / ({n} * nullif(sd, 0) * CASE WHEN lev IS NULL THEN 1 ELSE sqrt(m / {n}.0 * (1 - m / {n}.0)) END) r FROM sums JOIN spread USING (o))
        SELECT c, lev, i, abs(r) * sqrt({n - 2} / greatest(1 - r * r, 1e-12)) t FROM r WHERE r IS NOT NULL;
      CREATE TEMP TABLE highest AS SELECT i, max(t) t FROM scored WHERE i > 0 GROUP BY i;
      CREATE TEMP TABLE best AS SELECT c, max(t) t FROM scored WHERE i = 0 GROUP BY c ORDER BY t DESC, c LIMIT {KEPT};
      SELECT (SELECT count(DISTINCT c) FROM scored) searched, (SELECT quantile_cont(t, 0.95) FROM highest) cut, (SELECT sd FROM spread WHERE o = 0) sd, (SELECT list(DISTINCT c ORDER BY c) FROM cell WHERE seldom) seldom,
        (SELECT list(c ORDER BY c) FROM (SELECT c, {", ".join(f"avg((lev = l{b})::INT) a{b}" for b in range(1, ROUND + 1))} FROM (SELECT c, lev, {", ".join(f"lag(lev, {b}) OVER one l{b}" for b in range(1, ROUND + 1))}
          FROM cell WHERE lev IS NOT NULL AND NOT seldom AND pos < 400 WINDOW one AS (PARTITION BY c ORDER BY pos)) GROUP BY c) WHERE greatest({", ".join(f"a{b}" for b in range(2, ROUND + 1))}) >= greatest(0.9, a1 + 0.1)) rounds;
      SELECT c, lev, t, (1 + (SELECT count(*) FROM highest h WHERE h.t >= s.t)) / {len(offsets)}.0::DOUBLE p FROM scored s WHERE i = 0 AND c IN (SELECT c FROM best);
      SELECT c, lev, count(*) n, avg(y)::DOUBLE mean, avg(v)::DOUBLE v, coalesce(var_samp(v), 0)::DOUBLE var, stddev_samp(v)::DOUBLE sv, stddev_samp(x)::DOUBLE sx, CASE WHEN min(x) < max(x) THEN corr(v, x) END r
        FROM cell JOIN line USING (o, u) JOIN unit USING (u) WHERE c IN (SELECT c FROM best) AND (lev IS NOT NULL OR x IS NOT NULL) GROUP BY 1, 2;
      WITH top AS (SELECT c, arg_max(lev, t) lev FROM scored WHERE i = 0 AND lev IS NOT NULL AND c IN (SELECT c FROM best) GROUP BY c), flag AS (SELECT c, u FROM cell JOIN top USING (c, lev)),
          size AS (SELECT c, count(*) n FROM flag GROUP BY c)
        SELECT a.c a, b.c b FROM size a JOIN size b ON a.c <> b.c LEFT JOIN (SELECT a.c ac, b.c bc, count(*) ab FROM flag a JOIN flag b USING (u) GROUP BY 1, 2) ON ac = a.c AND bc = b.c
          WHERE abs({n}.0 * coalesce(ab, 0) - a.n * b.n) >= {ALIKE} * sqrt(a.n * ({n}.0 - a.n) * b.n * ({n} - b.n)) ORDER BY 1, 2;""")
    about, scored, levels, twins = ask(sql)[-4:]
    return _result(n, counted, every, about[0], scored, levels, twins)


def _parts(names: list[str]) -> list[list[int]]:
    """The places of the columns, in groups that fit into one SQL statement."""
    found, size = [[]], 0
    for i, c in enumerate(names):
        size += len(c.encode()) + 120
        if size > 40_000 and found[-1]:
            found.append([])
            size = 0
        found[-1].append(i)
    return [f for f in found if f]


def _result(n: int, of: int, every: list[str], about: dict, scored: list[dict], levels: list[dict], twins: list[dict]) -> Result:
    said = {(r["c"], r["lev"]): (r["t"], r["p"]) for r in scored}
    finds = {}
    for c in {r["c"] for r in scored}:
        mine = [r for r in levels if r["c"] == c]
        if mine[0]["lev"] is None:
            r = mine[0]
            t, p = said[c, None]
            finds[c] = Find(every[c], p, t, [], line=stats.line(r["n"], r["sx"], r["sv"], r["r"]) if r["r"] is not None and r["sx"] and r["sv"] else None)
            continue
        tools = [Tool(r["lev"], r["n"], r["mean"], r["v"] * n / (n - r["n"]), *said[c, r["lev"]]) for r in mine if (c, r["lev"]) in said]
        tools.sort(key=lambda t: (-round(t.score, 6), t.units))  # of two alone, the one with fewer batches is the odd one
        groups = {r["lev"]: (r["n"], r["v"], r["var"]) for r in mine if r["n"] >= FEW}
        finds[c] = Find(every[c], tools[0].p, tools[0].score, tools, test=stats.welch(groups) if len(groups) > 1 else None)
    for t in twins:
        if t["a"] in finds:
            finds[t["a"]].same.append(every[t["b"]])
    found = {}
    for f in sorted(finds.values(), key=lambda f: (-f.score, f.column)):
        found.setdefault(f.column, f)  # press 1 to 5 was searched as tools and as a number
    cut = about["cut"] or 0.0
    return Result(n, about["searched"], list(found.values()), [every[c] for c in about["seldom"] or []], cut / math.sqrt(n - 2 + cut * cut) * (about["sd"] or 0) / math.sqrt(0.25 * 0.75),
                  of, [every[c] for c in about["rounds"] or []])
