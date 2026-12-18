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
