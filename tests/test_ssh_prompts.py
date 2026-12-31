"""SSH module phase 2 with a fake ssh: host-key trust, password and sudo prompts as cards, tmux jobs.

No real host: subprocess.run is replaced by a small script of answers keyed on the command.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from mentat import ssh
from mentat.ssh import SSHManager

FP = "256 SHA256:djwoP4f0LtfswV77mrKpuxoPoEcUdNMlFLBPxStHYT8 10.0.0.5 (ED25519)"
SCAN = "10.0.0.5 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeKeyForTests\n"


@pytest.fixture
def mgr(tmp_path):
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host box\n  HostName 10.0.0.5\n  User mentat\n")
    yield SSHManager(config_path=cfg, rules_path=tmp_path / "hosts.json", local_hosts={"desk"},
                      control_dir=tmp_path / "sock", known_hosts_path=tmp_path / "known_hosts")
    ssh.ACTIVITY.clear()  # ends the watcher of a job, which would ask the real ssh 15 s later


class FakeSSH:
    """Answers ssh / ssh-keyscan / ssh-keygen calls. `remote` is a list of (rc, stdout, stderr) for the
    remote command calls, in order; the last one repeats."""

    def __init__(self, remote, master_rc=0):
        self.remote = list(remote)
        self.master_rc = master_rc
        self.calls: list[dict] = []

    def __call__(self, cmd, **kw):
        self.calls.append({"cmd": list(cmd), **kw})
        if cmd[0] == "ssh-keyscan":
            return subprocess.CompletedProcess(cmd, 0, stdout=SCAN, stderr="")
        if cmd[0] == "ssh-keygen":
            return subprocess.CompletedProcess(cmd, 0, stdout=FP + "\n", stderr="")
        if "-G" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="hostname 10.0.0.5\nport 22\nuser mentat\n"
                                               "userknownhostsfile ~/.ssh/known_hosts ~/.ssh/known_hosts2\n", stderr="")
        if "-O" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if "ControlMaster=yes" in cmd:  # opening a password session
            f = Path(kw["env"]["MENTAT_ASKPASS_FILE"])
            self.secret_seen = f.read_text() if f.exists() else None
            return subprocess.CompletedProcess(cmd, self.master_rc, stdout="", stderr="")
        rc, out, err = self.remote.pop(0) if len(self.remote) > 1 else self.remote[0]
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr=err)

    def remote_calls(self):
        return [c for c in self.calls if c["cmd"][0] == "ssh" and "-G" not in c["cmd"] and "-O" not in c["cmd"]
                and "ControlMaster=yes" not in c["cmd"]]


def test_classify():
    assert ssh.classify("Host key verification failed.\r\n") == "hostkey"
    assert ssh.classify("@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\nHost key verification failed.") == "hostkey_changed"
    assert ssh.classify("mentat@10.0.0.5: Permission denied (publickey,password).") == "password"
    assert ssh.classify("mentat@10.0.0.5: Permission denied (password).") == "password"
    assert ssh.classify("mentat@10.0.0.5: Permission denied (publickey).") == "pubkey_denied"
    assert ssh.classify("sudo: a terminal is required to read the password; either use...\nsudo: a password is required") == "sudo"
    assert ssh.classify("ls: cannot access 'x': No such file or directory") == ""


def test_known_hosts_option_keeps_the_hosts_own_files(mgr):
    fake = FakeSSH([(0, "ok\n", "")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        mgr.remote_exec("box", "uptime")
    cmd = fake.remote_calls()[0]["cmd"]
    opt = next(cmd[i + 1] for i, w in enumerate(cmd) if w == "-o" and cmd[i + 1].startswith("UserKnownHostsFile="))
    assert opt == f"UserKnownHostsFile=~/.ssh/known_hosts ~/.ssh/known_hosts2 {mgr.known_hosts_path}"


def test_unknown_host_key_asks_then_trusts(mgr):
    fake = FakeSSH([(255, "", "Host key verification failed.\n"), (0, "ok\n", "")])
    asked = []
    mgr.prompt = lambda kind, host, info: asked.append((kind, host, info)) or True
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        assert mgr.remote_exec("box", "uptime") == "ok"
    assert asked == [("hostkey", "box", {"fingerprints": [FP], "address": "10.0.0.5"})]
    assert mgr.known_hosts_path.read_text() == SCAN
    assert len(fake.remote_calls()) == 2


def test_declined_host_key_is_not_saved(mgr):
    fake = FakeSSH([(255, "", "Host key verification failed.\n")])
    mgr.prompt = lambda kind, host, info: False
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        out = mgr.remote_exec("box", "uptime")
    assert out.startswith("NOT RUN") and "host key" in out
    assert not mgr.known_hosts_path.exists()


def test_changed_host_key_is_refused_without_a_prompt(mgr):
    fake = FakeSSH([(255, "", "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!\nHost key verification failed.\n")])
    mgr.prompt = lambda *a: pytest.fail("must not offer to trust a changed key")
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        out = mgr.remote_exec("box", "uptime")
    assert out.startswith("REFUSED") and "CHANGED" in out


def test_password_opens_a_session_without_putting_the_password_anywhere(mgr):
    fake = FakeSSH([(255, "", "mentat@10.0.0.5: Permission denied (publickey,password).\n"), (0, "mentat\n", "")])
    mgr.prompt = lambda kind, host, info: "s3cret-pw" if kind == "password" else pytest.fail(kind)
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        assert mgr.remote_exec("box", "whoami") == "mentat"
    master = next(c for c in fake.calls if "ControlMaster=yes" in c["cmd"])
    assert "s3cret-pw" not in " ".join(master["cmd"]) and "s3cret-pw" not in str(master["env"])
    assert master["env"]["SSH_ASKPASS_REQUIRE"] == "force" and "-N" in master["cmd"]
    assert fake.secret_seen == "s3cret-pw\n"
    assert not Path(master["env"]["MENTAT_ASKPASS_FILE"]).exists()  # removed after use


def test_wrong_password_says_so(mgr):
    fake = FakeSSH([(255, "", "Permission denied (password).\n")], master_rc=255)
    mgr.prompt = lambda kind, host, info: "nope"
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        out = mgr.remote_exec("box", "whoami")
    assert out.startswith("FAILED") and "password" in out and "nope" not in out


def test_no_prompt_available_explains(mgr):
    fake = FakeSSH([(255, "", "Permission denied (publickey,password).\n")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        out = mgr.remote_exec("box", "whoami")
    assert "password" in out and "FAILED" in out


def test_sudo_password_goes_on_stdin_only(mgr):
    fake = FakeSSH([(1, "", "sudo: a terminal is required to read the password\nsudo: a password is required\n"),
                    (0, "0\n", "")])
    mgr.prompt = lambda kind, host, info: "rootpw" if kind == "sudo" else pytest.fail(kind)
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        assert mgr.remote_exec("box", "sudo id -u") == "0"
    retry = fake.remote_calls()[1]
    assert retry["input"] == "rootpw\n"
    assert "rootpw" not in " ".join(retry["cmd"])
    assert "pid; IFS= read -r MENTAT_SUDO_PW" in retry["cmd"][-1] and retry["cmd"][-1].endswith("sudo id -u")


def test_declined_sudo_password(mgr):
    fake = FakeSSH([(1, "", "sudo: a password is required\n")])
    mgr.prompt = lambda kind, host, info: None
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        out = mgr.remote_exec("box", "sudo id -u")
    assert out.startswith("NOT RUN") and "sudo" in out


# ---------- tmux jobs ----------

def test_job_start_and_status(mgr):
    fake = FakeSSH([(0, "", "")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        job = mgr.job_start("box", "make build && echo 'done'")
    assert ssh.JOB_ID.fullmatch(job)
    script = fake.remote_calls()[0]["cmd"][-1]
    assert "tmux new-session -d -s mentat-" + job in script and "nohup setsid" in script
    fake = FakeSSH([(0, "__STATE running\nline 1\nline 2\n", "")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        st = mgr.job_status("box", job, lines=5)
    assert st == {"state": "running", "exit": None, "output": "line 1\nline 2"}
    fake = FakeSSH([(0, "__STATE done 3\noops\n", "")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake):
        assert mgr.job_status("box", job) == {"state": "done", "exit": 3, "output": "oops"}
    with pytest.raises(ValueError):
        mgr.job_status("box", "x; rm -rf /")


# ---------- the agent ----------

def test_agent_prompts_go_to_the_panel_and_secrets_stay_out_of_the_event(tmp_path, mgr):
    from mentat import agent as agent_mod
    import io
    import json
    out = io.StringIO()
    ui = agent_mod.JsonUI(out=out)
    ui._wait = lambda req_id, kind, what="", limit=None: {"type": "approval", "id": req_id, "approved": True,
                                                          "secret": "pw-from-card"}
    secret = ui.ssh_prompt("password", "box", {"user": "mentat"})
    assert secret == "pw-from-card"
    ev = json.loads(out.getvalue().strip().splitlines()[-1])
    assert ev["type"] == "ssh_prompt" and ev["kind"] == "password" and ev["host"] == "box"
    assert "pw-from-card" not in out.getvalue()
    ui._wait = lambda req_id, kind, what="", limit=None: {"type": "approval", "id": req_id, "approved": True}
    assert ui.ssh_prompt("hostkey", "box", {"fingerprints": [FP]}) is True


def test_agent_job_tools_follow_host_rules(tmp_path, mgr):
    from mentat import agent as agent_mod
    ui = agent_mod.TerminalUI()
    cards = []
    ui.approve_remote = lambda host, text, rem: cards.append(text) or (True, None)
    a = agent_mod.Agent(tmp_path, "gemma4:12b", ui=ui, attribution=False)
    a.ssh = mgr
    names = {t["function"]["name"] for t in a.tools()}
    assert {"remote_job_start", "remote_job_status"} <= names
    fake = FakeSSH([(0, "", "")])
    with patch("mentat.ssh.subprocess.run", side_effect=fake), patch("mentat.ssh.stopping.run", side_effect=fake):
        out = a.call("remote_job_start", {"host": "box", "command": "apt-get upgrade -y"})
    assert cards == ["apt-get upgrade -y"] and "job" in out
    ssh.set_host_mode("box", "read-only", path=mgr.rules_path)
    out = a.call("remote_job_start", {"host": "box", "command": "apt-get upgrade -y"})
    assert out.startswith("NOT RUN") and "read-only" in out
