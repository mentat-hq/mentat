"""New folders that VS Code notices.

On Linux VS Code watches a new folder from the moment it hears of it, and never looks at what is in there already. Of a
worktree that git writes at once it sees next to nothing: until the window reloads, a live edit goes on showing the
file's first text, and VS Code's own checks read that. So folders are made one level at a time, with a moment between.
"""
from __future__ import annotations

import sys
import time
from itertools import groupby
from pathlib import Path
from typing import Iterable

STEP = 0.1 if sys.platform == "linux" else 0.0  # seconds for each level; other systems watch a whole tree at once


def moment(n: int = 1) -> None:
    """Let VS Code hear of n new folders."""
    time.sleep(STEP and STEP + n / 10_000)


def make(folders: Iterable[Path]) -> None:
    """Make these folders and the ones they are in."""
    missing = {p for f in folders for p in (f, *f.parents) if not p.exists()}
    for _, level in groupby(sorted(missing, key=lambda p: len(p.parts)), key=lambda p: len(p.parts)):
        for n, folder in enumerate(level, 1):
            folder.mkdir(exist_ok=True)
        moment(n)
