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
SECOND = "This file has a second name on the disk, and a change here could change it there too, so mentat doesn't save it."
READ_ONLY = "The file is read-only."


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


def why_not(path: Path, folders: list[Path]) -> str:
    """Why save() would refuse this file as it is now, "" when it wouldn't: the page then never lets the person type in vain."""
    try:
        info = target(str(path), folders).stat()
    except (OSError, Refused) as e:
        return str(e) if isinstance(e, Refused) else "The file can't be opened. Check that it is still a normal file that you may read and change."
    if info.st_nlink > 1:
        return SECOND
    return "" if os.access(path, os.W_OK) else READ_ONLY


@contextlib.contextmanager
def _folder(p: Path) -> Iterator[int]:
    """The file's folder. All that follows goes through it, so a folder that becomes a link meanwhile leads nowhere else."""
    try:
        folder = os.open(p.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise Refused(MEANWHILE, changed=True) from None
    try:
        if os.path.realpath(p) != str(p) or not os.path.samestat(os.fstat(folder), os.stat(p.parent)):
            raise Refused(MEANWHILE, changed=True)
        yield folder
    finally:
        os.close(folder)


@contextlib.contextmanager
def _open(name: str, folder: int, how: int = os.O_RDONLY) -> Iterator[tuple[int, bytes, os.stat_result]]:
    """The file, what it has and its rights, all of the same file: it can become a link to another one at any time."""
    try:
        fd = os.open(name, how | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        raise Refused("That file can't be found any more.", changed=True) from None
    except OSError as e:
        raise Refused(f"The file can't be opened: {e.strerror}. Check that it is still a normal file that you may read and change.") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("That is not a normal file.")
        if info.st_nlink > 1:   # its other name can be anywhere, .git too
            raise Refused(SECOND)
        data = b""
        while len(data) <= MOST and (more := os.read(fd, MOST + 1)):
            data += more
        if len(data) > MOST:
            raise Refused("The file is too big to edit here.")
        yield fd, data, info
    finally:
        os.close(fd)


def save(path: str, text: str, was: str, folders: list[Path]) -> str:
    """Writes `text`, whose lines end in \\n, with the file's own line endings and encoding. `was` is rev() of the file that
    the page was shown. Gives back rev() of the new one, or raises Refused and has written nothing."""
    if not isinstance(path, str) or not isinstance(text, str):
        raise Refused("That can't be saved.")
    if "\0" in text:
        raise Refused("Not saved: the text has a character that text files can't have.")
    p = target(path, folders)
    with _folder(p) as folder:
        return _save(p.name, folder, text, was)


def _save(name: str, folder: int, text: str, was: str) -> str:
    with _open(name, folder) as (_, old, info):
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
    if not os.access(name, os.W_OK, dir_fd=folder):
        raise Refused(READ_ONLY)
    try:
        if not _replace(name, folder, new, old, info):
            _inside(name, folder, new, old)
    except OSError as e:
        raise Refused(f"The file can't be written: {e.strerror}. mentat tries again when you type on.") from None
    return rev(new)


def _replace(name: str, folder: int, new: bytes, old: bytes, info: os.stat_result) -> bool:
    """In one step, so that a crash or a full disk leaves the old file. False, and nothing done, where the new file couldn't
    have the old one's owner and group."""
    if not os.access(".", os.W_OK, dir_fd=folder):
        return False
    beside = f".mentat-{secrets.token_hex(6)}.tmp"
    try:
        with open(os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=folder), "wb") as f:
            now = os.fstat(f.fileno())
            if (now.st_uid, now.st_gid) != (info.st_uid, info.st_gid):
                try:
                    os.fchown(f.fileno(), info.st_uid, info.st_gid)
                except OSError:
                    return False
            f.write(new)
            f.flush()
            with _open(name, folder) as (fd, _, _):
                shutil.copystat(fd, f.fileno())   # its rights, also those beyond rwx
            os.utime(f.fileno())
            os.fsync(f.fileno())
        with _open(name, folder) as (_, there, _):
            if there != old:   # mentat's agent is another process and may have written since
                raise Refused(MEANWHILE, changed=True)
        os.replace(beside, name, src_dir_fd=folder, dst_dir_fd=folder)
        return True
    finally:
        with contextlib.suppress(OSError):
            os.unlink(beside, dir_fd=folder)


def _inside(name: str, folder: int, new: bytes, old: bytes) -> None:
    with _open(name, folder, os.O_RDWR) as (fd, there, _):
        if there != old:
            raise Refused(MEANWHILE, changed=True)
        try:
            _fill(fd, new)
        except OSError:
            try:
                _fill(fd, old)   # half of it is written: back to what it was
            except OSError:
                raise Refused("The disk failed while saving, and the file may be damaged. Copy your text to another place before you close it here.", changed=True) from None
            raise


def _fill(fd: int, data: bytes) -> None:
    os.lseek(fd, 0, os.SEEK_SET)
    with open(fd, "wb", closefd=False) as f:
        f.write(data)
        f.truncate()
        f.flush()
    os.fsync(fd)
