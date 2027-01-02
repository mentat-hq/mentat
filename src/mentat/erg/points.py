"""What counts as one point when groups are compared.

Wafers of one lot, or readings by one operator, resemble each other. Counting each of them as its own evidence makes a difference look
far surer than it is, so where a column says what holds readings together, each such holder counts once per group, with its mean.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from . import duck, stats
from .columns import MANY, Column

OUTER = {"lot", "batch", "operator", "subgroup", "run", "cassette", "coil", "heat", "roll"}
HOLDERS = OUTER | {"wafer", "sample", "panel", "serial", "plate", "board", "specimen", "tablet", "piece"}  # these often start at 1 again in every lot
DAYS = {"date", "day", "week", "month"}
SPLITS = OUTER | DAYS | {"shift", "plant", "line", "machine"}  # a batch has one of each
_PLAIN = {"id", "no", "nr", "nbr", "number", "num", "name", "key"}
_JOINED = re.compile(rf"\b({'|'.join(sorted(HOLDERS))})({'|'.join(sorted(_PLAIN))})\b", re.IGNORECASE)  # LOTID
_WORD = re.compile(r"[^\W\d_]+")
REPEATS = 1.5  # readings per holder at least, else each reading is its own
RESEMBLE = 0.1  # of the spread that a column has to explain before it is worth a line


@dataclass
class Points:
    by: list[str] = field(default_factory=list)  # the columns that name a holder. None: each reading is a point, or with `within` each of those per group
    said: list[str] = field(default_factory=list)
    first: str = ""  # what has to stand right below the test
    within: str = ""  # every group has all of its holders, so the groups are compared within each
    alone: bool = False  # each group has a single holder, so nothing tells the two apart


def _name(column: str) -> str:
    return f"CAST({duck.name(column)} AS VARCHAR)"


def words(name: str) -> set[str]:
    return {w.lower().removesuffix("s") for w in _WORD.findall(re.sub(r"([a-z])([A-Z])", r"\1 \2", _JOINED.sub(r"\1 \2", name.replace("_", " "))))}


def holds(name: str) -> bool:
    """Whether the name says only that: lot_id does, api_batch is a material that went in."""
    said = words(name)
    return bool(said & HOLDERS) and said <= HOLDERS | _PLAIN


def level(name: str) -> bool:
    """Whether each value of this column has a level of its own, as a lot or a day does. Shifts and products mean the same each time they come back."""
    return holds(name) or bool(words(name) & DAYS)


def person(name: str) -> bool:
    return "operator" in words(name)


def find(d: dict, columns: dict[str, Column], readings: int, rows: Callable[[str], str], ask: Callable, out: int = 0) -> Points:
    """`rows` gives the chart's x, y and g beside h, an SQL expression for the holder. `out`: how many of the table's rows aren't among them, if that is known."""
    if unit := d.get("unit"):
        return Points() if unit == "reading" else Points([unit] if isinstance(unit, str) else list(unit))
    used = {d.get(f) for f in ("x", "y", "group")}
    # The counts are the whole table's, and each row that this chart leaves out may have brought one value more: 64 readings of 16 wafers must not pass for independent ones
    left_out = out or sum(columns[d[f]].empty for f in ("x", "y", "group") if d.get(f) in columns)
    most = (readings + (REPEATS - 1) * left_out) / REPEATS if not d.get("where") else math.inf
    named = [c for c, about in columns.items() if c not in used and words(c) & HOLDERS and about.kind != "time" and about.different <= most * 1.1 and (about.kind != "number" or about.whole or holds(c))]
    sure = readings / REPEATS * 1.1  # what repeats in the whole table comes first where there are too many to ask about
    first = sorted(named, key=lambda c: max(0, columns[c].different - sure))[:12]
    named = [c for c in named if c in first]
    if d.get("x") and person(d["x"]):
        return Points(_ran(d["x"], d, columns, rows, ask))
    if not named or d.get("x") and holds(d["x"]):  # with x a lot, each lot is compared within itself
        return Points()
    tried = dict(zip(named, _nested([rows(_name(c)) for c in named], ask)))
    tried = {c: t for c, t in tried.items() if t and t["different"] > 1 and _apart(c, t, d["group"]) and t["n"] >= REPEATS * t["k"]}

    def everywhere(c: str) -> bool:
        return tried[c]["k"] == tried[c]["different"] * tried[c]["groups"]

    def across(some: list[str], other: str) -> bool:
        """Whether what these columns name together has several of the other, inside one group."""
        return ask(f"""SELECT count(DISTINCT (g, h)) < count(DISTINCT (g, h, b)) crossed
          FROM (SELECT g, h[:-2] h, h[-1] b FROM {rows(f'[{", ".join(map(_name, [*some, other]))}]')} WHERE y IS NOT NULL)""")[0][0]["crossed"]
    numbered = [c for c in tried if words(c) & OUTER and not person(c) and columns[c].kind == "number" and columns[c].low == "1" and everywhere(c)]
    if d.get("x") and numbered:  # batch 1, 2 and 3 of every group are other batches at each x, and on each shift
        tried = {c: t for c, t in tried.items() if c not in numbered}
        if not any(holds(c) and words(c) & OUTER for c in tried) and not (columns[d["x"]].kind == "time" or level(d["x"])):
            key = [d["x"], numbered[0]]
            for c in [c for c, about in columns.items() if c not in used and c not in numbered and words(c) & SPLITS and about.different <= MANY]:
                if across(key, c):
                    key.insert(1, c)
            t = _nested([rows(f"[{', '.join(map(_name, key))}]")], ask)[0]
            if t and t["n"] >= REPEATS * t["k"]:
                return Points(key)
    plain, found = [c for c in tried if holds(c)], Points()
    outer = [c for c in plain if words(c) & OUTER]
    for c in plain if not outer else ():  # wafer 7 comes back in every lot, whatever the lot's column is called
        if lot := next((other for other in tried if words(other) & OUTER and across([c], other)), None):
            pair = _nested([rows(f"[{_name(lot)}, {_name(c)}]")], ask)[0]
            if pair and pair["n"] >= REPEATS * pair["k"]:
                return Points([lot, c])
            plain = [one for one in plain if one != c]
    if plain:
        every = outer or plain
        best = min(every, key=lambda c: tried[c]["k"])  # the coarsest covers the finer ones inside it
        many, groups = tried[best]["many"], tried[best]["groups"]
        if many < groups and (many or tried[best]["different"] < tried[best]["k"]) and (finer := [c for c in every if tried[c]["many"] > max(1, many)]):
            lot = min(finer, key=lambda c: tried[c]["k"])
            if many < 2 or _much_the_same(best, lot, rows, ask):  # one operator ran all of tool A and half of B: operators leave little to compare, their lots do
                found.first = f"{('No', 'Only one')[many] if many < 2 else 'Not every'} {d['group']} had more than one {best}, so a difference can come from the {best} alone."
                outer, plain = [c for c in outer if c in finer], finer
                best = lot
            else:
                found.said.append(f'"unit": "{lot}" also tests each {d["group"]} that had only one {best}, but a difference there can come from the {best} alone.')
        crossed = [c for c in outer if c != best and tried[best]["many"] and across([c], best)]
        crossed = [c for c in crossed if all(tried[o]["k"] >= tried[c]["k"] or across([c], o) for o in crossed)]  # lots inside a batch: the batch
        # An operator's mean over all lots would hide how much lots differ. So lots that ran on one tool only come first, then what explains more
        best, *others = sorted([best, *crossed], key=lambda c: (tried[c]["different"] < tried[c]["k"], -_share(tried[c])))
        found.by, found.alone = [best], tried[best]["many"] == 0
        if not found.alone:
            found.said += [f'Readings of the same {c} may belong together too: "unit": "{c}" counts each {c} once instead.' for c in others[:2]]
            if (share := _share(tried[best])) >= 0.005:
                found.said.insert(0, f"{best} explains {share:.0%} of the spread inside a {d['group']}.")
            if not d.get("x") and everywhere(best):
                if not person(best):
                    return Points(within=best)
                return Points(_ran(best, d, columns, rows, ask), within=best)
        return found
    for c in sorted(tried, key=lambda c: -_share(tried[c])):
        t = tried[c]
        if t["many"] > 1 and _share(t) >= RESEMBLE and stats.f_tail(_ratio(t), t["k"] - t["groups"], t["n"] - t["k"]) < stats.LIMIT:
            found.said.append(f'Readings with the same {c} resemble each other: it explains {_share(t):.0%} of the spread inside a {d["group"]}, so p is smaller than it should be. "unit": "{c}" counts each {c} once.')
            break
    return found


def _much_the_same(who: str, lot: str, rows: Callable[[str], str], ask: Callable) -> bool:
    """Whether the lots of different operators differ no more than those of one, where a group had several. Then a group with a single one can be compared by lots.
    Two operators on each of two tools can't show it, they are alike by chance too often."""
    t = _nested([f"(SELECT g, h[1] h, avg(y) y FROM {rows(f'[{_name(who)}, {_name(lot)}]')} WHERE y IS NOT NULL GROUP BY g, h)"], ask)[0]
    return bool(t) and t["n"] > t["k"] >= t["groups"] + 4 and stats.f_tail(_ratio(t), t["k"] - t["groups"], t["n"] - t["k"]) >= stats.ALIKE


def _ran(who: str, d: dict, columns: dict[str, Column], rows: Callable[[str], str], ask: Callable) -> list[str]:
    """What names the lots that each operator ran, also those with one row each. Nothing if several operators had a part in one lot."""
    lots = [c for c in columns if c not in (d.get("x"), d["y"], d["group"], who) and holds(c) and words(c) & OUTER and columns[c].kind != "time"]
    if not lots:
        return []
    own, *seen = _nested([rows(_name(who)), *(rows(source) for c in lots for source in (_name(c), f"[{_name(who)}, {_name(c)}]"))], ask)
    found = {}
    for c, alone, both in zip(lots, seen[::2], seen[1::2]):
        if not own or not alone or both["k"] <= own["k"]:
            continue
        if alone["different"] == alone["k"] == both["k"]:
            found[c] = (both["k"], [c])
        elif columns[c].kind == "number" and columns[c].low == "1" and alone["k"] < both["k"]:  # lots 1 to 5 of every operator are other lots
            found[c] = (both["k"], [who, c])
    return min(found.values(), key=lambda f: f[0])[1] if found else []


def _apart(c: str, t: dict, group: str) -> bool:
    """False for a column that says no more than the group does: the lot that holds the wafers to compare, or an operator's name beside the number."""
    return t["many"] > 0 or t["different"] >= t["groups"] and not words(c) & words(group) & HOLDERS


def _nested(sources: list[str], ask: Callable) -> list[dict | None]:
    """For each source its readings, holders and groups, holders with another name; the squares between holders of one group and inside a holder. `many`: groups with two holders or more."""
    got = ask([f"""WITH h AS (SELECT g, h, count(*) n, avg(y)::DOUBLE m, coalesce(var_samp(y), 0)::DOUBLE v FROM {rows} WHERE y IS NOT NULL AND h IS NOT NULL AND g <> '(empty)' GROUP BY 1, 2),
      g AS (SELECT g, count(*) k, sum(n) n, sum(n * n) squares, sum((n - 1) * v) inside, sum(n * (m - every) ** 2) apart
        FROM (SELECT *, sum(n * m) OVER (PARTITION BY g) / sum(n) OVER (PARTITION BY g) every FROM h) GROUP BY 1)
      SELECT sum(n)::BIGINT n, sum(k)::BIGINT k, count(*) groups, count(*) FILTER (k > 1) many, (SELECT count(DISTINCT h) FROM h) different, sum(inside) inside, sum(apart) apart, (sum(n) - sum(squares / n)) / nullif(sum(k) - count(*), 0) size FROM g;""" for rows in sources])
    return [one[0] if one and one[0]["n"] else None for one in got]


def _ratio(t: dict) -> float:
    if t["k"] <= t["groups"] or t["n"] <= t["k"]:
        return 0.0
    if t["inside"] <= 1e-12 * t["apart"]:  # one value per lot, copied to each of its wafers
        return math.inf if t["apart"] > 0 else 0.0
    return max(0.0, t["apart"]) / (t["k"] - t["groups"]) / (t["inside"] / (t["n"] - t["k"]))


def _share(t: dict) -> float:
    """How much of the spread inside a group lies between its holders."""
    f = _ratio(t)
    if f == math.inf:
        return 1.0
    return max(0.0, (f - 1) / (f - 1 + t["size"])) if f else 0.0
