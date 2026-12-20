"""Outside-project access, credentials, .env/direnv masking and auto-run safety."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from mentat import access, agent


class UI(agent.TerminalUI):
    """Scripted answers; records every access question."""

    def __init__(self, answers=None, approve_edits=True, approve_cmds=False, allow=None, auto_edit=False):
        super().__init__(allow=allow if allow is not None else agent.default_allow(), auto_edit=auto_edit, color=False)
        self.answers = list(answers or [])
        self.asked: list[tuple[str, str]] = []
        self.edits_asked: list[str] = []
        self.approve_edits, self.approve_cmds = approve_edits, approve_cmds

    def info(self, text):
        pass

    def approve_access(self, path, kind, choices):
        self.asked.append((kind, path))
        return self.answers.pop(0) if self.answers else "no"

    def approve_edit(self, path, diff, old=None, new=None):
        if self.auto_edit:
            return True
        self.edits_asked.append(path)
        return self.approve_edits

    def approve_command(self, command):
        if agent._auto_allowed(self, command):
            return True
        return self.approve_cmds


@pytest.fixture()
def dirs(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    proj = home / "work" / "app"
    etl = home / "work" / "etl"
    for d in (proj, etl, home / ".ssh"):
        d.mkdir(parents=True)
    (proj / "main.py").write_text("print('hi')\n")
    (etl / "load.sql").write_text("SELECT 1;\n")
    (home / ".ssh" / "id_ed25519").write_text("PRIVATE KEY\n")
    monkeypatch.setenv("HOME", str(home))
    return home, proj, etl


def _agent(proj: Path, ui: UI, **kw) -> agent.Agent:
    return agent.Agent(proj, "m", ui, enable_mcp=False, **kw)


# ---------- auto-run list ----------

@pytest.mark.parametrize("cmd", [
    "find . -name '*.pyc' -delete", "find . -exec rm {} +", "find / -execdir rm {} ;",
    "git branch -D feature", "git branch -d old", "git branch newbranch", "git branch -m a b", "git branch -fd x",
    "git tag -d v1", "git tag v2", "git tag -a v3 -m msg",
])
def test_destructive_forms_are_not_auto_run(cmd):
    assert not access.auto_run_ok(cmd)


@pytest.mark.parametrize("cmd", [
    "find . -name '*.py'", "git branch", "git branch -a", "git branch --show-current", "git branch -vv",
    "git branch --list 'feat*'", "git tag", "git tag -l 'v*'", "git tag --contains HEAD", "ls -la", "pytest -q",
])
def test_read_only_forms_still_auto_run(cmd):
    assert access.auto_run_ok(cmd)


def test_auto_run_refuses_paths_outside_project_or_secrets(dirs):
    home, proj, etl = dirs
    ui = UI()
    _agent(proj, ui)
    assert agent._auto_allowed(ui, "cat main.py")
    assert not agent._auto_allowed(ui, f"cat {home}/.ssh/id_ed25519")
    assert not agent._auto_allowed(ui, "cat ~/.ssh/id_ed25519")
    assert not agent._auto_allowed(ui, f"cat {etl}/load.sql")
    assert not agent._auto_allowed(ui, "cat .env")
    assert not agent._auto_allowed(ui, "find . -delete")


# ---------- outside the project ----------

def test_reading_outside_asks_and_no_means_no(dirs):
    home, proj, etl = dirs
    ui = UI(answers=["no"])
    a = _agent(proj, ui)
    out = a.call("read_file", {"path": str(etl / "load.sql")})
    assert "did not allow" in out and ui.asked == [("outside", str(etl / "load.sql"))]


def test_allow_once_reads_that_file_and_asks_again_for_another(dirs):
    home, proj, etl = dirs
    (etl / "other.sql").write_text("SELECT 2;\n")
    ui = UI(answers=["once", "no"])
    a = _agent(proj, ui)
    assert "SELECT 1" in a.call("read_file", {"path": str(etl / "load.sql")})
    assert "SELECT 1" in a.call("read_file", {"path": str(etl / "load.sql")})  # same file: not asked again
    assert "did not allow" in a.call("read_file", {"path": str(etl / "other.sql")})
    assert len(ui.asked) == 2


def test_always_allow_remembers_the_folder(dirs):
    home, proj, etl = dirs
    ui = UI(answers=["always"])
    a = _agent(proj, ui)
    assert "SELECT 1" in a.call("read_file", {"path": "../etl/load.sql"})
    a2 = _agent(proj, UI())
    assert "SELECT 1" in a2.call("search", {"pattern": "SELECT", "path": str(etl)})
    saved = json.loads((home / ".config" / "mentat" / "access.json").read_text())
    assert saved["read_folders"] == [str(etl)]


def test_extra_read_dirs_need_no_question(dirs):
    home, proj, etl = dirs
    ui = UI()
    a = _agent(proj, ui, read_dirs=[str(etl)])
    assert "load.sql" in a.call("list_files", {"path": str(etl)})
    assert ui.asked == []


def test_add_read_folder_from_the_panel(dirs):
    home, proj, etl = dirs
    a = _agent(proj, UI())
    assert "can now read" in a.access.add_read_folder(str(etl))
    assert a.access.where(etl / "load.sql") == "extra"


def test_writes_outside_always_ask_even_in_auto_mode(dirs):
    home, proj, etl = dirs
    ui = UI(auto_edit=True, approve_edits=False)
    a = _agent(proj, ui, read_dirs=[str(etl)])
    out = a.call("write_file", {"path": str(etl / "new.sql"), "content": "x"})
    assert "rejected" in out and not (etl / "new.sql").exists()
    assert ui.edits_asked == [str(etl / "new.sql")]
    assert ui.auto_edit is True  # restored afterwards
    assert "created" in a.call("write_file", {"path": "inside.txt", "content": "x"})  # inside: auto


# ---------- credentials ----------

def test_credentials_ask_every_time_even_after_yes(dirs):
    home, proj, etl = dirs
    ui = UI(answers=["once", "once", "no"])
    a = _agent(proj, ui)
    key = str(home / ".ssh" / "id_ed25519")
    assert "PRIVATE KEY" in a.call("read_file", {"path": key})
    assert "PRIVATE KEY" in a.call("read_file", {"path": "~/.ssh/id_ed25519"})
    assert "did not allow" in a.call("read_file", {"path": key})
    assert [k for k, _ in ui.asked] == ["credentials"] * 3


def test_pem_inside_project_counts_as_credentials(dirs):
    home, proj, etl = dirs
    (proj / "server.pem").write_text("CERT\n")
    ui = UI(answers=["no"])
    assert "did not allow" in _agent(proj, ui).call("read_file", {"path": "server.pem"})


# ---------- .env and masking ----------

def test_env_read_asks_once_per_project_and_values_are_masked(dirs):
    home, proj, etl = dirs
    (proj / ".env").write_text("DB_PASSWORD=hunter2-very-secret\nexport API_KEY='abc123xyz'\nEMPTY=\n")
    ui = UI(answers=["always"])
    a = _agent(proj, ui)
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": ".env"}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search", "arguments": {"pattern": "hunter2"}}}]},
        {"role": "assistant", "content": "done"},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    a.run("check env")
    tool_out = "\n".join(m["content"] for m in a.messages if m.get("role") == "tool")
    assert "hunter2-very-secret" not in tool_out and "abc123xyz" not in tool_out
    assert "DB_PASSWORD=••••" in tool_out and "API_KEY=••••" in tool_out
    assert ui.asked == [("env", str(proj / ".env"))]
    ui2 = UI()
    a2 = _agent(proj, ui2)
    a2.call("read_file", {"path": ".env"})
    assert ui2.asked == []  # remembered for this project


def test_env_example_is_not_treated_as_secret(dirs):
    home, proj, etl = dirs
    (proj / ".env.example").write_text("DB_PASSWORD=changeme\n")
    ui = UI()
    assert "changeme" in _agent(proj, ui).call("read_file", {"path": ".env.example"})
    assert ui.asked == []


def test_values_are_masked_in_command_output_too(dirs):
    home, proj, etl = dirs
    (proj / ".env").write_text("TOKEN=s3cr3t-token-value\n")
    a = _agent(proj, UI())
    assert a.access.mask("curl -H 'auth: s3cr3t-token-value'") == "curl -H 'auth: ••••'"


def test_trust_switch_shows_real_values(dirs):
    home, proj, etl = dirs
    (proj / ".env").write_text("TOKEN=s3cr3t-token-value\n")
    a = _agent(proj, UI())
    a.access.set_env_trusted(True)
    assert a.access.mask("x s3cr3t-token-value") == "x s3cr3t-token-value"
    a.access.set_env_trusted(False)
    assert "••••" in a.access.mask("x s3cr3t-token-value")


@pytest.mark.skipif(not shutil.which("direnv"), reason="direnv not installed")
def test_commands_run_with_direnv_env_and_values_are_masked(dirs):
    import subprocess
    home, proj, etl = dirs
    (proj / ".envrc").write_text("export MENTAT_DIRENV_TEST=from-direnv-1234\n")
    subprocess.run(["direnv", "allow", str(proj)], check=True, capture_output=True,
                   env={**os.environ, "HOME": str(home)})
    a = _agent(proj, UI(answers=[], approve_cmds=True))
    out = a.ws.run_command("echo $MENTAT_DIRENV_TEST")
    assert "from-direnv-1234" in out  # the command really got the value
    assert "from-direnv-1234" not in a.access.mask(out) and "••••" in a.access.mask(out)


def test_fake_direnv_env_is_used_for_commands_and_masked(dirs, monkeypatch):
    """Same as above without a real direnv: a stand-in prints the env direnv would load."""
    home, proj, etl = dirs
    bindir = home / "bin"
    bindir.mkdir()
    fake = bindir / "direnv"
    fake.write_text("#!/bin/sh\n# direnv exec DIR env -0\nshift 2\n"
                    "export FAKE_DIRENV_SECRET=pa55-from-envrc\n"
                    "export MENTAT_FAKE_DIRENV=mentat-from-envrc\nexec \"$@\"\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    (proj / ".envrc").write_text("export FAKE_DIRENV_SECRET=pa55-from-envrc\nexport MENTAT_FAKE_DIRENV=mentat-from-envrc\n")
    a = _agent(proj, UI(approve_cmds=True))
    out = a.ws.run_command("echo got=$FAKE_DIRENV_SECRET m=$MENTAT_FAKE_DIRENV")
    assert "got=pa55-from-envrc m=mentat-from-envrc" in out
    assert a.access.mask(out).endswith("got=•••• m=••••")
