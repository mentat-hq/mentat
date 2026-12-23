"""One open self-fix PR at a time, closed when still failing after 10 minutes (#567)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "selfhost"))
import pr_sla  # noqa: E402


def check(name, conclusion="success", status="completed"):
    return {"id": 1, "name": name, "status": status, "conclusion": conclusion}


GREEN = [check("checks"), check("real-vscode")]
RED = [check("checks", "failure"), check("real-vscode")]


START = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)


class Api:
    repo = "o/r"

    def __init__(self, *answers, ref="mentat/fix-7", owner="o/r", mergeable=True, pr_state="open",
                 body="Closes #7", made="2026-12-22T12:30:00Z"):
        self.answers, self.sent, self.mergeable = list(answers), [], mergeable
        self.pr = {"number": 5, "state": pr_state, "mergeable": mergeable, "body": body, "created_at": made,
                   "head": {"ref": ref, "sha": "abc", "repo": {"full_name": owner}}}

    def get(self, path):
        if "/pulls?" in path:
            return [self.pr]
        if path.endswith("/pulls/5"):
            return self.pr
        if "/check-runs" in path:
            got = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            if isinstance(got, Exception):
                raise got
            return {"check_runs": got}
        return {"workflow_runs": [{"id": 9, "name": "CI", "conclusion": "failure"}]}

    def call(self, method, path, body=None):
        self.sent.append((method, path, body))


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    t = {"now": 0.0}
    monkeypatch.setattr(pr_sla.time, "time", lambda: t["now"])
    monkeypatch.setattr(pr_sla.time, "sleep", lambda s: t.update(now=t["now"] + s))
    monkeypatch.setattr(pr_sla.pw, "classify_run", lambda api, run: [
        {"job": "checks", "step": "Tests", "kind": "test-fail", "error_line": "FAILED `x` <!-- @me"}])
    return t


def test_only_this_repos_mentat_branches_block():
    assert [p["number"] for p in pr_sla.open_prs(Api(GREEN))] == [5]
    assert pr_sla.open_prs(Api(GREEN, ref="claude/x")) == pr_sla.open_prs(Api(GREEN, owner="fork/r")) == []


@pytest.mark.parametrize("other", [{"body": "Closes #70"}, {"body": None}, {"made": "2026-12-22T11:00:00Z"}])
def test_someone_elses_failing_pr_is_never_touched(other):
    api = Api(RED, **other)
    assert pr_sla.watch(api, 7, START, lambda t: None) == "none" and api.sent == []


def test_infra_failures_and_optional_checks_do_not_close_it(monkeypatch):
    api = Api([*GREEN, check("windows", "failure")])
    assert pr_sla.watch(api, 7, START, lambda t: None) == "green"
    monkeypatch.setattr(pr_sla.pw, "classify_run", lambda api, run: [{"kind": "infra"}])
    api = Api(RED)
    assert pr_sla.watch(api, 7, START, lambda t: None) == "infra" and api.sent == []


def test_a_failing_pr_is_closed_after_ten_minutes_with_the_reason_on_the_issue(clock):
    api = Api(RED)
    assert pr_sla.watch(api, 7, START, lambda t: None) == "red" and clock["now"] == 600
    (_, commented, note), (_, closed, state) = api.sent  # the reason goes first
    assert closed.endswith("/pulls/5") and state == {"state": "closed"} and commented.endswith("/issues/7/comments")
    assert "checks / Tests (test-fail)" in note["body"] and "<!--" not in note["body"] and "@me" not in note["body"]


@pytest.mark.parametrize("answers, end, waited", [
    ([GREEN], "green", 0),
    ([RED, RED, GREEN], "green", 60),  # a re-run fixed it
    ([[check("checks"), check("real-vscode", None, "in_progress")]], "pending", 600),
    ([[]], "pending", 600),  # no checks yet is not green
    ([RED, OSError("offline")], "pending", 600),  # unknown at the end: not closed on an old answer
])
def test_other_prs_are_left_open(clock, answers, end, waited):
    api = Api(*answers)
    assert pr_sla.watch(api, 7, START, lambda t: None) == end and clock["now"] == waited and api.sent == []


def test_a_conflict_is_closed_and_a_closed_pr_is_left_alone():
    api = Api(GREEN, mergeable=False)
    assert pr_sla.watch(api, 7, START, lambda t: None) == "conflict" and "merge conflict" in api.sent[0][2]["body"]
    api = Api(GREEN, pr_state="closed")
    assert pr_sla.watch(api, 7, START, lambda t: None) == "closed" and api.sent == []


@pytest.mark.parametrize("url", ["https://github.com/o/r.git", "git@github.com:o/r.git", "https://github.com/o/r"])
def test_the_repo_comes_from_the_folders_remote(monkeypatch, url):
    monkeypatch.setattr(pr_sla.subprocess, "run", lambda cmd, **k: type("R", (), {"stdout": (url if cmd[0] == "git" else "tok") + "\n"}))
    api = pr_sla.api_for(".")
    assert (api.repo, api.token) == ("o/r", "tok")
