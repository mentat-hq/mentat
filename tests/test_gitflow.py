"""#gitflow: the code owns branch -> commit -> push -> PR -> CI -> merge; the model only picks legal moves.
#localci: the CI checks run locally before a push, and a failure stops the push."""
import subprocess

import pytest

from mentat import agent, gitflow, localci
from mentat.orchestrator import check_claims


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


class UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=agent.split_allow(None), auto_edit=True)
        self.events = []
        self.asked = []

    def emit(self, ev):
        self.events.append(ev)

    def info(self, text):
        pass

    def approve_edit(self, *a, **k):
        return True

    def approve_command(self, command):
        self.asked.append(command)
        return True


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    monkeypatch.setattr(gitflow.shutil, "which", lambda name: None)  # no gh: PR moves are not offered
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    work = tmp_path / "work"
    work.mkdir()
    _git(work, "init", "-q", "-b", "main")
    _git(work, "config", "user.name", "t")
    _git(work, "config", "user.email", "t@t")
    (work / "a.py").write_text("x = 1\n")
    (work / ".gitignore").write_text("__pycache__/\n")
    (work / ".mentat").mkdir()
    (work / ".mentat" / "ci").write_text("# local CI\npython3 -m py_compile a.py\n")
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", "init")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "-q", "-u", "origin", "main")
    _git(work, "remote", "set-head", "origin", "main")
    return work


@pytest.fixture
def ag(repo):
    a = agent.Agent(repo, "m", UI(), enable_mcp=False)
    a.ws.git_flow = True
    a.ws.task_hint = "make x two"
    return a


def test_the_flow_offers_only_legal_moves(ag, repo):
    assert '"phase": "on_main"' in ag.git_state()
    st = gitflow.state(repo)
    assert st["phase"] == "on_main" and st["moves"] == ["start_branch"]
    out = ag.git_step({"move": "push"})
    assert out.startswith("NOT RUN") and "start_branch" in out
    out = ag.git_step({"move": "start_branch"})
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "mentat/make-x-two"
    assert '"phase": "no_changes"' in out
    ag.ws.write_file("a.py", "x = 2\n")
    assert gitflow.state(repo)["moves"] == ["commit"]
    assert "message" in ag.git_step({"move": "commit"})
    out = ag.git_step({"move": "commit", "message": "Make x two"})
    assert '"phase": "ready_to_push"' in out
    out = ag.git_step({"move": "push"})
    assert out.startswith("local CI passed (1 steps from .mentat/ci)")
    assert _git(repo, "ls-remote", "origin", "mentat/make-x-two")
    st = gitflow.state(repo)
    assert st["phase"] == "ready_for_pr" and st["moves"] == []  # no gh here
    # every command the flow ran is in the action log, so the claim check backs "I committed and pushed"
    assert check_claims("I committed and pushed the fix.", ag.actions) == ""


def test_local_ci_failure_stops_the_push(ag, repo):
    ag.git_step({"move": "start_branch", "name": "mentat/broken"})
    ag.ws.write_file("a.py", "x = (\n")
    ag.git_step({"move": "commit", "message": "Break it"})
    out = ag.git_step({"move": "push"})
    assert out.startswith("NOT PUSHED") and "python3 -m py_compile a.py" in out
    assert not _git(repo, "ls-remote", "origin", "mentat/broken")
    assert '"phase": "ready_to_push"' in out


def test_raw_commit_push_and_pr_commands_go_to_git_step(ag, repo):
    for cmd, move in [("git commit -am x", "commit"), ("git add a.py && git commit -m x", "commit"),
                      ("git push -u origin x", "push"), ("gh pr create --fill", "open_pr"),
                      ("gh pr merge 3 --auto --squash", "auto_merge")]:
        out = ag.ws.run_command(cmd)
        assert "NOT RUN" in out and f'move="{move}"' in out, cmd
    assert "NOT RUN" not in ag.ws.run_command("git status")
    assert "NOT RUN" not in ag.ws.run_command("git log --oneline -1")
    ag.ws.git_flow = False
    assert "git_step" not in ag.ws.run_command("git push -u origin x")


def test_git_tools_only_with_the_flow_on(ag):
    names = {t["function"]["name"] for t in ag.tools()}
    assert {"git_state", "git_step"} <= names
    ag.ws.git_flow = False
    names = {t["function"]["name"] for t in ag.tools()}
    assert not {"git_state", "git_step"} & names


def _st(**kw):
    base = {"git": True, "branch": "mentat/x", "main": "main", "on_main": False, "detached": False, "dirty_count": 0,
            "ahead": 1, "behind": 0, "upstream": "origin/mentat/x", "unpushed": 0, "remote": True, "gh": True, "pr": None}
    base.update(kw)
    return gitflow.phase(base)


def _pr(**kw):
    base = {"number": 7, "state": "open", "draft": False, "auto_merge": False, "checks": "running", "mergeable": "blocked"}
    base.update(kw)
    return base


@pytest.mark.parametrize("kw,phase,moves", [
    ({"on_main": True}, "on_main", ["start_branch"]),
    ({"dirty_count": 2}, "uncommitted", ["commit"]),
    ({"ahead": 0}, "no_changes", []),
    ({"upstream": "", "unpushed": 1}, "ready_to_push", ["push"]),
    ({"upstream": "", "unpushed": 1, "behind": 3}, "ready_to_push", ["push", "update_from_main"]),
    ({}, "ready_for_pr", ["open_pr"]),
    ({"gh": False}, "ready_for_pr", []),
    ({"pr": _pr()}, "ci_running", ["auto_merge", "check_ci"]),
    ({"pr": _pr(auto_merge=True)}, "ci_running", ["check_ci"]),
    ({"pr": _pr(checks="failed")}, "ci_failed", ["check_ci"]),
    ({"pr": _pr(checks="passed")}, "ci_passed", ["auto_merge", "check_ci"]),
    ({"pr": _pr(checks="passed", auto_merge=True)}, "waiting_for_merge", ["check_ci"]),
    ({"pr": _pr(state="merged")}, "merged", []),
    ({"pr": _pr(state="merged"), "unpushed": 2}, "ready_to_push", ["push"]),
    ({"pr": _pr(state="closed")}, "pr_closed", ["open_pr"]),
    ({"pr": _pr(checks="passed", auto_merge=True, mergeable="behind"), "behind": 2}, "waiting_for_merge",
     ["update_from_main", "check_ci"]),
])
def test_phases(kw, phase, moves):
    assert _st(**kw) == (phase, moves)


def test_checks_summary():
    assert gitflow.checks_summary([]) == ("none", [])
    assert gitflow.checks_summary([{"name": "checks", "status": "IN_PROGRESS", "conclusion": ""}]) == ("running", [])
    assert gitflow.checks_summary([{"name": "checks", "status": "COMPLETED", "conclusion": "SUCCESS"}]) == ("passed", [])
    assert gitflow.checks_summary([{"name": "checks", "status": "COMPLETED", "conclusion": "FAILURE"},
                                   {"name": "lint", "status": "QUEUED"}]) == ("failed", ["checks"])


def test_chip():
    st = {"pr": {"number": 173, "state": "open", "checks": "running", "auto_merge": True}}
    assert gitflow.chip(st) == "PR 173 · CI running · auto-merge on"
    assert gitflow.chip({"pr": {"number": 9, "state": "merged"}}) == "PR 9 · merged"


WORKFLOW = """name: CI
on:
  pull_request:
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - run: echo lint
  checks:
    runs-on: ubuntu-latest
    timeout-minutes: 7
    steps:
      - uses: actions/checkout@v6
      - name: Tests
        run: uv run pytest -q
      - name: Only on main
        if: github.ref == 'refs/heads/main'
        run: echo skip-me
      - name: Uses a secret
        run: echo ${{ secrets.TOKEN }}
      - name: Multi
        run: |
          if true; then
            echo multi
          fi
      - run: "node --check x.js"
"""


def test_local_ci_reads_the_checks_job(tmp_path):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(WORKFLOW)
    cmds, timeout, src = localci.commands(tmp_path)
    assert src == ".github/workflows/ci.yml job checks" and timeout == 420
    assert cmds == [("Tests", "uv run pytest -q"), ("Multi", "if true; then\n  echo multi\nfi"),
                    ("node --check x.js", "node --check x.js")]
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "ci").write_text("make test\n")
    assert localci.commands(tmp_path)[0] == [("make test", "make test")]


def test_local_ci_reads_this_repo():
    from pathlib import Path
    cmds, _, src = localci.commands(Path(__file__).resolve().parents[1])
    assert src.endswith("job checks")
    assert ("Python tests", "uv run --group dev pytest -q") in cmds
