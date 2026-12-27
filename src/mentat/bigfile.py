"""Files too big to load whole: a 5 GB CSV would need about 15 GB beside the model. Reads take only the part they show, and
the big edits are refused. A line ends in \\n here, as in rg and sed."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import lineends

READ = 8 << 20    # over this, only the lines that are shown are read
EDIT = 50 << 20   # over this no edit: it holds the file about 12 times (old and new text, their lines, the diff, the undo)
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
    try:
        return lineends.decode(head.rstrip(_HIGH) if not head.startswith((b"\xff\xfe", b"\xfe\xff")) else head)[1]   # it may end inside a character
    except ValueError:
        return lineends.UTF8


def lines(p: Path, start: int, end: int, room: int = ROOM, stopped: Callable[[], bool] = bool) -> tuple[list[str], int, bool]:
    """(lines start to end or as many as fit in `room` characters, how many lines come before them, whether the only line
    was cut). No lines: the file ends before `start`, and the number is all it has."""
    with p.open("rb") as f:
        mark, codec = _form(f.read(_CHUNK))
        newline, before, last = "\n".encode(codec), 0, b""
        f.seek(len(mark))
        while before < start - 1:
            at = f.tell()
            chunk = f.read(_CHUNK)
            if not chunk:
                return [], before + (last not in (b"", newline)), False
            if stopped():
                raise InterruptedError("STOPPED by the person before the lines were found.")
            found = chunk.count(newline)
            if before + found < start - 1:
                before, last = before + found, chunk[-len(newline):]
                continue
            to = 0
            for _ in range(start - 1 - before):
                to = chunk.index(newline, to) + len(newline)
            before = start - 1
            f.seek(at + to)
        want = 4 * room + 4
        data = f.read(want)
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
    note = (f"\n...(showing {what}. {name} is {big}, too big to load whole: use search(pattern, path='{name}') to find "
            "lines, start/end for a part, or a command or script that goes through it line by line)")
    return body + note, "\n".join(got)


def no_edit(p: Path, name: str) -> str:
    """Why an edit tool leaves this file alone, or ""."""
    n = size(p)
    return "" if n <= EDIT else (
        f"error: [fix-arg] nothing written. {name} is {says(n)}, too big for the edit tools. Write the changed text to a new "
        "file with a command or script that goes through it line by line, and tell the person where it is.")
