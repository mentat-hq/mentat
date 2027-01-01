"""The statistics behind a chart: which groups differ, by how much, and what moves with what. Plain Python on small tables that DuckDB has counted.

- blocks():  groups measured at the same times or batches. ANOVA with the time as block, then Tukey.
- inside():  groups measured in the same few categories, such as shifts. Two-way ANOVA with the spread inside each cell, then Tukey.
- welch():   groups without shared times. Welch's ANOVA, which needs no equal spread, then Games-Howell.
- pooled():  the same for a handful of values per group, too few to know each group's own spread. One-way ANOVA, then Tukey.
- changes(): does the difference between groups depend on the batch?
- line():    does one number move with another?
tests/test_erg_stats.py checks each against results from R, SciPy and statsmodels.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

LIMIT = 0.05  # below it a result counts as significant
ALIKE = 0.25  # the usual level for treating gaps, or lots, as the same everywhere: a real change is easily missed with few lots
FEW = 5  # readings: a group with fewer is no box, and no headline rests on it


# ---- how likely by chance ----

def _ibeta(a: float, b: float, x: float) -> float:
    """The regularized incomplete beta function, by its continued fraction."""
    if x <= 0 or x >= 1:
        return min(1.0, max(0.0, float(x)))
    if x > (a + 1) / (a + b + 2):
        return 1 - _ibeta(b, a, 1 - x)
    tiny = 1e-300
    c, d = 1.0, 1 / (1 - (a + b) * x / (a + 1) or tiny)
    h = d
    for m in range(1, 10_000):
        for n in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 / (1 + n * d or tiny)
            c = 1 + n / c or tiny
            h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return h * math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)) / a


def f_tail(f: float, a: float, b: float) -> float:
    """The chance of an F of this size or more."""
    return 1.0 if f <= 0 else _ibeta(b / 2, a / 2, b / (b + a * f))


def t_tail(t: float, df: float) -> float:
    """The chance of a t this far from 0, on either side."""
    return f_tail(t * t, 1, df)


@lru_cache(8)
def _nodes(n: int) -> list[tuple[float, float]]:
    """Points and weights of Gauss-Legendre on -1 to 1."""
    found = []
    for i in range(n):
        x = math.cos(math.pi * (i + 0.75) / (n + 0.5))
        for _ in range(100):
            p, before = 1.0, 0.0
            for k in range(1, n + 1):
                p, before = ((2 * k - 1) * x * p - (k - 1) * before) / k, p
            slope = n * (x * p - before) / (x * x - 1)
            x, step = x - p / slope, p / slope
            if abs(step) < 1e-15:
                break
        found.append((x, 2 / ((1 - x * x) * slope * slope)))
    return found


def _normal(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def _apart(w: float, k: int) -> float:
    """range_tail() with the spread known: over the place of the lowest mean. Summed as the small part, so that tiny chances stay right."""
    total = 0.0
    for x, g in _nodes(48):
        z = 6 * x + 2
        above, beyond = _normal(z), _normal(z - w)
        if beyond > 0:
            miss = -math.expm1((k - 1) * math.log1p(-beyond / above)) if beyond < above else 1.0
            total += 6 * g * math.exp(-z * z / 2) * above ** (k - 1) * miss
    return min(1.0, k * total / math.sqrt(2 * math.pi))


@lru_cache(4096)
def _log_apart(i: int, k: int) -> float:
    return math.log(_apart(i / 20, k))


def _between(w: float, k: int) -> float:
    """_apart() for w up to about 16, a cubic through the four nearest steps of 1/20. With 25 groups there are 300 pairs, and each asks 32 times."""
    i = max(0, int(w * 20) - 1)
    t = w * 20 - i
    a, b, c, e = (_log_apart(i + n, k) for n in range(4))
    return math.exp(-a * (t - 1) * (t - 2) * (t - 3) / 6 + b * t * (t - 2) * (t - 3) / 2 - c * t * (t - 1) * (t - 3) / 2 + e * t * (t - 1) * (t - 2) / 6)


@lru_cache(4096)
def range_tail(q: float, k: int, df: float) -> float:
    """The chance that the farthest two of k means lie q or more standard errors apart (the studentized range)."""
    if q <= 0:
        return 1.0
    if df > 20_000:
        return _apart(q, k)
    wide = 7 / math.sqrt(2 * df)
    low, high = math.sqrt(max(0.0, 1 - wide)), math.sqrt(min(1 + max(wide, 7 / df), 16 / q))  # from 16 on nothing is left
    if high <= low:
        return 0.0
    front = df / 2 * math.log(df) - math.lgamma(df / 2) - (df / 2 - 1) * math.log(2)
    total = 0.0
    for x, g in _nodes(32):
        v = (high - low) / 2 * x + (high + low) / 2
        s = v * v
        total += (high - low) * g * v * math.exp(front + (df - 1) * math.log(s) - df * s * s / 2) * _between(q * s, k)
    return min(1.0, total)


@lru_cache(512)
def _reach(k: int, df: float) -> float:
    return _solve(lambda q: range_tail(q, k, df), LIMIT) / math.sqrt(2)


def _solve(tail, chance: float) -> float:
    """Where a falling tail reaches this chance."""
    low, high = 0.0, 4.0
    while tail(high) > chance:
        low, high = high, high * 2
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if tail(mid) > chance else (low, mid)
        if high - low < 1e-4 * high:
            break
    return (low + high) / 2


# ---- groups ----

@dataclass
class Pair:
    gap: float  # first minus second
    error: float
    df: float
    p: float


@dataclass
class Split:
    groups: list[str]  # the fewer ones
    side: str  # above or below the rest
    gap: float | None  # between the two means nearest to the split. None if each differs from most others, not from all


@dataclass
class Groups:
    test: str  # its name for the answer
    f: float
    df: tuple[float, float]
    p: float
    share: float | None  # of the variation between readings that the groups explain, 0 to 1. None where only means per block are known
    means: dict[str, float]
    pairs: dict[tuple[str, str], Pair] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)  # values per group, where each group's own spread was used
    of: str = "readings"  # what the counts count
    errors: dict[str, tuple[float, float]] = field(default_factory=dict)  # of each mean, and its degrees of freedom
    adjust: str = "Tukey"  # how the pairs allow for each other
    picks: int = 1  # choices of groups that p counts, see times()
    alone: float = 1.0  # p of this one choice

    def pair(self, a: str, b: str) -> Pair:
        if (a, b) in self.pairs:
            return self.pairs[a, b]
        other = self.pairs[b, a]
        return Pair(-other.gap, other.error, other.df, other.p)

    def span(self, a: str, b: str) -> tuple[float, float]:
        """The 95% range of the gap between two groups, allowing for all pairs like their p does."""
        one = self.pair(a, b)
        reach = _reach(len(self.means), one.df) * one.error
        return one.gap - reach, one.gap + reach

    def reach(self, g: str) -> float:
        """How far the 95% range of a group's mean goes to each side."""
        error, df = self.errors[g]
        return _solve(lambda t: t_tail(t, df), LIMIT) * error

    def least(self) -> float:
        """The smallest gap that could have been clear, in the pair that is known best."""
        one = min(self.pairs.values(), key=lambda pair: pair.error)
        return _reach(len(self.means), one.df) * one.error

    def solid(self) -> list[str]:
        """The groups a headline may rest on, lowest mean first: those with FEW readings or more, or all if that leaves fewer than two."""
        order = sorted(self.means, key=self.means.get)
        kept = [g for g in order if self.counts.get(g, FEW) >= FEW]
        return kept if len(kept) > 1 else order

    def split(self) -> list[Split]:
        """The groups that stand apart from all others with enough readings: every pair across is clear. First the end with the widest gap to the
        rest, then the other end if it has such groups too, or some that differ from most. Nothing if all can be told apart, since then each one stands alone."""
        solid, clear = self.solid(), set(map(frozenset, self.clear()))
        k = len(solid)
        if all(frozenset((a, b)) in clear for i, a in enumerate(solid) for b in solid[:i]):
            return []
        gaps = {i: self.means[solid[i]] - self.means[solid[i - 1]] for i in range(1, k) if all(frozenset((a, b)) in clear for a in solid[:i] for b in solid[i:])}
        if not gaps:
            return []
        cut = max(gaps, key=gaps.get)
        first = Split(solid[cut:], "above", gaps[cut]) if 2 * cut >= k else Split(solid[:cut], "below", gaps[cut])  # the fewer ones
        if first.side == "above":  # at the other end as many as can be named that are still fewer than those between
            other = max((i for i in gaps if i < cut - i), default=0)
            second = Split(solid[:other], "below", gaps.get(other))
        else:
            other = min((i for i in gaps if k - i < i - cut), default=k)
            second = Split(solid[other:], "above", gaps.get(other))
        if not second.groups:  # no clean end there, but some may still differ from most
            wins = [pair[first.side == "above"] for pair in self.clear() if set(pair) <= set(solid)]
            most = [g for g in solid if g not in first.groups and 2 * wins.count(g) > k - 1]
            second.groups = most if 2 * len(most) < k - len(first.groups) else []
        return [first, second] if second.groups else [first]

    def clear(self) -> list[tuple[str, str]]:
        """The pairs that differ, the higher group first, the largest difference first."""
        found = [(a, b) if one.gap > 0 else (b, a) for (a, b), one in self.pairs.items() if one.p < LIMIT] if self.p < LIMIT else []
        return sorted(found, key=lambda pair: (-self.pair(*pair).gap, pair))

    def agree(self, other: Groups | None) -> None:
        """Keeps the sizes, and of every p the larger one of the two tests. A gap that goes the other way there is none."""
        if not other:
            return
        self.p, against = max(self.p, other.p), False
        for (a, b), one in self.pairs.items():
            if a in other.means and b in other.means:
                its = other.pair(a, b)
                against |= one.gap * its.gap <= 0 and one.p < LIMIT
                one.p = max(one.p, its.p) if one.gap * its.gap > 0 else 1.0
        if against and not self.clear():
            self.p = max(self.p, min(one.p for one in self.pairs.values()))

    def times(self, n: int) -> None:
        """Every p for n comparisons that could have been picked."""
        self.alone, self.picks, self.p = self.p, n, min(1.0, self.p * n)
        for one in self.pairs.values():
            one.p = min(1.0, one.p * n)

    def letters(self) -> dict[str, str] | None:
        """Groups that share a letter can't be told apart, A for the highest. {} if the overall test isn't clear, None if 26 letters aren't enough."""
        order = sorted(self.means, key=self.means.get, reverse=True)
        if self.p >= LIMIT:
            return {}
        sets = [set(order)]
        for (a, b), one in self.pairs.items():
            if one.p < LIMIT:
                split = [s - {x} for s in sets if a in s and b in s for x in (a, b)]
                kept = [s for s in sets if not (a in s and b in s)]
                for s in sorted(split, key=len, reverse=True):
                    if not any(s <= other for other in kept):
                        kept.append(s)
                sets = kept
        if len(sets) > 26:
            return None
        sets.sort(key=lambda s: [g not in s for g in order])
        return {g: "".join(chr(65 + i) for i, s in enumerate(sets) if g in s) for g in order}


def blocks(cells: dict[str, list[float]]) -> Groups:
    """Each group's mean at each of the same times or batches, in the same order."""
    names, k, b = list(cells), len(cells), len(next(iter(cells.values()), ()))
    if k < 2 or b < 2 or any(len(v) != b for v in cells.values()):
        raise ValueError("needs two groups or more, each at the same two times or more")
    means = {g: math.fsum(v) / b for g, v in cells.items()}
    at = [math.fsum(cells[g][j] for g in names) / k for j in range(b)]
    every = math.fsum(at) / b
    left = math.fsum((cells[g][j] - means[g] - at[j] + every) ** 2 for g in names for j in range(b))
    between = b * math.fsum((m - every) ** 2 for m in means.values())
    df = (k - 1) * (b - 1)
    f = between / (k - 1) / (left / df) if left else math.inf if between else 0.0
    error = math.sqrt(2 * left / df / b)
    found = Groups("ANOVA with time as block", f, (k - 1, df), f_tail(f, k - 1, df), None, means, errors=dict.fromkeys(names, (error / math.sqrt(2), df)))
    return _pairs(found, lambda a, c: (error, df))


def inside(cells: dict[tuple[str, str], tuple[int, float, float]]) -> Groups | None:
    """Each group's count, mean and variance in each category. None if a cell is missing or none has two values."""
    groups, places = list(dict.fromkeys(g for g, _ in cells)), list(dict.fromkeys(p for _, p in cells))
    k, df = len(groups), sum(n for n, _, _ in cells.values()) - len(cells)
    if k < 2 or len(places) < 2 or len(cells) != k * len(places) or df < 1:
        return None
    noise = math.fsum((n - 1) * max(v, _rounding(n, m)) for n, m, v in cells.values()) / df
    every = {p: sum(cells[g, p][0] for g in groups) for p in places}
    at = {p: math.fsum(cells[g, p][0] * cells[g, p][1] for g in groups) / every[p] for p in places}
    # each group against the last one, with the categories' own differences taken out
    free = groups[:-1]
    left = [[(sum(cells[g, p][0] for p in places) if g == h else 0) - math.fsum(cells[g, p][0] * cells[h, p][0] / every[p] for p in places) for h in free] for g in free]
    right = [math.fsum(cells[g, p][0] * (cells[g, p][1] - at[p]) for p in places) for g in free]
    back = _inverse(left)
    gaps = dict(zip(groups, [math.fsum(a * b for a, b in zip(row, right)) for row in back] + [0.0]))
    f = math.fsum(gaps[g] * b for g, b in zip(free, right)) / (k - 1) / noise
    base = math.fsum(at[p] - math.fsum(cells[g, p][0] * gaps[g] for g in groups) / every[p] for p in places) / len(places)
    number = {g: i for i, g in enumerate(free)}

    def error(a, c):
        i, j = number.get(a), number.get(c)
        both = (back[i][i] if i is not None else 0) + (back[j][j] if j is not None else 0) - (2 * back[i][j] if i is not None and j is not None else 0)
        return math.sqrt(both * noise), df
    # each mean is taken over the categories in equal parts, so where a group has few readings in one of them it is known less well
    weight = [math.fsum(cells[g, p][0] / every[p] for p in places) / len(places) for g in free]
    base_error = math.fsum(1 / n for n in every.values()) / len(places) ** 2

    def own(g):
        c = [(g == h) - w for h, w in zip(free, weight)]
        return base_error + math.fsum(a * b * v for a, row in zip(c, back) for b, v in zip(c, row))
    errors = {g: (math.sqrt(own(g) * noise), df) for g in groups}
    found = Groups("Two-way ANOVA", f, (k - 1, df), f_tail(f, k - 1, df), None, {g: base + gaps[g] for g in groups}, errors=errors)
    return _pairs(found, error)


def _inverse(m: list[list[float]]) -> list[list[float]]:
    n = len(m)
    rows = [[*row, *(float(i == j) for j in range(n))] for i, row in enumerate(m)]
    for i in range(n):
        best = max(range(i, n), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        rows[i] = [x / rows[i][i] for x in rows[i]]
        for r in range(n):
            if r != i and rows[r][i]:
                rows[r] = [x - rows[r][i] * y for x, y in zip(rows[r], rows[i])]
    return [row[n:] for row in rows]


def _rounding(n: int, mean: float) -> float:
    """The least variance a group can have: its mean, added up from n values, is only this exact."""
    return max(n ** 3 * (2.3e-16 * mean) ** 2, 1e-100)


def welch(groups: dict[str, tuple[int, float, float]]) -> Groups:
    """Each group's count, mean and variance."""
    if len(groups) < 2 or any(n < 2 for n, _, _ in groups.values()):
        raise ValueError("needs two groups or more, each with two values or more")
    k, means = len(groups), {g: m for g, (_, m, _) in groups.items()}
    between, within = _spread(groups)
    share = between / (between + within) if between else 0.0
    groups = {g: (n, m, max(v, _rounding(n, m))) for g, (n, m, v) in groups.items()}
    w = {g: n / v for g, (n, _, v) in groups.items()}
    total = math.fsum(w.values())
    middle = math.fsum(w[g] * means[g] for g in groups) / total
    spare = math.fsum((1 - w[g] / total) ** 2 / (n - 1) for g, (n, _, _) in groups.items())
    f = math.fsum(w[g] * (means[g] - middle) ** 2 for g in groups) / (k - 1) / (1 + 2 * (k - 2) / (k * k - 1) * spare)
    df = (k * k - 1) / (3 * spare)

    def error(a, c):
        (n, _, v), (m, _, u) = groups[a], groups[c]
        x, y = v / n, u / m
        return math.sqrt(x + y), (x + y) ** 2 / (x * x / (n - 1) + y * y / (m - 1))
    return _pairs(Groups("Welch's ANOVA", f, (k - 1, df), f_tail(f, k - 1, df), share, means, counts={g: n for g, (n, _, _) in groups.items()},
                         errors={g: (math.sqrt(v / n), n - 1) for g, (n, _, v) in groups.items()}, adjust="Games-Howell"), error)


def _spread(groups: dict[str, tuple[int, float, float]]) -> tuple[float, float]:
    """The sums of squares between groups and inside them."""
    every = math.fsum(n * m for n, m, _ in groups.values()) / sum(n for n, _, _ in groups.values())
    return math.fsum(n * (m - every) ** 2 for n, m, _ in groups.values()), math.fsum((n - 1) * v for n, _, v in groups.values())


def pooled(groups: dict[str, tuple[int, float, float]]) -> Groups:
    """Each group's count, mean and variance."""
    k, df = len(groups), sum(n - 1 for n, _, _ in groups.values())
    if k < 2 or df < 1:
        raise ValueError("needs two groups or more, one of them with two values or more")
    between, within = _spread(groups)
    noise = max(within / df, max(_rounding(n, m) for n, m, _ in groups.values()))
    f = between / (k - 1) / noise
    found = Groups("One-way ANOVA", f, (k - 1, df), f_tail(f, k - 1, df), between / (between + within) if between else 0.0, {g: m for g, (_, m, _) in groups.items()},
                   errors={g: (math.sqrt(noise / n), df) for g, (n, _, _) in groups.items()})
    return _pairs(found, lambda a, c: (math.sqrt(noise * (1 / groups[a][0] + 1 / groups[c][0])), df))


def _pairs(found: Groups, error) -> Groups:
    """Every two groups, with a p that allows for looking at all of them."""
    names = list(found.means)
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            gap, (e, df) = found.means[a] - found.means[c], error(a, c)
            q = abs(gap) / e * math.sqrt(2) if e else math.inf if gap else 0.0
            found.pairs[a, c] = Pair(gap, e, df, 0.0 if math.isinf(q) else range_tail(q, len(names), df))
    return found


def changes(cells: dict[tuple[str, str], tuple[int, float, float]]) -> tuple[float, tuple[float, float], float] | None:
    """Each group's count, mean and variance in each batch: F, its degrees of freedom and p for gaps that differ by batch. None if a cell is missing."""
    groups, places = list(dict.fromkeys(g for g, _ in cells)), list(dict.fromkeys(p for _, p in cells))
    k, b = len(groups), len(places)
    dfe = sum(n for n, _, _ in cells.values()) - k * b
    if k < 2 or b < 2 or len(cells) != k * b or dfe < 1:
        return None
    row, col = dict.fromkeys(groups, 0.0), dict.fromkeys(places, 0.0)
    for _ in range(10_000):  # each group's and each batch's own share, weighted by the counts, which may be very unequal
        new = {g: math.fsum(cells[g, p][0] * (cells[g, p][1] - col[p]) for p in places) / sum(cells[g, p][0] for p in places) for g in groups}
        col = {p: math.fsum(cells[g, p][0] * (cells[g, p][1] - new[g]) for g in groups) / sum(cells[g, p][0] for g in groups) for p in places}
        moved, row = max(abs(new[g] - row[g]) for g in groups), new
        if moved <= 1e-13 * max(map(abs, row.values())):
            break
    left = math.fsum(n * (m - row[g] - col[p]) ** 2 for (g, p), (n, m, _) in cells.items())
    noise = math.fsum((n - 1) * max(v, _rounding(n, m)) for n, m, v in cells.values()) / dfe
    df = (k - 1) * (b - 1)
    f = left / df / noise
    return f, (df, dfe), f_tail(f, df, dfe)


@dataclass
class Line:
    r: float
    p: float
    slope: float
    low: float  # 95% range of the slope
    high: float


def line(n: int, sx: float, sy: float, r: float) -> Line:
    """From the count, both standard deviations and the correlation."""
    if n < 3 or not sx or not sy or math.isnan(r):
        raise ValueError("needs three values or more that aren't all the same")
    r, slope = max(-1.0, min(1.0, r)), r * sy / sx
    rest = 1 - r * r
    if rest <= 1e-15:
        return Line(r, 0.0, slope, slope, slope)
    error = abs(sy / sx) * math.sqrt(rest / (n - 2))
    side = _solve(lambda t: t_tail(t, n - 2), LIMIT) * error
    return Line(r, t_tail(slope / error, n - 2), slope, slope - side, slope + side)
