"""One chat's worktrees when mentat works in several projects at once (links.py).

Each project gets its worktree where it would alone, `<repo>/.mentat/worktrees/<slug>`, at the first change in it. The chat has a
folder of links of its own, in which a project's name leads to its worktree once there is one, so `etl/run.py` stays the same path
before and after. An undo point is one of all the projects: a commit in each that changed, and where every other one stood."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import links, worktree
from .worktree import Worktree


@dataclass
class Trees:
    home: Path                                                  # the workspace's folder of links, to the person's checkouts
    root: Path                                                  # the chat's own
    trees: dict[str, Worktree] = field(default_factory=dict)    # {project: its worktree}; two in one repository share one
    points: list[dict] = field(default_factory=list)            # the undo points, each with "heads" {project: commit}

    @classmethod
    def start(cls, home: Path) -> "Trees":
        return cls(home, home.parent / f"{home.name}-{uuid.uuid4().hex[:8]}")

    def to_dict(self) -> dict:
        return {"home": str(self.home), "root": str(self.root), "trees": {n: t.to_dict() for n, t in self.trees.items()},
                "points": self.points}

    def ensure(self, name: str, hint: str, branch: str = "") -> tuple[bool, str]:
        """A worktree for this project, on `branch` where its repository has that one. (False, why) leaves the project as it is."""
        if name in self.trees:
            return True, ""
        real = links.of(self.home)[name]
        wt, why = worktree.create(real, hint, branch or None)
        if wt is None and branch and "not found" in why:
            wt, why = worktree.create(real, hint)
        if wt is None:
            return False, why
        for other, folder in links.of(self.home).items():
            if other == name or worktree.toplevel(folder) == wt.home:
                self.trees[other] = replace(wt, prefix=folder.relative_to(wt.home).as_posix() if folder != wt.home else "")
                self.trees[other].root.mkdir(parents=True, exist_ok=True)   # git leaves a folder without tracked files out
        self._link()
        return True, ""

    def _link(self) -> None:
        links.fill(self.root, {n: self.trees[n].root if n in self.trees else real for n, real in links.of(self.home).items()})

    def each(self) -> dict[str, Worktree]:
        """The worktrees, each once, by a project in it."""
        return {n: t for n, t in self.trees.items() if n == next(m for m, o in self.trees.items() if o.path == t.path)}

    def heads(self) -> dict[str, str]:
        return {n: worktree.git(t.path, "rev-parse", "HEAD")[1] for n, t in self.each().items()}

    def dirty(self) -> bool:
        return any(worktree.dirty(t) for t in self.each().values())

    def unused(self) -> bool:
        return all(worktree.unused(t) for t in self.each().values())

    def unpushed(self) -> int:
        return sum(worktree.unpushed(t) for t in self.each().values())

    def checkpoint(self, label: str, trailer: str = "") -> dict | None:
        """Commit what changed in every project as one undo point. None when nothing did."""
        made = {n: cp for n, t in self.each().items() if (cp := worktree.checkpoint(t, label, trailer))}
        return self._point(made) if made else None

    def _point(self, made: dict[str, dict]) -> dict:
        first = next(iter(made.values()))
        cp = {"sha": first["sha"], "label": first["label"], "n": len(self.points) + 1}
        self.points.append({**cp, "heads": self.heads()})
        return {**cp, "files": [self._named(n, f) for n, c in made.items() for f in c["files"]][:20]}

    def _named(self, name: str, file: str) -> str:
        """A file of a repository as mentat names it: through the project it is in."""
        for n, t in self.trees.items():
            if t.path == self.trees[name].path and (not t.prefix or file.startswith(t.prefix + "/")):
                return f"{n}/{file[len(t.prefix) + 1:] if t.prefix else file}"
        return file

    def restore(self, to: "str | dict[str, str]") -> tuple[bool, str]:
        """Put every project back to an undo point (its sha), to the commits in a dict, or to the start (""). First all are
        looked at, so that none moves when one can't. A project whose worktree is newer than the point goes to its start."""
        heads = to if isinstance(to, dict) else {} if not to else next((p["heads"] for p in self.points if p["sha"] == to), None)
        if heads is None:
            return False, "that checkpoint is not one of this chat"
        each = {n: (t, heads.get(n) or t.base) for n, t in self.each().items()}
        for n, (t, sha) in each.items():
            if sha != t.base and sha not in {c["sha"] for c in worktree.list_checkpoints(t)}:
                return False, f"that checkpoint is not on {n}'s branch any more"
        made, said = {}, ""
        for n, (t, sha) in each.items():
            before = len(t.checkpoints)
            ok, msg = worktree.restore(t, sha)
            if not ok:
                return False, f"{n}: {msg}" + (f" ({', '.join(made)} went back)" if made else "")
            if len(t.checkpoints) > before and not msg.startswith("already"):
                made[n], said = t.checkpoints[-1], said or msg
        if made:
            self._point(made)
        return True, said or "already there"

    def remove(self, delete_branch: bool = False) -> None:
        for t in self.each().values():
            worktree.remove(t, delete_branch=delete_branch and t.branch.startswith("mentat/"))
        links.clear(self.root)


def adopt(info: dict, home: Path) -> Trees | None:
    """The Trees of to_dict() for the workspace in `home`, None when no worktree is left. One that was deleted is made again on
    its branch, which still has the work."""
    try:
        got = Trees(home, Path(info["root"]), points=list(info.get("points") or []))
        saved = {n: t for n, t in info["trees"].items() if n in links.of(home)}
        for name, t in saved.items():
            wt = worktree.adopt(t)
            if wt is None and not t.get("detached") and links.of(home)[name].is_dir():
                worktree.git(Path(t["home"]), "worktree", "prune")
                worktree.git(Path(t["home"]), "worktree", "add", "-q", t["path"], t["branch"], timeout=120)
                wt = worktree.adopt(t)
            if wt is not None:
                got.trees[name] = wt
    except (KeyError, TypeError, AttributeError):
        return None
    if not got.trees or links.home() not in got.root.parents:
        return None
    got._link()
    return got
