"""Regressions for the hours-long hang (worker waiting on an approval in orchestrator mode).

Before the fix the worker's _wait and json_repl's main loop both read one queue: the approval click could be
swallowed by the main loop (worker waits forever) and the person's "what's going on?" was held by _wait.
"""
import io
import json
import os
import threading
import time
from pathlib import Path

import pytest

from mentat import agent, workspace
from mentat.orchestrator import Orchestrator


def _pipe():
    rfd, wfd = os.pipe()
    return os.fdopen(rfd, "r"), os.fdopen(wfd, "w")


def _send(feed, msg):
    feed.write(json.dumps(msg) + "\n")
    feed.flush()


def _events(out):
    return [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]


def _wait_for(pred, secs=5.0):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


def _front(model, messages, tools):
    """Dispatch on the first request; afterwards answer in words (a status question)."""
    status = [m["content"] for m in messages if m["role"] == "user" and "(Live worker status" in str(m.get("content", ""))]
    if status:
        return {"message": {"role": "assistant", "content": "Status: " + status[0]}}
    return {"message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def _setup(tmp_path):
    inp, feed = _pipe()
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out, allow=[])
    main = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    result: dict = {}

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], enable_mcp=False)

        def run(task, images=None):
            result["cmd"] = w.ws.run_command("echo approved-and-ran")
            return "worker done"

        w.run = run  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, worker_factory=factory, chat_fn=_front)
    th = threading.Thread(target=agent.json_repl, args=(main,), kwargs={"inp": inp, "orchestrator": orch},
                          daemon=True)
    th.start()
    return feed, out, result, th


def test_status_question_answered_while_worker_waits_for_approval(tmp_path: Path):
    feed, out, result, th = _setup(tmp_path)
    _send(feed, {"type": "task", "text": "do the thing"})
    assert _wait_for(lambda: any(e["type"] == "approve_command" for e in _events(out)))
    _send(feed, {"type": "task", "text": "what is going on?"})
    assert _wait_for(lambda: any(e["type"] == "orch_reply" for e in _events(out))), _events(out)
    reply = [e for e in _events(out) if e["type"] == "orch_reply"][0]["text"]
    assert "waiting for the person to approve the command" in reply and "echo approved-and-ran" in reply
    # ... and the approval click still reaches the worker afterwards
    appr = [e for e in _events(out) if e["type"] == "approve_command"][0]
    _send(feed, {"type": "approval", "id": appr["id"], "approved": True})
    assert _wait_for(lambda: any(e["type"] == "done" for e in _events(out))), _events(out)
    assert result["cmd"].startswith("exit code 0") and "approved-and-ran" in result["cmd"]
    _send(feed, {"type": "quit"})
    th.join(3)


def test_a_mid_run_question_reaches_a_model_that_takes_only_a_first_system_message(tmp_path: Path):
    """Qwen's template refused the status as a system message in mid-chat, so each question got the canned line."""
    sent = []

    def strict(model, messages, tools):
        if any(m["role"] == "system" for m in messages[1:]):
            raise RuntimeError("System message must be at the beginning")
        sent.append(messages[-1])
        return {"message": {"role": "assistant", "content": "It is reading a.py."}}

    ui = agent.JsonUI(inp=io.StringIO(), out=io.StringIO())
    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, chat_fn=strict)
    orch.busy = True
    assert orch.submit("how far are you?", images=["aGk="]) == ("It is reading a.py.", True)
    assert sent[0]["content"].startswith("how far are you?\n\n(Live worker status") and sent[0]["images"] == ["aGk="]
    assert not any("Live worker status" in str(m["content"]) for m in orch.messages[1:])


def test_approval_never_lost_to_main_loop(tmp_path: Path):
    """Repeat a few times: before the fix the main loop's queue read won about half the races."""
    for _ in range(5):
        feed, out, result, th = _setup(tmp_path)
        _send(feed, {"type": "task", "text": "do the thing"})
        assert _wait_for(lambda out=out: any(e["type"] == "approve_command" for e in _events(out)))
        appr = [e for e in _events(out) if e["type"] == "approve_command"][0]
        _send(feed, {"type": "approval", "id": appr["id"], "approved": True})
        assert _wait_for(lambda out=out: any(e["type"] == "done" for e in _events(out)), 3), _events(out)
        _send(feed, {"type": "quit"})
        th.join(3)


def test_waiting_on_person_sends_heartbeats(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent, "HEARTBEAT_SECONDS", 0.2)
    feed, out, result, th = _setup(tmp_path)
    _send(feed, {"type": "task", "text": "do the thing"})
    assert _wait_for(lambda: any(e["type"] == "heartbeat" and e.get("what") == "person" for e in _events(out)))
    _send(feed, {"type": "cancel"})
    assert _wait_for(lambda: "cmd" in result)
    assert result["cmd"].startswith("STOPPED by the person before the command ran")
    _send(feed, {"type": "quit"})
    th.join(3)


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=[], auto_edit=True, color=False)
        self.beats = []

    def approve_command(self, command):
        return True

    def info(self, text):
        pass

    def heartbeat(self, state):
        self.beats.append(state)


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_silent_command_times_out_and_kills_children(tmp_path: Path, monkeypatch):
    """The old loop read stdout to EOF before applying the timeout, so a silent command hung forever,
    and only the shell was killed. Now: hard deadline, whole tree killed, typed result."""
    monkeypatch.setattr(agent, "HEARTBEAT_SECONDS", 0.3)
    monkeypatch.setattr(workspace, "HEARTBEAT_SECONDS", 0.3)  # run_command lives in workspace.py
    ui = _UI()
    ws = agent.Workspace(tmp_path.resolve(), ui)
    pidfile = tmp_path / "child.pid"
    t0 = time.monotonic()
    res = ws.run_command(f"sleep 300 & echo $! > {pidfile}; wait", timeout=2)
    took = time.monotonic() - t0
    assert res.startswith("TIMED OUT after 2 seconds"), res
    assert "Likely causes" in res and "waiting for input" in res  # #635: cause + alternative
    assert took < 10
    assert ui.beats and ui.beats[0]["what"] == "command"
    child = int(pidfile.read_text().strip())
    time.sleep(0.3)
    try:
        os.kill(child, 0)
    except ProcessLookupError:
        return
    # Killed but not reaped (a container whose PID 1 does not reap orphans): a zombie is dead too.
    stat = Path(f"/proc/{child}/stat")
    assert stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] == "Z", "child still running"


def test_timeout_is_capped(tmp_path: Path):
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    assert ws.run_command("echo hi", timeout=10**9).startswith("exit code 0")


@pytest.mark.parametrize("cmd", ["notes/rail.css", '/bin/bash -c "notes/rail.css"', "bash -c notes/rail.css"])
def test_bare_file_path_is_read_not_run(tmp_path: Path, cmd):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "rail.css").write_text(".a { color: red; }\n")

    class Strict(_UI):
        def approve_command(self, command):
            raise AssertionError("a bare file path must not reach the approval card")

    res = agent.Workspace(tmp_path.resolve(), Strict()).run_command(cmd)
    assert res.startswith("error: [fix-arg] NOT RUN: notes/rail.css is a file, not a command")
    assert "color: red" in res


def test_real_commands_still_run(tmp_path: Path):
    (tmp_path / "run.sh").write_text("#!/bin/sh\necho ran\n")
    (tmp_path / "run.sh").chmod(0o755)
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    assert "ran" in ws.run_command("./run.sh")
    assert ws.run_command("ls").startswith("exit code 0")
