"""One folder for several projects that lie anywhere: a folder that holds only a link to each.

With `etl` and `frontend` open together, mentat's folder is ~/.local/share/mentat/workspaces/<key>/ with etl -> /home/me/etl
and frontend -> /work/frontend. File tools name files through the links (etl/main.py), so what mentat knows about paths in its
folder holds. What the system enforces (the write sandbox, git) goes by the real folders."""
from __future__ import annotations

import hashlib
import os
from collections import Counter
from pathlib import Path


def home() -> Path:
    return (Path.home() / ".local" / "share" / "mentat" / "workspaces").resolve()


def folder(dirs: list[Path]) -> Path:
    """The folder for these projects: always the same one for the same set, whatever their order. With one left, after
    leaving out folders inside another, that folder itself."""
    real = sorted({d.expanduser().resolve() for d in dirs})
    real = [d for d in real if not any(other in d.parents for other in real)]
    if len(real) == 1:
        return real[0]
    root = home() / hashlib.sha256("\n".join(map(str, real)).encode()).hexdigest()[:16]
    root.mkdir(parents=True, exist_ok=True)
    want = dict(zip(_names(real), real))
    for p in root.iterdir():
        if p.is_symlink() and want.get(p.name) != Path(os.readlink(p)):
            p.unlink()
    for name, target in want.items():
        if not (root / name).is_symlink():
            (root / name).symlink_to(target, target_is_directory=True)
    return root


def _names(real: list[Path]) -> list[str]:
    """Each folder's name, with its parent's in front where two are the same: a-app and b-app."""
    same = Counter(d.name for d in real)
    names: list[str] = []
    for d in real:
        name = (f"{d.parent.name}-{d.name}" if same[d.name] > 1 else d.name).lstrip(".-") or "folder"   # `cd -x` is an option
        n, first = 2, name
        while name in names:
            name, n = f"{first}-{n}", n + 1
        names.append(name)
    return names


def of(root: Path) -> dict[str, Path]:
    """{name: real folder} of the projects linked in root, {} for any other folder."""
    if home() not in root.parents:
        return {}
    return {p.name: p.resolve() for p in sorted(root.iterdir()) if p.is_symlink() and p.is_dir()} if root.is_dir() else {}


def back(root: Path, p: Path) -> Path:
    """A real path in a linked project as mentat names it, through the link. Any other path as it is."""
    for name, real in of(root).items():
        if p == real or real in p.parents:
            return root / name / p.relative_to(real)
    return p
