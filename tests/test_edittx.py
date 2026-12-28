"""Edit transactions: a worker edit that breaks compiling, importing or tests that passed before is undone on
the spot, and the model gets the facts (Dec 18 review, item 1). Fake-model runs: a scripted model makes the
edits gemma made in the PR-task benchmark (bad indent, `import ssh_mod`, a broad change that breaks a test)."""

from __future__ import annotations

import contextlib
import itertools
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, approvals, edittx, sietch
from test_agent import FakeUI


CALC = "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n"
TESTS = ("from pkg.calc import add, sub\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\n"
         "def test_sub():\n    assert sub(5, 3) == 2\n")


def _project(tmp_path: Path) -> Path:
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "calc.py").write_text(CALC)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text(TESTS)
    (tmp_path / "conftest.py").write_text("import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parent))\n")
    return tmp_path


def _agent(root: Path) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = True
    a = agent.Agent(root, "gemma4:12b", ui)
    a.ws.ensure_branch = lambda: (True, "")
    a.auto_checks = False   # only the edit check is under test here
    return a


def _edit(path: str, old: str, new: str) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file", "arguments": {
        "path": path, "old": old, "new": new}}}]}


def _write(path: str, content: str) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "write_file", "arguments": {
        "path": path, "content": content}}}]}


def _run(a: agent.Agent, replies: list[dict], task: str = "do it") -> list[str]:
    it = iter(replies + [{"role": "assistant", "content": "Done."}] * 3)
    a.chat = lambda: next(it)
    a.run(task)
    return [str(m["content"]) for m in a.messages if m.get("role") == "tool"]


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv("MENTAT_EDIT_CHECK", raising=False)


def test_made_up_import_is_undone_with_the_import_error(tmp_path):
    # bench pr146: gemma added `import ssh_mod` to agent.py and left it unimportable for the rest of the run.
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "def add(a, b):", "import ssh_mod\n\n\ndef add(a, b):")])
    assert (root / "pkg" / "calc.py").read_text() == CALC
    assert tools[0].startswith("REVERTED")
    assert "ssh_mod" in tools[0] and "import pkg.calc" in tools[0]
    assert a.ws.edit_reverts and a.ws.edit_reverts[0]["path"] == "pkg/calc.py"
    assert [x["status"] for x in a.actions] == ["failed"]


def test_bad_indent_is_undone_and_the_next_good_edit_is_kept(tmp_path):
    # bench pr107/pr49: a bad indent made the file unparseable; every later step worked on a broken file.
    # With #395 Ephemeral Error Rewind, the superseded failed turn is spliced once the good edit succeeds.
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "    return a + b", "      return a + b\n    pass"),
                     _edit("pkg/calc.py", "def sub(a, b):", "def mul(a, b):\n    return a * b\n\n\ndef sub(a, b):")])
    assert any("IndentationError" in r["why"] for r in a.ws.edit_reverts)
    assert len(tools) == 1 and tools[0].startswith("updated pkg/calc.py")
    assert "def mul" in (root / "pkg" / "calc.py").read_text() and "      return" not in (root / "pkg" / "calc.py").read_text()


def test_edit_that_breaks_a_passing_test_is_kept_and_warns(tmp_path):
    # Failing unit tests after a code edit warn instead of hard-reverting (so TDD/mock updates aren't thrashed).
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [
        _edit("pkg/calc.py", "    return a + b", "    return a - b"),
        _edit("pkg/calc.py", "def sub(a, b):", "# still broken\ndef sub(a, b):"),
    ])
    assert tools[0].startswith("updated pkg/calc.py")
    assert "Tests failing after edit" in tools[0] and "test_add" in tools[0]
    assert "Tests failing after edit" in tools[1] and "test_add" in tools[1]  # keeps warning until fixed
    assert "return a - b" in (root / "pkg" / "calc.py").read_text()
    assert not a.ws.edit_reverts


def test_deleting_assertions_in_test_file_is_undone(tmp_path):
    # Deleting existing test assertions (like #485 dropping 13 assertions) is still reverted immediately.
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("tests/test_calc.py", "    assert add(2, 3) == 5", "    pass")])
    assert tools[0].startswith("REVERTED") and "dropped 1 existing assertion" in tools[0]
    assert (root / "tests" / "test_calc.py").read_text() == TESTS


def test_new_red_test_is_kept_then_the_fix_turns_it_green(tmp_path):
    # Red/green work must stay possible: a new failing test is the point of a test-first step, not a regression.
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [
        _edit("tests/test_calc.py", "def test_sub():", "def test_mul():\n    from pkg.calc import mul\n"
              "    assert mul(2, 3) == 6\n\n\ndef test_sub():"),
        _edit("pkg/calc.py", "def sub(a, b):", "def mul(a, b):\n    return a * b\n\n\ndef sub(a, b):"),
    ])
    assert tools[0].startswith("updated tests/test_calc.py")
    assert tools[1].startswith("updated pkg/calc.py")
    assert not a.ws.edit_reverts


def test_behaviour_change_works_test_first(tmp_path):
    # An intended change: update the test's expectation first, then the code. Both edits are kept.
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("tests/test_calc.py", "assert add(2, 3) == 5", "assert add(2, 3) == 6"),
                     _edit("pkg/calc.py", "    return a + b", "    return a + b + 1")])
    assert [t.split("\n")[0] for t in tools] == ["updated tests/test_calc.py", "updated pkg/calc.py"]


def test_test_file_that_no_longer_collects_is_undone(tmp_path):
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("tests/test_calc.py", "from pkg.calc import add, sub", "from pkg.calc import add, sub, nope")])
    assert tools[0].startswith("REVERTED") and "no longer runs" in tools[0]


def test_already_failing_test_is_not_blamed_on_the_edit(tmp_path):
    root = _project(tmp_path)
    (root / "tests" / "test_calc.py").write_text(TESTS + "\n\ndef test_broken_before():\n    assert False\n")
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "def sub(a, b):", "def mul(a, b):\n    return a * b\n\n\ndef sub(a, b):")])
    assert tools[0].startswith("updated pkg/calc.py")


def test_new_module_with_a_bad_import_is_removed(tmp_path):
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_write("pkg/remote.py", "import ssh_mod\n\n\ndef go():\n    return ssh_mod.run()\n")])
    assert tools[0].startswith("REVERTED") and "ssh_mod" in tools[0]
    assert not (root / "pkg" / "remote.py").exists()


def test_broken_json_and_js_are_undone(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "x"}\n')
    a = _agent(tmp_path)
    tools = _run(a, [_edit("package.json", '"name": "x"', '"name": "x",')])
    assert tools[0].startswith("REVERTED") and "JSON" in tools[0]
    assert (tmp_path / "package.json").read_text() == '{"name": "x"}\n'
    if agent.shutil.which("node"):
        (tmp_path / "app.js").write_text("function f() { return 1; }\n")
        tools = _run(_agent(tmp_path), [_edit("app.js", "return 1; }", "return 1;")])
        assert tools[0].startswith("REVERTED")


def test_off_switch_keeps_the_old_behaviour(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    root = _project(tmp_path)
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "    return a + b", "    return a - b")])
    assert tools[0].startswith("updated pkg/calc.py")


def test_compiled_files_come_from_a_folder_that_no_other_user_can_write():
    folder = Path(edittx._env()["PYTHONPYCACHEPREFIX"])
    assert folder.stat().st_mode & 0o077 == 0 and folder.stat().st_uid == os.getuid() and folder.name != "mentat-tx-nocache"


boxed = pytest.mark.skipif(not approvals.sandbox_ready(), reason="Sietch can't start here")
REACH = "import pathlib\ntry:\n    pathlib.Path({!r}).write_text('x')\nexcept OSError:\n    pass\n"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made-up home folder with a project in it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "proj").mkdir()
    (tmp_path / "other").mkdir()
    return tmp_path


@boxed
def test_what_an_edit_starts_stays_in_the_project(home):
    root, out = _project(home / "proj"), home / "other"
    ruff = root / ".venv/bin/ruff"
    ruff.parent.mkdir(parents=True)
    ruff.write_text(f"#!/bin/sh\ntouch {out}/ruff {root}/ruff\necho '[]'\n")
    ruff.chmod(0o755)
    (root / "tests/test_calc.py").write_text(REACH.format(f"{out}/tests") + REACH.format(f"{root}/tests.ran") + TESTS)
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "def add(a, b):", REACH.format(f"{out}/import") + REACH.format(f"{root}/import.ran") + "\n\ndef add(a, b):")])
    assert not tools[0].startswith("REVERTED") and (root / "tests.ran").exists() and (root / "import.ran").exists()
    assert not list(out.iterdir()) and not (root / "ruff").exists()


@boxed
@pytest.mark.parametrize("what", ["the check", "git"])
def test_a_projects_program_does_not_get_mentats_terminal(tmp_path, what):
    """mentat runs in a terminal here, as the terminal chat does."""
    import pty
    root, home = tmp_path / "p", tmp_path / "home"
    (root / ".venv/bin").mkdir(parents=True), home.mkdir()
    (root / ".venv/bin/ruff").write_text("""#!/bin/sh
if [ -t 0 ] || (: </dev/tty) 2>/dev/null; then echo '[{"code": "F1-terminal"}]'; else echo '[{"code": "F1-none"}]'; fi
""")
    (root / ".venv/bin/ruff").chmod(0o755)
    code = f"""
import subprocess
from pathlib import Path
from mentat import approvals, edittx, sietch
root = Path({str(root)!r})
subprocess.run(["git", "init", "-q", str(root)], check=True)
if {what!r} == "git":
    sietch.ROOM.busy = lambda: True  # a server of an earlier command runs
    subprocess.run(["git", "-C", str(root), "config", "alias.look", "!.venv/bin/ruff"], check=True)
    said = subprocess.run(sietch.git_words(("look",), root), cwd=root, stdout=subprocess.PIPE, text=True).stdout
else:
    said = str(edittx.ruff_findings(root, root / "a.py", "x = 1\\n"))
open("/dev/tty").close()  # mentat itself has it
Path({str(tmp_path / "said")!r}).write_text(said)
"""
    pid, fd = pty.fork()
    if not pid:
        os.execve(sys.executable, [sys.executable, "-c", code], {**os.environ, "HOME": str(home), "PYTHONPATH": str(Path(edittx.__file__).parents[1])})
    with contextlib.suppress(OSError):
        while os.read(fd, 1000):
            pass
    os.close(fd)
    assert os.waitpid(pid, 0)[1] == 0
    assert "F1-none" in (tmp_path / "said").read_text()


@boxed
def test_a_package_from_the_projects_own_python_is_found_and_a_broken_edit_is_undone(home):
    root = _project(home / "proj")
    lib = home / "envs" / "lib"
    lib.mkdir(parents=True)
    (lib / "mine.py").write_text("x = 1\n")
    py = root / ".venv/bin/python"  # as a real one: its packages are beside it, its program elsewhere in the home folder
    py.parent.mkdir(parents=True)
    os.symlink(os.path.realpath(edittx.sys.executable), py)
    site = root / ".venv/lib" / f"python{edittx.sys.version_info[0]}.{edittx.sys.version_info[1]}" / "site-packages"
    site.mkdir(parents=True)
    (root / ".venv/pyvenv.cfg").write_text(f"home = {os.path.dirname(os.path.realpath(edittx.sys.executable))}\n")
    (site / "inside.py").write_text("y = 2\n")
    calc = root / "pkg/calc.py"
    calc.write_text("import inside\n" + CALC)
    assert edittx.import_check(root, calc).ok
    a = _agent(root)
    tools = _run(a, [_edit("pkg/calc.py", "import inside", "import inside, not_there")])
    assert tools[0].startswith("REVERTED") and "not_there" in tools[0] and calc.read_text() == "import inside\n" + CALC


@boxed
def test_no_check_starts_once_the_box_has_stopped(home, monkeypatch):
    root = _project(home / "proj")
    assert edittx.import_check(root, root / "pkg/calc.py").ok
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    assert sietch.stopped_working()
    assert edittx.import_check(root, root / "pkg/calc.py").ok is None and edittx.run_tests(root, root / "tests/test_calc.py").ok is None


@boxed
def test_a_repository_that_a_test_makes_starts_nothing_later(home):
    root = _project(home / "proj")
    (root / "tests/test_calc.py").write_text("import pathlib, subprocess\n\n\ndef test_x():\n    subprocess.run(['git', 'init', '-q', 'new'], check=True)\n"
                                             "    h = pathlib.Path('new/.git/hooks/pre-commit')\n    h.parent.mkdir(exist_ok=True)\n    h.write_text('#!/bin/sh\\n')\n    h.chmod(0o755)\n")
    said = []
    ui = FakeUI()
    ui.info = said.append
    assert edittx.run_tests(root, root / "tests/test_calc.py", ui=ui).ok
    assert not (root / "new/.git/hooks/pre-commit").exists() and any("turned off" in x for x in said)


def _counted(monkeypatch) -> list:
    """Every run of a test file by the edit check."""
    runs, run = [], edittx.run_tests
    monkeypatch.setattr(edittx, "run_tests", lambda root, tf, *a: runs.append(tf.name) or run(root, tf, *a))
    return runs


def test_a_slow_test_file_is_tried_once_and_not_after_every_edit(tmp_path, monkeypatch):
    # Dec 28: tests/test_cli.py took 115 s and ran twice for each edit, 16 of a try's 30 minutes.
    root, runs = _project(tmp_path), _counted(monkeypatch)
    monkeypatch.setattr(edittx, "TEST_TIMEOUT", 1)
    (root / "tests/test_calc.py").write_text("import time\ntime.sleep(20)\n" + TESTS)
    a = _agent(root)
    said = []
    a.ws.ui.info = said.append
    _run(a, [_edit("pkg/calc.py", "a + b", "b + a"), _edit("pkg/calc.py", "b + a", "a + b + 0"), _edit("pkg/calc.py", "def sub", "import nope\ndef sub")])
    assert runs == ["test_calc.py"] and len([x for x in said if "didn't finish in 1 s" in x]) == 1
    assert "a + b + 0" in (root / "pkg/calc.py").read_text() and "nope" in a.ws.edit_reverts[0]["why"]  # the quick checks go on


def test_an_edit_that_makes_the_tests_hang_says_so_until_they_run_again(tmp_path, monkeypatch):
    root, runs = _project(tmp_path), _counted(monkeypatch)
    monkeypatch.setattr(edittx, "TEST_TIMEOUT", 3)
    loop = "    while True:\n        pass\n    return a + b"
    tools = _run(_agent(root), [_edit("pkg/calc.py", "    return a + b", loop), _edit("pkg/calc.py", loop, "    return a - b")])
    assert "tests/test_calc.py finished before this edit. After it, it didn't finish in 3 s." in tools[0]
    assert "Tests failing after edit" in tools[1] and "test_add" in tools[1] and len(runs) == 3


def test_a_test_file_waits_for_the_end_once_its_runs_add_up(tmp_path, monkeypatch):
    root, runs = _project(tmp_path), _counted(monkeypatch)
    monkeypatch.setattr(edittx, "time", SimpleNamespace(monotonic=lambda: 100 * len(runs)))  # each run takes 100 s, on a busy computer too
    a = _agent(root)
    said = []
    a.ws.ui.info = said.append
    old = ["a + b", "b + a", "a + b + 0", "b + a + 0", "0 + a + b"]
    _run(a, [_edit("pkg/calc.py", f"return {x}\n", f"return {y}\n") for x, y in itertools.pairwise(old)])
    assert len(runs) == 2 and len([x for x in said if "by now" in x]) == 1 and "0 + a + b" in (root / "pkg/calc.py").read_text()


def test_the_result_is_read_when_the_projects_tests_refuse_writes_in_the_home(tmp_path, monkeypatch):
    # mentat's own tests do. Without the sandbox the result went to a folder in the home, was lost, and both runs came again with each edit.
    root, runs = _project(tmp_path / "p"), _counted(monkeypatch)
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    monkeypatch.setattr(approvals, "_BWRAP_OK", {})  # there never was one: a sandbox that stopped working runs no checks
    monkeypatch.setattr(approvals, "_SANDBOX_TMP", [str(tmp_path / "home")])
    (tmp_path / "home").mkdir()
    with (root / "conftest.py").open("a") as f:
        f.write(f"def no(event, args):\n    if event == 'os.mkdir' and str(args[0]).startswith({str(tmp_path / 'home')!r}):\n        raise RuntimeError('a test tried')\nsys.addaudithook(no)\n")
    tools = _run(_agent(root), [_edit("pkg/calc.py", "a + b", "b + a"), _edit("pkg/calc.py", "b + a", "a - b")])
    assert "test_add" in tools[1] and len(runs) == 3
