import sys
from pathlib import Path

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
