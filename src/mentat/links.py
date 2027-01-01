"""One folder for several projects that lie anywhere: a folder that holds only a link to each.

With `etl` and `frontend` open together, mentat's folder is ~/.local/share/mentat/workspaces/<key>/ with etl -> /home/me/etl
and frontend -> /work/frontend. File tools name files through the links (etl/main.py), so what mentat knows about paths in its
folder holds. What the system enforces (the write sandbox, git) goes by the real folders."""
from __future__ import annotations

import errno
import hashlib
import os
from collections import Counter
from pathlib import Path


def real(p: Path) -> Path:
    """p.resolve(), and RuntimeError for links in a circle. Since Python 3.13 resolve() itself returns a path for them, which
    a check would take for a place."""
    out = p.resolve()
    try:
        out.stat()
    except OSError as e:
        if e.errno == errno.ELOOP:
            raise RuntimeError(f"links in a circle: {p}") from None
    return out


def home() -> Path:
    return (Path.home() / ".local" / "share" / "mentat" / "workspaces").resolve()


# {folder of links: its projects}, read once: a link that turns up while mentat runs is not one the person opened.
_seen: dict[Path, dict[str, Path]] = {}


def folder(dirs: list[Path]) -> Path:
    """The folder for these projects: always the same one for the same set, whatever their order. With one left, after
    leaving out folders inside another, that folder itself. ValueError for one that holds mentat's own folders or is one."""
    real = sorted({d.expanduser().resolve() for d in dirs})
    if own := next((d for d in real if d == home() or home() in d.parents), None):
        raise ValueError(f"{own} is mentat's own folder. Open the projects themselves")
    real = [d for d in real if not any(other in d.parents for other in real)]
    if len(real) == 1:
        return real[0]
    if outer := next((d for d in real if d in home().parents), None):
        raise ValueError(f"{outer} holds mentat's own files, so it can't be opened together with other folders")
    root = home() / hashlib.sha256("\n".join(map(str, real)).encode()).hexdigest()[:16]
    sweep(root)
    return fill(root, dict(sorted(zip(_names(real), real))))


def fill(root: Path, want: dict[str, Path]) -> Path:
    """Make root the folder with these links and no others."""
    root.mkdir(parents=True, exist_ok=True)
    for p in root.iterdir():
        if p.is_symlink() and want.get(p.name) != _target(p):
            p.unlink(missing_ok=True)
    for name, target in want.items():
        try:
            (root / name).symlink_to(target, target_is_directory=True)
        except FileExistsError:   # from last time, or another mentat makes the same folder right now
            pass
    _seen[root] = want
    return root


def clear(root: Path) -> None:
    """Take a folder of links away, never what they lead to."""
    _seen.pop(root, None)
    for p in root.iterdir() if root.is_dir() else []:
        if p.is_symlink():
            p.unlink(missing_ok=True)
    try:
        root.rmdir()
    except OSError:   # gone already, or it holds something that isn't mentat's
        pass


def sweep(root: Path) -> None:
    """Clear the chats' folders (worktrees.py) beside root whose worktrees are all gone."""
    for d in list(root.parent.glob(f"{root.name}-*")):
        try:
            to = [_target(p) for p in d.iterdir() if p.is_symlink()]
        except OSError:   # a file, or another mentat clears it right now
            continue
        trees = [t for t in to if "/.mentat/worktrees/" in t.as_posix()]
        if trees and not any(t.is_dir() for t in trees):
            clear(d)


def _target(link: Path) -> Path:
    return Path(os.readlink(link).removeprefix("\\\\?\\"))   # as Windows writes it


def _names(real: list[Path]) -> list[str]:
    """Each folder's name, with its parent's in front where two are the same: a-app and b-app."""
    same = Counter(d.name.casefold() for d in real)   # App and app are one name on macOS and Windows
    names: list[str] = []
    for d in real:
        name = (f"{d.parent.name}-{d.name}" if same[d.name.casefold()] > 1 else d.name).lstrip(".-") or "folder"   # `cd -x` is an option
        n, first = 2, name
        while name.casefold() in (x.casefold() for x in names):
            name, n = f"{first}-{n}", n + 1
        names.append(name)
    return names


def of(root: Path) -> dict[str, Path]:
    """{name: real folder} of the projects linked in root, {} for any other folder."""
    if root in _seen:
        return _seen[root]
    if "workspaces" not in root.parts or home() not in root.parents or not root.is_dir():
        return {}
    _seen[root] = {p.name: _target(p) for p in sorted(root.iterdir()) if p.is_symlink()}
    return _seen[root]


def workspace(root: Path) -> Path:
    """The workspace's folder of links for a chat's own (`<key>-...`, worktrees.py). Any other folder as it is."""
    return root.with_name(root.name.partition("-")[0]) if root.parent == home() else root


def projects(root: Path) -> list[Path]:
    """The real folders mentat works in from root: the linked ones, or root itself."""
    return list(of(root).values()) or [root]


def back(root: Path, p: Path) -> Path:
    """A real path in a linked project as mentat names it, through the link. Any other path as it is."""
    for name, real in of(root).items():
        if p == real or real in p.parents:
            return root / name / p.relative_to(real)
    return p
