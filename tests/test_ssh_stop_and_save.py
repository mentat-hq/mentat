"""Stop ends everything a remote command started, whatever shell the host has (#1221), and two windows that save host
settings at once lose nothing (#1237). The real command text runs here, under each shell, instead of on a host."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import conftest
import pytest

from mentat import ssh, stopping

SHELLS = [pytest.param(shutil.which(n), id=n, marks=pytest.mark.skipif(not shutil.which(n), reason=f"no {n} here"))
          for n in ("bash", "dash", "busybox")]


def _until(check, seconds=15):
    end = time.time() + seconds
    while not check():
        assert time.time() < end
        time.sleep(0.02)


def _alive(pid: int) -> bool:
    got = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(got) and not got.startswith("Z")


@pytest.fixture
def host(request, tmp_path, monkeypatch):
    """An SSHManager whose one host is this computer: its login shell is the test's, its home folder tmp_path."""
    ssh.ACTIVITY.clear()
    m = ssh.SSHManager(config_path=tmp_path / "none", rules_path=tmp_path / "hosts.json", control_dir=tmp_path / "cm")
    shell = tmp_path / "bin" / "sh"     # busybox is a shell under this name, and tmux starts what SHELL names
    shell.parent.mkdir()
    shell.symlink_to(request.param)
    env = {**os.environ, "HOME": str(tmp_path), "SHELL": str(shell), "TMUX_TMPDIR": str(tmp_path)}
    env.pop("TMUX", None)
    if os.environ.get("GITHUB_ACTIONS"):  # the one test that needs the real sudo, only on GitHub's throwaway computer
        env["PATH"] = env["PATH"].replace(conftest._BIN + os.pathsep, "")

    def run(_host, command, timeout, stdin=None, cancel=None):
        p = subprocess.Popen([shell, "-c", command], env=env, text=True, start_new_session=True,     # as sshd does
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if stdin:
            p.stdin.write(stdin)
        p.stdin.close()
        p.stdin = None
        while cancel is not None and p.poll() is None:
            if cancel.is_set():
                raise stopping.Stopped("stopped by the person")     # only our side of the connection is gone
            time.sleep(0.02)
        out, err = p.communicate(timeout=timeout)
        return subprocess.CompletedProcess([], p.returncode, out, err)
    monkeypatch.setattr(m, "_run", run)
    m.home = tmp_path
    yield m
    subprocess.run(["tmux", "kill-server"], env=env, capture_output=True) if shutil.which("tmux") else None
    ssh.ACTIVITY.clear()


def _children(host, n):
    """The pids that the command wrote down, once all n are there."""
    f = host.home / "pids"
    _until(lambda: f.exists() and len(f.read_text().split()) == n)
    return [int(p) for p in f.read_text().split()]


TWO = "(sleep 60; echo late > ~/late) & echo $! >> ~/pids; sh -c 'echo $$ >> ~/pids; exec sleep 60'; echo end"


@pytest.mark.parametrize("by", ["the Hosts view", "Stop"])
@pytest.mark.parametrize("host", SHELLS, indirect=True)
def test_stop_ends_what_a_command_started(host, by):
    host.cancel = threading.Event()
    said = []
    t = threading.Thread(target=lambda: said.append(host.remote_exec("box", TWO)))
    t.start()
    pids = _children(host, 2)
    if by == "Stop":
        host.cancel.set()
    else:
        assert ssh.ACTIVITY.stop(ssh.ACTIVITY.snapshot()[0]["id"])
    t.join(15)
    assert said and said[0].startswith("STOPPED by the person")
    _until(lambda: not any(map(_alive, pids)))
    assert not (host.home / "late").exists()


@pytest.mark.parametrize("tmux", [True, False])
@pytest.mark.parametrize("host", SHELLS, indirect=True)
def test_stop_ends_what_a_job_started(host, monkeypatch, tmux):
    if tmux and not shutil.which("tmux"):
        pytest.skip("no tmux here")
    if not tmux:
        run = host._run
        monkeypatch.setattr(host, "_run", lambda h, c, *a, **k: run(h, c.replace("command -v tmux", "false"), *a, **k))
    job = host.job_start("box", "trap '' HUP; " + TWO, watch_every=60)
    pids = _children(host, 2)
    assert ssh.ACTIVITY.stop(job)
    _until(lambda: not any(map(_alive, pids)))
    assert host.job_status("box", job)["exit"] == 143


@pytest.mark.parametrize("sudo", ["", "sudo ", "sudo -n "])
def test_the_kill_names_the_group_so_that_no_kill_misreads_it(sudo):
    """/usr/bin/kill of procps 4.0.4, which is what sudo runs, takes `kill -TERM -1234` for `kill -TERM -1`: everything."""
    kills = re.findall(r"kill [^|;]*?(?= 2>)", ssh.kill_group("run-x", sudo))
    assert kills == ["kill -s TERM -- -$p", "kill -s TERM $p"] * (2 if sudo else 1)


@pytest.mark.skipif(not shutil.which("strace"), reason="no strace here")
def test_the_kill_that_sudo_runs_signals_the_whole_number():
    got = subprocess.run(["strace", "-e", "trace=kill", shutil.which("kill"), "-s", "0", "--", "-1999999999"], capture_output=True, text=True)
    if "kill(" not in got.stderr:
        pytest.skip("strace may not look here")
    assert "kill(-1999999999, 0)" in got.stderr     # 0: a look, so a wrong one would do no harm


@pytest.mark.skipif(not os.environ.get("GITHUB_ACTIONS"), reason="needs sudo without a password, and root's processes")
@pytest.mark.parametrize("host", SHELLS, indirect=True)
def test_stop_ends_the_part_that_runs_as_root(host):
    """Its child: a user's own signal reaches sudo at most, never what runs under it."""
    t = threading.Thread(target=host.remote_exec, args=("box", f"sudo -n sh -c 'sleep 60 & echo $! >> {host.home}/pids; wait'"))
    t.start()
    pids = _children(host, 1)
    run_id = ssh.ACTIVITY.snapshot()[0]["id"]
    assert run_id in host.as_root and ssh.ACTIVITY.stop(run_id)
    t.join(15)
    _until(lambda: not any(map(_alive, pids)))
    assert host.as_root == {}


def test_a_password_typed_after_stop_starts_nothing(tmp_path, monkeypatch):
    m, ran = ssh.SSHManager(config_path=tmp_path / "none"), []
    monkeypatch.setattr(m, "_run", lambda _h, c, *_a, **_k: ran.append(c) or subprocess.CompletedProcess([], 1, "", "sudo: a password is required"))
    m.prompt = lambda *_a: ssh.ACTIVITY.stop(ssh.ACTIVITY.snapshot()[-1]["id"]) and "secret"
    assert m.remote_exec("box", "sudo apt upgrade").startswith("STOPPED by the person")
    assert len(ran) == 2 and "kill" in ran[1] and not ssh.ACTIVITY._stopped


def test_the_hosts_view_ends_the_root_part_with_the_typed_password(tmp_path, monkeypatch):
    m = ssh.SSHManager(config_path=tmp_path / "none")
    sent, killed = [], threading.Event()

    def run(_host, command, timeout, stdin=None, cancel=None):
        sent.append((command, stdin))
        if "kill" in command:
            killed.set()
        elif stdin is None:
            return subprocess.CompletedProcess([], 1, "", "sudo: a password is required")
        else:
            assert ssh.ACTIVITY.stop(ssh.ACTIVITY.snapshot()[-1]["id"]) and killed.wait(5)
        return subprocess.CompletedProcess([], 0, "", "")
    monkeypatch.setattr(m, "_run", run)
    m.prompt = lambda *_a: "secret"
    shown = []
    ssh.ACTIVITY.listen(lambda active, _seq: shown.append(active))
    out = m.remote_exec("box", "sudo apt upgrade")
    assert "has not checked" in out and "sudo kill" in sent[-1][0] and sent[-1][1] == "secret\n"
    assert "secret" not in out + sent[-1][0] + str(shown) and m.as_root == {}
    ssh.ACTIVITY.clear()


# ---------- saving

SAVE = ("import sys; from pathlib import Path; from mentat import ssh\n"
        "for i in range(60): ssh.add_host_allow(sys.argv[1], f'make {i}', path=Path(sys.argv[2]))")


def test_two_windows_that_save_at_once_lose_nothing(tmp_path):
    p = tmp_path / "hosts.json"
    ssh.set_host_mode("nas", "read-only", path=p)
    each = [subprocess.Popen([sys.executable, "-c", SAVE, h, str(p)], stderr=subprocess.PIPE, text=True) for h in ("web1", "web2", "web1")]
    assert [(w.communicate(timeout=60)[1], w.returncode) for w in each] == [("", 0)] * 3
    got = ssh.load_host_rules(p)
    assert got["nas"]["mode"] == "read-only" and all(len(got[h]["allow"]) == 60 for h in ("web1", "web2"))
    assert sorted(f.name for f in tmp_path.iterdir()) == ["hosts.json", "hosts.lock"]


@pytest.mark.parametrize("text", ["not json", "[]", '{"hosts": 3}', ""])
def test_a_file_that_cannot_be_read_is_not_overwritten(tmp_path, text):
    p = tmp_path / "hosts.json"
    p.write_text(text)
    m = ssh.SSHManager(config_path=tmp_path / "none", rules_path=p)
    with pytest.raises(ValueError, match="is damaged"):
        m.set_mode("nas", "read-only")
    said = m.remember_rule("nas", "project", {"kind": "prefix", "rule": "docker ps"})
    assert "only this once" in said and "is damaged" in said and p.read_text() == text


READS_WRITES_COMMANDS = [("read", "/etc/hostname"), ("write", "/tmp/a"), ("exec", "uptime"), ("exec", "docker ps"), ("exec", "sudo reboot")]


def _hosts(tmp_path, text):
    (tmp_path / "config").write_text("Host nas\n  HostName 10.0.0.2\nHost web1\n  HostName 10.0.0.3\n")
    p = tmp_path / "hosts.json"
    if text is not None:
        p.write_bytes(text)
    return ssh.SSHManager(config_path=tmp_path / "config", rules_path=p, local_hosts=set()), p


DAMAGED = [b"not json", b"[]", b"3", b'{"hosts": 3}', b"", b"\xff\xfe", b'{"hosts": {"nas": {"mode": "read-only"}', b"[" * 200_000,
           b'{"hosts": {}, "Hosts": {"nas": {"mode": "read-only"}}}',
           b'{"nas": {"mode": "read-only"}}', b'{"hosts": {"nas": {"mode": "read-only"}, "nas": {}}}',
           b'{"hosts": {"nas": {"mode": "read-only"}}, "hosts": {}}',
           *(f'{{"hosts": {{"web1": {{}}, "nas": {entry}}}}}'.encode() for entry in (
               '{"mode": "readonly"}', '{"mode": null}', '{"mode": ["ask"]}', '"read-only"', "null", '{"Mode": "read-only"}',
               '{"ask": "docker ps"}', '{"ask": [["docker ps"]]}', '{"ask": 3}', '{"allow": true}', '{"exact": null}'))]


@pytest.mark.parametrize("text", DAMAGED)
def test_with_damaged_rules_every_host_asks_for_everything(tmp_path, text):
    m, p = _hosts(tmp_path, text)
    for scope in ("chat", "project"):
        m.remember_rule("web1", scope, {"kind": "prefix", "rule": "docker ps"})     # doesn't count either
    for host in ("nas", "web1"):
        for action, what in READS_WRITES_COMMANDS:
            d = m.decide(host, action, what)
            assert d["action"] == "ask" and set(d["remember"]) == {"why"}, (host, what)
            assert f"has to be repaired: {p} is damaged" in d["remember"]["why"]
    assert "runs as root" in d["remember"]["why"], "the reason of its own stays"
    assert {h["mode"] for h in m.hosts_snapshot()} == {"ask"} and p.read_bytes() == text
    p.write_text('{"hosts": {"nas": {"mode": "read-only"}}}')      # repaired: at once as before
    assert m.decide("nas", "write", "/tmp/a")["action"] == "refuse" and m.decide("web1", "exec", "uptime")["action"] == "run"


def test_a_folder_or_a_broken_link_counts_as_damaged_and_no_file_does_not(tmp_path):
    m, p = _hosts(tmp_path, None)
    assert m.decide("nas", "exec", "uptime")["action"] == "run"
    p.symlink_to(tmp_path / "gone.json")        # it was there once
    assert m.decide("nas", "exec", "uptime")["action"] == "ask"
    p.unlink()
    p.mkdir()
    assert m.decide("nas", "exec", "uptime")["action"] == "ask"


def test_saving_keeps_the_host_modes_as_they_are_on_disk(tmp_path):
    p = tmp_path / "hosts.json"
    m = ssh.SSHManager(config_path=tmp_path / "none", rules_path=p)
    m.set_mode("nas", "ask")
    ssh.set_host_mode("web1", "read-only", path=p)      # another window
    m.remember_rule("nas", "project", {"kind": "exact", "rule": "make x"})
    assert {h: r["mode"] for h, r in json.loads(p.read_text())["hosts"].items()} == {"nas": "ask", "web1": "read-only"}
