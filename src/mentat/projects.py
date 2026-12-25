"""A folder that holds several projects, each a git repository of its own, such as etl/ and frontend/ side by side.

mentat was built for one repository as its folder. Started one level up, it read no project's rules, ran no project's
tests, and checked each edit from the wrong place. Here each project gets its own. In a folder that is itself a
repository, or holds none, nothing changes."""
from __future__ import annotations

import re
import shlex
from pathlib import Path

from . import context as context_mod, links
from .workspace import SKIP_DIRS

RULES_EACH = 3000   # characters of a rules file the model gets
RULES_ALL = 6000    # the same over all projects
SHOWN = 6           # with more projects than this (a folder of everything), no project's rules are read


def inside(root: Path) -> list[str]:
    """The names of the repositories directly in root, sorted: every project in a folder of links (links.py). [] when root
    is a repository itself."""
    if linked := links.of(root):
        return list(linked)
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


# ---------- what the model sees up front ----------

def _rules(folder: Path, limit: int) -> list[tuple[str, str]]:
    """(file, text) of a folder's own notes: mentat's rules, then the first of AGENTS.md, CLAUDE.md and README.md."""
    found = []
    mrules = folder / ".mentat" / "rules.md"
    if mrules.is_file():
        found.append((".mentat/rules.md", mrules.read_text(errors="replace")[:limit]))
    for name in ("AGENTS.md", "CLAUDE.md", "README.md"):
        f = folder / name
        if f.is_file():
            found.append((name, f.read_text(errors="replace")[:limit]))
            break
    for extra_dir in (folder / ".kiro" / "steering", folder / ".agent" / "rules"):
        if extra_dir.is_dir():
            rel_base = extra_dir.relative_to(folder).as_posix()
            for kf in sorted(extra_dir.glob("*.md"))[:3]:
                found.append((f"{rel_base}/{kf.name}", kf.read_text(errors="replace")[:min(limit, 1500)]))
    return found


def context(root: Path) -> str:
    """What the model sees about the project up front: its own notes, top files and symbols."""
    parts = [f"\n{name}:\n{text}" for name, text in _rules(root, RULES_EACH)]
    names = inside(root)
    if len(names) > 1:
        shown = f": {', '.join(names[:-1])} and {names[-1]}" if len(names) <= SHOWN else ""
        git = ", each a git repository of its own" if all((root / name / ".git").exists() for name in names) else ""
        parts.append(f"\nThis folder holds {len(names)} projects{git}{shown}.")
    if len(names) <= SHOWN:
        for name in names:
            left = min(RULES_EACH, RULES_ALL // len(names))
            for file, text in _rules(root / name, left):
                if left <= 0:
                    break
                parts.append(f"\n{name}/{file}:\n{text[:left]}")
                left -= len(text)
    top = sorted(p.name + ("/" if p.is_dir() else "") for p in root.iterdir()
                 if p.name in names or p.name not in SKIP_DIRS and not p.name.startswith("."))[:60]
    parts.append("\nTop of the project folder: " + ", ".join(top))
    from .repomap import repo_map   # late: it imports workspace.py, which imports this module
    smap = repo_map(root, projects=names if len(names) <= SHOWN else [])
    if smap:
        parts.append(smap)
    block = context_mod.model_block(root)
    if block:
        parts.append(block)
    return "\n".join(parts)
