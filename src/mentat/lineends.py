"""A file's own line endings and encoding. Edits see text whose lines end in \\n; the disk keeps what each line of the file
had, its encoding and its byte order mark."""

from __future__ import annotations

import difflib
import re
from pathlib import Path

UTF8 = (b"", "utf-8")   # (byte order mark, codec)
_MARKS = ((b"\xff\xfe\0\0", "utf-32-le"), (b"\0\0\xfe\xff", "utf-32-be"), (b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))


def unmarked(data: bytes) -> str:
    """Windows programs also write UTF-16 without a mark. Such a file reads as UTF-8 too, with zeros in it, and an added
    line would break it. Only what is all text as UTF-16, with a line end or letters whose other half is zero, counts."""
    letters = data.replace(b"\0", b"")
    stray = 4 * (len(data) - len(letters)) <= len(data) and re.fullmatch(rb"[\t-\r -~]*", letters)   # ASCII with a zero or two in it
    if letters != data and len(data) % 2 == 0 and not stray:
        for codec, other in (("utf-16-le", data[1::2]), ("utf-16-be", data[::2])):
            try:
                text = data.decode(codec)
            except UnicodeDecodeError:
                continue
            if (re.search(r"[\r\n]", text) or 2 * other.count(0) > len(other)) and re.sub(r"[\s\xad\u200b-\u200f\ufeff]+", "", text).isprintable():
                return codec
    return "utf-8"


def decode(data: bytes) -> tuple[str, tuple[bytes, str]]:
    """The text with its line endings as they are, and how encode() makes the same bytes of it again."""
    mark, codec = next((m for m in _MARKS if data.startswith(m[0])), (b"", unmarked(data)))
    if codec == "utf-8" and not mark and b"\0" in data:   # a picture, a program, or UTF-16 with something odd in it
        raise ValueError("this is not a text file, so it can't be edited")
    # Windows-1252 is Latin-1 with curly quotes and the euro sign.
    for name in (codec,) if mark or codec != "utf-8" else (codec, "cp1252", "latin-1"):
        try:
            return data[len(mark):].decode(name), (mark, name)
        except UnicodeDecodeError:
            pass
        if name == "utf-8":
            guess = data.decode(errors="replace")
            if sum(c > "\x7f" for c in guess) > 2 * guess.count("\ufffd"):
                raise ValueError("this is a UTF-8 file with broken bytes in it, so it can't be edited")
    raise ValueError("this is not a text file, so it can't be edited")


def encode(text: str, form: tuple[bytes, str]) -> bytes:
    """Raises a ValueError that names what the file's encoding can't hold."""
    mark, codec = form
    try:
        return mark + (text.removeprefix("\ufeff") if mark else text).encode(codec)
    except UnicodeEncodeError as e:
        raise ValueError(f"the file is saved as {codec}, which has no {text[e.start]!r} (line {text.count(chr(10), 0, e.start) + 1})") from None


def exact(data: bytes) -> bool:
    """Whether an edit can write it back as it is."""
    try:
        return encode(*decode(data)) == data
    except ValueError:
        return False


def kind(data: bytes) -> str:
    """Its line endings: lf, crlf or mixed."""
    raw = data.decode(errors="replace") if b"\0" not in data else exact(data) and decode(data)[0] or ""
    windows, all_of_them = raw.count("\r\n"), raw.count("\n")
    if "\r" in raw.replace("\r\n", "") or 0 < windows < all_of_them:
        return "mixed"
    return "crlf" if windows else "lf"


def text(p: Path) -> str:
    """The file as an edit sees it."""
    return plain(decode(p.read_bytes())[0])


def shown(p: Path) -> str:
    """The same to read: a file that can't be edited shows what it has."""
    try:
        return text(p)
    except ValueError:
        return p.read_text("utf-8", errors="replace")


def plain(text: str) -> str:
    """Every line ends in \\n, as Path.read_text gives it."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def split(text: str, ends: bool = False) -> list[str]:
    """str.splitlines for the text of a file. That one also ends a line at a form feed or U+2028, where git, rg, sed,
    Python and editors don't, so every line number after it was off."""
    lines = text.split("\n")
    last = lines.pop()
    return [ln + "\n" * ends for ln in lines] + [last] * bool(last)


def keep(raw: str, new: str) -> str:
    """`new` with the line endings of `raw`, the file it replaces. In a file that mixes them, the lines before and after
    the change keep theirs, a changed line takes the one it had, and an added line the one of the line above it."""
    if "\r" not in raw:
        return new
    parts = re.split(r"(\r\n|\r|\n)", raw)
    was, ends = parts[::2], parts[1::2]
    lines = plain(new).split("\n")   # like `was`, the last one has no ending
    if len(set(ends)) == 1:
        return ends[0].join(lines)
    most = min(len(ends), len(lines) - 1)
    top = next((i for i in range(most) if was[i] != lines[i]), most)
    tail = 0
    while tail < most + 1 - top and was[-1 - tail] == lines[-1 - tail]:
        tail += 1
    # Between them, more than one place can have changed: a line that stayed keeps its ending wherever it is now.
    low, high = len(was) - tail, len(lines) - tail
    stay = {top + j + k: top + i + k for i, j, n in difflib.SequenceMatcher(None, was[top:low], lines[top:high], autojunk=False).get_matching_blocks()
            for k in range(n)} if (low - top) * (high - top) <= 4_000_000 else {}
    stay |= {i: i for i in range(top)} | {len(lines) - k: len(was) - k for k in range(1, tail + 1)}
    until = [len(was)] * (len(lines) + 1)   # the old line that the next one that stayed was
    for i in range(len(lines) - 1, -1, -1):
        until[i] = stay.get(i, until[i + 1])
    out, at = [], -1   # at: the old line that this one was, or takes the place of
    for i, line in enumerate(lines[:-1]):
        at = stay.get(i, max(min(at + 1, until[i] - 1), 0))
        out.append(line + ends[min(at, len(ends) - 1)])
    got = "".join(out) + lines[-1]
    # An empty line that ends in \\n after one that ends in \\r would read as one \\r\\n: then all lines get the commonest.
    return got if plain(got) == "\n".join(lines) else max(sorted(set(ends)), key=ends.count).join(lines)
