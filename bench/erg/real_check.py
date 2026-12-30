"""The search for a cause on real factory data: code alone, no model. The data stays outside the repo.

  uv run python bench/erg/real_check.py secom ~/.cache/mentat-bench/real-data/secom
  uv run python bench/erg/real_check.py tablets ~/.cache/mentat-bench/real-data/tablets
  uv run python bench/erg/real_check.py bosch ~/.cache/mentat-bench/real-data/bosch

SECOM (UCI, CC BY 4.0): 1,567 rows from a chip factory, 590 sensors without names, a time, and 104 fails without a cause.
 1. Reading: all rows, the time as a time, all 590 sensors as numbers, and each row on its own: the file has no lots, and once a sensor was taken for one.
 2. "What is related to the fails?" Nobody knows the answer, and a weak one is expected. The honest test is the same question
    with the fails moved along the calendar, where every find is false. Pass: at most 5 of 40 such copies give a find.
 3. Real measurements with made-up steps, so that the noise is real and the cause known: 300 rows in a row of one sensor, 20
    to 40 steps as in search_check.py. In one file of eleven a tool with 10 to 40% of the rows reads 1.5 spreads low (the
    spread without outliers). Pass, the same bar as on made-up noise: at most 7% of the clean files blamed, and 85% of the causes found.
Tablets (Scientific Data 2022, PMC8943063, CC BY 4.0): 1,005 batches of 25 products, no machine names. Pass: every batch is
read and joined, and the product comes out as related to hardness, since the products differ by design. The rest is for reading.
Bosch (Kaggle's rules: the data stays where it was downloaded): 1,183,747 parts, about 0.6% fails, and which of 52 stations each
part passed. "Which station" is not "which tool at a step", and the file names no stations in cells: they are in the column
names, and a part passed one if its cells there are filled. mentat doesn't see that by itself yet, so this script makes one
column per station first. The known answer: 4.7% fails at station 32, about 0.6% elsewhere (arxiv.org/abs/1701.00705).
Pass: asked for the fails alone, station 32 is the first find, and at most 2 of 10 copies with the fails moved in time give one.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import os
import random
import re
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).resolve().parent)]
from search_check import tools_of

from mentat.erg import data, duck, layout, search

SENSORS = 590
_kept: dict = {}


def _write(path: Path, head: list[str], rows: list[list]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([head, *rows])
    return path


def _ask(t: data.Table):
    return lambda sql: duck.query(sql, t.files, timeout=600)


def _say(found: search.Result | None, most: int = 6) -> None:
    if not found:
        print("   too few rows to search")
        return
    print(f"   {found.units:,} of {found.of:,} units, {found.searched} columns searched, {len(found.turns)} change too seldom, {len(found.rounds)} in strict turn, {len(found.clear())} clear, {found.far} far readings")
    if found.copies:
        print("   the measurement again: " + ", ".join(f"{c} (r={r:+.4f})" for c, r in found.copies[:most]))
    for f in found.finds[:most]:
        what = ", ".join(f"{t.name} {t.gap:+.3g} (n={t.units}, p={t.p:.3f})" for t in f.tools[:3]) if f.tools else f"r={f.line.r:+.2f}" if f.line else ""
        print(f"   {'*' if f.p < 0.05 else ' '} {f.column}: p={f.p:.3f}  {what}{f'  same rows as {f.same}' if f.same else ''}{f'  behind {f.behind}' if f.behind else ''}{'  by its far readings' if f.wild else ''}{f'  nearly the measurement, r={f.near:+.2f}' if f.near else ''}")


def secom_rows(folder: Path) -> tuple[list[str], list[list[str]]]:
    """In the order of time: the time, the fail (1 or 0) and the sensors."""
    cells = [line.split() for line in (folder / "secom.data").read_text().splitlines() if line.strip()]
    labels = [re.match(r'(-?1)\s+"?([^"]+)"?', line) for line in (folder / "secom_labels.data").read_text().splitlines() if line.strip()]
    rows = [[m[2], "1" if m[1] == "1" else "0", *("" if c == "NaN" else c for c in row)] for m, row in zip(labels, cells, strict=True)]
    rows.sort(key=lambda r: datetime.datetime.strptime(r[0], "%d/%m/%Y %H:%M:%S"))
    return ["time", "fail", *(f"s{i:03}" for i in range(len(cells[0])))], rows


def secom(folder: Path, clean: int, planted: int, moved: int, seed: int) -> bool:
    head, rows = secom_rows(folder)
    fails = [r[1] for r in rows]
    print(f"SECOM: {len(rows):,} rows, {len(head) - 2} sensors, {fails.count('1')} fails, {rows[0][0]} to {rows[-1][0]}")
    with tempfile.TemporaryDirectory() as tmp:
        began = time.time()
        t = data.table(_write(Path(tmp, "secom.csv"), head, rows), Path(tmp, "home"))
        kinds = [t.columns[c] for c in head[2:]]
        numbers = sum(c.kind == "number" for c in kinds)
        print(f"1. read in {time.time() - began:.1f} s: {numbers} sensors are numbers, {sum(c.different <= 1 for c in kinds)} never change, {sum(c.empty > t.rows / 2 for c in kinds)} are more than half empty")
        for note in t.notes[:5]:
            print("   note:", note)
        other = [f"{c} is {t.columns[c].kind}" for c in head[2:] if t.columns[c].kind != "number" and t.columns[c].different > 0]
        read = t.rows == len(rows) == 1567 and t.columns["time"].kind == "time" and not other
        lay = layout.read(t, _ask(t))
        read = read and not lay.unit and not lay.repeats
        print(f"   {'PASS' if read else 'FAIL'} {'; '.join(other[:5])}")
        print("   " + lay.says().replace("\n", "\n   "))
        began = time.time()
        found = search.search(t.rows_sql, lay, "fail", _ask(t))
        print(f"2. related to the fails, {time.time() - began:.1f} s:")
        _say(found, 10)
        r, false = random.Random(4), 0
        for k in range(moved):
            by = r.randrange(50, len(rows) - 50)
            f = _write(Path(tmp, "moved.csv"), head, [[row[0], fails[(i + by) % len(rows)], *row[2:]] for i, row in enumerate(rows)])
            t = data.table(f, Path(tmp, "home"))
            false += bool(search.search(t.rows_sql, layout.read(t, _ask(t)), "fail", _ask(t)).clear())
        still = false <= moved / 8
        print(f"   {'PASS' if still else 'FAIL'}: {false} of {moved} copies with the fails moved in time give a find")
    values = {}
    for i, name in enumerate(head[2:], 2):
        column = [float(row[i]) if row[i] else None for row in rows]
        full = [v for v in column if v is not None]
        if len(full) > 0.9 * len(rows) and len(set(full)) > 20:
            values[name] = column
    jobs = [(values[name], seed, seed % 11 == 0, name) for seed, name in ((s, random.Random(s).choice(sorted(values))) for s in range(seed, seed + clean + planted))]
    blamed = missed = wrong = causes = empties = 0
    engine_dir = _kept.get("engine")
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_engine, initargs=(engine_dir,)) as pool:
        for bad, cause, said, name, tail in pool.map(_planted, jobs, chunksize=4):
            if cause is None:  # a flat stretch
                continue
            causes, empties = causes + bad, empties + (not bad)
            blamed += not bad and bool(said)
            missed += bad and not said
            wrong += bad and bool(said) and said != cause
            if said != cause and "-v" in _kept:
                print("  ", name, f"planted {cause}" if bad else "clean", "said", said or "nothing", f"(ordinary spread {tail:.1f} times the one without outliers)")
    good = blamed <= 0.07 * empties and missed + wrong <= 0.15 * causes
    print(f"3. {'PASS' if good else 'FAIL'}: {blamed} of {empties} clean files blamed a step; of {causes} planted causes {causes - missed - wrong} found, {wrong} wrong, {missed} missed ({len(values)} sensors used)")
    return read and still and good


def _planted(job: tuple) -> tuple[bool, str | None, str, str, float]:
    column, seed, bad, name = job
    r, n = random.Random(seed + 9_000), 300
    start = r.randrange(len(column) - n)
    y = column[start:start + n]
    full = [v for v in y if v is not None]
    middle = statistics.median(full)
    spread = 1.4826 * statistics.median(abs(v - middle) for v in full)
    if not spread:
        return bad, None, "", name, 0
    uses = [tools_of(r, range(n)) for _ in range(r.randint(20, 40))]
    cause = ""
    if bad:
        s, tool = r.choice([(s, t) for s, use in enumerate(uses) for t in set(use) if 0.1 * n <= use.count(t) <= 0.4 * n and sum(a != b for a, b in zip(use, use[1:])) > 60])
        y, cause = [v if v is None or uses[s][i] != tool else v - 1.5 * spread for i, v in enumerate(y)], f"step{s + 1}=T{tool + 1}"
    names = [f"step{s + 1}" for s in range(len(uses))]
    with tempfile.TemporaryDirectory() as tmp:
        f = _write(Path(tmp, "t.csv"), [*names, "y"], [[*(f"T{u[i] + 1}" for u in uses), "" if v is None else v] for i, v in enumerate(y)])
        found = search.search(f"read_csv({duck.file(f)})", layout.Layout(None, n, names, ["y"], {}, None), "y", lambda sql: duck.query(sql, [f]))
    clear = found.clear() if found else []
    return bad, cause, f"{clear[0].column}={clear[0].tools[0].name}" if clear else "", name, statistics.stdev(full) / spread


def tablets(folder: Path) -> bool:
    def rows(name):
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f, delimiter=";"))
    process, lab = rows("Process.csv"), {(r["batch"], r["code"]): r for r in rows("Laboratory.csv")}
    joined = [{**p, **{k: v for k, v in lab[p["batch"], p["code"]].items() if k not in p}} for p in process if (p["batch"], p["code"]) in lab]
    print(f"Tablets: {len(process):,} batches, {len(joined):,} with their laboratory row")
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("Process.csv", "Laboratory.csv"):
            t = data.table(folder / name, Path(tmp, "home"))
            print(f"{name}: {t.rows:,} rows, {len(t.columns)} columns: " + "; ".join(f"{c}: {about.says()[:60]}" for c, about in list(t.columns.items())[:60]))
            for note in t.notes:
                print("   note:", note)
        head = list(joined[0])
        t = data.table(_write(Path(tmp, "tablets.csv"), head, [[r[c] for c in head] for r in joined]), Path(tmp, "home"))
        lay = layout.read(t, _ask(t))
        print(lay.says())
        product = None
        measured = [c for c in lay.numbers if re.search(r"av_hardness|^drug release average|^total impurities|^total_waste", c, re.IGNORECASE)]
        hard = [c for c in measured if "hard" in c.lower()]
        alike = lambda c: tuple(x for x in head if x != c and x.split("_")[0].lower() == c.split("_")[0].lower())
        for y in measured:
            print(f"related to {y}, all products:")
            found = search.search(t.rows_sql, lay, y, _ask(t), leave=alike(y))
            _say(found)
            if y in hard and found:
                product = product or any(f.column == "code" for f in found.clear())
        big = statistics.mode(r["code"] for r in joined)
        f = _write(Path(tmp, "one.csv"), head, [[r[c] for c in head] for r in joined if r["code"] == big])
        t = data.table(f, Path(tmp, "home"))
        lay = layout.read(t, _ask(t))
        for y in measured:
            print(f"related to {y}, product {big} alone, {t.rows} batches:")
            if y in lay.numbers:
                _say(search.search(t.rows_sql, lay, y, _ask(t), leave=alike(y)))
    good = len(joined) == len(process) == 1005 and bool(product)
    print(f"{'PASS' if good else 'FAIL'}: {len(joined)} batches read and joined, product {'found' if product else 'not found'} as related to {', '.join(hard) or 'hardness (no such column)'}")
    return good


def bosch(folder: Path) -> bool:
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        read = {}
        for name in ("train_date.csv", "train_numeric.csv"):
            began = time.time()
            read[name] = t = data.table(folder / name, Path(tmp, "home"))
            kinds = collections.Counter(c.kind for c in t.columns.values())
            print(f"{name}: {t.rows:,} rows and {len(t.columns):,} columns read in {time.time() - began:.0f} s, {dict(kinds)}, notes: {t.notes[:3]}", flush=True)
        dates, numbers = read.values()
        stations = collections.defaultdict(list)
        for c in dates.columns:
            if m := re.match(r"(L\d+_S\d+)_D", c):
                stations[m[1]].append(duck.name(c))
        first = {s: f"coalesce({', '.join(cs)})" if len(cs) > 1 else cs[0] for s, cs in stations.items()}
        parts, files = Path(tmp, "parts.parquet"), [*dates.files, *numbers.files]
        duck.query(f"""COPY (SELECT TIMESTAMP '2000-01-01' + to_minutes((begun * 6)::BIGINT) AS begun, Response AS fail, {", ".join(f"CASE WHEN {s} IS NOT NULL THEN 'passed' END AS {s}" for s in first)}
          FROM (SELECT Id, least({", ".join(first)}) begun, * EXCLUDE (Id) FROM (SELECT Id, {", ".join(f"{sql} AS {s}" for s, sql in first.items())} FROM {dates.rows_sql}))
          JOIN (SELECT Id, Response FROM {numbers.rows_sql}) USING (Id) ORDER BY begun, Id) TO {duck.text(parts)} (FORMAT parquet)""", files, write=parts, timeout=1800)
        t = data.table(parts, Path(tmp, "home"))
        lay = layout.read(t, _ask(t))
        print(lay.says())
        rates = _ask(t)(f"SELECT avg(fail)::DOUBLE every, {', '.join(f'[count({s}), avg(fail) FILTER ({s} IS NOT NULL)]::DOUBLE[] {s}' for s in first)} FROM {t.rows_sql}")[0][0]
        every = rates.pop("every")
        print(f"fails: {every:.2%} of all; the highest: " + ", ".join(f"{s} {r:.2%} of {n:,.0f}" for s, (n, r) in sorted(rates.items(), key=lambda x: -(x[1][1] or 0))[:5]))
        began = time.time()
        found = search.search(t.rows_sql, lay, "fail", _ask(t))
        print(f"related to the fails, {time.time() - began:.0f} s:")
        _say(found, 10)
        right = bool(found.clear()) and found.clear()[0].column.endswith("_S32") and max(found.finds[0].tools, key=lambda x: x.gap).name == "passed"
        r, false, copy = random.Random(4), 0, Path(tmp, "moved.parquet")
        for _ in range(10):
            copy.unlink(missing_ok=True)
            by = r.randrange(t.rows // 20, t.rows - t.rows // 20)
            duck.query(f"""COPY (SELECT a.* EXCLUDE (num, fail, {duck.name(t.row)}), b.fail FROM (SELECT *, row_number() OVER () - 1 num FROM {t.rows_sql}) a
              JOIN (SELECT fail, (row_number() OVER () - 1 + {by}) % {t.rows} num FROM {t.rows_sql}) b USING (num) ORDER BY num) TO {duck.text(copy)} (FORMAT parquet)""", t.files, write=copy, timeout=600)
            moved = search.search(f"read_parquet({duck.file(copy)})", lay, "fail", lambda sql: duck.query(sql, [copy], timeout=600))
            false += bool(moved.clear())
    good = right and false <= 2
    print(f"{'PASS' if good else 'FAIL'}: station 32 is {'' if right else 'not '}the first find; {false} of 10 copies with the fails moved in time give a find")
    return good


def _engine(folder: str | None) -> None:
    if folder:
        from mentat import engine
        engine.DIR = Path(folder)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("what", choices=("secom", "tablets", "bosch"))
    p.add_argument("folder", type=Path)
    p.add_argument("--clean", type=int, default=1000)
    p.add_argument("--planted", type=int, default=100)
    p.add_argument("--moved", type=int, default=40)
    p.add_argument("--seed", type=int, default=0, help="another one draws other files for SECOM's third part")
    p.add_argument("--engine", help="folder of mentat's engine, if not the usual one")
    p.add_argument("-v", action="store_true", help="name the files it got wrong")
    a = p.parse_args()
    _engine(a.engine)
    _kept.update({"engine": a.engine} | ({"-v": True} if a.v else {}))
    folder = a.folder.expanduser()
    return 0 if (secom(folder, a.clean, a.planted, a.moved, a.seed) if a.what == "secom" else {"tablets": tablets, "bosch": bosch}[a.what](folder)) else 1


if __name__ == "__main__":
    sys.exit(main())
