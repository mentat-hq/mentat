"""What a run in its own worktree changed, to show it, take chosen files back, or bring them again.

Such a run keeps no states in undostore.py: its undo points are commits. The message that began it knows the commit before
it ("cp") and the one it ended at ("cp_end"), and the difference is the run. A message with no "cp_end" began none, or is
from before mentat kept it. runsteps.py answers the same two questions for
a run in the project's own folder. Going back is a new commit on the task's branch, so nothing is ever lost.
What git ignores is in no commit, so it isn't listed and stays as it is. What the person saved there while the run went on
counts as the run's. What was unsaved there when the run began is in a commit of its own ("before"), and stays."""
from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from . import runsteps, sietch, worktree
from .undostore import Back, Refused, Row
from .worktree import Worktree, git

GONE = "The run's commits are not on its branch any more."
NOT_KEPT = "mentat could not keep the files as they were before this run, so it can't tell your changes from the run's."
_NOTHING = "000000"
_SOME = 500     # paths in one command


@dataclass
class _File:
    name: str                       # in the repository
    was: tuple[str, str] | None     # (mode, blob) before the run
    now: tuple[str, str] | None     # and after it
    at: str = "other"               # as in undostore.Row
    way: list[str] = field(default_factory=list)    # the run's own files that must go so that this one can come


def _raw(at: Path, *args: str, given: str = "") -> bytes:
    """What a git command that only reads prints, to the byte."""
    try:
        r = subprocess.run(sietch.git_words(args, at), cwd=at, input=os.fsencode(given), env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise Refused(f"git can't read the run's commits: {e}") from e
    if r.returncode:
        raise Refused(f"git can't read the run's commits: {r.stderr.decode(errors='replace').strip()[:200]}")
    return r.stdout


def _differ(at: Path, *between: str) -> dict[str, tuple]:
    """{path: (entry in the first, entry in the second)}. With one commit the second is the folder as it is now."""
    words = iter(os.fsdecode(_raw(at, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff", *between, "--")).split("\0"))
    out = {}
    for word in words:
        if word.startswith(":"):
            a, b, x, y, _ = word[1:].split(" ")
            out[next(words)] = ((a, x) if a != _NOTHING else None, (b, y) if b != _NOTHING else None)
    return out


def only_before(wt, entry: dict) -> bool:
    """All that differs since this run began was there before it."""
    try:
        return bool(entry.get("before")) and all(start == end for _, _, start, end, _ in _runs(wt, entry))
    except Refused:
        return False


def _runs(wt, entry: dict, unsaved: bool = False) -> Iterator[tuple[str, Worktree, str, str, set[str] | None]]:
    """(project, its worktree, the files before the run, the files after it, those to look at or None for all) of each worktree the run had.
    unsaved: it left all that is in no commit yet, so that counts too."""
    one = isinstance(wt, Worktree)
    start, end = entry["cp"], entry["cp_end"]
    if not end and not unsaved:
        return      # it needed no worktree
    if wt is None:
        raise Refused(GONE)
    before, after = ({"": start}, {"": end}) if one else (wt.at(start), wt.at(end))
    if unsaved:
        after = {"": worktree.head(wt)} if one else wt.heads()
    if before is None or after is None:
        raise Refused(GONE)
    each, kept = {"": wt} if one else wt.each(), entry.get("before") or {}
    for n, sha in after.items():
        if n not in each:
            raise Refused(f"{n}'s worktree is gone." if n else GONE)
        t, first = each[n], before.get(n) or each[n].base
        if git(t.path, "merge-base", "--is-ancestor", sha, "HEAD")[0] or git(t.path, "cat-file", "-e", f"{first}^{{commit}}")[0]:
            raise Refused(GONE)
        if n in kept and (not kept[n] or git(t.path, "cat-file", "-e", f"{kept[n]}^{{commit}}")[0]):
            raise Refused(NOT_KEPT)
        if unsaved or n in kept or first != sha:
            begun, ended = worktree.tree(t, first), worktree.files_now(t) if unsaved else worktree.tree(t, sha)
            if not ended:
                raise Refused("git could not read what the run left.")
            # What a cut-off run left is in no commit of its own, nor is what was unsaved before it: neither was undone.
            mine = {*_differ(t.path, begun, ended)} if n in kept and entry.get("cp_left") and not unsaved else None
            yield n, t, worktree.tree(t, kept[n]) if n in kept else begun, ended, mine


def _files(t: Worktree, start: str, end: str, mine: set[str] | None, still: bool = False) -> list[_File]:
    """What differs between the two, and where each file stands now. still: all are as at the end, also those that git doesn't know yet."""
    since_start, since_end, out = _differ(t.path, start), {} if still else _differ(t.path, end), []
    for name, (was, now) in _differ(t.path, start, end).items():
        if mine is not None and name not in mine:
            continue
        f = _File(name, was, now)
        if any(x and x[0] == "160000" for x in (was, now)):
            f.at = "big"        # another repository: its files are not in this one's commits
        elif name not in since_end:
            f.at = "now"
        elif name not in since_start:
            f.at = "was"
        out.append(f)
    for here, there in (("now", "was"), ("was", "now")):
        gone = {f.name for f in out if f.at == here and not getattr(f, there)}
        for f in out:
            if f.at == here and getattr(f, there):
                f.way = _in_the_way(t.path, f.name, absent=not getattr(f, here))
                if not gone.issuperset(f.way):
                    f.at = "other"
    return out


def _actual(top: Path, name: str) -> str:
    """The path's casing on disk: on a case-insensitive disk `lexists("Foo.py")` can match `foo.py`."""
    cur, parts = top, []
    for part in Path(name).parts:
        try:
            names = os.listdir(cur)
        except OSError:
            return name
        hit = part if part in names else next((n for n in names if n.casefold() == part.casefold()), part)
        parts.append(hit)
        cur = cur / hit
    return "/".join(parts)


def _in_the_way(top: Path, name: str, absent: bool = False) -> list[str]:
    """What stands where this file would: all in a folder of its name, a file or link in place of one of its folders,
    or (when it shouldn't be there yet) a file or link already in its place."""
    found = [_actual(top, p.as_posix()) for p in Path(name).parents if p.name and ((top / p).is_symlink() or (top / p).is_file())]
    at = top / name
    if at.is_dir() and not at.is_symlink():
        for folder, inner, names in os.walk(top / _actual(top, name)):
            links = [n for n in inner if os.path.islink(os.path.join(folder, n))]
            found += [Path(folder, n).relative_to(top).as_posix() for n in names + links]
    elif absent and os.path.lexists(at):      # git looks only at files it knows, and case-insensitive disks match other case
        found.append(_actual(top, name))
    return found


def _named(wt, project: str, t: Worktree, name: str) -> str:
    """The file as mentat names it: from the project's folder. No two have the same."""
    if isinstance(wt, Worktree):
        return os.path.relpath(name, t.prefix) if t.prefix else name
    inside = next(((n, o) for n, o in wt.trees.items() if o.path == t.path and (not o.prefix or name.startswith(o.prefix + "/"))), None)
    n, o = inside or (project, t)
    return f"{n}/{os.path.relpath(name, o.prefix) if o.prefix else name}"


def _texts(t: Worktree, files: list[_File], room: int) -> dict[str, tuple[int, bytes | None]]:
    """{blob: (its size, what it holds)}. None: the file is too big to show, or there was no room left."""
    blobs = list(dict.fromkeys(e[1] for f in files for e in (f.was, f.now) if e and f.at != "big"))
    if not blobs:
        return {}
    lines = _raw(t.path, "cat-file", "--batch-check=%(objectsize)", given="\n".join(blobs) + "\n").split(b"\n")
    sizes = {b: int(n) for b, n in zip(blobs, lines) if n.isdigit()}
    if len(sizes) < len(blobs):
        raise Refused(GONE)
    want: dict[str, None] = {}
    for f in files:
        both = [e[1] for e in (f.was, f.now) if e]
        if f.at != "big" and all(e[0].startswith("100") for e in (f.was, f.now) if e) and (size := sum(sizes[b] for b in both)) <= min(room, runsteps.TEXT):
            room -= size
            want.update(dict.fromkeys(both))
    got: dict[str, tuple[int, bytes | None]] = {b: (n, None) for b, n in sizes.items()}
    out, at = _raw(t.path, "cat-file", "--batch", given="\n".join(want) + "\n") if want else b"", 0
    for b in want:
        at = out.index(b"\n", at) + 1
        got[b] = (sizes[b], out[at:at + sizes[b]])
        at += sizes[b] + 1
    return got


def seen(wt, entry: dict, unsaved: bool = False) -> dict:
    """What the run that this message began changed, as runsteps.seen says it. Whoever sends it to a page hides what a file
    with keys holds. gap: some of it is in no commit yet, or mentat didn't keep where the run ended. Refused: its commits are gone.
    unsaved: what is in no commit is all the run's, so it is shown too, and stays unsaved."""
    if entry.get("cp") is None or entry.get("cp_end") is None:
        return {"files": [], "gap": True}
    out, room = [], runsteps.ALL_TEXT
    for project, t, start, end, mine in _runs(wt, entry, unsaved):
        files = _files(t, start, end, mine, unsaved)
        texts = _texts(t, files, room)
        for f in files:
            was, now = (texts.get(e[1], (0, None)) if e else (0, None) for e in (f.was, f.now))
            room -= sum(len(x[1] or b"") for x in (was, now))
            out.append(runsteps.shown(Row(_named(wt, project, t, f.name), "edited" if f.was and f.now else "new" if f.now else "deleted",
                                          f.at, was[1], now[1], (was[0], now[0]))))
    return {"files": sorted(out, key=lambda f: f["path"]), "gap": bool(entry.get("cp_left")) and not unsaved or bool(entry.get("plain"))}


def on_branch(wt) -> None:
    """Refuse to commit on a branch the person switched the worktree to."""
    for n, t in ({"": wt} if isinstance(wt, Worktree) else wt.each()).items():
        code, now = git(t.path, "symbolic-ref", "--short", "-q", "HEAD")
        at = f"{n}'s worktree" if n else "the worktree"
        if code == 0 and now != t.branch:
            raise Refused(f"nothing changed: {at} is on branch {now}, not {t.branch}.")
        if code != 0 and not t.detached:
            raise Refused(f"nothing changed: {at} is detached, not on branch {t.branch}.")


def move(wt, entry: dict, only: list[str], forward: bool = False) -> Back:
    """Take back what the run did to the files in `only`, or do it again, as a new undo point. The chat stays as it is.
    Not while a worker runs: what it has done so far would be committed. Refused: nothing changed.
    NotAll: it ended part way, and the same call goes on from there."""
    got = Back()
    if entry.get("cp") is None or entry.get("cp_end") is None or not (runs := list(_runs(wt, entry))):
        return got
    if what := worktree.unfinished(wt):
        raise Refused(worktree.IN_THE_MIDDLE.format(what=what))
    on_branch(wt)
    worktree.checkpoint(wt, "unsaved changes before an undo")
    if worktree.dirty(wt):
        raise Refused(worktree.UNSAVED)
    here, there = ("was", "now") if forward else ("now", "was")
    ready, asked = [], set(only)
    for project, t, start, end, mine in runs:
        go: dict[str, tuple[str, str] | None] = {}
        n = 0
        for f in _files(t, start, end, mine):
            if (name := _named(wt, project, t, f.name)) not in asked:
                continue
            {there: got.done, here: got.done, "big": got.unsaved, "other": got.kept}[f.at].append(name)
            if f.at == here:
                n += 1
                go |= {f.name: getattr(f, there), **dict.fromkeys(f.way)}
        if go:
            ready.append((project, t, _tree(t, go), f"{'redid' if forward else 'undid'} {n} file{'s' * (n != 1)} of a run"))
    made = {}
    try:
        for project, t, tree, label in ready:   # all are put together by now, so that little can fail here
            _write(t, tree)
            if not worktree.dirty(t):
                continue
            if not (cp := worktree.checkpoint(t, label)):
                raise runsteps.NotAll("git could not save the files in a commit")
            made[project] = cp
    finally:
        if made and not isinstance(wt, Worktree):
            wt._point(made)
    for what in (got.done, got.kept, got.unsaved):
        what.sort()
    return got


def _tree(t: Worktree, files: dict[str, tuple[str, str] | None]) -> str:
    """The files of the last commit with these so, as a tree. Nothing changes in the folder or in git's own index."""
    gone = [n for n, e in files.items() if not e]
    come = [f"{e[0]},{e[1]},{n}" for n, e in files.items() if e]
    steps = [("read-tree", "HEAD")]
    steps += [("update-index", "--force-remove", "--", *gone[i:i + _SOME]) for i in range(0, len(gone), _SOME)]
    steps += [("update-index", "--add", *(w for c in come[i:i + _SOME] for w in ("--cacheinfo", c))) for i in range(0, len(come), _SOME)]
    said = ""
    with tempfile.TemporaryDirectory(prefix="mentat-index-") as at:
        for step in (*steps, ("write-tree",)):
            code, said = git(t.path, *step, index=Path(at) / "index")
            if code:
                raise Refused(f"nothing changed: git could not prepare the files: {said[:200]}")
    return said


def _write(t: Worktree, tree: str) -> None:
    """Bring the folder from the last commit to this tree. git stops before the first file when someone saved one of them just now."""
    git(t.path, "update-index", "-q", "--refresh")      # else a file that was only touched counts as changed
    code, why = git(t.path, *worktree._NO_RECURSE, "read-tree", "-m", "-u", "HEAD", tree)
    if code:
        raise runsteps.NotAll(f"git could not write the files: {why[:200]}")
