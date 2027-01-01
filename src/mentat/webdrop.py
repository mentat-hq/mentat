"""Files that the person drops on mentat's page: into the open project, or into a new one of their own.

A browser gives a dropped file's content, not its path, so each file is copied. It comes in pieces, each a request of its own
(web.py), into mentat's own folder, and gets its place only once all of them are there: a drop is taken whole or not at all, and
never writes over a file. They don't wait in the project, where a command in Sietch could put a link in place of one and have mentat
write or read outside. Only kinds that do nothing by themselves get in, so that a new project, which mentat trusts from the start
because it made the folder, holds no rules or settings of a stranger. A JMP script (.jsl) loses its passwords before it reaches
the disk. All other files are copied as they are."""

from __future__ import annotations

import contextlib
import filecmp
import os
import re
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from . import lineends, links, tui
from .erg import scrub

if TYPE_CHECKING:
    from .webhost import Host

DATA = (".csv", ".tsv", ".parquet", ".jmp")
TEXTS = (".jsl", ".py", ".ipynb", ".r", ".sql")
MOST = 200  # files at a time
LONGEST = 20 * 1024 * 1024  # bytes of all scripts; data may be as large as the disk allows
SPARE = 200 * 1024 * 1024  # bytes that stay free
QUIET = 30  # seconds without a piece after which the page is taken for gone
# Python takes a file of this name beside a script for its own module, or runs it by itself.
PYTHON = sys.stdlib_module_names | {"conftest", "usercustomize", "sitecustomize"}


class Nope(Exception):
    """Why nothing was added, for the person."""


class _File:
    def __init__(self, name: str, size: int):
        self.name, self.size, self.got = name, size, 0
        self.text = bytearray()  # of a JMP script: it isn't on the disk before its passwords are out

    @property
    def jsl(self) -> bool:
        return self.name.lower().endswith(".jsl")


class _Drop:
    def __init__(self, waits: Path, to: Path | None, files: list[_File]):
        self.to, self.files, self.why = to, files, ""  # to: the open project, None for a new one
        self.id, self.last = secrets.token_hex(8), time.monotonic()
        self.part = waits / self.id


def home() -> Path:
    """Where new projects go. Not ~/mentat: a clone of mentat lands there."""
    return Path.home() / "mentat-projects"


def why_not(name: str) -> str:
    """Why a file of this name isn't taken, or ""."""
    stem, end = os.path.splitext(name)
    shown = re.sub(r"[^\w .()-]", "?", name)[:80]
    if end.lower() in (".xlsx", ".xls", ".xlsm"):
        return f"mentat doesn't read Excel files yet. Save {shown} as CSV first."
    if end.lower() not in DATA + TEXTS:
        return f"mentat can't add {shown}. It takes CSV, TSV, Parquet and JMP files, and scripts."
    if name != os.path.basename(name) or name.startswith((".", "-")) or not name.isprintable() or "\\" in name or len(os.fsencode(name)) > 200:
        return f"mentat can't use the file name {shown}. Rename it first."
    if end.lower() == ".py" and stem.lower() in PYTHON:
        return f"Python has a module named {stem}, and {shown} would stand in for it. Rename the file first."
    return ""


class Drops:
    KINDS = frozenset({"drop_begin", "drop_end", "drop_stop"})

    def __init__(self, host: Host):
        self.host, self.lock = host, threading.Lock()
        self.now: _Drop | None = None
        self.waits = host.state.file.parent / "drops"  # closed to commands in Sietch

    @staticmethod
    def saves(m: dict) -> bool:
        return True

    def busy(self) -> str:
        now = self.now
        return "Files are still being added." if now and time.monotonic() - now.last < QUIET else ""

    def handle(self, m: dict) -> None:
        kind = m["type"]
        try:
            if kind == "drop_stop":
                self.stop(m.get("drop"))
                return
            got = {"drop": self._begin(m)} if kind == "drop_begin" else self._end(self._over(m.get("drop")))
        except Nope as e:
            got = {"why": str(e)}
        except OSError as e:
            got = {"why": f"The files couldn't be added ({e.strerror or e})."}
        self.host.publish({"type": kind, "id": m.get("id"), **got})

    def stop(self, which: object = None) -> None:
        """Without `which` the one that is under way: the page is gone or a new one, and nobody can send the rest."""
        if drop := self._over(which):
            shutil.rmtree(drop.part, ignore_errors=True)

    def _over(self, which: object = None) -> _Drop | None:
        """The drop, which takes no more pieces from here on."""
        with self.lock:
            drop = self.now if which in (None, self.now and self.now.id) else None
            if drop:
                self.now = None
        return drop

    # ---------- from the page ----------

    def _begin(self, m: dict) -> str:
        if self.busy():
            raise Nope("Wait until the files before are added.")
        self.stop()
        files = _asked(m.get("files"))
        to = None if m.get("new") is True or self.host.empty else self.host.folders[0]
        if to:
            for f in files:
                with contextlib.suppress(FileNotFoundError):
                    if not f.jsl and (to / f.name).lstat().st_size != f.size:
                        raise Nope(_other(f.name))
        else:
            if why := self.host.busy():
                raise Nope(why)
            home().mkdir(mode=0o700, exist_ok=True)
            at = home().resolve()
            if any((p / ".git").exists() for p in (at, *at.parents)):
                raise Nope(f"{at} is inside a git repository, which would show your data. Open a project and drop the files there.")
        drop = _Drop(self.waits, to, files)
        self.waits.mkdir(mode=0o700, parents=True, exist_ok=True)
        _sweep(self.waits)
        need = 2 * sum(f.size for f in files) + SPARE  # a table is kept once more, in a fast form (erg/data.py)
        if (free := min(shutil.disk_usage(p).free for p in (self.waits, to or home()))) < need:
            raise Nope(f"That needs {_big(need)} of free space, and {_big(free)} are left. Open the folder they are in as a project instead.")
        drop.part.mkdir(mode=0o700)
        with self.lock:
            self.now = drop
        return drop.id

    def piece(self, word: str, data: bytes) -> bool:
        """`word` says what it is a piece of: the drop, the number of the file, and where in the file it starts."""
        said = re.fullmatch(r"([0-9a-f]{16}) ([0-9]{1,3}) ([0-9]{1,15})", word)
        with self.lock:
            drop = self.now
            if not said or not drop or drop.id != said[1] or int(said[2]) >= len(drop.files) or drop.why:
                return False
            file = drop.files[int(said[2])]
            if int(said[3]) != file.got or file.got + len(data) > file.size:
                return False
            try:
                if file.jsl:
                    file.text += data
                else:
                    with open(drop.part / file.name, "ab") as f:
                        f.write(data)
            except OSError as e:
                drop.why = f"The files couldn't be added ({e.strerror or e})."
                return False
            file.got, drop.last = file.got + len(data), time.monotonic()
            return True

    def _end(self, drop: _Drop | None) -> dict:
        if not drop:
            raise Nope("mentat stopped adding these files. Drop them again.")
        try:
            if drop.why or any(f.got != f.size for f in drop.files):
                raise Nope(drop.why or "Not all of the files arrived. Drop them again.")
            cleaned = [f.name for f in drop.files if f.jsl and _write_script(drop.part / f.name, f)]
            for f in drop.files:
                if not f.size:
                    (drop.part / f.name).touch()
            folder = self._into(drop, drop.to) if drop.to else self._new(drop)
            return {"folder": str(folder), "paths": [self._shown(folder) + f.name for f in drop.files], "cleaned": cleaned,
                    "apart": bool(drop.to and self.host.work)}  # the chat's own copy of the project has none of them
        finally:
            shutil.rmtree(drop.part, ignore_errors=True)

    def _shown(self, folder: Path) -> str:
        """What stands before its files where the page names them: with several folders open, the folder's name."""
        name = next((n for n, p in links.of(self.host.root()).items() if p == folder.resolve()), "") if len(self.host.folders) > 1 else ""
        return f"{name}/" if name else ""

    @staticmethod
    def _into(drop: _Drop, folder: Path) -> Path:
        new = [f.name for f in drop.files if not os.path.lexists(folder / f.name)]
        for f in drop.files:
            if f.name not in new and not _same(drop.part / f.name, folder / f.name):
                raise Nope(_other(f.name))
        _put(drop.part, folder, new)
        return folder

    def _new(self, drop: _Drop) -> Path:
        """A folder that mentat makes is trusted. Never one that it knew before: its chats and rights go by the path."""
        names = [f.name for f in drop.files]
        name = _name(next((n for n in names if n.lower().endswith(DATA)), names[0]))
        known = {*tui.trusted_folders(), *self.host.state.projects()}
        for n in range(1, 1000):
            at = home().resolve() / (f"{name}-{n}" if n > 1 else name)
            if tui.is_trusted(at) and not at.is_symlink() and all(_same(drop.part / f, at / f) for f in names):
                return at  # the same files once more
            if str(at) in known:
                continue
            try:
                at.mkdir(mode=0o700)
            except FileExistsError:
                continue
            try:
                _put(drop.part, at, names)
            except (Nope, OSError):
                with contextlib.suppress(OSError):
                    at.rmdir()
                raise
            tui.remember_trust(at)
            return at
        raise Nope(f"There are too many projects named {name}.")


def _asked(files: object) -> list[_File]:
    rows = [f for f in files if isinstance(f, dict)] if isinstance(files, list) else []
    if not rows:
        raise Nope("Nothing was dropped.")
    if len(rows) > MOST:
        raise Nope(f"That's more than {MOST} files. Open their folder as a project instead.")
    out: list[_File] = []
    for row in rows:
        name, size = row.get("name"), row.get("size")
        if not isinstance(name, str) or type(size) is not int or size < 0:
            raise Nope("Nothing was dropped.")
        if why := why_not(name):
            raise Nope(why)
        if any(name.lower() == f.name.lower() for f in out):  # one file on some disks
            raise Nope(f"Two of the files are named {name}. Add them one after the other.")
        out.append(_File(name, size))
    if sum(f.size for f in out if f.name.lower().endswith(TEXTS)) > LONGEST:
        raise Nope("Scripts can have 20 MB in all.")
    return out


def _write_script(path: Path, file: _File) -> bool:
    """Whether something was taken out."""
    try:
        text, form = lineends.decode(bytes(file.text))
        safe = scrub.clean(text)
        data = None if safe is None else bytes(file.text) if safe == text else lineends.encode(safe, form)
    except ValueError:
        raise Nope(f"{file.name} isn't a text file.") from None
    if data is None:
        raise Nope(f"{file.name} holds a password that mentat can't take out. Take it out first.")
    path.write_bytes(data)
    return safe != text


def _put(part: Path, folder: Path, names: list[str]) -> None:
    """All of them or none, and never over a file that came meanwhile."""
    put: list[Path] = []
    try:
        for name in names:
            try:
                os.link(part / name, folder / name)
            except FileExistsError:
                raise
            except OSError:  # another disk, or one that knows no second name for a file
                with open(part / name, "rb") as a, open(folder / name, "xb") as b:
                    put.append(folder / name)
                    shutil.copyfileobj(a, b, 1 << 20)
            else:
                put.append(folder / name)
    except OSError as e:
        for p in put:
            p.unlink(missing_ok=True)
        if isinstance(e, FileExistsError):
            raise Nope(_other(name)) from None
        raise


def _same(a: Path, b: Path) -> bool:
    try:
        return not b.is_symlink() and b.is_file() and filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _sweep(folder: Path) -> None:
    """What a mentat that was killed left behind a day ago or more."""
    with os.scandir(folder) as rows:
        for r in rows:
            if r.is_dir(follow_symlinks=False) and time.time() - r.stat().st_mtime > 86400:
                shutil.rmtree(r.path, ignore_errors=True)


def _name(file: str) -> str:
    return re.sub(r"[\W_]+", "-", os.path.splitext(file)[0].lower())[:40].strip("-") or "files"


def _other(name: str) -> str:
    return f"The project has another {name} already. Nothing was added."


def _big(size: float) -> str:
    return f"{size / 1e9:.1f} GB"
