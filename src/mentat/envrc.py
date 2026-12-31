"""direnv runs an .envrc only as long as its text is the one that the person allowed. The scripts that it loads aren't a part of that, so
mentat looks after them: when a command or an edit changes one, the .envrc has to be allowed again, as after a change of its own.

Which ones it loads isn't read from how it starts them, there are too many ways. Each file that its text names counts, and each that those name.
Left out is what would only bring needless questions: data that isn't loaded, and values that nothing here uses."""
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

_APART = r"\\\s;&|<>(){}`\"'$"
_PIECES = [re.compile(x) for x in (rf"(?:\\.|[^{_APART}=,:#])+", rf"(?:\\.|[^{_APART}])+", r"(?:\\.|[^\\\n;&|<>(){}`\"'$])+")]  # x.sh in A=x.sh:y, then a=b.sh, then "x y.sh"
_WHOLE = re.compile(r"""(?:"[^"\n]*"|'[^'\n]*'|\$\([^()\n]*\)|\\.|[^\s;&|<>()`"'\\])+""")  # "a b"/c.sh and a"b".sh as the shell joins them
_EACH = re.compile(r"\bfor\s+\w+\s+in\s+([^;\n]+)")
_AGAIN = re.compile(r"\bwatch_(?:file|dir)\b(?:\\\n|[^\n;&|`$()])*")  # only makes direnv load again
_LOADS = re.compile(r"""\b(?:source\w*|eval|dotenv\w*|PATH_add|path_add|load_prefix)\b|(?:^|[;&|({"'`]|\b(?:then|do|else)\b)[ \t]{0,9}\.[ \t]|(?<![\w.-])\w{0,4}sh(?:[ \t]|$)|export[ \t]+["']?[$`]|(?<!<)<(?!<)""")  # a line that loads something
_NEXT = re.compile(r"""(?:^|[\s;&|({"'`])(?:source\w*|\.|\w*sh|cat)[ \t]+(?:--[ \t]+)?["']?([\w.-]+)""")
_VALUE = re.compile(r"""(?:^|(?<=[\s;&|(]))(\w+)=((?:"[^"\n]*"|'[^'\n]*'|[^\s;&|()"'`])*)(?=[\s;&|)]|$)""", re.M)
_USED = re.compile(r"(?:BASH_)?ENV|PATH|LD_\w+|\w*(?:STARTUP|OPT|OPTS|OPTIONS|COMMAND|ASKPASS|EDITOR|PAGER|SHELL|GIT_SSH|WRAPPER|RUNNER|LAUNCHER|DIFF|CONFIG_FILE|USERCONFIG)"
                   r"|GIT_CONFIG\w*|VISUAL|BROWSER|CC|CXX|LESSOPEN")  # shells and tools run what these name
_INSIDE = re.compile(r"\$(?:\w+|\{[^{}\n]*\}|\([^()\n]*\))")
_DATA = r".*\.(?:jsonl?|ya?ml|toml|lock|md|txt|csv|tsv|log|db|sqlite3?|duckdb|parquet)"  # commands change these all the time, and nothing runs them
_OTHER = _DATA + r"|.*\.(?:pyi?|[cm]?[jt]sx?|rb|pl|lua|php|go|rs|[ch]|cpp|java|html?|css|svg)"
_SYSTEM = tuple(map(Path, ("/usr", "/etc", "/bin", "/sbin", "/proc", "/sys", "/dev")))
_STAR = re.compile(r"[*?[]")
_VARIABLE = re.compile(r"\$(?:\w+|\{[#!]?\w*)")
_MOST, _MOST_WORDS = 500, 5000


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


def allowed(envrc: Path) -> int:
    """When the person allowed this text of it. 0: they didn't."""
    with contextlib.suppress(OSError):
        raw = envrc.read_bytes()
        marks = {hashlib.sha256(os.fsencode(p) + b"\n" + raw).hexdigest() for p in (envrc, Path(os.path.realpath(envrc)))}
        return max((f.stat().st_mtime_ns for f, _ in _allowances() if f.name in marks), default=0)
    return 0


def _text(p: Path, most: int = 200_000) -> bytes | None:
    """None: no file that a shell could load."""
    try:
        with open(p, "rb", opener=lambda name, flags: os.open(name, flags | getattr(os, "O_NONBLOCK", 0))) as f:  # a command can put a pipe there
            return f.read(most) if stat.S_ISREG(os.fstat(f.fileno()).st_mode) else None
    except (OSError, ValueError):
        return None


def _pieces(text: str) -> dict[str, None]:
    found = dict.fromkeys(re.sub(r"\\(.)", r"\1", w.strip()) for piece in _PIECES for w in piece.findall(text))
    return found | dict.fromkeys(w.lstrip("-") for w in found if w[:1] == "-")


def _uncommented(line: str) -> str:
    if line.lstrip()[:1] == "#":
        return ""
    quoted = re.sub(r"(?<=\w)'(?=\w)", "_", line)  # a # before the last quote mark can stand inside a text
    end = max(quoted.rfind(c) for c in "\"'`}") + 1
    comment = re.search(r"\s#", line[end:])
    return line[:end + comment.start()] if comment else line


def _braces(text: str) -> str:
    """env/{a,b}.sh also as env/a.sh env/b.sh"""
    more = []
    for m in re.finditer(r"\{([^{}\s]{1,500})\}([^\s;&|<>(){}`\"'$]{0,200})", text):
        if "," in m[1] and len(more) < _MOST_WORDS:
            before = re.split(r"[\s;&|<>(){}`\"'$=]", text[max(0, m.start() - 200):m.start()])[-1]
            more += [before + w + m[2] for w in m[1].split(",")]
    return "\n".join([text, *more])


@functools.lru_cache(maxsize=100)
def _words(p: Path, near: bool, raw: bytes, elsewhere: frozenset[str]) -> tuple[list[str], bool, frozenset[str], frozenset[str]]:
    """What in this shell text can be the name of a file, whether it looks in the folders above, the variables that it uses, and those that
    were left out because neither it nor something `elsewhere` uses them. After something that only a shell can
    work out, it's the part that is written there. Not `near`: nvm.sh and the like have thousands of words, so there it's only what has a
    folder in front or stands right after `source`."""
    first = raw.split(b"\n", 1)[0]
    other = p.name != ".envrc" and (not re.search(rb"sh\b", first) if first[:2] == b"#!" else re.fullmatch(_OTHER, p.name, re.I))
    if b"\0" in raw or other or not near and any(d in p.parents for d in _SYSTEM):
        return [], False, frozenset(), frozenset()
    text = "\n".join(map(_uncommented, _AGAIN.sub("", raw.decode(errors="replace")).split("\n"))).replace("\\\n", " ")
    used, idle = frozenset(re.findall(r"\$\{?[#!]?(\w+)", text)), set()

    def value(m: re.Match) -> str:
        if m[1] in used or m[1] in elsewhere or _USED.fullmatch(m[1]) or re.search(r"\$\(|`|\.\w*sh[\"']?$", m[2]):
            return m[0]
        idle.add(m[1])
        return ""

    text = _VALUE.sub(value, text)
    each = {w for words in _EACH.findall(text) for w in words.split()}
    text = _braces(re.sub(r"\$(?:PWD\b|\{PWD\})", ".", re.sub(r"(?<![\w/])~(?=/)|\$(?:HOME\b|\{HOME\})", lambda _: str(Path.home()), text)))
    loading = "\n".join(x for x in text.split("\n") if _LOADS.search(x.strip()))
    whole: dict[str, None] = {}
    given: dict[str, set[str]] = {}
    for m in _VALUE.finditer(text):
        given.setdefault(m[1], set()).add(re.sub(r"[\"']", "", m[2]))
    known = {name: v for name, (v, *more) in ((n, tuple(vs)) for n, vs in given.items()) if not more and v and "$" not in v}
    for w in _WHOLE.findall(loading):
        u = re.sub(r"[\"']|\\(?=.)", "", w)
        u = re.sub(r"\$(?:(\w+)|\{(\w+)\})", lambda m: known.get(m[1] or m[2], m[0]), u) if u.count("$") > 1 else u
        if "$" in u:
            g = re.sub(r"\*+", "*", _INSIDE.sub("*", _INSIDE.sub("*", u)))  # shell-computed parts stand for any name that fits the written parts
            if "$" not in g and not re.search(r"(?:^|\s)\*(?:\s|$)", g):
                whole[g] = None
        elif re.search("[\"']", w):
            whole[u] = None
    loaded = whole | _pieces(_VARIABLE.sub("$", loading)) | _pieces(_VARIABLE.sub("$", _INSIDE.sub("*", loading)))
    found = [w for w in loaded | _pieces(_VARIABLE.sub("$", text)) if w in loaded or w in each or not (re.fullmatch(_DATA, w, re.I) or "*" in w)]
    if not near:
        after = set(_NEXT.findall(loading))
        found = [w for w in found if "/" in w or w in after]
    out = [w for w in found if 0 < len(w) < 1000 and "\0" not in w and (re.search(r"\w", w) or w in each or ".." in w or w == ".")]
    out += [".env"] * ("dotenv" in text) + [".venv/bin/", ".direnv/python-*/bin/", "node_modules/.bin/"] * ("layout" in text)
    return out[:_MOST_WORDS], "source_up" in text, used, frozenset(idle)


def _names(names: list[str], up: bool, bases: tuple[Path, ...], zones: list[Path]) -> list[Path]:
    """The files with these names, as seen from the folder of the text, those of the ones that led to it, and the folders that it names."""
    out: dict[Path, None] = {}
    folders: dict[Path, None] = {}

    def look(base: Path, w: str) -> None:
        at = os.path.normpath(os.path.join(base, w))
        if re.match(r"/+[^/]*[*?[]", at) or len([x for x in at.split("/") if _STAR.search(x)]) > 3:  # half the computer
            return
        for q in sorted(glob.glob(at, include_hidden=True)) if _STAR.search(w) else [at]:
            if os.path.isfile(q):
                out[Path(q)] = None
                folders[Path(q).parent] = None  # activate puts its own into PATH
            elif os.path.isdir(q):
                folders[Path(q)] = None
                if os.path.isfile(at := os.path.join(q, ".envrc")):
                    out[Path(at)] = None

    starred = [w for w in names if _STAR.search(w)]
    names = [w for w in names if w not in set(starred[50:])] if len(starred) > 50 else names
    for w in names:
        if w[0] == "/":
            look(Path("/"), w)
        for base in bases:
            look(base, w.lstrip("/"))
    for d in [d for d in folders if d not in bases and _in(d, zones)][:20_000 // (len(names) + 1)]:  # cd there, or a folder for PATH
        for w in names:
            if os.path.isfile(q := os.path.normpath(d / w.lstrip("/"))):  # /b.sh is what is left of "a"/b.sh and $A/b.sh
                out[Path(q)] = None
    if up:
        for w in {".envrc", *(w for w in names if "/" not in w)}:
            out |= dict.fromkeys([d / w for b in bases for d in b.parents if os.path.isfile(d / w)])
    return list(out)


def _in(p: Path, zones: list[Path]) -> bool:
    return any(z == q or z in q.parents for q in (p, Path(os.path.realpath(p))) for z in zones)


def _loads(envrc: Path, zones: list[Path], known: dict | None = None) -> set[Path]:
    """This .envrc and the files in the folders that it loads or runs, also through one elsewhere. When it's too many to look at, the first
    ones and their folder. Only the first that isn't `known`, if there is one: reading it can take long."""
    elsewhere: frozenset[str] = frozenset()
    while True:
        seen: set[Path] = set()
        used, idle = set(), set()
        todo: list[tuple[Path, tuple[Path, ...]]] = [(envrc, ())]
        while todo and len(seen) <= _MOST:
            at, bases = todo.pop(0)
            if at in seen:
                continue
            seen.add(at)
            near = _in(at, zones)
            if known is not None and near and at not in known:
                return {at}
            if _state(at):
                names, up, uses, leaves = _words(at, near, _text(at) or b"", elsewhere)
                used |= uses
                idle |= leaves
                bases = tuple(dict.fromkeys([at.parent, *bases]))
                todo += [(q, bases) for q in _names(names, up, bases, zones) if q not in seen]
        if not idle & used:
            return {p for p in seen if p == envrc or _in(p, zones)} | ({envrc.parent} if todo else set())
        elsewhere |= idle & used  # one of the others uses it


def _of(zones: list[Path]) -> list[Path]:
    """The allowed .envrc files in these folders and above them, also one that is away just now."""
    def near(at: Path) -> bool:
        return any(z == at or z in at.parents or at in z.parents for z in zones)
    have = list(dict.fromkeys(e for _, e in _allowances()))
    reals = {os.path.realpath(e) for e in have}
    out = {e: None for e in have if near(e.parent) or near(Path(os.path.realpath(e.parent)))}
    for z in zones:
        for d in (z, *z.parents):
            if (at := d / ".envrc").is_symlink() and os.path.realpath(at) in reals:  # direnv may note only the target
                out[at] = None
    return list(out)


_BIG = 5_000_000


def _digest(p: Path, at: tuple) -> object:
    """Read each time, since a program can write so that the file's times stay."""
    if at[2] > _BIG:
        return at
    text = _text(p, _BIG)
    return text and hashlib.sha256(text).digest()


def _state(p: Path) -> tuple:
    """(): no file that a shell could load."""
    try:
        s = os.stat(p)
    except (OSError, ValueError):
        return ()
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode & 0o111) if stat.S_ISREG(s.st_mode) else ()


def _mark(p: Path) -> tuple | None:
    """What is there now, also when it isn't a file. None: nothing."""
    return (os.path.realpath(p), (_digest(p, at), at[-1]) if (at := _state(p)) else None) if os.path.lexists(p) else None


def _take_back(envrc: Path, also: str = "") -> bool:
    """What `direnv deny` does, for each text of it that was allowed."""
    done, targets = False, {os.path.realpath(envrc)} | ({also} if also else set())
    for f, e in _allowances():
        if e == envrc or os.path.realpath(e) in targets:
            with contextlib.suppress(OSError):
                f.unlink()
                done = True
    return done


def _say(p: Path, envrc: Path) -> str:
    return (f"{envrc} {'' if p == envrc else f'names {p.name}, which '}changed, so direnv doesn't run it until the person allows it again. "
            "Tell them to look at the change and run `direnv allow`.")[:600]


class _Watch:
    """From the start of a command until nothing runs in the sandbox any more."""

    def __init__(self) -> None:
        self.lock, self.thread, self.at = threading.RLock(), None, 0.0
        self.began = 0
        self.zones: set[Path] = set()
        self.seen: dict[Path, dict[Path, tuple | None]] = {}
        self.news: list[str] = []

    def hold(self, zones: list[Path]) -> None:
        """Before a command starts."""
        with self.lock:
            if self.thread is None:  # what changed while nothing ran was the person, or an edit
                self.seen, self.zones, self.began = {}, set(), time.time_ns()
            self.at = time.monotonic()
            home = Path(os.path.realpath(Path.home()))  # as a project, commands can only read in it
            more = {z for z in map(Path, map(os.path.realpath, zones)) if z != home and z not in home.parents} - self.zones
            if more:
                self.look()
                self.zones |= more
                self.seen = {e: {**self._loaded(e), **was} for e, was in self.seen.items()}  # new to look at, not changed
            self._more()
            if self.thread is None:
                self.thread = threading.Thread(target=self._wait, daemon=True)
                self.thread.start()

    def _loaded(self, envrc: Path, known: dict | None = None) -> dict[Path, tuple | None]:
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            return {p: _mark(p) for p in _loads(envrc, list(self.zones), known)}
        return {}

    def _more(self) -> None:
        for e in _of(list(self.zones)):
            if e not in self.seen:
                self.seen[e], yes = self._loaded(e), allowed(e)
                late = [p for p in self.seen[e] if p != e and (at := _state(p)) and at[4] > yes]
                if yes > self.began and late:  # the person said yes just now, and a program that runs on changed it right after
                    self._again(e, late[0])

    def _again(self, envrc: Path, changed: Path) -> None:
        was = self.seen.pop(envrc).get(envrc)  # until the person allows it again
        if _take_back(envrc, was[0] if was else ""):
            self.news.append(_say(changed, envrc))

    def _wait(self) -> None:
        from .sietch import ROOM
        took = 0.0
        try:
            while True:
                time.sleep(min(1, max(0.2, 10 * took)))
                with self.lock:
                    runs, start = True, time.monotonic()
                    with contextlib.suppress(OSError, RuntimeError, ValueError):
                        runs = time.monotonic() - self.at < 2 or bool(ROOM.notes) or ROOM.failed or ROOM.busy()
                        self.look()
                    took = time.monotonic() - start
                    if not runs:
                        self.thread = None
                        return
        except BaseException:
            self.thread = None  # the next command starts another
            raise

    def look(self) -> None:
        with self.lock:
            for e, before in list(self.seen.items()):
                # The .envrc too: with the old text back, direnv would take the old yes, whatever changed in between.
                now = {p: _mark(p) or was for p, was in before.items()}  # one that is gone does nothing
                more = {} if now != before else self._loaded(e, before)
                changed = [p for p in now if now[p] != before[p]] or ([p for p in more if p not in before] if more else [e])
                if changed:
                    self._again(e, changed[0])
                else:
                    self.seen[e] = {**more, **now}
            self._more()  # one that the person has allowed meanwhile

    def said(self) -> str:
        """After a command: what the person has to know, once."""
        self.look()
        with self.lock:
            news, self.news = list(dict.fromkeys(self.news)), []
        return " ".join(news)


WATCH = _Watch()


def edited(p: Path, root: Path) -> str:
    """After an edit of mentat's."""
    real = Path(os.path.realpath(p))
    zones = list(dict.fromkeys([Path(os.path.realpath(root)), p.parent, real.parent]))
    def loads(e: Path) -> bool:
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            return real in {Path(os.path.realpath(x)) for x in _loads(e, zones)}
        return True
    return " ".join(_say(p, e) for e in _of(zones) if loads(e) and _take_back(e))
