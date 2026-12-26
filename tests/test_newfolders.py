"""New folders are made one level at a time, so that VS Code on Linux sees the files in them change (newfolders.py)."""
import subprocess

import pytest

from mentat import newfolders, worktree


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "a" / "b c" / "d").mkdir(parents=True)
    (root / "é").mkdir()
    for name in ("top.txt", "a/b c/d/deep.txt", "é/x.txt"):
        (root / name).write_text("1\n")
    _git(tmp_path, "init", "-q", "-b", "main", "repo")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@t")
    _git(root, "config", "core.hooksPath", str(root / ".git" / "hooks"))  # not the person's own global hooks folder
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture
def seen(monkeypatch):
    """What each folder held when VS Code heard of it: the folders that exist at a pause and weren't there before."""
    found = {}

    def look(n=1):
        for f in look.under.rglob("*"):
            if f.is_dir() and ".git" not in f.parts:
                found.setdefault(f.relative_to(look.under).as_posix(), sorted(p.name for p in f.iterdir()))
    monkeypatch.setattr(newfolders, "moment", look)
    return found, look


def test_every_folder_of_a_new_worktree_is_seen_empty(repo, seen):
    found, look = seen
    look.under = repo / ".mentat"
    look.under.mkdir()
    wt, why = worktree.create(repo, "one")
    assert wt, why
    assert {k: v for k, v in found.items() if v} == {}
    assert {f"worktrees/one{x}" for x in ("", "/a", "/a/b c", "/a/b c/d")} <= set(found)
    assert (wt.path / "a/b c/d/deep.txt").read_text() == (wt.path / "é/x.txt").read_text() == "1\n"
    assert not worktree.dirty(wt) and wt.branch == "mentat/one"


def test_a_sparse_checkout_has_no_empty_folders_and_hooks_see_a_new_worktree(repo, tmp_path):
    _git(repo, "sparse-checkout", "set", "é")
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\necho "$@" >> "{tmp_path}/hook"\n')
    hook.chmod(0o755)
    wt, why = worktree.create(repo, "one")
    assert wt, why
    assert sorted(p.name for p in wt.path.iterdir()) == [".git", "top.txt", "é"]
    head = _git(repo, "rev-parse", "HEAD")
    assert (tmp_path / "hook").read_text() == f"{'0' * 40} {head} 1\n"


def test_a_failed_checkout_leaves_nothing_in_the_way(repo, monkeypatch):
    real = worktree.git
    monkeypatch.setattr(worktree, "git", lambda cwd, *a, **k: (1, "disk full") if "checkout" in a else real(cwd, *a, **k))
    wt, why = worktree.create(repo, "one")
    assert wt is None and "disk full" in why
    assert not (repo / worktree.DIR / "one").exists() and "one" not in _git(repo, "worktree", "list")


def test_a_name_another_chat_just_took_is_no_crash(repo, monkeypatch):
    monkeypatch.setattr(newfolders, "make", lambda folders: [f.mkdir(parents=True, exist_ok=True) for f in [*folders, repo / worktree.DIR / "one"]])
    wt, why = worktree.create(repo, "one")
    assert wt is None and "git worktree add failed" in why
