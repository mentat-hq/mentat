"""Temporary folders that go even after a killed run, for the tests and the bench. The bench's are on disk where /tmp is memory."""

from __future__ import annotations

import atexit
import os
import re
import shutil
import tempfile
import time
from pathlib import Path


def base(mounts: Path = Path("/proc/mounts"), disk: Path = Path("/var/tmp")) -> Path:
    """The computer's temporary folder, or /var/tmp when that one is memory (tmpfs). A TMPDIR that someone set counts."""
    usual = Path(tempfile.gettempdir())
    if os.environ.get("TMPDIR"):
        return usual
    try:
        memory = {f[1] for line in mounts.read_text().splitlines() if len(f := line.split()) > 2 and f[2] == "tmpfs"}
    except OSError:  # no Linux
        return usual
    return disk if str(usual) in memory and str(disk) not in memory and os.access(disk, os.W_OK) else usual


def folder(prefix: str, at: Path | None = None) -> Path:
    """A new folder that goes when this process ends. A killed one can't clean up, so the next call with this `prefix` does:
    a folder is locked for as long as its process lives. A program that the killed one started doesn't hold it."""
    at = at or base()
    made = Path(tempfile.mkdtemp(prefix=prefix, dir=at))
    mine = os.getpid()
    atexit.register(lambda: os.getpid() == mine and _remove(made))  # not when a forked copy of it ends
    if _lock(made) is None:  # Windows, or a disk without locks: nobody could tell an old folder from one in use
        return made
    for old in at.glob(f"{prefix}*"):
        try:
            if not re.fullmatch(r"[a-z0-9_]{8}", old.name[len(prefix):]) or old == made or old.stat().st_uid != os.getuid() or time.time() - old.stat().st_mtime < 60:
                continue  # not made here, or under a minute ago: perhaps not locked yet
            if (fd := _lock(old)) is not None:
                _remove(old)
                os.close(fd)
        except OSError:
            continue  # another run took it first
    return made


def _remove(at: Path) -> None:
    for top, names, _ in os.walk(at):  # mentat makes read-only folders, and what is in one can't be deleted
        for p in (os.path.join(top, n) for n in names):
            if not os.path.islink(p):
                os.chmod(p, 0o700)
    shutil.rmtree(at, True)


def _lock(at: Path) -> int | None:
    """The open lock, which holds until this process ends or closes it. None: someone else holds it, or there are no locks."""
    try:
        import fcntl
        fd = os.open(at, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (ImportError, OSError):
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd
