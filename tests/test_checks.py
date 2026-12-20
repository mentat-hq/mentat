"""Verify and repair (#75): checks run after edits, failures go back to the model, 3 tries max."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, checks
from test_agent import FakeUI


def _agent(tmp_path: Path) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = True
    a = agent.Agent(tmp_path, "gemma4:12b", ui, enable_mcp=False)
    a.ws.ensure_branch = lambda: (True, "")
    return a


def _edit(path: str, old: str, new: str) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file", "arguments": {
        "path": path, "old": old, "new": new}}}]}


def test_detect_finds_checks_without_setup(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.js").write_text("let x = 1;\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")
    found = dict(checks.detect(tmp_path, ["a.py", "b.js", "gone.py"]))
    assert found["python syntax"] == "python3 -m py_compile a.py"
    assert found["pytest"] == "python3 -m pytest -q -x"
    assert any(k.startswith("node --check") for k in found) or not checks.shutil.which("node")
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "checks").write_text("# mine\nmake check\n")
    assert checks.detect(tmp_path, ["a.py"]) == [("make", "make check")]


def test_failing_check_is_repaired(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")  # these break syntax on purpose to reach the end-of-run checks
    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    replies = iter([
        _edit("a.py", "x = 1", "x = (1"),        # breaks syntax
        {"role": "assistant", "content": "Done."},
        _edit("a.py", "x = (1", "x = 2"),        # repair after the automatic note
        {"role": "assistant", "content": "Fixed."},
    ])
    a.chat = lambda: next(replies)
    out = a.run("set x to 2")
    assert out == "Fixed."
    notes = [m["content"] for m in a.messages if m.get("role") == "user" and "ran the project's checks" in str(m.get("content"))]
    assert len(notes) == 1 and "--- python syntax ---" in notes[0]
    checks_run = [x for x in a.actions if x["what"] == "check: python syntax"]
    assert [x["status"] for x in checks_run] == ["failed", "ok"]


def test_gives_up_after_three_tries(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")  # these break syntax on purpose to reach the end-of-run checks
    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    seq = [_edit("a.py", "x = 1", "x = (1"), {"role": "assistant", "content": "Done."}]
    for i in range(checks.MAX_TRIES):
        seq += [_edit("a.py", "x = (" + ("1" * (i + 1)), "x = (" + ("1" * (i + 2))), {"role": "assistant", "content": "Done."}]
    replies = iter(seq)
    a.chat = lambda: next(replies)
    out = a.run("set x")
    assert out.startswith("NOT finished: checks still fail after 3 repair tries (python syntax).")


def test_no_checks_when_disabled_or_nothing_changed(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")  # these break syntax on purpose to reach the end-of-run checks
    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    a.auto_checks = False
    replies = iter([_edit("a.py", "x = 1", "x = (1"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("break it") == "Done."
    b = _agent(tmp_path)
    b.chat = lambda: {"role": "assistant", "content": "Just an answer."}
    assert b.run("what is x?") == "Just an answer." and not b.actions


def test_detect_scoped_narrows_pytest_to_nearest_tests(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_text("y = 2\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")
    scoped = dict(checks.detect(tmp_path, ["a.py"], scoped=True))
    assert scoped["pytest"] == "python3 -m pytest -q -x tests/test_a.py"
    fallback = dict(checks.detect(tmp_path, ["b.py"], scoped=True))
    assert fallback["pytest"] == "python3 -m pytest -q -x"


def test_detect_uses_xdist_only_for_multifile_when_declared(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text('[dependency-groups]\ndev = ["pytest>=8", "pytest-xdist>=3.6"]\n')
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_text("y = 2\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a(): assert True\n")
    (tmp_path / "tests" / "test_b.py").write_text("def test_b(): assert True\n")
    # Without uv.lock, bare python3 -m pytest must not pass -n auto
    assert "-n auto" not in dict(checks.detect(tmp_path, ["a.py"]))["pytest"]
    # With uv.lock locking pytest-xdist, multi-file and full runs parallelize; single-file stays sequential
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "pytest-xdist"\n')
    if checks.shutil.which("uv"):
        assert "-n auto --dist worksteal" in dict(checks.detect(tmp_path, ["a.py"]))["pytest"]
        assert "-n auto" not in dict(checks.detect(tmp_path, ["a.py"], scoped=True))["pytest"]
        assert "-n auto --dist worksteal" in dict(checks.detect(tmp_path, ["a.py", "b.py"], scoped=True))["pytest"]
