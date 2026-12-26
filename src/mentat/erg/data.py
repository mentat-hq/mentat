"""A data file as charts and statistics read it: one Parquet copy with clean numbers and times, and what is in each column.

The copy is made once per file and shared by all chats: ~/.local/share/mentat/data/<key>/, never in the project. A changed
file gets a new one, and a copy nobody used for KEEP days goes away. A ghost chat passes its own `home` and deletes it.
A Parquet file is read where it is, without a copy.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from . import columns, duck, tall
from .columns import MANY, Column

FORMAT = 2  # of the copy: a higher one makes all copies again
KEEP = 30
TIMEOUT = 3600  # seconds to read a file, once
READS = (".csv", ".tsv", ".txt", ".parquet")
_UNEVEN = "its rows don't all have the same number of cells"
_WIDE = (b"\xff\xfe", b"\xfe\xff")  # how a UTF-16 file begins
_WHOLE = re.compile(r"U?(TINY|SMALL|BIG|HUGE)?INT(EGER)?$")


@dataclass
class Table:
    rows_sql: str  # what to read FROM in a query
    files: list[Path]  # and the files it may touch
    source: str
    rows: int
    columns: dict[str, Column]
    notes: list[str]  # how it was read, for the answer
    tall: tall.Tall | None = None  # one column says what was measured in each row


def folder() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "mentat" / "data"


def table(path: str | Path, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None) -> Table:
    """The file as a table, read and copied now if this version of it is new."""
    path, home = Path(path).resolve(), home or folder()
    if not path.is_file():
        raise duck.DataError(f"there is no file {path.name}")
    if path.suffix.lower() not in READS:
        raise duck.DataError(f"{path.name} can't be read as a table. It works with {', '.join(READS)}")
    was = path.stat()
    place = home / hashlib.sha256(f"{FORMAT}\n{path}\n{was.st_size}\n{was.st_mtime_ns}".encode("utf-8", "surrogateescape")).hexdigest()[:20]
    about = _saved(place)
    if about is None:
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        _sweep(home, str(path), place)
        say(f"Reading {path.name} ({was.st_size / 1e6:,.0f} MB), once" if was.st_size > 50e6 else f"Reading {path.name}")

        def ask(sql, files, **more):
            return duck.query(sql, files, stopped=stopped, say=say, timeout=TIMEOUT, **more)
        with duck.scratch(home) as tmp:
            new = Path(tmp, "new")
            new.mkdir()
            about = (_parquet if path.suffix.lower() == ".parquet" else _text)(path, Path(tmp), new / "table.parquet", ask)
            now = path.stat()
            if (now.st_size, now.st_mtime_ns) != (was.st_size, was.st_mtime_ns):
                raise duck.DataError(f"{path.name} changed while it was read. Try again")
            (new / "about.json").write_text(json.dumps(about | {"source": str(path)}), encoding="utf-8")
            try:
                new.rename(place)
            except OSError:  # another chat was faster
                pass
        if (about := _saved(place)) is None:
            raise duck.DataError(f"the copy of {path.name} couldn't be saved in {home}")
    os.utime(place)
    file = path if about["direct"] else place / "table.parquet"
    fixed = ", ".join(f"{sql} AS {duck.name(c)}" for c, sql in about["fixes"].items())
    return Table(f"(SELECT * {f'REPLACE ({fixed}) ' if fixed else ''}FROM read_parquet({duck.file(file)}))", [file], str(path), about["rows"],
                 {k: Column(**c) for k, c in about["columns"].items()}, about["notes"], tall.Tall(**about["tall"]) if about["tall"] else None)


def _saved(place: Path) -> dict | None:
    try:
        return json.loads((place / "about.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:  # half written, as after a power cut
        shutil.rmtree(place, ignore_errors=True)
        return None


def _sweep(home: Path, source: str, keep: Path) -> None:
    """Copies of older versions of this file, and those not used for long."""
    for place in home.glob("[0-9a-f]*"):
        try:
            old = time.time() - place.stat().st_mtime > KEEP * 86400
            if place != keep and (old or (_saved(place) or {}).get("source") == source):
                shutil.rmtree(place, ignore_errors=True)
        except OSError:
            continue


def _text(path: Path, tmp: Path, to: Path, ask: Callable) -> dict:
    """First every cell as text, then each column as what it is, so that one odd cell far down can't change or stop the rest."""
    raw, read, broken = tmp / "raw.parquet", path, False
    with path.open("rb") as f:
        head = f.read(4096)
    if b"\0" in head and head[:2] not in _WIDE:
        raise duck.DataError(f"{path.name} isn't a text file")
    if head[:2] in _WIDE:
        read = _utf8(path, tmp / "utf8.csv", "utf-16")
    save = "COPY (SELECT nullif(trim(COLUMNS(*), ' ' || chr(9) || chr(160)), '') FROM read_csv({}, all_varchar=true, comment=''{})) TO {} (FORMAT parquet)"
    try:
        for again in (True, False):
            try:
                how, above = _dialect(read, ask)
                ask(save.format(duck.file(read), how, duck.text(raw)), [read], write=raw)
                break
            except duck.DataError as e:
                if not again or not re.search(r"utf-?8|unicode|encoded|invalid byte", str(e), re.I):
                    raise
                broken = _is_utf8(head)
                read = _utf8(path, tmp / "utf8.csv", "utf-8" if broken else "cp1252")
        names = [r["column_name"] for r in ask(f"DESCRIBE SELECT * FROM {duck.file(raw)}", [raw])[0]]
        rows = ask(f"SELECT count(*) n FROM {duck.file(raw)}", [raw])[0][0]["n"]
        if not rows:
            raise duck.DataError("it has no rows")
        if above >= rows and above > 5 or len(names) == 1 and re.search(r"[,;\t|]", names[0]):
            raise duck.DataError(_UNEVEN)
    except duck.DataError as e:
        line = re.search(r"Line: (\d+).*Expected Number of Columns: (\d+) Found: (\d+)", str(e))
        why = f"line {line[1]} has {line[3]} cells, not {line[2]}" if line else _UNEVEN if "sniffing" in str(e) else e
        raise duck.DataError(f"{path.name} can't be read as a table: {why}") from None
    fixes, zones, notes = columns.read(names, duck.file(raw), ";" in how, lambda sql: ask(sql, [raw]))
    views = [f"CREATE TEMP VIEW v{i} AS SELECT {part} FROM {duck.file(raw)};"
             for i, part in enumerate(columns.parts(f"{fixes.get(c, duck.name(c))} AS {duck.name(c)}" for c in names))]
    every = " POSITIONAL JOIN ".join(f"v{i}" for i in range(len(views)))  # side by side: one statement can't name thousands of columns
    ask([columns.MACROS, *views, f"COPY (SELECT * FROM {every}) TO {duck.text(to)} (FORMAT parquet, COMPRESSION zstd)"], [raw], write=to)
    if broken:
        notes.insert(0, "it has damaged letters, shown as \ufffd")
    if "header=false" in how:
        notes.insert(0, "its first line holds no names, so the columns are called column0, column1 and so on")
    if above:
        notes.insert(0, f"the first {f'{above} lines aren' if above > 1 else 'line isn'}'t part of the table and {'were' if above > 1 else 'was'} left out")
    return {"direct": False, "fixes": {}, "notes": notes, **_about(duck.file(to), to, zones, ask)}


def _dialect(path: Path, ask: Callable) -> tuple[str, int]:
    """How the cells are separated, and how many lines stand above the table."""
    with path.open("rb") as f:
        head = f.read(1_000_000)
    how, first = "", head.split(b"\n", 1)[0]
    if named := re.fullmatch(rb"\W*sep=(.)\s*", first):  # a line that Excel writes
        how = f", delim={duck.text(named[1].decode('latin-1'))}, skip=1"
    elif apart := _between(head):
        how = f", delim={duck.text(apart)}"
    seen = ask(f"SELECT HasHeader h, SkipRows::INT s, Columns::VARCHAR c FROM sniff_csv({duck.file(path)}, comment=''{how})", [path])[0][0]
    header, above = seen["h"] or not re.search("'type': (?!VARCHAR)", seen["c"]), 0 if "skip=" in how else seen["s"]
    return how + (f", skip={above}" if above else "") + f", header={'true' if header else 'false'}", above


def _between(head: bytes) -> str:
    """; tab or | if one of them separates the cells, because DuckDB takes 0,5;1,25 apart at the commas. Told by the names, which may stand
    under a title: they hold as many of them as most lines do, and no more commas than that."""
    lines = [line for line in re.sub(rb'"[^"]*"', b"", head).splitlines()[:50] if line.strip()]
    for sign in (b";", b"\t", b"|"):
        counts = [line.count(sign) for line in lines]
        most = max(set(counts) - {0}, key=counts.count, default=0)
        if not most or 2 * counts.count(most) < len(lines):
            continue
        at = counts.index(most)
        if lines[at].count(b",") <= most and not (at and lines[at].count(b",") and lines[at - 1].count(b",") == lines[at].count(b",")):
            return sign.decode()
    return ""


def _is_utf8(head: bytes) -> bool:
    """It has letters beyond ASCII and they are UTF-8, so a bad one further down is damage and no other encoding."""
    try:
        return not head[:-4].decode("utf-8", "strict").isascii() if len(head) == 4096 else not head.decode("utf-8").isascii()
    except UnicodeDecodeError as e:
        return e.start > len(head) - 8 and not head[:e.start].isascii()


def _utf8(path: Path, to: Path, letters: str) -> Path:
    """A copy of a file from an older program or from Excel, in the letters DuckDB reads."""
    with path.open(encoding=letters, errors="replace", newline="") as src, to.open("w", encoding="utf-8", newline="") as out:
        shutil.copyfileobj(src, out, 1 << 20)
    return to


def _parquet(path: Path, tmp: Path, to: Path, ask: Callable) -> dict:
    """Read where it lies. Moments with a zone become UTC times, which no setting of this computer changes, and infinity is no value."""
    fixes, zones, floats = {}, {}, []
    for r in ask(f"DESCRIBE SELECT * FROM read_parquet({duck.file(path)})", [path])[0]:
        c, kind = duck.name(r["column_name"]), r["column_type"]
        if kind == "TIMESTAMP WITH TIME ZONE":
            fixes[r["column_name"]], zones[r["column_name"]] = f"make_timestamp(epoch_us({c}))", "UTC"
        elif kind in ("FLOAT", "DOUBLE"):
            floats.append(r["column_name"])
    for part in columns.parts(f"count(*) FILTER (NOT isfinite({c})) AS {c}" for c in map(duck.name, floats)):
        fixes |= {k: f"CASE WHEN isfinite({duck.name(k)}) THEN {duck.name(k)} END" for k, n in ask(f"SELECT {part} FROM read_parquet({duck.file(path)})", [path])[0][0].items() if n}
    source = f"(SELECT * {f'REPLACE ({fixed}) ' if (fixed := ', '.join(f'{sql} AS {duck.name(c)}' for c, sql in fixes.items())) else ''}FROM read_parquet({duck.file(path)}))"
    return {"direct": True, "fixes": fixes, "notes": [], **_about(source, path, zones, ask)}


def _about(source: str, file: Path, zones: dict[str, str], ask: Callable) -> dict:
    """How many rows, and what is in each column."""
    rows = ask(f"SELECT count(*) n FROM {source}", [file])[0][0]["n"]
    if not rows:
        raise duck.DataError(f"{file.name} has no rows")
    kinds = {r["column_name"]: r["column_type"] for r in ask(f"DESCRIBE SELECT * FROM {source}", [file])[0]}
    seen = {}
    for part in columns.parts(f"[{', '.join(f'({w})::VARCHAR' for w in (f'min({c})', f'max({c})', f'count({c})', f'approx_count_distinct({c})'))}] AS {c}" for c in map(duck.name, kinds)):
        seen |= ask(f"SELECT {part} FROM {source}", [file])[0][0]
    few = [c for c, s in seen.items() if int(s[3]) <= MANY * 1.2]
    listed = {c: v for c, (v,) in columns.each(few, source, lambda sql: ask(sql, [file]), "list(DISTINCT v ORDER BY v)").items()}
    found = {}
    for c, kind in kinds.items():
        low, high, full, different = seen[c]
        values = listed.get(c, []) if c in few else None
        values = values if values is not None and len(values) <= MANY else None
        whole = bool(_WHOLE.match(kind))
        what = ("number" if whole or kind.startswith(("DOUBLE", "FLOAT", "DECIMAL")) else "time" if kind.startswith(("DATE", "TIMESTAMP"))
                else "category" if values is not None else "text")
        if values and what == "number":
            values.sort(key=float)
        found[c] = asdict(Column(what, whole, len(values) if values is not None else min(rows, int(different)), rows - int(full),
                                 *(columns.short(x, what, whole) for x in (low, high)), values, zones.get(c, "")))
    one = tall.find(source, {c: Column(**about) for c, about in found.items()}, rows, lambda sql: ask(sql, [file]))
    return {"rows": rows, "columns": found, "tall": asdict(one) if one else None}
