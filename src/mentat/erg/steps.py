"""The steps and formulas of a mentat file as SQL for DuckDB, one view after another: s0 is the source, s1 the rows after the first step, and so on.

It walks the file as the check does, so a step can't mean one thing there and another here. Times with a zone are kept as moments
(TIMESTAMP WITH TIME ZONE) and only looked at on the file's own clock. An empty value stays empty."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import duck, formula, spec
from .analysis import Origin, Walk
from .columns import Column
from .formula import MARK, NUMBER, TEXT, TRUTH, Node, Type

LONGEST = 60_000  # letters of one formula as SQL
STATS = {"count": "count(*)", "sum": "fsum({})", "mean": "favg({})", "median": "median({})", "min": "min({})", "max": "max({})", "sd": "stddev_samp({})"}
STOP = "mentat stops at"  # how the error of a check begins that a step has to pass
ZONED = ("time", "zone")


@dataclass
class Work:
    """What has to be asked for one table, each part one statement."""
    parts: list[str] = field(default_factory=list)
    last: int = 0  # number of the view with the finished rows
    unfit: str = ""  # why it can't be worked out with the inputs as they are


def view(table: str) -> str:
    """The name under which a step finds another table."""
    return f"t_{table}"


def clock(x: str, zone: str) -> str:
    """A moment as the clocks in this zone show it."""
    return f"timezone({duck.text(zone)}, {x})"


def names(columns: list[str], of: str = "") -> str:
    return ", ".join(of + duck.name(c) for c in columns)


class Steps(Walk):
    """The file with its inputs filled in. work: for each table what to ask; `values` has None for an input that means all."""

    def __init__(self, f: dict, values: dict[str, object]):
        self.values, self.zone, self.work = values, f.get("zone", "UTC"), {}
        super().__init__(f)

    def filled(self, value: object) -> object:
        return self.values[value[1:-1]] if isinstance(value, str) and MARK.fullmatch(value) else value

    def _table(self, name: str, t: dict) -> None:
        self.now = self.work[name] = Work()
        super()._table(name, t)

    # -- what is asked --
    def _view(self, sql: str) -> None:
        self.now.last += 1
        self.now.parts.append(f"CREATE TEMP VIEW s{self.now.last} AS {sql};")

    @property
    def _here(self) -> str:
        return f"s{self.now.last}"

    def _stop_if(self, step: str, count: str, why: str = "") -> None:
        """Ends the whole question at this step if the count is above 0, before a later part multiplies the rows."""
        self.now.parts.append(f"SELECT CASE WHEN n > 0 THEN error({duck.text(f'{STOP} {step} ')} || n || {duck.text(f' {why}' if why else '')}) END AS fine FROM ({count});")

    def _tell(self, step: str, **counts: str) -> None:
        self.now.parts.append(f"SELECT {duck.text(step)} AS step, {', '.join(f'({sql}) AS {n}' for n, sql in counts.items())};")

    # -- the steps --
    def _where(self, at: str, table: str, cols: dict[str, Origin], rows: list) -> None:
        super()._where(at, table, cols, rows)
        self.condition = self._condition(cols, [[c, op, self.filled(v)] for c, op, v in rows])

    def _condition(self, cols: dict[str, Origin], rows: list) -> tuple[str, str]:
        """The columns that it needs beside those of the rows, and the condition; empty if every input in it means all."""
        clocks, said = "", []
        for i, (c, op, v) in enumerate(rows):
            kind, name = self.kinds[cols[c]], c
            if v is None:
                continue
            if kind == ZONED:
                name = f"clock {i}"  # no column of a mentat file has a space in its name
                clocks += f", {clock(duck.name(c), self.zone)} AS {duck.name(name)}"
            empty, some = v == "" or op == "in" and "" in v, [x for x in v if x != ""] if op == "in" else v  # '' stands for an empty cell
            tests = [f"{duck.name(c)} IS {'NOT ' if op == '!=' else ''}NULL"] * empty
            if some or some == 0:
                tests.append(spec.rows([[name, op, some]], {name: Column(kind[0], False, 1, 0, "", "", None)}))
            said.append(" OR ".join(f"coalesce({t}, false)" for t in tests))
        return clocks, " AND ".join(f"({s})" for s in said)

    def _keep(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._keep(at, name, cols, s)
        self._filter(cols, s, "{}")

    def _leave_out(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._keep(at, name, cols, s)
        self._filter(cols, s, "NOT {}")

    def _filter(self, cols: dict, s: dict, which: str) -> None:
        clocks, condition = self.condition
        before = self._here
        which = which.format(f"coalesce({condition}, false)") if condition else "true"  # "all tools": nothing to go by, so nothing goes
        self._view(f"SELECT {names(cols)} FROM (SELECT *{clocks} FROM {before}) WHERE {which}")
        self._tell(s["id"], was=f"SELECT count(*) FROM {before}", now=f"SELECT count(*) FROM {self._here}")

    def _add(self, at: str, name: str, cols: dict, s: dict) -> None:
        kinds = {c: self.kinds[o] for c, o in cols.items()}
        super()._add(at, name, cols, s)
        node = formula.parse(s["as"], kinds, self.inputs)
        try:
            sql = Formula(self).sql(node)
        except formula.FormulaError as e:
            self.now.unfit = self.now.unfit or f"{s['id']}: {e}"
            return
        self._view(f"SELECT *, {f'CAST({sql} AS BIGINT)' if node.type == TRUTH else sql} AS {duck.name(s['column'])} FROM {self._here}")

    def _stat(self, stat: str, column: str) -> str:
        return STATS[stat].format(duck.name(column) if stat in ("min", "max") else f"CAST({duck.name(column)} AS DOUBLE)")

    def _group(self, at: str, name: str, cols: dict, s: dict) -> dict:
        out = super()._group(at, name, cols, s)
        found = [names(s["by"])] * bool(s["by"]) + [f"{self._stat(how[0], how[-1]) if how[0] != 'count' or len(how) == 1 else f'count(nullif(CAST({duck.name(how[1])} AS VARCHAR), {chr(39) * 2}))'} AS {duck.name(c)}" for c, how in s["columns"].items()]
        self._view(f"SELECT {', '.join(found)} FROM {self._here}" + (f" GROUP BY {names(s['by'])}" if s["by"] else ""))
        return out

    def _running(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._running(at, name, cols, s)
        self._stop_if(s["id"], f"SELECT count(*) n FROM (SELECT 1 FROM {self._here} GROUP BY {names([*s['within'], *s['along']])} HAVING count(*) > 1)")
        x = f"CAST({duck.name(s['of'])} AS DOUBLE)"
        within = f"PARTITION BY {names(s['within'])} " if s["within"] else ""
        over = (f"OVER ({within}ORDER BY {names(s['along'])} "
                f"ROWS BETWEEN {s['over'] - 1 if 'over' in s else 'UNBOUNDED'} PRECEDING AND CURRENT ROW)")
        sql = {"sum": f"sum({x}) {over}", "mean": f"avg({x}) {over}", "range": f"max({x}) {over} - min({x}) {over}"}[s["how"]]
        if "over" in s:  # only over as many values as were asked for
            sql = f"CASE WHEN count({x}) {over} = {s['over']} THEN {sql} END"
        self._view(f"SELECT *, {sql} AS {duck.name(s['column'])} FROM {self._here}")

    def _last(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._last(at, name, cols, s)
        n, of, before = self.filled(s["n"]), names(s["of"]), self._here
        if n is None:
            return
        if n != int(n) or not 1 <= n <= 1e9:
            self.now.unfit = self.now.unfit or f"{s['id']}: the last {n:g} can't be kept. It takes a whole number from 1 on."
            return
        some = " AND ".join(f"{duck.name(c)} IS NOT NULL" for c in s["of"])
        self._view(f"SELECT * FROM {before} WHERE ({of}) IN (SELECT ({of}) FROM {before} WHERE {some} GROUP BY {of} ORDER BY max({duck.name(s['by'])}) DESC NULLS LAST, {of} LIMIT {int(n)})")
        places = f"SELECT max({duck.name(s['by'])}) m, row_number() OVER (ORDER BY max({duck.name(s['by'])}) DESC NULLS LAST, {of}) k FROM {before} WHERE {some} GROUP BY {of}"
        self._tell(s["id"], was=f"SELECT count(*) FROM {before}", now=f"SELECT count(*) FROM {self._here}",
                   tied=f"WITH g AS ({places}) SELECT count(*) FROM g WHERE k > {int(n)} AND m IS NOT DISTINCT FROM (SELECT m FROM g WHERE k = {int(n)})")

    def _join(self, at: str, name: str, cols: dict, s: dict) -> None:
        had = dict(cols)
        super()._join(at, name, cols, s)
        link, other, before = self.f["links"][s["link"]], view(s["with"]), self._here
        kinds = [self.kinds[had[c]] for c in link["columns"][name]]

        def keys(side: str, ignore: list[str]) -> list[str]:
            return [_key(f"{side}.{duck.name(c)}", kind, ignore) for c, kind in zip(link["columns"][name if side == "a" else s["with"]], kinds, strict=True)]

        def on(ignore: list[str]) -> str:
            return " AND ".join(f"{a} = {b}" for a, b in zip(keys("a", ignore), keys("b", ignore), strict=True))
        ignore, right = link.get("ignore", []), keys("b", link.get("ignore", []))
        self._stop_if(s["id"], f"SELECT count(*) n FROM (SELECT 1 FROM {other} b WHERE {' AND '.join(f'{k} IS NOT NULL' for k in right)} GROUP BY {', '.join(right)} HAVING count(*) > 1)")
        if nums := [(a, b) for a, b, kind in zip(keys("a", ignore), keys("b", ignore), kinds, strict=True) if kind == NUMBER]:
            rounded = " OR ".join(f"(typeof({a}) != typeof({b}) AND 'DOUBLE' IN (typeof({a}), typeof({b})) AND abs(CAST({a} AS DOUBLE)) >= 9007199254740992)" for a, b in nums)
            self._stop_if(s["id"], f"SELECT count(*) n FROM {before} a JOIN {other} b ON {on(ignore)} WHERE {rounded}", "round")
        counts = {"was": f"SELECT count(*) FROM {before}", "alone": f"SELECT count(*) FROM {before} a ANTI JOIN {other} b ON {on(ignore)}", "unused": f"SELECT count(*) FROM {other} b ANTI JOIN {before} a ON {on(ignore)}"}
        if TEXT in kinds and len(ignore) < 3:
            counts["loosely"] = f"SELECT count(*) FROM {before} a SEMI JOIN {other} b ON {on(['case', 'spaces', 'zeros'])}"
        self._tell(s["id"], **counts)
        self._view(f"SELECT {', '.join(['a.*', *([names(s['take'], 'b.')] if s['take'] else [])])} FROM {before} a {'LEFT' if s['unmatched'] == 'keep' else 'INNER'} JOIN {other} b ON {on(ignore)}")

    def _append(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._append(at, name, cols, s)
        before = self._here
        self._view(f"SELECT {names(cols)} FROM {before} UNION ALL SELECT {names(cols)} FROM {view(s['with'])}")
        self._tell(s["id"], more=f"SELECT count(*) FROM {view(s['with'])}")

    def _stack(self, at: str, name: str, cols: dict, s: dict) -> None:
        super()._stack(at, name, cols, s)
        rest = [duck.name(c) for c in cols if c not in (s["name"], s["value"])]
        both = [f"unnest([{', '.join(map(duck.text, s['columns']))}]) AS {duck.name(s['name'])}", f"unnest([{names(s['columns'])}]) AS {duck.name(s['value'])}"]
        self._view(f"SELECT {', '.join(rest + both)} FROM {self._here}")

    def _split(self, at: str, name: str, cols: dict, s: dict) -> None:
        had, before = dict(cols), self._here
        super()._split(at, name, cols, s)
        rest = names([c for c in cols if c not in s["columns"]])
        asked = lambda op, v: self._condition(had, [[s["column"], op, v]])[1]
        found = [rest] * bool(rest) + [f"{self._stat(s['stat'], s['value'])} FILTER (WHERE {asked('=', v)}) AS {duck.name(c)}" for c, v in s["columns"].items()]
        self._tell(s["id"], other=f"SELECT count(*) FROM {before} WHERE NOT coalesce({asked('in', list(s['columns'].values()))}, false)")
        self._view(f"SELECT {', '.join(found)} FROM {before}{f' GROUP BY {rest}' if rest else ''}")

    def told(self, table: str, row: dict) -> str:
        """What a step did to the rows, in a sentence, from what _tell asked; empty if there is nothing to say."""
        s = next(s for s in self.f["tables"][table]["steps"] if s["id"] == row["step"])
        why = f" ({s['why']})" if s.get("why") else ""
        if s["step"] == "leave_out":
            return f"{s['id']} left out {row['was'] - row['now']:,} of {row['was']:,} rows{why}"
        if s["step"] in ("keep", "last"):
            tied = f". {row['tied']:,} more of {', '.join(s['of'])} had the same {s['by']} as the last one kept, and their names decided" if row.get("tied") else ""
            return f"{s['id']} kept {row['now']:,} of {row['was']:,} rows{why}{tied}"
        if s["step"] == "append":
            return f"{s['id']} added {row['more']:,} rows of {s['with']}"
        if s["step"] == "split":
            return f"{s['id']}: {row['other']:,} rows have another {s['column']} than the ones asked for and aren't used" if row["other"] else ""
        more = row.get("loosely", 0) - (row["was"] - row["alone"])
        return (f"{s['id']}: {row['alone']:,} of {row['was']:,} rows found no partner in {s['with']}{' and were dropped' if row['alone'] and s['unmatched'] == 'drop' else ''}, and {row['unused']:,} rows of {s['with']} weren't used"
                + (f". {more:,} more would match if capitals, spaces and zeros in front didn't count" if more > 0 else ""))

    def stopped(self, table: str, step: str, n: int, why: str = "") -> str:
        """Why the check of a step ended the question."""
        s = next(s for s in self.f["tables"][table]["steps"] if s["id"] == step)
        if why == "round":
            return f"{n:,} {'key' if n == 1 else 'keys'} in the join with {s['with']} would only meet by rounding a whole number to a decimal. Keep both sides as text or whole numbers."
        if s["step"] == "join":
            return f"{n:,} {'key stands' if n == 1 else 'keys stand'} in {s['with']} more than once, so rows would double. Group {s['with']} first."
        return f"{n:,} {'place' if n == 1 else 'places'} along {', '.join(s['along'])} {'holds' if n == 1 else 'hold'} several rows, so their order isn't clear. Add a column to \"along\" or \"within\" that tells them apart."


def _key(x: str, kind: Type, ignore: list[str]) -> str:
    if kind != TEXT:
        return x
    if "spaces" in ignore:
        x = f"replace({x}, ' ', '')"
    if "case" in ignore:
        x = f"upper({x})"
    if "zeros" in ignore:
        x = f"regexp_replace({x}, '^0+(.)', '\\1')"  # 000 is 0
    return x


def _finite(x: str) -> str:
    """Empty where it isn't a number that can be written: DuckDB would count that as larger than all others."""
    return f"list_filter([{x}], lambda v: isfinite(v))[1]"  # so that it is worked out once, also inside each other


class Formula:
    """A formula's tree as SQL. All numbers in it are DOUBLE. As in JMP, `if` and `match` take their last value where the comparison is empty,
    and an empty text is equal to '' and to nothing else."""

    def __init__(self, of: Steps):
        self.zone, self.values = of.zone, of.values

    def sql(self, n: Node) -> str:
        """The whole formula. What isn't a number that can be written becomes empty."""
        x = self.go(n, n.type == ZONED)
        if n.type == NUMBER:
            return f"CASE WHEN isfinite({x}) THEN {x} END"
        return f"nullif({x}, '')" if n.type == TEXT else x

    def go(self, n: Node, zoned: bool = False) -> str:
        """`zoned`: a day that somebody filled in stands beside moments here, so it is its first moment in the file's zone."""
        x = getattr(self, f"_{n.what}")(n, zoned)
        if len(x) > LONGEST:
            raise formula.FormulaError("The formula is too long to work out. Make two columns of it.")
        return x

    def _number(self, n: Node, _: bool) -> str:
        return f"CAST({n.value!r} AS DOUBLE)"

    def _text(self, n: Node, _: bool) -> str:
        return duck.text(n.value)

    def _column(self, n: Node, _: bool) -> str:
        return f"CAST({duck.name(n.value)} AS DOUBLE)" if n.type == NUMBER else duck.name(n.value)

    def _input(self, n: Node, zoned: bool) -> str:
        value = self.values[n.value]
        if value is None:
            raise formula.FormulaError(f"The input {n.value} means all here, and a formula needs one value.")
        if n.type == NUMBER:
            return f"CAST({float(value)!r} AS DOUBLE)"
        if n.type == TEXT:
            return duck.text(value)
        return clock(f"TIMESTAMP {duck.text(f'{value} 00:00:00')}", self.zone) if zoned else f"DATE {duck.text(value)}"

    def _op(self, n: Node, _: bool) -> str:
        if len(n.parts) == 1:
            return f"({'NOT ' if n.value == 'not' else '-'}{self.go(n.parts[0])})"
        a, b = n.parts
        if n.value in ("+", "-", "*", "and", "or"):
            return f"({self.go(a)} {n.value} {self.go(b)})"
        if n.value == "/":
            return f"({self.go(a)} / nullif({self.go(b)}, 0))"
        if a.type == TEXT:
            return f"(nullif({self.go(a)}, '') IS {'NOT ' if n.value == '=' else ''}DISTINCT FROM nullif({self.go(b)}, ''))"
        zoned = "zone" in (a.type[1], b.type[1])
        if a.type[0] == "time" and (a.type[1] == "any") != (b.type[1] == "any"):  # up to the 30th has all of the 30th, as in a condition
            return f"({' '.join([self._day(a, zoned), n.value, self._day(b, zoned)])})"
        return f"({self.go(a, zoned)} {n.value} {self.go(b, zoned)})"

    def _day(self, n: Node, zoned: bool) -> str:
        if n.type[1] == "any":
            return self.go(n)
        x = self.go(n, zoned)
        return f"CAST({clock(x, self.zone) if zoned else x} AS DATE)"

    def _call(self, n: Node, zoned: bool) -> str:
        if n.value in formula.CALENDAR:
            return self._calendar(n.value, n.parts[0])
        return getattr(self, "_number_of" if n.value == "number" else f"_{n.value}")(n.parts, zoned)

    def _abs(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"abs({self.go(parts[0])})"

    def _ln(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"ln(nullif(greatest({self.go(parts[0])}, 0), 0))"  # DuckDB would stop at a 0. greatest() passes over an empty value

    def _exp(self, parts: tuple[Node, ...], _: bool) -> str:
        return _finite(f"exp({self.go(parts[0])})")

    def _power(self, parts: tuple[Node, ...], _: bool) -> str:
        return _finite(f"power({self.go(parts[0])}, {self.go(parts[1])})")

    def _sqrt(self, parts: tuple[Node, ...], _: bool) -> str:
        x = self.go(parts[0])
        return f"CASE WHEN {x} >= 0 THEN sqrt({x}) END"

    def _round(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"round({self.go(parts[0])}, {self._whole(parts[1], 15) if len(parts) == 2 else 0})"

    def _whole(self, n: Node, most: int) -> str:
        """A number of digits or characters. An empty one stays empty, which least() would pass over."""
        x = self.go(n)
        return f"CASE WHEN {x} IS NOT NULL THEN CAST(least({most}, greatest(-{most}, trunc({x}))) AS INTEGER) END"

    def _is_empty(self, parts: tuple[Node, ...], _: bool) -> str:
        x = self.go(parts[0])
        return f"(nullif({x}, '') IS NULL)" if parts[0].type == TEXT else f"({x} IS NULL)"

    def _days(self, parts: tuple[Node, ...], _: bool) -> str:
        zoned = any(p.type == ZONED for p in parts)
        a, b = (self.go(p, zoned) for p in parts)
        return f"((epoch({a}) - epoch({b})) / 86400)"

    def _written(self, n: Node) -> str:
        """A text, or a number as people write it: 7 and not 7.0."""
        x = self.go(n)
        if n.type != NUMBER:
            return x
        exact = duck.name(n.value) if n.what == "column" else x  # a long serial number keeps its last digits
        return f"CASE WHEN {x} = trunc({x}) AND abs({x}) < 9e15 THEN CAST(CAST({x} AS BIGINT) AS VARCHAR) ELSE CAST({exact} AS VARCHAR) END"

    def _join(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"concat({', '.join(map(self._written, parts))})"

    def _part(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"substr({self._written(parts[0])}, {self._whole(parts[1], 1_000_000)}, greatest(0, {self._whole(parts[2], 1_000_000)}))"

    def _word(self, parts: tuple[Node, ...], _: bool) -> str:
        """Several of the letters between two words count as one, as in JMP. -1 is the last word."""
        between = "[" + re.sub(r"([\\\]\[^-])", r"\\\1", str(parts[2].value)) + "]+"
        return f"list_filter(regexp_split_to_array({self._written(parts[0])}, {duck.text(between)}), lambda w: w <> '')[{self._whole(parts[1], 1_000_000)}]"

    def _find(self, parts: tuple[Node, ...], _: bool) -> str:
        """Where the second text begins in the first, from 1 on, or 0 if it isn't there. Capitals count, and an empty cell holds nothing."""
        what = self._written(parts[1])
        return f"CAST(CASE WHEN {what} <> '' THEN coalesce(strpos({self._written(parts[0])}, {what}), 0) END AS DOUBLE)"

    def _upper(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"upper({self._written(parts[0])})"

    def _lower(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"lower({self._written(parts[0])})"

    def _trim(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"trim({self._written(parts[0])}, ' \t\r\n')"

    def _length(self, parts: tuple[Node, ...], _: bool) -> str:
        return f"CAST(length(coalesce({self._written(parts[0])}, '')) AS DOUBLE)"

    def _number_of(self, parts: tuple[Node, ...], _: bool) -> str:
        x = f"trim({self._written(parts[0])})"  # DuckDB reads 12_5 as 125 and knows inf
        return f"CASE WHEN regexp_full_match({x}, '[-+]?([0-9]+[.]?[0-9]*|[.][0-9]+)([eE][-+]?[0-9]+)?') THEN TRY_CAST({x} AS DOUBLE) END"

    def _calendar(self, part: str, n: Node) -> str:
        """On the file's own clock."""
        x = self.go(n, n.type == ZONED)
        return f"CAST({part}({clock(x, self.zone) if n.type == ZONED else x}) AS DOUBLE)"

    def _start(self, parts: tuple[Node, ...], zoned: bool) -> str:
        """The first moment of the hour, day, week ... that a time lies in, on the file's own clock."""
        n, unit = parts[0], parts[1].value
        x = self.go(n, n.type == ZONED)
        here = clock(x, self.zone) if n.type == ZONED else x
        if unit in formula.UNITS[:3]:  # taking off what is past the hour keeps the two hours apart that a clock shows twice
            return f"TRY({x} - ({here} - date_trunc('{unit}', {here})))" if n.type == ZONED else f"date_trunc('{unit}', {x})"
        first = f"date_trunc('week', {here} + INTERVAL 1 DAY) - INTERVAL 1 DAY" if unit == "sunday" else f"date_trunc('{unit}', {here})"
        return self._back(f"TRY(CAST({first} AS TIMESTAMP))", n, zoned)

    def _later(self, parts: tuple[Node, ...], zoned: bool) -> str:
        """Hours count as they pass. Days and longer go by the calendar and keep the time of day, and a month that is too short gives its last day."""
        n, many, unit = parts[0], self.go(parts[1]), parts[2].value
        x = self.go(n, n.type == ZONED)
        if unit in formula.UNITS[:3]:
            return f"TRY({x} + to_microseconds(CAST(round({many} * {3_600_000_000 // {'hour': 1, 'minute': 60, 'second': 3600}[unit]}) AS BIGINT)))"
        here = clock(x, self.zone) if n.type == ZONED else x
        if unit in ("day", "week") and n.type[1] != "any":
            by = f"to_microseconds(CAST(round({many} * {86_400_000_000 * (7 if unit == 'week' else 1)}) AS BIGINT))"
        elif unit in ("day", "week"):
            by = f"to_days(CAST(trunc({many}) * {7 if unit == 'week' else 1} AS INTEGER))"
        else:
            by = f"to_months(CAST(trunc({many}) * {dict(month=1, quarter=3, year=12)[unit]} AS INTEGER))"
        return self._back(f"TRY(CAST({here} + {by} AS TIMESTAMP))", n, zoned)

    def _back(self, x: str, n: Node, zoned: bool) -> str:
        """A time of the file's own clock as the kind that it was."""
        if n.type[1] == "any" and not zoned:
            return f"CAST({x} AS DATE)"
        return clock(x, self.zone) if zoned or n.type == ZONED else x

    def _if(self, parts: tuple[Node, ...], zoned: bool) -> str:
        test, a, b = parts
        return f"CASE WHEN {self.go(test)} THEN {self.go(a, zoned)} ELSE {self.go(b, zoned)} END"

    def _match(self, parts: tuple[Node, ...], zoned: bool) -> str:
        x, *pairs, rest = parts
        cases = [f"WHEN {self._op(Node('op', '=', TRUTH, (x, v)), False)} THEN {self.go(gives, zoned)}" for v, gives in zip(pairs[::2], pairs[1::2], strict=True)]
        return f"CASE {' '.join(cases)} ELSE {self.go(rest, zoned)} END"
