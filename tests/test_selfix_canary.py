import json
import sys
from pathlib import Path
from types import SimpleNamespace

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
    assert "gpu-run.sh selfix-canary" in out and "fix issue #5" in out and "--new-chat" in out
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


def test_task_text_carries_issue_and_pr_ask():
    t = sc.task_text(463, "Ollama listens beyond localhost", "OLLAMA_HOST is 0.0.0.0 on odin.")
    assert t.startswith("Fix issue #463: Ollama listens beyond localhost\n")
    assert "OLLAMA_HOST is 0.0.0.0 on odin." in t
    assert "gh pr create" in t and "Closes #463" in t and "Do not merge" in t


def test_task_text_caps_long_body():
    t = sc.task_text(1, "t", "x" * (sc.ISSUE_TEXT_MAX + 500))
    assert "x" * sc.ISSUE_TEXT_MAX + "\n[issue text cut]" in t and "x" * (sc.ISSUE_TEXT_MAX + 1) not in t


def test_issue_task_reads_title_and_body(monkeypatch):
    seen = []
    monkeypatch.setattr(sc, "gh_json", lambda args: seen.append(args) or {"title": "T", "body": "B"})
    t = sc.issue_task(652)
    assert seen == [["issue", "view", "652", "--json", "title,body"]]
    assert t.startswith("Fix issue #652: T\n\nB\n")


def test_run_uses_issue_text_and_records_first_line(tmp_path, monkeypatch):
    reg = tmp_path / "e.jsonl"
    sent = {}
    monkeypatch.setattr(sc, "gh_json", lambda args: {"title": "T", "body": "B"})
    monkeypatch.setattr(sc, "find_drive", lambda: Path("drive.py"))
    monkeypatch.setattr(sc, "find_pr", lambda since: None)
    monkeypatch.setattr(sc.exp, "bench_dir", lambda: tmp_path)
    monkeypatch.setattr(sc.subprocess, "run", lambda cmd, **k: sent.update(cmd=cmd) or SimpleNamespace(returncode=rc))
    rc = sc.REFUSED
    assert sc.main(["--registry", str(reg), "run", "--issue", "9"]) == rc and not reg.exists()  # not an attempt
    rc = 0
    assert sc.main(["--registry", str(reg), "run", "--issue", "9"]) == 0
    task = sent["cmd"][sent["cmd"].index("--task") + 1]
    assert task.startswith("Fix issue #9: T\n\nB\n") and "Closes #9" in task
    assert json.loads(reg.read_text().splitlines()[-1])["task"] == "Fix issue #9: T"
