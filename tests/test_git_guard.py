"""#137: the harness refuses commits, merges and pushes on main instead of trusting the model."""
import subprocess

import pytest

from mentat import agent


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
    return agent.Workspace(tmp_path, agent.TerminalUI())


@pytest.mark.parametrize("cmd", [
    "git commit -m x",
    "git -C . commit -m x",
    "git -c a.b=c push origin main",
    "git merge docs/add-roadmap",
    "git add a && git commit -am x",
    "git push origin main",
    "git push",
    "git push origin HEAD",
    "git push origin feature:main",
    "git pull --no-ff origin main",
])
def test_refused_on_main(ws, cmd):
    assert ws.main_git_guard(cmd).startswith("NOT RUN")


@pytest.mark.parametrize("cmd", [
    "git status",
    "git pull --ff-only",
    "git switch -c mentat/x && git commit -m x",
    "git push -u origin mentat/x",
    "git fetch origin && git log --oneline -5",
    "gh pr merge 3 --auto --squash",
])
def test_allowed_on_main(ws, cmd):
    assert ws.main_git_guard(cmd) == ""


def test_switch_to_main_then_merge_is_refused(ws):
    _git(ws.root, "switch", "-q", "-c", "feature")
    assert ws.main_git_guard("git commit -m x") == ""
    assert ws.main_git_guard("git checkout main && git pull origin main && git merge feature").startswith("NOT RUN")


def test_run_command_does_not_run_it(ws):
    out = ws.run_command("git commit --allow-empty -m sneaky")
    assert "NOT RUN" in out
    log = subprocess.run(["git", "log", "--oneline"], cwd=ws.root, capture_output=True, text=True).stdout
    assert "sneaky" not in log


def test_off_switch(ws, monkeypatch):
    ws.branch_guard = False
    assert ws.main_git_guard("git push origin main") == ""


@pytest.mark.parametrize("cmd", [
    "sed -i '1,200d' src/app.py",
    "cd . && sed -i.bak 's/a/b/' src/app.py",
    "perl -pi -e 's/a/b/' src/app.py",
    "sed --in-place 's/x/y/' src/app.py",
])
def test_inplace_rewrite_of_a_project_file_is_refused(ws, cmd):
    """Dec 18 (PR 215 review): `sed -i '1,200d' src/mentat/agent.py` wiped the file's top, unseen."""
    (ws.root / "src").mkdir()
    (ws.root / "src" / "app.py").write_text("a = 1\n")
    out = ws.run_command(cmd)
    assert out.startswith("error: [fix-arg] NOT RUN: this rewrites src/app.py in place"), out
    assert (ws.root / "src" / "app.py").read_text() == "a = 1\n"


def test_sed_without_in_place_is_not_refused(ws):
    (ws.root / "app.py").write_text("a = 1\n")
    assert ws._inplace_files("sed -n '1,5p' app.py") == []
    assert ws._inplace_files("sed -i 's/a/b/' /tmp/not-in-project-xyz") == []


def test_commit_with_conflict_markers_is_refused(ws, tmp_path):
    # Dec 18, #212: mentat committed a merge with <<<<<<< / >>>>>>> still in src/mentat/agent.py.
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a")
    (tmp_path / "a.py").write_text("<<<<<<< HEAD\nx = 1\n=======\nx = 2\n>>>>>>> other\n")
    _git(tmp_path, "add", "a.py")
    out = ws.run_command("git commit -m merge")
    assert "NOT RUN" in out and "a.py still has merge conflict markers" in out
    assert "a.py still has" in ws.run_command("git status && git commit -am merge")
    assert ws._conflict_marked("git status") == []  # not a commit: no check
    (tmp_path / "a.py").write_text("x = 2\n# ======= is fine on its own\n")
    assert ws._conflict_marked("git commit -am merge") == []


def test_the_branch_in_the_named_folder_counts(ws, tmp_path):
    other = tmp_path / "wt"
    _git(ws.root, "worktree", "add", "-qb", "feature", str(other))
    assert ws.main_git_guard(f"git -C {other} commit -m x") == ""
    assert ws.main_git_guard(f"git -C {other} status && git commit -m x").startswith("NOT RUN")
