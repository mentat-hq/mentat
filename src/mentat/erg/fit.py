"""The line through a scatter plot. Least squares says what y to expect at an x. Orthogonal is for two readings of the same thing, each with an error of
its own: a slope of 1 and no difference then mean that both read alike. It needs the ratio of the two errors, which no file tells, so it takes them as equal
and says so. Across two units such a line would turn with the unit, hence `apart`."""
from __future__ import annotations

import math
from collections.abc import Callable

from . import stats

KINDS = ("least squares", "orthogonal")
NAMES = {"least squares": "least squares", "orthogonal": "orthogonal, equal errors"}
LEAST = 10  # readings for the range of an orthogonal slope
POINTS = 24  # steps of a band's edge


def _wide(df: float) -> float:
    return stats._solve(lambda t: stats.t_tail(t, df), stats.LIMIT)


def clear(r: dict) -> bool:
    return r.get("p") is not None and r["p"] < stats.LIMIT and "slope" in r


def apart(rows: list[dict]) -> bool:
    """Whether the columns' ranges lie apart, so that they are hardly the same thing in the same unit."""
    some = [r for r in rows if r.get("x0") is not None]
    return not some or max(min(r["x0"] for r in some), min(r["y0"] for r in some)) > min(max(r["x1"] for r in some), max(r["y1"] for r in some))


def cut(d: dict) -> bool:
    """A filter on x itself: of readings picked by one of two that both have errors the line leans."""
    return any(w[0] == d["x"] for w in d.get("where") or [])


def orthogonal(source: str, ask: Callable) -> dict[str, dict]:
    """For each group of `source` (g, x, y) the slope, its 95% range and the offset, and by how much y reads more than x on average. The range comes from leaving
    out each reading once (jackknife), so a few wild ones widen it. Without a slope where one reading can turn the line."""
    b = "(({v}) - ({u}) + sqrt((({v}) - ({u})) ** 2 + 4 * ({w}) ** 2)) / (2 * ({w}))"
    rows = ask(f"""WITH r AS (SELECT g, x, y FROM {source} WHERE x IS NOT NULL AND y IS NOT NULL), m AS (SELECT g, avg(x) mx, avg(y) my FROM r GROUP BY g),
      s AS (SELECT r.g, count(*)::DOUBLE n, any_value(mx) mx, any_value(my) my, sum((x - mx) ** 2) u, sum((y - my) ** 2) v, sum((x - mx) * (y - my)) w, avg(y - x) d, stddev_samp(y - x) sd FROM r JOIN m ON r.g = m.g GROUP BY r.g),
      o AS (SELECT r.g, {b.format(u='s.u - (r.x - s.mx) ** 2 * k', v='s.v - (r.y - s.my) ** 2 * k', w='s.w - (r.x - s.mx) * (r.y - s.my) * k')} b FROM r JOIN (SELECT *, n / (n - 1) k FROM s WHERE n >= {LEAST}) s ON r.g = s.g)
      SELECT s.g, n, mx, my, d, sd, {b.format(u='u', v='v', w='w')} b, j.* EXCLUDE (g) FROM s JOIN (SELECT g, avg(b) mean, stddev_samp(b) spread, min(b) least, max(b) most FROM o GROUP BY g) j ON s.g = j.g""")[0]
    found = {}
    for r in rows:
        n, known = r["n"], [r[k] for k in ("b", "mean", "spread", "least", "most")]
        if any(v is None or not math.isfinite(v) for v in known) or r["least"] * r["most"] <= 0:
            continue
        slope, side, diff = n * r["b"] - (n - 1) * r["mean"], _wide(n - 2) * (n - 1) * r["spread"] / math.sqrt(n), _wide(n - 1) * r["sd"] / math.sqrt(n)
        found[r["g"]] = {"slope": r["b"], "low": slope - side, "high": slope + side, "offset": r["my"] - r["b"] * r["mx"], "more": r["d"], "more_low": r["d"] - diff, "more_high": r["d"] + diff}
    return found


def lines(rows: list[dict], names: list[str], across: list[float], marks: list[float], kind: str) -> list[dict]:
    """What the page draws: for each group whose link is clear the ends of its line, as far as it has readings and within the axes, and of least squares the 95% band of the mean."""
    made = []
    for r in rows:
        its = r.get("orthogonal") if kind == "orthogonal" else r
        if not clear(r) or not its or names and r["g"] not in names:
            continue
        slope, mx, my = its["slope"], r["mx"], r["my"]
        at = lambda x, slope=slope, mx=mx, my=my: my + slope * (x - mx)
        up = sorted(mx + (m - my) / slope for m in (marks[0], marks[-1]))
        a, b = max(r["x0"], across[0], up[0]), min(r["x1"], across[-1], up[1])
        if a >= b:
            continue
        one = {"name": r["g"], "ends": [[a, at(a)], [b, at(b)]]}
        if kind != "orthogonal":
            n, t = r["n"], _wide(r["n"] - 2)
            s = r["sy"] * math.sqrt(max(0.0, 1 - r["r"] ** 2) * (n - 1) / (n - 2))
            xs = [a + (b - a) * i / POINTS for i in range(POINTS + 1)]
            side = [t * s * math.sqrt(1 / n + (x - mx) ** 2 / ((n - 1) * r["sx"] ** 2)) for x in xs]
            held = lambda y: min(max(y, marks[0]), marks[-1])
            one["band"] = [[x, held(at(x) - w), held(at(x) + w)] for x, w in zip(xs, side)]
        made.append(one)
    return made
