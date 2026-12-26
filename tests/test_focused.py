"""#430: the done-gate leaves pre-existing failures, found on base (HEAD in a throwaway worktree), alone only when
they are not the task's tests."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import approvals, checks, facts, focused, worktree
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


def test_gate_skips_an_unrelated_pre_existing_failure(tmp_path: Path):
    _repo(tmp_path)
    a = _agent(tmp_path)
    replies = iter([_edit("mod.py", "return a - b", "return a + b"), {"role": "assistant", "content": "Fixed add."}])
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    assert out.startswith("Note: the full test suite passes apart from 1 test(s)") and "tests/test_other.py::test_old" in out
    assert out.endswith("Fixed add.")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    assert not any("ran the project's checks" in n for n in notes)   # the done-gate did not send it back
    assert "return a + b" in (tmp_path / "mod.py").read_text()


def test_half_finished_fix_is_not_accepted(tmp_path: Path):
    """test_add fails on base too, but it is the changed module's test and fails differently: never exempt."""
    _repo(tmp_path)
    a = _agent(tmp_path)
    replies = iter([_edit("mod.py", "return a - b", "return a * b")] + [{"role": "assistant", "content": "Done."}] * 5)
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    assert not out.startswith("Note:")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    assert any("ran the project's checks" in n for n in notes)   # the done-gate sent it back


def test_gate_exempts_multiple_pre_existing_failures_by_default(tmp_path: Path):
    """The done-gate exempts 2+ unrelated pre-existing failures (#528)."""
    _repo(tmp_path)
    (tmp_path / "tests" / "test_other.py").write_text(
        "def test_old1():\n    assert False, 'old1'\n\ndef test_old2():\n    assert False, 'old2'\n")
    subprocess.run(["git", "commit", "-qam", "two pre-existing failures"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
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
    replies = iter([_edit("mod.py", "return a + b", "return a + b + 1"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("add should return 6 for (2, 3)") == "Done."


def test_the_same_failure_with_another_temporary_folder():
    a = f"OSError: [Errno 22] lchown {tempfile.gettempdir()}/tmp.a1B2/tmp: invalid argument"   # mentat's sandbox has its own
    assert focused.same_failure(a, a.replace("a1B2", "Zz9")) and not focused.same_failure(None, a)
    assert focused.same_failure("AssertionError: the restore of the newest ru...", "AssertionError: the restore of the newest run fa...")
    clock = "assert (348.387029838 - 348.376811757) < 0.002"   # differs in every run
    assert focused.same_failure(clock, "assert (12.34448686 - 9.334273756) < 0.002")
    assert focused.same_failure("assert (348.387029838 - 348.3...", "assert (12.34448686 - 9.334273756) < ...")
    assert not focused.same_failure(clock, clock.replace("0.002", "2")) and not focused.same_failure("assert 1.5 == 2", "assert 1.7 == 2")
    for x, y in (("AssertionError: wrong total here: 12...", "AssertionError: wrong total here: 15..."),
                 ("assert 100.12345678901 == 2...", "assert 0.500000 == 'something else entirely'"),
                 ("assert 3 == 5", "assert 4 == 5"), ("", a), ("assert 'api/v1' == 1", "assert 'api/v3' == 1"),
                 ("No such file: 'src/a/prompt.md'", "No such file: 'node_modules/x.js'")):
        assert not focused.same_failure(x, y), (x, y)


def test_the_workers_own_commit_is_the_change_not_the_base(tmp_path: Path):
    """The worker commits its broken edit before the done-gate runs: that failure is its own, on every commit since."""
    _repo(tmp_path)
    git = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    (tmp_path / "tests" / "test_other.py").write_text("def test_new():\n    from mod import add\n    assert add(1, 1) == 0\n")
    git("commit", "-qam", "start")
    start = git("rev-parse", "HEAD")
    (tmp_path / "mod.py").write_text("def add(a, b):\n    return a * b\n")
    git("commit", "-qam", "the worker's edit")
    assert focused.diff_files(tmp_path) == [] and focused.diff_files(tmp_path, start) == ["mod.py"]
    assert focused.on_base(tmp_path, ["tests/test_other.py"]).ok is False
    assert focused.on_base(tmp_path, ["tests/test_other.py"], start).ok is True
    fail = "FAILED tests/test_other.py::test_new - assert 1 == 0"
    a = _agent(tmp_path)
    a.ws.worktree = worktree.Worktree(tmp_path, "", start, tmp_path)
    assert focused.Focused("t").gate(a, [("pytest", fail)], lambda _: None) == [("pytest", fail)]


@pytest.mark.skipif(not approvals.sandbox_ready(), reason="needs bubblewrap")
def test_a_test_that_fails_only_in_the_sandbox_is_not_the_changes_fault(tmp_path: Path, monkeypatch):
    """#311: the check ran in the write sandbox, its comparison on base outside it, so the change got the blame."""
    _repo(tmp_path)
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    monkeypatch.setenv("OUTSIDE", str(outside))  # so the sandbox shows it
    (tmp_path / "mod.py").write_text("def add(a, b):\n    return a + b\n")
    body = f"import os\ndef test_old():\n    assert os.access({str(outside)!r}, os.W_OK), 'can not write'\n"
    (tmp_path / "tests" / "test_other.py").write_text(body)
    subprocess.run(["git", "commit", "-qam", "needs a folder outside the project"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
    boxed = [True]

    def approve(command):
        a.ui.sandbox = [tmp_path] if boxed.pop() else None
        return True

    a.ui.approve_command = approve
    cmd = f"{sys.executable} -m pytest -q -x"
    out = checks.run(a.ws, "pytest", cmd)
    assert "can not write" in out and a.ws.check_zones == [tmp_path]
    trips = []
    assert focused.Focused("t").gate(a, [("pytest", out)], trips.append) == [] and trips == ["pre_existing_skipped"]
    a.ws.check_zones, trips[:] = None, []   # compared outside, as before #311, it isn't an old failure
    assert focused.Focused("t").gate(a, [("pytest", out)], trips.append) == [] and trips == ["crowded_skipped"]
    # A blocked write asks, and the run outside the sandbox is the one that counts.
    (tmp_path / "tests" / "test_other.py").write_text(f"def test_old():\n    open({str(outside / 'x')!r}, 'w')\n")
    boxed[:] = [False, True]
    assert checks.passed(checks.run(a.ws, "pytest", cmd)) and a.ws.check_zones is None and not boxed


def test_the_rerun_has_the_projects_python_and_a_writable_cache(tmp_path: Path, monkeypatch):
    """#311: 19 tests failed only in this re-run, on the system's python3 and on a cache folder in read-only /tmp."""
    seen = []
    monkeypatch.setattr(focused.edittx, "python_cmd", lambda root: ["/proj/.venv/bin/python"])
    monkeypatch.setattr("mentat.approvals.sandbox_argv", lambda cmd, zones, cwd, **k: ["box", cmd])
    monkeypatch.setattr(focused.subprocess, "run", lambda cmd, **k: seen.append((cmd, k["env"])) or SimpleNamespace(
        returncode=1, stdout="PASSED tests/test_a.py::test_b[one two]\n", stderr=""))
    run = focused.pytest(tmp_path, ["tests/test_a.py"], zones=[tmp_path])
    (cmd, env), = seen
    assert env["PATH"].split(os.pathsep)[0] == "/proj/.venv/bin" and cmd[1].startswith('PYTHONPYCACHEPREFIX="$TMPDIR/')
    assert run.ok is False and run.passed == {"tests/test_a.py::test_b[one two]"}   # exit code 1: something failed
    assert focused.parse("FAILED tests/test_a.py::test_b[x - y] - assert 1 == 2").failed == {"tests/test_a.py::test_b[x - y]": "assert 1 == 2"}


def _fix_add(root: Path, older: str, addopts: str = "", more: str = "def test_fine():\n    pass\n") -> tuple[str, bool]:
    """The final message after mentat fixed add(), and whether a failed check sent it back. test_old failed before the task."""
    _repo(root)
    (root / "tests/test_mod.py").unlink()
    (root / "tests/test_other.py").write_text(f"from mod import add\n\n\n{TEST_OTHER}\n\n{older}")
    (root / "tests/test_zlast.py").write_text(more)
    (root / "pytest.ini").write_text(f"[pytest]\naddopts = {addopts}\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "tests"], cwd=root, check=True)
    a = _agent(root)
    replies = iter([_edit("mod.py", "return a - b", "return a + b")] + [{"role": "assistant", "content": "Fixed add."}] * 6)
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    return out, any("ran the project's checks" in str(m["content"]) for m in a.messages if m.get("role") == "user")


@pytest.mark.parametrize("name", ["test_older", "test_old_too"])
def test_a_new_failure_next_to_the_old_one_is_seen(tmp_path, name):
    out, sent_back = _fix_add(tmp_path, f"def {name}():\n    assert add(3, 3) == 0\n")
    assert sent_back and not out.startswith("Note:")


def test_only_the_old_failure_is_still_left_out(tmp_path):
    out, sent_back = _fix_add(tmp_path, "def test_older():\n    assert add(3, 0) == 3\n")
    assert not sent_back and out.startswith("Note: the full test suite passes apart from 1 test(s)") and "::test_old." in out


def test_a_failure_the_summary_does_not_name_is_not_ignored(tmp_path: Path):
    (tmp_path / "test_x.py").write_text("def test_old():\n    assert False, 'old'\n")
    assert focused.pytest(tmp_path, []).unseen is False
    (tmp_path / "test_y.py").write_text("import nothing_there\n")   # its line has no "::"
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --continue-on-collection-errors\n")
    assert focused.pytest(tmp_path, []).unseen is True


@pytest.mark.parametrize("addopts, more", [
    ("-x", "from mod import add\n\n\ndef test_new():\n    assert add(3, 3) == 0\n"),   # the project stops at the first failure
    ("--continue-on-collection-errors", "from mod import add\n\nassert add(3, 3) == 0\n"),   # an error with no test name
])
def test_what_fails_beside_the_old_failure_is_seen_with_the_projects_own_options(tmp_path: Path, addopts, more):
    out, sent_back = _fix_add(tmp_path, "", addopts, more)
    assert sent_back and not out.startswith("Note:")


SLOW = "import time\n\n\ndef test_fast():\n    start = time.monotonic()\n    time.sleep(.01)\n    assert time.monotonic() - start < 0.002\n"


def test_one_old_failure_does_not_keep_another_from_being_left_out(tmp_path, monkeypatch):
    monkeypatch.setenv("CI", "1")   # pytest doesn't cut the message
    asked = []
    on_base = focused.on_base
    monkeypatch.setattr(focused, "on_base", lambda root, args, *a: asked.append(args) or on_base(root, args, *a))
    out, sent_back = _fix_add(tmp_path, "", "", SLOW)
    assert not sent_back and out.startswith("Note: the full test suite passes apart from 2 test(s)")
    assert sorted(t for args in asked for t in args) == ["tests/test_other.py::test_old", "tests/test_zlast.py::test_fast"]


def test_a_new_failure_is_sent_back_without_the_old_one(tmp_path, monkeypatch):
    _repo(tmp_path)
    (tmp_path / "tests/test_zlast.py").write_text("from mod import add\n\n\ndef test_new():\n    assert add(3, 3) == 0\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "tests"], cwd=tmp_path, check=True)
    a = _agent(tmp_path)
    done = {"role": "assistant", "content": "Fixed add."}
    replies = iter([_edit("mod.py", "return a - b", "return a + b"), done, _edit("mod.py", "return a + b", "return b + a")] + [done] * 6)
    a.chat = lambda: next(replies)
    asked = []
    on_base = focused.on_base
    monkeypatch.setattr(focused, "on_base", lambda root, args, *b: asked.append(args) or on_base(root, args, *b))
    a.run("change it")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user" and "ran the project's checks" in str(m["content"])]
    assert len(notes) == 2 and all("FAILED tests/test_zlast.py::test_new - assert 6 == 0" in n for n in notes)
    assert all("Leave these alone, they failed the same way before your change: tests/test_other.py::test_old" in n for n in notes)
    assert not any("FAILED tests/test_other.py" in n for n in notes)
    assert sum("tests/test_other.py::test_old" in args for args in asked) == 1   # base is asked once a task


def test_a_full_run_without_a_result_does_not_blame_the_old_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(focused, "pytest", lambda *a, **k: focused.Run(ok=None))   # out of time
    monkeypatch.setattr(focused, "on_base", lambda *a: focused.Run(ok=False, failed={"tests/test_old.py::test_x": "boom"}))
    _repo(tmp_path)
    [(label, said)] = focused.Focused("t").gate(_agent(tmp_path), [("pytest", "FAILED tests/test_old.py::test_x - boom")], lambda _: None)
    assert "no clear result" in said and "FAILED" not in said and said.endswith("before your change: tests/test_old.py::test_x")


LEAK = "import sys\n\n\ndef test_leaves_something():\n    sys.left_behind = True\n"
CROWD = "import sys\n\n\ndef test_alone():\n    assert not hasattr(sys, 'left_behind')\n"


def _crowd_repo(root: Path, files: dict[str, str], old: bool = False):
    """A project with these test files committed, and an agent whose first reply fixes add()."""
    _repo(root)
    if not old:
        (root / "tests/test_other.py").unlink()
    for name, text in files.items():
        (root / "tests" / name).write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "tests"], cwd=root, check=True)
    a = _agent(root)
    replies = iter([_edit("mod.py", "return a - b", "return a + b")] + [{"role": "assistant", "content": "Fixed add."}] * 6)
    a.chat = lambda: next(replies)
    return a


def _notes(a) -> list[str]:
    return [str(m["content"]) for m in a.messages if m.get("role") == "user" and "ran the project's checks" in str(m["content"])]


@pytest.mark.parametrize("old", [False, True])
def test_a_test_that_fails_only_beside_others_is_not_sent_back(tmp_path, old):
    a = _crowd_repo(tmp_path, {"test_p1.py": LEAK, "test_p2.py": CROWD}, old)
    out = a.run("add() subtracts; make it add")
    assert not _notes(a) and out.endswith("Fixed add.")
    assert out.startswith("Note: 1 test(s) failed when the whole suite ran") and "tests/test_p2.py::test_alone" in out
    assert ("test_other.py::test_old" in out) is old
    detail = next(x["detail"] for x in reversed(a.actions) if x["what"] == "check: pytest")
    assert detail.startswith("all but 1 failed in the full run")   # the report cuts it after 40 characters
    got = facts.gather(tmp_path, a.actions, a.ws.undo, [])
    assert facts.unbacked("All tests pass.", got) == "some tests failed in the full run (see Checks)"


def test_a_far_test_the_change_breaks_is_sent_back_without_the_crowded_one(tmp_path):
    far = "from mod import add\n\n\ndef test_far():\n    assert add(3, 3) == 0\n"
    a = _crowd_repo(tmp_path, {"test_p1.py": LEAK, "test_p2.py": CROWD, "test_p3.py": far}, old=True)
    a.run("add() subtracts; make it add")
    note = _notes(a)[0]
    assert "FAILED tests/test_p3.py::test_far" in note and "FAILED tests/test_p2.py" not in note
    assert "passed when run again without the rest of the suite: tests/test_p2.py::test_alone" in note


def test_what_the_changes_own_test_leaves_behind_is_sent_back(tmp_path):
    a = _crowd_repo(tmp_path, {"test_a.py": CROWD})
    mine = TEST_MOD + "\n\ndef test_new():\n    import sys\n    sys.left_behind = True\n"
    done = {"role": "assistant", "content": "Fixed add."}
    edits = [_edit("mod.py", "return a - b", "return a + b"),
             _edit("tests/test_mod.py", TEST_MOD.strip(), mine.strip())]
    replies = iter([*edits] + [done] * 6)
    a.chat = lambda: next(replies)
    (tmp_path / "tests/test_a.py").rename(tmp_path / "tests/test_z.py")   # after the change's own tests in the full run
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "moved"], cwd=tmp_path, check=True)
    a.run("add() subtracts; make it add")
    assert _notes(a) and "FAILED tests/test_z.py::test_alone" in _notes(a)[0]


def test_a_second_run_without_a_result_blames_as_before(tmp_path, monkeypatch):
    _repo(tmp_path)
    monkeypatch.setattr(focused, "pytest", lambda *a, **k: focused.Run(ok=None))
    monkeypatch.setattr(focused, "on_base", lambda *a: focused.Run(ok=True))
    said = "FAILED tests/test_p2.py::test_alone - boom"
    assert focused.Focused("t").gate(_agent(tmp_path), [("pytest", said)], lambda _: None) == [("pytest", said)]


def test_a_far_test_that_breaks_while_it_cleans_up_is_sent_back(tmp_path):
    far = ("import pytest\nfrom mod import add\n\n\n@pytest.fixture\ndef thing():\n    yield\n    assert add(3, 3) == 0\n\n\n"
           "def test_far(thing):\n    pass\n")   # pytest names it as passed and as an error
    a = _crowd_repo(tmp_path, {"test_p3.py": far})
    a.run("add() subtracts; make it add")
    assert "test_p3.py::test_far" in _notes(a)[0]
