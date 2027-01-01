"""Single readings for a picture, each as its own dot. Of very many some are kept: MOST by chance, so that dense places stay dense, and
besides one from every square of the picture that has any, so that no lone reading gets lost. The same file always gives the same dots."""
from __future__ import annotations

import math
from collections.abc import Callable

from . import chart, data, duck
from .plot import ACROSS, UP

MOST = 2000


def of(d: dict, table: data.Table, across: list[float], marks: list[float], names: list[str], ask: Callable, only: bool = False, most: int = MOST) -> dict:
    """Those between the ends of both axes: [x, y, the number of its group in `names`, its row in the file], how many there are, and how many lie left or right of them.
    `most`: fewer than MOST for one small chart among several. A time counts in seconds. Without a group in d all belong to the first. A group that isn't in `names` is left out with `only`, else it counts as one more."""
    x = "epoch(CAST({x} AS TIMESTAMP))" if table.columns[d["x"]].kind == "time" else "{x}"
    (left, right), (low, high) = (across[0], across[-1]), (marks[0], marks[-1])
    some = f" AND g IN ({', '.join(map(duck.text, names))})" if only else ""
    source = f"(SELECT * FROM {chart._rows(d, table, f'{x}::DOUBLE', '{y}::DOUBLE')} WHERE y BETWEEN {low!r} AND {high!r}{some})"
    inside = f"(SELECT * FROM {source} WHERE x BETWEEN {left!r} AND {right!r})"
    many, aside = ask(f"SELECT count(*) FILTER (x BETWEEN {left!r} AND {right!r}) n, count(*) FILTER (x NOT BETWEEN {left!r} AND {right!r}) aside FROM {source}")[0][0].values()
    if many <= most:
        rows = ask(f"SELECT i, g, x, y FROM {inside} ORDER BY hash(i), i")[0]
    else:
        square = lambda c, a, b, n: f"least({n - 1}, floor(({c} - {a!r}) * {n / ((b - a) or 1)!r}))"
        rows = ask(f"""SELECT DISTINCT ON (i) i, g, x, y FROM (SELECT i, g, x, y FROM {inside} WHERE hash(i) % {many} < {most} UNION ALL
          SELECT unnest(arg_min({{'i': i, 'g': g, 'x': x, 'y': y}}, hash(i))) FROM {inside} GROUP BY {square('x', left, right, ACROSS if most == MOST else ACROSS // 3)}, {square('y', low, high, UP if most == MOST else UP // 2)}) ORDER BY hash(i), i""")[0]
    at = {g: i for i, g in enumerate(names)} if d.get("group") else {"": 0}
    places = lambda a, b: max(0, 7 - math.floor(math.log10((b - a) or 1)))  # finer than a screen shows, since the page also says the numbers
    px, py = places(left, right), places(low, high)
    return {"points": [[round(r["x"], px), round(r["y"], py), at.get(r["g"], len(names)), r["i"]] for r in rows], "of": many, "aside": aside}
