"""scripts/dev/triage.py asks through the headless `mentat --json` CLI and checks the answer."""
import importlib.util, json, subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("triage", Path(__file__).parent.parent / "scripts/dev/triage.py")
triage = importlib.util.module_from_spec(spec); spec.loader.exec_module(triage)
ISSUE = {"number": 1, "title": "t", "body": "b"}


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(triage, "DIR", str(tmp_path / "triage"))  # not the person's real one


def fake_run(out, rc=0):
    def run(cmd, **kw):
        assert cmd[:2] == ["mentat", "--json"] and "--plan" in cmd
        assert json.loads(kw["input"])["type"] == "task"
        return subprocess.CompletedProcess(cmd, rc, out, "")
    return run


def test_reads_the_done_event(monkeypatch):
    ans = {"Type": "Bug", "Priority": "P2", "Effort": "S", "Agent": "claude", "why": "w"}
    out = '{"type": "think", "text": "x"}\n' + json.dumps({"type": "done", "text": "```json\n" + json.dumps(ans) + "\n```"})
    monkeypatch.setattr(triage.subprocess, "run", fake_run(out))
    assert triage.ask(ISSUE, "m")["Effort"] == "S"


def test_bad_value_is_retried_once_then_raised(monkeypatch):
    calls = []
    def run(cmd, **kw):
        calls.append(1)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"type": "done", "text": '{"Type": "Epic"}'}), "")
    monkeypatch.setattr(triage.subprocess, "run", run)
    with pytest.raises(ValueError):
        triage.ask(ISSUE, "m")
    assert len(calls) == 2


def test_mentat_is_no_longer_a_choice():
    """Small issues go to Claude since the self-fix trial ended (docs/self-hosting-benchmark.md, Dec 24 2026)."""
    pick = {"Type": "Bug", "Priority": "P2", "Effort": "S", "Agent": "mentat"}
    with pytest.raises(ValueError, match="bad Agent"):
        triage.check_pick(pick)
    assert triage.check_pick({**pick, "Agent": "claude"})["Agent"] == "claude"


def test_cli_error_is_raised(monkeypatch):
    monkeypatch.setattr(triage.subprocess, "run", fake_run(json.dumps({"type": "error", "text": "no ollama"})))
    with pytest.raises(RuntimeError, match="no ollama"):
        triage.ask(ISSUE, "m")


def test_direct_goes_through_mentats_engine(monkeypatch):
    """--via direct uses llm.py like mentat itself, so it follows `mentat engine`; JSON mode on llama.cpp."""
    from mentat import llamacpp, llm
    sent = []
    ans = {"Type": "Task", "Priority": "P3", "Effort": "M", "Agent": "agy", "why": "w"}
    monkeypatch.setattr(llm, "chat", lambda req, timeout: sent.append(req) or {"message": {"content": json.dumps(ans)}})
    monkeypatch.setattr(llamacpp, "running", lambda: True)
    assert triage.ask(ISSUE, "m", via="direct")["Agent"] == "agy" and sent[-1]["format"] == "json"
    assert sent[-1]["options"] == {"temperature": 0}
