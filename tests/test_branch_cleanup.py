import sys
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import branch_cleanup as bc  # noqa: E402


def b(name="claude/x", sha="a", protected=False):
    return {"name": name, "protected": protected, "commit": {"sha": sha}}


def p(state="closed", merged=True, sha="a", n=1):
    return {"number": n, "state": state, "merged_at": "t" if merged else None, "head": {"sha": sha}}


def test_merged_or_closed_pr_with_the_same_head_is_deleted():
    assert bc.decide(b(), [p()], None)[0] is True
    assert bc.decide(b(), [p(merged=False)], None)[0] is True


def test_open_pr_or_later_commits_or_special_branches_are_kept():
    assert bc.decide(b(), [p("open", False)], None)[0] is False
    assert bc.decide(b(sha="newer"), [p()], None) == (False, "commits after PR #1")
    for name in ("main", "fidelity-history", "issue-assets", "flake-ledger"):
        assert bc.decide(b(name), [], 0)[0] is False
    assert bc.decide(b(protected=True), [p()], None)[0] is False


def test_branch_without_a_pr_goes_only_if_it_is_already_in_main():
    assert bc.decide(b(), [], 0)[0] is True
    assert bc.decide(b(), [], 3)[0] is False
    assert bc.decide(b(), [], None)[0] is False


def test_the_newest_pr_decides():
    assert bc.decide(b(), [p("open", False, n=9), p(n=1)], None)[0] is False


def test_merge_queue_branches_are_left_to_github():
    assert bc.decide(b("gh-readonly-queue/main/pr-5-abc"), [], 0) == (False, "merge queue branch")


class GitHub:
    """Refs, pull requests and commit dates of a made-up repository, and what was asked to change."""
    repo = "o/r"

    def __init__(self, days, prs=(), refuse=(), protected=False, pushed=None, in_use=(), message="Work"):
        self.message = message
        self.pushed, self.in_use = pushed, in_use  # days since the last push, and (head, base) of open pull requests
        self.refs, self.prs, self.refuse, self.protected, self.writes = {"heads/" + n: "tip" + n[-1] * 12 for n in days}, prs, refuse, protected, []
        self.dates = {self.refs["heads/" + n]: datetime.now(timezone.utc) - timedelta(days=d) for n, d in days.items()}

    @staticmethod
    def day(days):
        return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def get(self, path):
        path = urllib.parse.unquote(path.removeprefix("/repos/o/r/"))
        if path.startswith("branches?"):
            return [b(n.removeprefix("heads/"), sha, self.protected) for n, sha in self.refs.items() if n.startswith("heads/")]
        if path.startswith("pulls?state=open"):
            return [{"head": {"ref": h}, "base": {"ref": base}} for h, base in self.in_use]
        if path.startswith("activity?ref=refs/heads/"):
            return [{"timestamp": self.day(self.pushed)}] if self.pushed is not None else []
        if path.startswith("pulls?state=all&head=o:claude/a&"):
            return [x | {"head": {"sha": x["head"]["sha"], "repo": {"full_name": "o/r"}}} for x in self.prs]
        if path.startswith("pulls?"):
            return []
        if path.startswith("compare/"):
            return {"ahead_by": 3}
        if path.startswith("commits/"):
            return {"commit": {"committer": {"date": self.dates[path.removeprefix("commits/")].strftime("%Y-%m-%dT%H:%M:%SZ")}, "message": self.message}}
        ref = path.removeprefix("git/ref/")
        if ref not in self.refs:
            raise urllib.error.HTTPError(path, 404, "Not Found", None, None)
        return {"object": {"sha": self.refs[ref]}}

    def call(self, method, path, body=None):
        self.writes.append(method)
        if method in self.refuse:
            raise urllib.error.HTTPError(path, 403, "Resource not accessible", None, None)
        if method == "POST":
            self.refs[body["ref"].removeprefix("refs/")] = body["sha"]
        else:
            del self.refs[urllib.parse.unquote(path.removeprefix("/repos/o/r/git/refs/"))]


def test_an_agents_branch_is_archived_and_then_deleted_after_seven_days(capsys):
    hub = GitHub({"claude/a": 8, "agy/b": 8, "mentat/c": 8, "claude/d": 6, "someone/e": 80, "main": 80, "gh-readonly-queue/main/claude/f": 80})
    assert bc.run(hub) == 0
    assert hub.writes == ["POST", "DELETE"] * 3
    assert hub.refs == {"heads/claude/d": "tip" + "d" * 12, "heads/someone/e": "tip" + "e" * 12, "heads/main": "tip" + "n" * 12,
                        "heads/gh-readonly-queue/main/claude/f": "tip" + "f" * 12, "archive/claude/a": "tip" + "a" * 12,
                        "archive/agy/b": "tip" + "b" * 12, "archive/mentat/c": "tip" + "c" * 12}
    assert "saved as refs/archive/claude/a at tipaaaaaaaaaaaa" in capsys.readouterr().out


def test_a_branch_marked_abandoned_is_archived_after_one_day(capsys):
    for days, message, gone in ((1.1, "Abandoned: lost its test\n\nCo-Authored-By: x", True), (0.9, "Abandoned: lost its test", False),
                                (6, "Work\n\nAbandoned: not the first line", False)):
        hub = GitHub({"claude/a": days}, message=message)
        assert bc.run(hub) == 0
        assert set(hub.refs) == {"archive/claude/a" if gone else "heads/claude/a"}
        assert ("abandoned, last work" in capsys.readouterr().out) is gone
    hub = GitHub({"claude/a": 80}, pushed=0.5, message="Abandoned: x")  # the day counts from the push
    bc.run(hub)
    assert not hub.writes
    hub = GitHub({"claude/a": 1.1}, [p(merged=False, sha="older")], message="Abandoned: x")
    bc.run(hub)
    assert set(hub.refs) == {"archive/claude/a"}


def test_commits_after_a_finished_pr_count_as_work_without_one():
    hub = GitHub({"claude/a": 8}, [p(sha="older")])
    bc.run(hub)
    assert set(hub.refs) == {"archive/claude/a"}


@pytest.mark.parametrize("hub", [
    GitHub({"claude/a": 80}, [p("open", False, sha="x")]), GitHub({"claude/a": 80}, protected=True), GitHub({"claude/a": 6.9}, [p(sha="older")]),
    GitHub({"claude/a": 80}, pushed=1), GitHub({"claude/a": 80}, in_use=[("claude/b", "claude/a")]),
    GitHub({"claude/a": 80}, in_use=[("claude/a", "main")]), GitHub({"claude/a": 80}, [p(sha="tip" + "a" * 12)], in_use=[("claude/b", "claude/a")])])
def test_a_branch_in_use_a_protected_one_and_a_young_one_stay(hub):
    bc.run(hub)
    assert not hub.writes


def test_a_dry_run_changes_nothing(capsys):
    hub = GitHub({"claude/a": 8})
    bc.run(hub, dry=True)
    assert not hub.writes and "DELETE claude/a" in capsys.readouterr().out


def test_nothing_is_deleted_when_the_archive_fails():
    hub = GitHub({"claude/a": 8, "claude/b": 8}, refuse=("POST",))
    assert bc.run(hub) == 1                                            # and the job turns red
    assert hub.writes == ["POST", "POST"] and set(hub.refs) == {"heads/claude/a", "heads/claude/b"}


def test_an_older_archive_of_the_same_name_is_never_replaced():
    hub = GitHub({"claude/a": 8})
    hub.refs["archive/claude/a"] = "before"
    bc.run(hub)
    assert hub.refs == {"archive/claude/a": "before", "archive/claude/a-tipaaaaaaa": "tip" + "a" * 12}


def test_a_branch_that_gets_a_commit_while_it_is_archived_stays():
    hub = GitHub({"claude/a": 8})
    call = hub.call
    hub.call = lambda method, *rest: (call(method, *rest), hub.refs.update({"heads/claude/a": "new"}))
    bc.run(hub)
    assert hub.writes == ["POST"] and hub.refs["heads/claude/a"] == "new"


def test_nothing_is_deleted_when_the_archive_points_elsewhere():
    hub = GitHub({"claude/a": 8})
    call = hub.call
    hub.call = lambda method, path, body=None: call(method, path, {**body, "sha": "other"} if body else None)
    assert bc.run(hub) == 1
    assert "DELETE" not in hub.writes and "heads/claude/a" in hub.refs


def test_dead_never_covers_a_kept_or_protected_branch():
    long_ago, now = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime.now(timezone.utc)
    assert bc.dead(b(), [], long_ago, now)
    assert not bc.dead(b(protected=True), [], long_ago, now) and not bc.dead(b("someone/x"), [], long_ago, now)
