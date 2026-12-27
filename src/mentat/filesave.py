"""Saving a file that the person typed into in mentat's page. The page names a path and gives the whole text; what may be
written is decided here alone, and only over a file that is still the one the page was shown.

Never: a new file, a file outside the project (links followed), .git, credentials, .env, mentat's own folders, a file with a second name on the disk."""

from __future__ import annotations

import contextlib
import hashlib
import os
import secrets
import shutil
import stat
from collections.abc import Iterator
from pathlib import Path

from . import lineends, ownfolders
from .access import Access, is_env_file

MOST = 1024 * 1024   # bytes, as much as the page is given to edit
MEANWHILE = "The file was changed by something else meanwhile."


class Refused(Exception):
    """In one sentence for the person, why nothing was written. `changed`: the file is another one than the page has."""

    def __init__(self, why: str, changed: bool = False):
        super().__init__(why)
        self.changed = changed


def rev(data: bytes) -> str:
    """Which version of a file this is. The page hands it back with the text it made from it."""
    return hashlib.sha256(data).hexdigest()


def target(path: str, folders: list[Path]) -> Path:
    """Where `path` really is, if the person may save there. `folders`: the project's, and the chat's own copy of it. They come
    from mentat, never from the page."""
    try:
        real = Path(path).resolve(strict=True) if os.path.isabs(path) else None
    except (OSError, RuntimeError, ValueError):   # RuntimeError: links in a circle. ValueError: no path at all
        raise Refused("That file can't be found any more.", changed=True) from None
    if real is None:
        raise Refused("That file has no full path.")
    inside = [f for f in (f.resolve() for f in folders) if f in real.parents]
    if not inside:
        raise Refused("Only files of the open project can be saved here.")
    folder = max(inside, key=lambda f: len(f.parts))
    parts = [part.lower() for part in real.relative_to(folder).parts]   # some disks take .GIT for .git
    asked = [part.lower() for part in Path(path).parts]
    if any(part in (".git", "git~1") for part in (*asked, *parts)):   # git~1: the same on Windows disks
        raise Refused("Files of git itself can't be saved here.")
    # A project's .mentat holds commands that mentat runs; its rules are the person's to write. A chat's copy of the
    # project lies in there too, and is a folder of its own.
    own = [f.resolve() for f in (*ownfolders.folders(), Path.home() / ".mentat")]
    if (".mentat" in parts and parts != [".mentat", "rules.md"]) or any(o in real.parents and o not in (folder, *folder.parents) for o in own):
        raise Refused("mentat's own files can't be saved here.")
    if Access(folder).is_secret(real) or any(is_env_file(Path(name)) for name in (parts[-1], asked[-1])):
        raise Refused("Files with passwords or keys can't be saved here.")
    return real


@contextlib.contextmanager
def _open(p: Path, how: int = os.O_RDONLY) -> Iterator[tuple[int, bytes, os.stat_result]]:
    """The file, what it has and its rights, all of the same file: `p` can become a link to another one at any time."""
    try:
        fd = os.open(p, how | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    except FileNotFoundError:
        raise Refused("That file can't be found any more.", changed=True) from None
    except OSError as e:
        raise Refused(f"The file can't be opened: {e.strerror}.") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("That is not a normal file.")
        if info.st_nlink > 1:   # its other name can be anywhere, .git too
            raise Refused("This file has a second name on the disk, so it can't be saved here.")
        if info.st_size > MOST:
            raise Refused("The file is too big to edit here.")
        data = b""
        while more := os.read(fd, MOST + 1):
            data += more
        yield fd, data, info
    finally:
        os.close(fd)


def save(path: str, text: str, was: str, folders: list[Path]) -> str:
    """Writes `text`, whose lines end in \\n, with the file's own line endings and encoding. `was` is rev() of the file that
    the page was shown. Gives back rev() of the new one, or raises Refused and has written nothing."""
    if not isinstance(path, str) or not isinstance(text, str):
        raise Refused("That can't be saved.")
    p = target(path, folders)
    with _open(p) as (_, old, info):
        pass
    if rev(old) != was:
        raise Refused(MEANWHILE, changed=True)
    try:
        raw, form = lineends.decode(old)
        if "\0" in raw or lineends.encode(raw, form) != old:
            raise ValueError("its encoding can't be kept")
        new = lineends.encode(lineends.keep(raw, lineends.plain(text)), form)
    except ValueError as e:
        raise Refused(f"Not saved: {e}.") from None
    if len(new) > MOST:
        raise Refused("The text is too big to save here.")
    if new == old:
        return was
    if not os.access(p, os.W_OK):
        raise Refused("The file is read-only.")
    try:
        if not _replace(p, new, old, info):
            _inside(p, new, old)
    except OSError as e:
        raise Refused(f"The file can't be written: {e.strerror}.") from None
    return rev(new)


def _replace(p: Path, new: bytes, old: bytes, info: os.stat_result) -> bool:
    """In one step, so that a crash or a full disk leaves the old file. False, and nothing done, where the new file couldn't
    have the old one's owner and group."""
    if not os.access(p.parent, os.W_OK):
        return False
    beside = p.with_name(f".mentat-{secrets.token_hex(6)}.tmp")
    try:
        with open(os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            now = os.fstat(f.fileno())
            if (now.st_uid, now.st_gid) != (info.st_uid, info.st_gid):
                try:
                    os.chown(beside, info.st_uid, info.st_gid)
                except OSError:
                    return False
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        shutil.copystat(p, beside)   # its rights, also those beyond rwx
        os.utime(beside)
        with _open(p) as (_, there, _):
            if there != old:   # mentat's agent is another process and may have written since
                raise Refused(MEANWHILE, changed=True)
        os.replace(beside, p)
        return True
    finally:
        with contextlib.suppress(OSError):
            beside.unlink()


def _inside(p: Path, new: bytes, old: bytes) -> None:
    with _open(p, os.O_RDWR) as (fd, there, _):
        if there != old:
            raise Refused(MEANWHILE, changed=True)
        os.lseek(fd, 0, os.SEEK_SET)
        with open(fd, "wb", closefd=False) as f:
            f.write(new)
            f.truncate()
            f.flush()
            os.fsync(fd)
