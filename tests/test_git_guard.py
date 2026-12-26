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

@pytest.fixture
def parent(tmp_path, monkeypatch):
    """mentat started in a folder that is no repository and holds two: etl on main, web on a branch of its own."""
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    for name in ("etl", "web"):
        (tmp_path / name / "src").mkdir(parents=True)
        _git(tmp_path / name, "init", "-q", "-b", "main")
        _git(tmp_path / name, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "start")
    _git(tmp_path / "web", "switch", "-qc", "topic")
    return agent.Workspace(tmp_path, agent.TerminalUI())


@pytest.mark.parametrize("cmd", [
    "cd etl && git push origin main",
    "cd etl/src && git commit -am x",
    "git -C etl push",
    "(cd etl && git commit -am x)",
    "(cd web && git commit -am x) && cd etl && git commit -am x",
    "cd web && git commit -am x && cd ../etl && git commit -am x",
    "cd web && git push origin topic:main",
    "cd web && git switch main && git merge topic",
    "git -C web switch main && cd web && git merge topic",
    "cd etl\ngit push",
    "pushd web && popd && cd etl && git push",
    "cd etl && cd .. && cd - && git push",
    "D=etl; cd $D && git push origin main",
    "for d in etl web; do cd $d; git push origin main; cd ..; done",
    "for d in web etl; do git -C $d commit -am x; done",
    "cd $(ls | head -1) && git push origin main",
    "cd \"$SOMEWHERE\" && git commit -am x",
    "if cd etl; then git push; fi",
    "cd etl && { git commit -am x; }",
    "bash -c 'cd etl && git push origin main'",
    "GIT_DIR=etl/.git git push origin main",
    "timeout 60 bash -c 'cd etl && git commit -am x'",
    "timeout 60 git -C etl push",
    "(cd web && ls) 2>&1 | tail -5; cd etl && git commit -am x",
    "git clone -q URL zz && cd zz && git push origin main",
    "cd etl && git push origin $(git branch --show-current)",
    "cd etl && git push 2>&1 | tail -3",
    "bash <<'EOF'\ncd etl\ngit commit -am x\nEOF", "(cd etl && bash <<'EOF'\ngit commit -am x\nEOF\n)",
])
def test_main_is_guarded_in_a_folder_that_holds_projects(parent, cmd):
    assert parent.main_git_guard(cmd).startswith("NOT RUN")


@pytest.mark.parametrize("cmd", [
    "cd web && git commit -am x && git push -u origin topic",
    "git -C web commit -am x",
    "cd etl && git switch -c mentat/x && git commit -am x",
    "git commit -am x",               # no repository here: git says so itself
    "cd nowhere && git commit -am x",
    "cd etl && ls && cd ../web && git push -u origin HEAD",
    "for d in web; do git -C $d push -u origin topic; done",
    "bash -c 'cd etl && git status' && cd web && git commit -am x",
    "cd etl && git switch -c mentat/x main && git push -u origin mentat/x",
    "echo 'git push origin main' > web/notes.txt",
    "cd web && cat > notes.txt <<'EOF'\ncd etl && git push origin main\nEOF",
    "(cd etl && git status) > /dev/null; cd web && git commit -am x",
    'cd web && cd "$(git rev-parse --show-toplevel)" && git commit -am x',
    "cd web/src && git -C $(git rev-parse --show-toplevel) commit -am x",
    'R=$(pwd)/web; cd "$R" && git commit -am x',
    "python3 web/x.py --title 'git push origin main'",
])
def test_a_branch_in_a_folder_that_holds_projects_is_free(parent, cmd):
    assert parent.main_git_guard(cmd) == ""


def test_another_project_is_judged_by_its_own_branch(ws, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    _git(other, "init", "-q", "-b", "main")
    _git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "start")
    _git(ws.root, "switch", "-qc", "feature")
    assert ws.main_git_guard(f"cd {other} && git commit -am x") == ""  # no remote: a scratch repository
    _git(other, "remote", "add", "origin", "https://example.com/x.git")
    assert ws.main_git_guard(f"cd {other} && git commit -am x").startswith("NOT RUN")
    assert ws.main_git_guard(f"(cd {other} && git status) && git commit -am x") == ""


def test_putting_a_file_back_leaves_the_branch(ws):
    assert ws.main_git_guard("git checkout -- a.py && git commit -am x").startswith("NOT RUN")


def test_a_cd_into_the_persons_checkout_counts_as_the_worktree(ws):
    ws.use_worktree = True
    home = ws.root
    assert ws.ensure_worktree()[0] and ws.root != home
    assert ws.main_git_guard(f"cd {home} && git commit -am x") == ""

@pytest.mark.parametrize("cmd", [
    "cd /tmp && cd - && git push origin main", "cd && cd - && git commit -am x", "(git push origin main)", "{ git commit -am x; }",
    "X=1 git commit -am x", "cd sub 2>/dev/null; git commit -am x", "cd /tmp & git commit -am x", "git add a.py && git commit -m \"don't",
    "git push $(git remote) main", "git -C $(pwd) push", 'cd "$PWD" && git commit -am x', "git checkout . && git commit -am x",
    "git --git-dir=\"$NOPE\" commit -m x", "cd " + "a" * 300 + "; git commit -m x", "cd a\0b; git commit -m x",
    "git checkout -B main origin/main && git commit -am x", "cd . && git commit -m x",
])
def test_the_shell_around_it_hides_nothing(ws, cmd, monkeypatch):
    monkeypatch.setenv("PWD", "/tmp")  # mentat's own; the command runs in the project
    assert ws.main_git_guard(cmd).startswith("NOT RUN")


def test_a_message_or_a_file_that_names_the_command_is_free(ws):
    _git(ws.root, "switch", "-qc", "feature")
    assert ws.main_git_guard("git commit -m 'why\ngit push origin main'") == ""
    assert ws.main_git_guard("cat > a.md <<'EOF'\ngit push origin main\nEOF\ngit commit -am x") == ""


@pytest.mark.parametrize("cmd", ["git checkout -qb fix origin/main && git commit -m x", "git switch -c fix main && git commit -m x"])
def test_a_new_branch_from_main_is_free(ws, cmd):
    assert ws.main_git_guard(cmd) == ""


def test_the_advice_to_switch_works_in_a_folder_of_projects(parent):
    parent.use_worktree, parent.ui.allow = True, ["git"]
    parent.ui.approve_command = lambda *a, **k: True
    assert "NOT RUN" not in parent.run_command("cd etl && git switch -c mentat/x")
    assert parent.main_git_guard("cd etl && git commit -am x") == ""


def test_an_unknown_folder_costs_few_git_calls(parent):
    calls, git = [], parent._git
    parent._git = lambda *a, **k: calls.append(a) or git(*a, **k)
    assert "name it" in parent.main_git_guard('cd "$X" && git add -A && git commit -m x && git push -u origin fix')
    assert parent.main_git_guard('cd "$X" && git switch -c fix && git commit -m x && git push -u origin fix') == ""
    assert len(calls) <= 14
