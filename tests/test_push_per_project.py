"""Several projects in one chat: each one is tested, pushed and gets its pull request by itself."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from mentat import checks
from test_project_worktrees import made, ws   # noqa: F401 - fixtures
from test_projects import _git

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
    assert "no test run has passed" in two.run_command(f"cd etl && {PR}")
    two.run_command("cd etl && pytest -q")
    assert "1 commit is not pushed yet" in two.run_command(f"cd etl && {PR}")
    two.run_command("cd etl && git push -q -u origin HEAD")
    said = two.run_command(f"cd etl && {PR}")
    assert "/work/etl/.mentat/worktrees/" in said and "run.py" in said and "main.js" not in said and "pytest -q" in said
    said = two.run_command(f"cd {two.home / 'frontend'} && {PR}")
    assert "no test run has passed" in said   # etl's tests say nothing about it


def test_tests_count_for_their_own_project_until_it_changes(two):
    two.run_command("cd ./etl && pytest -q -k 'a in frontend'")
    assert two.tests_passed("etl") and not two.tests_passed("frontend") and not two.tests_passed()
    two.run_command('cd "frontend/src" && pytest -q')
    assert two.tests_passed("frontend") and two.tests_passed()
    two.write_file("frontend/src/main.js", "let x = 3\n")
    assert two.tests_passed("etl") and not two.tests_passed("frontend")
    assert [*two.final_checks("etl")] == ["pytest -q -k 'a in frontend'"] and not two.final_checks("frontend")
    assert "no test run has passed" in two.run_command("cd frontend && gh pr merge 4 --auto")
    assert "no test run" not in two.run_command("cd etl && gh pr merge 3 --auto")
    two.undo_last()
    assert two.tests_passed("frontend") and two.final_checks("frontend")
    two.undo_last()
    two.write_file("frontend/src/main.js", "let x = 4\n")   # as many edits as when they passed, other code
    assert not two.tests_passed("frontend") and two.tests_passed("etl")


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
