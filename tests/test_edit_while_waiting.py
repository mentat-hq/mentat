"""What you save in a file while an edit of it waits for your answer is never overwritten."""

import subprocess
from pathlib import Path

import pytest

from mentat import agent, edittx


class _Slow(agent.TerminalUI):
    """Someone who does something else before they accept the card."""

    def __init__(self, meanwhile):
        super().__init__(allow=[], auto_edit=False, color=False)
        self.meanwhile = [meanwhile]

    def approve_edit(self, path, diff, old=None, new=None):
        if self.meanwhile:
            self.meanwhile.pop()()
        return True


EDIT = ("replace_in_file", "x = 1", "x = 2")


@pytest.mark.parametrize("before, call, meanwhile", [
    (b"x = 1\n", EDIT, b"x = 1\nmine = 1\n"),
    (b"x = 1\n", EDIT, None),                       # deleted
    (None, ("write_file", "x = 2\n"), b"mine = 1\n"),   # created
])
def test_the_edit_is_refused_and_works_after_reading_again(tmp_path: Path, before, call, meanwhile):
    f = tmp_path / "a.txt"
    if before is not None:
        f.write_bytes(before)
    ws = agent.Workspace(tmp_path.resolve(), _Slow(lambda: f.unlink() if meanwhile is None else f.write_bytes(meanwhile)))
    out = getattr(ws, call[0])("a.txt", *call[1:])
    assert (f.read_bytes() if f.exists() else None) == meanwhile
    assert out.startswith("error: nothing written") and "a.txt" in out and not ws.undo
    if meanwhile and before:
        assert ws.replace_in_file("a.txt", "x = 1", "x = 2").startswith("updated")
        assert f.read_bytes() == b"x = 2\nmine = 1\n"


def test_line_endings_alone_are_no_change(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"x = 1\ny = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), _Slow(lambda: f.write_bytes(b"x = 1\r\ny = 1\r\n")))
    assert ws.replace_in_file("a.txt", "x = 1", "x = 2").startswith("updated")
    assert f.read_bytes() == b"x = 2\r\ny = 1\r\n"


@pytest.mark.parametrize("name, tracked", [("a.txt", True), ("new.txt", False)])
def test_the_first_edit_that_moves_into_a_worktree(tmp_path: Path, name, tracked):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "x")
    f = tmp_path / name
    f.write_text("x = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), _Slow(lambda: f.write_text("x = 1\nmine = 1\n")), use_worktree=True)
    out = ws.replace_in_file(name, "x = 1", "x = 2")
    assert f.read_text() == "x = 1\nmine = 1\n"
    if tracked:   # what you saved came along into the worktree
        assert out.startswith("error: nothing written") and (ws.root / name).read_text() == f.read_text()
        assert "worktree" in ws.replace_in_file(name, "x = 1", "x = 2")   # said once: with the edit that stays
        assert "worktree" not in ws.replace_in_file(name, "x = 2", "x = 3")
    else:         # an untracked file stays behind, so its copy there is new
        assert out.startswith("updated") and (ws.root / name).read_text() == "x = 2\n"


def test_a_whole_file_sent_again_does_not_replace_what_was_not_read(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_text("x = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), _Slow(lambda: f.write_text("mine = 1\n")))
    for _ in range(2):
        assert ws.write_file("a.txt", "x = 2\n").startswith("error: nothing written")
    assert "mine = 1" in ws.read_file("a.txt")
    assert ws.write_file("a.txt", "x = 2\nmine = 1\n").startswith("updated")


@pytest.mark.parametrize("new", ["x = (", "x = 3"])
def test_text_saved_during_the_check_of_an_edit_stays(tmp_path: Path, monkeypatch, new):
    f = tmp_path / "m.py"
    f.write_text("x = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), _Slow(lambda: None))
    after = edittx.EditCheck.after

    def slow(self, path, text, state):
        broke = after(self, path, text, state)
        f.write_text("x = 1\nmine = 1\n")
        return broke
    monkeypatch.setattr(edittx.EditCheck, "after", slow)
    out = ws.replace_in_file("m.py", "x = 1", new)
    assert out.startswith("updated") and "was changed during the check" in out
    assert ("not undone, but m.py no longer compiles" in out) == (new == "x = (")
    assert ws.write_file("m.py", "x = 2\n").startswith("error: nothing written")
    ws.read_file("m.py", 1, 1)   # a part of it is not enough
    assert ws.write_file("m.py", "x = 2\n").startswith("error: nothing written")
    assert f.read_text() == "x = 1\nmine = 1\n"
    ws.read_file("m.py")
    assert ws.write_file("m.py", "x = 2\n").startswith("updated")


def test_a_file_that_mentat_made_anew_is_its_own(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_text("x = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), _Slow(f.unlink))
    assert ws.replace_in_file("a.txt", "x = 1", "x = 2").startswith("error: nothing written")
    assert ws.write_file("a.txt", "x = 2\n").startswith("created")
    assert ws.write_file("a.txt", "x = 3\n").startswith("updated")
