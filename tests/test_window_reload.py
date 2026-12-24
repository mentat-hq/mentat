"""VS Code's window reloads while mentat works: both pipes to the agent close. The message must come back."""
import json
import subprocess
import sys
import threading

import pytest

from mentat import agent

CHILD = """
import sys, time
from mentat import agent, cli, engine
from mentat.orchestrator import Orchestrator
engine.start = lambda *a, **k: None
def work(ui, *a, **k):
    while True:
        ui.emit({"type": "progress", "phase": "drafting"})
        time.sleep(0.05)
def front(self, text, *a, **k):
    if "worker" not in sys.argv[1]:
        return work(self.ui)
    return ("", [{"function": {"name": "dispatch_worker", "arguments": {}}}]) if not self.busy else ("Noted.", [])
Orchestrator._ask_front = front
Orchestrator._run_worker = lambda self, *a, **k: work(self.ui)
agent.Agent.run = lambda self, *a, **k: work(self.ui)
sys.exit(cli.main(sys.argv[2:]))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="VS Code runs mentat inside WSL there")
@pytest.mark.parametrize("stage, mode", [("reply", ["--orchestrator"]), ("worker", ["--orchestrator"]), ("alone", [])])
def test_a_message_still_being_answered_survives(tmp_path, monkeypatch, stage, mode):
    monkeypatch.setenv("HOME", str(tmp_path))   # chats are saved under it, never in the person's own folder
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    root = tmp_path / "proj"
    root.mkdir()
    p = subprocess.Popen([sys.executable, "-c", CHILD, stage, "--json", "--dir", str(root), "--model", "m", "--reviewer", "off", *mode],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    late = threading.Timer(60, p.kill)   # the reads below have no time limit of their own (#311)
    late.daemon = True
    late.start()
    p.stdin.write(json.dumps({"type": "task", "text": "slow job"}) + "\n")
    p.stdin.flush()
    next(line for line in p.stdout if '"drafting"' in line)
    if stage == "worker":  # and one more while it works
        p.stdin.write(json.dumps({"type": "task", "text": "also this"}) + "\n")
        p.stdin.flush()
        next(line for line in p.stdout if '"orch_reply"' in line)
    p.stdin.close()
    p.stdout.close()
    p.wait(10)
    late.cancel()
    a = agent.Agent(root, "m", ui=agent.TerminalUI(color=False), session_file=agent.session_path(root), enable_mcp=False)
    a.load_session()
    assert "slow job" in (a.recover_inflight() or "")
    assert [m["content"] for m in a.messages[1:] if m["role"] == "user"] == ["slow job"] + ["also this"] * (stage == "worker")
    assert a.messages[-1]["role"] == "assistant"
