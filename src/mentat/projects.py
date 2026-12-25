"""A folder that holds several projects, each a git repository of its own, such as etl/ and frontend/ side by side.

mentat was built for one repository as its folder. Started one level up, it ran no project's tests and checked each edit
from the wrong place. Here each project gets its own. In a folder that is itself a repository, or holds none, nothing
changes."""
from __future__ import annotations

import re
import shlex
from pathlib import Path

from .workspace import SKIP_DIRS


def inside(root: Path) -> list[str]:
    """The names of the repositories directly in root, sorted. [] when root is a repository itself."""
    if (root / ".git").exists():
        return []
    try:
        return sorted(p.name for p in root.iterdir()
                      if not p.name.startswith((".", "-")) and p.name not in SKIP_DIRS   # `cd -P` is an option
                      and not p.is_symlink() and (p / ".git").exists())   # a link may lead outside root
    except OSError:
        return []


def of(root: Path, path: Path) -> Path:
    """The folder a file's own project is in: root, or the repository directly in it that holds the file."""
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return root
    return root / parts[0] if len(parts) > 1 and parts[0] in inside(root) else root


def split(root: Path, changed: list[str]) -> dict[str, list[str]]:
    """{project: its changed files, relative to it}, "" for files in none of them."""
    names, out = set(inside(root)), {}
    for rel in changed:
        name, _, rest = rel.partition("/")
        if not rest or name not in names:
            name, rest = "", rel
        out.setdefault(name, []).append(rest)
    return out


def label_in(name: str, label: str) -> str:
    return f"{label} in {name}"


def label_of(label: str) -> tuple[str, str]:
    """label_in backwards: "pytest in etl" -> ("etl", "pytest"), "pytest" -> ("", "pytest")."""
    kind, _, name = label.partition(" in ")
    return name, kind


def command_in(name: str, command: str) -> str:
    return f"cd {shlex.quote(name)} && {command}"


def command_of(command: str) -> tuple[str, str]:
    """command_in backwards: (project, command), ("", command) for one that runs in root."""
    m = re.match(r"cd ('[^']+'|[\w.][\w.@%+=:,-]*) && ", command, re.A)   # as shlex.quote writes it
    return (m.group(1).strip("'"), command[m.end():]) if m else ("", command)
