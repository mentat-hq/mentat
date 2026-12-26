"""Verify and repair (#75): checks run after edits, failures go back to the model, 3 tries max."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from mentat import agent, checks, facts, focused
from test_agent import FakeUI


def _agent(tmp_path: Path) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = True
    a = agent.Agent(tmp_path, "gemma4:12b", ui)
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


def test_detect_deselects_non_tty_ctrl_c_on_full_suite_only(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "cli.py").write_text("y = 2\n")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_a.py").write_text("def test_a(): assert True\n")
    (tests_dir / "test_cli.py").write_text(
        "def test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session():\n    assert True\n"
    )
    deselect = "--deselect tests/test_cli.py::test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session"

    full = dict(checks.detect(tmp_path, ["a.py"]))["pytest"]
    assert deselect in full

    assert deselect not in dict(checks.detect(tmp_path, ["cli.py"]))["pytest"]
    assert deselect not in dict(checks.detect(tmp_path, ["tests/test_cli.py"]))["pytest"]

    scoped = dict(checks.detect(tmp_path, ["a.py"], scoped=True))["pytest"]
    assert "tests/test_a.py" in scoped
    assert deselect not in scoped


def _git_init_commit(root: Path) -> None:
    import subprocess

    def _run(*args: str) -> None:
        subprocess.run(
            ["git", *args],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )

    _run("init")
    _run("config", "user.name", "Test User")
    _run("config", "user.email", "test@example.com")
    _run("add", ".")
    _run("commit", "-m", "init")


def test_verify_exports_catches_class_method_and_prefixed_misplacement(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    foo = pkg / "foo.py"
    (pkg / "other.py").write_text("def bar(x):\n    return x\n")

    # Misplaced on a class instead of module top-level.
    foo.write_text("class Foo:\n    def bar(self, x):\n        return x\n")
    fails = checks.verify_exports(tmp_path, "Add `foo.bar(x)` helper", ["src/pkg/foo.py"])
    assert len(fails) == 1
    assert fails[0][0] == "module exports"
    assert "found on class Foo instead" in fails[0][1]

    # Misplaced class constant on a class instead of module top-level.
    foo.write_text("class Foo:\n    STUCK_EDITS = 10\n")
    fails_const = checks.verify_exports(tmp_path, "Add `foo.STUCK_EDITS = 10`", ["src/pkg/foo.py"])
    assert len(fails_const) == 1
    assert fails_const[0][0] == "module exports"
    assert "found on class Foo instead" in fails_const[0][1]

    # Misplaced as prefixed `foo_bar` instead of `bar`.
    foo.write_text("def foo_bar(x):\n    return x\n")
    fails2 = checks.verify_exports(tmp_path, "Add `foo.bar(x)` helper", ["src/pkg/foo.py"])
    assert len(fails2) == 1
    assert "found `foo_bar` instead" in fails2[0][1]

    # Passes when defined at module top-level or re-exported via import.
    foo.write_text("def bar(x):\n    return x\n")
    assert checks.verify_exports(tmp_path, "Add `foo.bar(x)` helper", ["src/pkg/foo.py"]) == []

    foo.write_text("from .other import bar\n")
    assert checks.verify_exports(tmp_path, "Add `foo.bar(x)` helper", ["src/pkg/foo.py"]) == []


def test_verify_exports_skips_existing_class_method_in_git_head(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    foo = pkg / "foo.py"
    foo.write_text("class Foo:\n    def existing(self):\n        return 1\n")
    _git_init_commit(tmp_path)

    # Edit foo.py; referring to an existing class method committed at HEAD must not trigger.
    foo.write_text("class Foo:\n    def existing(self):\n        return 2\n")
    assert checks.verify_exports(tmp_path, "Update `foo.existing()` behavior", ["src/pkg/foo.py"]) == []


def test_verify_exports_skips_when_nothing_changed_or_stdlib_ref(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "foo.py").write_text("x = 1\n")

    assert checks.verify_exports(tmp_path, "Add `foo.bar(x)`", []) == []
    assert checks.verify_exports(
        tmp_path,
        "Use `os.path`, `self.foo`, and edit `foo.py`",
        ["src/pkg/foo.py"],
    ) == []


def test_verify_exports_catches_missing_reexport_on_other_module(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "foo.py").write_text("x = 1\n")
    (pkg / "other.py").write_text("y = 1\n")
    _git_init_commit(tmp_path)

    # Worker only edits other.py and forgets to export `foo.new_fn` (not in HEAD:src/pkg/foo.py).
    (pkg / "other.py").write_text("def new_fn():\n    return 2\n")
    fails = checks.verify_exports(tmp_path, "Expose `foo.new_fn`", ["src/pkg/other.py"])
    assert len(fails) == 1
    assert fails[0][0] == "module exports"
    assert "src/pkg/foo.py" in fails[0][1]
    assert "`new_fn`" in fails[0][1]


def test_verify_exports_false_positive_guards(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "facts.py").write_text("x = 1\n")
    (pkg / "agent.py").write_text("class Agent:\n    def run(self):\n        return self.peer_ctx\n")
    (pkg / "worktree.py").write_text(
        "from dataclasses import dataclass\n\n@dataclass\nclass Worktree:\n    name: str\n"
    )
    (pkg / "foo.py").write_text("def old_fn():\n    return 1\n")
    _git_init_commit(tmp_path)

    # 1. External/dict/attribute refs without misplacement evidence must not trigger.
    (pkg / "facts.py").write_text("x = 2\n")
    (pkg / "agent.py").write_text("class Agent:\n    def run(self):\n        return self.peer_ctx\n\n    def step(self):\n        return 1\n")
    assert checks.verify_exports(
        tmp_path,
        "Use `vscode.commands`, `facts.get`, and `agent.peer_ctx`",
        ["src/pkg/facts.py", "src/pkg/agent.py"],
    ) == []

    # 2. Removed symbol and negated symbol must not trigger, while affirmative refs in the same
    #    sentence ("replace it with `foo.new_fn`", "Remove unused imports and add `foo.bar`",
    #    "Never mutate ... when implementing `foo.bar`", "Add `foo.bar`. Do not call `foo.bar` ...") survive.
    (pkg / "foo.py").write_text("class Foo:\n    def bar(self):\n        return 1\n")
    assert checks.verify_exports(
        tmp_path,
        "Remove `foo.old_fn` and do not add `foo.bar`",
        ["src/pkg/foo.py"],
    ) == []
    assert checks._extract_affirmative_refs("Remove `foo.old_fn` and replace it with `foo.new_fn`.") == [
        (None, "foo", "new_fn")
    ]
    assert checks._extract_affirmative_refs("Remove unused imports and add `foo.bar(x)`.") == [
        (None, "foo", "bar")
    ]
    assert checks._extract_affirmative_refs("Never mutate state in place when implementing `foo.bar()`.") == [
        (None, "foo", "bar")
    ]
    assert checks._extract_affirmative_refs("Add `foo.bar(x)`. Do not call `foo.bar(x)` on empty input.") == [
        (None, "foo", "bar")
    ]

    # 3. Lowercase @dataclass AnnAssign field must not trigger.
    (pkg / "worktree.py").write_text(
        "from dataclasses import dataclass\n\n@dataclass\nclass Worktree:\n    name: str\n    locked: bool = False\n"
    )
    assert checks.verify_exports(
        tmp_path,
        "Track `worktree.locked` flag",
        ["src/pkg/worktree.py"],
    ) == []


def test_verify_exports_worktree_checkpoint_undo_brief_and_type_checking(tmp_path: Path):
    import subprocess

    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    foo = pkg / "foo.py"
    other = pkg / "other.py"
    orig_foo = "x = 1\n"
    foo.write_text(orig_foo)
    other.write_text("def bar():\n    return 1\n")
    _git_init_commit(tmp_path)

    # Simulate worktree checkpoint: buggy class method is ALREADY committed to HEAD,
    # while agent.ws.undo still holds pre-task source.
    foo.write_text("class Foo:\n    def bar(self):\n        return 1\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "checkpoint"], cwd=tmp_path, check=True, capture_output=True)

    a = _agent(tmp_path)
    a.checkpoints.append((1, 0))
    a.ws.undo.append((foo, orig_foo))
    fails = checks.verify_exports(tmp_path, "Add `foo.bar()` helper", ["src/pkg/foo.py"], agent=a)
    assert len(fails) == 1
    assert "found on class Foo instead" in fails[0][1]
    assert [x["status"] for x in a.actions if x["what"] == "check: module exports"] == ["failed"]

    # Orchestrator brief mentioning `foo.bar` only in notes/located block must be ignored,
    # and passing after a previous failure records status="ok" in agent.actions.
    brief = (
        "Original request:\nClean up formatting\n\n"
        "Orchestrator notes:\nDo check `foo.bar()`\n\n"
        "Located code & tests (verified on disk before Turn 1):\n- symbol `foo.bar`:"
    )
    assert checks.verify_exports(tmp_path, brief, ["src/pkg/foo.py"], agent=a) == []
    assert [x["status"] for x in a.actions if x["what"] == "check: module exports"] == ["failed", "ok"]

    # `if TYPE_CHECKING: from .other import bar` must still fail as missing runtime export.
    foo.write_text("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from .other import bar\n")
    fails_tc = checks.verify_exports(tmp_path, "Export `foo.bar`", ["src/pkg/foo.py"], agent=a)
    assert len(fails_tc) == 1
    assert "TYPE_CHECKING" in fails_tc[0][1]


def test_done_gate_short_circuits_verify_exports_before_run_checks(tmp_path: Path, monkeypatch):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "foo.py").write_text("x = 1\n")
    _git_init_commit(tmp_path)

    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    a = _agent(tmp_path)

    run_checks_calls: list[list[str]] = []

    def _fake_run_checks(changed: list[str]) -> list[tuple[str, str]]:
        run_checks_calls.append(list(changed))
        return []

    a._run_checks = _fake_run_checks

    bad_src = "class Foo:\n    def bar(self):\n        return 1\n"
    good_src = "def bar():\n    return 1\n"
    replies = iter([
        _edit("src/pkg/foo.py", "x = 1\n", bad_src),
        {"role": "assistant", "content": "Done."},
        _edit("src/pkg/foo.py", bad_src, good_src),
        {"role": "assistant", "content": "Fixed."},
    ])
    a.chat = lambda: next(replies)

    out = a.run("Add `foo.bar()` helper")
    assert out == "Fixed."
    assert len(run_checks_calls) == 1
    export_actions = [x["status"] for x in a.actions if x["what"] == "check: module exports"]
    assert export_actions == ["failed", "ok"]


def test_done_gate_no_edit_after_export_fail_still_runs_checks(tmp_path: Path, monkeypatch):
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "foo.py").write_text("x = 1\n")
    _git_init_commit(tmp_path)

    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    a = _agent(tmp_path)

    run_checks_calls: list[list[str]] = []

    def _fake_run_checks(changed: list[str]) -> list[tuple[str, str]]:
        run_checks_calls.append(list(changed))
        return []

    a._run_checks = _fake_run_checks

    bad_src = "class Foo:\n    def bar(self):\n        return 1\n"
    replies = [
        _edit("src/pkg/foo.py", "x = 1\n", bad_src),
        {"role": "assistant", "content": "Done."},
        {"role": "assistant", "content": "Done anyway."},
    ]
    turn = 0

    def _chat() -> dict:
        nonlocal turn
        if turn == 2:
            assert run_checks_calls == []
        reply = replies[turn]
        turn += 1
        return reply

    a.chat = _chat

    out = a.run("Add `foo.bar()` helper")
    assert out == "Done anyway."
    assert len(run_checks_calls) == 1
    export_actions = [x["status"] for x in a.actions if x["what"] == "check: module exports"]
    assert export_actions == ["failed"]





def _venv(home: Path, says: str = "2 passed in 0.01s", code: int = 0) -> None:
    """A fake .venv whose python3 answers for pytest and says which code it was told to import."""
    (home / ".venv" / "bin").mkdir(parents=True)
    pkg = home / ".venv" / "lib" / "python3.12" / "site-packages" / "pytest"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    exe = home / ".venv" / "bin" / "python3"
    exe.write_text(f'#!/bin/sh\necho "venv python, PYTHONPATH=$PYTHONPATH"\necho "{says}"\nexit {code}\n')
    exe.chmod(0o755)


def test_pytest_check_uses_the_projects_venv_and_only_the_check_does(tmp_path: Path):
    """#827: pytest lived only in .venv; the bare python3 gave a false failure that the model tried to fix."""
    _venv(tmp_path)
    a = _agent(tmp_path)
    asked = []
    a.ui.approve_command = lambda c: not asked.append(c)
    out = checks.run(a.ws, "pytest", "python3 -m pytest -q -x")
    assert out.startswith("exit code 0") and "venv python" in out
    assert asked == ["python3 -m pytest -q -x"] and a.ws.check_env == {}   # the allowlisted command, unchanged
    assert "venv python" not in a.ws.run_command("python3 -c 'print(1)'")   # the model's own commands: as before


def test_the_venv_goes_in_front_of_the_projects_own_direnv_path(tmp_path: Path):
    _venv(tmp_path)
    (tmp_path / ".venv" / "bin" / "python3").write_text('#!/bin/sh\necho "PATH=$PATH KEEP=$KEEP"\n')
    a = _agent(tmp_path)
    a.ws.access = SimpleNamespace(mask=lambda s: s, saw_envs=lambda c: None, direnv_env=lambda: {"PATH": "/nix/tools:/usr/bin:/bin", "KEEP": "1"})
    out = checks.run(a.ws, "pytest", "python3 -m pytest -q -x")
    assert f"PATH={tmp_path}/.venv/bin:/nix/tools:/usr/bin:/bin KEEP=1" in out


def test_a_worktree_borrows_the_checkouts_venv_but_tests_its_own_code(tmp_path: Path):
    home, wt = tmp_path / "home", tmp_path / "wt"
    (wt / "src").mkdir(parents=True)
    _venv(home)
    a = _agent(wt)
    a.ws.home = home
    out = checks.run(a.ws, "pytest", "python3 -m pytest -q -x")
    assert f"PYTHONPATH={wt / 'src'}:{wt}" in out


def test_a_missing_pytest_is_not_a_failure_for_the_model(tmp_path: Path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")
    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    say = {"out": "exit code 1\n/usr/bin/python3: No module named pytest"}
    a.ws.run_command = lambda cmd, timeout=None: say["out"] if "pytest" in cmd else "exit code 0\n"
    assert a._run_checks(["a.py"]) == []
    last = a.actions[-1]
    assert (last["what"], last["status"]) == ("check: pytest", "declined") and "isn't installed" in last["detail"]
    got = facts.gather(tmp_path, a.actions)
    assert "`pytest` NOT RUN (pytest isn't installed for this project)" in facts.bullets(got)[-1]   # said, not hidden
    assert facts.unbacked("All tests pass.", got) == "the tests did not run (see Checks)"
    own = got | {"checks": got["checks"] | {".venv/bin/python -m pytest": (True, "2 passed")}}
    assert facts.unbacked("All tests pass.", own) == ""   # the model's own passing run still counts
    for out in ("E   ModuleNotFoundError: No module named pytest", "python3: No module named pytest\n1 failed in 0.02s"):
        say["out"] = "exit code 1\n" + out   # a test's own output is still a failure
        assert [f[0] for f in a._run_checks(["a.py"])] == ["pytest"]
    say["out"] = "exit code 2\nerror: Failed to spawn: `pytest`\n  Caused by: No such file"   # the same in a uv project
    assert a._run_checks(["a.py"]) == []


SLOW = ("TIMED OUT after 300 seconds: mentat killed the command and every process it started. It may not have finished."
        "\nLast output:\n......................s.... [ 45%]\n..F........E....... [ 92%]")


def _pr_run(tmp_path, monkeypatch, all_tests: str, scoped: str = "exit code 0\n1 passed in 0.1s"):
    """An agent that edits a.py and says it is done; test_a.py answers `scoped`, the run of all tests `all_tests`."""
    (tmp_path / "tests").mkdir()
    for name in ("a", "b"):
        (tmp_path / f"{name}.py").write_text("x = 1\n")
        (tmp_path / "tests" / f"test_{name}.py").write_text(f"import {name}\ndef test():\n    assert {name}.x\n")
    _git_init_commit(tmp_path)
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    a, ran = _agent(tmp_path), []

    def run_command(cmd, timeout=None):
        if "pytest" not in cmd:
            return "exit code 0\n"
        ran.append(cmd)
        out = scoped if "test_a.py" in cmd else all_tests
        if not out.startswith("TIMED OUT"):
            a.ws.tests_ok_at = len(a.ws.undo) if checks.passed(out) else None
        return out

    a.ws.run_command = run_command
    replies = iter([_edit("a.py", "x = 1\n", "x = 2\n"), {"role": "assistant", "content": "Fixed. All tests pass."},
                    {"role": "assistant", "content": "Again."}, {"role": "assistant", "content": "Again."},
                    {"role": "assistant", "content": "Again."}])
    a.chat = lambda: next(replies)
    return a, ran, a.run("Set x to 2 in a.py")


def test_a_full_run_that_only_ran_out_of_time_does_not_send_the_worker_back(tmp_path: Path, monkeypatch):
    """#311: the fix, its tests and the PR were done after 4 minutes; "some FAILED" kept the worker busy until Stop."""
    a, ran, out = _pr_run(tmp_path, monkeypatch, SLOW)
    assert out == "Fixed. All tests pass." and len(ran) == 2   # its own tests, then all of them, and no second round
    got = facts.gather(tmp_path, a.actions, a.ws.undo)
    said = facts.report(out, got)
    assert "`all of pytest` NOT FINISHED (timed out after 300 seconds, 1 failed and 1 had errors in its last output)" in said
    assert "`pytest` passed" in said and "FAILED" not in said
    assert facts.unbacked("All tests pass.", got) == "the run of all tests did not finish (see Checks)"
    assert facts.unbacked("The tests for a.py pass.", got) == ""


def test_a_run_that_names_its_failure_or_the_changes_own_hanging_test_still_goes_back(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(focused, "on_base", lambda *a: focused.Run(ok=True))
    monkeypatch.setattr(focused, "pytest", lambda *a, **k: focused.Run(ok=False, failed={"tests/test_b.py::test": "assert 0"}))   # still fails
    _, _, out = _pr_run(tmp_path, monkeypatch, "FAILED (exit code 1)\nFAILED tests/test_b.py::test - assert 0")
    assert out == "Again."   # it was sent back once
    named = tmp_path / "named"
    named.mkdir()
    _, _, out = _pr_run(named, monkeypatch, SLOW + "\nFAILED tests/test_b.py::test - assert 0")
    assert out == "Again."
    sub = tmp_path / "hang"
    sub.mkdir()
    _, _, out = _pr_run(sub, monkeypatch, SLOW, scoped=SLOW)   # nothing has passed: it may be the edit that hangs
    assert out == "Again."


def test_only_the_timed_out_run_of_all_tests_is_left(tmp_path: Path):
    a = _agent(tmp_path)
    a.ws.tests_ok_at = 0
    fails = [("mypy", SLOW), ("pytest", "FAILED (exit code 1)"), ("npm test", SLOW), ("pytest", SLOW)]
    ran = [{"what": "check: pytest", "status": "timed out"}, {"what": "check: pytest", "status": "ok"}]
    assert checks.leave_unfinished(a.ws, ran, fails) == fails[:2]
    assert [x["status"] for x in ran] == ["unfinished", "ok"]
    a.ws.tests_ok_at = None
    assert checks.leave_unfinished(a.ws, [], fails) == fails
