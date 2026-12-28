"""What could come next in a command that is being typed in the page's terminal (terminal.py), from the lists in completions.py and
from the project's own files. Those are only read: nothing is run because a word was typed. Whatever a list holds, a row only adds
letters to the word that is there already, and only such that no shell reads as anything else."""
from __future__ import annotations

import contextlib
import itertools
import json
import os
import re
import stat
from collections.abc import Iterator
from pathlib import Path

from . import completions

PLAIN = re.compile(r"[\w./:@%+,-]+", re.ASCII)  # typed as it stands
LINE = re.compile(r"[\w./:@%+,=\- ]*", re.ASCII)  # one with a quote, a variable, a pipe or a second command gets no rows
MOST = 100
BIG = 1 << 20  # bytes of a file
MANY = 5000  # branches

Row = tuple[str, str, str]  # what is typed from here on, how it is shown, what it does


def rows(line: str, at: Path | None = None, top: Path | None = None) -> list[Row]:
    """For the line up to the cursor. `at`: the shell's folder, in `top`, one that the person opened."""
    *words, last = line.lstrip(" ").split(" ") if LINE.fullmatch(line) else [""]
    words = [w for w in words if w]
    if not words or "/" in words[0] or not (tool := completions.tool(words[0])):
        return []
    node, above, used, value, place = _whole(tool), [], set(), None, 0  # above: options that go on counting for the subcommands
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
            above, node = above + [o for o in node.get("o", []) if o.get("p")], _whole(sub)
        else:
            place += 1
            if _nth(node, place - 1).get("c"):
                return []  # a command of its own
    if value:
        found = _values(value, at, top or at)
    elif last.startswith("-") and not only_values:
        found = [(_starts(o, last), ", ".join(o["n"]), o.get("d", ""), " " if (o.get("a") or [{}])[0].get("opt") else o.get("q", " ")) for o in [*node.get("o", []), *above] if o.get("m") or not used & set(o["n"])]
    else:
        found = [(_starts(s, last), _starts(s, last), s.get("d", ""), " ") for s in node.get("s", []) if not place] + _values(_nth(node, place), at, top or at)
    seen: dict[str, Row] = {}
    for name, shown, what, after in found:
        if name.startswith(last) and name != last and PLAIN.fullmatch(name) and name not in seen and after in (" ", "=", ""):
            seen[name] = (name[len(last):] + ("" if name.endswith("/") else after), shown, what)
    return list(seen.values())[:MOST]


def _whole(node: dict) -> dict:
    """With what it takes over from another tool, as `docker compose` from docker-compose. Once: that one may name this one."""
    return {**(completions.tool(node["u"]) or {}), **node} if node.get("u") else node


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

def _text(path: Path, within: Path) -> str:
    """"" for one that is missing, too big, or lies somewhere else."""
    with contextlib.suppress(OSError, RuntimeError):
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:  # what was opened is looked at, not what the name leads to by then
            now = os.fstat(fd)
            if stat.S_ISREG(now.st_mode) and now.st_size <= BIG and Path(f"/proc/self/fd/{fd}").readlink().is_relative_to(within.resolve()):
                with open(fd, errors="replace", closefd=False) as f:
                    return f.read(BIG)
        finally:
            os.close(fd)
    return ""


def _git(at: Path) -> Path | None:
    for folder in (at, *at.parents):
        if (git := folder / ".git").is_dir():
            return git.resolve()
        if git.is_file():  # a worktree
            to = _text(git, folder).removeprefix("gitdir:").strip()
            return (folder / to).resolve() if to and (folder / to).is_dir() else None
    return None


def branches(at: Path, top: Path) -> Iterator[tuple[str, str]]:
    """The last one changed first, the current one last."""
    if not (git := _git(at)):
        return
    common = git.parent.parent if git.parent.name == "worktrees" else git
    now = _text(git / "HEAD", git).strip().removeprefix("ref: refs/heads/")
    found = {name.removeprefix("refs/heads/"): 0.0 for line in _text(common / "packed-refs", common).splitlines()[:MANY]
             if (name := line.partition(" ")[2]).startswith("refs/heads/")}
    folders = [heads] if (heads := common / "refs/heads").resolve() == heads else []
    left = MANY
    while folders and left > 0:
        with contextlib.suppress(OSError), os.scandir(folders.pop()) as entries:
            for e in itertools.islice(entries, left):
                left -= 1
                if e.is_dir(follow_symlinks=False):
                    folders.append(Path(e.path))
                elif not e.name.endswith(".lock"):
                    found[os.path.relpath(e.path, heads)] = e.stat(follow_symlinks=False).st_mtime
    yield from ((n, "current" if n == now else "") for n in sorted(found, key=lambda n: (n == now, -found[n], n)))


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


LIVE = {"git.branch": branches, "git.branch.all": branches, "npm.script": scripts, "make.target": targets}
