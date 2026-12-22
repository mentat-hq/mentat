import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import selfix_canary as sc  # noqa: E402


@pytest.fixture
def no_net(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network/subprocess used")
    monkeypatch.setattr(sc, "sh", boom)
    monkeypatch.setattr(sc.subprocess, "run", boom)


def test_run_dry_run_touches_nothing(tmp_path, no_net, capsys):
    reg = tmp_path / "e.jsonl"
    assert sc.main(["--registry", str(reg), "run", "--dry-run", "--task", "fix issue #5"]) == 0
    out = capsys.readouterr().out
    assert "gpu-run.sh selfix-canary" in out and "fix issue #5" in out
    assert not reg.exists()


def test_tally_dry_run_no_github(tmp_path, no_net, capsys):
    reg = tmp_path / "e.jsonl"
    rows = [sc.attempt_row("t1", "a", {"number": 1, "headRefOid": "x"}) | {"ci_green": True},
            sc.attempt_row("t2", "b", None)]
    reg.write_text("".join(json.dumps(r) + "\n" for r in rows))
    sc.main(["--registry", str(reg), "tally", "--dry-run"])
    s = json.loads(capsys.readouterr().out)
    assert s["n_tasks"] == 2 and s["ci_green_rate"] == 50.0 and s["zero_edit_merge_rate"] == 0.0


def _view(monkeypatch, view):
    monkeypatch.setattr(sc, "gh_json", lambda args: view)


def test_score_merged_unchanged_is_zero_edit(monkeypatch):
    _view(monkeypatch, {"state": "MERGED", "headRefOid": "abc",
                        "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "SKIPPED"}]})
    r = sc.score_pr(sc.attempt_row("t", "a", {"number": 7, "headRefOid": "abc"}))
    assert r["ci_green"] and r["zero_edit_merge"]


def test_score_human_edit_or_red(monkeypatch):
    _view(monkeypatch, {"state": "MERGED", "headRefOid": "human",
                        "statusCheckRollup": [{"conclusion": "FAILURE"}]})
    r = sc.score_pr(sc.attempt_row("t", "a", {"number": 7, "headRefOid": "abc"}))
    assert not r["ci_green"] and not r["zero_edit_merge"]


def test_score_no_pr_is_fail(no_net):
    r = sc.score_pr(sc.attempt_row("t", "a", None))
    assert r["ci_green"] is False and r["zero_edit_merge"] is False


def test_tally_writes_summary_once(tmp_path, monkeypatch, capsys):
    reg = tmp_path / "e.jsonl"
    reg.write_text(json.dumps(sc.attempt_row("t", "a", {"number": 3, "headRefOid": "h"})) + "\n"
                   + json.dumps({"exp_id": "other", "suite": "repo"}) + "\n")
    _view(monkeypatch, {"state": "OPEN", "headRefOid": "h", "statusCheckRollup": [{"state": "SUCCESS"}]})
    sc.main(["--registry", str(reg), "tally"])
    sc.main(["--registry", str(reg), "tally"])
    rows = [json.loads(ln) for ln in reg.read_text().splitlines()]
    assert [r["exp_id"] for r in rows].count("selfix-canary/summary") == 1
    assert any(r["exp_id"] == "other" for r in rows)
    assert rows[-1]["ci_green_rate"] == 100.0


def test_find_pr_picks_newest_since(monkeypatch):
    _view(monkeypatch, [{"number": 1, "createdAt": "2026-01-01T00:00:00Z"},
                        {"number": 2, "createdAt": "2026-02-01T00:00:00Z"}])
    assert sc.find_pr("2026-01-15T00:00:00Z")["number"] == 2
    assert sc.find_pr("2027-01-01T00:00:00Z") is None


def test_score_uses_last_agent_commit_not_first_seen(monkeypatch):
    commits = [{"oid": "a1", "messageBody": "Co-Authored-By: mentat <x>"},
               {"oid": "a2", "messageHeadline": "fix", "messageBody": "co-authored-by: mentat (gemma4:12b)"}]
    _view(monkeypatch, {"state": "MERGED", "headRefOid": "a2", "commits": commits,
                        "statusCheckRollup": [{"conclusion": "SUCCESS"}]})
    r = sc.score_pr(sc.attempt_row("t", "a", {"number": 7, "headRefOid": "a1"}))
    assert r["agent_head"] == "a2" and r["zero_edit_merge"]


def test_score_human_commit_after_agent(monkeypatch):
    commits = [{"oid": "a1", "messageBody": "Co-Authored-By: mentat"}, {"oid": "h1", "messageBody": "tweak"}]
    _view(monkeypatch, {"state": "MERGED", "headRefOid": "h1", "commits": commits,
                        "statusCheckRollup": [{"conclusion": "SUCCESS"}]})
    r = sc.score_pr(sc.attempt_row("t", "a", {"number": 7, "headRefOid": "a1"}))
    assert r["agent_head"] == "a1" and not r["zero_edit_merge"]


def test_no_worktree_fallback():
    assert sc.DRIVE == sc.REPO / "bench/selfhost/drive.py"
