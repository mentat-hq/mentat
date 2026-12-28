"""Which step, tool or number goes with a measurement: the first round of "why is this going bad?" and "what is related to it?".

Batches made one after another resemble each other, so a tool that happened to run in a bad week looks guilty. Two things
guard against that. Every batch is held against the ones around it, in the order of that step's own date. And the results
are shifted along the calendar SHIFTS times: a find counts only if fewer than 5% of the shifts give one as strong, over all
columns at once. A few wild readings would hide everything else, so they count as CLIP spreads and no more. Which tool they
come from is a search of its own, and each of the two then gets 2.5%. They can all lie in one bad stretch, so that search
also has to stand out when the readings are shuffled within stretches of STRETCH batches. tests/test_erg_search.py checks it, bench/erg/search_check.py counts false alarms and misses.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from . import duck, stats
from .columns import HUGE, UNIT
from .layout import ROLE, Layout, key, words

SHIFTS = 300
NEAR = 10  # batches before and after that one is held against
LEAST = 60  # batches, to search at all
FEW = 3  # batches on a tool, to judge it
TURNS = 20  # changes of tool along the way: with fewer it can't be told from time
MOST = 20_000  # batches for the search; from more one is drawn out of every k
CELLS = 2_500_000  # batches times columns, about a minute: with over 125 columns fewer batches
ORDERS = 500_000  # batches times dates to go by
ROUND = 20  # tools that take turns: with more, fewer than 5% of the shifts look the same
ALIKE = 0.85  # correlation from which two tools ran the same batches
SAME = 0.9  # and from which two numbers say the same, or one drives the other
CLIP = 3  # spreads from the batches around, and a reading counts as no more than that
FAR = 5  # spreads, and it is a wild one
STRETCH = 40
STEADY = 0.99  # correlation of a number with the place along the way
WILD = 5  # wild ones, to look for where they come from
NOTHING = 2.6  # a score that chance gives one time in a hundred
KEPT = 12  # steps to say more about, and as many numbers
EMPTY = "(empty)"


_PLAIN = {"mean", "avg", "average", "median", "max", "min", "std", "value", "val", "meas", "measured", "measurement", "result", "reading"}


@dataclass
class Tool:
    name: str
    units: int
    mean: float
    gap: float  # to the others around the same time; its wild readings count as CLIP of its own spreads, or one of them would turn it round
    far: int  # of its batches, those that lie FAR from the ones around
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
    maybe: list[str] = field(default_factory=list)  # stronger finds that explain a part of it, and maybe all
    odd: Tool | None = None  # the tool with more far readings than the others, also where the usual level is the finding
    wild: bool = False  # the tool has more far readings than the others; else its usual level is off
    behind: str = ""  # the stronger find that explains this one: with it and the others in `held` fixed nothing is left
    held: list[str] = field(default_factory=list)  # what else was held fixed for `behind`
    units: int = 0  # for a number: batches where it is filled
    near: float = 0.0  # correlation of a number that nearly is the measurement: the same reading twice, or the main driver


@dataclass
class Result:
    units: int
    searched: int  # columns
    shifts: int  # tries with the calendar shifted
    finds: list[Find]  # the strongest first, the clear ones and the best of the rest
    turns: list[str]  # columns that change too seldom to be told from time
    visible: float  # the gap from which a tool with a quarter of the batches is found nine times in ten
    of: int  # batches in all; more than `units` if only one out of every k was taken
    far: int  # batches that lie FAR from the ones around them
    copies: list[tuple[str, float]]  # numbers that are the measurement again, with their correlation: no finds
    rounds: list[str]  # steps whose tools take turns so evenly (1, 2, 3, 1, 2, 3) that a shifted calendar looks the same: a cause there can be missed
    steady: list[str]  # numbers that go up or down all along, so that nothing tells them from time
    same: bool  # the measurement never changes
    undated: int  # batches without the row's date, where others have one: they stand behind the one before them in the file

    def clear(self) -> list[Find]:
        return [f for f in self.finds if f.p < stats.LIMIT and not f.behind]


def search(rows: str, layout: Layout, y: str, ask: Callable, leave: tuple[str, ...] = ()) -> Result | None:
    """Looks through all steps and numbers of `rows`, an SQL source. None if there are too few batches. `leave` names columns to leave out."""
    steps = [c for c in [*layout.steps, *layout.coded] if c not in (y, *leave, *layout.split)]
    every = steps + [c for c in layout.numbers if c not in (y, *leave)]
    one = duck.name(layout.unit) if layout.unit else "row_number() OVER ()"
    counted = ask(f"SELECT count(DISTINCT k) n FROM (SELECT {one} k, {sane(y)} y FROM {rows}) WHERE y IS NOT NULL")[0][0]["n"]
    dates = list(dict.fromkeys(layout.dates[c] for c in every if c in layout.dates))
    thin = max(1, -(-counted // min(MOST, max(1000, min(CELLS // max(1, len(every)), ORDERS // (len(dates) + 1))))))
    n = -(-counted // thin)
    if n < LEAST or not every:
        return None
    offsets = [0, *random.Random(1).sample(range(NEAR, n - NEAR), min(SHIFTS, n - 2 * NEAR))]
    of = {c: dates.index(layout.dates[c]) + 1 if c in layout.dates else 0 for c in every}  # the order a column goes by, 0 is that of the row
    row = duck.name(layout.dates.get(y) or layout.row_date) if layout.dates.get(y) or layout.row_date else "NULL::TIMESTAMP"
    sql = [f"""CREATE TEMP TABLE unit AS SELECT k, y, day, undated, (place // {thin})::INT u FROM (SELECT *, row_number() OVER (ORDER BY day, begun) - 1 place FROM
      (SELECT day IS NULL undated, * REPLACE (coalesce(day, last_value(day IGNORE NULLS) OVER (ORDER BY begun), first_value(day IGNORE NULLS) OVER (ORDER BY begun ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING)) AS day) FROM (SELECT k, avg(y)::DOUBLE y, min(day) AS day, min(num) AS begun FROM (SELECT {one} k, {sane(y)} y, {row} AS day, row_number() OVER () AS num FROM {rows}) WHERE y IS NOT NULL AND k IS NOT NULL GROUP BY k))) WHERE {drawn('place', str(thin), str(counted))};
      CREATE TEMP TABLE path AS SELECT 0 o, u, u pos FROM unit;
      CREATE TEMP TABLE told (c INT, o INT, u INT, lev VARCHAR, x DOUBLE);"""]
    for some in _parts(dates):
        cells, part = ", ".join(f"{duck.name(dates[i])} d{i}" for i in some), ", ".join(f"min(d{i}) d{i}" for i in some)
        # a batch without a date for the step stands right behind the one before it: the row's own clock may be weeks off
        sql.append(f"""INSERT INTO path SELECT o, u, row_number() OVER (PARTITION BY o ORDER BY d, u) - 1 FROM (SELECT o, u, coalesce(last_value(d IGNORE NULLS) OVER
          (PARTITION BY o ORDER BY u), first_value(d IGNORE NULLS) OVER (PARTITION BY o ORDER BY u ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING)) d FROM (SELECT u, unnest([{", ".join(f"{{o: {i + 1}, d: d{i}::TIMESTAMP}}" for i in some)}], recursive := true) FROM (SELECT k, {part} FROM (SELECT {one} k, {cells} FROM {rows}) GROUP BY k) JOIN unit USING (k)));""")
    for some in _parts(every):
        inner = ", ".join(f"{duck.name(every[i]) if i < len(steps) else sane(every[i])} c{i}" for i in some)
        part = ", ".join(f"min(CAST(c{i} AS VARCHAR)) c{i}" if i < len(steps) else f"avg(c{i})::DOUBLE c{i}" for i in some)
        cells = ", ".join(f"{{c: {i}, o: {of[every[i]]}, lev: {f'coalesce(c{i}, {duck.text(EMPTY)})' if i < len(steps) else 'NULL::VARCHAR'}, x: {'NULL::DOUBLE' if i < len(steps) else f'c{i}'}}}" for i in some)
        sql.append(f"INSERT INTO told SELECT c, o, u, lev, x FROM (SELECT u, unnest([{cells}], recursive := true) FROM (SELECT k, {part} FROM (SELECT {one} k, {inner} FROM {rows}) GROUP BY k) JOIN unit USING (k));")
    about = f"PRECEDING AND {NEAR} FOLLOWING EXCLUDE CURRENT ROW"
    sums, shifts = ", ".join(f"sum(w * s{i})" for i in range(len(offsets))), ", ".join(f"vs[(pos + {off}) % {n} + 1] s{i}" for i, off in enumerate(offsets))
    twice = ", ".join(f"({i}, {every.index(c)})" for i, c in enumerate(every) if every.index(c) != i) or "(-1, -1)"  # press 1 to 5 is searched as tools and as a number
    kin = ", ".join(str(i) for i, c in enumerate(every) if _again(y, c)) or "-1"
    mixed = ", ".join(["vs[pos + 1] s0", *(f"vs[ps[{i}]] s{i}" for i in range(1, len(offsets)))])
    sql.append(f"""CREATE TEMP TABLE raw AS SELECT o, u, pos, y - median(y) OVER (PARTITION BY o ORDER BY pos ROWS BETWEEN {NEAR} {about}) d FROM path JOIN unit USING (u);
      CREATE TEMP TABLE line AS SELECT o, u, pos, d, wide, far, v - avg(v) OVER (PARTITION BY o) v, f - avg(f) OVER (PARTITION BY o) f FROM
        (SELECT * EXCLUDE (v), v - coalesce(avg(v) OVER near, 0) v, far::INT - coalesce(avg(far::INT) OVER near, 0) f FROM (SELECT o, u, pos, d, wide, wide > 0 AND abs(d - middle) > {FAR / CLIP} * wide far, CASE WHEN wide > 0 THEN least(greatest(d, middle - wide), middle + wide) ELSE d END v
         FROM raw JOIN (SELECT o, median(d) middle, {_wide('d')} wide FROM raw GROUP BY o) USING (o)) WINDOW near AS (PARTITION BY o ORDER BY pos ROWS BETWEEN {NEAR} {about}));
      CREATE TEMP TABLE spread AS SELECT 0 kind, o, stddev_pop(v) sd FROM line GROUP BY o UNION ALL SELECT unnest([1, 2]), o, stddev_pop(f) FROM line GROUP BY o HAVING sum(far::INT) >= {WILD};
      CREATE TEMP TABLE cell AS SELECT *, sum(turn) OVER (PARTITION BY c) < {TURNS} seldom FROM (SELECT c, o, u, pos, lev, x, e,
          CASE WHEN lev IS NOT NULL THEN 1 ELSE coalesce((place - avg(place) OVER one) / nullif(stddev_pop(place) OVER one * sqrt(count(x) OVER one / {n}.0), 0), 0) END w,
          CASE WHEN lev IS NULL THEN {TURNS} ELSE (lev <> lag(lev) OVER (PARTITION BY c ORDER BY pos))::INT END turn
        FROM (SELECT *, NULL::DOUBLE e, NULL::BIGINT place FROM told JOIN path USING (o, u) WHERE lev IS NOT NULL UNION ALL SELECT *, CASE WHEN x IS NOT NULL THEN rank() OVER (PARTITION BY c ORDER BY e) END
          FROM (SELECT *, x - coalesce(median(x) OVER (PARTITION BY c ORDER BY pos ROWS BETWEEN {NEAR} {about}), x) e FROM told JOIN path USING (o, u) WHERE lev IS NULL)) WINDOW one AS (PARTITION BY c));
      CREATE TEMP TABLE shifted AS SELECT 0 kind, o, u, {shifts} FROM line JOIN (SELECT o, list(v ORDER BY pos) vs FROM line GROUP BY o) USING (o);
      INSERT INTO shifted SELECT 1, o, u, {shifts} FROM line JOIN (SELECT o, list(f ORDER BY pos) vs FROM line GROUP BY o HAVING sum(far::INT) >= {WILD}) USING (o);
      INSERT INTO shifted SELECT 2, o, u, {mixed} FROM line JOIN (SELECT o, list(f ORDER BY pos) vs FROM line GROUP BY o HAVING sum(far::INT) >= {WILD}) USING (o)
        JOIN (SELECT pos, list(p + 1 ORDER BY i) ps FROM (SELECT i, p, row_number() OVER (PARTITION BY i ORDER BY p // {STRETCH}, hash(p, i)) - 1 pos FROM range({n}) a(p), range({len(offsets) - 1}) b(i)
          WHERE (SELECT count(*) FROM spread WHERE kind = 1) > 0) GROUP BY pos) USING (pos);
      CREATE TEMP TABLE scored AS WITH sums AS (SELECT kind, c, lev, any_value(o) o, count(*) m, [{sums}] s FROM cell JOIN shifted USING (o, u) WHERE NOT seldom AND (kind = 0 OR lev IS NOT NULL)
            GROUP BY kind, c, lev HAVING lev IS NULL OR m BETWEEN {FEW} AND {n - FEW}),
          r AS (SELECT kind, c, lev, unnest(range({len(offsets)})) i, unnest(s) / ({n} * nullif(sd, 0) * CASE WHEN lev IS NULL THEN 1 ELSE sqrt(m / {n}.0 * (1 - m / {n}.0)) END) r FROM sums JOIN spread USING (kind, o))
        SELECT kind, c, lev, i, abs(r) * sqrt({n - 2} / greatest(1 - r * r, 1e-12)) t FROM r WHERE r IS NOT NULL AND (kind = 0 OR r > 0);
      CREATE TEMP TABLE highest AS SELECT kind, i, max(t) t FROM scored WHERE i > 0 GROUP BY kind, i;
      CREATE TEMP TABLE first AS SELECT c, max(t) t FROM scored WHERE i = 0 GROUP BY c;
      CREATE TEMP TABLE led AS SELECT c FROM first WHERE c >= {len(steps)} ORDER BY t DESC, c LIMIT {5 * KEPT};
      CREATE TEMP TABLE tame AS SELECT c, o, u, x, CASE WHEN wide > 0 AND abs(e - middle) > wide THEN NULL ELSE e END e FROM cell JOIN
          (SELECT c, median(e) middle, greatest({_wide('e')}, CASE WHEN mad(e) = 0 THEN quantile_cont(abs(e), 0.97) END) wide FROM cell WHERE lev IS NULL AND c IN (FROM led) GROUP BY c) USING (c) WHERE lev IS NULL;
      CREATE TEMP TABLE close AS SELECT c, coalesce(CASE WHEN min(x) < max(x) AND min(y) < max(y) THEN corr(y, x) END, 0) whole, coalesce(CASE WHEN min(e) < max(e) AND min(v) < max(v) THEN corr(v, e) END, 0) own FROM tame JOIN line USING (o, u) JOIN unit USING (u) WHERE x IS NOT NULL GROUP BY c;
      CREATE TEMP TABLE copy AS SELECT c, CASE WHEN 1 - whole * whole < 1e-4 THEN whole ELSE own END r FROM close WHERE 1 - whole * whole < 1e-4 OR abs(own) >= {SAME} AND c IN ({kin});
      CREATE TEMP TABLE best AS SELECT c FROM first WHERE (c < {len(steps)} OR c IN (FROM led)) AND c NOT IN (SELECT c FROM copy) AND c NOT IN (SELECT a FROM (VALUES {twice}) two(b, a) JOIN copy ON c = b)
        QUALIFY row_number() OVER (PARTITION BY c < {len(steps)} ORDER BY t DESC, c) <= {KEPT};
      CREATE TEMP TABLE bent AS WITH loose AS (SELECT o, greatest(any_value(wide), quantile_cont(abs(d), 0.97)) reach FROM line GROUP BY o),
          seen AS (SELECT c, u, e, d, least(greatest(d, -reach), reach) l FROM tame JOIN line USING (o, u) JOIN loose USING (o) WHERE e IS NOT NULL AND c IN (FROM best)),
          rest AS (SELECT c, u, coalesce(slope, 0) * e course, d - course r FROM seen JOIN (SELECT c, CASE WHEN min(e) < max(e) THEN covar_pop(l, e) / var_pop(e) END slope FROM seen GROUP BY c) USING (c))
        SELECT c, u, course + CASE WHEN wide > 0 THEN least(greatest(r, middle - wide), middle + wide) ELSE r END g FROM rest JOIN (SELECT c, median(r) middle, {_wide('r')} wide FROM rest GROUP BY c) USING (c);
      CREATE TEMP TABLE mild AS SELECT c, u, CASE WHEN own_wide > 0 THEN least(greatest(d, middle - own_wide), middle + own_wide) ELSE d END d FROM cell JOIN line USING (o, u) JOIN
          (SELECT c, lev, median(d) middle, greatest(any_value(line.wide), {CLIP} * 1.4826 * mad(d), CASE WHEN count(*) >= 20 THEN {CLIP} * (quantile_cont(d, 0.8) - quantile_cont(d, 0.2)) / 1.68 END) own_wide FROM cell JOIN line USING (o, u) WHERE lev IS NOT NULL AND c IN (FROM best) GROUP BY c, lev) USING (c, lev);
      CREATE TEMP TABLE said AS SELECT kind, c, lev, t, least(1, (SELECT least(2, count(DISTINCT kind)) FROM highest) * (1 + (SELECT greatest(count(*) FILTER (h.kind = s.kind), count(*) FILTER (h.kind = 2 * s.kind AND s.kind > 0)) FROM highest h WHERE h.t >= s.t)) / {len(offsets)}.0)::DOUBLE p FROM scored s WHERE i = 0 AND kind < 2 AND c IN (SELECT c FROM best);
      CREATE TEMP TABLE term AS SELECT *, row_number() OVER (ORDER BY c, lev) id FROM (SELECT c, lev, row_number() OVER (PARTITION BY c ORDER BY t DESC, lev) = 1 top FROM said WHERE kind = 0 QUALIFY top OR p < {stats.LIMIT});
      CREATE TEMP TABLE held AS SELECT id, u, w FROM cell JOIN term ON cell.c = term.c AND cell.lev IS NOT DISTINCT FROM term.lev;
      SELECT (SELECT list(DISTINCT c) FROM scored WHERE t > 0) searched, (SELECT [quantile_cont(t, {1 - stats.LIMIT}), quantile_cont(t, {1 - stats.LIMIT / 2})][(SELECT least(2, count(DISTINCT kind)) FROM highest)] FROM highest WHERE kind = 0) cut, (SELECT sd FROM spread WHERE o = 0 AND kind = 0) sd,
        (SELECT list(DISTINCT c ORDER BY c) FROM cell WHERE seldom) seldom, (SELECT sum(far::INT)::INT FROM line WHERE o = 0) far, (SELECT list([c, r] ORDER BY abs(r) DESC, c) FROM copy) copies,
        (SELECT list(c ORDER BY c) FROM (SELECT c FROM cell WHERE lev IS NULL AND x IS NOT NULL GROUP BY c HAVING count(*) >= {LEAST} AND min(x) < max(x) AND abs(corr(x, pos)) >= {STEADY})) steady, (SELECT count(*) FILTER (undated) % count(*) FROM unit)::INT undated,
        (SELECT list(c ORDER BY c) FROM (SELECT c, {", ".join(f"avg((lev = l{b})::INT) a{b}" for b in range(1, ROUND + 1))} FROM (SELECT c, lev, {", ".join(f"lag(lev, {b}) OVER one l{b}" for b in range(1, ROUND + 1))}
          FROM cell WHERE lev IS NOT NULL AND NOT seldom AND pos < 400 WINDOW one AS (PARTITION BY c ORDER BY pos)) GROUP BY c) WHERE greatest({", ".join(f"a{b}" for b in range(2, ROUND + 1))}) >= greatest(0.9, a1 + 0.1)) rounds;
      SELECT * FROM said;
      SELECT c, lev, count(*) n, avg(y)::DOUBLE mean, avg(mild.d)::DOUBLE v, coalesce(var_samp(mild.d), 0)::DOUBLE var, avg(line.v)::DOUBLE lean, stddev_samp(g)::DOUBLE sv, stddev_samp(tame.e)::DOUBLE sx, CASE WHEN min(tame.e) < max(tame.e) AND min(g) < max(g) THEN corr(g, tame.e) END r, sum(line.v * w) ranks, count(tame.e) m, sum(far::INT)::INT far, any_value(own) own
        FROM cell JOIN line USING (o, u) JOIN unit USING (u) LEFT JOIN close USING (c) LEFT JOIN tame USING (c, u) LEFT JOIN mild USING (c, u) LEFT JOIN bent USING (c, u) WHERE c IN (SELECT c FROM best) AND (lev IS NOT NULL OR cell.x IS NOT NULL) GROUP BY 1, 2;
      SELECT id, term.c, term.lev, top, any_value(o) o, sum(w)::DOUBLE / {n} mean FROM term JOIN cell ON cell.c = term.c AND cell.lev IS NOT DISTINCT FROM term.lev GROUP BY ALL ORDER BY id;
      SELECT a.id a, b.id b, sum(a.w * b.w)::DOUBLE / {n} s FROM held a JOIN held b USING (u) WHERE a.id <= b.id GROUP BY 1, 2;
      SELECT id, o, sum(w * v)::DOUBLE / {n} s, any_value(sd) sd FROM held JOIN line USING (u) JOIN spread USING (o) WHERE kind = 0 GROUP BY 1, 2;""")
    return _result(n, counted, len(offsets) - 1, every, *ask(sql)[-6:])


def sane(column: str) -> str:
    """A number as SQL. One 1e308 leaves no mean and no spread, so it counts as empty."""
    return f"CASE WHEN abs({duck.name(column)}) < {HUGE!r} THEN {duck.name(column)} END"


def drawn(place: str, thin: str, of: str) -> str:
    """One batch out of every `thin`, as SQL. Always the first one would be the same chamber each time, where two take turns."""
    return f"{place} % {thin} = (hash({place} // {thin}) % least({thin}, {of} - {place} // {thin} * {thin})::UBIGINT)::BIGINT"


def _wide(d: str) -> str:
    """CLIP spreads, as SQL. Where nearly all are equal, a usual one of the others counts as the spread."""
    return f"{CLIP} * coalesce(nullif(1.4826 * mad({d}), 0), nullif((quantile_cont({d}, 0.9) - quantile_cont({d}, 0.1)) / 2.56, 0), median(abs({d})) FILTER ({d} <> 0))"


def _line(r: dict) -> stats.Line | None:
    """None if there are too few values, or if the ranks, which the score goes by, say the other direction."""
    if r["m"] < 3 or r["r"] is None or not r["sx"] or not r["sv"] or r["r"] * r["ranks"] <= 0:
        return None
    return stats.line(r["m"], r["sx"], r["sv"], r["r"])


def _about(name: str) -> set[str]:
    """What is measured: hardness_kg and "mean hardness" are hardness, but zone 2 isn't zone 3 and a target is a number of its own.
    So is a temp_chamber beside a temp."""
    said = {w for w in key(name)[0] if w not in _PLAIN and not UNIT.fullmatch(w)}
    return said | set(words(name)) & ROLE if any(not w.isdigit() for w in said) else set()


def _again(a: str, b: str) -> bool:
    """Whether two columns measure the same by their names. "hardness in" may be hardness in inches, but temp_in is no copy of temp_out."""
    return bool(_about(a)) and _about(a) == _about(b) and {key(a)[1], key(b)[1]} != {"start", "end"}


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


def _result(n: int, of: int, shifts: int, every: list[str], about: list[dict], scored: list[dict], levels: list[dict], terms: list[dict], pairs: list[dict], hits: list[dict]) -> Result:
    about, said = about[0], {(r["kind"], r["c"], r["lev"]): (r["t"], r["p"]) for r in scored}
    cut, finds = about["cut"] or 0.0, {}
    for c in {r["c"] for r in scored}:
        if not (mine := [r for r in levels if r["c"] == c]):  # a number that is empty wherever the measurement is filled
            continue
        if mine[0]["lev"] is None:
            r = mine[0]
            t, p = said[0, c, None]
            finds[c] = Find(every[c], p, t, [], line=_line(r), units=r["n"], near=r["own"] if abs(r["own"] or 0) >= SAME else 0.0)
            continue
        middle = math.fsum(r["n"] * r["v"] for r in mine) / sum(r["n"] for r in mine)
        mine = [r | {"v": r["v"] - middle if (r["v"] - middle) * r["lean"] >= 0 else r["lean"]} for r in mine]  # the score goes by `lean`, so that says the direction
        kinds = [k for k in (0, 1) if any((k, c, r["lev"]) in said for r in mine)]
        kind = min(kinds, key=lambda k: (min(p for (a, b, _), (_, p) in said.items() if (a, b) == (k, c)), k))
        by = {k: sorted((Tool(r["lev"], r["n"], r["mean"], r["v"] * n / (n - r["n"]), r["far"], *said[k, c, r["lev"]]) for r in mine if (k, c, r["lev"]) in said),
                        key=lambda t: (-round(t.score, 6), t.units)) for k in kinds}  # of two alone, the one with fewer batches is the odd one
        tools = by[kind]
        groups = {r["lev"]: (r["n"], r["v"], r["var"]) for r in mine if r["n"] >= FEW}
        finds[c] = Find(every[c], tools[0].p, tools[0].score, tools, test=stats.welch(groups) if len(groups) > 1 and kind == 0 else None, wild=kind == 1, odd=by[1][0] if 1 in by and by[1][0].p < stats.LIMIT else None)
    order = sorted(finds, key=lambda c: (finds[c].p >= stats.LIMIT, -finds[c].score, every[c], c))
    _hold(n, cut, every, finds, order, terms, pairs, hits)
    found = {}
    for c in order:
        if every[c] not in found or found[every[c]].behind and not finds[c].behind:  # press 1 to 5 was searched as tools and as a number
            found[every[c]] = finds[c]
    return Result(n, len({every[c] for c in about["searched"] or []}), shifts, list(found.values()), list(dict.fromkeys(every[c] for c in about["seldom"] or [])), 1.5 * cut / math.sqrt(n - 2 + cut * cut) * (about["sd"] or 0) / math.sqrt(0.25 * 0.75),
                  of, about["far"] or 0, [(every[int(c)], r) for c, r in about["copies"] or []], [every[c] for c in about["rounds"] or []],
                  [every[c] for c in about["steady"] or [] if c not in finds or finds[c].p >= stats.LIMIT], not about["sd"], about["undated"])


def _hold(n: int, cut: float, every: list[str], finds: dict[int, Find], order: list[int], terms: list[dict], pairs: list[dict], hits: list[dict]) -> None:
    """Which finds go with the same batches, and which only follow another one: a rack that got most lots of a bad coater looks bad too.
    Each is asked with the other held fixed, both ways and by both calendars, since the innocent one can have the quieter calendar and lead."""
    mean = {t["id"]: t["mean"] for t in terms}
    both = {(r[a], r[b]): r["s"] - mean[r["a"]] * mean[r["b"]] for r in pairs for a, b in ("ab", "ba")}
    both = {(a, b): both.get((a, b), -mean[a] * mean[b]) for a in mean for b in mean}  # two tools that never met
    along, spread = {(r["id"], r["o"]): r["s"] for r in hits}, {r["o"]: r["sd"] ** 2 for r in hits}
    top = {t["c"]: t for t in terms if t["top"] and t["c"] in finds}

    def alike(a: dict, b: dict) -> float:
        return abs(both[a["id"], b["id"]]) / math.sqrt(both[a["id"], a["id"]] * both[b["id"], b["id"]] or 1)

    def alone(one: dict, fixed: list[dict], calendars: set[int]) -> float:
        """What is left of one find's score with others held fixed."""
        r = max(abs(_left([t["id"] for t in fixed], one["id"], both, {t: along[t, o] for t in mean}, spread[o])) for o in calendars)
        return r * math.sqrt((n - 2) / max(1 - r * r, 1e-12))
    held: dict[int, list[dict]] = {}
    for c in order:
        f, mine = finds[c], top.get(c)
        if not mine:
            continue
        for other, t in top.items():
            if every[other] != f.column and alike(mine, t) >= (ALIKE if mine["lev"] is not None and t["lev"] is not None else SAME):
                f.same.append(every[other])
        if f.p >= stats.LIMIT or f.wild:
            continue
        said = {t.name for t in f.tools if t.p < stats.LIMIT}
        terms_of = [t for t in terms if t["c"] == c and (t["lev"] is None or t["lev"] in said)]
        others = {h: ts for h, ts in held.items() if every[h] != f.column}
        if others and not set(f.same) & {every[h] for h in others}:
            near = max(others, key=lambda h: alike(top[h], mine))
            calendars = {mine["o"], top[near]["o"]}
            left = alone(mine, [t for ts in others.values() for t in ts], calendars)
            back = alone(top[near], [t for h, ts in others.items() if h != near and every[h] not in finds[near].same for t in ts] + terms_of, calendars)
            if left < NOTHING <= back:
                f.behind, f.held = every[near], [every[h] for h in others if h != near]
                continue
            if back < NOTHING <= left:
                finds[near].behind, finds[near].held = f.column, [every[h] for h in others if h != near and every[h] not in finds[near].same]
                del held[near]
            elif min(left, back) < cut and alike(top[near], mine) > 0.3:
                f.maybe.append(every[near])
        held[c] = terms_of


def _left(held: list[int], one: int, both: dict, along: dict, spread: float) -> float:
    """The correlation of `one` with the measurement that is left when all of `held` are held fixed: each is taken out of the rest in turn."""
    names = [*held, one]
    s = {(a, b): both[a, b] for a in names for b in names}
    v, first = {a: along[a] for a in names}, both[one, one]
    for i, h in enumerate(held):
        if s[h, h] <= 1e-6 * both[h, h]:  # all tools of a step together say nothing new
            continue
        rest, share = names[i + 1:], {a: s[a, h] / s[h, h] for a in names[i + 1:]}
        spread -= v[h] ** 2 / s[h, h]
        v |= {a: v[a] - share[a] * v[h] for a in rest}
        s |= {(a, b): s[a, b] - share[a] * s[b, h] for a in rest for b in rest}
    return v[one] / math.sqrt(s[one, one] * spread) if s[one, one] > 0.01 * first and spread > 0 else 0.0
