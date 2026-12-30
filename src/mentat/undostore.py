"""What the files of a project were at some moment, kept outside it, so that a whole run can be undone: also what its commands
changed or deleted, what no commit holds, and in a project without git.

One SQLite file per project, under mentat's own closed folder, which no command in Sietch can read. `take` keeps the state,
`back` undoes what happened between two of them. Not kept: `.git`, installed packages and caches, files over MOST_FILE bytes.
A state names those, so that going back leaves them alone and says so. A write through a mapped file can go unseen, as in git. git isn't used: its filters, a repository inside the
project and that one's settings would each change what is kept, or start a program."""
from __future__ import annotations

import contextlib
import errno
import hashlib
import itertools
import json
import os
import re
import secrets
import sqlite3
import stat
import time
import zlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

DAYS = 5
MOST_FILE = 10 * 1024 * 1024
MOST_FILES = 50_000
MOST_BYTES = 1024 ** 3      # of new files in one state
MOST_KEPT = 2 * 1024 ** 3   # of one project's states together
REST = 3600                 # seconds without a try after one took too long
_BATCH = 16 * 1024 * 1024
_SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_TMP = re.compile(r"\.mentat-undo-[0-9a-f]{12}")
_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)     # Windows, where setup runs, has neither
_SURE = 1_000_000_000       # ns: a file changed less than this before it was read could change again with the same time

# An entry of a folder: [name, "f", mode, hash], [name, "d", mode, hash of its own entries], [name, "l", where it leads],
# [name, "x", its number on the disk, size, time] for what isn't kept.
Entry = list


class Refused(Exception):
    """In one sentence, why a state can't be kept or brought back."""


class TooSlow(Refused):
    def __init__(self):
        super().__init__("Reading the project's files takes too long here.")


@dataclass
class Back:
    done: list[str] = field(default_factory=list)       # as they were before
    kept: list[str] = field(default_factory=list)       # changed by someone since, left alone
    unsaved: list[str] = field(default_factory=list)    # changed too, but never kept: too big, or a skipped folder


@dataclass
class Row:
    """One file that a run changed, or a folder with nothing else of the run in it."""
    path: str
    state: str      # "new", "deleted" or "edited" by the run
    at: str         # the file on the disk is as the run left it ("now"), as before it ("was") or neither ("other"). "big": not kept
    was: bytes | None = None    # None: no file, a folder, or more than there was room for
    now: bytes | None = None
    sizes: tuple[int, int] = (0, 0)


def folder() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "undo"


class Store:
    def __init__(self, root: Path, at: Path | None = None):
        self.root = Path(root).resolve()
        if self.root in (home := Path.home().resolve(), *home.parents):
            raise Refused("A home folder is too much to keep states of.")
        self.file = (at or folder()) / f"{hashlib.sha256(os.fsencode(self.root)).hexdigest()[:24]}.db"

    @contextlib.contextmanager
    def _db(self, wait: float = 30) -> Iterator[sqlite3.Connection]:
        """One change of the store: whole or not at all, one mentat at a time."""
        self.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with contextlib.suppress(FileExistsError):
            os.close(os.open(self.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        db = sqlite3.connect(self.file, timeout=wait, isolation_level=None)
        try:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA page_size=16384")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS state(n INTEGER PRIMARY KEY, label TEXT, top TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS piece(hash TEXT PRIMARY KEY, data BLOB)")
            db.execute("CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY, hash TEXT) WITHOUT ROWID")
            yield db
            db.execute("COMMIT")
        except sqlite3.Error as e:
            if (code := getattr(e, "sqlite_errorcode", 0) & 0xFF) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise OSError(errno.EBUSY, "mentat's copy of the earlier files is in use, try again in a moment") from e
            if code in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                self.file.unlink(missing_ok=True)   # nothing in it can be trusted, and it would stop every later state
            raise Refused(f"mentat's copy of the earlier files can't be used: {e}.") from e
        except RecursionError:
            raise Refused("The project's folders are too deep.") from None
        finally:
            db.close()      # without a COMMIT all of it is taken back

    def take(self, label: str = "", within: float | None = None, since: int | None = None) -> int:
        """Keep the files as they are now. The state's number: the time in ms, so none ever comes twice.
        `within`: seconds of reading after which it gives up, for a slow disk, such as a Windows drive seen from WSL. What it
        has read by then is kept, so the next try gets further.
        `since`: the state before this one, in the same run. Of a folder in it that is marked as a cache by now, the names from then are still kept."""
        if within is None:
            return self._take(label, 30, float("inf"), since)
        with contextlib.suppress(OSError):
            if 0 <= time.time() - self._slow.stat().st_mtime < REST:
                raise TooSlow
        try:
            return self._take(label, within / 2, within, since)
        except TooSlow:
            self.rest()
            raise

    @property
    def _slow(self) -> Path:
        return self.file.with_suffix(".slow")

    def rest(self) -> None:
        """This project's files take too long to read: no state with a time limit for REST seconds, also in the next mentat."""
        with contextlib.suppress(OSError):
            self._slow.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._slow.touch(mode=0o600)

    def _take(self, label: str, wait: float, within: float, since: int | None) -> int:
        with self._db(wait) as db:
            start = time.monotonic()
            top = _Scan(db, self.root, start + within, since).top
            self.took = time.monotonic() - start
            n = max(int(time.time() * 1000), 1 + (db.execute("SELECT max(n) FROM state").fetchone()[0] or 0))
            db.execute("INSERT INTO state VALUES(?, ?, ?)", (n, label[:200], top))      # without a top it only says how old its pieces are
        if not top:
            raise TooSlow
        return n

    def tidy(self) -> None:
        """Forget old states. It can take seconds, so call it when nobody waits, such as after a run."""
        with self._db() as db:
            gone = _forget(db, int(time.time() * 1000) - DAYS * 86_400_000)
        if gone:    # what was deleted can still stand between the rest of a page: only a new file is without it
            with contextlib.closing(sqlite3.connect(self.file, timeout=30)) as db, contextlib.suppress(sqlite3.Error):
                db.execute("PRAGMA secure_delete=ON")
                db.execute("VACUUM")

    def states(self) -> list[tuple[int, str]]:
        """(number, label), oldest first."""
        with self._db() as db:
            return db.execute("SELECT n, label FROM state WHERE top != '' ORDER BY n").fetchall()

    def changed(self, a: int, b: int, wait: float = 30) -> dict[str, tuple[Entry | None, Entry | None]]:
        """Each path that differs between two states, with its entry in both. None: it wasn't there."""
        with self._db(wait) as db:
            return _changed(db, a, b)

    def back(self, a: int, b: int, later: dict[str, tuple[Entry | None, Entry | None]] | None = None) -> Back:
        """Undo what happened between state a and state b. A file that is no longer as in b was changed by someone since and
        stays. Each file changes in one step, so after a crash the same call finishes the work. What the run took out of a folder
        that isn't kept goes too, so whoever calls this keeps state b for a way forward.
        `later`: one dict for all steps that go back one after the other. It gets what a step did to a file that wasn't kept before
        it, so that an earlier step, which has a copy, still knows the file as the run's own."""
        got = Back()
        with self._db() as db:
            self._apply(db, _changed(db, a, b), got, {} if later is None else later)
        return got

    def rows(self, steps: list[tuple[int, int]], most: int = 0, each: int | None = None) -> list[Row]:
        """What these steps of one run changed, all together, by path. `most`: bytes of old and new text to bring along,
        `each`: of one file."""
        with self._db() as db:
            whole, other = _folded(db, steps)
            top = os.open(self.root, _DIR)
            try:
                full = dict(whole)
                _moved(top, whole)
                out = []
                for p in _shown(full):
                    was, now = full[p]
                    row = Row(p, "edited" if was and now else "new" if now else "deleted", "other")
                    if p not in whole or _unkept(was, now):
                        row.at = "big"
                    elif p not in other:
                        is_now = _there(top, p)
                        row.at = "now" if is_now == _bare(now) else "was" if is_now == _bare(was) else "other"
                    if row.at != "big":
                        texts = [_piece(db, e[3]) if e and e[1] == "f" else None for e in (was, now)]
                        row.sizes = (len(texts[0] or b""), len(texts[1] or b""))
                        if sum(row.sizes) <= (most if each is None else min(most, each)):
                            most -= sum(row.sizes)
                            row.was, row.now = texts
                    out.append(row)
            finally:
                os.close(top)
        return out

    def move(self, steps: list[tuple[int, int]], only: set[str], forward: bool = False) -> Back:
        """Take back what these steps of one run did to the files in `only`, or with `forward` do it again. Nothing else is written:
        a path that isn't among the run's rows is passed over. A file that someone changed after the run stays."""
        got = Back()
        with self._db() as db:
            whole, other = _folded(db, steps)
            top = os.open(self.root, _DIR)
            try:
                _moved(top, whole)
            finally:
                os.close(top)
            asked = {p for p in _shown(whole) if p in only}
            got.kept += sorted(asked & other)
            got.unsaved += sorted(p for p in asked - other if _unkept(*whole[p]))
            free = asked - {*got.kept, *got.unsaved}
            pairs = {p: (now, was) if forward else (was, now) for p, (was, now) in whole.items()
                     if p not in other and not _unkept(was, now) and (p in free or _along(p, whole, free))}
            self._apply(db, pairs, got, {})
        for what in (got.done, got.kept, got.unsaved):      # a folder that came along isn't news
            what[:] = [p for p in what if p in asked]
        return got

    def _apply(self, db: sqlite3.Connection, pairs: dict[str, tuple[Entry | None, Entry | None]], got: Back, later: dict) -> None:
        """Make each path its first entry, if it is as the second one now."""
        top = os.open(self.root, _DIR)
        try:
            got.unsaved += _moved(top, pairs)
            gone = sorted((p for p, (was, now) in pairs.items() if now and (not was or was[1] != now[1] and now[1] != "x")), reverse=True)
            first = set(gone)
            for e in itertools.chain.from_iterable(pairs.values()):
                if e and e[1] == "f":
                    _piece(db, e[3])    # a damaged copy shows before anything is changed or deleted
            for p in gone:              # what is inside a folder comes before it
                self._one(db, top, p, None, pairs[p][1], pairs[p][0], got, later)
            for p in sorted(pairs):     # and here after it
                was, now = pairs[p]
                if was:
                    self._one(db, top, p, was, None if p in first else now, was, got, later)
            for p, (was, now) in pairs.items():
                if was and was[1] == "x":
                    later[p] = (was, later[p][1] if p in later and later[p][0] == now else now)
        finally:
            os.close(top)
        got.kept, got.unsaved = (list(dict.fromkeys(x)) for x in (got.kept, got.unsaved))
        got.done = sorted(set(got.done) - set(got.kept) - set(got.unsaved))

    def _one(self, db: sqlite3.Connection, top: int, path: str, new: Entry | None, old: Entry | None, end: Entry | None, got: Back, later: dict) -> None:
        """Make this path `new` if it is `old` now. `end`: how it is once all is done, which it may be already."""
        big = old and old[1] == "x"     # not kept after the step, but maybe before it
        if big and new and (then := later.get(path)) and then[0] == old and (not then[1] or then[1][1] != "d"):
            old = then[1]
        if "x" in (x[1] for x in (new, end) if x) or big and (not new or new[1] == "d"):
            got.unsaved.append(path)
            return
        name = os.path.basename(path)
        try:
            at = _open_dir(top, os.path.dirname(path))
        except OSError:                     # its folder is gone, or is no folder: right if nothing is to be there
            if new or end:
                got.kept.append(path)
            return
        try:
            now = _now(at, name)
            if now and now[1] == "d":       # what is in it has entries of its own
                now, new, old, end = (x and x[:3] for x in (now, new, old, end))
            if now not in (old, new, end):
                got.kept.append(path)
                return
            if now == old != new:
                _put(db, at, name, now, new)
            got.done.append(path)
        except OSError as e:
            if isinstance(e, PermissionError) or new is None and old and old[1] == "d":   # or someone else's file is in it
                got.kept.append(path)
                return
            raise OSError(e.errno, e.strerror, path) from e
        finally:
            os.close(at)


class _Scan:
    """Walks the project and keeps every file and folder that isn't kept yet. Folders are opened one inside the other and no
    link is followed: a program can put one in the place of a folder at any moment."""

    def __init__(self, db: sqlite3.Connection, root: Path, until: float, since: int | None = None):
        row = since and db.execute("SELECT top FROM state WHERE n=?", (since,)).fetchone()
        self.since = row[0] if row else ""
        self.until, self.top = until, ""       # no top: there was no time for all of it
        self.db, self.files, self.bytes, self.waiting = db, 0, 0, 0
        self.known = dict(db.execute("SELECT id, hash FROM seen").fetchall())
        self.have = {h for h, in db.execute("SELECT hash FROM piece")}
        self.now: dict[str, str] = {}
        self.read: list[tuple[Entry, bytes, str]] = []
        fd = os.open(root, _DIR)
        try:
            with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as self.pool:
                try:
                    tree = self._folder(fd, "")
                except TooSlow:
                    tree = None
                self._keep()
        finally:
            os.close(fd)
        if tree is not None:
            self.top = self._store(tree)
            db.executemany("DELETE FROM seen WHERE id=?", [(i,) for i in self.known.keys() - self.now.keys()])
        db.executemany("INSERT OR REPLACE INTO seen VALUES(?, ?)", self.now.items() - self.known.items())

    def _then(self, at: str) -> set[str] | None:
        """What was kept of this folder in the state `since`. None: it isn't in there."""
        h = self.since
        for part in at.split("/")[:-1]:
            h = next((e[3] for e in json.loads(_piece(self.db, h)) if e[0] == part and e[1] == "d"), "") if h else ""
        return {e[0] for e in json.loads(_piece(self.db, h)) if e[1] != "x"} if h else None

    def _folder(self, fd: int, at: str, cache: bool = False) -> list[Entry]:
        with os.scandir(fd) as found:
            names = sorted(e.name for e in found)
        then = None
        if at and (cache or "CACHEDIR.TAG" in names):      # how a program marks a folder that it can make again
            if (then := self._then(at)) is None:
                return [[".", "x", 0, 0, 0]]
            cache = True
            then.add("CACHEDIR.TAG")
        out: list[Entry] = []
        for name in names:
            if time.monotonic() > self.until:
                raise TooSlow
            path = f"{at}{name}"
            try:
                s = os.stat(name, dir_fd=fd, follow_symlinks=False)
                link = os.readlink(name, dir_fd=fd) if stat.S_ISLNK(s.st_mode) else ""
            except PermissionError:     # its files have names, and that is all to be known
                return [[".", "x", 0, 0, 0]]
            except OSError:     # gone, or another one, since the folder was read
                continue
            if _TMP.fullmatch(name):    # left by a crash
                if s.st_mtime < time.time() - 3600:
                    with contextlib.suppress(OSError):
                        os.unlink(name, dir_fd=fd)
                continue
            if name in _SKIP or path == ".mentat/worktrees" or then is not None and name not in then:
                out.append([name, "x", s.st_ino, 0, 0])
            elif stat.S_ISDIR(s.st_mode):
                out.append(self._inner(fd, name, path, s, cache))
            elif link:
                out.append([name, "l", link])
            else:
                out.append(self._file(fd, name, s))
        return out

    def _inner(self, fd: int, name: str, path: str, s: os.stat_result, cache: bool) -> Entry:
        try:
            inner = os.open(name, _DIR, dir_fd=fd)
        except OSError:
            return [name, "x", s.st_ino, 0, 0]
        try:
            entries = self._folder(inner, path + "/", cache)
        finally:
            os.close(inner)
        return [name, "x", s.st_ino, 0, 0] if entries == [[".", "x", 0, 0, 0]] else [name, "d", stat.S_IMODE(s.st_mode) & 0o777, entries]

    def _file(self, fd: int, name: str, s: os.stat_result) -> Entry:
        self.files += 1
        if self.files > MOST_FILES:
            raise Refused(f"The project has more than {MOST_FILES:,} files.")
        entry = [name, "f", stat.S_IMODE(s.st_mode) & 0o777, ""]
        if not stat.S_ISREG(s.st_mode) or s.st_size > MOST_FILE:
            return [name, "x", s.st_ino, s.st_size, s.st_mtime_ns]
        if (h := self.known.get(_id(s))) in self.have:
            self.now[_id(s)] = entry[3] = h
            return entry
        start = time.time_ns()
        try:
            data, s = _read(fd, name)
        except OSError:
            return [name, "x", s.st_ino, s.st_size, s.st_mtime_ns]
        entry[2] = stat.S_IMODE(s.st_mode) & 0o777
        self.read.append((entry, data, _id(s) if s.st_ctime_ns < start - _SURE else ""))
        self.bytes += len(data)
        self.waiting += len(data)
        if self.bytes > MOST_BYTES:
            raise Refused("The project's files are too big to keep.")
        if self.waiting > _BATCH:
            self._keep()
        return entry

    def _keep(self) -> None:
        """Hash, press and store what was read so far."""
        def press(some: list) -> list[tuple[str, bytes | None]]:
            hashes = [hashlib.sha256(data).hexdigest() for _, data, _ in some]
            return [(h, None if h in self.have else zlib.compress(r[1], 1)) for r, h in zip(some, hashes)]
        lots = [self.read[i:i + 64] for i in range(0, len(self.read), 64)]     # one by one, the threads' own work costs more
        new = {}
        for (entry, _, sure), (h, data) in zip(self.read, itertools.chain.from_iterable(self.pool.map(press, lots))):
            entry[3] = h
            if sure:
                self.now[sure] = h
            if data is not None:
                new[h] = data
        self.db.executemany("INSERT INTO piece VALUES(?, ?)", new.items())
        self.have |= new.keys()
        self.read.clear()
        self.waiting = 0

    def _store(self, entries: list[Entry]) -> str:
        data = json.dumps([[n, k, *rest[:-1], self._store(rest[-1])] if k == "d" else [n, k, *rest] for n, k, *rest in entries]).encode()
        h = "folder " + hashlib.sha256(data).hexdigest()
        if h not in self.have:
            self.db.execute("INSERT INTO piece VALUES(?, ?)", (h, zlib.compress(data, 1)))
            self.have.add(h)
        return h


def _id(s: os.stat_result) -> str:
    """The same file with the same content, as far as the disk's own times say. ctime: no program can set it back."""
    return f"{s.st_dev} {s.st_ino} {s.st_size} {s.st_mtime_ns} {s.st_ctime_ns}"


def _read(fd: int, name: str) -> tuple[bytes, os.stat_result]:
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with open(f, "rb") as opened:
        s = os.fstat(f)
        if not stat.S_ISREG(s.st_mode) or len(data := opened.read(MOST_FILE + 1)) > MOST_FILE:
            raise OSError("not a file to keep")
        return data, s


def _now(fd: int, name: str) -> Entry | None:
    """How this name is now. A folder without what is in it."""
    try:
        s = os.stat(name, dir_fd=fd, follow_symlinks=False)
        mode = stat.S_IMODE(s.st_mode) & 0o777
        if stat.S_ISDIR(s.st_mode):
            return [name, "d", mode]
        if stat.S_ISLNK(s.st_mode):
            return [name, "l", os.readlink(name, dir_fd=fd)]
        if stat.S_ISREG(s.st_mode) and s.st_size <= MOST_FILE:
            with contextlib.suppress(PermissionError):
                return [name, "f", mode, hashlib.sha256(_read(fd, name)[0]).hexdigest()]
    except FileNotFoundError:
        return None
    return [name, "x", s.st_ino, s.st_size, s.st_mtime_ns]


def _open_dir(top: int, path: str) -> int:
    fd = os.dup(top)
    for part in filter(None, path.split("/")):
        try:
            inner = os.open(part, _DIR, dir_fd=fd)
        finally:
            os.close(fd)
        fd = inner
    return fd


def _put(db: sqlite3.Connection, fd: int, name: str, now: Entry | None, new: Entry | None) -> None:
    try:
        _change(db, fd, name, now, new)
    except PermissionError:
        mode = stat.S_IMODE(os.fstat(fd).st_mode)
        os.fchmod(fd, mode | 0o300)     # a read-only folder, as it was or as the run left it
        try:
            _change(db, fd, name, now, new)
        finally:
            os.fchmod(fd, mode)


def _moved(top: int, pairs: dict[str, tuple[Entry | None, Entry | None]]) -> list[str]:
    """Take out of `pairs` what is a skipped folder under a new name, such as .git.bak: it would be deleted, and the old one
    not come back."""
    lost = {was[2] for was, now in pairs.values() if was and was[1] == "x" and was != now}
    found: list[str] = []
    for p in sorted(p for p, (was, now) in pairs.items() if lost and now and not was):
        with contextlib.suppress(OSError):
            if not any(p.startswith(f"{f}/") for f in found) and os.stat(p, dir_fd=top, follow_symlinks=False).st_ino in lost:
                found.append(p)
    for p in [p for p in pairs if any(p == f or p.startswith(f"{f}/") for f in found)]:
        del pairs[p]
    return found


def _change(db: sqlite3.Connection, fd: int, name: str, now: Entry | None, new: Entry | None) -> None:
    if new is None:
        os.rmdir(name, dir_fd=fd) if now and now[1] == "d" else os.unlink(name, dir_fd=fd)
    elif new[1] == "d":
        if not now:
            os.mkdir(name, dir_fd=fd)
        inner = os.open(name, _DIR, dir_fd=fd)
        try:
            os.fchmod(inner, new[2])
        finally:
            os.close(inner)
    else:
        beside = f".mentat-undo-{secrets.token_hex(6)}"
        try:
            if new[1] == "l":
                os.symlink(new[2], beside, dir_fd=fd)
            else:
                with open(os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd), "wb") as f:
                    f.write(_piece(db, new[3]))
                    os.fchmod(f.fileno(), new[2])
                    f.flush()
                    os.fsync(f.fileno())
            os.replace(beside, name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(beside, dir_fd=fd)


def _piece(db: sqlite3.Connection, h: str) -> bytes:
    row = db.execute("SELECT data FROM piece WHERE hash=?", (h,)).fetchone()
    with contextlib.suppress(zlib.error, TypeError):    # TypeError: it isn't there
        if hashlib.sha256(data := zlib.decompress(row[0])).hexdigest() == h.removeprefix("folder "):
            return data
    raise Refused("mentat's copy of the earlier files is damaged.")


def _changed(db: sqlite3.Connection, a: int, b: int) -> dict[str, tuple[Entry | None, Entry | None]]:
    tops = []
    for n in (a, b):
        if not (row := db.execute("SELECT top FROM state WHERE n=?", (n,)).fetchone()):
            raise Refused(f"What the files were then is no longer kept: that is for {DAYS} days.")
        tops.append(row[0])
    out: dict[str, tuple[Entry | None, Entry | None]] = {}

    def walk(one: str | None, two: str | None, at: str) -> None:
        if one == two:
            return
        was, now = ({e[0]: e for e in json.loads(_piece(db, h))} if h else {} for h in (one, two))
        for name in sorted(was.keys() | now.keys()):
            x, y = was.get(name), now.get(name)
            if x == y:
                continue
            if "x" in (e[1] for e in (x, y) if e):  # what is inside is known on one side only
                out[at + name] = (x, y)
                continue
            dirs = [e[3] if e and e[1] == "d" else None for e in (x, y)]
            if not all(dirs) or x[:3] != y[:3]:     # two folders that differ only inside aren't changed themselves
                out[at + name] = (x, y)
            walk(*dirs, f"{at}{name}/")

    walk(tops[0], tops[1], "")
    return out


def _bare(e: Entry | None) -> Entry | None:
    """As _now sees it: a folder without what is in it."""
    return e[:3] if e and e[1] == "d" else e


def _unkept(*both: Entry | None) -> bool:
    return any(e and e[1] == "x" for e in both)


def _there(top: int, path: str) -> Entry | None:
    try:
        at = _open_dir(top, os.path.dirname(path))
    except OSError:     # its folder is gone, or is no folder
        return None
    try:
        return _now(at, os.path.basename(path))
    finally:
        os.close(at)


def _folded(db: sqlite3.Connection, steps: list[tuple[int, int]]) -> tuple[dict[str, tuple[Entry | None, Entry | None]], set[str]]:
    """Each path that differs between the start of these steps and their end, and those that someone else changed between two of them."""
    out: dict[str, tuple[Entry | None, Entry | None]] = {}
    other: set[str] = set()
    for a, b in steps:
        for p, (was, now) in _changed(db, a, b).items():
            first, last = out.get(p, (was, was))
            if _bare(last) != _bare(was):
                other.add(p)
            out[p] = (first, now)
    return {p: (was, now) for p, (was, now) in sorted(out.items()) if p in other or _bare(was) != _bare(now)}, other


def _is_folder(was: Entry | None, now: Entry | None) -> bool:
    return all(e is None or e[1] == "d" for e in (was, now))


def _shown(pairs: dict[str, tuple[Entry | None, Entry | None]]) -> list[str]:
    """The files, the folders with nothing of these in them, and those with other rights."""
    above = {"/".join(p.split("/")[:n]) for p in pairs for n in range(1, p.count("/") + 1)}
    return [p for p, both in pairs.items() if not _is_folder(*both) or p not in above or all(both)]


def _along(path: str, pairs: dict[str, tuple[Entry | None, Entry | None]], free: set[str]) -> bool:
    """It has to come or go with one of these: a folder that one is in, or what was in a folder that became a file, or is in one that was."""
    both = pairs[path]
    return (any(path.startswith(f"{p}/") and not _is_folder(*pairs[p]) for p in free)
            or _is_folder(*both) and not all(both) and any(p.startswith(f"{path}/") for p in free))


def _forget(db: sqlite3.Connection, before: int) -> bool:
    """Drop the states from before this time, with every piece that no other state has. That reads them all, so at most once a day."""
    n = [n for n, in db.execute("SELECT n FROM state ORDER BY n")]
    size = db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
    if size > MOST_KEPT and len(n) > 3:
        before = max(before, n[len(n) // 2])
    elif not n or n[0] > before - 86_400_000:
        return False
    db.execute("DELETE FROM state WHERE n < ?", (before,))
    used: set[str] = set()
    todo = [h for h, in db.execute("SELECT DISTINCT top FROM state WHERE top != ''")]
    while todo:
        if (h := todo.pop()) in used:
            continue
        used.add(h)
        for e in json.loads(_piece(db, h)):
            if e[1] == "d":
                todo.append(e[3])
            elif e[1] == "f":
                used.add(e[3])
    db.executemany("DELETE FROM piece WHERE hash=?", [(h,) for h, in db.execute("SELECT hash FROM piece").fetchall() if h not in used])
    return True


def forget_old(at: Path | None = None) -> None:
    """The states of projects that weren't opened for DAYS."""
    for file in itertools.chain.from_iterable((at or folder()).glob(x) for x in ("*.db", "*.slow")):
        with contextlib.suppress(OSError):
            if file.stat().st_mtime < time.time() - DAYS * 86400:
                file.unlink()
