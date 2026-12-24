"""The "edit" event: the panel hears of each edit once it is on disk and checked, so it can show the change live."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mentat import agent
from test_agent import FakeUI
from test_edittx import CALC, _project


class EventUI(FakeUI):
    def __init__(self) -> None:
        super().__init__()
        self.auto_edit = True
        self.events: list[dict] = []

    def emit(self, ev: dict) -> None:
        self.events.append(ev)

    def edits(self) -> list[dict]:
        return [e for e in self.events if e["type"] == "edit"]


def _ws(root: Path, worktree: bool = False) -> tuple[agent.Workspace, EventUI]:
    ui = EventUI()
    ws = agent.Agent(root, "m", ui, enable_mcp=False).ws
    ws.use_worktree = worktree
    return ws, ui


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv("MENTAT_EDIT_CHECK", raising=False)


def test_an_edit_and_a_new_file(tmp_path):
    ws, ui = _ws(tmp_path)
    (tmp_path / "a.txt").write_text("one\ntwo\nthree")   # no newline at the end: still counted right
    ws.replace_in_file("a.txt", "three", "3\n4")
    ws.write_file("b.txt", "x\ny\n")
    first, second = ui.edits()
    assert first == {"type": "edit", "path": "a.txt", "file": str(tmp_path / "a.txt"), "old": "one\ntwo\nthree",
                     "created": False, "undone": False, "line": 3, "added": 2, "removed": 1}
    assert (second["created"], second["old"], second["line"], second["added"], second["removed"]) == (True, "", 1, 2, 0)


def test_counts_at_the_edges_of_a_file(tmp_path):
    ws, ui = _ws(tmp_path)
    ws.write_file("a.txt", "x")
    ws.write_file("a.txt", "x\ny\x0cz\nlast\n")
    ws.replace_in_file("a.txt", "last\n", "")
    assert [(e["line"], e["added"], e["removed"]) for e in ui.edits()] == [(1, 1, 0), (2, 2, 0), (3, 0, 1)]


def test_no_event_without_a_change(tmp_path):
    ws, ui = _ws(tmp_path)
    ui.approve_edit = lambda *a, **k: False
    ws.write_file("a.txt", "x\n")
    assert not (tmp_path / "a.txt").exists() and ui.edits() == []


def test_an_edit_the_check_undid_says_so_once(tmp_path):
    ws, ui = _ws(_project(tmp_path))
    out = ws.replace_in_file("pkg/calc.py", "    return a + b", "  return a + b\n      oops")
    assert "REVERTED" in out and (tmp_path / "pkg/calc.py").read_text() == CALC
    assert [(e["path"], e["undone"]) for e in ui.edits()] == [("pkg/calc.py", True)]


def test_a_new_file_the_check_undid_is_gone(tmp_path):
    ws, ui = _ws(_project(tmp_path))
    ws.write_file("pkg/new.py", "def f(:\n")
    (ev,) = ui.edits()
    assert ev["created"] and ev["undone"] and not Path(ev["file"]).exists()


def test_the_file_is_the_one_in_the_worktree(tmp_path):
    (tmp_path / "a.txt").write_text("one\n")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", *cmd], cwd=tmp_path, check=True)
    ws, ui = _ws(tmp_path, worktree=True)
    ws.replace_in_file("a.txt", "one", "two")
    (ev,) = ui.edits()
    assert ev["path"] == "a.txt" and Path(ev["file"]) != tmp_path / "a.txt" and Path(ev["file"]).read_text() == "two\n"
    assert (tmp_path / "a.txt").read_text() == "one\n"
