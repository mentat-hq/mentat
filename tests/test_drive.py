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
    rc = drive.main(["--dir", str(tmp_path), "--task", "fix issue #1", "--log", str(log),
                     "--ctl", str(tmp_path / "run.ctl"), "--limit", "10"])
    assert rc == 0 and "agent" in seen["cmd"] and "--json" in seen["cmd"]
    sent = [json.loads(ln) for ln in fake.sent.getvalue().splitlines()]
    assert sent[0] == {"type": "task", "text": "fix issue #1"}
    approvals = {m["id"]: m.get("approved") for m in sent if m["type"] == "approval"}
    assert approvals == {1: False, 2: True, 3: False}
    assert "DENIED command: gh pr merge" in log.read_text()
