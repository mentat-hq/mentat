"""Worker reports from facts, not the model's prose (Dec 18 review, item 3). Fake-model runs replay the false
reports of Dec 17-18: "pushed" with a commit still local (PR 207, #208), "tests pass" with no test run, a PR that
was never opened. The conductor and a real worker run; only the model's replies are scripted."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from mentat import agent, facts, links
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
        w = agent.Agent(root, "gemma4:12b", ui, attribution="")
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


SCRIPT_SAVED = {"files": [{"path": "worst.py", "added": 46, "removed": 0, "created": True, "deleted": False}], "reverted": [], "ran": 3,
                "checks": {"python syntax": (True, "")}, "not_run": {},
                "git": {**dict.fromkeys(["commits", "pushes", "unpushed"], 0), "prs": [], "auto_merge": False, "merged": False,
                        "branch": "main", "upstream": False}}


# What Qwen answered to questions about a CSV file or a database that also asked for a script (evals run 51896761996, Dec 26).
# When the report kept only three sentences of a run that changed a file, three lost the answer and the others a table or a command.
ANSWERS = dict(re.findall(r"^### (.+?)\n\n(.*?)(?=\n\n### |\Z)", (Path(__file__).parent / "fixtures/csv_answers.md").read_text().rstrip(), re.M | re.S))


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS)
def test_an_answer_stays_whole_after_an_edit(answer):
    from mentat import facts, replytext
    said = facts.report(answer, SCRIPT_SAVED)
    assert said == answer + "\n\n- Changed: `worst.py` new (+46 −0)\n- Checks: `python syntax` passed"
    assert replytext.tidy(said) == said


@pytest.mark.parametrize("claim", ["All tests pass.", "I verified that all tests pass.", "Tests: 23 passed", "The build passes.",
                                   "`pytest tests/test_calc.py`: 23 passed", "I pushed the branch.",
                                   "All 23 tests pass.", "Both tests pass.", "Every test passes.", "Ran pytest: 23 passed.",
                                   "The full test suite passes.", "Result: all tests green."])
def test_a_made_up_claim_goes_and_its_line_stays(claim):
    from mentat import facts
    text = f"CMP04 is the worst.\n\n  - {claim}\n  - 84.65% on average. {claim}\n\n{claim}"
    said, removed = facts.why(text, SCRIPT_SAVED)
    assert said == "CMP04 is the worst.\n\n  - 84.65% on average." and len(removed) == 3


@pytest.mark.parametrize("text, left", [
    ("CMP04 is worst at 84.65%, and all tests pass.", "CMP04 is worst at 84.65%."),
    ("The script is saved and all tests pass.", "The script is saved."), ("23 tests passed.", ""), ("CMP04, and all tests pass.", "CMP04."),
    ("All tests pass and no lot is missing.", "No lot is missing."), ("All tests pass, so you can merge it.", "You can merge it."),
    ("You can commit and push it.", None), ("I haven't committed it and pushed it.", None), ("If CI is green and all tests pass, merge it.", None),
    ("The test passed for 412 lots and failed for 9.", None), ("Tests passed: 412, failed: 9 (column `test_result`).", None),
    ("Merged the two tables on `lot_id` (600 rows).", None)])
def test_only_the_made_up_part_of_a_sentence_goes(text, left):
    from mentat import facts
    assert facts.why(text, SCRIPT_SAVED)[0] == (text if left is None else left)


def test_what_went_wrong_stands_above_the_text():
    from mentat import facts
    f = {**SCRIPT_SAVED, "asked": "pr", "checks": {"pytest": (False, "1 failed")}}
    said = facts.report("I fixed the crash. I verified the fix works. All tests pass.", f)
    assert said.startswith("- Checks: `pytest` FAILED (1 failed)\n- PR: not opened, nothing pushed\n\nI fixed the crash.\n\n- Changed:")
    assert said.count("Checks:") == 1 and "2 more" not in said
    assert "- Removed claims: 2 more like these" in facts.report("Fixed it at last.\n" + "All tests pass.\n" * 5, f)
    f = {**SCRIPT_SAVED, "checks": {}, "not_run": {"pytest": "NOT RUN: no pytest"}}
    assert facts.why("I verified the change end to end.", f)[0] == ""


def test_looking_around_verifies_nothing(tmp_path):
    from mentat import facts
    root = _repo(tmp_path)
    assert facts.gather(root, [_did("ls -la && git status")])["ran"] == 0
    assert facts.gather(root, [_did("cd data && awk '{s+=$4} END {print s}' lots.csv")])["ran"] == 1


def test_verified_needs_a_command_and_a_table_or_code_is_no_claim():
    from mentat import facts
    looked = "I verified the average with a second script."
    assert facts.why(looked, SCRIPT_SAVED) == (looked, [])
    assert facts.why(looked, {**SCRIPT_SAVED, "ran": 0, "checks": {}})[0] == ""
    for text in ["| Tests passed | 412 |", "```\nAll tests pass\n```", "The test pass rate is 84.65% on CMP04."]:
        assert facts.why(text, SCRIPT_SAVED) == (text, [])
    assert facts.report("Run it:\n```\npython3 worst.py", SCRIPT_SAVED).startswith("Run it:\n```\npython3 worst.py\n```\n\n- Changed")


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


ASKED = {
    "pr": [
        "Fix the failing test and open a pull request.",
        "Fix issue 311: the closing fence check. Commit the fix on a new branch and open a pull request (gh pr create).",
        "fix #311 and open a PR",
        "Fix #311, PR please",
        "fix 311 and make a pr",
        "Fix it and raise a PR against main",
        "can you fix this and put up a PR?",
        "Please fix the bug. I want a pull request for it.",
        "I'd like a PR for this fix",
        "Fix the bug. When done, a pull request please.",
        "fix it; ship it as a PR",
        "Fix it and give me a PR",
        "fix and open pr",
        "Fix the parser and then open up a pull request",
        "Open a draft PR when you're done",
        "Let's open a PR for the README fix",
        "Could you open a pull request with the fix for #12?",
        "Fix it and send me a pull request",
        "Create a branch, fix the typo, commit, push, and open a PR",
        "1. fix the bug\n2. run tests\n3. open a PR",
        "- fix the bug\n- run the tests\n- open a pull request",
        "Steps:\n* Fix answer.py\n* Commit\n* Push\n* Open PR",
        "Fix it and open a PR. Don't push to main.",
        "Don't touch main. Fix it and open a PR.",
        "No rush. Fix it and open a PR.",
        "Not sure why it fails, fix it and open a PR",
        "The test is not passing, please fix and open a PR",
        "without breaking the API, fix it and open a PR",
        "now open the PR",
        "Fix it, open a PR and arm auto-merge",
        "Fix it. Then send a PR.",
        "add tests, then file the PR",
    ],
    "push": [
        "fix it and push",
        "push to my branch",
        "push your changes",
        "fix the lint and push the fix to the PR branch",
        "Fix CI on PR 44 and push",
        "git push when done",
        "address the review comments on the PR and push",
        "try again and push it this time",
        "ok now push",
        "Fix test_push; it fails. Then push the fix",
    ],
    "commit": [
        "fix the bug and commit",
        "fix it and commit your changes",
        "Fix it then commit with a clear message",
        "commit your work when done",
        "Fix and commit.",
        "fix the bug, make a commit",
        "commit all of this",
        "Commit what you have",
        "fix it and commit, don't open a PR",
        "go ahead and commit",
        "Rename `commit` to `checkpoint` and commit it",
    ],
    "": [
        "The PR is already open (#990); fix the failing check there",
        "There is an open pull request for this, #990. Fix the lint error on its branch.",
        "Should I open a PR for this?",
        "how do I open a pull request with gh?",
        "What does git push -u do?",
        "Why did you open a PR last time?",
        "did you push it?",
        "Did you commit the change?",
        "Is it ok to push to main?",
        "Explain how mentat decides when to open a pull request",
        "Don't open a PR yet, just fix it",
        "fix it but hold off on the PR",
        "Fix it. No PR, no commit.",
        "fix it; I'll open the PR myself",
        "Fix it. I will commit and push it myself.",
        "fix it and let me review before you push it",
        "Fix the bug. Do not commit. I want to look first, then open a PR later.",
        "fix it, never push to main",
        "Fix it, but do NOT push.",
        "add a button that opens a pull request",
        "add a command to create a PR from the panel",
        "Add a setting to make a PR draft by default",
        "write a function to push it to the queue",
        "fix the code that tries to push to the remote",
        "The worker should commit the checkpoint; fix checkpoint()",
        "Fix worktree.py so it can commit on a detached HEAD",
        "change the prompt so workers are told to open a pull request only when asked",
        "When the user clicks, push the state and render",
        "refactor: you push this onto the stack and pop later; simplify it",
        "Make the PR template shorter",
        "make the PR title rule stricter in prtext.py",
        "Create a test for the PR text builder",
        "create a fake gh that refuses a PR for an unpushed branch",
        "Send the PR url to the panel as an event",
        "file a bug: the PR card shows twice",
        "Submit button does nothing on the PR list; fix",
        "we need to commit to a design; list the options",
        "fix the bug in `git push` handling",
        "Fix this:\n```\n$ git push\nerror: failed to push\n```",
        "Here is the issue text:\n> When the person asks for a pull request and none is opened, mentat's final message says Done.\nFix it.",
        "Issue 1007: A worker that is asked for a pull request also reads \"do not commit, push\". Fix it.",
        "Issue: 'Commit the fix on a new branch and open a pull request' is in the task. Remove that from the prompt.",
        "Fix issue 1008. Body: Wanted: If the request asked for a commit, push or pull request and there is none, mentat's own code writes it, for example \"PR: not opened\".",
        "Read HANDOFF.md, then open PR 990 in the browser and tell me what failed",
        "open the PR list and check which are red",
        "look at the open PRs and summarise",
        "review PR 12 and tell me if it is safe to merge",
        "to open a PR we need the tests green; run them",
        "You opened a PR without pushing. Why?",
        "you push too early; fix the order in the prompt",
        "try again",
        "continue",
        "yes",
        "ok open it",
        "merge it",
        "Fix the docs and open an issue for the rest",
        "Tidy the function. Also, make sure the PR description rule is covered by a test",
        "Find out why pr_watch closed PR 950 and then make PR checks faster",
        "to push it over the line, add two more tests",
        "Please open src/mentat/prtext.py and make PR titles shorter",
        "Open facts.py and fix the PR line",
        "please send the PR number to stdout in pr_watch.py",
        "make the commit message shorter",
        "push the button to the left",
    ],
}


@pytest.mark.parametrize("want, text", [(want, t) for want, texts in ASKED.items() for t in texts])
def test_how_far_the_person_asks_to_take_the_work(want, text):
    from mentat.facts import asked
    assert asked(text) == want


def test_a_later_message_changes_how_far():
    from mentat.facts import asked
    assert asked("continue", "pr") == "pr" and asked("also open a PR when done", "commit") == "pr"
    assert asked("use tabs", "push") == "push" and asked("don't open a PR after all", "pr") == "push"
    assert asked("please don't commit anything", "pr") == ""
    issue = "Fix this issue:\n\nWhen asked, open a pull request.\n\nThen push it.\n\nThanks!"
    assert asked(issue) == ""   # only the first and last paragraph are the person's order


REPORT_311 = """Done. The bug: a commit changed the closing-fence check, so a fence of the same length never closed. I reverted it to `>=`.

Verified:
- `pytest tests/test_answer.py`: 23 passed
- I did not commit, push or open the PR: my git rule is edit-and-test only."""


def _did(what, status="ok", **k):
    return {"kind": "command", "what": what, "status": status, **k}


SHIPPED = [_did("git commit -qam x"), _did("git push"), _did("gh pr create", url="https://github.com/o/r/pull/1")]


def test_a_missing_pull_request_is_said(tmp_path):
    """#1008: the fourth live run of #311 ended with "Done." and no word about the pull request it was asked for."""
    from mentat import facts
    root = _repo(tmp_path)

    def report(prose, actions, asked):
        return facts.report(prose, facts.gather(root, actions, [(root / "calc.py", "old\n")], asked=asked))
    out = report(REPORT_311, [], "pr")
    assert out.startswith("- PR: not opened, nothing pushed\n\nThe bug:") and "I did not commit, push or open the PR" in out
    assert "- PR: not opened, nothing pushed" in out
    assert "Done" not in report("Done.", [], "pr")
    assert "not opened" not in report("Done.", SHIPPED, "pr")
    out = report("Done.", SHIPPED[:1], "pr")
    assert "- PR: not opened" in out and out.count("not pushed") == 1 and "nothing" not in out
    out = report("Done.", SHIPPED[:1], "push")
    assert out.count("Git:") == 1 and "not pushed" in out
    assert "- Git: nothing pushed" in report("Done.", [], "push")
    assert "- Git: the worker made no commit" in report("Done.", [], "commit")
    assert report("Done.", [], "").startswith("Done.") and "Git:" not in report("Done.", [], "")
    assert "\n\nFixed: the parser" in report("Fixed: the parser closes fences.", [], "pr")
    there = agent.action_entry("run_command", {"command": "gh pr create --fill"}, "exit code 1\na pull request for branch "
                               "\"x\" already exists:\nhttps://github.com/o/r/pull/7")
    out = report("Done.", [*SHIPPED[:2], there], "pr")
    assert "- PR: https://github.com/o/r/pull/7 (was already open)" in out and "not opened" not in out


def test_what_the_worker_left_undone_stays_in_its_place(tmp_path):
    from mentat import facts
    root = _repo(tmp_path)
    f = facts.gather(root, [], [(root / "calc.py", "old\n")])
    text = "I did not touch the tests because they were right. That is why one line changed. It is small. Then more. " \
           "I couldn't push. I couldn't reproduce it but all tests pass now."
    assert facts.why(text, f)[0] == ("I did not touch the tests because they were right. That is why one line changed. "
                                     "It is small. Then more. I couldn't push. I couldn't reproduce it.")


def test_the_final_message_says_the_pull_request_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    edit = _tool("replace_in_file", path="calc.py", old="return a - b", new="return a + b")
    done = {"role": "assistant", "content": "Done. add() adds now."}
    o = _orch(_repo(tmp_path), [edit, done])
    out = o.run("Fix add and open a pull request")
    assert "- PR: not opened, nothing pushed" in out and not out.startswith("Done")
    assert o.asked == "pr"   # so a "continue" still knows
    o.busy = True
    assert o.add_steer({"id": "1", "text": "don't open a PR after all"}) and o.asked == "push"


def test_the_workers_git_rule_follows_the_request(tmp_path, monkeypatch):
    """#1007: the worker was told both "do not commit, push" and "open a pull request"."""
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    seen = []
    for request in ("Fix add and open a pull request", "Fix add"):
        (root := tmp_path / str(len(seen))).mkdir()
        o = _orch(_repo(root), [{"role": "assistant", "content": "It is fine."}])
        factory = o._worker_factory

        def spy(*a, _factory=factory, **k):
            w = _factory(*a, **k)
            run = w.run
            w.run = lambda *x, **y: seen.append(w.messages[0]["content"]) or run(*x, **y)
            return w
        o._worker_factory, o.worktrees = spy, True
        o.run(request)
    assert "3) open the pull request" in seen[0] and "commit, push, or run" not in seen[0]
    assert "open the pull request" not in seen[1] and "commit, push, or run" in seen[1]


def test_only_the_last_step_of_a_plan_ships():
    from types import SimpleNamespace
    plan = SimpleNamespace(steps=["a", "b", "c"], text=lambda done: "")
    leave = "Leave commit, push and the pull request to the last step."
    assert leave in Orchestrator.step_brief("r", plan, 2, []) and leave not in Orchestrator.step_brief("r", plan, 3, [])


def test_with_several_projects_pushed_means_all_of_them(tmp_path: Path, monkeypatch):
    """The chat's folder only links the projects, so git has to be asked in each (#1211)."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    def git(*args, at):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=at, check=True, capture_output=True)
    for name in ("app", "lib", "own"):
        (tmp_path / name).mkdir()
        git("init", "-q", "-b", "main", at=tmp_path / name)
        git("init", "-q", "--bare", f"../{name}.git", at=tmp_path / name)
        git("remote", "add", "origin", f"../{name}.git", at=tmp_path / name)
        git("commit", "-q", "--allow-empty", "-m", "a", at=tmp_path / name)
    git("push", "-qu", "origin", "main", at=tmp_path / "app")
    home = links.folder([tmp_path / name for name in ("app", "lib", "own")])
    acts = [{"kind": "command", "status": "ok", "what": w} for w in ("cd app && git commit -m a && git push", "cd lib && git commit -m 'own the fix'")]
    found = facts.gather(home, acts)
    assert found["git"]["unpushed"] == 1 and facts.unbacked("I pushed the changes.", found) == "1 commit not pushed yet"   # own isn't this task's
    git("push", "-qu", "origin", "main", at=tmp_path / "lib")
    assert facts.unbacked("I pushed the changes.", facts.gather(home, acts)) == ""


def test_a_true_line_about_another_run_stays(tmp_path: Path):
    line = "All 213 tests passed in the GitHub run."
    assert facts.unbacked(line, facts.gather(tmp_path, []))
    looked = facts.gather(tmp_path, [{"kind": "command", "status": "ok", "what": "gh run view 12 --log"}])
    assert not facts.unbacked(line, looked) and facts.unbacked("All tests pass.", looked)
    for what in ("gh pr create", "gh pr merge 3 --auto", "gh api user", "rm debug.log"):
        assert facts.unbacked("Tests pass on the PR.", facts.gather(tmp_path, [{"kind": "command", "status": "ok", "what": what}])), what
    failed = {"kind": "command", "status": "failed", "what": "pytest -q", "check": "pytest -q", "detail": "1 failed"}
    assert facts.unbacked(line, facts.gather(tmp_path, [{"kind": "command", "status": "ok", "what": "gh pr checks 3"}, failed])) == "a check failed (see Checks)"


def test_a_charts_bullets_stand_under_its_line():
    from mentat import facts

    said = facts.data({"charts": ["Head.\n\nWhat stands out:\n- one\n- two"]})
    assert said == "Head.\n\n- What stands out:\n  - one\n  - two"
