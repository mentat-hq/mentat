"""A JMP data table (.jmp) as a Parquet file DuckDB can read, with what JMP keeps beside it: scripts, formulas, notes, the kind of each column.

JMP has not published the format. This follows what others found out, all under the MIT license (their notices: THIRD_PARTY_NOTICES.md):
readjmp (readjmp authors) for the walk from record to record, JMPReader.jl (Jaakko Ruohio) for the codes of dates and the packed text,
JMPReader (Thomas K. Reynolds) and jmpread (Joseph Hill) for columns with a list of allowed values.

Every record says how long it is, so each column has to end exactly where the next one starts. Whatever doesn't add up or isn't known
stops the reading: a wrong number must never come out of here. Scripts are text for people and the model, nothing runs them.
"""
from __future__ import annotations

import os
import re
import struct
import zlib
from array import array
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import repeat
from math import inf
from pathlib import Path
from typing import BinaryIO

from . import duck
from .scrub import clean, clean_value

EPOCH = 2_082_844_800  # seconds from JMP's 1904 to 1970
PAGE = 100_000  # rows that are held at once
BIG = 1 << 26  # bytes of text in one page, about
MOST = 1 << 29  # bytes that are read in one go, so a made-up file can't fill the memory
MARK = "JMP row mark"
HIDDEN = "a script or formula speaks of a password that could not be taken out for sure, so it is not shown"
_SELECTED = 1
_DATES = {0x65, 0x66, 0x67, 0x6E, 0x6F, 0x70, 0x71, 0x72, 0x75, 0x76, 0x7A, 0x7F, 0x88, 0x8B}
_TIMES = {0x69, 0x6A, 0x73, 0x74, 0x77, 0x78, 0x79, 0x7B, 0x7C, 0x7D, 0x7E, 0x80, 0x81, 0x82, 0x86, 0x87, 0x89, 0x8A}
_SPANS = {0x0C, 0x6B, 0x6C, 0x6D, 0x83, 0x84, 0x85}
_PLAIN = {0x00, 0x03, 0x42, 0x43, 0x44, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x59, 0x5E, 0x5F, 0x60, 0x63}
_KINDS = {0: "continuous", 1: "ordinal", 2: "nominal"}
_VALUE = r'(?:"([^"\\]*)"|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?))'
_INT, _DOUBLE, _BYTES = 1, 5, 6  # Parquet's numbers for how values lie in the file


@dataclass
class Column:
    name: str
    kind: str  # continuous, ordinal or nominal, as JMP says it
    said: list[str]  # its formula, value order, notes and so on, as JMP's own text
    fix: str = ""  # SQL that turns the stored value into the real one, with {} for the column


    def _list(self, name: str) -> str | None:
        """What stands between the brackets of a property, None if the column has none of that name."""
        return next((m[1].strip() for s in self.said if (m := re.fullmatch(rf'"?{name}"?\s*\((.*)\)\s*', s, re.S | re.I))), None)

    def missing(self) -> list[float | str] | None:
        """The values that JMP counts as missing, such as -999. None if it names some that can't be read."""
        if (said := self._list("Missing Value Codes")) is not None:
            return _values(said)
        return None if any(re.match(r"(\W*Set Property)?\W*Missing Value Code", s, re.I) for s in self.said) else []

    def order(self) -> list[float | str]:
        """The order JMP puts its values in, if somebody chose one."""
        said = self._list("Value Order") or self._list("Value Ordering") or ""
        return _values(custom[1] if (custom := re.search(r"Custom Order\s*\(\s*(\{[^{}]*\})\s*\)", said)) else said) or []

    def unit(self) -> str:
        said = _values(self._list("Units") or "") or [""]
        return said[0] if len(said) == 1 and isinstance(said[0], str) else ""


def _values(said: str) -> list[float | str] | None:
    """The numbers and texts of a JMP list, None if anything else is in it."""
    said = said[1:-1] if said[:1] == "{" and said[-1:] == "}" else said
    if not re.fullmatch(rf"\s*{_VALUE}\s*(,\s*{_VALUE}\s*)*", said):
        return None
    found = [text if number == "" else float(number) for text, number in re.findall(_VALUE, said)]
    return None if inf in found or -inf in found else found


@dataclass
class Jmp:
    rows: int = 0
    version: str = ""
    columns: list[Column] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class _File:
    """The file from its place on. No read goes past its end, however long a record claims to be."""

    def __init__(self, f: BinaryIO, name: str):
        self.f, self.name, self.size = f, name, os.fstat(f.fileno()).st_size
        self.left = self.size

    def stop(self, why: str) -> duck.DataError:
        return duck.DataError(f"{self.name} can't be read: {why}. Save it as CSV in JMP and open that")

    def take(self, n: int) -> bytes:
        if n > min(self.left, MOST):
            raise self.stop("it is damaged or cut off" if n > self.left else "one part of it is larger than mentat reads at once")
        self.left -= n
        return self.f.read(n)

    def skip(self, n: int) -> None:
        if n > self.left:
            raise self.stop("it is damaged or cut off")
        self.left -= n
        self.f.seek(n, os.SEEK_CUR)

    def one(self, letter: str):
        return struct.unpack("<" + letter, self.take(struct.calcsize("<" + letter)))[0]

    def records(self, count: int, long: str, *wanted: int) -> Iterator[tuple[int, bytes]]:
        for _ in range(count):
            what, n = self.one("H"), self.one(long)
            if what in wanted:
                yield what, self.take(n)
            else:
                self.skip(n)


class _Part(_File):
    """The next `left` bytes of the file, which hold the values of one column."""

    def __init__(self, src: _File, left: int):
        self.src, self.name, self.left = src, src.name, left

    def take(self, n: int) -> bytes:
        if n > min(self.left, MOST):
            raise self.stop("the values of a column don't add up")
        self.left -= n
        return self._more(n)

    def _more(self, n: int) -> bytes:
        return self.src.take(n)


class _Packed(_Part):
    """The same for a column that was packed with gzip: `left` counts what comes out. It is unpacked only as far as it is asked for."""

    def __init__(self, src: _File):
        if src.take(7) != b"\1\0\0\xef\xbe\xfe\xca":
            raise src.stop("a column is packed in an unknown way")
        self.zipped, out = src.one("Q"), src.one("Q")
        super().__init__(src, out)
        self.unzip, self.ready, self.at = zlib.decompressobj(31), b"", 0

    def _more(self, n: int) -> bytes:
        parts = [part] if (part := self.ready[self.at:self.at + n]) else []
        self.at += n
        need = n - len(part)
        while need:
            if self.unzip.eof:
                raise self.stop("it is damaged")
            raw = self.unzip.unconsumed_tail or self.src.take(min(self.zipped, 1 << 16))
            if not self.unzip.unconsumed_tail:
                self.zipped -= len(raw)
            try:
                self.ready = self.unzip.decompress(raw, max(need, 1 << 16))
            except zlib.error:
                raise self.stop("it is damaged") from None
            if not self.ready and not self.zipped:
                raise self.stop("it is damaged")
            parts.append(self.ready[:need])
            self.at = len(parts[-1])
            need -= self.at
        return b"".join(parts)

    def end(self) -> None:
        """Nothing more may come, and gzip's own checksum has to fit."""
        try:
            more = self.ready[self.at:] or self.unzip.decompress(self.unzip.unconsumed_tail + self.src.take(min(self.zipped, 1 << 16)), 1)
        except zlib.error:
            more = b"?"
        if more or self.zipped > 1 << 16 or not self.unzip.eof or self.unzip.unused_data:
            raise self.stop("it is damaged")


def convert(path: Path, to: Path) -> Jmp:
    """Write the table's columns to the Parquet file `to`, one after the other, and tell what else the file holds."""
    with path.open("rb") as f:
        try:
            with to.open("wb") as out:
                return _walk(_File(f, path.name), out)
        except BaseException:
            to.unlink(missing_ok=True)
            raise


def scripts(path: Path) -> list[str]:
    """Only the table's scripts and variables, which stand in front of its columns, without passwords. An empty one stands for what couldn't be read."""
    with path.open("rb") as f:
        found = _walk(_File(f, path.name), None)
    return found.scripts + [""] * bool(found.notes)


def _walk(src: _File, out: BinaryIO | None) -> Jmp:
    sign, version = src.take(4), src.one("I")
    if sign != b"\xff\xff\0\0" or version not in (3, 7, 8):
        old = sign == b"\0\0\xff\xff"
        raise src.stop("it comes from a very old JMP" if old else "it isn't a JMP data table")
    rows, wide, more = src.one("I"), src.one("H"), src.one("H")
    # In front stands a small table that warns an older JMP, and before the newest format a second one
    for newest in (3, 7):
        if more:
            _table(src, newest, rows, wide, None, True)
            version, rows, wide, more = src.one("I"), src.one("Q"), src.one("I"), src.one("H")
    if version not in (7, 8) or more:
        raise src.stop("it comes from JMP 11 or older" if version == 3 else f"its format {version} isn't known")
    found = _table(src, version, rows, wide, out)
    if out and src.left:
        raise src.stop("something unknown stands at its end")
    return found


def _table(src: _File, version: int, rows: int, wide: int, out: BinaryIO | None, warns: bool = False) -> Jmp:
    """`out`: where its columns go. Without it only what stands in front of them is read, but for a table that only warns."""
    new, found, letters, marks = version >= 7, Jmp(rows), "utf-8", b""
    if count := src.one("H"):
        src.one("I")
    for what, data in src.records(count, "I", 6, 18):
        if what == 6:
            name = data.split(b"\0")[0].decode("latin-1").lower()
            letters = {"utf-8": "utf-8", "x-mac-roman": "mac-roman"}.get(name, "")
            if not letters:
                raise src.stop(f"its letters are kept as {name}, which isn't known")
        elif what == 18:
            found.version = (re.findall(rb"Version ([\d.]+)", data) or [b""])[0].decode()

    def text(data: bytes) -> str:
        try:
            return data.decode(letters)
        except UnicodeDecodeError:
            raise src.stop("it holds letters that can't be read") from None
    if new:
        count = src.one("H")
        src.one("Q")
        for what, data in src.records(count, "Q", 3, 16):
            if what == 3:
                whole = _scripts(data, text, found)
                if not whole:
                    found.notes.append("some of the table's scripts or variables couldn't be read")
            elif len(data) == 8 * rows and not marks:
                marks = data[4::8]
            elif data:
                found.notes.append("the marks JMP keeps for rows, such as excluded or hidden, couldn't be read. All rows are used")
        starts = array("Q", src.take(8 * src.one("I")))
    else:
        starts = struct.unpack(f"<{wide}I", data[:4 * wide]) if len(data := src.take(src.one("H"))) >= 4 * wide else ()
    if not out and not warns:
        return found
    if len(starts) != wide and out or wide > src.left:
        raise src.stop("its list of columns is damaged")
    parquet = _Parquet(out, rows, wide, src) if out else None
    for start in starts or repeat(0, wide):
        if start and start != src.f.tell():
            raise src.stop("a column doesn't start where the file says")
        _column(src, version, rows, text, found, parquet)
    if parquet:
        if not found.columns:
            raise src.stop("it has no columns with values")
        if marked := rows - sum(marks.count(plain) for plain in (0, _SELECTED)) if marks else 0:
            found.columns.append(Column(MARK, "nominal", []))
            parquet.write(MARK, _INT, ((len(part), array("i", list(part)).tobytes()) for part in _pages(marks)))
            found.notes.append(f"{marked} rows are marked in JMP, for example as excluded or hidden. They are all used here. The column {MARK} tells them apart")
        names = {c.name.lower() for c in found.columns if c.name and "\0" not in c.name}
        if len(names) < len(found.columns):  # DuckDB would give one of them another name
            raise src.stop("two of its columns have the same name, or one has none that can be used")
        parquet.close()
    return found


def _scripts(data: bytes, text: Callable, found: Jmp) -> bool:
    """Table variables (2: short name, short value) and scripts (3: name and script in one), as text without passwords. Says whether that was all."""
    at = 2
    try:
        for _ in range(int.from_bytes(data[:2], "little")):
            kind, at, parts = data[at], at + 1, []
            for size in {2: (1, 1), 3: (4,)}[kind]:
                n = int.from_bytes(data[at:at + size], "little")
                if at + size + n > len(data):
                    return False
                parts.append(text(data[at + size:at + size + n]))
                at += size + n
            if kind == 2:
                name, value = parts
                found.scripts.append(f"{name}: {clean_value(name, value)}")
            else:
                found.scripts += _open(parts[0], found)
    except (KeyError, IndexError):
        return False
    return True


def _open(script: str, found: Jmp) -> list[str]:
    """The script or formula without its passwords, or nothing and a note."""
    if (safe := clean(script)) is not None:
        return [safe]
    if HIDDEN not in found.notes:
        found.notes.append(HIDDEN)
    return []


def _said(data: bytes, text: Callable, found: Jmp) -> Iterator[str]:
    """What JMP notes about a column, such as Formula(...), Units(...) and Value Order(...). Its name in other languages isn't told."""
    at = 0
    while at + 4 <= len(data):
        n = int.from_bytes(data[at:at + 4], "little")
        at += 4
        if n == 0xFFFFFFFF:
            continue
        if n > len(data) - at:
            return
        if (part := text(data[at:at + n])) and not part.startswith("Aliases("):
            yield from _open(part, found)
        at += n


def _column(src: _File, version: int, rows: int, text: Callable, found: Jmp, parquet: _Parquet | None) -> None:
    new = version >= 7
    name = src.take(src.one("H")) if new else src.take(32)
    kind, model, _, shown, b, c = src.take(6)
    src.take(2 if not new else 5 if kind in (1, 10) else 4)
    allowed, said, count = None, [], src.one("H")
    size = src.one("Q") if new else src.one("I") if count else 0
    for what, data in src.records(count, "Q" if new else "I", 4, 7, 15):
        if what == 4:
            allowed = data
        elif what == 15:
            name = data
        else:
            said += _said(data, text, found)
    if count and not size:
        src.one("I")
    if new:
        count = src.one("H")
        src.one("I")
        list(src.records(count, "I"))
    if not parquet:  # a table that only warns: one column of text
        src.skip(src.one("Q") if new else (b | c << 8) * rows)
        return
    col, start = Column(text(name), _KINDS.get(model, ""), said), len(found.columns)
    packed = kind in (9, 10)
    if packed:
        kind = src.one("B")
    width = {1: c, 255: 1, 254: 2, 252: 4}.get(kind, b)
    if packed:
        part = _Packed(src)
        skip_most = min(4 << 30, (1 << 20) + rows * 64) + 20 * src.size
        if parquet.unpacked + part.left > parquet.most or kind not in (1, 2, 252, 254, 255) and part.left > skip_most:
            raise src.stop("it unpacks to far more than a table of its size should hold")
        parquet.unpacked += part.left
    else:
        part = _Part(src, src.one("Q") if kind == 2 and not width else width * rows)
        if kind == 2 and not b and version == 8:  # its length counts itself
            part.left -= 8
    if kind == 3:
        found.notes.append(f"{col.name}: it holds JMP's marks and colors for rows and was left out")
    elif kind in (1, 252, 254, 255):
        if allowed is not None or width not in (1, 2, 4, 8):
            raise src.stop(f"the numbers of column {col.name} are kept in an unknown way")
        _numbers(part, width, 0 if kind != 1 or b in (0x5E, 0x63) else shown, col, found, parquet)
    elif kind == 2:
        parquet.write(col.name, _BYTES, _texts(part, version, b, allowed, rows, text, packed))
        found.columns.append(col)
        col.fix = "nullif({}, '')"
    elif part.left:
        found.notes.append(f"{col.name}: it holds something that can't be shown in a table and was left out")
    else:
        raise src.stop(f"column {col.name} is of a kind that isn't known")
    if len(found.columns) == start:
        while part.left:
            part.take(min(part.left, 1 << 20))
    if part.left:
        raise src.stop(f"the values of column {col.name} don't add up")
    if packed:
        part.end()


def _pages(cells: Sequence) -> Iterator[Sequence]:
    return (cells[at:at + PAGE] for at in range(0, len(cells), PAGE))


def _numbers(part: _Part, width: int, shown: int, col: Column, found: Jmp, parquet: _Parquet) -> None:
    kind, dated = {1: "b", 2: "h", 4: "i", 8: "d"}[width], width == 8 and shown in _DATES | _TIMES
    far = False

    def pages() -> Iterator[tuple[int, bytes]]:
        nonlocal far
        for at in range(0, parquet.rows, PAGE):
            n = min(PAGE, parquet.rows - at)
            data = part.take(width * n)
            if dated and not far:
                far = any(3e11 < abs(x) < inf for x in array("d", data))
            yield n, data if width >= 4 else array("i", array(kind, data)).tobytes()
    parquet.write(col.name, _DOUBLE if width == 8 else _INT, pages())
    found.columns.append(col)
    if width < 8:
        col.fix = f"CASE WHEN {{}} > {-(1 << 8 * width - 1) + 1} THEN {{}} END"
    else:
        col.fix = "CASE WHEN isfinite({}) THEN {} END"
    if dated and not far:
        col.fix = f"CASE WHEN isfinite({{}}) THEN make_timestamp(CAST(round(({{}} - {EPOCH}) * 1000000) AS BIGINT)) END"
    elif shown in _DATES | _TIMES:
        found.notes.append(f"{col.name}: JMP shows it as a date, but it was kept as its number, the seconds since 1904")
    elif shown in _SPANS:
        found.notes.append(f"{col.name}: it is a length of time, in seconds")
    elif shown not in _PLAIN:
        found.notes.append(f"{col.name}: it was read as a plain number, since the way JMP shows it isn't known (code {shown})")


def _texts(part: _Part, version: int, width: int, allowed: bytes | None, rows: int, text: Callable, packed: bool) -> Iterator[tuple[int, bytes]]:
    """Pages of cells as Parquet keeps them: each with its length in front."""
    def cell(raw: bytes) -> bytes:
        if len(raw) > BIG:
            raise large
        raw = text(raw).encode()
        return struct.pack("<I", len(raw)) + raw

    def counts(size: int, n: int) -> memoryview:
        if size not in (1, 2, 4):
            raise wrong
        return memoryview(part.take(size * n)).cast({1: "B", 2: "H", 4: "I"}[size])

    def listed(places: Sequence[int], pool: dict | list) -> Iterator[tuple[int, bytes]]:
        try:
            cells = list(map(pool.__getitem__, places))
        except LookupError:
            raise wrong from None
        return _fit(cells)
    wrong, large = part.stop("the text of a column doesn't add up"), part.stop("one part of it is larger than mentat reads at once")
    if width:  # each cell as long as the longest, or with a list of allowed values its place in that, all bits set for none
        if allowed is not None:
            none = (1 << 8 * width) - 1
            if allowed[-1:] != b"\0" or not allowed.count(b"\0", 2) == int.from_bytes(allowed[:2], "little") <= none:
                raise wrong
            pool = dict(enumerate(map(cell, allowed[2:].split(b"\0")[:-1]))) | {none: cell(b"")}
        for at in range(0, rows, PAGE):
            n = min(PAGE, rows - at)
            if allowed is not None:
                yield from listed(counts(width, n), pool)
            else:
                data = part.take(width * n)
                cells = [data[i:i + width].split(b"\0", 1)[0] for i in range(0, len(data), width)]
                yield from listed(cells, {c: cell(c) for c in set(cells)})
        return
    if packed:  # it keeps its length once more
        part.one("Q")
    if version == 8:  # each different text once, then the rows point to it
        if part.take(9) != b"\1\xbb\x76\x98\xff\1\0\0\0":
            raise wrong
        different = part.one("Q")
        places, long, pool = counts(part.one("B"), rows), part.one("B"), [cell(b"")]
        held = 0
        while part.left and len(pool) < different <= max(rows + 1, 1 << 20):
            pool.append(cell(part.take(counts(long, 1)[0])))
            held += len(pool[-1]) + 56  # what Python needs for each
            if held > MOST:
                raise large
        if part.left or len(pool) != different:
            raise wrong
        for some in _pages(places):
            yield from listed(some, pool)
        return
    size = part.one("B")
    part.one("I")
    longs = counts(size, rows)
    if sum(longs) != part.left:
        raise wrong
    first = 0
    while first < rows:
        last, size = first, 0
        while last < rows and last - first < PAGE and size < BIG // 4:
            size += longs[last]
            last += 1
        data, at, cells = part.take(size), 0, []
        for n in longs[first:last]:
            cells.append(cell(data[at:at + n]))
            at += n
        yield from _fit(cells)
        first = last


def _fit(cells: list[bytes]) -> Iterator[tuple[int, bytes]]:
    """The cells as one page, or as several when their text is long."""
    if len(cells) > 1 and sum(map(len, cells)) > BIG:
        yield from _fit(cells[:len(cells) // 2])
        yield from _fit(cells[len(cells) // 2:])
    else:
        yield len(cells), b"".join(cells)


class _Parquet:
    """The plainest Parquet file there is: one group of rows, nothing packed, no gaps marked. JMP's numbers go in as they are, without being
    turned into Python's one by one. DuckDB reads it once and writes the packed copy that stays."""

    def __init__(self, out: BinaryIO, rows: int, wide: int, src: _File):
        self.out, self.rows, self.src, self.columns, self.unpacked = out, rows, src, [], 0
        self.most = min(4 << 30, (1 << 30) + rows * wide * 256) + 20 * src.size
        out.write(b"PAR1")

    def write(self, name: str, kind: int, pages: Iterable[tuple[int, bytes]]) -> None:
        start = self.out.tell()
        for n, data in pages:
            self.out.write(_struct((1, 0), (2, len(data)), (3, len(data)), (5, [(1, n), (2, 0), (3, 3), (4, 3)])) + data)
            if self.out.tell() > self.most:
                raise self.src.stop("it unpacks to far more than a table of its size should hold")
        self.columns.append((name, kind, start, self.out.tell() - start))

    def close(self) -> None:
        schema = [[(4, "table"), (5, len(self.columns))]] + [[(1, kind), (3, 0), (4, name), *([(6, 0)] if kind == _BYTES else [])] for name, kind, *_ in self.columns]
        parts = [[(2, _Long(start)), (3, [(1, kind), (2, _Many(5, [0])), (3, _Many(8, [name])), (4, 0), (5, _Long(self.rows)), (6, _Long(size)), (7, _Long(size)), (9, _Long(start))])]
                 for name, kind, start, size in self.columns]
        size = sum(size for *_, size in self.columns)
        end = _struct((1, 1), (2, _Many(12, schema)), (3, _Long(self.rows)), (4, _Many(12, [[(1, _Many(12, parts)), (2, _Long(size)), (3, _Long(self.rows))]])))
        self.out.write(end + struct.pack("<I", len(end)) + b"PAR1")


class _Long(int):
    pass


class _Many(tuple):
    def __new__(cls, kind: int, items: list):
        return super().__new__(cls, (kind, items))


def _struct(*fields: tuple) -> bytes:
    """Thrift's compact way to write a record, as far as Parquet needs it here."""
    out, last = b"", 0
    for number, value in fields:
        kind = 6 if isinstance(value, _Long) else 5 if isinstance(value, int) else 8 if isinstance(value, str) else 9 if isinstance(value, _Many) else 12
        out += bytes([number - last << 4 | kind]) + _value(value)
        last = number
    return out + b"\0"


def _value(value) -> bytes:
    if isinstance(value, int):
        return _varint(value << 1 if value >= 0 else ~(value << 1))
    if isinstance(value, str):
        return _varint(len(value.encode())) + value.encode()
    if isinstance(value, _Many):
        kind, items = value
        n = len(items)
        return (bytes([n << 4 | kind]) if n < 15 else bytes([0xF0 | kind]) + _varint(n)) + b"".join(map(_value, items))
    return _struct(*value)


def _varint(n: int) -> bytes:
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)
