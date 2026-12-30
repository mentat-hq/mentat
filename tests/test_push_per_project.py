"""Several projects in one chat: each one is tested, pushed and gets its pull request by itself."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import checks, links, localise
from test_project_worktrees import made, ws   # noqa: F401 - fixtures
from test_projects import _agent, _git, _repo

PR = 'gh pr create --title "Add a total to the orders" --label no-issue --body "The total was missing. It is now shown.\n\n- run.py: adds it\n- run.py: whole cents"'


@pytest.fixture
def two(ws, tmp_path: Path, monkeypatch):   # noqa: F811
    """The workspace with an edit in both projects, each with a remote. gh and pytest are stand-ins that say where they ran."""
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in (("gh", 'pwd -P; [ "$4" ] && cat "$6"'), ("pytest", "echo '1 passed in 0.1s'")):
        (tools / name).write_text(f"#!/bin/sh\n{body}\n")
        (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    for real in (tmp_path / "work" / "etl", tmp_path / "play" / "frontend"):
        bare = tmp_path / f"{real.name}.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        _git(real, "remote", "add", "origin", str(bare))
        _git(real, "push", "-q", "origin", "main")
    ws.write_file("etl/run.py", "x = 2\n")
    ws.write_file("frontend/src/main.js", "let x = 2\n")
    return ws


def _commit(ws, *names: str) -> None:   # noqa: F811
    for n in names:
        _git(ws.root / n, "commit", "-qam", "Add a total")


def test_a_pull_request_belongs_to_one_project(two):
    _commit(two, "etl", "frontend")
    said = two.run_command(PR)
    assert "a pull request of its own" in said and "`cd etl && gh pr create ...`" in said
    assert "run the tests of" in two.run_command(f"cd etl && {PR}")
    two.run_command("cd etl && pytest -q")
    assert "1 commit is not pushed yet" in two.run_command(f"cd etl && {PR}")
    two.run_command("cd etl && git push -q -u origin HEAD")
    said = two.run_command(f"cd etl && {PR}")
    assert "/work/etl/.mentat/worktrees/" in said and "run.py" in said and "main.js" not in said and "pytest -q" in said
    said = two.run_command(f"cd {two.home / 'frontend'} && {PR}")
    assert "run the tests of" in said   # etl's tests say nothing about it


def test_tests_count_for_their_own_project_until_it_changes(two):
    two.run_command("cd ./etl && pytest -q -k 'a in frontend'")
    assert two.tests_passed("etl") and not two.tests_passed("frontend")
    two.run_command('cd "frontend/src" && pytest -q')
    assert two.tests_passed("frontend")
    two.write_file("frontend/src/main.js", "let x = 3\n")
    assert two.tests_passed("etl") and not two.tests_passed("frontend")
    assert [*two.final_checks("etl")] == ["pytest -q -k 'a in frontend'"] and not two.final_checks("frontend")
    assert "run the tests of" in two.run_command("cd frontend && gh pr merge 4 --auto")
    assert "run the tests of" not in two.run_command("cd etl && gh pr merge 3 --auto")
    two.undo_last()
    assert two.tests_passed("frontend") and two.final_checks("frontend")
    two.undo_last()
    two.write_file("frontend/src/main.js", "let x = 4\n")   # as many edits as when they passed, other code
    assert not two.tests_passed("frontend") and two.tests_passed("etl")


@pytest.mark.parametrize("command", ["pytest -q etl", "(cd etl && pytest -q)", "cd etl && git status -s && cd ../frontend && pytest -q",
                                     "cd etl/../frontend && pytest -q", "cd frontend && git -C . log -1 && pytest -q"])
def test_a_test_run_that_names_no_single_project_counts_for_none(two, command):
    assert "1 passed" in two.run_command(command)
    assert not two.tests_passed("etl") and not two.tests_passed("frontend")


def test_a_command_that_moves_on_opens_no_pull_request(two):
    two.run_command("cd etl && pytest -q")
    for start in ("cd etl && cd ../frontend", "cd etl/../frontend"):
        assert "stay in it" in two.run_command(f"{start} && {PR}")
    assert two._project_of("cd 'etl' && gh pr create --body \"then cd \\\"x\\\" and git -C y\"") == "etl"


def test_a_merge_from_the_top_says_what_to_test(two):
    merge = "gh pr merge 3 --repo me/etl --auto"
    assert "tests of etl and frontend first" in two.run_command(merge) and "`cd etl && " in two.run_command(merge)
    two.run_command("cd etl && pytest -q")
    assert "tests of frontend first" in two.run_command(merge) and "`cd frontend && " in two.run_command(merge)
    two.run_command("cd frontend && pytest -q")
    assert "run the tests of" not in two.run_command(merge)


def test_a_failed_prepush_holds_up_its_own_project(two):
    for n in ("etl", "frontend"):
        script = two.root / n / "scripts" / "prepush.sh"
        script.parent.mkdir()
        script.write_text("exit 1\n" if n == "etl" else "exit 0\n")
        two.run_command(f"cd {n} && sh scripts/prepush.sh")
    assert "prepush.sh failed" in two.run_command("cd etl && gh pr merge 3")
    (two.root / "etl/scripts/prepush.sh").write_text("exit 0\n")
    two.run_command("cd etl && bash scripts/prepush.sh")
    assert "error" not in two.run_command("cd etl && gh pr merge 3")
    assert "error" not in two.run_command("cd frontend && gh pr merge 3")


def test_failed_tests_behind_a_pipe_hold_up_their_project(two):
    fake = Path(shutil.which("pytest"))
    fake.write_text("#!/bin/sh\necho '2 failed, 1 passed in 0.1s'\nexit 1\n")
    two.run_command("cd etl && pytest -q | tail -1")
    assert "run the tests of etl first" in two.run_command("cd etl && gh pr merge 3")
    fake.write_text("#!/bin/sh\necho '3 passed in 0.1s'\n")
    two.run_command("cd etl && pytest -q | tail -1")
    assert "error" not in two.run_command("cd etl && gh pr merge 3")


def test_two_folders_of_one_repository_share_a_pull_request(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    shop = _repo(tmp_path / "shop", {"api/a.py": "a = 1\n", "web/b.js": "let b = 1\n"})
    w = _agent(links.folder([shop / "api", shop / "web"])).ws
    w.use_worktree = True
    w.write_file("api/a.py", "a = 2\n")
    w.write_file("web/b.js", "let b = 2\n")
    w.tests_ok_in["api"] = w._last_edit("api")
    assert "tests of web first" in w.run_command(f"cd api && {PR}")


def test_uncommitted_work_in_another_project_does_not_hold_it_up(two):
    _commit(two, "etl")
    two.run_command("cd etl && pytest -q && git push -q -u origin HEAD")
    assert "/etl/.mentat/worktrees/" in two.run_command(f"cd etl && {PR}")
    two.run_command("cd frontend && pytest -q")
    assert "uncommitted changes" in two.run_command(f"cd frontend && {PR}")


def test_a_timeout_after_passing_tests_is_let_go_per_project(two):
    two.run_command("cd etl && pytest -q")
    fails = [(f"pytest in {n}", "TIMED OUT after 300 s: \n....") for n in ("etl", "frontend")]
    assert checks.leave_unfinished(two, [], fails) == fails[1:]


# ---------- what mentat looks up for a worker ----------

def test_named_code_is_found_in_each_project(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    etl = _repo(tmp_path / "a" / "etl", {"run.py": "def add_up(xs):\n    return sum(xs)\n", "tests/test_run.py": "from run import add_up\n"})
    front = _repo(tmp_path / "b" / "frontend", {"src/App.jsx": "function showDay(d) { return d }\n", "src/run.js": "let add_up = 1\n"})
    root = links.folder([etl, front])
    said = localise.locate(root, "make `add_up` in etl/run.py round, and show it in App.jsx with `showDay`")
    assert "- etl/run.py (2 lines) [nearest test: etl/tests/test_run.py]\n    L1: def add_up(xs):" in said
    assert "- frontend/src/App.jsx (1 lines)" in said and "- related test files: etl/tests/test_run.py" in said
    assert len(localise.locate(root, "`add_up` and `showDay`", max_lines=3).splitlines()) == 3
    assert localise.locate(root, "make it nicer") == ""
    (etl / "src").mkdir()
    for f in ("index.js", "src/index.js", "notes.md"):
        (etl / f).write_text("let y\n")
    assert localise.locate(root, "change etl/index.js").splitlines() == ["- etl/index.js (1 lines)"]
    assert "- etl/notes.md" in localise.locate(root, "change etl/notes.md")


def test_an_export_in_the_wrong_place_is_seen_in_its_project(ws):   # noqa: F811
    actions = []
    a = SimpleNamespace(ws=ws, actions=actions, checkpoints=[])
    ws.write_file("etl/run.py", "x = 1\n\n\nclass Orders:\n    def total(self):\n        return 0\n")
    ws.write_file("frontend/src/main.js", "let x = 2\n")
    ws.checkpoint("one")   # committed, so only the worktree's own base tells what is new
    a.checkpoints = [(0, len(ws.undo))]
    changed = ["etl/run.py", "frontend/src/main.js"]
    (_, why), = checks.verify_exports(ws.root, "Add `run.total(xs)`", changed, agent=a)
    assert why.startswith("In etl: Module run.py has no top-level `total` (found on class Orders") and [x["status"] for x in actions] == ["failed"]
    ws.write_file("etl/run.py", "x = 1\n\n\ndef total(xs):\n    return sum(xs)\n")
    assert checks.verify_exports(ws.root, "Add `run.total(xs)`", changed, agent=a) == [] and actions[-1]["status"] == "ok"
