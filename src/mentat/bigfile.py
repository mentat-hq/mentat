"""Files too big to load whole: a 5 GB CSV would need about 15 GB beside the model. Reads take only the part they show, and
they aren't edited: an edit holds a file about 12 times (old and new text, their lines, the diff) and the undo keeps it. A line ends in \\n here, as in rg and sed."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator
from pathlib import Path

from . import lineends

LIMIT = 8 << 20   # bytes; one for reads and edits: a line number read here never reaches an edit that counts lines another way
ROOM = 7000       # characters shown at once: under MAX_TOOL_OUTPUT, so the note after them is never cut off
_CHUNK = 1 << 20  # a multiple of 4, so no chunk ends inside a UTF-16 or UTF-32 character
_HIGH = bytes(range(0x80, 0x100))


def size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0   # whoever opens it says what is wrong


def says(n: int) -> str:
    return f"{n / (1 << 30):.1f} GB" if n >= 1 << 30 else f"{n / (1 << 20):.0f} MB"


def _form(head: bytes) -> tuple[bytes, str]:
    if marked := next((m for m in lineends._MARKS if head.startswith(m[0])), None):
        return marked
    for part in (head, head[:-2]):   # it may end inside a character
        if (codec := lineends.unmarked(part)) != "utf-8":
            return b"", codec
    try:
        return lineends.decode(head.rstrip(_HIGH))[1]   # it may end inside a character
    except ValueError:
        return lineends.UTF8


def _ends(chunk: bytes, newline: bytes) -> Iterator[int]:
    """Where each line of it ends. In UTF-16 the second half of a character and the first of the next can look like \\n."""
    at = -1
    while (at := chunk.find(newline, at + 1)) >= 0:
        if at % len(newline) == 0:
            yield at + len(newline)


def lines(p: Path, start: int, end: int, room: int = ROOM, stopped: Callable[[], bool] = bool) -> tuple[list[str], int, bool]:
    """(lines start to end or as many as fit in `room` characters, how many lines come before them, whether the only line
    was cut). No lines: the file ends before `start`, and the number is all it has."""
    with p.open("rb") as f:
        head = f.read(_CHUNK)
        mark, codec = _form(head)
        newline, before, last = "\n".encode(codec), 0, b""
        f.seek(len(mark))
        while before < start - 1:
            at = f.tell()
            chunk = f.read(_CHUNK)
            if not chunk:
                return [], before + (last not in (b"", newline)), False
            if stopped():
                raise InterruptedError("STOPPED by the person before the lines were found.")
            found = chunk.count(newline) if len(newline) == 1 else sum(1 for _ in _ends(chunk, newline))
            if before + found < start - 1:
                before, last = before + found, chunk[-len(newline):]
                continue
            to = next(itertools.islice(_ends(chunk, newline), start - 2 - before, None))
            before = start - 1
            f.seek(at + to)
        want = 4 * room + 4
        data = f.read(want)
    if codec == "utf-8" and not mark and head.isascii():   # the start didn't say: the first é can come much later
        seen = {c for c in (data if len(data) < want else data.rstrip(_HIGH)).decode(errors="replace") if c > "\x7f"}
        codec = "cp1252" if seen == {"\ufffd"} else codec
    text = data.decode(codec, errors="replace")
    if not text:
        return [], before, False
    got = text.removesuffix("\n").split("\n") if len(data) < want else text.split("\n")
    out, used = [], 0
    for line in got[:end - start + 1]:
        line = line.removesuffix("\r")
        used += len(line) + max(5, len(str(start + len(out)))) + 2   # its number, a space, the line end
        if used > room:
            return (out, before, False) if out else ([line[:room]], before, True)
        out.append(line)
    return out, before, False


def read(p: Path, name: str, start: int, end: int | None, stopped: Callable[[], bool] = bool) -> tuple[str, str]:
    """read_file's answer for such a file, and the text of it that was read."""
    big = says(size(p))
    try:
        got, before, cut = lines(p, start, max(start, end or start + 299), stopped=stopped)
    except InterruptedError as e:
        return str(e), ""
    if not got:
        return f"error: [fix-arg] {name} has only {before} lines.", ""
    body = "\n".join(f"{i:5} {line}" for i, line in enumerate(got, start))
    what = f"only the start of line {start}, which is very long" if cut else f"lines {start}-{start + len(got) - 1}"
    how = ("for the rest of it use a command such as cut, or a script" if cut else
           f"use search(pattern, path='{name}') to find lines, start/end for a part, or a script that goes through it line by line")
    note = f"\n...(showing {what}. {name} is {big}, too big to load whole: {how})"
    return body + note, "\n".join(got)


def outline(p: Path, name: str) -> str:
    """No outline, but its first line: in a table that is the column names."""
    first = lines(p, 1, 1, room=2000)[0]
    return (f"{name} is {says(size(p))}, too big for an outline. Use search(pattern, path='{name}') to find lines, or read_file "
            f"with start and end. It starts with:\n    1 {''.join(first)}")


def no_edit(p: Path, name: str) -> str:
    """Why an edit tool leaves this file alone, or ""."""
    n = size(p)
    return "" if n <= LIMIT else (
        f"error: [fix-arg] nothing written. {name} is {says(n)}, too big for the edit tools. Write the changed text to a new "
        "file with a command or script that goes through it line by line, and tell the person where it is.")
