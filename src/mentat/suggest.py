"""What could come next in a command that is being typed in the page's terminal (terminal.py), from the lists in completions.py and
from the project's own files. Those are only read: nothing is run because a word was typed. Whatever a list holds, a row only adds
letters to the word that is there already, and only such that no shell reads as anything else."""
from __future__ import annotations

import contextlib
import hashlib
import itertools
import json
import os
import re
import stat
import struct
import time
from collections.abc import Iterator
from pathlib import Path

from . import completions

PLAIN = re.compile(r"[\w./:@%+,-]+", re.ASCII)  # typed as it stands
LINE = re.compile(r"[\w./:@%+,=\- ]*", re.ASCII)  # one with a quote, a variable, a pipe or a second command gets no rows
MOST = 100
BIG = 1 << 20  # bytes of a file
MANY = 5000  # branches, tags
READ, READ_BYTES = 500, 20 * BIG  # files read to see whether only their time is another
SECONDS = 1  # that looking for changed files may take: then it's those found so far
LONG = 4096  # a path
FILES = 10_000  # that git keeps: one with more gets no changed files, as looking at each takes too long

# What is typed most comes first, the rest in the order of the lists.
FIRST = {k: v.split() for k, v in {
    "git": "status add commit diff push pull switch log stash worktree",
    "git stash": "push pop list apply show drop",
    "git worktree": "add list remove",
    "gh": "pr issue run repo workflow release api auth browse search",
    "gh pr": "create view list checkout checks diff merge comment edit review",
    "gh issue": "list view create comment edit close",
    "gh run": "list view watch rerun"}.items()}

Row = tuple[str, str, str]  # what is typed from here on, how it is shown, what it does


def rows(line: str, at: Path | None = None, top: Path | None = None) -> list[Row]:
    """For the line up to the cursor. `at`: the shell's folder, in `top`, one that the person opened."""
    *words, last = line.lstrip(" ").split(" ") if LINE.fullmatch(line) else [""]
    words = [w for w in words if w]
    if not words or "/" in words[0] or not (tool := completions.tool(words[0])):
        return []
    node, path, above, used, value, place = _whole(tool), words[0], [], set(), None, 0  # above: options that go on counting for the subcommands
    only_values = False
    for word in words[1:]:
        if value:
            value = None
        elif word == "--":
            only_values = True
        elif word.startswith("-") and not only_values:
            option = _option(node, above, word)
            used.update(option["n"] if option else [word])
            args = option.get("a") if option else None
            if args and "q" not in option and "=" not in word and not args[0].get("opt"):
                value = args[0]
        elif not place and (sub := next((s for s in node.get("s", []) if word in s["n"]), None)):
            above, node, path = above + [o for o in node.get("o", []) if o.get("p")], _whole(sub), f"{path} {sub['n'][0]}"
        else:
            place += 1
            if _nth(node, place - 1).get("c"):
                return []  # a command of its own
    if value:
        found = _values(value, at, top or at)
    elif last.startswith("-") and not only_values:
        found = [(_starts(o, last), ", ".join(o["n"]), o.get("d", ""), " " if (o.get("a") or [{}])[0].get("opt") else o.get("q", " ")) for o in [*node.get("o", []), *above] if o.get("m") or not used & set(o["n"])]
    else:
        found = [(_starts(s, last), _starts(s, last), s.get("d", ""), " ") for s in _ordered(node.get("s", []), path) if not place] + _values(_nth(node, place), at, top or at)
    seen: dict[str, Row] = {}
    for name, shown, what, after in found:
        if name.startswith(last) and name != last and PLAIN.fullmatch(name) and name not in seen and after in (" ", "=", ""):
            seen[name] = (name[len(last):] + ("" if name.endswith("/") else after), shown, what)
    return list(seen.values())[:MOST]


def _whole(node: dict) -> dict:
    """With what it takes over from another tool, as `docker compose` from docker-compose. Once: that one may name this one."""
    return {**(completions.tool(node["u"]) or {}), **node} if node.get("u") else node


def _ordered(subs: list[dict], path: str) -> list[dict]:
    first = FIRST.get(path, [])
    return sorted(subs, key=lambda s: first.index(s["n"][0]) if s["n"][0] in first else len(first))


def _nth(node: dict, place: int) -> dict:
    args = node.get("a", [])
    return args[place] if place < len(args) else args[-1] if args and args[-1].get("many") else {}


def _starts(entry: dict, word: str) -> str:
    return next((n for n in entry["n"] if n.startswith(word) and n != word), "")


def _option(node: dict, above: list[dict], word: str) -> dict | None:
    known = {n: o for o in [*above, *node.get("o", [])] for n in o["n"]}
    return known.get(word.partition("=")[0]) or (known.get("-" + word[-1]) if re.fullmatch(r"-\w\w+", word) and not node.get("w") else None)


def _values(arg: dict, at: Path | None, top: Path | None) -> list[tuple[str, str, str, str]]:
    fixed = [(v[0], v[0], v[1] if len(v) > 1 else "", " ") for v in arg.get("v", [])]
    live = [(n, n, what, " ") for kind in arg.get("l", []) if at and (look := LIVE.get(kind)) for n, what in look(at, top) if not n.startswith("-")]  # it would be read as an option
    return live + fixed


# ---------- the project's own ----------

def _bytes(path: Path, within: Path, most: int = BIG) -> bytes | None:
    """None for one that is missing, too big, or lies somewhere else."""
    with contextlib.suppress(OSError, RuntimeError):
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:  # what was opened is looked at, not what the name leads to by then
            now = os.fstat(fd)
            if stat.S_ISREG(now.st_mode) and now.st_size <= most and Path(f"/proc/self/fd/{fd}").readlink().is_relative_to(within.resolve()):
                with open(fd, "rb", closefd=False) as f:
                    return f.read(most)
        finally:
            os.close(fd)
    return None


def _text(path: Path, within: Path, most: int = BIG) -> str:
    return (_bytes(path, within, most) or b"").decode(errors="replace").replace("\r\n", "\n")


def _plain(text: str) -> str:
    return "".join(c for c in text if c.isprintable())[:200]


def _git(at: Path) -> tuple[Path, Path, Path] | None:
    """(its folder, the one that all worktrees share, the top of the files)"""
    for folder in (at, *at.parents):
        here = folder.resolve() / ".git"
        if here.is_file():  # a worktree or a submodule, when the folder that it names says so too: else it could name any
            to = _text(here, folder, LONG).removeprefix("gitdir:").strip()
            if not to or not (git := (folder / to).resolve()).is_dir():
                return None
            if back := _text(git / "gitdir", git, LONG).strip():
                return (git, git.parent.parent if git.parent.name == "worktrees" else git, folder) if (git / back).resolve() == here else None
            back = re.search(r"^[ \t]*worktree[ \t]*=[ \t]*(\S+)", _text(git / "config", git), re.MULTILINE)
            return (git, git, folder) if back and (git / back[1]).resolve() == here.parent else None
        if here.is_dir():
            return (here, here, folder) if here.resolve() == here else None
    return None


def _refs(common: Path, kind: str) -> dict[str, float]:
    """{name: when its file changed, 0 for a packed one}"""
    found = {name.removeprefix(f"refs/{kind}/"): 0.0 for line in _text(common / "packed-refs", common).splitlines()[:MANY]
             if (name := line.partition(" ")[2]).startswith(f"refs/{kind}/")}
    folders = [top] if (top := common / "refs" / kind).resolve() == top else []
    left = MANY
    while folders and left > 0:
        with contextlib.suppress(OSError), os.scandir(folders.pop()) as entries:
            for e in itertools.islice(entries, left):
                left -= 1
                if e.is_dir(follow_symlinks=False):
                    folders.append(Path(e.path))
                elif not e.name.endswith(".lock"):
                    found[os.path.relpath(e.path, top)] = e.stat(follow_symlinks=False).st_mtime
    return found


def _latest(kind: str):
    """The last one changed first, the current one last."""
    def look(at: Path, top: Path) -> Iterator[tuple[str, str]]:
        if where := _git(at):
            now = _text(where[0] / "HEAD", where[0]).strip().removeprefix("ref: refs/heads/") if kind == "heads" else ""
            found = _refs(where[1], kind)
            yield from ((n, "current" if n == now else "") for n in sorted(found, key=lambda n: (n == now, -found[n], n)) if not n.endswith("/HEAD"))
    return look


def remotes(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    if where := _git(at):
        yield from ((n, "") for n in dict.fromkeys(re.findall(r'^[ \t]*\[remote "([^"\n]+)"\]', _text(where[1] / "config", where[1]), re.MULTILINE)))


def stashes(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    """By number, the newest first: git takes it for stash@{0}, whose braces a shell could read."""
    if where := _git(at):
        lines = _text(where[1] / "logs/refs/stash", where[1]).splitlines()
        yield from ((str(n), _plain(line.partition("\t")[2])) for n, line in enumerate(lines[:-MOST - 1:-1]))


def worktrees(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    """The added ones, with their branches."""
    if (where := _git(at)) and (kept := where[1] / "worktrees").is_dir() and kept.resolve() == kept:
        for each in sorted(itertools.islice(kept.iterdir(), MOST)):
            if to := _text(each / "gitdir", kept, LONG).strip():
                yield os.path.relpath((each / to).parent, at), _plain(_text(each / "HEAD", kept, LONG).strip().removeprefix("ref: refs/heads/"))


def changed(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    """Files that git keeps and that are other than when they were last added, the last one changed first. New files aren't in its list."""
    if not (where := _git(at)) or not (data := _bytes(where[0] / "index", where[0], 4 * BIG)):
        return
    found, read, much, real = [], 0, 0, {}
    root, end = where[2].resolve(), time.monotonic() + SECONDS
    with contextlib.suppress(struct.error, ValueError, IndexError):
        for name, conflict, mtime, size, sha in _index(data):
            if time.monotonic() > end:
                break
            path = root / os.fsdecode(name)
            if (folder := path.parent) not in real:
                real[folder] = os.path.realpath(folder) == str(folder)
            try:
                now = path.lstat() if real[folder] else None  # behind a link lies something else
            except OSError:
                now = None
            if not now:
                found.append((0, path, "deleted"))
            elif conflict:
                found.append((now.st_mtime, path, "conflict"))
            elif size and now.st_size & 0xFFFFFFFF != size:
                found.append((now.st_mtime, path, "changed"))
            elif (now.st_mtime_ns != mtime or now.st_size != size) and stat.S_ISREG(now.st_mode) and read < READ and much < READ_BYTES:  # git writes size 0 where it isn't sure
                read, much = read + 1, much + min(now.st_size, BIG)
                text = _bytes(path, root)
                if text is None or sha not in (_blob(text), _blob(text.replace(b"\r\n", b"\n"))):  # git can keep a file with other line ends
                    found.append((now.st_mtime, path, "changed"))
    at = at.resolve()
    yield from ((os.path.relpath(path, at), what) for _, path, what in sorted(found, key=lambda x: (-x[0], x[1])))


def _blob(text: bytes) -> bytes:
    return hashlib.sha1(b"blob %d\0" % len(text) + text, usedforsecurity=False).digest()


def _index(data: bytes) -> list[tuple[bytes, bool, int, int, bytes]]:
    """(name, whether it is in conflict, mtime in ns, size, sha1) of each file in git's index, as gitformat-index(5) has it."""
    sign, version, count = struct.unpack_from(">4sLL", data)
    if sign != b"DIRC" or version not in (2, 3, 4) or count > FILES:
        return []
    at, name, found = 12, b"", []
    for _ in range(count):
        s, ns, mode, size, sha, flags = struct.unpack_from(">8xLL8xL8xL20sH", data, at)
        start = at + 62 + (2 if flags & 0x4000 else 0)
        elsewhere = flags & 0x4000 and data[at + 62] & 0x40  # left out by a sparse checkout
        if version == 4:  # so many bytes less of the name before, then the rest
            less, last = data[start] & 0x7F, start + 4
            while data[start] & 0x80:
                start += 1
                if start > last:
                    raise ValueError("no name is that long")
                less = ((less + 1) << 7) | (data[start] & 0x7F)
            end = data.index(0, start + 1, start + LONG)
            name, at = name[:max(0, len(name) - less)] + data[start + 1:end], end + 1
        else:
            end = data.index(0, start, start + LONG)
            name, at = data[start:end], at + (end - at + 8) // 8 * 8
        if len(name) > LONG:
            raise ValueError("no name is that long")
        if name and stat.S_IFMT(mode) in (stat.S_IFREG, stat.S_IFLNK) and not elsewhere and name[:1] != b"/" and b".." not in name.split(b"/"):
            found.append((name, bool(flags & 0x3000), s * 10**9 + ns, size, sha))
    return [] if data[at:at + 4] == b"link" else found  # most of it is in another file


def scripts(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    for folder in (at, *at.parents):
        if not folder.is_relative_to(top):
            return
        if text := _text(folder / "package.json", folder):
            with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError, RecursionError):
                yield from ((k, v[:200]) for k, v in json.loads(text)["scripts"].items() if isinstance(v, str))
            return


def targets(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    for line in next((t for name in ("GNUmakefile", "makefile", "Makefile") if (t := _text(at / name, at))), "").splitlines():
        names, colon, after = line[:500].partition(":")
        if colon and not line.startswith(("\t", " ", "#", ".")) and "=" not in names and not after.lstrip(":").startswith("="):
            yield from ((n, "") for n in names.split())


def _all(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    yield from branches(at, top)
    yield from _latest("remotes")(at, top)


branches = _latest("heads")
LIVE = {"git.branch": branches, "git.branch.all": _all, "git.branch.remote": _latest("remotes"), "git.tag": _latest("tags"), "git.remote": remotes, "git.stash": stashes,
        "git.worktree": worktrees, "git.changed": changed, "npm.script": scripts, "make.target": targets}
