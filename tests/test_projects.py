"""A folder that holds several repositories, etl/ and frontend/: each project's rules, map, tests and edit check."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, approvals, checks, focused, projects
from mentat.repomap import repo_map
from test_agent import FakeUI


def _repo(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for c in (["init", "-q"], ["config", "user.email", "t@local"], ["config", "user.name", "t"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *c], cwd=root, check=True)
    return root


@pytest.fixture
def two(tmp_path: Path) -> Path:
    """etl's code can only be imported from etl/ itself, as in a project with no conftest.py."""
    _repo(tmp_path / "etl", {
        "AGENTS.md": "Amounts are whole cents.", "pkg/__init__.py": "", "pkg/total.py": "def total(xs):\n    return sum(xs)\n",
        "tests/test_total.py": "from pkg.total import total\n\n\ndef test_total():\n    assert total([1, 2]) == 3\n",
        "tests/test_old.py": "def test_old():\n    assert False, 'broken before the task'\n", ".gitignore": "__pycache__/\n"})
    _repo(tmp_path / "frontend", {"CLAUDE.md": "No new packages.", "src/format.js": "export function money(x) { return x }\n",
                                  "package.json": json.dumps({"scripts": {"test": "vitest run"}})})
    return tmp_path


def _agent(root: Path) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = True
    return agent.Agent(root, "gemma4:12b", ui, enable_mcp=False)


def test_the_repositories_directly_in_a_folder_are_its_projects(two: Path):
    (two / "notes").mkdir()
    _repo(two / ".hidden", {"a": ""})
    _repo(two / "-P", {"a": ""})   # `cd -P` goes home
    (two / "linked").symlink_to(two / "etl")
    assert projects.inside(two) == ["etl", "frontend"]
    assert projects.inside(two / "etl") == [] and projects.inside(two / "missing") == []
    assert projects.of(two, two / "etl" / "pkg" / "total.py") == two / "etl"
    assert projects.of(two, two / "notes" / "a.py") == projects.of(two, two / "a.py") == two
    assert projects.split(two, ["etl/pkg/total.py", "notes/a.py", "a.py"]) == {"etl": ["pkg/total.py"], "": ["notes/a.py", "a.py"]}
    subprocess.run(["git", "init", "-q"], cwd=two, check=True)
    assert projects.inside(two) == []   # a repository with others in it stays one project


def test_the_model_sees_each_projects_rules_and_code(two: Path):
    seen = projects.context(two)
    assert "This folder holds 2 projects, each a git repository of its own: etl and frontend." in seen
    assert "\netl/AGENTS.md:\nAmounts are whole cents." in seen and "\nfrontend/CLAUDE.md:\nNo new packages." in seen
    assert "etl/pkg/total.py (3 lines): total:1" in seen and "frontend/src/format.js" in seen
    alone = projects.context(two / "etl")
    assert "\nAGENTS.md:\nAmounts" in alone and "This folder holds" not in alone


def test_long_rules_share_one_limit_and_a_folder_of_everything_shows_none(two: Path):
    for name in ("a", "b", "c"):
        _repo(two / name, {"AGENTS.md": name.upper() * 5000, ".mentat/rules.md": "r" * 1500})
    seen = projects.context(two)
    assert "AAAA" not in seen and "a/.mentat/rules.md:\n" + "r" * 1200 + "\n" in seen   # 6000 for 5 projects
    for name in ("d", "e"):
        _repo(two / name, {"AGENTS.md": "x"})
    seen = projects.context(two)
    assert "holds 7 projects, each a git repository of its own." in seen and "AGENTS.md" not in seen and "whole cents" not in seen


def test_a_big_project_leaves_room_on_the_map(two: Path):
    for i in range(60):
        (two / "etl" / "pkg" / f"big_{i}.py").write_text("\n".join(f"def function_number_{n}(): pass" for n in range(40)))
    (two / "loose.py").write_text("def loose(): pass\n")
    assert "format.js" not in repo_map(two)
    seen = repo_map(two, projects=projects.inside(two))
    assert "frontend/src/format.js" in seen and "loose.py" in seen and "etl/pkg/big_" in seen
    assert len(seen) < len(repo_map(two)) + 200


def test_each_project_runs_its_own_checks(two: Path):
    found = dict(checks.detect(two, ["etl/pkg/total.py", "frontend/src/format.js"], scoped=True))
    assert found["python syntax in etl"] == "cd etl && python3 -m py_compile pkg/total.py"
    assert found["pytest in etl"] == "cd etl && python3 -m pytest -q -x tests/test_total.py"
    assert "npm test in frontend" not in found or found["npm test in frontend"] == "cd frontend && npm test"
    a = _agent(two)
    assert a._run_checks(["etl/pkg/total.py"]) == []
    (two / "etl" / "pkg" / "total.py").write_text("def total(xs):\n    return 0\n")
    [(label, said)] = a._run_checks(["etl/pkg/total.py"])
    assert label == "pytest in etl" and "test_total" in said
    assert projects.label_of(label) == ("etl", "pytest")
    for name in ("etl", "my project"):
        assert projects.command_of(projects.command_in(name, "npm test")) == (name, "npm test")
    assert projects.command_of("cd $HOME && npm test")[0] == projects.command_of("npm test")[0] == ""


def test_a_projects_own_venv_runs_its_tests(two: Path):
    bin_dir = two / "etl" / ".venv" / "bin"
    pkg = two / "etl" / ".venv" / "lib" / "python3.12" / "site-packages" / "pytest"
    for d in (bin_dir, pkg):
        d.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (bin_dir / "python3").write_text('#!/bin/sh\necho "venv python"\n')
    (bin_dir / "python3").chmod(0o755)
    assert "venv python" in checks.run(_agent(two).ws, "pytest in etl", "cd etl && python3 -m pytest -q -x")


def test_a_test_that_failed_before_the_task_is_left_out_per_project(two: Path):
    a = _agent(two)
    a.cancel.clear()
    gate = focused.Focused("t", two)
    (two / "etl" / "pkg" / "total.py").write_text("def total(xs):\n    return sum(xs) + 0\n")
    [(label, said)] = a._run_checks(["etl/pkg/total.py"], scoped=False)
    assert "test_old" in said and gate.gate(a, [(label, said)], lambda _: None) == []
    assert gate.skipped == ["etl/tests/test_old.py::test_old"] and a.actions[-1]["what"] == "check: pytest in etl"
    (two / "etl" / "pkg" / "total.py").write_text("def total(xs):\n    return 0\n")
    [(label, said)] = gate.gate(a, a._run_checks(["etl/pkg/total.py"], scoped=False), lambda _: None)
    assert label == "pytest in etl" and "test_total" in said


def test_an_edit_is_checked_in_its_own_project(two: Path):
    ws = _agent(two).ws
    broken = ws.replace_in_file("etl/pkg/total.py", "return sum(xs)", "return summ(xs)")
    assert "Tests failing after edit (etl/tests/test_total.py): test_total" in broken or "etl/pkg/total.py introduced" in broken
    assert ws.edit_check.root == two / "etl"
    ws.write_file("frontend/tool.py", "x = 1\n")
    assert ws.edit_check.root == two / "frontend"


def test_an_export_that_was_there_before_is_found_in_the_projects_own_history(two: Path):
    assert "def total" in checks._git_base_text(two, "HEAD", "etl/pkg/total.py")
    assert "def total" in checks._git_base_text(two / "etl", "HEAD", "pkg/total.py")
    assert checks._git_base_text(two, "HEAD", "etl/pkg/new.py") is None


def test_a_command_in_a_project_asks_only_when_it_would_there(two: Path):
    a = _agent(two)
    ui = SimpleNamespace(allow=agent.default_allow(), access=a.access, hands_off=[])
    (two / "away").symlink_to(_repo(two.parent / f"{two.name}-other", {"a.txt": ""}))
    _repo(two / "-P", {"a.txt": ""})
    (two / "etl" / ".env").write_text("KEY=1\n")
    for ok in ("cd etl && python3 -m pytest -q -x", "cd frontend && npm test", "cd etl && cat pkg/total.py", "cd etl && pytest -q 2>&1 | tail -20"):
        assert approvals._auto_allowed(ui, ok), ok
    for asks in ("cd away && cat a.txt", "cd '-P' && cat a.txt", "cd etl && pytest | sh", "cd notes && npm test", "cd .. && npm test", "cd etl && rm x", "cd etl && npm test && rm x",
                 "cd etl && cat .env", "cd etl && cat ../../secret", "cd etl && cat $X", "cd etl && cd .. && ls", "cd etl; npm test"):
        assert not approvals._auto_allowed(ui, asks), asks
    assert ui.access.root == two


def test_cd_goes_to_the_project_also_with_a_cdpath(two: Path, monkeypatch):
    _repo(two / "notes" / "etl", {"a.txt": "wrong"})
    monkeypatch.setenv("CDPATH", str(two / "notes"))
    a = _agent(two)
    a.ui.approve_command = lambda c: True
    assert str(two / "etl") in a.ws.run_command("cd etl && pwd")


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def test_an_edit_goes_to_a_branch_of_its_own_project(two: Path):
    start = _git(two / "frontend", "branch", "--show-current")
    _git(two / "etl", "branch", "-m", "main")
    for use_worktree in (False, True):
        _git(two / "etl", "switch", "-q", "main")
        ws = _agent(two).ws
        ws.use_worktree, ws.task_hint = use_worktree, "add notes"
        said = ws.write_file("etl/notes.md", f"one {use_worktree}\n")
        first = _git(two / "etl", "branch", "--show-current")
        assert first.startswith("mentat/add-notes") and "off main of etl" in said, said
        ws.write_file("etl/notes.md", "two\n")
        ws.write_file("loose.md", "in no project\n")
        assert _git(two / "etl", "branch", "--show-current") == first
        assert _git(two / "frontend", "branch", "--show-current") == start


def test_only_the_edited_project_changes_its_branch_and_a_named_branch_is_used(tmp_path: Path):
    """mentat's folder is a plain one in a repository (a home folder under git), etl is a repository in it."""
    _repo(tmp_path, {"a": ""})
    _git(tmp_path, "branch", "-m", "main")
    etl = _repo(tmp_path / "dev" / "etl", {"a": ""})
    _git(etl, "branch", "-m", "main")
    _git(etl, "branch", "fix/x")
    for use_worktree, target in ((True, "fix/x"), (False, ""), (True, "main")):
        ws = _agent(tmp_path / "dev").ws
        ws.use_worktree, ws.target_branch = use_worktree, target
        _git(etl, "switch", "-q", "main")
        ws.write_file("etl/a", f"{target} {use_worktree}\n")
        now = _git(etl, "branch", "--show-current")
        assert now == target if target == "fix/x" else now.startswith("mentat/")
        assert _git(tmp_path, "branch", "--show-current") == "main"
        _git(etl, "commit", "-qam", "x")


def test_nothing_is_written_when_the_branch_cannot_be_made(two: Path):
    _git(two / "etl", "branch", "-m", "main")
    _git(two / "etl", "branch", "mentat")   # so mentat/<name> can't exist
    said = _agent(two).ws.write_file("etl/notes.md", "one\n")
    assert said.startswith("error: not editing on main of etl") and not (two / "etl" / "notes.md").exists()


def test_commands_in_a_project_are_looked_at_as_in_the_project_alone(two: Path):
    from mentat import secretscan
    ws = _agent(two).ws
    assert ws._inplace_files("cd etl && sed -i 1d pkg/total.py") == ["pkg/total.py"]
    (two / "etl" / "new.py").write_text("x = 1\n")
    commit = "cd etl && git add new.py && git commit -m x"
    assert secretscan.scan_command(commit, two, inside=projects.inside(two)) == []
    with pytest.raises(OSError):
        secretscan.scan_command(commit, two)
