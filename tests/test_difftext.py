"""Diffs the person and the model read, also of files without a final newline (#884)."""

import subprocess
from pathlib import Path

import pytest

from mentat import agent, difftext, workspace

MARK = "\\ No newline at end of file"


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=[], auto_edit=True, color=False)
        self.diffs = []

    def approve_edit(self, path, diff, old=None, new=None):
        self.diffs.append(diff)
        return True


def test_the_card_and_the_run_diff_get_whole_lines(tmp_path: Path):
    f = tmp_path / "f.txt"
    f.write_text("a\nb")
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    assert ws.replace_in_file("f.txt", "b", "c").startswith("updated")
    want = ["@@ -1,2 +1,2 @@", " a", "-b", MARK, "+c", MARK]
    assert ws.ui.diffs[0].splitlines()[2:] == want
    assert workspace.diff_from_undo(tmp_path.resolve(), ws.undo).splitlines()[2:] == want


@pytest.mark.parametrize("old, new", [("a\nb", "a\nc"), ("a\nb", "a\nb\n"), ("a\nb\n", "a\nb"), ("a\nb", "a\nb\nc\n"),
                                      ("a\r\nb", "a\r\nc"), ("a\x0cb\nc", "a\x0cd\nc"), ("a\n", "b\n"), ("a", "")])
def test_it_is_what_git_writes(tmp_path: Path, old, new):
    (tmp_path / "old").write_bytes(old.encode())
    (tmp_path / "new").write_bytes(new.encode())
    git = subprocess.run(["git", "diff", "--no-index", "--no-color", "old", "new"], cwd=tmp_path, capture_output=True).stdout.decode()
    ours = difftext.unified(old, new, "f")
    assert ours.split("\n")[3:] == git[git.index("\n@@") + 1:].split("\n")[1:]
