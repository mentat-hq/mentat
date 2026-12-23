import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "selfhost"))
import drive  # noqa: E402


def test_deny_blocks_merges_and_force_push():
    for c in ("gh pr merge 5 --auto --squash", "git push origin main", "git push -f origin x", "sudo rm x"):
        assert drive.DENY.search(" " + c), c
    for c in ("gh pr create --label needs-review", "git push -u origin mentat/fix-1", "pytest -q"):
        assert not drive.DENY.search(" " + c), c


def test_settings_args_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(drive.Path, "home", lambda: tmp_path)
    args = drive.settings_args()
    assert args[:2] == ["--model", "gemma4:12b"] and "--orchestrator" in args and "--worktrees" in args


def test_short_hides_noise():
    assert drive.short({"type": "token"}) is None
    assert drive.short({"type": "done", "text": "ok"}) == "[done] ok"


class FakeProc:
    def __init__(self, events):
        self.stdout = io.StringIO("".join(json.dumps(e) + "\n" for e in events))
        self.stderr = io.StringIO("")
        self.stdin = io.StringIO()
        self.stdin.close = lambda: None
        self.sent = self.stdin

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0


def test_main_drives_task_denies_merge_and_ssh(tmp_path, monkeypatch):
    events = [{"type": "ready"},
              {"type": "approve_command", "id": 1, "command": "gh pr merge 9 --auto"},
              {"type": "approve_command", "id": 2, "command": "pytest -q"},
              {"type": "ssh_prompt", "id": 3, "kind": "password", "host": "odin"},
              {"type": "done"}]
    fake = FakeProc(events)
    seen = {}
    monkeypatch.setattr(drive.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(drive.subprocess, "Popen", lambda cmd, **k: seen.setdefault("cmd", cmd) and fake)
    log = tmp_path / "run.jsonl"
    rc = drive.main(["--dir", str(tmp_path), "--task", "fix it", "--log", str(log),
                     "--ctl", str(tmp_path / "run.ctl"), "--limit", "10"])
    assert rc == 0 and "agent" in seen["cmd"] and "--json" in seen["cmd"]
    sent = [json.loads(ln) for ln in fake.sent.getvalue().splitlines()]
    assert sent[0] == {"type": "task", "text": "fix it"}
    approvals = {m["id"]: m.get("approved") for m in sent if m["type"] == "approval"}
    assert approvals == {1: False, 2: True, 3: False}
    assert "DENIED command: gh pr merge" in log.read_text()


def _run(tmp_path, monkeypatch, events, *extra):
    fake = FakeProc(events)
    monkeypatch.setattr(drive.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(drive.subprocess, "Popen", lambda cmd, **k: started.append(cmd) or fake)
    started, log = [], tmp_path / "run.jsonl"
    rc = drive.main(["--dir", str(tmp_path), "--task", "Fix issue #7: x", "--log", str(log),
                     "--ctl", str(tmp_path / "run.ctl"), "--limit", "10", *extra])
    return rc, started, log.read_text() if log.exists() else ""


def test_an_issue_is_refused_while_a_self_fix_pr_is_open_or_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(drive.pr_sla, "api_for", lambda d: None)
    monkeypatch.setattr(drive.pr_sla, "open_prs", lambda api: [{"number": 5, "head": {"ref": "mentat/x"}}])
    assert _run(tmp_path, monkeypatch, [])[:2] == (3, [])

    def offline(api):
        raise OSError("offline")
    monkeypatch.setattr(drive.pr_sla, "open_prs", offline)
    assert _run(tmp_path, monkeypatch, [])[:2] == (3, [])
    assert _run(tmp_path, monkeypatch, [], "--no-pr-rules")[0] == 0  # a rented box


def test_the_pr_is_watched_after_the_agent_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(drive.pr_sla, "api_for", lambda d: "api")
    monkeypatch.setattr(drive.pr_sla, "open_prs", lambda api: [])
    monkeypatch.setattr(drive.pr_sla, "watch", lambda api, issue, since, say: say(f"watched for #{issue} {since is None}"))
    rc, started, log = _run(tmp_path, monkeypatch, [{"type": "ready"}, {"type": "done"}])
    assert rc == 0 and len(started) == 1 and "watched for #7 False" in log
    monkeypatch.setattr(drive.pr_sla, "open_prs", None)  # --resume continues its own PR: not refused
    assert "watched for #7 True" in _run(tmp_path, monkeypatch, [{"type": "ready"}, {"type": "done"}], "--resume")[2]
    monkeypatch.setattr(drive.pr_sla, "watch", lambda *a: {}["odd reply"])
    rc, _, log = _run(tmp_path, monkeypatch, [{"type": "ready"}, {"type": "done"}], "--resume")
    assert rc == 0 and "PR watch failed: KeyError" in log


def test_out_of_time_presses_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(drive.pr_sla, "api_for", lambda d: "api")
    monkeypatch.setattr(drive.pr_sla, "open_prs", lambda api: [])
    monkeypatch.setattr(drive.pr_sla, "watch", lambda *a: None)
    clock = iter(range(0, 10_000, 4))
    monkeypatch.setattr(drive.time, "time", lambda: next(clock))
    events = [{"type": "ready"}, {"type": "x"}, {"type": "x"}, {"type": "cancelled"}]
    assert "limit 10 s: cancel" in _run(tmp_path, monkeypatch, events)[2]  # note() used a closed file here
