"""Worker reports from facts, not the model's prose (Dec 18 review, item 3). Fake-model runs replay the false
reports of Dec 17-18: "pushed" with a commit still local (PR 207, #208), "tests pass" with no test run, a PR that
was never opened. The conductor and a real worker run; only the model's replies are scripted."""

from __future__ import annotations

import subprocess
from pathlib import Path

from mentat import agent
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    root = tmp_path / "proj"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@t")
    (root / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "init")
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "push", "-q", "origin", "main")
    _git(root, "switch", "-qc", "mentat/fix-add")
    return root


def _tool(name: str, **args) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _orch(root: Path, script: list[dict]) -> Orchestrator:
    replies = iter(script + [{"role": "assistant", "content": "Done."}] * 3)

    def worker(*args, **kw):
        ui = FakeUI()
        ui.auto_edit = True
        w = agent.Agent(root, "gemma4:12b", ui, enable_mcp=False, attribution="")
        w.chat = lambda: next(replies)
        return w

    def front(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}

    return Orchestrator(root, "gemma4:12b", ui=FakeUI(), worker_factory=worker, chat_fn=front, auto_checks=False)


def test_pushed_while_a_commit_is_still_local_is_not_reported(tmp_path, monkeypatch):
    # PR 207 (#208): mentat pushed, committed a test fix after, then said "The changes have been pushed".
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    root = _repo(tmp_path)
    o = _orch(root, [
        _tool("replace_in_file", path="calc.py", old="return a - b", new="return a + b"),
        _tool("run_command", command="git commit -qam 'Fix add'"),
        _tool("run_command", command="git push -q -u origin mentat/fix-add"),
        _tool("write_file", path="NOTES.md", content="add fixed\n"),
        _tool("run_command", command="git add NOTES.md && git commit -qm 'Notes'"),
        {"role": "assistant", "content": "I fixed add() so it adds. The changes have been pushed and all tests pass."},
    ])
    out = o.run("fix add and push")
    assert out.startswith("I fixed add() so it adds.")
    assert "The changes have been pushed" not in out.split("\n\n")[0]
    assert "- Changed: `calc.py` (+1 −1), `NOTES.md` new (+1 −0)" in out
    assert "- Checks: none ran" in out
    assert "- Git: 2 commits on `mentat/fix-add`, 1 not pushed" in out
    assert 'Removed claim "The changes have been pushed and all tests pass."' in out
    assert "1 commit not pushed yet" in out


def test_claimed_pr_that_was_never_opened_is_removed(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    root = _repo(tmp_path)
    o = _orch(root, [
        _tool("replace_in_file", path="calc.py", old="return a - b", new="return a + b"),
        {"role": "assistant", "content": "Fixed the sign in add(). I committed it and opened PR #9."},
    ])
    out = o.run("fix add")
    assert out.startswith("Fixed the sign in add().\n")
    assert "opened PR #9" not in out.split("\n\n")[0]
    assert "Removed claim" in out and "no `git commit` succeeded" in out
    assert "Git:" not in out  # no git action ran, so no git line to state


def test_real_test_results_and_reverted_edits_are_the_facts(tmp_path):
    root = _repo(tmp_path)
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_calc.py").write_text("from pkg.calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    (root / "conftest.py").write_text("import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parent))\n")
    o = _orch(root, [
        _tool("replace_in_file", path="pkg/calc.py", old="def add", new="import ssh_mod\n\n\ndef add"),
        _tool("replace_in_file", path="pkg/calc.py", old="    return a + b", new="    return a + b  # adds"),
        _tool("run_command", command=f"{agent.sys.executable} -m pytest -q -p no:cacheprovider tests"),
        {"role": "assistant", "content": "Commented add(). Tests pass."},
    ])
    o.ui._approve_commands = True
    out = o.run("comment add")
    assert out.startswith("Commented add().")
    assert "- Changed: `pkg/calc.py` (+1 −1)" in out
    assert "- Undone by mentat: 1 edit that broke what worked (first: `pkg/calc.py`" in out
    assert "passed (1 passed" in out


def test_answers_keep_their_text():
    from mentat import facts
    f = {"files": [], "reverted": [], "checks": {}, "git": {"commits": 0, "pushes": 0, "prs": [], "auto_merge": False,
                                                          "merged": False, "branch": "main", "upstream": False,
                                                          "unpushed": 0}}
    answer = "add() is in calc.py.\n\n- It returns a - b\n- You can push the fix with `git push` once it's done."
    assert facts.report(answer, f) == answer
    # Reports about earlier work, questions and advice are not claims
    for s in ["PR #127 was merged earlier.", "The branch was pushed by agy.", "Should I merge it?",
              "I haven't pushed anything.", "Tests should pass after the fix."]:
        assert facts.unbacked(s, f) == "", s
    for s in ["I pushed the branch.", "All tests pass.", "The changes have been committed.", "Pushed the fix."]:
        assert facts.unbacked(s, f), s
    assert "Removed claim" in facts.report("Here's the status. I pushed the branch.", f)


def test_auto_merge_is_not_reported_as_merged():
    from mentat import facts
    f = {"files": [], "reverted": [], "checks": {}, "git": {"commits": 1, "pushes": 1, "prs": ["https://github.com/o/r/pull/5"],
                                                          "auto_merge": True, "merged": False, "branch": "b",
                                                          "upstream": True, "unpushed": 0}}
    out = facts.report("I merged PR 5.", f)
    assert "auto-merge was only armed" in out
    assert "- PR: https://github.com/o/r/pull/5 (auto-merge armed, merges when CI passes)" in out
    assert "- Git: 1 commit on `b`, pushed" in out


def test_long_worktree_pytest_command_is_recorded_in_facts(tmp_path):
    """#590: >120-char worktree pytest command is preserved by action_entry and recorded by facts.gather."""
    from mentat import facts

    slug = "fix-dogfood-unblocker-590-very-long-worktree-slug-that-pushes-pytest-past-100-chars"
    cmd = f".mentat/worktrees/{slug}/.venv/bin/python3 -m pytest -q -p no:cacheprovider tests"
    assert len(cmd) > 120
    entry = agent.action_entry(
        "run_command",
        {"command": cmd},
        "exit code 0\n3 passed in 0.42s\n",
    )
    assert entry is not None
    assert entry["status"] == "ok"
    assert "pytest" in entry["what"]
    assert entry.get("result") == "3 passed in 0.42s"

    gathered = facts.gather(tmp_path, [entry])
    assert gathered["checks"] == {cmd: (True, "3 passed in 0.42s")}


def test_multiline_check_command_is_recorded_in_facts(tmp_path):
    """#590: multi-line check command keeps its check label via entry['check'] even when entry['what'] flattens newlines."""
    from mentat import facts

    cmd = "export PYTHONPATH=$PYTHONPATH:$(pwd)/src\nuv run pytest -q"
    entry = agent.action_entry(
        "run_command",
        {"command": cmd},
        "exit code 0\n5 passed in 0.12s\n",
    )
    assert entry is not None
    assert entry["status"] == "ok"
    assert "\n" not in entry["what"]
    assert entry.get("check") == "uv run pytest -q"
    assert entry.get("result") == "5 passed in 0.12s"

    gathered = facts.gather(tmp_path, [entry])
    assert gathered["checks"] == {"uv run pytest -q": (True, "5 passed in 0.12s")}


def test_git_with_options_before_its_subcommand_counts(tmp_path):
    """#311: `git -C DIR commit` was reported as "0 commits"."""
    from mentat import approvals, facts, workspace
    root = _repo(tmp_path)
    acts = [{"kind": "command", "what": w, "status": "ok"} for w in (f"git -C {root} commit -m x", 'git -C "/a b" push')]
    git = facts.gather(root, acts)["git"]
    assert (git["commits"], git["pushes"]) == (1, 1)
    for c in ("git -C . reset --hard", "git -C $(git rev-parse --show-toplevel) rebase main", "git -c a.b=c push --force", "git --git-dir=/x --work-tree '/a b' commit --amend"):
        assert approvals.always_ask_reason(c), c
    assert not approvals.always_ask_reason("git -C . status && echo push --force")
    assert workspace.add_commit_trailer("git -C a commit -m x", "me") == "git -C a commit --trailer 'Co-Authored-By: me' -m x"


def test_shipped_needs_a_push():
    from mentat import facts, orchestrator
    git = {"pushes": 0, "unpushed": 0, "commits": 1, "prs": ["u"], "auto_merge": False, "merged": False}
    assert facts.unbacked("Fixed and shipped.", {"git": git, "checks": {}})
    assert not facts.unbacked("Fixed and shipped.", {"git": git | {"pushes": 1}, "checks": {}})
    assert "shipped" in orchestrator.check_claims("Fixed and shipped.", [])
    kept = "I checked the changelog: the parser shipped in v0.2.7."
    assert not facts.unbacked(kept, {"git": git, "checks": {}}) and not orchestrator.check_claims(kept, [])
