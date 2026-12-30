"""Per-worker git worktrees and automatic checkpoints.

A worker that changes files works in its own worktree under `<repo>/.mentat/worktrees/<slug>`, on its own
branch `mentat/<slug>`, so it never switches branches or leaves half-done edits in the person's checkout.
The harness commits a checkpoint after each finished step, besides any commit the worker makes itself, so any
step can be undone with one click: `restore` puts the files back as they were at a checkpoint and records that as
a new commit, so the undo itself can be undone too. Nothing here pushes or touches any branch but the worktree's own.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import links, sietch

DIR = ".mentat/worktrees"
CHECKPOINT_PREFIX = "mentat checkpoint: "
ADD_FAILED = "git worktree add failed"
_EXCLUDE_LINE = "/.mentat/worktrees/"


# A submodule stays an empty folder here: filling it leaves a `.git` that points nowhere, and git then fails in this folder.
_NO_RECURSE = ("-c", "submodule.recurse=false")


def git(cwd: Path, *args: str, timeout: int = 30, index: Path | None = None) -> tuple[int, str]:
    """`index`: a file, alone in its folder, that git takes for its own index."""
    env = {**os.environ, "GIT_INDEX_FILE": str(index)} if index else None
    try:
        r = subprocess.run(sietch.git_words(args, cwd, index and index.parent), cwd=cwd, env=env, capture_output=True, text=True, errors="surrogateescape", timeout=timeout)   # a file's name can be any bytes
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def slug(text: str, words: int = 5) -> str:
    text = re.sub(r"^\s*original request:\s*", "", str(text or ""), flags=re.I)
    w = re.findall(r"[a-z0-9]+", text.lower())[:words] or ["task"]
    return "-".join(w)[:40].strip("-") or "task"


@dataclass
class Worktree:
    path: Path          # the worktree's top folder
    branch: str         # mentat/<slug>, or the target branch name (detached when checked out elsewhere)
    base: str           # the commit it started from (checkpoints are the commits after it)
    home: Path          # the person's checkout (its top folder)
    prefix: str = ""    # the project folder inside the repo, '' when the project is the repo's top folder
    detached: bool = False  # True when `branch` is checked out elsewhere; push with HEAD:<branch>
    asked: str = ""         # the branch the task named, when there was none of that name and this is a new one
    checkpoints: list[dict] = field(default_factory=list)
    person: set[str] = field(default_factory=set)  # files that the person saved here in mentat's page, since mentat started

    @property
    def root(self) -> Path:
        """The project folder inside the worktree (what the worker uses as its root)."""
        return (self.path / self.prefix).resolve() if self.prefix else self.path.resolve()

    def to_dict(self) -> dict:
        d = {"path": str(self.path), "branch": self.branch, "base": self.base, "home": str(self.home),
             "prefix": self.prefix}
        if self.detached:
            d["detached"] = True
        if self.asked:
            d["asked"] = self.asked
        return d


def person_saved(wt: Worktree, path: str) -> None:
    """The person changed this file: going back past it asks first (rewind.py)."""
    for t in [wt] if isinstance(wt, Worktree) else wt.each().values():
        if (top := t.path.resolve()) in Path(path).parents:
            t.person.add(Path(path).relative_to(top).as_posix())


def tell_saved(agent, orchestrator, path: str) -> None:
    """The person changed this file on the page: everyone who may write it next hears of it."""
    for at in {id(a): a for a in (agent, orchestrator and orchestrator.active_worker) if a}.values():
        at.ws.person_saved(path)
    if orchestrator is not None and orchestrator.worktree is not None:
        person_saved(orchestrator.worktree, path)


def toplevel(root: Path) -> Path | None:
    code, out = git(root, "rev-parse", "--show-toplevel")
    return Path(out).resolve() if code == 0 and out else None


def inside_worktree_dir(p: Path) -> bool:
    return f"/{DIR}/" in p.resolve().as_posix() + "/"


def project_of(root: Path) -> Path:
    """The person's project folder for a folder inside a mentat worktree; any other folder is its own project."""
    root = Path(root).resolve()
    for p in (root, *root.parents):
        if p.parent.as_posix().endswith(f"/{DIR}"):
            return p.parents[2] / root.relative_to(p)
    return links.workspace(root)


# A chat that works in several projects has a worktrees.Trees: it answers the same questions for all of them.
def head(wt: Worktree) -> "str | dict[str, str]":
    """Where it stands now: a commit, one per project in a Trees."""
    return git(wt.path, "rev-parse", "HEAD")[1] if isinstance(wt, Worktree) else wt.heads()


def heads(wt: Worktree) -> dict[Path, tuple[str, str]]:
    """Each of its worktrees, by folder: its repository's name and the commit it stands at."""
    return {t.path: (t.home.name, git(t.path, "rev-parse", "HEAD")[1]) for t in ([wt] if isinstance(wt, Worktree) else wt.each().values())}


def parts(wt: "Worktree | None", root: Path) -> list[tuple[str, Path, str]]:
    """[(project, its folder, the commit it started from)]. "" is mentat's folder itself, `root` when there is no worktree."""
    if wt is None or isinstance(wt, Worktree):
        return [("", wt.root, wt.base) if wt else ("", root, "")]
    return [(name, t.root, t.base) for name, t in wt.trees.items()]


def made_for(wt: Worktree, branch: str) -> bool:
    """Does work on this branch, named by the person or the conductor, go on here?"""
    return branch in (wt.branch, wt.asked) if isinstance(wt, Worktree) else wt.made_for(branch)


def drop_unused(wt: Worktree) -> None:
    """Take a worktree away that holds no work, with the branch mentat made for it."""
    if unused(wt):
        remove(wt, delete_branch=not isinstance(wt, Worktree) or not wt.detached and wt.branch.startswith("mentat/"))


def _exclude(top: Path) -> None:
    """Keep the worktrees folder out of `git status` in the person's checkout, without changing a tracked file."""
    code, common = git(top, "rev-parse", "--git-common-dir")
    if code != 0:
        return
    info = (top / common).resolve() / "info"
    try:
        info.mkdir(parents=True, exist_ok=True)
        ex = info / "exclude"
        have = ex.read_text() if ex.exists() else ""
        if _EXCLUDE_LINE not in have.splitlines():
            ex.write_text(have + ("" if not have or have.endswith("\n") else "\n") + _EXCLUDE_LINE + "\n")
    except OSError:
        pass


def _checked_out_branches(top: Path) -> set[str]:
    """Local branches currently checked out in any git worktree."""
    code, out = git(top, "worktree", "list", "--porcelain")
    if code != 0:
        return set()
    return {ln[len("branch refs/heads/"):].strip()
            for ln in out.splitlines() if ln.startswith("branch refs/heads/")}


def _add(top: Path, *how: str) -> tuple[int, str]:
    return git(top, "worktree", "add", "-q", *how, timeout=120)


def _branch(top: Path, name: str) -> tuple[str, str]:
    """(full name, "") of this branch: the local one, else origin's, else that of the only remote that has it. ("", why)."""
    for ref in (f"refs/heads/{name}", f"refs/remotes/origin/{name}"):
        if git(top, "rev-parse", "--verify", "--quiet", ref)[0] == 0:
            return ref, ""
    found = git(top, "for-each-ref", "--format=%(refname)", f"refs/remotes/*/{name}")[1].split()
    if len(found) > 1:
        return "", f"branch '{name}' is on several remotes, none of them origin"
    return (found[0], "") if found else ("", f"branch '{name}' not found")


def _submodules(at: Path) -> dict[str, str]:
    """{folder: commit} of the submodules in the index there."""
    lines = git(at, "ls-files", "-s", "-z")[1].split("\0")
    return {name: head.split()[1] for head, _, name in (ln.partition("\t") for ln in lines) if head.startswith("160000 ")}


def _moved_submodules(top: Path) -> dict[str, str]:
    """The submodules that stand at another commit than HEAD names, or are new. `git stash create` leaves them out."""
    now = _submodules(top)
    for name in now:
        code, out = git(top / name, "rev-parse", "--show-toplevel", "HEAD") if (top / name / ".git").exists() else (1, "")
        if code == 0 and Path(out.splitlines()[0]).resolve() == (top / name).resolve():   # else git answered for the project around it
            now[name] = out.splitlines()[-1]
    if not now:
        return {}
    had = {name: head.split()[2] for head, _, name in (ln.partition("\t") for ln in git(top, "ls-tree", "-z", "HEAD", "--", *now)[1].split("\0")) if name}
    return {name: sha for name, sha in now.items() if had.get(name) != sha}


def _stage_submodules(at: Path, moved: dict[str, str]) -> None:
    for name, sha in moved.items():
        git(at, "update-index", "--add", "--replace", "--cacheinfo", f"160000,{sha},{name}")


def _work_in_submodules(at: Path) -> bool:
    """Are there changes inside a submodule that was filled there? They are in no undo point. Asked in the sandbox, since git then
    also runs in the submodules; without one the answer is yes."""
    if not any((at / name / ".git").exists() for name in _submodules(at)):
        return False
    from . import approvals
    try:
        argv = approvals.sandbox_argv("git status --porcelain --untracked-files=normal --ignore-submodules=none", [at.resolve()], at.resolve(), apart=True)
        r = argv and subprocess.run(argv, cwd=at, capture_output=True, timeout=60)
        return not r or bool(r.returncode or r.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return True


def submodule_env(wt: "Worktree | None", env: dict[str, str]) -> dict[str, str]:
    """For a command there: with `submodule.recurse` on, `git reset --hard` breaks the empty folder of a submodule, and then git in the worktree.
    Not once a submodule is filled: that one has to follow, or the next undo point takes its new commit back."""
    each = [] if wt is None else [wt] if isinstance(wt, Worktree) else wt.each().values()
    named = [(t.path / ln.partition("\n")[2] / ".git").exists() for t in each if (t.path / ".gitmodules").is_file()
             for ln in git(t.path, "config", "-f", ".gitmodules", "-z", "--get-regexp", r"^submodule\..*\.path$")[1].split("\0") if ln]
    if not named or any(named):
        return {}
    n = int(have) if (have := env.get("GIT_CONFIG_COUNT", "")).isdigit() else 0
    return {"GIT_CONFIG_COUNT": str(n + 1), f"GIT_CONFIG_KEY_{n}": "submodule.recurse", f"GIT_CONFIG_VALUE_{n}": "false"}


def create(root: Path, hint: str, branch: str | None = None) -> tuple[Worktree | None, str]:
    """A new worktree and branch for this task, starting from the checkout's HEAD plus its uncommitted changes to
    tracked files (untracked files stay behind). With `branch`, use that existing branch (or a detached worktree at
    its tip if it is already checked out elsewhere). (worktree, '') or (None, why)."""
    root = Path(root).resolve()
    top = toplevel(root)
    if top is None:
        return None, "not a git repository"
    if inside_worktree_dir(root):
        return None, "already inside a mentat worktree"
    prefix = root.relative_to(top).as_posix() if root != top else ""
    target = (branch or "").strip().removeprefix("refs/heads/")
    if target:
        ref, why = _branch(top, target)
        if not ref:
            return None, why
        tip = git(top, "rev-parse", ref)[1]
        detached = target in _checked_out_branches(top)
        base_name = slug(hint or target)
        name, n = base_name, 2
        while (top / DIR / name).exists():
            name, n = f"{base_name}-{n}", n + 1
        path = top / DIR / name
        _exclude(top)
        how = ["--detach", str(path), tip] if detached else [str(path), target] if ref.startswith("refs/heads/") else \
            ["--track", "-b", target, str(path), ref]
        code, out = _add(top, *how)
        if code != 0:
            return None, f"{ADD_FAILED}: {out[:200]}"
        return Worktree(path=path.resolve(), branch=target, base=tip.strip(), home=top, prefix=prefix,
                        detached=detached), ""
    code, head = git(top, "rev-parse", "--verify", "--quiet", "HEAD")
    if code != 0 or not head:
        return None, "the repository has no commits yet"
    # `git stash create` snapshots tracked changes as a commit without touching the person's files.
    _, snap = git(top, "stash", "create", "mentat: uncommitted changes carried into the worktree")
    start, moved = snap.strip() or head.strip(), _moved_submodules(top)
    base_name = slug(hint)
    name, n = base_name, 2
    while git(top, "rev-parse", "--verify", "--quiet", f"refs/heads/mentat/{name}")[0] == 0 \
            or (top / DIR / name).exists():
        name, n = f"{base_name}-{n}", n + 1
    path = top / DIR / name
    _exclude(top)
    code, out = _add(top, "--no-track", "-b", f"mentat/{name}", str(path), head.strip())
    if code != 0:
        return None, f"{ADD_FAILED}: {out[:200]}"
    wt = Worktree(path=path.resolve(), branch=f"mentat/{name}", base=head.strip(), home=top, prefix=prefix)
    if start != head.strip() or moved:
        # Bring the uncommitted changes along as the files' starting state (not committed: the first checkpoint
        # includes them, which is what the person had when they asked).
        git(wt.path, *_NO_RECURSE, "read-tree", "-u", "--reset", start)
        if moved:
            _stage_submodules(wt.path, moved)
            code, files = git(wt.path, "write-tree")
            code, made = git(wt.path, *_identity(wt.path), "commit-tree", files, "-p", head.strip(), "-m", "start") if not code else (code, "")
            start = made if not code else start
        git(wt.path, "update-ref", STARTED, start)
        git(wt.path, "reset", "-q")
        _stage_submodules(wt.path, moved)   # an empty folder shows no other commit, so it stands in the index
    return wt, ""


def placed(wt: Worktree) -> bool:
    """Is it where create() puts one, with names that git can't take for options? A chat's saved record says any path."""
    return (wt.home.is_absolute() and wt.path.resolve().parent == (wt.home / DIR).resolve()
            and wt.path.resolve().name == wt.path.name and not Path(wt.prefix).is_absolute() and ".." not in Path(wt.prefix).parts
            and not wt.branch.startswith("-") and not wt.base.startswith("-"))


def adopt(info: dict) -> Worktree | None:
    """A Worktree from to_dict(), if it still exists on disk."""
    if "trees" in info:
        from . import worktrees   # late: it imports this module
        return worktrees.adopt(info)
    try:
        wt = Worktree(path=Path(info["path"]), branch=str(info["branch"]), base=str(info["base"]),
                      home=Path(info["home"]), prefix=str(info.get("prefix") or ""),
                      detached=bool(info.get("detached")), asked=str(info.get("asked") or ""))
        if not placed(wt):
            return None
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        return None
    if not (wt.path / ".git").exists():
        return None
    wt.checkpoints = list_checkpoints(wt)
    return wt


def _identity(path: Path) -> list[str]:
    """Checkpoint commits need an author; use the repo's own identity, else a local mentat one."""
    if git(path, "config", "user.email")[1]:
        return []
    return ["-c", "user.name=mentat", "-c", "user.email=mentat@localhost"]


STARTED = "refs/worktree/mentat-start"      # with the person's uncommitted changes; it goes with the worktree
BEFORE = "refs/worktree/mentat-before"      # /<commit>: the files before a run that began with unsaved ones; they go with the worktree
UNDO = "mentat-undo"                        # the trailer of an undo's commit: the commit whose files it brought back


def _start(wt: Worktree) -> str:
    """The files the task started from: its base, or that with the person's uncommitted changes."""
    return git(wt.path, "rev-parse", "--verify", "--quiet", STARTED)[1] or wt.base


def tree(wt: Worktree, sha: str) -> str:
    """The files of a commit, to compare. The base stands for what the task started from."""
    return git(wt.path, "rev-parse", f"{_start(wt) if sha == wt.base else sha}^{{tree}}")[1]


def step_back(steps: list[tuple[str, str]], files) -> str | None:
    """Where one undo goes back to. `steps`: (commit, the commit it went back to if it is an undo), oldest first."""
    way: list[str] = []
    led: dict[str, str] = {}
    for sha, back in steps:
        if (back := led.get(back, back)) in way:
            del way[way.index(back) + 1:]   # an undo isn't a step: the next one goes on from where it led
            led[sha] = back
        else:
            way.append(sha)
    now = files(steps[-1][0])
    return next((sha for sha in reversed(way) if files(sha) != now), None)


def dirty(wt: Worktree) -> bool:
    if not isinstance(wt, Worktree):
        return wt.dirty()
    code, out = git(wt.path, "status", "--porcelain", "--ignore-submodules=dirty")
    if code or not out.strip():
        return False
    # Repositories without a commit stay untracked for good, so on their own they are nothing that waits to be saved.
    return any(not (ln.startswith("?? ") and ln.rstrip('"').endswith("/")) for ln in out.splitlines()) or \
        bool((names := _untracked(wt.path)) - _unborn(wt.path, names))


def changes(wt: Worktree) -> list:
    """What is uncommitted there, to compare with later."""
    got = []
    for t in [wt] if isinstance(wt, Worktree) else wt.each().values():
        new = [(f, at.stat().st_mtime_ns, at.stat().st_size) for f in sorted(_untracked(t.path)) if (at := t.path / f).is_file()]
        got.append((git(t.path, "diff", "HEAD", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty"), new))
    return got


def _untracked(at: Path) -> set[str]:
    """Every untracked file, and every repository inside as "folder/"."""
    out = git(at, "ls-files", "-z", "--others", "--exclude-standard")[1]
    return {name for name in out.split("\0") if name}


def _unborn(at: Path, untracked: set[str]) -> set[str]:
    """The repositories inside that have no commit yet (`git init sub`): `git add -A` stops at one and adds nothing at all."""
    return {name for name in untracked if name.endswith("/") and git(at / name, "rev-parse", "--verify", "--quiet", "HEAD")[0]}


def _add_all(at: Path, index: Path | None = None) -> bool:
    """`git add -A` without the repositories that have no commit, in the sandbox where there is one: it runs git in every repository inside, which a command can have made."""
    from . import approvals
    add = ["add", "-A", *(["--", "."] if (skip := sorted(_unborn(at, _untracked(at)))) else []), *(f":(exclude,literal){name}" for name in skip)]
    try:
        if argv := approvals.sandbox_argv(shlex.join(["git", *add]), [at.resolve()], at.resolve(), apart=True):
            env = {**os.environ, "GIT_INDEX_FILE": str(index)} if index else None
            r = subprocess.run(argv, cwd=at, env=env, capture_output=True, timeout=60)
            if not r.returncode or any(".git" in dirs + files and Path(top) != at for top, dirs, files in os.walk(at)):
                return not r.returncode
    except (OSError, subprocess.SubprocessError):
        pass
    return not git(at, *add, index=index)[0]


_UNFINISHED = {"rebase-merge": "rebase", "rebase-apply": "rebase or git am", "MERGE_HEAD": "merge", "CHERRY_PICK_HEAD": "cherry-pick",
               "REVERT_HEAD": "revert", "sequencer": "cherry-pick", "BISECT_LOG": "bisect"}


def unfinished(wt: Worktree) -> str:
    """What git is in the middle of there ("merge", "rebase"), or "". A commit would end it with the conflict markers in."""
    if not isinstance(wt, Worktree):
        return next((what for t in wt.each().values() if (what := unfinished(t))), "")
    code, at = git(wt.path, "rev-parse", *(a for name in _UNFINISHED for a in ("--git-path", name)))
    if code:
        return ""   # the worktree is gone
    what = next((w for w, p in zip(_UNFINISHED.values(), at.splitlines()) if (wt.path / p).exists()), "")
    code, unmerged = git(wt.path, "ls-files", "-u")
    return what or ("merge conflict" if not code and unmerged else "")


def checkpoint(wt: Worktree, label: str, trailer: str = "", back: str = "") -> dict | None:
    """Commit everything changed in the worktree as one checkpoint. None when nothing changed, it failed, or git is in
    the middle of a merge or rebase."""
    if not isinstance(wt, Worktree):
        return wt.checkpoint(label, trailer)
    if not dirty(wt) or unfinished(wt):
        return None
    _add_all(wt.path)
    label = " ".join(str(label or "step").split())[:100]
    msg = CHECKPOINT_PREFIX + label + (f"\n\nCo-Authored-By: {trailer}" if trailer else f"\n\n{UNDO}: {back}" if back else "")
    # --no-verify: a checkpoint is a snapshot for undo, not a commit the person reviews; hooks run on the real one.
    code, out = git(wt.path, *_identity(wt.path), "commit", "-q", "--no-verify", "-m", msg, timeout=60)
    if code != 0:
        return None
    _, sha = git(wt.path, "rev-parse", "HEAD")
    _, files = git(wt.path, "diff", "--name-only", "HEAD~1", "HEAD")
    cp = {"sha": sha, "label": label, "n": len(wt.checkpoints) + 1, "files": [f for f in files.splitlines() if f][:20]}
    wt.checkpoints.append(cp)
    return cp


def _copy_index(src: Path, to: Path) -> None:
    """With its times, or git reads every file again. A command can have put a link there, to a file that the sandbox hides."""
    with open(os.open(src, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)), "rb") as f, open(to, "wb") as out:
        if not stat.S_ISREG((st := os.fstat(f.fileno())).st_mode):
            raise OSError("not a file")
        shutil.copyfileobj(f, out)
    os.utime(to, ns=(st.st_atime_ns, st.st_mtime_ns))


def files_now(wt: Worktree) -> str:
    """The tree of the files as they are, saved in a commit or not. git's own index and the folder stay as they are. "": it failed."""
    code, own = git(wt.path, "rev-parse", "--absolute-git-dir")
    if code:
        return ""
    try:
        # in git's folder, where git in the sandbox can write too
        with tempfile.TemporaryDirectory(prefix="mentat-index-", dir=own) as at:
            index = Path(at) / "index"
            _copy_index(Path(own) / "index", index)
            code, files = git(wt.path, "write-tree", index=index) if _add_all(wt.path, index) else (1, "")
    except OSError:
        return ""
    return files if not code else ""


def keep_before(wt: Worktree) -> dict[str, str]:
    """{project: a commit with its files as they are now}, for each one with files that are in no commit yet. The commit is on no
    branch, so the changes stay uncommitted for whoever looks. "" for one that could not be kept."""
    out = {}
    for n, t in ({"": wt} if isinstance(wt, Worktree) else wt.each()).items():
        if not dirty(t):
            continue
        head_, files = head(t), files_now(t)
        if files and files == tree(t, head_):
            continue        # only what the person's checkout had when the worktree was made
        code, sha = git(t.path, *_identity(t.path), "commit-tree", files, "-p", head_, "-m", "before a run") if files else (1, "")
        out[n] = sha if not code and not git(t.path, "update-ref", f"{BEFORE}/{sha}", sha)[0] else ""
    return out


def still_unsaved(wt: Worktree, kept: dict[str, str]) -> dict[str, str]:
    """The part of keep_before()'s answer that no undo point holds by now: one takes in all that is unsaved."""
    each = {"": wt} if isinstance(wt, Worktree) else wt.each()
    return {n: sha for n, sha in kept.items() if n in each and not (sha and any(
        s.startswith(CHECKPOINT_PREFIX) for s in git(each[n].path, "log", "--format=%s", f"{sha}^..HEAD")[1].splitlines()))}


def unsaved_since(wt: Worktree, sha: str) -> bool:
    """Did a run after this commit begin with files that were in no commit? Only the run's own undo points hold them now."""
    kept = git(wt.path, "for-each-ref", "--format=%(parent)", BEFORE)[1].split()
    return bool(kept) and not {sha, *git(wt.path, "rev-list", f"{sha}..HEAD")[1].split()}.isdisjoint(kept)


def list_checkpoints(wt: Worktree, mentat_only: bool = False) -> list[dict]:
    """The commits on the task's branch, oldest first. mentat_only: without the worker's own commits."""
    if not isinstance(wt, Worktree):
        return [{k: v for k, v in p.items() if k != "heads"} for p in wt.points if p["label"] or not mentat_only]
    code, out = git(wt.path, "log", "--reverse", "--format=%H%x09%s", f"{wt.base}..HEAD")
    if code != 0:
        return []
    cps = []
    for ln in out.splitlines():
        sha, _, subject = ln.partition("\t")
        if mentat_only and not subject.startswith(CHECKPOINT_PREFIX):
            continue
        label = subject[len(CHECKPOINT_PREFIX):] if subject.startswith(CHECKPOINT_PREFIX) else subject
        cps.append({"sha": sha, "label": label, "n": len(cps) + 1})
    return cps


def before(wt: Worktree) -> str | None:
    """Where one undo goes back to: the files as they were before the last change to them. None: they are as at the start."""
    if not isinstance(wt, Worktree):
        return wt.before()
    if dirty(wt):
        return head(wt)
    code, out = git(wt.path, "log", "--reverse", "--first-parent", f"--format=%H %(trailers:key={UNDO},valueonly,separator=)", f"{wt.base}..HEAD")
    if code:
        return None     # the worktree is gone
    return step_back([(wt.base, ""), *(ln.partition(" ")[::2] for ln in out.splitlines())], lambda sha: tree(wt, sha))


def restore(wt: Worktree, sha: str) -> tuple[bool, str]:
    """Put the worktree's files back as they were at checkpoint `sha` (or the starting point when sha is the base),
    as a new commit, so nothing is lost and the undo can itself be undone."""
    if not isinstance(wt, Worktree):
        return wt.restore(sha)
    known = {c["sha"] for c in list_checkpoints(wt)} | {wt.base}
    full = git(wt.path, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")[1] if sha else ""
    if full not in known:
        return False, "that checkpoint is not on this task's branch"
    if what := unfinished(wt):
        return False, IN_THE_MIDDLE.format(what=what)
    unsaved = dirty(wt)
    kept = checkpoint(wt, "unsaved changes before an undo")
    if unsaved and not kept:
        return False, UNSAVED
    code, out = git(wt.path, *_NO_RECURSE, "read-tree", "-u", "--reset", _start(wt) if full == wt.base else full)
    if code != 0:
        return False, f"could not restore: {out[:200]}"
    label = "the start" if full == wt.base else next((c["label"] for c in list_checkpoints(wt) if c["sha"] == full), full[:7])
    if not dirty(wt):
        return True, f"already at {label}"
    cp = checkpoint(wt, f"back to {label}", back=full)
    return (cp is not None), (f"files are back to {label}{kept_as(kept)}" if cp else "restored, but the commit failed")


IN_THE_MIDDLE = "nothing changed: a {what} is not finished there. Finish or undo that first"
UNSAVED = "nothing changed: what is not committed yet could not be saved first"


def kept_as(cp: dict | None) -> str:
    """What an undo says about changes that were in no commit yet."""
    return f" (changes that were not committed yet are kept as {cp['sha'][:7]})" if cp else ""


def remove(wt: Worktree, delete_branch: bool = False) -> tuple[bool, str]:
    if not isinstance(wt, Worktree):
        return wt.remove(delete_branch)
    code, out = git(wt.home, "worktree", "remove", "--force", str(wt.path), timeout=60)
    if code != 0:
        return False, out[:200]
    if delete_branch and not wt.detached:
        git(wt.home, "branch", "-D", wt.branch)
    return True, ""


def unused(wt: Worktree) -> bool:
    """No checkpoints and no changes: the task never wrote anything, so the worktree can go."""
    if not isinstance(wt, Worktree):
        return wt.unused()
    clean = git(wt.path, "status", "--porcelain", "--ignore-submodules=dirty") == (0, "")   # not dirty(): that leaves a new repository out
    return clean and git(wt.path, "rev-parse", "HEAD")[1] == wt.base and not unfinished(wt) and not _work_in_submodules(wt.path)


def unpushed(wt: "Worktree") -> int:
    """Commits on the worktree's branch that its upstream doesn't have; 0 with no upstream (never pushed)."""
    if not isinstance(wt, Worktree):
        return wt.unpushed()
    code, out = git(wt.path, "rev-list", "--count", "@{u}..HEAD")
    try:
        return int(out) if code == 0 else 0
    except ValueError:
        return 0


# ---------- scratch files (#122) ----------
_SCRATCH_RX = re.compile(
    r"^(?:test_\w*|\w+_test|check_\w*|repro\w*|debug\w*|scratch\w*|tmp\w*|temp\w*)\.(?:py|sh|js|mjs|txt|log)$"
)


def scratch_files(root: Path, base: str = "", request: str = "") -> list[str]:
    """Files a worker made only to try something: new files at the top of the project named like test_x.py,
    debug_x.py or scratch.sh, when the project keeps its tests in a folder, and the request doesn't name them.
    #122: the checks-bash run left test_bash.py, test_debug_detect.py and test_detect_manual*.py at the root."""
    if not any((root / d).is_dir() for d in ("tests", "test", "spec", "__tests__")):
        return []
    new = set(git(root, "ls-files", "--others", "--exclude-standard")[1].splitlines())
    if base:
        new |= set(git(root, "diff", "--name-only", "--diff-filter=A", f"{base}..HEAD")[1].splitlines())
    return sorted(f for f in new if "/" not in f and _SCRATCH_RX.match(f) and f not in (request or "")
                  and (root / f).is_file())


def remove_scratch(root: Path, base: str = "", request: str = "", keep: set[str] | frozenset = frozenset()) -> list[str]:
    """Delete scratch_files() except `keep` (what was already there before the run); a checkpoint after this
    records the removal. Returns what went."""
    gone = []
    for f in scratch_files(root, base, request):
        if f in keep:
            continue
        try:
            (root / f).unlink()
            gone.append(f)
        except OSError:
            pass
    return gone


_GIT_SECTION_RX = re.compile(r"(?m)^Git\n(?:\d+\. .*(?:\n|$))+")


_SHIP = {"commit": "commit your files on this branch, and do not push", "push": "commit your files on this branch, then {push}",
         "pr": "1) commit your files on this branch, 2) {push}, 3) open the pull request with `gh pr create`"}


def strip_git_rules(rules: str, asked: str = "", branch: str = "") -> str:
    """Replace the Git branch-management rules with a short note for worktree workers (#431). asked: how far the person
    wants the work taken (facts.asked), so the note never forbids what the task asks for (#1007). branch: an existing branch the work goes to."""
    note = ("Git\n1. mentat already placed you on your own branch in an isolated worktree; "
            "do not switch or create branches, commit, push, or run destructive git commands. "
            "Just edit files and run tests.")
    if asked:
        push = f"push with `git push origin HEAD:{branch}`" if branch else "push with `git push -u origin HEAD`"
        note = ("Git\n1. mentat already placed you on your own branch in an isolated worktree: stay on it. Do not switch "
                "or create branches, or run destructive git commands.\n"
                "2. The person asked for this. When the whole request is finished (in a plan done step by step: only in "
                f"the last step) and the tests you ran pass, before your final reply: {_SHIP[asked].format(push=push)}. "
                "If there is nothing to commit, mentat already saved your edits: go on. Never skip hooks (--no-verify).")
    return _GIT_SECTION_RX.sub(lambda m: note + ("\n" if m.group(0).endswith("\n") else ""), rules, count=1)


def _git_subcommand(words: list[str]) -> tuple[str, list[str]]:
    """Return (subcommand, rest_words) for a simple command starting with [env...] git [global-opts...]."""
    i = 0
    while i < len(words) and ("=" in words[i] and not words[i].startswith("-")):
        i += 1
    if i >= len(words) or words[i] != "git":
        return "", []
    i += 1
    while i < len(words):
        w = words[i]
        if w in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"):
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            return w, words[i + 1:]
    return "", []


def branch_switch_blocked(command: str) -> str:
    """Block branch-switching git commands inside a managed worker worktree (#431)."""
    for seg in re.split(r"&&|\|\||;|\||\n", command or ""):
        try:
            words = shlex.split(seg)
        except ValueError:
            words = seg.split()
        sub, rest = _git_subcommand(words)
        if not sub:
            continue
        blocked = False
        if sub == "switch":
            blocked = True
        elif sub == "checkout":
            has_branch_flag = any(
                w in ("-b", "-B", "--orphan", "-d", "--detach", "-t", "--track")
                or re.fullmatch(r"-[qftm]*[bBd]", w) is not None
                for w in rest
            )
            if has_branch_flag or ("--" not in rest and any(not w.startswith("-") for w in rest)):
                blocked = True
        elif sub == "branch":
            if any(w in ("-m", "-M", "--move") or re.fullmatch(r"-[a-zA-Z]*[mM][a-zA-Z]*", w)
                   for w in rest if w.startswith("-")):
                blocked = True
        if blocked:
            return ("error: [fix-arg] NOT RUN: mentat already placed you on your own branch in an isolated worktree; "
                    "do not switch or create branches. Stay on this one; commit here if the person asked for it.")
    return ""
