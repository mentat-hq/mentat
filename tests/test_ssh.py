"""Unit tests for the SSH module (hosts registry, ControlMaster, self-guard, remote tools)."""

from __future__ import annotations

import os
import subprocess
from unittest.mock import patch

import pytest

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
