"""A data file as charts and statistics read it: one Parquet copy with clean numbers and times, and what is in each column.

The copy is made once per file and shared by all chats: ~/.local/share/mentat/data/<key>/, never in the project. A changed
file gets a new one, and a copy nobody used for KEEP days goes away. A ghost chat passes its own `home` and deletes it.
A Parquet file is read where it is, without a copy. For a JMP table the copy also holds what JMP keeps beside the values.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

from . import columns, duck, jmp, missing, tall
from .columns import MANY, Column

FORMAT = 9  # of the copy: a higher one makes all copies again, as after a change to jmp.py or scrub.py, whose text it keeps
KEEP = 30
ROOM = 8_000  # letters of the SQL that mends columns while a chart reads them, since one statement can't name thousands of them
TIMEOUT = 3600  # seconds to read a file, once
READS = (".csv", ".tsv", ".txt", ".parquet", ".jmp")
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
    row: str  # the column of rows_sql with a row's place in the file: charts that draw some of the rows draw the same ones under every filter
    tall: tall.Tall | None = None  # one column says what was measured in each row
    beside: str = ""  # formulas, scripts and notes of a JMP table, as text
    holds: str = ""  # the same in one sentence
    said: list[str] = field(default_factory=list)  # what the steps of a mentat file did to its rows
    read: float = 0  # when a database was asked for them (fetched.py)
    left: list = field(default_factory=list)  # of the rows that were picked before the read (pick.py), what the database didn't settle
    mended: list[str] = field(default_factory=list)  # columns whose cells rows_sql changes as it reads them
    as_is: str = ""  # rows_sql with each row's number, from 0, and behind it those columns as the file has them


def folder() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "mentat" / "data"


def table(path: str | Path, home: Path | None = None, stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None) -> Table:
    """The file as a table, read and copied now if this version of it is new."""
    path = Path(path).resolve()
    if not path.is_file():
        raise duck.DataError(f"there is no file {path.name}")
    if path.suffix.lower() not in READS:
        raise duck.DataError(f"{path.name} can't be read as a table. It works with {', '.join(READS)}")
    was = path.stat()

    def make(tmp: Path, to: Path, ask: Callable) -> dict:
        say(f"Reading {path.name} ({was.st_size / 1e6:,.0f} MB), once" if was.st_size > 50e6 else f"Reading {path.name}")
        about = {".parquet": _parquet, ".jmp": _jmp}.get(path.suffix.lower(), _text)(path, tmp, to, ask)
        now = path.stat()
        if (now.st_size, now.st_mtime_ns) != (was.st_size, was.st_mtime_ns):
            raise duck.DataError(f"{path.name} changed while it was read. Try again")
        return about
    return once(_version(path, was), str(path), make, home, stopped, say)


def _version(path: Path, was: os.stat_result) -> str:
    return f"{path}\n{was.st_size}\n{was.st_mtime_ns}"


class Wait(Exception):
    """This would read much, or ask a database, and nobody said to do that now."""


def _place(version: str, home: Path) -> Path:
    return home / hashlib.sha256(f"{FORMAT}\n{version}".encode("utf-8", "surrogateescape")).hexdigest()[:20]


def kept(version: str, home: Path | None = None) -> bool:
    """Whether once() would only look it up."""
    return _saved(_place(version, home or folder())) is not None


def kept_file(path: Path, home: Path | None = None) -> bool:
    """Whether table() would only look this file up."""
    path = path.resolve()
    return kept(_version(path, path.stat()), home)


def once(version: str, source: str, make: Callable[[Path, Path, Callable], dict], home: Path | None = None, stopped: Callable[[], bool] = lambda: False,
         say: Callable[[str], None] = lambda text: None, versions: int = 1, again: bool = False) -> Table:
    """The table that `make` puts at its second argument and tells about, made only if this version isn't kept yet. Of one `source` the newest `versions` stay. `again` makes it anew, and
    the one that is kept stays until then.
    `make` gets a folder for its own use, and duck.query as `ask`."""
    home = home or folder()
    place = _place(version, home)
    about = _saved(place)
    if about is None or again:
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        _sweep(home, source, place, versions)

        def ask(sql, files, **more):
            return duck.query(sql, files, stopped=stopped, say=say, timeout=TIMEOUT, **more)
        with duck.scratch(home) as tmp:
            new = Path(tmp, "new")
            new.mkdir()
            about = make(Path(tmp), new / "table.parquet", ask)
            (new / "about.json").write_text(json.dumps(about | {"source": source}), encoding="utf-8")
            if again:
                with contextlib.suppress(OSError):
                    place.rename(Path(tmp, "old"))
            try:
                new.rename(place)
            except OSError:  # another chat was faster
                about = _saved(place)
        if about is None:
            raise duck.DataError(f"the copy of {Path(source).name} couldn't be saved in {home}")
    with contextlib.suppress(OSError):  # another chat puts newer rows there
        os.utime(place)
    file = Path(source) if about["direct"] else place / "table.parquet"
    row, number, zero = "mentat row", "file_row_number", "file_row_number"
    while row in about["columns"]:
        row += " "
    if number in {c.lower() for c in about["columns"]}:  # DuckDB would take the file's own column of that name
        number, zero = "row_number() OVER ()", "row_number() OVER () - 1"
    raw = f"read_parquet({duck.file(file)})"
    return Table(_fixed(raw, about["fixes"], f", {number} AS {duck.name(row)}"), [file], source, about["rows"],
                 {k: Column(**c) for k, c in about["columns"].items()}, about["notes"], row, tall.Tall(**about["tall"]) if about["tall"] else None, about.get("beside", ""), about.get("holds", ""), about.get("said", []), about.get("read", 0), about.get("left", []),
                 [*about["fixes"]], _fixed(raw, about["fixes"], "".join(f", {part}" for part in (zero, *map(duck.name, about["fixes"])))))


def _saved(place: Path) -> dict | None:
    try:
        return json.loads((place / "about.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:  # half written, as after a power cut
        shutil.rmtree(place, ignore_errors=True)
        return None


def _sweep(home: Path, source: str, keep: Path, versions: int = 1) -> None:
    """Copies that nobody used for long, and all but the newest of this source: with `keep`, which is new, `versions` stay."""
    found = []
    for place in home.glob("[0-9a-f]*"):
        try:
            found.append((place.stat().st_mtime, place))
        except OSError:
            continue
    same = 1
    for used, place in sorted(found, reverse=True):
        mine = place != keep and (_saved(place) or {}).get("source") == source
        same += mine
        if place != keep and (mine and same > versions or time.time() - used > KEEP * 86400):
            shutil.rmtree(place, ignore_errors=True)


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
        if above >= rows and above > 5 and not head.startswith(b"#") or len(names) == 1 and re.search(r"[,;\t|]", names[0]):
            raise duck.DataError(_UNEVEN)
    except duck.DataError as e:
        line = re.search(r"Line: (\d+).*Expected Number of Columns: (\d+) Found: (\d+)", str(e))
        why = f"line {line[1]} has {line[3]} cells, not {line[2]}" if line else _UNEVEN if "sniffing" in str(e) else e
        raise duck.DataError(f"{path.name} can't be read as a table: {why}") from None
    fixes, more, notes = columns.read(names, duck.file(raw), ";" in how, lambda sql: ask(sql, [raw]))
    _mended(raw, names, fixes, to, ask)
    if broken:
        notes.insert(0, "it has damaged letters, shown as \ufffd")
    if "header=false" in how:
        notes.insert(0, "its first line holds no names, so the columns are called column0, column1 and so on")
    if names[0].startswith("# "):
        notes.insert(0, "its first line starts with # and was read as the names of the columns")
    if above:
        notes.insert(0, f"the first {f'{above} lines aren' if above > 1 else 'line isn'}'t part of the table and {'were' if above > 1 else 'was'} left out")
    return {"direct": False, **_about(duck.file(to), to, {}, more, notes, ask)}


def _mended(raw: Path, names: list[str], fixes: dict[str, str], to: Path, ask: Callable) -> None:
    """The copy that stays, with each column as what it is."""
    views = [f"CREATE TEMP VIEW v{i} AS SELECT {part} FROM {duck.file(raw)};"
             for i, part in enumerate(columns.parts(f"{fixes.get(c, duck.name(c))} AS {duck.name(c)}" for c in names))]
    every = " POSITIONAL JOIN ".join(f"v{i}" for i in range(len(views)))  # side by side: one statement can't name thousands of columns
    ask([columns.MACROS, *views, f"COPY (SELECT * FROM {every}) TO {duck.text(to)} (FORMAT parquet, COMPRESSION zstd)"], [raw], write=to)


def _jmp(path: Path, tmp: Path, to: Path, ask: Callable) -> dict:
    """What JMP says about a column goes before what its values look like. Values that JMP counts as missing, such as -999, become empty, with a note."""
    raw, notes, fixes, tries = tmp / "raw.parquet", [], {}, []
    found = jmp.convert(path, raw)
    if not found.rows:
        raise duck.DataError(f"{path.name} has no rows")
    texts = {r["column_name"] for r in ask(f"DESCRIBE SELECT * FROM {duck.file(raw)}", [raw])[0] if r["column_type"] == "VARCHAR"}
    for c in found.columns:
        name, codes = duck.name(c.name), c.missing()
        if codes is None or any(isinstance(code, str) != (c.name in texts) for code in codes):
            notes.append(f"{c.name}: JMP counts some of its values as missing, but mentat couldn't read which, so all are used")
            codes = []
        coded = f"coalesce({name} IN ({', '.join(duck.text(code) if isinstance(code, str) else repr(code) for code in codes)}), false)" if codes else "false"
        fixes[c.name] = real = f"CASE WHEN NOT {coded} THEN {(c.fix or '{}').replace('{}', name)} END"
        if codes or "make_timestamp" in c.fix:
            clock = f"count(*) FILTER ({real} != CAST({real} AS DATE))" if "make_timestamp" in c.fix else "1"
            tries.append(f"[count(*) FILTER ({coded}), {clock}] AS {name}")
    seen = {}
    for part in columns.parts(tries):
        seen |= ask(f"SELECT {part} FROM {duck.file(raw)}", [raw])[0][0]
    for c in found.columns:
        coded, clock = seen.get(c.name, (0, 1))
        if not clock:
            fixes[c.name] = f"CAST({fixes[c.name]} AS DATE)"
        if coded:
            said = " or ".join(code if isinstance(code, str) else f"{code:.15g}" for code in c.missing())
            notes.append(f"{c.name}: {coded:,} of its values {'is' if coded == 1 else 'are'} {said[:80]}, which JMP counts as missing, so {'it counts' if coded == 1 else 'they count'} as empty")
    _mended(raw, [c.name for c in found.columns], fixes, to, ask)
    raw.unlink()
    about = _parquet(to, tmp, to, ask)
    for c in found.columns:
        of = about["columns"][c.name]
        if of["kind"] == "number":
            of["unit"], of["jmp"] = c.unit(), c.kind
        order = {v: i for i, v in enumerate(c.order())}
        if of["kind"] == "category" and order and of["values"] and set(order) & set(of["values"]):
            of["values"].sort(key=lambda v: order.get(v, len(order)))
            of["ranked"] = True
            about["notes"] = [n for n in about["notes"] if not n.startswith(f"{c.name}: its values were put in the order")]
    first = [n for n in found.notes if ": " not in n]  # about the whole table: only the first few notes are listed
    return about | {"direct": False, "notes": first + notes + [n for n in found.notes if n not in first] + about["notes"], "beside": _beside(found), "holds": _holds(found)}


def _beside(found: jmp.Jmp) -> str:
    return "\n".join([f"{c.name}: {said}" for c in found.columns for said in c.said] + [line for script in found.scripts for line in ("", *script.splitlines())]).strip()


def _holds(found: jmp.Jmp) -> str:
    counts = (sum(said.startswith("Formula(") for c in found.columns for said in c.said), "formula"), (len(found.scripts), "script or variable")
    parts = [f"{n:,} {what if n == 1 else {'formula': 'formulas'}.get(what, 'scripts or variables')}" for n, what in counts if n]
    return f"JMP keeps beside the table: {' and '.join(parts)}. They are text that nothing runs, and read_file shows them." if parts else ""


def _dialect(path: Path, ask: Callable) -> tuple[str, int]:
    """How the cells are separated, and how many lines stand above the table."""
    with path.open("rb") as f:
        head = f.read(1_000_000)
    how, notes, first = "", 0, head.split(b"\n", 1)[0]
    if named := re.fullmatch(rb"\W*sep=(.)\s*", first):  # a line that Excel writes
        how = f", delim={duck.text(named[1].decode('latin-1'))}, skip=1"
    else:
        apart, lines = _between(head), head.splitlines()
        how = f", delim={duck.text(apart)}" if apart else ""
        notes, sign = next((i for i, line in enumerate(lines) if not line.startswith(b"#")), 0), (apart or ",").encode()
        said = all(line.startswith(b"# ") for line in lines[:notes]) and (notes > 1 or [bool(re.search(rb"(^|[,;|\t])[-+]?[\d.]", line)) for line in lines[notes:notes + 2]] == [False, True])
        if not said and all(line.count(sign) == lines[notes].count(sign) for line in lines[:notes]):  # a column is called #
            notes = 0

    def sniff(how):
        return ask(f"SELECT HasHeader h, SkipRows::INT s, Columns::VARCHAR c FROM sniff_csv({duck.file(path)}, comment=''{how})", [path])[0][0]
    seen = sniff(how)
    if seen["s"] < notes:  # it took lines with notes for the names or for rows
        how += f", skip={notes}"
        seen = sniff(how)
    header, above = seen["h"] or not re.search("'type': (?!VARCHAR)", seen["c"]), seen["s"]
    if "skip=" in how:
        return f"{how}, header={'true' if header else 'false'}", 0 if named else notes
    return how + (f", skip={above}" if above else "") + f", header={'true' if header else 'false'}", above


def _between(head: bytes) -> str:
    """; tab or | if one of them separates the cells, because DuckDB takes 0,5;1,25 apart at the commas. Told by the names, which may stand
    under a title: they hold as many of them as most lines do, and no more commas than that. A sign that only comes further down is part of a cell."""
    lines, found = [line for line in re.sub(rb'"[^"]*"', b"", head).splitlines() if line.strip() and not line.startswith(b"#")][:50], {}
    for sign in (b";", b"\t", b"|"):
        counts = [line.count(sign) for line in lines]
        most = max(set(counts) - {0}, key=counts.count, default=0)
        if not most or 2 * counts.count(most) < len(lines):
            continue
        at = counts.index(most)
        if lines[at].count(b",") <= most and not (at and lines[at].count(b",") and lines[at - 1].count(b",") == lines[at].count(b",")):
            found[at, -most] = sign.decode()  # of two in the same line the one that gives more columns
    return found[min(found)] if found else ""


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


def _parquet(path: Path, tmp: Path, to: Path, ask: Callable, known: bool = False) -> dict:
    """Read where it lies. Moments with a zone become UTC times, which no setting of this computer changes, and infinity is no value."""
    fixes, more, floats, texts = {}, {}, [], []
    for r in ask(f"DESCRIBE SELECT * FROM read_parquet({duck.file(path)})", [path])[0]:
        c, kind = duck.name(r["column_name"]), r["column_type"]
        if kind == "TIMESTAMP WITH TIME ZONE":
            fixes[r["column_name"]], more[r["column_name"]] = f"make_timestamp(epoch_us({c}))", {"zone": "UTC"}
        elif kind in ("FLOAT", "DOUBLE"):
            floats.append(r["column_name"])
        elif kind == "VARCHAR":
            texts.append(r["column_name"])
    for part in columns.parts(f"count(*) FILTER (NOT isfinite({c})) AS {c}" for c in map(duck.name, floats)):
        fixes |= {k: f"CASE WHEN isfinite({duck.name(k)}) THEN {duck.name(k)} END" for k, n in ask(f"SELECT {part} FROM read_parquet({duck.file(path)})", [path])[0][0].items() if n}
    like = columns.read(texts, f"(SELECT * FROM read_parquet({duck.file(path)}) LIMIT 10000)", False, lambda sql: ask(sql, [path]))[0] if texts else {}
    notes = [f"{c}: the file holds it as text, though it looks like {'dates' if re.search('DATE|wall|utc|strptime|of_', sql.replace(duck.name(c), '')) else 'numbers'}, so it stays text" for c, sql in like.items()]
    return {"direct": True, **_about(f"read_parquet({duck.file(path)})", path, fixes, more, notes, ask, known)}


def _fixed(source: str, fixes: dict[str, str], more: str = "") -> str:
    fixed = ", ".join(f"{sql} AS {duck.name(c)}" for c, sql in fixes.items())
    return f"(SELECT * {f'REPLACE ({fixed}) ' if fixed else ''}{more} FROM {source})"


def _about(raw: str, file: Path, fixes: dict[str, str], more: dict[str, dict], notes: list[str], ask: Callable, known: bool = False) -> dict:
    """How many rows, and what is in each column. Decimals that are all whole become whole numbers, and 20261102 a date.
    `known`: a mentat file says what each column is, so nothing is taken for a date or for a missing value, and there may be no row."""
    source = _fixed(raw, fixes)
    rows = ask(f"SELECT count(*) n FROM {source}", [file])[0][0]["n"]
    if not rows and not known:
        raise duck.DataError(f"{file.name} has no rows")
    kinds = {r["column_name"]: r["column_type"] for r in ask(f"DESCRIBE SELECT * FROM {source}", [file])[0]}
    whole = {c for c, kind in kinds.items() if _WHOLE.match(kind)}
    size = sum(len(sql) + len(c) for c, sql in fixes.items())
    odd = {c: f"count(*) FILTER ({duck.name(c)} != trunc({duck.name(c)}) OR {f'{duck.name(c)} IS NOT NULL AND TRY_CAST({duck.name(c)} AS BIGINT) IS NULL' if kind.startswith('DECIMAL') else f'abs({duck.name(c)}) >= 9e15'})"
           for c, kind in kinds.items() if kind.startswith(("DOUBLE", "FLOAT", "DECIMAL"))}

    def looked(cols, of):
        every = {}
        for part in columns.parts(f"[{', '.join(f'({w})::VARCHAR' for w in (f'min({c})', f'max({c})', f'count({c})', f'approx_count_distinct({c})', odd.get(k, 1)))}] AS {c}" for k, c in zip(cols, map(duck.name, cols))):
            every |= ask(f"SELECT {part} FROM {of}", [file])[0][0]
        return every
    seen = looked(kinds, source)
    # few different values may be steps or codes, where 9999 is one of them
    ends = {} if known else {c: seen[c][:2] for c in kinds if (c in whole or c in odd) and int(seen[c][3]) > MANY and not missing.named(c)}
    emptied = {}
    for c, (test, note) in missing.placeholders(ends, source, lambda sql: ask(sql, [file])).items():
        now = fixes.get(c, duck.name(c))
        if size < ROOM:
            emptied[c] = f"CASE WHEN NOT {test.format(now)} THEN {now} END"
            size += len(emptied[c]) + len(c)
        notes.append(f"{note}, so they count as empty" if c in emptied else f'{note}, but they count in full, since too many columns have such values. Leave them out with "where"')
    fixes |= emptied
    seen |= looked(emptied, _fixed(raw, fixes))
    for c in [c for c in odd if seen[c][4] == "0" and seen[c][2] != "0"]:
        if size < ROOM and int(seen[c][3]) <= MANY * 1.2:  # it may be a group, which is then called 7 and not 7.0
            fixes[c] = f"CAST({fixes.get(c, duck.name(c))} AS BIGINT)"
            size += len(fixes[c]) + len(c)
        whole.add(c)
        seen[c][:2] = (str(int(Decimal(x))) for x in seen[c][:2])
    dates = set() if known else _dates({c: seen[c] for c in kinds if c in whole and seen[c][2] != "0"}, source, fixes, more, notes, lambda sql: ask(sql, [file]))
    source = _fixed(raw, fixes)
    few = [c for c, s in seen.items() if int(s[3]) <= MANY * 1.2]
    listed = {c: v for c, (v,) in columns.each(few, source, lambda sql: ask(sql, [file]), "list(DISTINCT v ORDER BY v)").items()}
    found = {}
    for c, kind in kinds.items():
        low, high, full, different, _ = seen[c]
        values = listed.get(c, []) if c in few else None
        values = values if values is not None and len(values) <= MANY else None
        whole_one = c in whole and c not in dates
        what = ("time" if c in dates else "number" if c in whole or kind.startswith(("DOUBLE", "FLOAT", "DECIMAL")) else "time" if kind.startswith(("DATE", "TIMESTAMP"))
                else "category" if values is not None else "text")
        if values and what == "number":
            values.sort(key=Decimal)
            values = [str(int(Decimal(v))) for v in values] if whole_one else values
        if values and what == "category":
            values, ranked = columns.in_order(values)
            if ranked:
                more[c] = {**more.get(c, {}), "ranked": True}
                notes.append(f"{c}: its values were put in the order {', '.join(values)}")
        found[c] = asdict(Column(what, whole_one, len(values) if values is not None else min(rows, int(different)), rows - int(full),
                                 *(columns.short(x, what, whole_one) for x in (low, high)), values, **more.get(c, {})))
        if what == "category" and values and (alike := _alike(values)):
            notes.append(f"{c}: {' and '.join(alike)} differ only in capital letters and count as different groups")
    one = tall.find(source, {c: Column(**about) for c, about in found.items()}, rows, lambda sql: ask(sql, [file]))
    return {"rows": rows, "fixes": fixes, "notes": notes, "columns": found, "tall": asdict(one) if one else None}


def _dates(able: dict[str, list], source: str, fixes: dict[str, str], more: dict[str, dict], notes: list[str], ask: Callable) -> set[str]:
    """Whole numbers that are dates, such as 20261102, get their fix and their ends as dates."""
    ways = {c: ways for c, (low, high, *_) in able.items() if (ways := columns.as_dates(c, low, high))}
    parts = columns.parts(f"[{', '.join(f'(count(*) FILTER ({good}))::VARCHAR, min(CASE WHEN {good} THEN {sql} END)::VARCHAR, max(CASE WHEN {good} THEN {sql} END)::VARCHAR' for _, good, sql in w)}] AS {duck.name(c)}" for c, w in ways.items())
    found = set()
    for c, got in (item for part in parts for item in ask(f"SELECT {part} FROM {source}")[0][0].items()):
        low, _, full, *_ = able[c]
        for i, (unit, _, sql) in enumerate(ways[c]):
            n, first, last = got[3 * i:3 * i + 3]
            if n == full:
                fixes[c] = sql.replace(duck.name(c), fixes[c]) if c in fixes else sql
                more[c] = {"per": unit}
                notes.append(f"{c}: {columns.first_day(unit, low, first)}")
                able[c][:2] = first, last
                found.add(c)
                break
    return found


def _alike(values: list[str]) -> list[str]:
    """The first few groups of names that differ only in their capitals."""
    same: dict[str, list[str]] = {}
    for v in values:
        same.setdefault(v.casefold(), []).append(v)
    return next((some for some in same.values() if len(some) > 1), [])
