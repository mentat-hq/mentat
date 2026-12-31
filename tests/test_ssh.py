"""Unit tests for the SSH module (hosts registry, ControlMaster, self-guard, remote tools)."""

from __future__ import annotations

import os
import shlex
import subprocess
import threading
import time
from unittest.mock import patch

import pytest

from mentat import ssh, stopping
from mentat.ssh import SSHManager, parse_ssh_config


def test_parse_ssh_config_skips_wildcards(tmp_path):
    cfg = tmp_path / "config"
    cfg.write_text(
        "# homelab hosts\n"
        "Host *\n"
        "  ServerAliveInterval 60\n\n"
        "Host loki\n"
        "  HostName 192.0.2.243\n"
        "  User dev\n"
        "  Port 2222\n"
        "  IdentityFile ~/.ssh/id_ed25519\n"
    )
    hosts = parse_ssh_config(cfg)
    assert len(hosts) == 1
    assert hosts[0].alias == "loki"
    assert hosts[0].hostname == "192.0.2.243"
    assert hosts[0].user == "dev"
    assert hosts[0].port == 2222


def test_refuses_self_ssh(tmp_path):
    cfg = tmp_path / "config"
    cfg.write_text("Host desk\n  HostName 192.0.2.10\n")
    mgr = SSHManager(config_path=cfg, local_hosts={"desk", "192.0.2.10"}, control_dir=tmp_path / "sock")
    with pytest.raises(ValueError, match="Refusing to SSH into this machine"):
        mgr.build_ssh_cmd("desk", "uptime")
    with pytest.raises(ValueError, match="Refusing to SSH into this machine"):
        mgr.build_ssh_cmd("localhost", "uptime")


def test_controlmaster_and_remote_tools(tmp_path):
    mgr = SSHManager(config_path=tmp_path / "none", local_hosts={"desk"}, control_dir=tmp_path / "sock")
    cmd = mgr.build_ssh_cmd("loki", "uptime")
    assert "ControlMaster=auto" in cmd
    assert "BatchMode=yes" in cmd
    assert cmd[-2:] == ["loki", "uptime"]

    fake_ok = subprocess.CompletedProcess(cmd, 0, stdout="line1\nline2\n", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=fake_ok) as m_run:
        out = mgr.remote_read("loki", "/etc/hosts", 1, 10)
        assert "line1" in out
        assert "sed -n '1,10p' /etc/hosts" in m_run.call_args[0][0][-1]

        w_out = mgr.remote_write("loki", "/tmp/a.txt", "hello world\n")
        assert "line1" in w_out
        assert "base64 -d > /tmp/a.txt" in m_run.call_args[0][0][-1]

    far = tmp_path / "it's far/a b.txt"
    with patch("mentat.ssh.subprocess.run", return_value=fake_ok) as m_run:
        mgr.remote_write("loki", str(far), text := "it's 5 $HOME\n\\ß\n")
    subprocess.run(["sh", "-c", m_run.call_args[0][0][-1]], check=True, cwd=tmp_path, env={**os.environ, "HOME": str(tmp_path)})  # as the other computer runs it
    assert far.read_text(encoding="utf-8") == text


def test_agent_exposes_and_calls_ssh_tools(tmp_path):
    from mentat import agent as agent_mod
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host loki\n  HostName 192.0.2.243\n")
    ui = agent_mod.TerminalUI()
    approved = []
    ui.approve_remote = lambda host, text, remember: (approved.append(f"{host}$ {text}") or True, None)
    a = agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, attribution=False)
    a.ssh = SSHManager(config_path=cfg, local_hosts={"desk"}, control_dir=tmp_path / "sock",
                       rules_path=tmp_path / "hosts.json")
    names = {t["function"]["name"] for t in a.tools()}
    assert {"remote_read", "remote_write", "remote_exec"}.issubset(names)
    fake_ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.stopping.run", return_value=fake_ok):
        assert a.call("remote_read", {"host": "loki", "path": "/etc/hostname"}) == "ok"
        assert not approved  # remote_read is read-only
        assert a.call("remote_exec", {"host": "loki", "command": "uptime"}) == "ok"
        assert not approved  # looks only: runs without a card
        assert a.call("remote_exec", {"host": "loki", "command": "docker restart web"}) == "ok"
        assert approved == ["loki$ docker restart web"]


def test_remember_ssh_users_and_format(tmp_path):
    from mentat import ssh
    store = tmp_path / "ssh_users.json"
    assert ssh.extract_ssh_user_host("ssh -o BatchMode=yes dev@192.0.2.243 uptime") == (
        "dev",
        "192.0.2.243",
    )
    ssh.remember_ssh_user("192.0.2.243", "dev", path=store)
    assert ssh.load_ssh_users(store) == {"192.0.2.243": ["dev"]}
    assert "192.0.2.243=dev" in ssh.format_ssh_users(store)

    # Adding a second username promotes it to default while keeping the previous one
    ssh.remember_ssh_user("192.0.2.243", "admin", path=store)
    assert ssh.load_ssh_users(store) == {"192.0.2.243": ["admin", "dev"]}
    assert "192.0.2.243=admin (default) | dev" in ssh.format_ssh_users(store)


def test_stop_ends_a_remote_job_start_and_says_it_may_have_begun(tmp_path, monkeypatch):
    ssh.ACTIVITY.clear()
    m = SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    up, hold, ran = tmp_path / "up", tmp_path / "hold", tmp_path / "ran"
    os.mkfifo(up)
    os.mkfifo(hold)
    started = threading.Event()
    threading.Thread(target=lambda: (up.read_text(), started.set()), daemon=True).start()

    def fake_cmd(_host: str, cmd: str) -> list[str]:
        body = cmd.replace("command -v tmux", "false")
        return ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; echo > {shlex.quote(str(up))}; read < {shlex.quote(str(hold))}; {body}"]

    monkeypatch.setattr(m, "build_ssh_cmd", fake_cmd)
    m.cancel = threading.Event()
    got = []

    def run():
        try:
            got.append(m.job_start("box", f"touch {shlex.quote(str(ran))}; sleep 10", watch_every=60))
        except OSError as e:
            got.append(e)

    t = threading.Thread(target=run)
    t.start()
    try:
        assert started.wait(5)
        m.cancel.set()
        t.join(5)
        assert not t.is_alive() and not ran.exists() and len(ssh.ACTIVITY.snapshot()) == 1
        assert len(got) == 1 and isinstance(got[0], OSError)
        msg = str(got[0])
        assert "may have begun" in msg and 'remote_job_status(host="box", job="' in msg
        assert "was stopped" not in msg.lower() and "nothing ran" not in msg.lower()
    finally:
        if t.is_alive():
            threading.Thread(target=hold.write_text, args=("",), daemon=True).start()
            t.join(2)
        if got and isinstance(got[0], str):
            ssh.ACTIVITY.stop(got[0])
        ssh.ACTIVITY.clear()


def test_a_job_that_began_as_stop_came_stays_listed_and_can_be_ended(tmp_path, monkeypatch):
    ssh.ACTIVITY.clear()
    m = SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    m.cancel = threading.Event()
    real, reached = m._run, [True]

    def slow(host, cmd, timeout, stdin=None, cancel=None):    # the host did it, and its answer comes too late
        out = real(host, cmd, timeout, stdin, None)
        if cancel is not None:
            m.cancel.set()
            raise stopping.Stopped("stopped")
        return out
    monkeypatch.setattr(m, "_run", slow)
    monkeypatch.setattr(m, "build_ssh_cmd", lambda _h, cmd: ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; {cmd.replace('command -v tmux', 'false')}" if reached[0] else "exit 255"])
    try:
        with pytest.raises(OSError, match="may have begun"):
            m.job_start("box", "sleep 30", watch_every=60)
        (job,) = [a["id"] for a in ssh.ACTIVITY.snapshot()]
        end = time.monotonic() + 5
        while m.job_status("box", job)["state"] != "running":
            assert time.monotonic() < end
            time.sleep(0.01)
        reached[0] = False
        with pytest.raises(OSError, match="could not end the job"):
            ssh.ACTIVITY.stop(job)
        assert ssh.ACTIVITY.snapshot()
        reached[0] = True
        assert ssh.ACTIVITY.stop(job) and not ssh.ACTIVITY.snapshot() and m.job_status("box", job)["state"] == "done"
    finally:
        ssh.ACTIVITY.clear()


def test_remote_job_start_works_normally_and_agent_reports_interrupted_start(tmp_path, monkeypatch):
    from mentat import agent as agent_mod
    ssh.ACTIVITY.clear()
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host box\n  HostName 192.0.2.5\n")
    m = SSHManager(config_path=cfg, rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    ran = tmp_path / "ran"
    monkeypatch.setattr(m, "build_ssh_cmd", lambda _h, cmd: ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; {cmd.replace('command -v tmux', 'false')}"])
    m.cancel = threading.Event()
    try:
        job = m.job_start("box", f"touch {shlex.quote(str(ran))}", watch_every=60)
        assert ssh.JOB_ID.fullmatch(job) and [a["id"] for a in ssh.ACTIVITY.snapshot()] == [job]
        end = time.monotonic() + 5
        while not (tmp_path / ".cache/mentat-jobs" / f"{job}.exit").exists():
            assert time.monotonic() < end
            time.sleep(0.01)
        assert ran.exists() and m.job_status("box", job)["exit"] == 0

        # Everyday read-only remote_job_start through Agent runs with no card and no refusal; a stopped start omits [retry].
        ui = agent_mod.TerminalUI()
        asked = []
        ui.approve_remote = lambda host, text, rem: (asked.append(text) or True, None)
        a = agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, attribution=False)
        a.ssh = m
        out = a.call("remote_job_start", {"host": "box", "command": "uptime"})
        assert out.startswith("started job ") and "remote_job_status" in out and not asked

        monkeypatch.setattr(m, "_run", lambda *args, **kw: (a.cancel.set(), (_ for _ in ()).throw(stopping.Stopped("stopped"))))
        stopped = a.call("remote_job_start", {"host": "box", "command": "uptime"})
        assert not stopped.startswith("error: [retry]") and "may have begun" in stopped and "remote_job_status" in stopped
    finally:
        ssh.ACTIVITY.clear()


@pytest.mark.parametrize("cut", ["stop", "timeout", "ctrl-c"])
def test_a_job_that_begins_after_its_start_was_cut_short_stays_listed(tmp_path, monkeypatch, cut):
    ssh.ACTIVITY.clear()
    ended = []
    monkeypatch.setattr(ssh.ACTIVITY, "on_job_end", lambda item, st: ended.append(st["state"]))
    m = SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    m.cancel = threading.Event()
    real, late = m._run, []

    def slow(host, cmd, timeout, stdin=None, cancel=None):    # the host is slow: it begins only later
        if cancel is None:
            return real(host, cmd, timeout, stdin, None)
        late.append(cmd)
        if cut == "stop":
            m.cancel.set()
        raise {"stop": stopping.Stopped("stopped"), "timeout": subprocess.TimeoutExpired("ssh", timeout), "ctrl-c": KeyboardInterrupt()}[cut]
    monkeypatch.setattr(m, "_run", slow)
    monkeypatch.setattr(m, "build_ssh_cmd", lambda _h, cmd: ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; {cmd.replace('command -v tmux', 'false')}"])
    polls, status = [], m.job_status
    monkeypatch.setattr(m, "job_status", lambda *a, **k: (polls.append(status(*a, **k)), polls[-1])[1])

    def until(what):
        end = time.monotonic() + 10
        while not what():
            assert time.monotonic() < end
            time.sleep(0.01)
    try:
        with pytest.raises(KeyboardInterrupt if cut == "ctrl-c" else OSError):
            m.job_start("box", "sleep 0.5; exit 3", watch_every=0.05)
        until(lambda: len(polls) > 1)
        assert polls[0]["state"] == "gone" and len(ssh.ACTIVITY.snapshot()) == 1
        real("box", late[0], 10)
        until(lambda: ended)
        assert ended == ["done"] and not ssh.ACTIVITY.snapshot()
    finally:
        ssh.ACTIVITY.clear()


def test_a_job_that_ends_while_its_state_is_read_is_done_and_not_gone(tmp_path, monkeypatch):
    m = SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    jobs = tmp_path / ".cache/mentat-jobs"
    jobs.mkdir(parents=True)
    (jobs / "0a1b2c3d.pid").write_text("1")
    ends = f"kill() {{ echo 3 > {shlex.quote(str(jobs / '0a1b2c3d.exit'))}; return 1; }}"  # the job ends just before mentat looks for its process
    monkeypatch.setattr(m, "build_ssh_cmd", lambda _h, cmd: ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; {ends}; {cmd}"])
    st = m.job_status("box", "0a1b2c3d")
    assert (st["state"], st["exit"]) == ("done", 3)


def test_a_job_ended_before_it_began_does_not_begin_later(tmp_path, monkeypatch):
    ssh.ACTIVITY.clear()
    m = SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    m.cancel = threading.Event()
    real, late = m._run, []

    def never(host, cmd, timeout, stdin=None, cancel=None):
        if cancel is None:
            return real(host, cmd, timeout, stdin, None)
        late.append(cmd)
        raise stopping.Stopped("stopped")
    monkeypatch.setattr(m, "_run", never)
    monkeypatch.setattr(m, "build_ssh_cmd", lambda _h, cmd: ["bash", "-c", f"export HOME={shlex.quote(str(tmp_path))}; {cmd.replace('command -v tmux', 'false')}"])
    try:
        with pytest.raises(OSError, match="may have begun"):
            m.job_start("box", f"touch {shlex.quote(str(tmp_path / 'ran'))}", watch_every=60)
        (job,) = [a["id"] for a in ssh.ACTIVITY.snapshot()]
        assert ssh.ACTIVITY.stop(job) and not ssh.ACTIVITY.snapshot()    # the host has no folder for jobs yet
        real("box", late[0], 10)
        time.sleep(0.3)
        assert not (tmp_path / "ran").exists() and not (tmp_path / f".cache/mentat-jobs/{job}.pid").exists()
    finally:
        ssh.ACTIVITY.clear()
