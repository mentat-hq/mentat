"""direnv runs an .envrc only as long as its text is the one that the person allowed. The scripts that it loads aren't a part of that, so
mentat looks after them: when a command or an edit changes one, the .envrc has to be allowed again, as after a change of its own."""
from __future__ import annotations

import contextlib
import functools
import glob
import hashlib
import os
import re
import stat
import threading
import time
from pathlib import Path

_START = r"""(?:^|[;&|({`!]|\b(?:then|do|else|if|elif|while|until)[ \t])[ \t]*(?:(?:builtin|command|exec|eval|env|time|strict_env|!)[ \t]+|\w+=[^\s;&|()]*[ \t]+){0,8}"""
_WORD = r"""((?:"[^"\n]*"|'[^'\n]*'|\\.|[^\s;&|<>(){}`"'\\])+)"""
_LOADS = re.compile(_START + r"(source|\.|source_env|source_env_if_exists)[ \t]+(?:--[ \t]+)?" + _WORD, re.M)
_UP = re.compile(_START + r"(source_up|source_up_if_exists)(?![\w./])(?:[ \t]+" + _WORD + ")?", re.M)
_RUNS = re.compile(_START + r"(?:(?:ba|z|da|k)?sh|python[\d.]*|node|ruby|perl)(?:[ \t]+-\w+)*[ \t]+" + _WORD, re.M)
_PROGRAM = re.compile(_START + _WORD, re.M)
_EACH = re.compile(r"\bfor\s+\w+\s+in\s+([^;\n]+)")
_MOST = 500


def _allowances() -> list[tuple[Path, Path]]:
    """direnv's notes of what the person allowed, each with the .envrc that it is for."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "direnv/allow"
    return _read(data, data.stat().st_mtime_ns) if data.is_dir() else []


@functools.lru_cache(maxsize=2)
def _read(data: Path, at: int) -> list[tuple[Path, Path]]:
    out = []
    for f in data.iterdir():
        with contextlib.suppress(OSError, ValueError):
            out.append((f, Path(f.read_text().strip())))
    return out


def allowed(envrc: Path) -> bool:
    with contextlib.suppress(OSError):
        mark = hashlib.sha256(os.fsencode(envrc) + b"\n" + envrc.read_bytes()).hexdigest()
        return any(f.name == mark for f, _ in _allowances())
    return False


def _text(p: Path, most: int = 200_000) -> bytes | None:
    """None: no file that a shell could load."""
    try:
        with open(p, "rb", opener=lambda name, flags: os.open(name, flags | getattr(os, "O_NONBLOCK", 0))) as f:  # a command can put a pipe there
            return f.read(most) if stat.S_ISREG(os.fstat(f.fileno()).st_mode) else None
    except (OSError, ValueError):
        return None


@functools.lru_cache(maxsize=500)
def _words(p: Path, here: Path, *at: int) -> list[tuple[str, str]]:
    """How this text loads or runs what, by the names written in it."""
    raw = _text(p) or b""
    if b"\0" in raw:
        return []
    text = re.sub(r"(?m)(^|\s)#.*", r"\1", raw.decode(errors="replace").replace("\\\n", " "))
    text = re.sub(r"\$(?:PWD\b|\{PWD\}|\(pwd\))|(?<![\w/])~(?=/)", lambda m: str(Path.home() if m[0] == "~" else here), text)
    text = re.sub(r"""\$\(dirname (?:--\s+)?"?\$(?:0|BASH_SOURCE|\{BASH_SOURCE(?:\[0\])?\})"?\)|\$\{BASH_SOURCE(?:\[0\])?%/\*\}""", lambda _: str(p.parent), text)
    text = re.sub(r"\$(?:HOME\b|\{HOME\})", lambda _: str(Path.home()), text)
    text += "\n" + "\n".join(a or b for a, b in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", text))  # also what stands inside quotes
    found = [*_LOADS.findall(text), *_UP.findall(text), *(("runs", w) for w in _RUNS.findall(text)), *(("runs", w) for w in _PROGRAM.findall(text) if "/" in w),
             *(("runs", w) for words in _EACH.findall(text) for w in re.findall(_WORD, words))]
    plain = ((how, re.sub(r"\\(.)|[\"']", r"\1", w)) for how, w in found)
    return [(how, w) for how, w in dict.fromkeys(plain) if (w or "up" in how) and not re.search(r"[$`\0]", w)]


def _names(p: Path, here: Path) -> list[tuple[Path, Path]]:
    """The files that this one loads or runs, each with the folder that the names in it count from."""
    out: list[tuple[Path, Path]] = []
    for how, word in _words(p, here, *_state(p)):
        if "up" in how:
            out += [(d / (word or ".envrc"), d) for d in here.parents if os.path.isfile(d / (word or ".envrc"))][:1]
            continue
        at = os.path.normpath(here / word)
        for q in map(Path, sorted(glob.glob(at)) if re.search(r"[*?[]", word) else [at]):
            q = q / ".envrc" if "env" in how and os.path.isdir(q) else q
            if how != "runs" or os.path.isfile(q):
                out.append((q, q.parent if "env" in how else here))
    return out


def _loads(envrc: Path, zones: list[Path]) -> set[Path]:
    """This .envrc and the files in the folders that it loads or runs. When it's too many to look at, the first ones and their folder."""
    out: set[Path] = set()
    todo = [(envrc, envrc.parent)]
    while todo:
        if len(out) > _MOST:
            return out | {envrc.parent}
        at, here = todo.pop(0)
        if at in out or not any(z in p for p in (at.parents, Path(os.path.realpath(at)).parents) for z in zones) and at != envrc:
            continue
        out.add(at)
        if _state(at):
            todo += _names(at, here)
    return out


def _of(zones: list[Path]) -> list[Path]:
    """The allowed .envrc files in these folders and above them."""
    return [e for e in dict.fromkeys(e for _, e in _allowances()) if any(z in e.parents or e.parent in z.parents for z in zones) and os.path.isfile(e)]


_BIG = 5_000_000


@functools.lru_cache(maxsize=500)
def _digest(p: Path, *at: int) -> object:
    text = _text(p, _BIG + 1)
    return at if text and len(text) > _BIG else text and hashlib.sha256(text).digest()


def _state(p: Path) -> tuple:
    """(): no file that a shell could load."""
    try:
        s = os.stat(p)
    except (OSError, ValueError):
        return ()
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) if stat.S_ISREG(s.st_mode) else ()


def _mark(p: Path) -> tuple | None:
    """What is there now, also when it isn't a file. None: nothing."""
    return (os.path.realpath(p), _digest(p, *at) if (at := _state(p)) else None) if os.path.lexists(p) else None


def _take_back(envrc: Path) -> bool:
    """What `direnv deny` does, for each text of it that was allowed."""
    done = False
    for f, e in _allowances():
        if e == envrc:
            with contextlib.suppress(OSError):
                f.unlink()
                done = True
    return done


def _say(p: Path, envrc: Path) -> str:
    return (f"{envrc} loads {p.name}, which changed, so direnv doesn't run it until the person allows it again. "
            "Tell them to look at the change and run `direnv allow`.")[:600]


class _Watch:
    """From the start of a command until nothing runs in the sandbox any more."""

    def __init__(self) -> None:
        self.lock, self.thread, self.at = threading.RLock(), None, 0.0
        self.zones: set[Path] = set()
        self.seen: dict[Path, dict[Path, tuple | None]] = {}
        self.news: list[str] = []

    def hold(self, zones: list[Path]) -> None:
        """Before a command starts."""
        with self.lock:
            if self.thread is None:  # what changed while nothing ran was the person, or an edit
                self.seen, self.zones = {}, set()
            self.at = time.monotonic()
            home = Path(os.path.realpath(Path.home()))  # as a project, commands can only read in it
            more = {z for z in map(Path, map(os.path.realpath, zones)) if z != home and z not in home.parents} - self.zones
            if more:
                self.look()
                self.zones |= more
                self.seen = {e: {**self._loaded(e), **was} for e, was in self.seen.items()}  # new to look at, not changed
            self._more()
            if self.thread is None and _allowances():
                self.thread = threading.Thread(target=self._wait, daemon=True)
                self.thread.start()

    def _loaded(self, envrc: Path) -> dict[Path, tuple | None]:
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            return {p: _mark(p) for p in _loads(envrc, list(self.zones))}
        return {}

    def _more(self) -> None:
        for e in _of(list(self.zones)):
            if e not in self.seen:
                self.seen[e] = self._loaded(e)

    def _wait(self) -> None:
        from .sietch import ROOM
        while True:
            time.sleep(0.2)
            with self.lock:
                runs = True
                with contextlib.suppress(OSError, RuntimeError, ValueError):
                    runs = time.monotonic() - self.at < 2 or bool(ROOM.notes) or ROOM.failed or ROOM.busy()
                    self.look()
                if not runs:
                    self.thread = None
                    return

    def look(self) -> None:
        with self.lock:
            for e, before in self.seen.items():
                now = {p: _mark(p) or was for p, was in before.items()}  # one that is gone does nothing
                self._changed(e, [p for p in now if p != e and now[p] != before[p]])  # first, since a changed one can take long to read
                more = self._loaded(e)
                if now.get(e) == before.get(e):  # else direnv sees it itself
                    self._changed(e, [p for p in more if p not in before] if more else [e])
                self.seen[e] = {**more, **now}
            self._more()  # one that the person has allowed meanwhile

    def _changed(self, envrc: Path, files: list[Path]) -> None:
        if files and _take_back(envrc):
            self.news.append(_say(files[0], envrc))

    def said(self) -> str:
        """After a command: what the person has to know, once."""
        self.look()
        with self.lock:
            news, self.news = list(dict.fromkeys(self.news)), []
        return " ".join(news)


WATCH = _Watch()


def edited(p: Path, root: Path) -> str:
    """After an edit of mentat's."""
    zones = list({Path(os.path.realpath(root)), p.parent})
    def loads(e: Path) -> bool:
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            return p in {Path(os.path.realpath(x)) for x in _loads(e, zones)}
        return True
    return " ".join(_say(p, e) for e in _of(zones) if p != e and loads(e) and _take_back(e))
