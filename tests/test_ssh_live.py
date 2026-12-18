"""Live SSH tests against throwaway Docker hosts (scripts/ssh-test-hosts.sh). Skipped unless MENTAT_SSH_HOSTS
points at the folder that script wrote. Never touches ~/.ssh or a real host.

    scripts/ssh-test-hosts.sh up && MENTAT_SSH_HOSTS=/tmp/mentat-ssh-hosts uv run --group dev pytest -q tests/test_ssh_live.py
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from mentat.ssh import SSHManager

HOSTS = Path(os.environ.get("MENTAT_SSH_HOSTS", "/nonexistent"))
pytestmark = pytest.mark.skipif(not (HOSTS / "ssh_config").is_file() or not shutil.which("ssh"),
                                reason="no throwaway ssh hosts (scripts/ssh-test-hosts.sh up)")


@pytest.fixture
def mgr(tmp_path):
    rules = tmp_path / "hosts.json"
    rules.write_text((HOSTS / "hosts.json").read_text())
    m = SSHManager(config_path=HOSTS / "ssh_config", rules_path=rules, local_hosts={"odin"},
                   control_dir=Path("/tmp") / f"mentat-cm-{os.getpid()}-{tmp_path.name[-6:]}")
    yield m
    for h in ("test-plain", "test-pw", "test-ro"):
        m.disconnect(h)
    shutil.rmtree(m.control_dir, ignore_errors=True)


def _agent(tmp_path, mgr, answers):
    from mentat import agent as agent_mod
    ui = agent_mod.TerminalUI()
    cards = []

    def approve_remote(host, text, remember):
        cards.append((host, text, remember))
        return answers.pop(0) if answers else (False, None)
    ui.approve_remote = approve_remote
    a = agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, enable_mcp=False, attribution=False)
    a.ssh = mgr
    return a, cards


def test_exec_uses_a_persistent_connection(mgr):
    assert not mgr.connected("test-plain")
    assert mgr.remote_exec("test-plain", "whoami") == "mentat"
    assert mgr.connected("test-plain")  # ControlMaster stays up for the next command
    assert mgr.remote_exec("test-plain", "echo again") == "again"
    assert mgr.disconnect("test-plain")
    assert not mgr.connected("test-plain")


def test_write_then_read_roundtrip(mgr):
    text = "line one\nline 'two' with $HOME and `ticks`\n"
    mgr.remote_write("test-plain", "/tmp/mentat-test/notes.txt", text)
    assert mgr.remote_read("test-plain", "/tmp/mentat-test/notes.txt") == text.strip()


def test_hosts_snapshot_shows_live_connections(mgr):
    mgr.remote_exec("test-plain", "true")
    by = {h["alias"]: h for h in mgr.hosts_snapshot()}
    assert by["test-plain"]["connected"] and not by["test-ro"]["connected"]
    assert by["test-ro"]["mode"] == "read-only"


def test_agent_on_real_hosts(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [(False, None), (False, None)])
    # read-only host: looking works, writing and changing are refused without a card
    assert a.call("remote_exec", {"host": "test-ro", "command": "cat /etc/hostname"}).strip()
    out = a.call("remote_write", {"host": "test-ro", "path": "/tmp/x", "content": "x"})
    assert out.startswith("NOT RUN") and "read-only" in out
    out = a.call("remote_exec", {"host": "test-ro", "command": "touch /tmp/ro-was-here"})
    assert out.startswith("NOT RUN")
    assert "No such file" in a.call("remote_exec", {"host": "test-ro", "command": "ls /tmp/ro-was-here"})
    assert not cards
    # dangerous and credentials ask every time; declining runs nothing
    out = a.call("remote_exec", {"host": "test-plain", "command": "sudo touch /root/declined"})
    assert out.startswith("NOT RUN") and "runs as root" in cards[-1][2]["why"]
    assert "No such file" in mgr.remote_exec("test-plain", "sudo -n ls /root/declined")
    out = a.call("remote_read", {"host": "test-plain", "path": "/home/mentat/.ssh/authorized_keys"})
    assert out.startswith("NOT RUN") and "credentials" in cards[-1][2]["why"]


# ---------- phase 2: prompts as cards, tmux jobs ----------

def _pw_mgr(tmp_path, answers):
    m = SSHManager(config_path=HOSTS / "ssh_config", rules_path=tmp_path / "hosts.json", local_hosts={"odin"},
                   control_dir=Path("/tmp") / f"mentat-cm-{os.getpid()}-{tmp_path.name[-6:]}",
                   known_hosts_path=tmp_path / "known_hosts")
    asked = []

    def prompt(kind, host, info):
        asked.append(kind)
        return answers[kind]
    m.prompt = prompt
    return m, asked


def test_host_key_password_and_sudo_prompts(tmp_path):
    m, asked = _pw_mgr(tmp_path, {"hostkey": True, "password": "sandworm", "sudo": "sandworm"})
    try:
        assert m.remote_exec("test-pw", "whoami") == "mentat"
        assert asked == ["hostkey", "password"]
        assert "ssh-ed25519" in m.known_hosts_path.read_text()
        assert m.connected("test-pw")
        assert m.remote_exec("test-pw", "echo reused") == "reused"
        assert asked == ["hostkey", "password"]  # the session is reused: no new prompt
        out = m.remote_exec("test-pw", "sudo id -u && sudo whoami | cat")
        assert out == "0\nroot" and asked[-1] == "sudo"
        assert "sandworm" not in out
    finally:
        m.disconnect("test-pw")
        shutil.rmtree(m.control_dir, ignore_errors=True)


def test_wrong_passwords_fail_cleanly(tmp_path):
    m, asked = _pw_mgr(tmp_path, {"hostkey": True, "password": "not-it", "sudo": "not-it"})
    try:
        out = m.remote_exec("test-pw", "whoami")
        assert out.startswith("FAILED") and "password" in out and "not-it" not in out
        m.prompt = lambda kind, host, info: {"password": "sandworm", "sudo": "not-it"}.get(kind, True)
        assert m.remote_exec("test-pw", "whoami") == "mentat"
        out = m.remote_exec("test-pw", "sudo id -u")
        assert out.startswith("FAILED") and "not-it" not in out
    finally:
        m.disconnect("test-pw")
        shutil.rmtree(m.control_dir, ignore_errors=True)


def test_changed_host_key_is_refused(tmp_path):
    import subprocess
    m, asked = _pw_mgr(tmp_path, {"hostkey": True, "password": "sandworm", "sudo": "x"})
    ip = m.resolved("test-pw")["hostname"]
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(tmp_path / "fake")], check=True)
    m.known_hosts_path.write_text(f"{ip} " + " ".join((tmp_path / "fake.pub").read_text().split()[:2]) + "\n")
    out = m.remote_exec("test-pw", "whoami")
    assert out.startswith("REFUSED") and "CHANGED" in out and asked == []


@pytest.mark.skipif(not shutil.which("docker"), reason="needs docker to cut the connection on the host side")
def test_tmux_job_survives_a_dropped_connection(mgr):
    import subprocess
    import time
    job = mgr.job_start("test-plain", "for i in $(seq 1 6); do echo tick $i; sleep 1; done")
    time.sleep(1.5)
    assert mgr.job_status("test-plain", job)["state"] == "running"
    # Cut every connection: our ControlMaster, and every sshd session of the user on the host.
    mgr.disconnect("test-plain")
    subprocess.run(["docker", "exec", "mentat-ssh-plain", "pkill", "-f", "sshd: mentat"], check=False)
    assert not mgr.connected("test-plain")
    deadline = time.time() + 20
    st = mgr.job_status("test-plain", job)  # reconnects by itself
    while st["state"] == "running" and time.time() < deadline:
        time.sleep(1)
        st = mgr.job_status("test-plain", job)
    assert st == {"state": "done", "exit": 0, "output": "\n".join(f"tick {i}" for i in range(1, 7))}
    # A failing job reports its exit code.
    bad = mgr.job_start("test-plain", "echo nope; exit 3")
    time.sleep(1.5)
    assert mgr.job_status("test-plain", bad) == {"state": "done", "exit": 3, "output": "nope"}


# ---------- Hosts view: terminal button and live activity ----------

def test_terminal_argv_reuses_mentats_live_session(mgr):
    import subprocess
    mgr.remote_exec("test-plain", "true")  # mentat opens the connection
    argv = mgr.terminal_argv("test-plain", resume=False)
    res = subprocess.run(argv + ["echo from-terminal; pgrep -c sshd"], capture_output=True, text=True, timeout=20,
                         stdin=subprocess.DEVNULL)
    assert res.stdout.startswith("from-terminal")
    assert mgr.connected("test-plain")


def test_terminal_is_resumable_after_the_tab_closes(mgr):
    """Closing the terminal tab kills the local ssh; the shell on the host must still be there for the next open."""
    import os
    import pty
    import subprocess
    import time
    if "yes" not in mgr.remote_exec("test-plain", "command -v tmux >/dev/null && echo yes || echo no"):
        pytest.skip("test host has no tmux")
    mgr.remote_exec("test-plain", "tmux kill-session -t mentat-term 2>/dev/null; rm -f /tmp/resume-mark; true")

    term = "xterm-256color"

    def open_tab():
        master, slave = pty.openpty()
        p = subprocess.Popen(mgr.terminal_argv("test-plain"), stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                             env={**os.environ, "TERM": term})  # VS Code terminals set xterm-256color; CI has no TERM
        os.close(slave)
        return p, master

    # A terminal type the host can't drive: tmux refuses to start, and the person still gets a plain shell.
    term = "dumb"
    p, fd = open_tab()
    time.sleep(2.5)
    os.write(fd, b"echo plain-shell > /tmp/resume-mark\n")
    time.sleep(1.5)
    p.kill(); p.wait(); os.close(fd)
    assert "plain-shell" in mgr.remote_exec("test-plain", "cat /tmp/resume-mark; rm -f /tmp/resume-mark")

    term = "xterm-256color"
    p, fd = open_tab()
    time.sleep(2.5)
    os.write(fd, b"export RESUME_VAR=kept-$$; echo $RESUME_VAR > /tmp/resume-mark\n")
    time.sleep(1.5)
    p.kill(); p.wait(); os.close(fd)  # the tab is closed
    first = mgr.remote_exec("test-plain", "cat /tmp/resume-mark; tmux has-session -t mentat-term && echo alive")
    assert "kept-" in first and "alive" in first
    p, fd = open_tab()  # the same button again: same shell, its variable still set
    time.sleep(2.5)
    os.write(fd, b"echo again-$RESUME_VAR > /tmp/resume-mark\n")
    time.sleep(1.5)
    p.kill(); p.wait(); os.close(fd)
    second = mgr.remote_exec("test-plain", "cat /tmp/resume-mark")
    mgr.remote_exec("test-plain", "tmux kill-session -t mentat-term 2>/dev/null; true")
    assert "again-kept-" in second


def test_stop_ends_a_running_command_and_a_job(mgr):
    import threading
    import time
    from mentat import ssh as ssh_mod
    out = {}
    t = threading.Thread(target=lambda: out.update(r=mgr.remote_exec("test-plain", "sleep 30; echo late", timeout=40)))
    started = time.time()
    t.start()
    for _ in range(100):
        act = [a for a in ssh_mod.ACTIVITY.snapshot() if a["what"].startswith("sleep 30")]
        if act:
            break
        time.sleep(0.05)
    time.sleep(1)
    assert ssh_mod.ACTIVITY.stop(act[0]["id"])
    t.join(20)
    assert time.time() - started < 15 and out["r"].startswith("STOPPED by the person on test-plain")
    job = mgr.job_start("test-plain", "sleep 60", watch_every=0.5)
    time.sleep(1)
    assert ssh_mod.ACTIVITY.stop(job)
    st = mgr.job_status("test-plain", job)
    assert st["state"] == "done" and st["exit"] == 143
    assert not [a for a in ssh_mod.ACTIVITY.snapshot() if a["id"] == job]
    assert "mentat-" + job not in mgr.remote_exec("test-plain", "tmux ls 2>&1 || true")
