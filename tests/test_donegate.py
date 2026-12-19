import time

from mentat import donegate, loops
from mentat.cli import main


def fetcher(pr, comments=()):
    def f(path):
        return list(comments) if "comments" in path else pr
    return f


def test_merged_pr_is_done(tmp_path):
    ok, lines = donegate.check(tmp_path, "PR 5", fetcher({"merged": True, "state": "closed"}))
    assert ok and "merged" in lines[0]


def test_open_pr_blocks_with_watch_line(tmp_path):
    pr = {"state": "open", "merged": False, "auto_merge": {"x": 1}, "mergeable_state": "blocked"}
    c = [{"body": "<!-- mentat-pr-watch v1 -->\ntest-fail: tests/test_a.py::t AssertionError\nmore"}]
    ok, lines = donegate.check(tmp_path, "#7", fetcher(pr, c))
    assert not ok and lines[0].startswith("PR 7: open, auto-merge armed, checks pending or red (test-fail")
    assert "UTC" in lines[0]


def test_conflict_and_draft(tmp_path):
    ok, lines = donegate.check(tmp_path, "9", fetcher({"state": "open", "draft": True, "mergeable_state": "dirty"}))
    assert not ok and "draft, no auto-merge, conflict with main" in lines[0]


def test_closed_needs_follow_up(tmp_path):
    closed = {"state": "closed", "merged": False, "body": "Superseded."}
    assert not donegate.check(tmp_path, "3", fetcher(closed))[0]
    assert donegate.check(tmp_path, "3", fetcher({**closed, "body": "Follow-up #12"}))[0]


def test_fetch_error_is_not_done(tmp_path):
    def boom(path):
        raise RuntimeError("no network")
    ok, lines = donegate.check(tmp_path, "4", boom)
    assert not ok and "not checked" in lines[0]


def test_thread_needs_closed_loops_and_merged_prs(tmp_path):
    assert not donegate.check(tmp_path, "thr", fetcher({}))[0]  # no records: nothing proves done
    lid = loops.open_loop(tmp_path, "ci", "watch PR 8", time.time() + 600, session="thr", prs=[8])
    merged = fetcher({"merged": True})
    ok, lines = donegate.check(tmp_path, "thr", merged)
    assert not ok and lid in lines[0]  # PR merged but the loop is still open
    loops.dismiss(tmp_path, lid)
    assert donegate.check(tmp_path, "thr", merged)[0]
    assert not donegate.check(tmp_path, "thr", fetcher({"state": "open"}))[0]


def test_cli_usage_and_exit_code(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["loops", "done"]) == 2
    monkeypatch.setattr(donegate, "gh_json", lambda p: {"merged": True})
    monkeypatch.setattr(donegate, "check", lambda r, t: (True, ["ok"]))
    assert main(["loops", "done", "5"]) == 0
