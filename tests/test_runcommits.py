"""A run in its own worktree: what it changed, some of it taken back, and brought again (runcommits.py)."""
from __future__ import annotations

import os
import random
import threading
from pathlib import Path

import pytest

from mentat import runcommits, runsteps, worktree
from mentat.undostore import Refused
from test_edit_message import Harness, repo as project   # noqa: F401 - the fixture
from test_project_worktrees import made   # noqa: F401 - the fixture
from test_worktrees import _git


@pytest.fixture
def wt(tmp_path):
    top = tmp_path / "repo"
    top.mkdir()
    _git(top, "init", "-q", "-b", "main")
    _git(top, "config", "user.name", "t")
    _git(top, "config", "user.email", "t@t")
    (top / ".gitignore").write_text("*.log\n")
    (top / "a.py").write_text("x = 1\n")
    (top / "b.py").write_text("y = 1\n")
    _git(top, "add", "-A")
    _git(top, "commit", "-q", "-m", "init")
    return worktree.create(top, "one")[0]


def _run(wt, change) -> dict:
    """The message of a run that made this change."""
    start = worktree.head(wt) if wt.checkpoints else ""
    change(wt.path)
    worktree.checkpoint(wt, "step")
    return {"cp": start, "cp_end": worktree.head(wt)}


def _look(at) -> dict:
    """Every file: its rights and text, or where a link leads."""
    out = {}
    for folder, inner, names in os.walk(at):
        for p in (os.path.join(folder, n) for n in inner + names):
            if ".git" not in os.path.relpath(p, at).split("/")[0:1] and (os.path.islink(p) or os.path.isfile(p)):
                out[os.path.relpath(p, at)] = os.readlink(p) if os.path.islink(p) else (os.stat(p).st_mode & 0o100, open(p, "rb").read())
    return out


def _at(wt, run) -> dict:
    return {f["path"]: f["at"] for f in runcommits.seen(wt, run)["files"]}


def test_a_run_is_listed_with_its_lines(wt):
    def change(at):
        (at / "a.py").write_text("x = 2\nz = 3\n")
        (at / "b.py").unlink()
        (at / "new é\n.txt").write_text("n")
        (at / "pic").write_bytes(b"\0\1")
    run = _run(wt, change)
    got = runcommits.seen(wt, run)
    rows = {f["path"]: f for f in got["files"]}
    assert not got["gap"] and {p: (f["state"], f["at"], f["added"], f["removed"]) for p, f in rows.items()} == {
        "a.py": ("edited", "now", 2, 1), "b.py": ("deleted", "now", 0, 1), "new é\n.txt": ("new", "now", 1, 0), "pic": ("new", "now", 0, 0)}
    assert "-x = 1\n+x = 2\n" in rows["a.py"]["diff"] and rows["pic"]["diff"] is None and rows["pic"]["sizes"] == [0, 2]


def test_a_file_goes_back_and_comes_again(wt):
    def change(at):
        (at / "a.py").write_text("x = 2\n")
        (at / "b.py").write_text("y = 2\n")
    run = _run(wt, change)
    got = runcommits.move(wt, run, ["a.py", "not of the run"])
    assert (got.done, got.kept, got.unsaved) == (["a.py"], [], [])
    assert (wt.path / "a.py").read_text() == "x = 1\n" and (wt.path / "b.py").read_text() == "y = 2\n"
    assert _at(wt, run) == {"a.py": "was", "b.py": "now"} and not worktree.dirty(wt)
    assert worktree.list_checkpoints(wt)[-1]["label"] == "undid 1 file of a run"
    assert runcommits.move(wt, run, ["a.py", "b.py"], forward=True).done == ["a.py", "b.py"]
    assert _at(wt, run) == {"a.py": "now", "b.py": "now"} and (wt.path / "a.py").read_text() == "x = 2\n"


def test_what_someone_changed_since_stays(wt):
    def change(at):
        for name in ("a.py", "b.py", "c.py"):
            (at / name).write_text("mentat's\n")
    run = _run(wt, change)
    (wt.path / "a.py").write_text("mine\n")
    (wt.path / "c.py").unlink()
    (wt.path / "own.txt").write_text("mine too\n")
    assert _at(wt, run) == {"a.py": "other", "b.py": "now", "c.py": "was"}
    got = runcommits.move(wt, run, ["a.py", "b.py", "c.py"])
    assert (got.done, got.kept) == (["b.py", "c.py"], ["a.py"])
    assert (wt.path / "a.py").read_text() == "mine\n" and (wt.path / "own.txt").exists() and (wt.path / "b.py").read_text() == "y = 1\n"


def test_what_git_ignores_is_never_overwritten(wt):
    def before(at):
        (at / "d").mkdir()
        (at / "d" / "f").write_text("f")
        (at / "old.log").write_text("kept by hand")
        _git(at, "add", "-f", "old.log")
    _run(wt, before)

    def change(at):
        _git(at, "rm", "-q", "--cached", "old.log")
        (at / "d" / "f").unlink()
        (at / "d").rmdir()
        (at / "p").write_text("a file")
        (at / "a.py").unlink()
    run = _run(wt, change)
    (wt.path / "old.log").write_text("newer")
    (wt.path / "a.py").mkdir()
    (wt.path / "a.py" / "x.log").write_text("in the way")
    (wt.path / "d").symlink_to("/nowhere.log")
    assert _at(wt, run) == {"old.log": "other", "a.py": "other", "d/f": "other", "p": "now"}
    got = runcommits.move(wt, run, ["old.log", "a.py", "d/f", "p"])
    assert (got.done, got.kept) == (["p"], ["a.py", "d/f", "old.log"])
    assert (wt.path / "old.log").read_text() == "newer" and (wt.path / "a.py" / "x.log").exists() and (wt.path / "d").is_symlink()


def test_a_file_that_became_a_folder_and_back(wt):
    def change(at):
        (at / "a.py").unlink()
        (at / "a.py").mkdir()
        (at / "a.py" / "one").write_text("1")
        (at / "a.py" / "two").write_text("2")
    before = _look(wt.path)
    run = _run(wt, change)
    after = _look(wt.path)
    assert runcommits.move(wt, run, ["a.py"]).done == ["a.py"] and _look(wt.path) == before
    assert runcommits.move(wt, run, ["a.py/one"], forward=True).done == ["a.py/one"]
    assert _look(wt.path) == {k: v for k, v in after.items() if k != "a.py/two"}
    runcommits.move(wt, run, ["a.py/two"], forward=True)
    (wt.path / "a.py" / "three").write_text("mine")
    assert runcommits.move(wt, run, ["a.py"]).kept == ["a.py"] and (wt.path / "a.py" / "one").exists()


@pytest.mark.parametrize("seed", range(6))
def test_random_runs_go_back_and_come_again_file_by_file(wt, seed):
    rng = random.Random(seed)
    names = ["a.py", "b.py", "d/x", "d/y y", "d/e/z", "l", "-o", ":(top)q", "é,1"]

    def change(at):
        for p in (at / n for n in rng.sample(names, 6)):
            if p.is_symlink() or p.exists():
                p.unlink()
                if rng.random() < 0.4:
                    continue
            p.parent.mkdir(parents=True, exist_ok=True)
            if rng.random() < 0.2:
                p.symlink_to(rng.choice(names))
            else:
                p.write_bytes(rng.randbytes(9))
                p.chmod(rng.choice((0o644, 0o755)))
    _run(wt, change)
    was = _look(wt.path)
    run = _run(wt, change)
    now = _look(wt.path)
    differ = {n for n in was.keys() | now.keys() if was.get(n) != now.get(n)}
    assert set(_at(wt, run)) == differ
    state = dict(now)
    for _ in range(5):
        some, forward = rng.sample(names, 4), rng.random() < 0.4
        got = runcommits.move(wt, run, some, forward)
        assert got.done == sorted(differ & set(some)) and not got.kept and not got.unsaved
        for n in differ & set(some):
            state.pop(n, None)
            if n in (to := now if forward else was):
                state[n] = to[n]
        assert _look(wt.path) == state
        assert _at(wt, run) == {n: "now" if state.get(n) == now.get(n) else "was" for n in differ}


def test_a_run_that_began_with_the_persons_changes_goes_back_to_them(wt):
    top = wt.home
    (top / "a.py").write_text("x = 'mine, not committed'\n")
    two = worktree.create(top, "two")[0]
    run = _run(two, lambda at: (at / "a.py").write_text("x = 2\n"))
    assert _at(two, run) == {"a.py": "now"}
    runcommits.move(two, run, ["a.py"])
    assert (two.path / "a.py").read_text() == "x = 'mine, not committed'\n"


def test_only_the_projects_own_name_for_a_file(wt):
    wt.prefix = "app"
    run = _run(wt, lambda at: ((at / "app").mkdir(), (at / "app" / "m.py").write_text("1"), (at / "a.py").write_text("2")))
    assert set(_at(wt, run)) == {"m.py", "../a.py"}
    assert runcommits.move(wt, run, ["m.py"]).done == ["m.py"] and not (wt.path / "app" / "m.py").exists()


def test_big_files_and_links_have_no_diff_but_go_back(wt, monkeypatch):
    monkeypatch.setattr(runsteps, "TEXT", 50)

    def change(at):
        (at / "big").write_text("x" * 60)
        (at / "a.py").write_text("x = 3\n")
        (at / "l").symlink_to("a.py")
    run = _run(wt, change)
    rows = {f["path"]: f for f in runcommits.seen(wt, run)["files"]}
    assert rows["big"]["diff"] is rows["l"]["diff"] is None and rows["big"]["sizes"] == [0, 60] and rows["a.py"]["diff"]
    assert runcommits.move(wt, run, ["big", "l"]).done == ["big", "l"] and not (wt.path / "l").is_symlink()


def test_a_repository_inside_is_named_and_left_alone(wt):
    def change(at):
        inner = at / "sub"
        inner.mkdir()
        _git(inner, "init", "-q")
        (inner / "f").write_text("1")
        _git(inner, "add", "f")
        _git(inner, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i")
    run = _run(wt, change)
    assert _at(wt, run) == {"sub": "big"}
    assert runcommits.move(wt, run, ["sub"]).unsaved == ["sub"] and (wt.path / "sub" / "f").exists()


def test_what_can_not_be_said_is_said(wt):
    assert runcommits.seen(wt, {"cp": ""}) == {"files": [], "gap": True}
    assert runcommits.seen(None, {"cp": "", "cp_end": ""}) == {"files": [], "gap": False}
    run = _run(wt, lambda at: (at / "a.py").write_text("2"))
    for tree, end in ((wt, "0" * 40), (None, run["cp_end"])):
        with pytest.raises(Refused, match="not on its branch"):
            runcommits.seen(tree, {**run, "cp_end": end})
    _git(wt.path, "reset", "-q", "--hard", wt.base)
    with pytest.raises(Refused, match="not on its branch"):
        runcommits.move(wt, run, ["a.py"])


def test_nothing_changes_in_the_middle_of_a_merge(wt):
    run = _run(wt, lambda at: (at / "a.py").write_text("x = 2\n"))
    _git(wt.path, "branch", "side", wt.base)
    _git(wt.path, "worktree", "add", "-q", str(wt.home.parent / "side"), "side")
    (wt.home.parent / "side" / "a.py").write_text("x = 9\n")
    _git(wt.home.parent / "side", "commit", "-qam", "side")
    assert worktree.git(wt.path, "merge", "side")[0]
    with pytest.raises(Refused, match="merge is not finished"):
        runcommits.move(wt, run, ["a.py"])


def _before(monkeypatch, word, do):
    """`do` right before the command of git with this word. What it returns, if anything, is git's answer."""
    real = runcommits.git
    monkeypatch.setattr(runcommits, "git", lambda at, *a, **k: (do(at) if word in a else None) or real(at, *a, **k))


def test_a_file_saved_in_the_last_moment_stays(wt, monkeypatch):
    run = _run(wt, lambda at: ((at / "a.py").write_text("x = 2\n"), (at / "b.py").unlink()))
    with monkeypatch.context() as m:
        _before(m, "-m", lambda at: ((at / "a.py").write_text("saved now\n"), None)[1])
        with pytest.raises(runsteps.NotAll, match="a.py"):
            runcommits.move(wt, run, ["a.py", "b.py"])
    assert (wt.path / "a.py").read_text() == "saved now\n" and not (wt.path / "b.py").exists()
    got = runcommits.move(wt, run, ["a.py", "b.py"])
    assert (got.done, got.kept) == (["b.py"], ["a.py"]) and (wt.path / "a.py").read_text() == "saved now\n"


def test_a_failed_commit_says_so_unless_none_was_needed(wt, monkeypatch):
    run = _run(wt, lambda at: ((at / "a.py").write_text("x = 2\n"), (at / "b.py").write_text("y = 2\n")))
    real = worktree.git
    with monkeypatch.context() as m:
        m.setattr(worktree, "git", lambda at, *a, **k: (1, "no room") if "commit" in a else real(at, *a, **k))
        with pytest.raises(runsteps.NotAll, match="git could not save the files in a commit"):
            runcommits.move(wt, run, ["a.py"])
    assert (wt.path / "a.py").read_text() == "x = 1\n" and worktree.dirty(wt)
    assert runcommits.move(wt, run, ["a.py"]).done == ["a.py"] and not worktree.dirty(wt)
    with monkeypatch.context() as m:
        m.setattr(worktree, "git", lambda at, *a, **k: (1, "no room") if "commit" in a else real(at, *a, **k))
        assert runcommits.move(wt, run, ["a.py"]).done == ["a.py"]


def test_a_failure_in_one_project_changes_none(made, monkeypatch):   # noqa: F811
    run = _both(made)
    _before(monkeypatch, "write-tree", lambda at: (1, "no room") if "frontend" in str(at) else None)
    points = len(made.points)
    with pytest.raises(Refused, match="nothing changed.*no room"):
        runcommits.move(made, run, ["etl/run.py", "frontend/src/main.js"])
    assert (made.root / "etl" / "run.py").read_text() == "x = 2\n" and not made.dirty() and len(made.points) == points


def _both(made) -> dict:   # noqa: F811
    made.ensure("etl", "x")
    start = made.mark()
    (made.root / "etl" / "run.py").write_text("x = 2\n")
    made.ensure("frontend", "x")
    (made.root / "frontend" / "src" / "main.js").write_text("let x = 2\n")
    made.checkpoint("step")
    return {"cp": start, "cp_end": made.mark()}


def test_a_file_outside_the_projects_folder_has_a_name_of_its_own(made):   # noqa: F811
    from dataclasses import replace
    made.ensure("etl", "x")
    top = made.trees["etl"]
    made.trees["etl"] = replace(top, prefix="svc/etl")

    def change(at):
        for name in ("svc/etl/run.py", "etl/run.py", "README"):
            (at / name).parent.mkdir(parents=True, exist_ok=True)
            (at / name).write_text("1")
    change(top.path)
    made.checkpoint("step")
    run = {"cp": "", "cp_end": made.mark()}
    assert set(_at(made, run)) == {"etl/run.py", "etl/../../etl/run.py", "etl/../../README"}
    assert runcommits.move(made, run, ["etl/run.py"]).done == ["etl/run.py"] and (top.path / "etl" / "run.py").exists()


def test_several_projects_go_back_together(made):   # noqa: F811
    run = _both(made)
    assert _at(made, run) == {"etl/run.py": "now", "frontend/src/main.js": "now"}
    assert runcommits.move(made, run, ["etl/run.py", "frontend/src/main.js"]).done == ["etl/run.py", "frontend/src/main.js"]
    assert (made.root / "etl" / "run.py").read_text() == "x = 1\n" and made.points[-1]["heads"] == made.heads()
    assert runcommits.move(made, run, ["etl/run.py"], forward=True).done == ["etl/run.py"]
    assert _at(made, run) == {"etl/run.py": "now", "frontend/src/main.js": "was"}


def test_the_chat_knows_where_each_run_ended(project, tmp_path):   # noqa: F811
    h = Harness(project, tmp_path)
    for n in (1, 2):
        h.send({"type": "task", "text": f"please write f{n}.txt", "mid": f"m{n}"})
        h.wait("done", n)
    h.close()
    one, two = (m for m in h.main.messages if m.get("mid") in ("m1", "m2") and m["role"] == "user")
    assert set(_at(h.orch.worktree, one)) == {"f1.txt"} and set(_at(h.orch.worktree, two)) == {"f2.txt"}
    runcommits.move(h.orch.worktree, one, ["f1.txt"])
    assert not (h.orch.worktree.path / "f1.txt").exists() and (h.orch.worktree.path / "f2.txt").exists()


def test_what_a_stopped_run_left_is_its_own_once_it_is_kept(project, tmp_path):   # noqa: F811
    h = Harness(project, tmp_path)
    real = h.orch._worker_factory

    class Stopped(real):
        def run(self, brief, images=None):
            super().run(brief, images)
            raise RuntimeError("cut off")
    h.orch._worker_factory = Stopped
    h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
    h.wait("done")
    one = next(m for m in h.main.messages if m.get("mid") == "m1")
    assert runcommits.seen(h.orch.worktree, one) == {"files": [], "gap": True}
    h.orch._worker_factory = real
    h.send({"type": "task", "text": "please write f2.txt", "mid": "m2"})
    h.wait("done", 2)
    h.close()
    got = runcommits.seen(h.orch.worktree, one)
    assert [f["path"] for f in got["files"]] == ["f1.txt"] and not got["gap"]


def test_the_files_as_they_are_now_leave_git_as_it_was(wt):
    (wt.path / "a.py").write_text("x = 2\n")
    _git(wt.path, "add", "a.py")
    (wt.path / "b.py").unlink()
    (wt.path / "new.txt").write_text("n\n")
    (wt.path / "no.log").write_text("ignored\n")
    before = _git(wt.path, "status", "--porcelain"), _git(wt.path, "rev-parse", "HEAD")
    kept = worktree.keep_before(wt)
    assert (_git(wt.path, "status", "--porcelain"), _git(wt.path, "rev-parse", "HEAD")) == before
    assert _git(wt.path, "ls-tree", "--name-only", kept[""]).split() == [".gitignore", "a.py", "new.txt"]
    assert _git(wt.path, "show", f"{kept['']}:a.py") == "x = 2"
    assert worktree.unsaved_since(wt, wt.base)
    worktree.checkpoint(wt, "step")
    assert worktree.keep_before(wt) == {} and not worktree.unsaved_since(wt, worktree.head(wt))


def test_what_the_checkout_had_when_the_worktree_was_made_is_not_kept_again(wt):
    (wt.home / "a.py").write_text("x = 5\n")
    two, _ = worktree.create(wt.home, "two")
    assert worktree.dirty(two) and worktree.keep_before(two) == {}


def test_a_link_in_place_of_gits_index_is_not_read(wt, tmp_path):
    (tmp_path / "key").write_text("secret")
    index = Path(_git(wt.path, "rev-parse", "--absolute-git-dir")) / "index"
    index.unlink()
    index.symlink_to(tmp_path / "key")
    assert worktree.files_now(wt) == ""


def _case_insensitive(monkeypatch, root: Path) -> None:
    """Imitate a case-insensitive, case-preserving disk for stat/lstat under `root`."""
    top, real_stat, real_lstat, busy = root.resolve(), os.stat, os.lstat, threading.local()    # busy: of each thread, since others look too

    def _look(path, dir_fd):
        if isinstance(path, int):
            return None
        raw = os.fsdecode(path)
        base = Path(os.readlink(f"/proc/self/fd/{dir_fd}")) if dir_fd is not None else Path.cwd()
        full = Path(raw) if os.path.isabs(raw) else base / raw
        try:
            if not full.parent.resolve().is_relative_to(top):
                return None
            with os.scandir(full.parent) as entries:
                for entry in entries:
                    if entry.name.casefold() == full.name.casefold():
                        return entry.name if dir_fd is not None else str(full.parent / entry.name)
        except OSError:
            return None
        return None

    def _wrap(real):
        def wrapped(path, *, dir_fd=None, **kw):
            try:
                return real(path, dir_fd=dir_fd, **kw)
            except FileNotFoundError:
                if not getattr(busy, "now", False):
                    busy.now = True
                    try:
                        if (hit := _look(path, dir_fd)) is not None:
                            return real(hit, dir_fd=dir_fd, **kw)
                    finally:
                        busy.now = False
                raise
        return wrapped

    monkeypatch.setattr(os, "stat", _wrap(real_stat))
    monkeypatch.setattr(os, "lstat", _wrap(real_lstat))


def test_a_case_only_rename_goes_back_and_comes_again_on_a_case_insensitive_disk(wt, monkeypatch):
    _run(wt, lambda at: (at / "Foo.py").write_text("x = 1\n"))
    run = _run(wt, lambda at: (at / "Foo.py").rename(at / "foo.py"))
    with monkeypatch.context() as m:
        _case_insensitive(m, wt.path)
        assert _at(wt, run) == {"Foo.py": "now", "foo.py": "now"}
        runcommits.move(wt, run, ["Foo.py", "foo.py"])
    names = os.listdir(wt.path)
    assert "Foo.py" in names and "foo.py" not in names and (wt.path / "Foo.py").read_text() == "x = 1\n"
    with monkeypatch.context() as m:
        _case_insensitive(m, wt.path)
        runcommits.move(wt, run, ["Foo.py", "foo.py"], forward=True)
    names = os.listdir(wt.path)
    assert "foo.py" in names and "Foo.py" not in names and (wt.path / "foo.py").read_text() == "x = 1\n"
    # An ignored file of another case written by the person is still left alone.
    del_run = _run(wt, lambda at: (at / "foo.py").unlink())
    (wt.path / "Foo.py").write_text("mine\n")
    with monkeypatch.context() as m:
        _case_insensitive(m, wt.path)
        assert _at(wt, del_run) == {"foo.py": "other"}


def test_nothing_changes_on_another_branch_but_a_detached_worktree_works(wt):
    det, _ = worktree.create(wt.home, "det", branch="main")
    assert det.detached
    det_run = _run(det, lambda at: (at / "a.py").write_text("x = 2\n"))
    assert runcommits.move(det, det_run, ["a.py"]).done == ["a.py"] and (det.path / "a.py").read_text() == "x = 1\n"
    run = _run(wt, lambda at: (at / "a.py").write_text("x = 2\n"))
    _git(wt.path, "checkout", "-q", "-b", "other")
    tip = _git(wt.path, "rev-parse", "other")
    with pytest.raises(Refused) as err:
        runcommits.move(wt, run, ["a.py"])
    assert "other" in str(err.value) and wt.branch in str(err.value)
    assert _git(wt.path, "rev-parse", "other") == tip and (wt.path / "a.py").read_text() == "x = 2\n"
