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
    path: Path                                                  # the chat's own
    target: str = ""                                            # the branch the person named, "" for a new one
    trees: dict[str, Worktree] = field(default_factory=dict)    # {project: its worktree}; two in one repository share one
    points: list[dict] = field(default_factory=list)            # the undo points, each with "heads" {project: commit}
    plain: list[str] = field(default_factory=list)              # projects that can't have one: edited in the person's folder
    own: list[str] = field(default_factory=list)                # projects whose branch was made here, not named by the person

    @classmethod
    def start(cls, home: Path, target: str = "") -> "Trees":
        return cls(home, home.parent / f"{home.name}-{uuid.uuid4().hex[:8]}", target)

    @property
    def root(self) -> Path:
        return self.path

    def to_dict(self) -> dict:
        return {"path": str(self.path), "branch": self.branch, "target": self.target, "trees": {n: t.to_dict() for n, t in self.trees.items()}, "points": self.points,
                "plain": self.plain, "own": self.own}

    def ensure(self, name: str, hint: str) -> tuple[bool, str]:
        """A worktree for this project, on the target branch where its repository has that one. (False, why) leaves the project as it is."""
        if name in self.trees:
            return True, ""
        real = links.of(self.home)[name]
        branch = _named(self.target)
        hint = next((t.path.name for t in self.trees.values()), hint)   # the projects' branches share a name where it is free
        wt, why = worktree.create(real, hint, branch or None)
        for _ in range(2):   # another mentat may take the same free name just then
            if wt is None and (branch and "not found" in why or worktree.ADD_FAILED in why):
                branch = branch if "not found" not in why else ""
                wt, why = worktree.create(real, hint, branch or None)
        if wt is None:
            return False, why
        if not branch:
            self.own.append(name)
        for other, folder in links.of(self.home).items():
            if other != name and (other in self.trees or worktree.toplevel(folder) != wt.home):
                continue
            t = replace(wt, prefix=folder.relative_to(wt.home).as_posix() if folder != wt.home else "")
            if other == name:
                t.root.mkdir(parents=True, exist_ok=True)   # git leaves a folder without tracked files out
            if t.root.is_dir():
                self.trees[other] = t
        self._link()
        return True, ""

    def _link(self) -> None:
        links.fill(self.root, {n: self.trees[n].root if n in self.trees else real for n, real in links.of(self.home).items()})

    @property
    def branch(self) -> str:
        """Their branches, to show."""
        return ", ".join(dict.fromkeys(t.branch for t in self.trees.values()))

    def each(self) -> dict[str, Worktree]:
        """The worktrees, each once, by a project in it."""
        return {n: t for n, t in self.trees.items() if n == next(m for m, o in self.trees.items() if o.path == t.path)}

    def heads(self) -> dict[str, str]:
        """Where each one stands, without one that is gone."""
        got = {n: worktree.git(t.path, "rev-parse", "HEAD") for n, t in self.each().items()}
        return {n: sha for n, (code, sha) in got.items() if code == 0}

    def made_for(self, branch: str) -> bool:
        """Does work on this branch, named by the person or the conductor, go on here?"""
        return _named(branch) == _named(self.target) or branch in (t.branch for t in self.trees.values())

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
        self.points.append({**cp, "heads": {**(self.points[-1]["heads"] if self.points else {}), **self.heads()}})
        return {**cp, "files": [self.named(n, f) for n, c in made.items() for f in c["files"]][:20]}

    def mark(self) -> str | None:
        """The undo point that is where all projects stand now, made when the model committed since the last one. "": the start.
        None when a worktree is gone: adopt() finds it again."""
        last, heads = self.points[-1]["heads"] if self.points else {}, self.heads()
        if len(heads) < len(self.each()):
            return None
        for n, sha in heads.items():
            if sha != last.get(n, self.trees[n].base):
                self._point({n: {"sha": sha, "label": "", "files": []}})
                break
        return self.points[-1]["sha"] if self.points else ""

    def named(self, name: str, file: str) -> str:
        """A file of a repository as mentat names it: through the project it is in."""
        for n, t in self.trees.items():
            if t.path == self.trees[name].path and (not t.prefix or file.startswith(t.prefix + "/")):
                return f"{n}/{file[len(t.prefix) + 1:] if t.prefix else file}"
        return file

    def at(self, sha: str) -> dict[str, str] | None:
        """Where each project stood at an undo point, {} at the start (""). None: there is no such point."""
        return {} if not sha else next((p["heads"] for p in reversed(self.points) if p["sha"].startswith(sha)), None)

    def lost(self, heads: dict[str, str]) -> str:
        """A project in `heads` (at()) that is gone, or "". One whose last undo point is that very one has nothing to put back."""
        def last(name: str) -> str | None:
            return next((p["heads"][name] for p in reversed(self.points) if name in p["heads"]), None)
        here = self.each()
        return next((n for n, sha in heads.items() if n not in here and sha != last(n)), "")

    def before(self) -> str | None:
        """worktree.before, over all projects."""
        now = self.mark()
        if now is None or self.dirty():
            return now
        each = self.each()
        return worktree.step_back([("", "-"), *((p["sha"], p.get("back", "-")) for p in self.points)],
                                  lambda sha: [worktree.tree(t, (self.at(sha) or {}).get(n) or t.base) for n, t in each.items()])

    def restore(self, sha: str) -> tuple[bool, str]:
        """Put every project back to an undo point, or to the start (""), as a new undo point. First all are looked at, so that
        none moves when one can't. A project whose worktree is newer than the point goes to its own start."""
        heads = self.at(sha)
        if heads is None:
            return False, "that checkpoint is not one of this chat"
        if what := worktree.unfinished(self):
            return False, worktree.IN_THE_MIDDLE.format(what=what)
        each = {n: (t, heads.get(n) or t.base) for n, t in self.each().items()}
        if n := self.lost(heads):
            return False, f"{n}'s worktree is gone"
        for n, (t, to) in each.items():
            if to not in {t.base, *(c["sha"] for c in worktree.list_checkpoints(t))} or worktree.git(t.path, "rev-parse", "HEAD")[0]:
                return False, f"that checkpoint is not on {n}'s branch any more"
        kept = worktree.kept_as(self.checkpoint("unsaved changes before an undo"))
        if self.dirty():
            return False, worktree.UNSAVED
        made, failed, said = {}, "", ""
        for n, (t, to) in each.items():
            before = len(t.checkpoints)
            ok, msg = worktree.restore(t, to)
            if len(t.checkpoints) > before:
                made[n], said = t.checkpoints[-1], said or msg
            if not ok:
                failed = f"{n}: {msg}" + (f" ({', '.join(made)} went back)" if made else "")
                break
        if made:
            self._point(made)
            self.points[-1]["back"] = sha if not failed else "-"
        gone = next((n for n in (self.points[-1]["heads"] if self.points else {}) if n not in each), "") if not heads else ""
        return not failed, failed or (said + kept if said else "already there") + (f"; {gone} stays as it is, its worktree is gone" if gone else "")

    def line(self) -> str:
        """Where the changes are, for the report."""
        return "; ".join(f"{n} on branch {t.branch}" + (f" (detached: push with `git push origin HEAD:{t.branch}`)" if t.detached else "")
                         for n, t in self.trees.items()) + (f"; {', '.join(self.plain)} without one, in the folder itself" if self.plain else "")

    def remove(self, delete_branch: bool = False) -> tuple[bool, str]:
        for t in self.each().values():
            worktree.remove(t, delete_branch=delete_branch and any(self.trees[n].path == t.path for n in self.own if n in self.trees))
        links.clear(self.root)
        return True, ""


def _named(branch: str) -> str:
    """The branch the work goes to, "" for a new one: nobody works on main."""
    return "" if branch in ("main", "master") else branch


def adopt(info: dict) -> Trees | None:
    """The Trees of to_dict(), None when no worktree is left. One that was deleted is made again on its branch, or at its last
    undo point when it had none: the work is still there. "head" (worktree.head) is where the chat left them: one that isn't on
    it any more is somebody else's now."""
    try:
        path = Path(info["path"])
        home, heads = links.workspace(path), info.get("head") or {}
        got = Trees(home, path, str(info.get("target") or ""), points=list(info.get("points") or []), own=list(info.get("own") or []),
                    plain=list(info.get("plain") or []))
        if path == home:
            return None
        for name, t in info["trees"].items():
            if name not in links.of(home):
                continue
            kept = worktree.Worktree(Path(t["path"]), t["branch"], t["base"], Path(t["home"]), str(t.get("prefix") or ""))
            if not worktree.placed(kept) or worktree.toplevel(links.of(home)[name]) != kept.home:
                continue   # not where mentat put it, or another project's
            wt = worktree.adopt(t)
            if wt is None and links.of(home)[name].is_dir():
                last = next((p["heads"][name] for p in reversed(got.points) if name in p["heads"]), t["base"])
                if last.startswith("-"):
                    continue
                started = worktree.git(Path(t["home"]), "rev-parse", "--verify", "--quiet", f"worktrees/{Path(t['path']).name}/{worktree.STARTED}")[1]
                worktree.git(Path(t["home"]), "worktree", "remove", "--force", t["path"])   # only git's note of it is left
                worktree.git(Path(t["home"]), "worktree", "add", "-q", *(["--detach", t["path"], last] if t.get("detached") else
                                                                         [t["path"], t["branch"]]), timeout=120)
                wt = worktree.adopt(t)
                if wt is not None and started:
                    worktree.git(wt.path, "update-ref", worktree.STARTED, started)
            if wt is not None and (name not in heads or (
                    wt.detached or worktree.git(wt.path, "symbolic-ref", "--short", "-q", "HEAD")[1] == wt.branch)
                    and worktree.git(wt.path, "merge-base", "--is-ancestor", heads[name], "HEAD")[0] == 0):
                got.trees[name] = wt
    except (KeyError, TypeError, AttributeError, ValueError, OSError, RuntimeError):
        return None
    if not got.trees:
        return None
    got._link()
    return got
