"""A file's own line endings. Edits see text whose lines end in \\n; the disk keeps what each line of the file had."""

from __future__ import annotations

import re
from pathlib import Path


def read(p: Path) -> str:
    """The text with its line endings as they are on disk."""
    with p.open(newline="") as f:
        return f.read()


def write(p: Path, text: str) -> None:
    with p.open("w", newline="") as f:
        f.write(text)


def plain(text: str) -> str:
    """Every line ends in \\n, as Path.read_text gives it."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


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
    # was[-1 - k] ends with ends[-k], so `tail` equal lines at the bottom settle the last tail - 1 endings; the one above
    # them belongs to the last changed line.
    after = max(tail - 1, 0)
    out = []
    for i, line in enumerate(lines[:-1]):
        left = len(lines) - 1 - i   # endings from here to the end of the file
        out.append(line + (ends[-left] if left <= after else ends[max(0, min(i, len(ends) - after - 1))]))
    return "".join(out) + lines[-1]
