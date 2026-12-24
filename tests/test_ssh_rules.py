"""SSH module phase 1: per-host rules, the remote approval decision, and the Hosts view snapshot.

Everything here uses a fake ssh (subprocess.run patched) and temp config files: no real host is touched.
"""

from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from mentat import ssh
from mentat.ssh import SSHManager


@pytest.fixture
def mgr(tmp_path):
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host loki\n  HostName 192.168.50.243\n  User mentat\n"
                   "Host nas\n  HostName 192.168.50.20\n"
                   "Host vault\n  HostName 192.168.50.30\n"
                   "Host web2\n  HostName 192.168.50.40\n")
    rules = tmp_path / "hosts.json"
    rules.write_text(json.dumps({"hosts": {"nas": {"mode": "read-only"}, "vault": {"mode": "ask"}}}))
    return SSHManager(config_path=cfg, rules_path=rules, local_hosts={"odin"}, control_dir=tmp_path / "sock")


# ---------- rules file ----------

def test_rules_load_save_and_unknown_mode(tmp_path):
    p = tmp_path / "hosts.json"
    assert ssh.load_host_rules(p) == {}
    ssh.set_host_mode("nas", "read-only", path=p)
    ssh.add_host_allow("loki", "docker ps", path=p)
    ssh.add_host_allow("loki", "docker ps", path=p)  # no duplicates
    rules = ssh.load_host_rules(p)
    assert rules["nas"]["mode"] == "read-only"
    assert rules["loki"]["allow"] == ["docker ps"]
    with pytest.raises(ValueError):
        ssh.set_host_mode("nas", "yolo", path=p)
    p.write_text("not json")
    assert ssh.load_host_rules(p) == {}


def test_host_mode_defaults_to_normal(mgr):
    assert mgr.mode("loki") == "normal"
    assert mgr.mode("nas") == "read-only"
    assert mgr.mode("vault") == "ask"


# ---------- read-only command classifier ----------

@pytest.mark.parametrize("cmd", [
    "uptime", "df -h", "systemctl status nginx", "journalctl -u nginx -n 50 --no-pager",
    "docker ps -a", "cat /var/log/nginx/error.log", "ps aux | grep nginx", "ls -la /srv && du -sh /srv",
    "free -m; uname -a", "ss -tlnp", "sleep 2; uptime", "ip addr", "tail -n 100 /var/log/syslog 2>&1", "zpool status",
    "find /var/log -name '*.log' -mtime -1", "sudo journalctl -u nginx -n 20",
])
def test_read_only_commands(cmd):
    assert ssh.is_read_only(cmd), cmd


@pytest.mark.parametrize("cmd", [
    "rm -rf /tmp/x", "systemctl restart nginx", "docker rm web", "echo hi > /etc/motd",
    "cat $(which x)", "find / -name x -delete", "sed -i s/a/b/ f", "curl -o /tmp/x http://h",
    "reboot", "tee /etc/x", "touch f", "docker compose down", "sleep 5 &", "journalctl --vacuum-time=1d",
    "awk 'BEGIN{system(\"id\")}'",
])
def test_not_read_only_commands(cmd):
    assert not ssh.is_read_only(cmd), cmd


# ---------- the decision ----------

def test_normal_host_runs_read_only_and_asks_for_the_rest(mgr):
    d = mgr.decide("loki", "exec", "systemctl status nginx")
    assert d["action"] == "run"
    d = mgr.decide("loki", "exec", "systemctl reload nginx")
    assert d["action"] == "ask"
    assert d["remember"] == {"chat": True, "project": {"kind": "prefix", "rule": "systemctl reload", "host": "loki"}}


@pytest.mark.parametrize("cmd,why", [
    ("rm -rf /srv/www", "deletes files"),
    ("sudo systemctl restart nginx", "runs as root"),
    ("reboot", "restarts or powers off"),
    ("systemctl restart nginx", "stops or restarts a service"),
    ("docker compose down", "stops or removes containers"),
    ("cat /etc/shadow", "reads credentials or secrets"),
    ("cat ~/.ssh/id_ed25519", "reads credentials or secrets"),
    ("kill -9 1234", "kills processes"),
    ("iptables -F", "changes the firewall"),
])
def test_dangerous_always_ask_and_are_never_remembered(mgr, cmd, why):
    d = mgr.decide("loki", "exec", cmd)
    assert d["action"] == "ask"
    assert why in d["remember"]["why"]
    assert "project" not in d["remember"] and "chat" not in d["remember"]
    # Even a saved "Always" rule for the program can't make a dangerous command run without a card.
    mgr.remember_rule("loki", "project", {"kind": "prefix", "rule": cmd.split()[0], "host": "loki"})
    assert mgr.decide("loki", "exec", cmd)["action"] == "ask"


def test_remembered_prefix_runs_on_that_host_only(mgr):
    assert mgr.decide("loki", "exec", "docker restart web")["action"] == "ask"
    note = mgr.remember_rule("loki", "project", {"kind": "prefix", "rule": "docker restart", "host": "loki"})
    assert "loki" in note
    assert mgr.decide("loki", "exec", "docker restart web")["action"] == "run"
    assert mgr.decide("loki", "exec", "docker restart web; rm -rf /")["action"] == "ask"
    # Another host doesn't inherit it.
    assert mgr.decide("web2", "exec", "docker restart web")["action"] == "ask"


def test_session_rule_is_forgotten_on_clear(mgr):
    mgr.remember_rule("loki", "chat", {"kind": "exact", "rule": "make deploy", "host": "loki"})
    assert mgr.decide("loki", "exec", "make deploy")["action"] == "run"
    mgr.clear_session()
    assert mgr.decide("loki", "exec", "make deploy")["action"] == "ask"


def test_per_host_ask_list(mgr, tmp_path):
    ssh.add_host_ask("loki", "systemctl reload", path=mgr.rules_path)
    mgr.remember_rule("loki", "project", {"kind": "prefix", "rule": "systemctl reload", "host": "loki"})
    d = mgr.decide("loki", "exec", "systemctl reload nginx")
    assert d["action"] == "ask" and "this host asks" in d["remember"]["why"]


def test_read_only_host(mgr):
    assert mgr.decide("nas", "exec", "zpool status")["action"] == "run"
    d = mgr.decide("nas", "exec", "zfs destroy tank/x")
    assert d["action"] == "refuse" and "read-only" in d["why"]
    assert mgr.decide("nas", "write", "/etc/motd")["action"] == "refuse"
    assert mgr.decide("nas", "read", "/var/log/syslog")["action"] == "run"
    # Root reads still need a card, even on a read-only host.
    assert mgr.decide("nas", "exec", "sudo journalctl -n 5")["action"] == "ask"


def test_ask_host_asks_for_everything_without_remember(mgr):
    for action, text in (("exec", "uptime"), ("read", "/etc/hostname"), ("write", "/tmp/x")):
        d = mgr.decide("vault", action, text)
        assert d["action"] == "ask", (action, text)
        assert "chat" not in d["remember"] and "project" not in d["remember"]


def test_reads_and_writes(mgr):
    assert mgr.decide("loki", "read", "/var/log/nginx/error.log")["action"] == "run"
    d = mgr.decide("loki", "read", "/home/mentat/.ssh/id_rsa")
    assert d["action"] == "ask" and "credentials" in d["remember"]["why"]
    d = mgr.decide("loki", "write", "/srv/www/index.html")
    assert d["action"] == "ask" and "chat" not in d["remember"]


def test_unknown_host_is_refused(mgr):
    d = mgr.decide("mystery", "exec", "uptime")
    assert d["action"] == "refuse" and "~/.ssh/config" in d["why"]


# ---------- Hosts view ----------

def test_hosts_snapshot_and_disconnect(mgr):
    def fake_run(cmd, **kw):
        alive = "-O" in cmd and cmd[cmd.index("-O") + 1] == "check" and cmd[-1] == "loki"
        return subprocess.CompletedProcess(cmd, 0 if alive else 255, stdout="", stderr="")
    with patch("mentat.ssh.subprocess.run", side_effect=fake_run) as run:
        snap = mgr.hosts_snapshot()
        by = {h["alias"]: h for h in snap}
        assert by["loki"] == {"alias": "loki", "hostname": "192.168.50.243", "user": "mentat", "port": 22,
                              "mode": "normal", "connected": True, "active": []}
        assert by["nas"]["mode"] == "read-only" and not by["nas"]["connected"]
        mgr.disconnect("loki")
        assert any("-O" in c.args[0] and "exit" in c.args[0] for c in run.call_args_list)


# ---------- the agent ----------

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


def test_agent_remote_exec_follows_host_rules(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [(True, "project")])
    ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=ok):
        assert a.call("remote_exec", {"host": "loki", "command": "uptime"}) == "ok"
        assert not cards
        assert a.call("remote_exec", {"host": "loki", "command": "docker restart web"}) == "ok"
        assert cards[-1][0] == "loki" and cards[-1][1] == "docker restart web"
        # "Always" saved a rule for loki in hosts.json: no card the second time.
        assert a.call("remote_exec", {"host": "loki", "command": "docker restart db"}) == "ok"
        assert len(cards) == 1
        out = a.call("remote_exec", {"host": "nas", "command": "rm -rf /tank"})
        assert out.startswith("NOT RUN") and "read-only" in out
        assert len(cards) == 1
        out = a.call("remote_write", {"host": "nas", "path": "/etc/motd", "content": "x"})
        assert out.startswith("NOT RUN")
        out = a.call("remote_exec", {"host": "loki", "command": "reboot"})
        assert out.startswith("NOT RUN") and "declined" in out
        assert cards[-1][2]["why"]


def test_agent_routes_plain_ssh_to_configured_host_through_rules(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [])
    with patch("mentat.ssh.parse_ssh_config", return_value=mgr.list_hosts()):
        out = a.ws.run_command("ssh nas rm -rf /tank")
    assert "remote_exec" in out and out.startswith("error: [fix-arg]")


def test_ask_mode_offers_remote_exec_for_read_only_commands(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [])
    a.plan = True
    names = {t["function"]["name"] for t in a.tools()}
    assert {"remote_read", "remote_exec"} <= names and "remote_write" not in names
    ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=ok):
        assert a.call("remote_exec", {"host": "loki", "command": "df -h"}) == "ok"
        out = a.call("remote_exec", {"host": "loki", "command": "docker restart web"})
    assert out.startswith("NOT RUN") and "Ask mode" in out and not cards


def test_hosts_messages_from_the_panel(tmp_path, mgr):
    from mentat import agent as agent_mod
    a, _ = _agent(tmp_path, mgr, [])
    sent = []

    class UI:
        def emit(self, ev):
            sent.append(ev)
    fail = subprocess.CompletedProcess(["ssh"], 255, stdout="", stderr="")
    with patch("mentat.ssh.subprocess.run", return_value=fail):
        agent_mod.hosts_message(UI(), a, {"type": "host_rule", "alias": "loki", "mode": "read-only"})
        assert mgr.mode("loki") == "read-only"
        assert {h["alias"]: h["mode"] for h in sent[-1]["hosts"]}["loki"] == "read-only"
        agent_mod.hosts_message(UI(), a, {"type": "host_rule", "alias": "loki", "mode": "bogus"})
        assert "error" in sent[-1] and mgr.mode("loki") == "read-only"
        agent_mod.hosts_message(UI(), a, {"type": "host_rule", "alias": "nope", "mode": "ask"})
        assert "nope" not in ssh.load_host_rules(mgr.rules_path)


# ---------- MENTAT_SSH_DIR: throwaway test hosts instead of ~/.ssh and ~/.config/mentat ----------

def test_ssh_dir_env_points_at_test_hosts_only(tmp_path, monkeypatch):
    (tmp_path / "ssh_config").write_text("Host test-plain\n  HostName 172.18.0.2\n")
    (tmp_path / "hosts.json").write_text(json.dumps({"hosts": {"test-plain": {"mode": "read-only"}}}))
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path))
    m = SSHManager(local_hosts={"odin"})
    assert [h.alias for h in m.list_hosts()] == ["test-plain"]
    assert m.rules_path == tmp_path / "hosts.json"
    assert m.known_hosts_path == tmp_path / "mentat_known_hosts"  # trusted test keys never reach ~/.config/mentat
    # explicit paths still win
    other = tmp_path / "other_config"
    other.write_text("Host x\n  HostName 10.0.0.1\n")
    assert [h.alias for h in SSHManager(config_path=other).list_hosts()] == ["x"]


def test_without_ssh_dir_env_defaults_are_unchanged(monkeypatch):
    monkeypatch.delenv("MENTAT_SSH_DIR", raising=False)
    m = SSHManager()
    assert m.config_path is None and m.rules_path == ssh.DEFAULT_HOST_RULES_PATH
    assert m.known_hosts_path == ssh.DEFAULT_KNOWN_HOSTS_PATH


# ---------- a task that names a host says it is remote (gemma worked on this machine instead) ----------

def test_hosts_named_in_task():
    aliases = ["test-plain", "test-pw", "nas", "web"]
    assert ssh.hosts_named_in("On test-plain, find why the web service is down.", aliases) == ["test-plain", "web"]
    assert ssh.hosts_named_in("check the NAS disks", aliases) == ["nas"]
    assert ssh.hosts_named_in("fix test-plainer.py and nas.py", aliases) == []
    assert ssh.hosts_named_in("nothing remote here", aliases) == []


def test_task_naming_a_host_gets_the_remote_note(tmp_path, mgr):
    from mentat import agent as agent_mod
    a = agent_mod.Agent(tmp_path, "fake:1b", ui=agent_mod.TerminalUI(), enable_mcp=False, attribution=False)
    a.ssh = mgr
    note = a.ssh_task_note("On loki, find why the web service is down.")
    assert "loki is an SSH host" in note and "remote_exec" in note and "run_command" in note
    assert a.ssh_task_note("fix the failing test in calc.py") == ""


# ---------- one-click terminal ----------

def test_terminal_argv_reuses_mentats_connection_and_keys(mgr):
    argv = mgr.terminal_argv("loki")
    assert argv[0] == "ssh" and argv[-1] == "loki"
    assert "-F" in argv and str(mgr.config_path) in argv
    assert f"ControlPath={mgr._control_path('loki')}" in argv
    assert "ControlMaster=auto" in argv and "ControlPersist=10m" in argv
    assert any(a.startswith("UserKnownHostsFile=") and str(mgr.known_hosts_path) in a for a in argv)
    assert "BatchMode=yes" not in argv  # a person types here: passwords and host keys are asked in the terminal
    # Resumable: the shell lives in a tmux session on the host (plain login shell where there is no tmux).
    remote = next(a for a in argv if a.startswith("RemoteCommand="))
    assert "tmux new-session -A -s mentat-term" in remote and "|| exec" in remote and "RequestTTY=yes" in argv
    plain = mgr.terminal_argv("loki", resume=False)
    assert plain[-1] == "loki" and not any(a.startswith("RemoteCommand=") for a in plain)
    with pytest.raises(ValueError):
        mgr.terminal_argv("mystery")
    mgr.local_hosts.add("192.168.50.243")
    with pytest.raises(ValueError):
        mgr.terminal_argv("loki")  # never a shell on this machine through ssh


def test_host_terminal_message(tmp_path, mgr):
    from mentat import agent as agent_mod
    a, _ = _agent(tmp_path, mgr, [])
    sent = []

    class UI:
        def emit(self, ev):
            sent.append(ev)
    with patch("mentat.ssh.subprocess.run", return_value=subprocess.CompletedProcess(["ssh"], 255, "", "")):
        agent_mod.hosts_message(UI(), a, {"type": "host_terminal", "alias": "loki"})
        assert sent[0]["type"] == "host_terminal" and sent[0]["alias"] == "loki" and sent[0]["argv"][-1] == "loki"
        sent.clear()
        agent_mod.hosts_message(UI(), a, {"type": "host_terminal", "alias": "nope"})
        assert sent[0]["type"] == "hosts" and "nope" in sent[0]["error"]


@pytest.mark.parametrize("command, rule", [("az group list", ""), ("make", ""), ("az group list --query [].name", ""), ("docker restart web", "docker restart"),
                                           ("docker compose restart web", "docker compose restart"), ("df -h", "df"),
                                           ("systemctl --user restart x", ""), ("timeout 5 docker ps", "timeout 5 docker ps"), ("sudo ls", "")])
def test_always_keeps_the_words_that_say_what_a_remote_command_does(command, rule):
    assert ssh.remote_prefix(command) == rule
