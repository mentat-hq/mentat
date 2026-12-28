"""Live SSH activity for the Hosts view: what mentat is running on which host right now, Stop, and job ends.

Fake ssh (subprocess.run patched); the activity registry is shared by every SSHManager in the process.
"""

from __future__ import annotations

import subprocess
import threading
import time
from unittest.mock import patch

import pytest

from mentat import ssh
from mentat.ssh import SSHManager


@pytest.fixture
def mgr(tmp_path):
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host box\n  HostName 10.0.0.5\n")
    ssh.ACTIVITY.clear()
    yield SSHManager(config_path=cfg, rules_path=tmp_path / "hosts.json", local_hosts={"desk"},
                     control_dir=tmp_path / "sock", known_hosts_path=tmp_path / "kh")
    ssh.ACTIVITY.clear()


def test_a_running_command_is_listed_then_removed(mgr):
    seen = []
    ssh.ACTIVITY.listen(lambda active, seq: seen.append([(a["host"], a["what"], a["kind"]) for a in active]))
    gate = threading.Event()

    def slow(cmd, **kw):
        if "-G" not in cmd:
            gate.wait(2)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.subprocess.run", side_effect=slow):
        t = threading.Thread(target=mgr.remote_exec, args=("box", "apt list --upgradable"))
        t.start()
        for _ in range(50):
            if ssh.ACTIVITY.snapshot():
                break
            time.sleep(0.02)
        snap = ssh.ACTIVITY.snapshot()
        assert [(a["host"], a["what"], a["kind"]) for a in snap] == [("box", "apt list --upgradable", "cmd")]
        gate.set()
        t.join(3)
    assert ssh.ACTIVITY.snapshot() == []
    assert seen[0] == [("box", "apt list --upgradable", "cmd")] and seen[-1] == []


def test_commands_record_their_remote_pid_so_stop_can_end_them(mgr):
    fake_ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=fake_ok) as run:
        mgr.remote_exec("box", "sleep 100")
        sent = run.call_args_list[-1].args[0][-1]
    assert sent.startswith("mkdir -p ~/.cache/mentat-jobs && chmod 700 ~/.cache/mentat-jobs && echo $$ > ~/.cache/mentat-jobs/run-")
    assert sent.endswith("sleep 100")


def test_stop_kills_a_running_command_on_its_host(mgr):
    ssh.ACTIVITY.add({"id": "abcd1234", "host": "box", "what": "sleep 100", "kind": "cmd", "since": 1}, mgr)
    fake_ok = subprocess.CompletedProcess(["ssh"], 0, stdout="", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=fake_ok) as run:
        assert ssh.ACTIVITY.stop("abcd1234")
        sent = run.call_args_list[-1].args[0][-1]
    assert "run-abcd1234.pid" in sent and "kill -s TERM -- -" in sent
    assert not ssh.ACTIVITY.stop("nope0000")


def test_jobs_stay_listed_until_the_watcher_sees_them_end(mgr):
    ends = []
    ssh.ACTIVITY.on_job_end = lambda job, st: ends.append((job["host"], job["what"], st["state"], st["exit"]))
    states = iter(["__STATE running\nstep 1\n", "__STATE done 0\nstep 2\n"])

    def fake(cmd, **kw):
        last = cmd[-1] if cmd else ""
        if "__STATE" in last:
            return subprocess.CompletedProcess(cmd, 0, stdout=next(states), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="started\n", stderr="")
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        job = mgr.job_start("box", "make world", watch_every=0.05)
        assert [a["kind"] for a in ssh.ACTIVITY.snapshot()] == ["job"]
        for _ in range(100):
            if ends:
                break
            time.sleep(0.02)
    assert ends == [("box", "make world", "done", 0)]
    assert ssh.ACTIVITY.snapshot() == []
    assert job


def test_stop_a_job_kills_its_tmux_session(mgr):
    ssh.ACTIVITY.add({"id": "beef0001", "host": "box", "what": "make", "kind": "job", "since": 1}, mgr)
    fake_ok = subprocess.CompletedProcess(["ssh"], 0, stdout="", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=fake_ok) as run:
        assert ssh.ACTIVITY.stop("beef0001")
        sent = run.call_args_list[-1].args[0][-1]
    assert "tmux kill-session -t mentat-beef0001" in sent and "beef0001.pid" in sent


def test_snapshot_puts_activity_on_its_host_row(mgr):
    ssh.ACTIVITY.add({"id": "abcd1234", "host": "box", "what": "df -h", "kind": "cmd", "since": 1}, mgr)
    with patch("mentat.ssh.subprocess.run", return_value=subprocess.CompletedProcess(["ssh"], 255, "", "")):
        row = mgr.hosts_snapshot()[0]
    assert row["active"] == [{"id": "abcd1234", "what": "df -h", "kind": "cmd", "since": 1}]


def test_agent_streams_activity_and_job_ends_to_the_panel(tmp_path, mgr):
    from mentat import agent as agent_mod
    events = []

    class UI(agent_mod.TerminalUI):
        def emit(self, ev):
            events.append(ev)
    ui = UI()
    agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, attribution=False)
    ssh.ACTIVITY.add({"id": "abcd1234", "host": "box", "what": "df -h", "kind": "cmd", "since": 1}, mgr)
    assert events[-1] == {"type": "ssh_activity", "seq": ssh.ACTIVITY.seq,
                          "active": [{"id": "abcd1234", "host": "box", "what": "df -h", "kind": "cmd", "since": 1}]}
    ssh.ACTIVITY.on_job_end({"id": "beef0001", "host": "box", "what": "make", "kind": "job", "since": 1},
                            {"state": "done", "exit": 2, "output": "boom"})
    assert events[-1] == {"type": "ssh_job_end", "host": "box", "what": "make", "state": "done", "exit": 2}
    sent = []
    with patch("mentat.ssh.subprocess.run", return_value=subprocess.CompletedProcess(["ssh"], 0, "", "")):
        agent_mod.hosts_message(type("U", (), {"emit": lambda self, ev: sent.append(ev)})(),
                                type("A", (), {"ssh": mgr})(), {"type": "host_stop", "id": "abcd1234"})
    assert sent[-1]["type"] == "hosts"


def test_every_change_numbers_the_list_so_a_late_one_can_be_dropped(mgr):
    """The Hosts reply and the activity stream come from different threads: the panel keeps the newest by seq."""
    seqs = []
    ssh.ACTIVITY.listen(lambda active, seq: seqs.append((seq, len(active))))
    s0 = ssh.ACTIVITY.seq
    ssh.ACTIVITY.add({"id": "abcd1234", "host": "box", "what": "x", "kind": "cmd", "since": 1}, mgr)
    ssh.ACTIVITY.remove("abcd1234")
    ssh.ACTIVITY.remove("abcd1234")  # gone already: no change, no event
    assert seqs == [(s0 + 1, 1), (s0 + 2, 0)]


def test_a_stopped_command_says_it_was_stopped(mgr):
    gate = threading.Event()
    out = {}

    def run(cmd, **kw):
        if "-G" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if "run-" in cmd[-1] and "kill" not in cmd[-1]:
            gate.wait(3)
            return subprocess.CompletedProcess(cmd, 255, stdout="", stderr="")
        gate.set()
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    with patch("mentat.ssh.subprocess.run", side_effect=run):
        t = threading.Thread(target=lambda: out.update(r=mgr.remote_exec("box", "sleep 60")))
        t.start()
        for _ in range(100):
            if ssh.ACTIVITY.snapshot():
                break
            time.sleep(0.01)
        assert ssh.ACTIVITY.stop(ssh.ACTIVITY.snapshot()[0]["id"])
        t.join(5)
    assert out["r"].startswith("STOPPED by the person on box before it finished: sleep 60")
    assert not ssh.ACTIVITY._stopped


def test_ctrl_c_ends_the_command_on_its_host_and_the_run(mgr, monkeypatch):
    killed = []

    def press(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(mgr, "_exec", press)
    monkeypatch.setattr(mgr, "kill_there", lambda host, run_id, wait=True: killed.append(host))
    with pytest.raises(KeyboardInterrupt):
        mgr.remote_exec("nas", "sleep 60")
    assert killed == ["nas"] and not mgr.as_root
