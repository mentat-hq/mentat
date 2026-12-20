"""#430 FOCUSED_DONE: focused tests after an edit; pre-existing failures found on base (HEAD in a throwaway
worktree) are left alone only when they are not the task's tests."""

from __future__ import annotations

import subprocess
from pathlib import Path

from mentat import focused
from test_checks import _agent, _edit

MOD = "def add(a, b):\n    return a - b\n"
TEST_MOD = "from mod import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
TEST_OTHER = "def test_old():\n    assert False, 'broken before the task'\n"


def _repo(root: Path) -> None:
    (root / "mod.py").write_text(MOD)
    (root / "tests").mkdir()
    (root / "tests" / "test_mod.py").write_text(TEST_MOD)
    (root / "tests" / "test_other.py").write_text(TEST_OTHER)
    (root / "conftest.py").write_text("import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n")
    (root / ".gitignore").write_text("__pycache__/\n.mentat/\n")
    for c in (["init", "-q"], ["config", "user.email", "t@local"], ["config", "user.name", "t"],
              ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *c], cwd=root, check=True)


def test_test_files_maps_modules_and_keeps_changed_tests(tmp_path: Path):
    (tmp_path / "tests").mkdir()
    for n in ("test_mod.py", "test_other.py"):
        (tmp_path / "tests" / n).write_text("")
    got = focused.test_files(tmp_path, ["src/pkg/mod.py", "tests/test_other.py", "rail.css", "src/none.py"])
    assert got == ["tests/test_mod.py", "tests/test_other.py"]


def test_parse_reads_the_short_summary():
    out = ("exit code 1\nPASSED tests/a.py::test_ok\nFAILED tests/a.py::test_add - assert -1 == 5\n"
           "ERROR tests/t.py::test_x[a-1] - boom\n1 failed")
    run = focused.parse(out)
    assert run.ok is False and run.passed == {"tests/a.py::test_ok"}
    assert run.failed == {"tests/a.py::test_add": "assert -1 == 5", "tests/t.py::test_x[a-1]": "boom"}
    assert focused.parse("exit code 4\nERROR: file not found").ok is None


def test_on_base_runs_head_without_touching_the_working_tree(tmp_path: Path):
    _repo(tmp_path)
    (tmp_path / "mod.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "scratch.txt").write_text("untracked")
    base = focused.on_base(tmp_path, ["tests/test_mod.py"])
    assert base.failed == {"tests/test_mod.py::test_add": "assert -1 == 5"}   # HEAD's a - b, not the edit
    assert "a + b" in (tmp_path / "mod.py").read_text() and (tmp_path / "scratch.txt").is_file()
    wts = subprocess.run(["git", "worktree", "list"], cwd=tmp_path, capture_output=True, text=True).stdout
    assert len(wts.splitlines()) == 1


def test_switch_offers_done_and_gate_skips_an_unrelated_pre_existing_failure(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_FOCUSED_DONE", "1")
    _repo(tmp_path)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a - b", "return a + b"), {"role": "assistant", "content": "Fixed add."}])
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    assert out.startswith("Note: the full test suite passes apart from 1 test(s)") and "tests/test_other.py::test_old" in out
    assert out.endswith("Fixed add.")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    assert any("tests/test_mod.py::test_add failed before your change and pass now" in n for n in notes)
    assert not any("ran the project's checks" in n for n in notes)   # the done-gate did not send it back
    assert "return a + b" in (tmp_path / "mod.py").read_text()


def test_half_finished_fix_is_not_accepted(tmp_path: Path, monkeypatch):
    """test_add fails on base too, but it is the changed module's test and fails differently: never exempt."""
    monkeypatch.setenv("MENTAT_FOCUSED_DONE", "1")
    _repo(tmp_path)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a - b", "return a * b")] + [{"role": "assistant", "content": "Done."}] * 5)
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    assert not out.startswith("Note:")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    assert any("ran the project's checks" in n for n in notes)   # the done-gate sent it back
    fail = next(n for n in notes if "Focused tests for your change" in n)
    assert "FAIL: tests/test_mod.py::test_add." in fail and "same way" not in fail
    assert not any("finish now" in n or "stop editing" in n for n in notes)


def test_off_by_default_runs_no_focused_tests(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("MENTAT_FOCUSED_DONE", raising=False)
    _repo(tmp_path)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a - b", "return a + b")] + [{"role": "assistant", "content": "Fixed."}] * 5)
    a.chat = lambda: next(replies)
    a.run("fix add")
    assert not any("Focused tests" in str(m.get("content")) for m in a.messages)


def test_gate_exempts_multiple_pre_existing_failures_by_default(tmp_path: Path, monkeypatch):
    """Even with MENTAT_FOCUSED_DONE off, the done-gate exempts 2+ unrelated pre-existing failures (#528)."""
    monkeypatch.delenv("MENTAT_FOCUSED_DONE", raising=False)
    _repo(tmp_path)
    (tmp_path / "tests" / "test_other.py").write_text(
        "def test_old1():\n    assert False, 'old1'\n\ndef test_old2():\n    assert False, 'old2'\n")
    subprocess.run(["git", "commit", "-qam", "two pre-existing failures"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a - b", "return a + b"), {"role": "assistant", "content": "Fixed add."}])
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    assert out.startswith("Note: the full test suite passes apart from 2 test(s)")
    assert "tests/test_other.py::test_old1" in out and "tests/test_other.py::test_old2" in out
    assert out.endswith("Fixed add.")
