"""Step 0 of the "two readings" test: does a pass rate comparison change with a choice nobody was asked about? Standard library only.

    python3 detect.py "Did r2 hurt our yield?" lots.csv wafers.csv     prints one JSON line per finding, nothing when there is none

Rules, fixed on Dec 30 2026 before the first run on the 16 saved files and the person's four folders:
- The compared column is the one with a value that the question names. No such column, or no two-valued outcome: silence.
- Rows equal but for spelling count once. The main reading takes the latest row of each repeated key.
- Kind "rare": without a value that at most 10% of the rows have. Kind "repeat": the first row of each key, not the latest.
- It speaks when the gap (named group minus the others) moves by at least 10 points, or by at least 3 points and two standard errors
  of the gap, in all rows or inside one value of another column. A side with under 5 rows is not looked at.
"""
import csv, json, math, re, sys
from datetime import datetime, timezone

RARE, FEW, SIDE, BIG, SMALL = 0.10, 12, 5, 10.0, 3.0
GOOD, BAD = {"1", "pass", "passed", "true", "ok", "yes", "good"}, {"0", "fail", "failed", "false", "nok", "no", "bad"}


def norm(v): return re.sub(r"[^a-z0-9.+:]", "", (v or "").lower())


def when(v):
    try:
        t = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def number(v):
    try: return float(v)
    except ValueError: return None


def load(paths):
    """The biggest table, with the columns of any other whose first shared column is a key there."""
    tables = sorted(([{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(open(p, newline="", encoding="utf-8-sig"))] for p in paths), key=len, reverse=True)
    main = tables[0]
    for other in (t for t in tables[1:] if t):
        shared = [c for c in main[0] if c in other[0]]
        if not shared: continue
        look = {norm(r[shared[0]]): r for r in other}
        if len(look) < len(other): continue
        for r in main:
            for c in other[0]:
                if c not in r: r[c] = look.get(norm(r[shared[0]]), {}).get(c, "")
    return main


def gap(rows, group, name):
    """Named group minus the rest in points, its standard error, both rates."""
    sides = [[r["_ok"] for r in rows if r[group] and (norm(r[group]) == name) == want] for want in (True, False)]
    if min(map(len, sides)) < SIDE: return None
    a, b = (sum(s) / len(s) for s in sides)
    spread = sum((sum(s) + 1) * (len(s) - sum(s) + 1) / (len(s) + 2) ** 2 / len(s) for s in sides)
    return 100 * (a - b), 100 * math.sqrt(spread), round(100 * a, 1), round(100 * b, 1)


def find(question, rows):
    if not rows: return []
    cols = list(rows[0])
    filled = {c: [r[c] for r in rows if r[c]] for c in cols}
    kinds = {c: {norm(v) for v in filled[c]} for c in cols}
    outcome = next((c for c in cols if len(kinds[c]) == 2 and kinds[c] & GOOD and kinds[c] & BAD and kinds[c] <= GOOD | BAD), None)
    times = [c for c in cols if filled[c] and all(when(v) is not None for v in filled[c]) and not all(number(v) is not None for v in filled[c])]
    text = [c for c in cols if c != outcome and c not in times and filled[c] and sum(number(v) is None for v in filled[c]) > len(filled[c]) / 2]
    few = [c for c in text if 2 <= len(kinds[c]) <= FEW]
    words = {norm(w) for w in re.findall(r"[\w.+-]+", question)}
    named = [(c, v) for c in few for v in kinds[c] if v in words]
    if not outcome or not named: return []
    group, name = named[0]
    seen, once = set(), []
    for r in rows:
        same = tuple(norm(r[c]) for c in cols)
        if r[outcome] and same not in seen:
            seen.add(same); once.append({**r, "_ok": norm(r[outcome]) in GOOD})
    if times: once.sort(key=lambda r: when(r[times[0]]) or 0)
    first, last = {}, {}
    for r in once:
        key = tuple(norm(r[c]) for c in text)
        first.setdefault(key, r); last[key] = r
    base = list(last.values())
    readings = [("rare", c, v, [r for r in base if norm(r[c]) != v]) for c in few if c != group
                for v in sorted(kinds[c]) if 0 < sum(norm(r[c]) == v for r in base) <= RARE * len(base)]
    if len(first) < len(once): readings.append(("repeat", "", "", list(first.values())))
    found = []
    for kind, col, value, other in readings:
        for c, v in [("", "")] + [(c, v) for c in few if c not in (group, col) for v in sorted(kinds[c])]:
            a, b = (gap([r for r in part if not c or norm(r[c]) == v], group, name) for part in (base, other))
            if not a or not b: continue
            move = abs(a[0] - b[0])
            if move >= BIG or (move >= SMALL and move >= 2 * a[1]):
                found.append(dict(kind=kind, column=col, value=value, inside=f"{c}={v}" if c else "all", named=name, main=a[2:], other=b[2:], move=round(move, 1), noise=round(a[1], 1), flips=a[0] * b[0] < 0))
    return found


if __name__ == "__main__":
    for f in find(sys.argv[1], load(sys.argv[2:])): print(json.dumps(f))
