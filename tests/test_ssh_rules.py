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
    cfg.write_text("Host loki\n  HostName 192.0.2.243\n  User mentat\n"
                   "Host nas\n  HostName 192.0.2.20\n"
                   "Host vault\n  HostName 192.0.2.30\n"
                   "Host web2\n  HostName 192.0.2.40\n")
    rules = tmp_path / "hosts.json"
    rules.write_text(json.dumps({"hosts": {"nas": {"mode": "read-only"}, "vault": {"mode": "ask"}}}))
    return SSHManager(config_path=cfg, rules_path=rules, local_hosts={"desk"}, control_dir=tmp_path / "sock")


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
    with pytest.raises(ValueError, match="is damaged"):
        ssh.load_host_rules(p)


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


# What somebody who looks after servers runs all day: none of it may start to ask.
@pytest.mark.parametrize("cmd", r"""uptime
df -hT
free -m
du -sh /var/log/* | sort -h | tail -n 15
ls -lah /var/www
ps aux --sort=-%mem | head -n 15
ps -eo pid,user,%cpu,etime,cmd | grep nginx
top -b -n 1 | head -n 20
systemctl status nginx --no-pager -l
systemctl --failed
systemctl
systemctl list-units --type=service --state=running
systemctl is-active postgresql
systemctl list-timers --all
systemctl cat nginx.service
systemctl show -p MainPID nginx
journalctl -u nginx -n 100 --no-pager
journalctl -u ssh --since "1 hour ago" -p err -o short-iso --no-pager
journalctl -k -b -n 50 --no-pager | tail -n 40
journalctl -b -1 --no-pager
journalctl --disk-usage
tail -n 200 /var/log/syslog
tail -50 /var/log/nginx/*.log 2>/dev/null
tail /var/log/nginx/*
grep -i error /var/log/nginx/error.log | tail -n 20
grep -rn "listen" /etc/nginx/
cat /etc/nginx/sites-enabled/*
zgrep -c POST /var/log/nginx/access.log.2.gz
zcat /var/log/syslog.3.gz | head -n 50
sed -n '120,140p' /etc/nginx/nginx.conf
sed -n '/^server/,/^}/p' /etc/nginx/nginx.conf
sed 's/#.*//' /etc/ssh/sshd_config | grep -v '^$'
cat /etc/os-release
cat /etc/*-release
cut -d: -f1,7 /etc/passwd | sort | uniq -c
wc -l /var/log/auth.log
stat -c '%U %a %y' /etc/nginx/nginx.conf
find /var/log -name '*.log' -mtime -1 -size +10M
find /srv \( -name '*.py' -o -name '*.js' \) -type f
ss -tlnp
ip -br addr; ip route
ip route get 1.1.1.1
ping -c 3 10.0.0.1
git -C /srv/app log --oneline -n 10
git status
git diff --stat HEAD~2
git branch -a
git remote -v
docker compose -f /srv/app/compose.yml ps
docker compose logs --tail=50 web
docker ps -a --format '{{.Names}} {{.Status}}'
docker logs --tail 100 web 2>&1 | grep -i warn
docker stats --no-stream
docker images
nvidia-smi
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv
test -f /etc/nginx/nginx.conf && echo yes; [ -d /srv ] && echo there
lsblk -f; dmesg -T | tail -n 30
dpkg -l | grep -i nginx
apt list --upgradable
zpool status -x
zfs list -t snapshot
kubectl get pods -A -o wide
kubectl logs web-1 -n prod --tail=50
lsof -i :443
last -n 10
date; date +%s; date -u '+%F %T'
hostname -I
crontab -l
tmux ls; tmux capture-pane -p -t 0
/usr/bin/uptime
uptime;
ls -la $HOME
dpkg --list
git --version
git describe --tags
tmux capture-pane -p -S - -t 0
ps -u postgres
ps axo user
cat "/srv/my file.txt" ~/notes.txt""".splitlines())
def test_everyday_commands_run_without_a_card(mgr, cmd):
    assert mgr.decide("loki", "exec", cmd)["action"] == "run", cmd


# Each writes a file, runs a program, changes the machine or shows a credential.
MUST_ASK = r"""uptime x#;touch /tmp/p
echo hi >| /etc/motd
echo hi &>> /tmp/f
echo hi 2> /tmp/f
echo hi>/dev/null/../f
cat <> /tmp/new
cat $'\x2fetc/shadow'
/tmp/x/ls -la
./uptime
sed -n '1e touch /tmp/p' /etc/hosts
sed --expression='w /tmp/out' /etc/hosts
sed 's/a/b/w /tmp/out' f
sed 's/a/b/e' f
sed 's/a/b/;w /tmp/out' f
sed '/a/w /tmp/out' f
sed -n -f /tmp/script f
sed -ni p f
sort -o /etc/hosts /etc/hosts
sort -ro/etc/hosts /etc/hosts
sort --compress-prog=/tmp/x big
uniq /etc/hosts /tmp/out
tree -o /tmp/out /
git log --output=/tmp/out
git log --outp=/tmp/out
git branch newb
git branch -D old
git remote add x ssh://h/r
git --exec-path=/tmp/x status
git -c core.fsmonitor=/tmp/x status
rg --pre /tmp/x foo
ss -K dst 10.0.0.5
ss -tK dst 10.0.0.5
ss -D /tmp/x
find . -fprint /tmp/x
find . -exec touch x +
dmesg -C
dmesg -Tc
sensors -s
nvidia-smi -r
nvidia-smi -f /tmp/x
nvidia-smi -pl 100
less -o /tmp/out /etc/hosts
rpm -q --eval '%(id)' bash
rpm -e bash
tmux has-session -t 0\; run-shell 'touch /tmp/p'
tmux ls -F '#(touch /tmp/p)'
tmux -f/tmp/x ls
apt -oDir::Bin::dpkg=/tmp/x list
apt list -oDir::Bin::dpkg=/tmp/x
systemctl --failed enable x
systemctl -l enable x
docker --host=tcp://10.0.0.9:2375 ps
docker -H tcp://10.0.0.9:2375 ps
systemctl -H other status nginx
journalctl --cursor-file=/tmp/c -n 1
journalctl --rot
docker compose config -o /tmp/out
file -C -m /tmp/magic
date --s=2001-01-01
date -us 2001-01-01
date 010100002001
ip addr add 10.0.0.1/24 dev eth0
ip -batch /tmp/x
crontab /tmp/x
crontab -r
hostname other
mount /dev/sda1 /mnt
tail * -f
sort *
uptime & touch x
cat `ls`
cat "$(ls)"
echo "$TOKEN"
echo ${TOKEN}
LD_PRELOAD=/tmp/x.so ls
sudo -s uptime
uniq /tmp/d/*
ip link s eth0 down
ip l s eth0 down
echo $[1+1]
echo "$[1+1]"
sed -n /x*/p f
uptime;;
xargs touch"""
SHOWS_A_SECRET = r"""cat ~/.s?h/id_*
cat ~/.[s]sh/config
cat ~/.s''sh/id_ed25519
cat ~/.s\sh/config
cat "/etc/"shadow
cat /etc//shadow
cat /etc/ssh/../shadow
cat /etc/sha*
cat /e?c/shad?w
cat /etc/*
cat /etc/ssh/ssh_host_*
cat ~/*
tail -n 5 ~/.a*/credentials
grep -r "" ~
grep -rn token
grep -Rie token /home/dana
grep --recursive "" /etc
diff -r /root /tmp/x
getent shadow
cat /proc/1/environ
cat /proc/*/environ
ps auxe
ps e
kubectl get secret db -o yaml
kubectl get Secret -o yaml
cat ~/.[[:alpha:]]sh/i[[:alpha:]]_ed25519
cat ~/.[^a]sh/i[^a]_ed25519
cat /var/log/../../home/*/.s*/i*
cat /etc//shado?
grep -r "" /h?me
grep -r "" /proc/self/cwd
grep -r "" /proc/self/root
grep -r "" ~/../bob
grep -r "" $HOME
cat $HOME/.s?h/config
ps ax e
ps -A e
ps --forest e
jq -n '$ENV.X'
jq -n env
getent -s files shadow
kubectl get pods,secrets -o yaml"""


@pytest.mark.parametrize("cmd", [*MUST_ASK.splitlines(), *SHOWS_A_SECRET.splitlines(), "cat ~/.{ssh,aws}/config", "uptime\ntouch x", ""])
def test_what_does_more_than_look_asks(mgr, cmd):
    assert mgr.decide("loki", "exec", cmd)["action"] == "ask", cmd
    said = mgr.decide("nas", "exec", cmd)
    assert said["action"] == "refuse" or cmd in SHOWS_A_SECRET and said["action"] == "ask", cmd


@pytest.mark.parametrize("cmd", SHOWS_A_SECRET.splitlines())
def test_a_command_that_shows_a_secret_is_never_remembered(mgr, cmd):
    mgr.remember_rule("loki", "project", {"kind": "prefix", "rule": cmd.split()[0], "host": "loki"})
    mgr.remember_rule("loki", "chat", {"kind": "exact", "rule": cmd, "host": "loki"})
    d = mgr.decide("loki", "exec", cmd)
    assert d["action"] == "ask" and "credentials" in d["remember"]["why"] and "project" not in d["remember"]


def test_whose_rights_a_program_uses_hides_nothing():
    assert ssh.remote_secret("sudo -u bob ps e") and not ssh.remote_secret("sudo -u bob ps aux")


def test_a_read_only_host_says_what_it_did_not_know(mgr):
    assert "Not known as one: rg -l x /srv" in mgr.decide("nas", "exec", "uptime; rg -l x /srv")["why"]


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
        assert by["loki"] == {"alias": "loki", "hostname": "192.0.2.243", "user": "mentat", "port": 22,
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
    a = agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, attribution=False)
    a.ssh = mgr
    return a, cards


def test_agent_remote_exec_follows_host_rules(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [(True, "project")])
    ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.stopping.run", return_value=ok):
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


@pytest.mark.parametrize("target, alias", [
    ("192.0.2.20", "nas"), ("me@192.0.2.20", "nas"), ("-l me 192.0.2.20", "nas"), ("-Tp 22 192.0.2.20", "nas"),
    ("ssh://me@192.0.2.20:22", "nas"), ("me@Web.Example.lan", "web"), ("ssh://me@[FD00:0::5]:22/", "v6"), ("web.example.lan.", "web"), ("box.lan", "box"),
    ("10.0.0.9", "shared-ro"), ("shared", "shared"), ("10.0.0.8", "asks"), ("10.0.0.7", None)])
def test_plain_ssh_finds_the_configured_host_by_its_hostname(tmp_path, mgr, monkeypatch, target, alias):
    (tmp_path / "ssh_config").write_text(
        "Host nas\n  HostName 192.0.2.20\nHost web\n  HostName web.example.LAN\nHost v6\n  HostName fd00::5\n"
        "Host box\n  HostName %h.lan\nHost shared shared-ask shared-ro\n  HostName 10.0.0.9\n"
        "Host open asks\n  HostName 10.0.0.8\n")
    (tmp_path / "hosts.json").write_text(json.dumps({"hosts": {
        "nas": {"mode": "read-only"}, "shared-ask": {"mode": "ask"}, "shared-ro": {"mode": "read-only"},
        "open": {"allow": ["docker restart"]}}}))
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path))
    a, _ = _agent(tmp_path, mgr, [])
    monkeypatch.setattr(a.ui, "approve_command", lambda *_: False)
    out = a.ws.run_command(f"ssh {target} touch /tmp/x")
    assert (f'remote_exec(host="{alias}", command="touch /tmp/x")' in out) if alias else "remote_exec" not in out, out


@pytest.mark.parametrize("command, alias", [
    ("ssh nas", "nas"), ("ssh NAS", "NAS"), ("ssh Nas", "nas"), ("ssh Backup", "backup"), ("/usr/bin/ssh nas", "nas"),
    ("ssh -p 2222 deploy@gw.example.com", "staging"), ("ssh -p2222 gw.example.com", "staging"), ("ssh -o Port=2222 gw.example.com", "staging"),
    ("ssh ssh://deploy@gw.example.com:2222", "staging"), ("ssh deploy@gw.example.com", "prod"), ("ssh -p 22 gw.example.com", "prod"),
    ("ssh -p 2200 gw.example.com", "staging"), ("ssh -p 2222 prod", "prod"),
    ("ssh gw.example.com -p 2222", "staging"), ("ssh -p 2222 -p 22 -- gw.example.com", "staging")])
def test_plain_ssh_names_the_host_that_ssh_reaches(tmp_path, mgr, monkeypatch, command, alias):
    (tmp_path / "ssh_config").write_text(
        "Host backup\n  HostName nas\nHost nas\n  HostName 10.0.0.1\nHost NAS\n  HostName 10.0.0.2\n"
        "Host prod\n  HostName gw.example.com\nHost staging\n  HostName gw.example.com\n  Port 2222\n")
    (tmp_path / "hosts.json").write_text(json.dumps({"hosts": {
        "backup": {"mode": "read-only"}, "prod": {"allow": ["git pull"]}, "staging": {"mode": "read-only"}}}))
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path))
    a, _ = _agent(tmp_path, mgr, [])
    assert f'remote_exec(host="{alias}", command="git pull")' in a.ws.run_command(command + " git pull")
    assert f'remote_exec(host="{alias}", command="git pull")' in a.ws.run_command(command.replace("ssh ", "ssh -o RemoteCommand='git pull' ", 1))


def test_ask_mode_offers_remote_exec_for_read_only_commands(tmp_path, mgr):
    a, cards = _agent(tmp_path, mgr, [])
    a.plan = True
    names = {t["function"]["name"] for t in a.tools()}
    assert {"remote_read", "remote_exec"} <= names and "remote_write" not in names
    ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.stopping.run", return_value=ok):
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
    m = SSHManager(local_hosts={"desk"})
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
    a = agent_mod.Agent(tmp_path, "fake:1b", ui=agent_mod.TerminalUI(), attribution=False)
    a.ssh = mgr
    note = a.ssh_task_note("On loki, find why the web service is down.")
    assert "loki is an SSH host" in note and "remote_exec" in note and "run_command" in note
    assert a.ssh_task_note("fix the failing test in calc.py") == ""


@pytest.mark.parametrize("command, rule", [("az group list", ""), ("make", ""), ("az group list --query [].name", ""), ("docker restart web", "docker restart"),
                                           ("docker compose restart web", "docker compose restart"), ("df -h", "df"),
                                           ("systemctl --user restart x", ""), ("timeout 5 docker ps", "timeout 5 docker ps"), ("sudo ls", "")])
def test_always_keeps_the_words_that_say_what_a_remote_command_does(command, rule):
    assert ssh.remote_prefix(command) == rule


@pytest.mark.parametrize("command", ["bash deploy.sh", "/bin/sh x.sh", "python3 -u x.py", "timeout 60 bash x.sh", "ssh web2 make", "env make"])
def test_always_remembers_only_the_exact_text_for_an_interpreter_or_wrapper(mgr, command):
    rule = mgr.decide("loki", "exec", command)["remember"]["project"]
    assert rule == {"kind": "exact", "rule": command, "host": "loki"}
    mgr.remember_rule("loki", "project", rule)
    assert mgr.decide("loki", "exec", command)["action"] == "run"
    assert mgr.decide("loki", "exec", command + " more")["action"] == "ask"


@pytest.mark.parametrize("rule, command, action", [
    ("bash", "bash x.sh", "ask"), ("python3 -m", "python3 -m x", "ask"), ("timeout 60 sh", "timeout 60 sh x.sh", "ask"),
    ("npm run", "npm run deploy", "ask"), ("npm run build", "npm run build", "run"), ("make", "make deploy", "ask"),
    ("docker", "docker pull x", "ask"), ("docker pull", "docker pull x", "run"), ("systemctl reload", "systemctl reload nginx", "run"),
    ("python3 manage.py", "python3 manage.py check", "run")])
def test_a_saved_host_rule_covers_no_more_than_a_local_one(mgr, rule, command, action):
    ssh.add_host_allow("loki", rule, path=mgr.rules_path)
    assert mgr.decide("loki", "exec", command)["action"] == action
    mgr.remember_rule("web2", "chat", {"kind": "prefix", "rule": rule})
    assert mgr.decide("web2", "exec", command)["action"] == action


def test_an_alias_in_another_case_is_the_same_host(tmp_path, mgr):
    assert mgr.decide("NAS", "exec", "touch /tmp/x")["action"] == mgr.decide("NAS", "write", "/x")["action"] == "refuse"
    pull = {"kind": "prefix", "rule": "docker pull"}
    for scope, saved, asked in (("chat", "LOKI", "loki"), ("project", "Web2", "WEB2")):
        mgr.remember_rule(saved, scope, pull)
        assert mgr.decide(asked, "exec", "docker pull x")["action"] == "run"
    assert set(ssh.load_host_rules(mgr.rules_path)) == {"nas", "vault", "web2"}
    a, _ = _agent(tmp_path, mgr, [])
    with patch.object(mgr, "remote_exec", return_value="ok") as ran:
        a.call("remote_exec", {"host": "LOKI", "command": "uptime"})
    assert ran.call_args.args[0] == "loki"


def test_saving_keeps_what_another_spelling_had(mgr):
    mgr.rules_path.write_text(json.dumps({"hosts": {
        "LOKI": {"mode": "ask", "ask": ["make"], "exact": ["make x"]}, "loki": {"allow": ["docker pull"]}, "gone": {"mode": "ask"}}}))
    with patch.object(mgr, "connected", return_value=False):
        assert mgr.mode("loki") == next(h["mode"] for h in mgr.hosts_snapshot() if h["alias"] == "loki") == "ask"
    mgr.remember_rule("Loki", "project", {"kind": "exact", "rule": "make y"})
    assert ssh.load_host_rules(mgr.rules_path) == {
        "loki": {"mode": "ask", "allow": ["docker pull"], "ask": ["make"], "exact": ["make x", "make y"]},
        "gone": {"mode": "ask", "allow": [], "ask": [], "exact": []}}
    mgr.set_mode("LOKI", "normal")
    assert mgr.mode("loki") == "normal"


def test_aliases_that_differ_only_in_case_keep_their_own_rules(mgr):
    mgr.config_path.write_text("Host nas\n  HostName 10.0.0.1\nHost NAS\n  HostName 10.0.0.2\n")
    mgr.set_mode("NAS", "ask")
    assert (mgr.mode("nas"), mgr.mode("NAS"), mgr.host("NAS").hostname) == ("read-only", "ask", "10.0.0.2")


def test_ssh_chat_rule_holds_across_workers_and_clears_on_chat_switch(tmp_path, monkeypatch):
    from mentat import agent as agent_mod, chatswitch, guards
    from mentat.orchestrator import Orchestrator
    (tmp_path / "ssh_config").write_text("Host loki\n  HostName 192.0.2.1\n")
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path))
    ui, cards = agent_mod.TerminalUI(), []
    ui.approve_remote = lambda h, t, r: (cards.append((h, t)), (True, "chat"))[1]
    main, orch = agent_mod.Agent(tmp_path, "m", ui=ui, attribution=False), Orchestrator(tmp_path, "m", ui=ui)

    def spawn(o=orch):
        w = o._spawn_worker()
        w.messages.append({"role": "user", "content": "on loki"})
        w._task_idx = 1
        return w

    ok = subprocess.CompletedProcess(["ssh"], 0, stdout="ok\n", stderr="")
    with patch("mentat.ssh.stopping.run", return_value=ok):
        assert spawn().call("remote_exec", {"host": "loki", "command": "docker restart web"}) == "ok"
        assert spawn().call("remote_exec", {"host": "loki", "command": "docker restart db"}) == "ok"
        assert len(cards) == 1
        guards.condense(main, False)
        assert spawn().ssh.decide("loki", "exec", "docker restart web")["action"] == "run"
        for mode, want in (("ask", "ask"), ("read-only", "refuse")):
            main.ssh.set_mode("loki", mode)
            assert spawn().ssh.decide("loki", "exec", "docker restart web")["action"] == want
        main.ssh.set_mode("loki", "normal")
        chatswitch.forget(main, orch)
        assert spawn().call("remote_exec", {"host": "loki", "command": "docker restart web"}) == "ok" and len(cards) == 2
