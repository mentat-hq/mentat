"""What mentat saves (chats, traces, settings, logs) is for you alone: its folders in your home folder are closed to other
users of the computer. Nobody gets at a file in a closed folder, whatever the file's own rights are, so no writer has to
think of it. A folder that is a link is closed where it leads; models to share go in MENTAT_MODELS_DIR."""
from __future__ import annotations

import contextlib
import os
from pathlib import Path


def folders() -> set[Path]:
    share, cache = Path.home() / ".local" / "share", Path.home() / ".cache"  # some parts look only here, some at XDG_* first
    named = [Path(p) for p in (os.environ.get("XDG_DATA_HOME"), os.environ.get("XDG_CACHE_HOME")) if p and os.path.isabs(p)]
    return {base / "mentat" for base in (share, cache, Path.home() / ".config", *named)}


def close() -> None:
    """At every start, before anything is saved: also closes the folders that an older mentat left open."""
    for folder in folders():
        with contextlib.suppress(OSError):  # a full or read-only disk: mentat still starts
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    rare = (Path.home() / ".mentat", *(f.with_name("mentat-bench") for f in folders()))  # your own starters, benchmark runs
    for folder in (*folders(), *rare):
        with contextlib.suppress(OSError):
            mode = folder.stat().st_mode
            if mode & 0o077:
                folder.chmod(mode & 0o700)
