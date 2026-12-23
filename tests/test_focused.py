"""#430 FOCUSED_DONE: focused tests after an edit; pre-existing failures found on base (HEAD in a throwaway
worktree) are left alone only when they are not the task's tests."""

from __future__ import annotations

import os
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


def test_focused_pytest_xdist_and_non_tty_deselection(tmp_path: Path, monkeypatch):
    (tmp_path / "pyproject.toml").write_text('[dependency-groups]\ndev = ["pytest>=8", "pytest-xdist>=3.6"]\n')
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "pytest-xdist"\n')
    venv_py = tmp_path / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    test_cli = tests_dir / "test_cli.py"
    ctrl_c_node = "tests/test_cli.py::test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session"
    test_cli.write_text("def test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session(): pass\n")

    captured: list[tuple[list[str], dict]] = []

    def _fake_run(cmd, **kwargs):
        captured.append((list(cmd), dict(kwargs)))
        return subprocess.CompletedProcess(
            cmd,
            returncode=0,
            stdout="PASSED tests/test_a.py::test_ok\n",
            stderr="",
        )

    monkeypatch.setattr(focused.subprocess, "run", _fake_run)

    def _run(args: list[str], *, skip_non_tty: bool = True) -> list[str]:
        captured.clear()
        res = focused.pytest(tmp_path, args, skip_non_tty=skip_non_tty)
        assert res.ok is True
        assert len(captured) == 1
        cmd, kwargs = captured[0]
        assert kwargs.get("stdin") is subprocess.DEVNULL
        return cmd

    def _deselected(cmd: list[str]) -> list[str]:
        return [cmd[i + 1] for i, tok in enumerate(cmd[:-1]) if tok == "--deselect"]

    # Full-suite run adds xdist flags and non-TTY ctrl-c deselection.
    cmd_full = _run(["--deselect", "tests/test_other.py::test_old"])
    assert ["-n", "auto", "--dist", "worksteal"] == cmd_full[cmd_full.index("-n"):cmd_full.index("-n") + 4]
    assert ctrl_c_node in _deselected(cmd_full)
    assert "tests/test_other.py::test_old" in _deselected(cmd_full)

    # Already-present ctrl-c node in args is not duplicated.
    cmd_already = _run(["--deselect", ctrl_c_node])
    assert cmd_already.count(ctrl_c_node) == 1
    assert _deselected(cmd_already) == [ctrl_c_node]

    # Multi-file run adds xdist flags but does not add the non-TTY --deselect node.
    cmd_multi = _run(["tests/test_a.py", "tests/test_b.py"])
    assert ["-n", "auto", "--dist", "worksteal"] == cmd_multi[cmd_multi.index("-n"):cmd_multi.index("-n") + 4]
    assert ctrl_c_node not in cmd_multi

    # Single-file run and node-id runs do not add -n or the non-TTY --deselect node.
    cmd_single = _run(["tests/test_a.py"])
    assert "-n" not in cmd_single and ctrl_c_node not in cmd_single

    cmd_nodes = _run(["tests/test_a.py::test_1", "tests/test_b.py::test_2"])
    assert "-n" not in cmd_nodes and ctrl_c_node not in cmd_nodes

    # skip_non_tty=False suppresses the non-TTY --deselect node while keeping xdist.
    cmd_tty_opt_out = _run(["--deselect", "tests/test_other.py::test_old"], skip_non_tty=False)
    assert "-n" in cmd_tty_opt_out and ctrl_c_node not in cmd_tty_opt_out

    # Explicit -n in args suppresses the extra -n / --dist worksteal while keeping non-TTY deselection.
    cmd_explicit_n = _run(["-n", "2"])
    assert cmd_explicit_n.count("-n") == 1
    assert cmd_explicit_n[cmd_explicit_n.index("-n") + 1] == "2"
    assert "--dist" not in cmd_explicit_n
    assert ctrl_c_node in _deselected(cmd_explicit_n)

    # Missing non-TTY test in tests/ suppresses the --deselect node.
    test_cli.write_text("def test_other(): pass\n")
    cmd_no_ctrl_c = _run(["--deselect", "tests/test_other.py::test_old"])
    assert "-n" in cmd_no_ctrl_c and ctrl_c_node not in cmd_no_ctrl_c

    # Without pytest-xdist declared in uv.lock / pyproject.toml, -n is not added.
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "pytest"\n')
    (tmp_path / "pyproject.toml").write_text('[dependency-groups]\ndev = ["pytest>=8"]\n')
    cmd_no_xdist = _run(["tests/test_a.py", "tests/test_b.py"])
    assert "-n" not in cmd_no_xdist and "--dist" not in cmd_no_xdist



def _cross_file_repo(root: Path) -> None:
    """mod.py's own test passes after the edit; tests/test_other.py also uses mod and breaks (#649 review)."""
    _repo(root)
    (root / "tests" / "test_other.py").write_text("from mod import add\n\n\ndef test_uses_add():\n"
                                                  "    assert add(1, 1) == 2\n")
    (root / "mod.py").write_text("def add(a, b):\n    return a + b\n")
    subprocess.run(["git", "commit", "-qam", "green base"], cwd=root, check=True)


def test_done_gate_full_run_catches_a_cross_file_break(tmp_path: Path, monkeypatch):
    """#649: per-reply checks are scoped to tests/test_mod.py; one full run at done still sees test_other break."""
    monkeypatch.delenv("MENTAT_DEADLINE", raising=False)
    _cross_file_repo(tmp_path)
    (tmp_path / "tests" / "test_mod.py").write_text("from mod import add\n\n\ndef test_add():\n"
                                                    "    assert add(2, 3) == 6\n")
    subprocess.run(["git", "commit", "-qam", "test wants 6"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a + b", "return a + b + 1")] + [{"role": "assistant", "content": "Done."}] * 6)
    a.chat = lambda: next(replies)
    a.run("add should return 6 for (2, 3)")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    assert any("tests/test_other.py::test_uses_add" in n for n in notes)   # sent back with the full-suite failure


def test_done_gate_skips_the_full_run_near_the_deadline(tmp_path: Path, monkeypatch):
    import time
    monkeypatch.setenv("MENTAT_DEADLINE", str(int(time.time() - 1)))
    _cross_file_repo(tmp_path)
    (tmp_path / "tests" / "test_mod.py").write_text("from mod import add\n\n\ndef test_add():\n"
                                                    "    assert add(2, 3) == 6\n")
    subprocess.run(["git", "commit", "-qam", "test wants 6"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("mod.py", "return a + b", "return a + b + 1"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("add should return 6 for (2, 3)") == "Done."
