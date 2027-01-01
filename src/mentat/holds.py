"""Looks after what the sandbox covers (sietch.py) for as long as programs run in it. When one of these files or folders gets a new
one in its place on the disk, what runs in the sandbox ends, and git's settings and hooks there are compared with the ones from
before. Linux tells about such a change at once (inotify). On a disk that can't, nothing goes on after its command."""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import os
import select
import struct
import subprocess
import threading
import time
from pathlib import Path

from . import sietch

_CHANGES = 0x40 | 0x80 | 0x100 | 0x200  # moved away or here, made, deleted
_SILENT = {0x01021997, 0x6969, 0x65735546, 0xFF534D42, 0xFE534D42, 0x517B}  # 9p (/mnt/c in WSL), nfs, fuse, cifs, smb2, smb
_OPENS = {"--ro-bind", "--ro-bind-try", "--bind", "--bind-try", "--dev-bind", "--dev-bind-try"}


class _Holds:
    def __init__(self) -> None:
        self.lock, self.fd = threading.RLock(), -1
        self.names: dict[int, tuple[Path, set[str]]] = {}  # what to look for in each folder
        self.kept: dict[Path, object] = {}  # git's settings and hooks as they were
        self.lost: set[Path] = set()
        self.blind = self.ended = ""  # why changes can't be seen here, and why programs were ended (not said yet)
        self.held: dict[int, float] = {}  # by thread, when it last made a command ready: that one can still be about to start

    def hold(self, words: list[str], settings: list[str], later: set[str]) -> None:
        """Before a command starts, with bwrap's options for it. `settings`: the ones for git. `later`: where a sign-in can be made."""
        with self.lock:
            try:
                self._hold(words, {settings[i + 2] for i in range(0, len(settings), 3)}, later)
            except (OSError, RuntimeError, ValueError, AttributeError):
                self.blind = "mentat couldn't watch the files that the sandbox protects, such as git's settings and hooks"

    def _hold(self, words: list[str], git: set[str], later: set[str]) -> None:
        self.look()
        if runs := self._runs():
            here = [Path(os.path.realpath(z)) for key in list(sietch.ROOM.notes) for z in key] or [Path("/")]
            # What runs has no cover on these, so it may have written there already: `settle` looks after them.
            self.kept |= {p: None for p in map(Path, git) if p not in self.kept and any(z == p or z in p.parents for z in here)}
        elif not any(t != threading.get_ident() and time.monotonic() - at < 2 for t, at in self.held.items()):
            self.held = {}
            for wd in self.names:
                self.libc.inotify_rm_watch(self.fd, wd)
            self.names, self.lost, self.blind, self.kept = {}, set(), "", {}
        self.held[threading.get_ident()] = time.monotonic()
        if self.fd < 0:
            self._open()
        for p in covers(words, git, later):
            if runs and str(p) in git and self.kept.get(p, "") is None or os.getuid() and not os.access(p.parent, os.W_OK):
                continue  # nobody but root can put another one there
            self._watch(p)
        for p in map(Path, git):
            if p not in self.kept or not runs:
                self.kept[p] = _as_it_is(p)

    def _runs(self) -> bool:
        return bool(sietch.ROOM.notes) or sietch.ROOM.busy()

    def _open(self) -> None:
        try:
            self.libc = ctypes.CDLL(None, use_errno=True)
            self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        except (OSError, AttributeError):  # `_watch` sees that there is none
            pass
        if self.fd >= 0:
            threading.Thread(target=self._wait, daemon=True).start()

    def _watch(self, p: Path) -> None:
        folder, kind = os.fsencode(p.parent), ctypes.create_string_buffer(512)
        if not p.parent.is_dir():
            return
        wd = self.libc.inotify_add_watch(self.fd, folder, _CHANGES) if self.fd >= 0 else -1
        if wd < 0:
            self.blind = "This system lets mentat watch no more files (its limits are fs.inotify.max_user_watches and max_user_instances)"
        elif self.libc.statfs(folder, kind) or struct.unpack_from("l", kind)[0] & 0xFFFFFFFF in _SILENT:
            self.blind = "The disk of this project, such as a Windows or network drive, doesn't tell when a file changes"
        if wd >= 0:
            self.names.setdefault(wd, (p.parent, set()))[1].add(p.name)

    def _wait(self) -> None:
        poll = select.poll()
        poll.register(self.fd, select.POLLIN)
        while True:
            poll.poll()
            with contextlib.suppress(OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                with self.lock:
                    self.look()
                    if self.lost:
                        sietch.ROOM.found += self.mend()

    def look(self) -> None:
        """What changed since. What runs in the sandbox ends first of all."""
        hit: set[Path] = set()
        gone: set[Path] = set()
        with self.lock:
            while self.fd >= 0:
                try:
                    data = os.read(self.fd, 65536)
                except BlockingIOError:
                    break
                while data:
                    wd, what, _, n = struct.unpack_from("iIII", data)
                    name, data = os.fsdecode(data[16:16 + n].rstrip(b"\0")), data[16 + n:]
                    if what & 0x4000:  # too many to tell
                        hit |= {at / x for at, names in self.names.values() for x in names}
                        continue
                    at, names = self.names.get(wd, (Path("/"), set()))
                    if what & 0x8000:
                        self.names.pop(wd, None)
                    elif name in names or sietch.NEW_KEY in names and not sietch._SSH_OPEN.fullmatch(name):
                        (gone if what & 0x240 and at.parent.name == "worktrees" else hit).add(at / name)
            end = time.monotonic() + 0.1
            while gone and not hit and time.monotonic() < end and any(p.parent.is_dir() for p in gone):
                time.sleep(0.005)
            hit |= {p for p in gone if p.parent.is_dir()}  # not when git takes a whole worktree away
            if hit and self._runs():
                if sietch.ROOM.busy():
                    self.ended = "Git's settings or a sign-in changed outside"
                    sietch.ROOM.end()
                self.lost |= hit

    def mend(self) -> list[str]:
        """After that: git's settings and hooks that aren't the ones from before are turned off, but for plain settings. Which."""
        off: list[str] = []
        with self.lock:
            self.look()
            if self.blind:
                if sietch.ROOM.left():
                    self.ended = self.blind
                    sietch.ROOM.end()
                self.lost |= set(self.kept)
            for p, before in self.kept.items() if self.lost else ():
                if before is not None and any(p == x or x in p.parents for x in self.lost):
                    end = time.monotonic() + 2
                    while os.path.lexists(f"{p}.lock") and time.monotonic() < end:  # git is still writing
                        time.sleep(0.02)
                    off += _hooks(p, before) if isinstance(before, dict) else _settings(p, before)
                    self.kept[p] = _as_it_is(p)
            self.lost = set()
        return off


def covers(words: list[str], git: set[str], later: set[str]) -> list[Path]:
    """The places with a cover on something from the disk, not in a folder of the sandbox's own."""
    own, out, i = {"/": False}, [], 0
    def on_disk(p: str) -> bool:
        while p not in own:
            p = os.path.dirname(p)
        return not own[p]
    while i < len(words):
        w = words[i]
        n = 3 if w in _OPENS or w in ("--symlink", "--setenv") else 2 if w in ("--tmpfs", "--dev", "--proc", "--perms", "--remount-ro", "--unsetenv", "--chdir") else 1
        if w in _OPENS or w in ("--tmpfs", "--dev", "--proc"):
            at = words[i + n - 1]
            if at in git or w == "--tmpfs" or w.startswith("--ro-bind") and words[i + 1] != at:
                out += [Path(at)] if at != "/" and on_disk(at) and os.path.lexists(at) else []  # what isn't there yet, a command can make
            own[at] = w not in _OPENS
        i += n
    return list(dict.fromkeys([*out, *(Path(p) for p in later if on_disk(os.path.dirname(p)))]))


def _as_it_is(p: Path) -> object:
    """The text of a file with settings, or each hook in a folder. None: looked after elsewhere (`settle`)."""
    if p.name in (".git", "gitdir"):
        return None
    if p.is_dir():
        return _each(p)
    try:
        return sietch._small(p)
    except OSError:
        return ""


def _each(folder: Path) -> dict[str, tuple]:
    out: dict[str, tuple] = {}
    for d in (folder, folder / "_"):  # husky's are one deeper
        for f in sorted(d.iterdir()) if d.is_dir() and not d.is_symlink() else ():
            if f.suffix != ".sample" and ".off-" not in f.name and (f.is_symlink() or f.is_file()):
                with contextlib.suppress(OSError):
                    s = f.lstat()
                    big = s.st_size > 1_000_000 or len(out) > 1000
                    out[str(f)] = (os.readlink(f),) if f.is_symlink() else (s.st_ino, s.st_ctime_ns) if big else (s.st_mode, hashlib.sha256(f.read_bytes()).hexdigest())
    return out


def _hooks(folder: Path, before: dict) -> list[str]:
    if folder.is_symlink():
        sietch._away(folder)
        return ["its hooks"]
    off = [Path(f) for f, now in _each(folder).items() if before.get(f) != now]
    for f in off:
        sietch._away(f)
    return [f"the hook {f.name}" for f in off]


def _settings(p: Path, before: str) -> list[str]:
    def new() -> set[str]:
        if p.is_symlink() or not p.is_file() or p.stat().st_nlink > 1 or p.stat().st_size > 99_999 or p.name == "commondir":
            return {"\0"}
        return sietch._values(sietch._small(p)) - known
    if not os.path.lexists(p):
        return []
    with contextlib.suppress(OSError):
        if not p.is_symlink() and p.stat().st_nlink == 1 and sietch._small(p) == before:
            return []
    known = sietch._values(before)
    had, more = {x.partition("\n")[0] for x in known}, new()
    keys = sorted({x.partition("\n")[0] for x in more})
    if not keys:
        return []
    if "\0" not in more and not had & set(keys):
        for key in keys:
            subprocess.run(["git", "config", "-f", str(p), "--unset-all", key], capture_output=True, timeout=5)
        if not new():
            return keys
    sietch._away(p)
    p.write_text(before)
    return ["its settings, which are as before"]


HOLDS = _Holds()
