"""An edit keeps the file's own line endings: a one-line edit used to turn a whole Windows file into LF."""

import random
import subprocess
from pathlib import Path

import pytest

from mentat import agent, lineends

CRLF = b"x = 1\r\ny = 5\r\nz = 6\r\n"


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=[], auto_edit=True, color=False)

    def approve_edit(self, path, diff, old=None, new=None):
        assert old is None or "\r" not in diff + old + new   # the card shows text, not endings
        return True


def _ws(root: Path, **kw) -> agent.Workspace:
    return agent.Workspace(root.resolve(), _UI(), **kw)


@pytest.mark.parametrize("call, want", [
    (("replace_in_file", "x = 1", "x = 99"), b"x = 99\r\ny = 5\r\nz = 6\r\n"),
    (("replace_in_file", "x = 1\ny = 5", "x = 2\nw = 3\ny = 5"), b"x = 2\r\nw = 3\r\ny = 5\r\nz = 6\r\n"),
    (("replace_in_file", "  y = 5  ", "y = 7"), b"x = 1\r\ny = 7\r\nz = 6\r\n"),   # found by its trimmed line
    (("replace_in_file", "y = 5", "y = 7\r\nw = 3"), b"x = 1\r\ny = 7\r\nw = 3\r\nz = 6\r\n"),   # never \r\r\n
    (("replace_lines", 2, 2, "y = 5", "y = 7"), b"x = 1\r\ny = 7\r\nz = 6\r\n"),
    (("append_file", "w = 3\n"), CRLF + b"w = 3\r\n"),
    (("write_file", "a = 1\nb = 2\n"), b"a = 1\r\nb = 2\r\n"),
    (("write_file", ""), b""),
])
def test_every_edit_tool_keeps_windows_endings_and_undo_is_exact(tmp_path: Path, call, want):
    f = tmp_path / "a.txt"
    f.write_bytes(CRLF)
    ws = _ws(tmp_path)
    assert getattr(ws, call[0])("a.txt", *call[1:]).startswith("updated")
    assert f.read_bytes() == want
    ws.undo_last()
    assert f.read_bytes() == CRLF


def test_files_without_windows_endings_are_written_as_before(tmp_path: Path):
    ws = _ws(tmp_path)
    ws.write_file("new.txt", "a\nb\n")
    assert (tmp_path / "new.txt").read_bytes() == b"a\nb\n"
    ws.write_file("new.bat", "a\r\nb\r\n")   # asked for, so kept
    assert (tmp_path / "new.bat").read_bytes() == b"a\r\nb\r\n"
    ws.replace_in_file("new.txt", "b", "c\r\nd")   # a stray one from the model
    assert (tmp_path / "new.txt").read_bytes() == b"a\nc\nd\n"


def test_two_edits_undone_one_by_one_in_a_file_with_mixed_endings(tmp_path: Path):
    was = b"a\r\nb\nc\r\nd\ne"
    f = tmp_path / "a.txt"
    f.write_bytes(was)
    ws = _ws(tmp_path)
    ws.replace_in_file("a.txt", "c", "C\nC2")
    assert f.read_bytes() == b"a\r\nb\nC\r\nC2\r\nd\ne"
    ws.replace_in_file("a.txt", "b\nC\nC2\nd", "x")
    assert f.read_bytes() == b"a\r\nx\ne"
    ws.undo_last()
    assert f.read_bytes() == b"a\r\nb\nC\r\nC2\r\nd\ne"
    ws.undo_last()
    assert f.read_bytes() == was


def test_an_edit_that_breaks_the_file_is_put_back_exactly(tmp_path: Path):
    f = tmp_path / "a.py"
    f.write_bytes(CRLF)
    assert _ws(tmp_path).replace_in_file("a.py", "y = 5", "y = (").startswith("REVERTED")
    assert f.read_bytes() == CRLF


@pytest.mark.parametrize("home, committed", [(CRLF, CRLF), (CRLF, CRLF.replace(b"\r", b""))])
def test_in_a_worktree_the_endings_git_checked_out_count(tmp_path: Path, home, committed):
    """Windows git with autocrlf leaves CRLF in the person's folder while the commit, and so the worktree, has LF."""
    def git(*a, cwd=tmp_path):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout
    git("init", "-q", "-b", "main")
    f = tmp_path / "a.txt"
    f.write_bytes(committed)
    git("add", ".")
    git("commit", "-qm", "x")
    if home != committed:
        git("config", "core.autocrlf", "true")
        f.unlink()
        git("checkout", "a.txt")
        git("config", "core.autocrlf", "false")
        git("update-index", "--assume-unchanged", "a.txt")
    assert f.read_bytes() == home
    ws = _ws(tmp_path, use_worktree=True)
    assert ws.replace_in_file("a.txt", "x = 1", "x = 99").startswith("updated")
    assert ws.root != tmp_path.resolve() and f.read_bytes() == home
    assert (ws.root / "a.txt").read_bytes() == committed.replace(b"x = 1", b"x = 99")
    assert git("diff", "--numstat", cwd=ws.root).split() == ["1", "1", "a.txt"]


def test_only_the_changed_lines_can_get_another_ending():
    assert lineends.keep("a\r\nb\nc\r\n", "a\nc\n") == "a\r\nc\r\n"   # a deleted line takes its own ending along
    rnd = random.Random(7)
    for _ in range(3000):
        pieces = [f"line {n}" + rnd.choice(["\r\n", "\n", "\r"]) for n in range(rnd.randint(0, 6))]
        end = rnd.choice(["", "z"])
        raw = "".join(pieces) + end
        assert lineends.keep(raw, lineends.plain(raw)) == raw
        i = rnd.randint(0, len(pieces))
        j = rnd.randint(i, len(pieces))
        top, tail = "".join(pieces[:i]), "".join(pieces[j:]) + end
        new = lineends.plain(top) + "".join(f"new {k}\n" for k in range(rnd.randint(0, 3))) + lineends.plain(tail)
        got = lineends.keep(raw, new)
        assert lineends.plain(got) == new and got.startswith(top) and got.endswith(tail)
