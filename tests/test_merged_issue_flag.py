import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import merged_issue_flag as mf

REPO = "o/r"
NOW = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)


def ev(n, state="closed", merged="2026-12-20T00:00:00Z", repo=REPO, pr=True):
    src = {"number": n, "state": state, "repository": {"full_name": repo}}
    if pr:
        src["pull_request"] = {"merged_at": merged}
    return {"event": "cross-referenced", "source": {"issue": src}}


def note(at, login=mf.BOT, body=mf.MARK + "\nx"):
    return {"event": "commented", "body": body, "created_at": at, "actor": {"login": login}}


def test_only_prs_of_this_repo_count():
    got = mf.linked_prs([ev(1), ev(2, repo="x/y"), ev(3, pr=False), {"event": "labeled"}], REPO)
    assert list(got) == [1]


def test_all_merged_and_quiet_flags_with_the_merged_numbers():
    assert mf.due([ev(5), ev(3)], REPO, NOW) == [3, 5]


def test_an_open_pr_or_nothing_merged_means_no_flag():
    assert mf.due([ev(3), ev(4, "open", None)], REPO, NOW) == []
    assert mf.due([ev(4, merged=None)], REPO, NOW) == []
    assert mf.due([], REPO, NOW) == []


def test_closed_unmerged_prs_are_ignored():
    assert mf.due([ev(3), ev(4, merged=None)], REPO, NOW) == [3]


def test_a_fresh_merge_waits_for_the_quiet_period():
    assert mf.due([ev(3, merged="2026-12-23T12:00:00Z")], REPO, NOW) == []
    assert mf.due([ev(3, merged="2026-12-21T11:00:00Z")], REPO, NOW) == [3]


def test_one_flag_until_another_pr_merges_and_only_the_bot_counts():
    flagged = note("2026-12-20T12:00:00Z")
    assert mf.due([ev(3), flagged], REPO, NOW) == []
    assert mf.due([ev(3), ev(7, merged="2026-12-21T00:00:00Z"), flagged], REPO, NOW) == [3, 7]
    assert mf.due([ev(3), note("2026-12-20T12:00:00Z", login="someone")], REPO, NOW) == [3]
    assert mf.due([ev(3), note("2026-12-20T12:00:00Z", body="hi")], REPO, NOW) == [3]


def test_comment_asks_what_is_left_and_never_says_done():
    c = mf.comment([3, 5])
    assert c.startswith(mf.MARK) and "What is left?" in c and "#3, #5" in c
    assert "Closes" not in c


class FakeApi:
    repo = REPO

    def __init__(self, events):
        self.posted, self.events = [], events

    def get(self, path):
        if "/issues?state=open" in path:
            return [{"number": 9}, {"number": 10, "pull_request": {}}]
        assert "/issues/9/timeline" in path
        return self.events


def test_run_posts_once_never_for_prs_and_dry_run_posts_nothing(monkeypatch):
    monkeypatch.setattr(mf.time, "sleep", lambda s: None)
    api = FakeApi([ev(3), ev(5)])
    api.call = lambda m, p, b: api.posted.append((m, p, b["body"]))
    mf.run(api, now=NOW)
    assert [p[1] for p in api.posted] == ["/repos/o/r/issues/9/comments"]
    api.events = [ev(3), ev(5), note("2026-12-20T12:00:00Z")]
    api.posted.clear()
    mf.run(api, now=NOW)
    assert api.posted == []
    api.events = [ev(3)]
    mf.run(api, dry=True, now=NOW)
    assert api.posted == []
