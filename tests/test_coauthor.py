import unittest.mock as mock
import os
import shutil
import tempfile
from pathlib import Path
from mentat.worktree import Worktree, checkpoint, DIR, CHECKPOINT_PREFIX

def test_checkpoint_no_coauthor():
    wt = Worktree(
        path=Path("/tmp/fake/path"),
        branch="mentat/fake",
        base="fake_base",
        home=Path("/tmp/fake/home"),
        prefix=""
    )
    with mock.patch("mentat.worktree.dirty", return_value=True):
        with mock.patch("mentat.worktree.git") as mock_git:
            mock_git.return_value = (0, "success")
            checkpoint(wt, "test_label", trailer=None)
            commit_call = [c for c in mock_git.call_args_list if "commit" in c[0]][0]
            args = commit_call[0]
            msg = args[args.index("-m") + 1]
            assert "Co-Authored-By" not in msg
            assert "test_label" in msg

def test_checkpoint_with_coauthor_env():
    wt = Worktree(
        path=Path("/tmp/fake/path"),
        branch="mentat/fake",
        base="fake_base",
        home=Path("/tmp/fake/home"),
        prefix=""
    )
    with mock.patch("mentat.worktree.dirty", return_value=True):
        with mock.patch("mentat.worktree.git") as mock_git:
            mock_git.return_value = (0, "success")
            os.environ["MENTAT_COAUTHOR"] = "1"
            try:
                checkpoint(wt, "test_label", trailer=None)
                commit_call = [c for c in mock_git.call_args_list if "commit" in c[0]][0]
                args = commit_call[0]
                msg = args[args.index("-m") + 1]
                assert "Co-Authored-By: mentat <mentat@users.noreply.github.com>" in msg
            finally:
                if "MENTAT_COAUTHOR" in os.environ:
                    del os.environ["MENTAT_COAUTHOR"]

def test_checkpoint_with_coauthor_file():
    wt_home = Path("/tmp/fake/home")
    wt = Worktree(
        path=Path("/tmp/fake/path"),
        branch="mentat/fake",
        base="fake_base",
        home=wt_home,
        prefix=""
    )
    coauthor_file = wt_home / ".mentat" / "coauthor"
    coauthor_file.parent.mkdir(parents=True, exist_ok=True)
    coauthor_file.touch()
    try:
        with mock.patch("mentat.worktree.dirty", return_value=True):
            with mock.patch("mentat.worktree.git") as mock_git:
                mock_git.return_value = (0, "success")
                checkpoint(wt, "test_label", trailer=None)
                commit_call = [c for c in mock_git.call_args_list if "commit" in c[0]][0]
                args = commit_call[0]
                msg = args[args.index("-m") + 1]
                assert "Co-Authored-By: mentat <mentat@users.noreply.github.com>" in msg
    finally:
        if coauthor_file.exists():
            coauthor_file.unlink()
        if coauthor_file.parent.exists():
            shutil.rmtree(coauthor_file.parent)
