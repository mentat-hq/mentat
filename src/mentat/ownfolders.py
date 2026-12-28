"""What mentat saves (chats, traces, settings, logs) is for you alone: its folders in your home folder are closed to other
users of the computer. Nobody gets at a file in a closed folder, whatever the file's own rights are, so no writer has to
think of it. A folder that is a link is closed where it leads; models to share go in MENTAT_MODELS_DIR."""
from __future__ import annotations

import contextlib
import os
import stat
import sys
from pathlib import Path


def folders() -> set[Path]:
    share, cache = Path.home() / ".local" / "share", Path.home() / ".cache"  # some parts look only here, some at XDG_* first
    named = [Path(p) for p in (os.environ.get("XDG_DATA_HOME"), os.environ.get("XDG_CACHE_HOME")) if p and os.path.isabs(p)]
    return {base / "mentat" for base in (share, cache, Path.home() / ".config", *named)}


def close() -> None:
    """At every start, before anything is saved: also closes the folders that an older mentat left open."""
    own = folders()
    if (base := os.environ.get("MENTAT_CACHE_DIR", "").strip()) and os.path.isabs(base):
        own |= {Path(base) / name for name in ("daemons", "release")}   # not base itself: it may hold other things of yours
    for folder in own:
        with contextlib.suppress(OSError):  # a full or read-only disk: mentat still starts
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "nt":
        return   # no such rights there; a home folder is its account's own
    rare = {Path.home() / ".mentat", *(f.with_name("mentat-bench") for f in folders())}  # your own starters, benchmark runs
    for folder in sorted(own | rare):
        try:
            _close(folder)
        except FileNotFoundError:
            pass
        except OSError:
            shown = f"~/{folder.relative_to(Path.home())}" if folder.is_relative_to(Path.home()) else folder
            print(f"mentat: other users of this computer may be able to open {shown}: check whose it is, and its rights", file=sys.stderr)


def _close(folder: Path) -> None:
    """Raises OSError when it stays open, or isn't this person's."""
    link = folder.lstat()
    if stat.S_ISLNK(link.st_mode) and link.st_uid not in (os.getuid(), 0):
        raise PermissionError(folder)   # a link that someone else made leads where they like
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if (mode := os.fstat(fd).st_mode) & 0o077:
            os.fchmod(fd, mode & 0o700)
            if os.fstat(fd).st_mode & 0o077:
                raise PermissionError(folder)   # a disk without such rights
    finally:
        os.close(fd)
