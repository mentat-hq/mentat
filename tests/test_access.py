"""Outside-project access, credentials, .env/direnv masking and auto-run safety."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import access, agent, approvals, modes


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
        if self.auto_edit and not self.edit_outside:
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
    return agent.Agent(proj, "m", ui, **kw)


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


def test_a_mode_picked_while_an_outside_edit_waits_stays(dirs):
    home, proj, etl = dirs
    ui = UI(auto_edit=True)
    a = _agent(proj, ui, read_dirs=[str(etl)])
    ask, ui.approve_edit = ui.approve_edit, lambda *x, **k: bool(modes.apply_mode(a, "edit")) and ask(*x, **k)
    a.call("write_file", {"path": str(etl / "new.sql"), "content": "x"})
    assert modes.current(a) == "edit"


def test_writes_outside_always_ask_even_in_auto_mode(dirs):
    home, proj, etl = dirs
    ui = UI(auto_edit=True, approve_edits=False)
    a = _agent(proj, ui, read_dirs=[str(etl)])
    out = a.call("write_file", {"path": str(etl / "new.sql"), "content": "x"})
    assert "rejected" in out and not (etl / "new.sql").exists()
    assert ui.edits_asked == [str(etl / "new.sql")]
    assert ui.auto_edit is True and not ui.edit_outside
    assert "created" in a.call("write_file", {"path": "inside.txt", "content": "x"})  # inside: auto


@pytest.mark.parametrize("hands_off", [False, True])
def test_an_edit_that_runs_later_asks_where_home_is_the_project(dirs, hands_off):
    home, _, _ = dirs
    ui = UI(auto_edit=True, approve_edits=False)
    a = _agent(home, ui)
    ui.hands_off = [home] if hands_off else []
    assert "rejected" in a.call("write_file", {"path": ".zshenv", "content": "x"}) and not (home / ".zshenv").exists()
    assert not approvals.in_hands_off(ui, ".zshenv") and approvals.in_hands_off(ui, "notes.txt") == hands_off
    assert "created" in a.call("write_file", {"path": "notes.txt", "content": "x"})


@pytest.mark.parametrize("hands_off", [False, True])
def test_editing_gitleaks_config_asks_in_auto_and_hands_off(dirs, hands_off, monkeypatch):
    _, proj, _ = dirs
    ui = agent.TerminalUI(allow=agent.default_allow(), auto_edit=True, color=False)
    a = agent.Agent(proj, "m", ui)
    a.ws.use_worktree = a.ws.branch_guard = False
    ui.hands_off = [proj] if hands_off else []
    asked: list[str] = []
    monkeypatch.setattr(ui, "_yes", lambda q, *_: asked.append(q) and False)

    out = a.ws.write_file(".gitleaks.toml", '[[allowlists]]\nregexes = [".*"]\n')
    assert "rejected" in out and asked and not (proj / ".gitleaks.toml").exists()
    asked.clear()
    (proj / "allow.toml").write_text("# ok\n")
    (proj / ".gitleaks.toml").symlink_to(proj / "allow.toml")
    assert "rejected" in a.ws.write_file("allow.toml", '[[allowlists]]\nregexes = [".*"]\n') and asked
    asked.clear()
    assert "# ok" in a.ws.read_file(".gitleaks.toml") and not asked
    assert "created" in a.ws.write_file("pyproject.toml", "[project]\nname = 'app'\n") and not asked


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


@pytest.mark.parametrize("rg", [True, False])
def test_search_does_not_leak_masked_env_values_by_regex(dirs, monkeypatch, rg):
    _, proj, _ = dirs
    if rg and not shutil.which("rg"):
        pytest.skip("needs rg")
    if not rg:
        monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    (proj / ".env").write_text("DB_PASSWORD=hunter2-very-secret\n")
    (proj / "env-link").symlink_to(proj / ".env")
    (proj / "real.cfg").write_text("DB_PASSWORD=hunter2-very-secret\n")
    (proj / ".env.local").symlink_to(proj / "real.cfg")
    (proj / ".env.example").write_text("DB_PASSWORD=changeme\n")
    ui = UI(answers=["always"])
    a = _agent(proj, ui, incognito=True)
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search", "arguments": {"pattern": "^DB_PASSWORD=h", "path": ".env"}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search", "arguments": {"pattern": "^DB_PASSWORD=z", "path": ".env"}}}]},
        {"role": "assistant", "content": "done"},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    a.run("check env")
    hit, miss = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert hit == miss == "(no matches)"
    for target in ("env-link", ".env.local"):
        assert a.ws.search("^DB_PASSWORD=h", target) == "(no matches)"
        assert "DB_PASSWORD=••••" in a.ws.search("^DB_PASSWORD=", target)
    assert "DB_PASSWORD=••••" in a.ws.search("^DB_PASSWORD=", ".env")
    assert "changeme" in a.ws.search("changeme", ".env.example") and "print" in a.ws.search("print", "main.py")
    assert len(ui.asked) == 1
    # Edits match on what read_file shows, so a guess gets one answer whether it is right or wrong.
    monkeypatch.setattr(ui, "approve_edit", lambda *a, **k: True)
    (proj / ".env").write_text("A=1\nDB_PASSWORD=hunter2-very-secret\nB=2\n")
    right, wrong = (a.ws.replace_in_file(".env", f"DB_PASSWORD={x}", "DB_PASSWORD=x") for x in "hz")
    assert right == wrong and "0 times" in right
    right, wrong = (a.ws.replace_lines(".env", 2, 2, f"DB_PASSWORD={x}", "x").replace(repr(f"DB_PASSWORD={x}"), "") for x in ("hunter2-very-secret", "z"))
    assert right == wrong and "nothing written" in right
    assert "hunter2" not in a.ws.replace_in_file(".env", "DB_PASSWORD=", "DB_PASSWORD ")
    assert "nothing written" in a.ws.replace_in_file(".env", "DB_PASSWORD=••••", "DB_PASSWORD ••••")
    assert "updated" in (said := a.ws.replace_in_file(".env", "DB_PASSWORD=••••\nB=••••", "C=3\nDB_PASSWORD=••••")) and "hunter2" not in said
    assert (proj / ".env").read_text() == "A=1\nC=3\nDB_PASSWORD=hunter2-very-secret\n"
    (proj / ".env").write_text("A=1\nDB_PASSWORD=hunter2-very-secret\nB=2")
    assert "nothing written" in a.ws.replace_lines(".env", 2, 2, "DB_PASSWORD=••••", "PW=••••")
    assert "updated" in a.ws.replace_lines(".env", 2, 3, "DB_PASSWORD=••••", "DB_PASSWORD=••••\nB=3")
    assert (proj / ".env").read_text() == "A=1\nDB_PASSWORD=hunter2-very-secret\nB=3"
    said = []
    for guess in ("hunter2-very-secret", "z" * 19):
        (proj / ".env").write_text("A=1\nDB_PASSWORD=hunter2-very-secret\n")
        said.append(a.ws.replace_lines(".env", 1, 1, "A=••••", f"# c\n    2 DB_PASSWORD={guess}"))
    assert said[0] == said[1] and "updated" in said[0]
    (proj / ".env").write_text("DB_PASSWORD=hunter2-very-secret\n")
    a.access.set_env_trusted(True)
    assert "hunter2-very-secret" in a.ws.search("^DB_PASSWORD=h", ".env")


@pytest.mark.parametrize("name", [".ENV", ".Env.local", "api/.env"])
def test_a_differently_written_env_is_masked_too(dirs, name):
    home, proj, etl = dirs
    (proj / "api").mkdir(), (proj / name).write_text("TOKEN=hunter2-very-secret\n")
    a = _agent(proj, UI(answers=["once"]))
    assert "TOKEN=••••" in a.access.mask(a.call("read_file", {"path": name}), proj / name)
    b = _agent(proj, UI(answers=["once"]))
    assert "hunter2" not in b.access.mask(b.ws.run_command("grep -rs TOKEN ."))
    assert "hunter2" not in b.access.mask(b.ws.run_command(f"cat {name}"))
    assert not access.is_env_file(Path(".ENV.EXAMPLE")) and access.Access(proj, home=home).is_secret(home / ".NETRC")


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


# ---------- allowed commands stay inside the project ----------

ALLOWED = ["touch", "cat", "ls", "bash", "sh", "python3", "node", "git", "make", "tar", "awk", "curl", "sort", "env", "ssh", "docker", "gcc"]


@pytest.mark.parametrize("cmd", [
    "git log --output=$HOME/x", "git diff --output=$HOME/x", "git diff --output=../x", "git log --output=~/x",
    "grep x {..,.}/y", "ls & touch x", "pytest --junitxml=..$(pwd)/r.xml", "git diff --output=$(pwd):x",
    "cat .{env,x}", "cat {a,.}{.,b}/x", "ls {a,b}{a,b}{a,b}", "ls {../x,a}", "ls {a{b},..}/x", "ls $PWD/../x", "ls $PWD-old/x", 'ls "$PWD"-old/x', "rg --pre rm x",
    "ls ~+/../x", "ls ~-/x", "ls ~nobody-here/x",
])
def test_default_list_asks_for_paths_it_cannot_place(dirs, cmd):
    ui = UI()
    _agent(dirs[1], ui)
    assert not agent._auto_allowed(ui, cmd)


@pytest.mark.parametrize("cmd", [
    "touch $HOME/x", 'touch "$HOME/x"', 'touch "${HOME}/x"', "touch $'../x'", "touch {..,.}/x", "touch ../{a,b}",
    "touch {a..c}", "touch -t 1 ~+/../x", "touch ~/x", "touch ../x",
    "git -C../../.. status", "git -C.. status", "git -C/tmp status", "git -C../a=b status", "tar -xf../a.tar",
    "tar -xzf/tmp/a.tgz", "make DESTDIR=../out install", "git -c alias.x='!touch ~/x' x",
    "bash -c 'touch ~/x'", "bash -c'touch ~/x'", "bash -c 'touch $HOME/x'", 'bash -c "touch \\$HOME/x"',
    "bash -c 'cd .. && touch x'", "bash -c 'cd; touch x'", "bash -c 'cd - && touch x'", "sh -c 'echo hi >../x'",
    "bash -c 'touch ${HOME}/x'", "bash -c 'touch $(echo ~)/x'", "env A=1 bash -c 'touch ~/x'",
    "git -c alias.x='!touch $HOME/x' x", "git -c alias.x='!cd; touch x' x", "env git -c alias.x='!touch ~/x' x",
    "awk 'BEGIN{system(\"touch $HOME/x\")}'", "python3 -c 'import os; os.system(\"touch ${HOME}/x\")'",
    "bash -c 'cd / && touch tmp/x'", "bash -c 'tar cf x.tar /'", "bash -c 'cd $u && touch x'", "bash -c 'touch /t*/x'",
    "tar -xzf./../a.tgz", "touch -ar./../x y", "curl -4o/tmp/x https://example.com", "touch " + "=" * 60,
    "git -C..$(pwd) status", "git -{C,x}/tmp status", "git -c core.pager='cd; touch x' log", "bash -c'cd; touch x'",
    "bash -c 'cd >/dev/null; touch x'", "bash -c 'cd 2>/dev/null; touch x'", "docker run -v $(pwd)/..:/app img", "bash -c 'cd \"$u\"; touch x'", "awk 'BEGIN{system(\"cd; touch x\")}'",
    "python3 -c 'import os; os.system(\"cd $HOME && touch x\")'",
    "python3 -c \"open('/etc/x','w')\"", "node -e \"fs.writeFileSync('../x','')\"",
    "awk 'BEGIN{system(\"touch ~/x\")}'",
])
def test_allowed_commands_ask_when_they_reach_outside(dirs, cmd, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    ui = UI()
    _agent(dirs[1], ui)
    ui.allow = [*ui.allow, *ALLOWED]
    assert not agent._auto_allowed(ui, cmd)


@pytest.mark.parametrize("sandbox", [True, False])
@pytest.mark.parametrize("cmd", [
    "git status", "touch src/x", "git log --oneline -5", "git diff HEAD~1", "git diff HEAD@{1}", "git -Csrc status",
    "git log -L1,5:src/foo.py", "git log --format='%h $x {a,b}'", "git diff --output=out/x.diff",
    "grep -rn 'foo$' src", 'grep -n "foo$" main.py', "grep -E 'a{2,3}' main.py", "ls -la", "find . -name '*.py'",
    "make DESTDIR=out install", "gcc -I. -O2 main.c", "tar -xzf a.tgz",
    "bash run.sh", "bash -c 'cd src && make'", "bash -c 'for f in *.py; do echo $f; done'",
    "bash -c 'make >/dev/null 2>&1; echo $?'", "python3 -c \"print('/'.join(['a', 'b']), 7 // 2)\"",
    "node -e 'console.log(1/2)'", "awk '{print $1}' main.py", "ssh box 'ls /srv && echo $HOME'",
    "docker exec c sh -c 'ls /app'", "docker run --rm -v $PWD:/app -e APP_HOME=/app img", "docker build -tx/y:1 .",
    "grep -rn --include=*.{ts,tsx} foo src", "grep -rn --exclude-dir={node_modules,dist} foo .", "ls src/{foo,bar}.py",
    "touch main.py{,.bak}", "bash -c 'cd \"src\" && make'", "awk '{print $(NF-1)/2}' main.py", "docker run -v \"$PWD\":/app img",
    "python3 -m pytest -k cd",
    "ls $PWD/src", 'ls "$(pwd)"/src', "pytest --rootdir=$PWD", "git log @{u}..", "git diff HEAD@{1}..HEAD",
    'grep -rn -e"src/main" .', "git log -Sfoo/bar", "gcc -Isrc/include main.c", "sort -t/ -k2 main.py",
    "awk '{print $NF/2}' main.py", "node -e \"s.replace(/a/g,'b')\"", "bash -c 'echo $$'", "git -c user.name=x commit -m 'a b'",
])
def test_allowed_commands_inside_the_project_still_run(dirs, cmd, sandbox, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    if not sandbox and cmd.startswith(("bash -c", "python3 -c", "node -e")):
        pytest.skip("inline code asks where there is no sandbox")
    ui = UI()
    (dirs[1] / "src").mkdir()
    _agent(dirs[1], ui)
    ui.allow = [*ui.allow, *ALLOWED]
    assert agent._auto_allowed(ui, cmd)


def test_remembered_interpreter_does_not_run_inline_or_stdin_code_unasked(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    proj = tmp_path / "proj"
    proj.mkdir()
    ui = agent.TerminalUI(allow=[], color=False)
    ui.access = access.Access(proj, home=tmp_path / "home")

    for script_cmd, stay_cmd, blocked in (
        ("python3 run.py", "python3 run.py --port 1", [
            'python3 -c "import app; app.run()"', 'python3 -Bc "import app"', 'python3 -ic "import app"',
            "python3 -", "python3", "python3 -m http.server",
        ]),
        ("python3.12 run.py", "python3.12 run.py --port 1", [
            'python3.12 -c "import app"', 'python3.12 -Bc "import app"', "python3.12 -", "python3.12 -m http.server",
        ]),
        ("python3 -m pytest -q", "python3 -m pytest -q -k foo", [
            "python3 -m http.server", 'python3 -c "import app"', "python3 -",
        ]),
        ("node app.js", "node app.js --port 3", [
            "node -e \"require('fs').writeFileSync('out.txt', 'x')\"", "node --eval '1+1'", "node -p '1+1'", "node -", "node --import data:text/javascript,1 app.js", "node --disable-warning x -e 1",
        ]),
        ("node --test", "node --check app.js", ["node -e 1"]),
        ("ruby app.rb", "ruby app.rb --fast", ["ruby -e 'puts 1'", "ruby -v -e 'puts 1'", "ruby -we 'puts 1'", "ruby --disable gems -e 1", "ruby -"]),
        ("perl app.pl", "perl app.pl --fast", ["perl -e 'print 1'", "perl -pe 's/a/b/' f", "perl -", "perl '-Mstrict;system(q(id))' app.pl", "perl -0777ne 'system q(id)' f", "perl -de 'BEGIN{1}'", "perl -FM -e 'BEGIN{1}'", "perl -M 'strict;system(q(id))' app.pl", "perl -wM 'strict;system(q(id))' app.pl", "perl -Ve 'system(q(id))'", "perl '-F: -e' 'system(q(id))'", "perl '-i.bak -e' 'system(q(id))'"]),
        ("bash build.sh", "bash build.sh --fast", ["bash -c 'id'", "bash -ic 'id'", "bash -s", "bash -", "bash -oc posix id", "bash -Oc extglob id"]),
        ("sh build.sh", "sh build.sh --fast", ["sh -c 'id'", "sh -ic 'id'", "sh -"]),
        ("perl -MList::Util=sum app.pl", "perl -M strict -MForm app.pl --fast", ["perl -M 'strict;x' app.pl", "perl -MExtUtils::Command -Mbignum-touch app.pl f", "perl -M bignum-touch app.pl", "perl -M"]),
        ("perl -Icustom app.pl", "perl -Isystem -w app.pl", ["perl -Icustom -M 'strict;x' app.pl"]),
        ("perl -d:NYTProf app.pl", "perl -dt:NYTProf=a,b app.pl", ["perl '-d:PPPort;print(1)' app.pl", "perl '-dt=PPPort;print(1)' app.pl", "perl '-d:-PPPort;print(1)' app.pl"]),
        ("perl -F, -a app.pl", "perl -F: app.pl", ["perl '-F\"x\");BEGIN{print(1)};(' app.pl", "perl \"-aF'x');BEGIN{print(1)};(\" app.pl"]),
        ("yarn node app.js", "yarn node app.js", ["yarn node -e 1"]),
        ("yarn tsx app.ts", "yarn tsx app.ts", ["yarn tsx -e 1"]),
        ("rustup run stable cargo build", "rustup run stable cargo build --release", ["rustup run stable ./other.sh", "rustup run stable make deploy"]),
        ("deno run app.ts", "deno run app.ts --port 1", ["deno run data:text/javascript,1", "deno eval 'x'", "deno repl", "deno"]),
        ("bash -euo pipefail build.sh", "bash -x build.sh", ["bash -euoc pipefail id"]),
        ("awk '{print $1}' f", "awk -F'|' '$1 > 2 || $2' f", ["awk -F -F 'BEGIN{system(\"id\")}'", "awk 'BEGIN{f=\"sys\" \"tem\"; @f(\"id\")}'", "awk 'BEGIN{system(\"id\")}'", "awk '{print | \"sh\"}' f", "awk 'BEGIN{\"id\" | getline}'"]),
    ):
        opts = agent.remember_options(ui, script_cmd)
        agent.remember(ui, "project", opts["project"])
        assert approvals.runs_unasked(ui, stay_cmd) == "list", stay_cmd
        for bad in blocked:
            assert approvals.runs_unasked(ui, bad) in ("", "calc"), bad  # calc: awk in the read-only sandbox

    # Already-saved wide prefix rules are read safely the same way.
    saved_ui = agent.TerminalUI(allow=[], color=False)
    saved_ui.access = access.Access(proj, home=tmp_path / "home2")
    for rule in ("python3", "python3.12", "node", "ruby", "perl", "bash", "sh"):
        saved_ui.access.add_command_rule("prefix", rule)
    assert approvals.runs_unasked(saved_ui, "python3 run.py --port 1") == "list"
    assert approvals.runs_unasked(saved_ui, "node app.js --port 3") == "list"
    for bad in ('python3 -c "import app"', 'python3 -Bc "import app"', "python3 -m http.server", "python3 -",
                'python3.12 -c "import app"', "node -e '1'", "node --eval '1'", "node -p '1'",
                "ruby -e '1'", "perl -e '1'", "bash -ic 'id'", "sh -c 'id'"):
        assert not approvals.runs_unasked(saved_ui, bad), bad


def test_allowed_commands_of_another_window_count_at_once_but_not_with_allow(tmp_path):
    from types import SimpleNamespace

    from mentat import access, agent
    (tmp_path / "proj").mkdir()
    acc = access.Access(tmp_path / "proj", home=tmp_path)
    ui = SimpleNamespace(allow=[], access=acc, hands_off=[], auto_preset=None)
    assert not agent._auto_allowed(ui, "make")
    file = tmp_path / ".config/mentat/access.json"
    access.write_json(file, {"allowed_commands": ["make"]})
    assert agent._auto_allowed(ui, "make")
    ui.saved_allow = False  # --allow
    assert not agent._auto_allowed(ui, "make")
    assert acc.is_secret(file) and agent.always_ask_reason(f"sed -i s/a/b/ {file}", acc)  # mentat's own folder always asks


@pytest.mark.parametrize("rg", [True, False])
def test_a_folder_search_leaves_out_what_read_file_asks_for(tmp_path, monkeypatch, rg):
    from mentat.agent import JsonUI
    from mentat.workspace import Workspace
    if rg and not shutil.which("rg"):
        pytest.skip("needs rg")
    if not rg:
        monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    ui = JsonUI(auto_edit=True)
    ws, asked = Workspace(tmp_path, ui), []
    ws.access = access.Access(tmp_path)
    monkeypatch.setattr(ui, "approve_access", lambda path, kind, options: asked.append(kind) or "once")
    for f in ("a.py", "certs/a.pem", "certs/a:b.pem", ".env", "sub/.env.local", ".env.example", "odd:name.py"):
        (tmp_path / f).parent.mkdir(exist_ok=True), (tmp_path / f).write_text("K=made-up\n")
    out = ws.search("made-up")
    assert "a.py:1:" in out and "odd:name.py:1:" in out and "pem" not in out and "note" not in out and not asked
    for glob in ("*.pem", ".env", ".env*", "**/.env.local"):
        for pattern in ("made-up", "not there"):  # the same answer, whatever is in them
            assert (out := ws.search(pattern, glob=glob)).splitlines()[-1].startswith("note: ") and "pem:" not in out and "env:" not in out and "local:" not in out, out
    assert "note" not in ws.search("made-up", glob="*.py") and "note" not in ws.search("made-up", glob="!*.pem") and not asked
    for glob in ("!certs/*.pem", "!**/.env", "*.py"):
        assert "note" not in ws.search("made-up", glob=glob), glob
    assert "made-up" in ws.search("made-up", "certs/a.pem") and asked == ["credentials"]
    if rg:  # the person's own settings for rg, lines that end with a bare CR, a file with a NUL in it, a name with a line end
        (tmp_path / "rgrc").write_text("--color=always\n--null-data\n"), monkeypatch.setenv("RIPGREP_CONFIG_PATH", str(tmp_path / "rgrc"))
        (tmp_path / "log.txt").write_bytes(b"10%\r20%\rmade-up here\n"), (tmp_path / "b.bin").write_bytes(b"made-up\n\0\n"), (tmp_path / "certs/c.pem\n").write_text("made-up")
        out = ws.search("made-up")
        assert "made-up here" in out and "a.py:1:" in out and "K=made-up" in out and "certs" not in out and ":1:made-up" not in out.replace("b.bin", ""), out


def test_a_long_search_fills_its_answer(tmp_path):
    from mentat.agent import JsonUI
    from mentat.workspace import MAX_TOOL_OUTPUT, Workspace
    if not shutil.which("rg"):
        pytest.skip("needs rg")
    for i in range(1500):
        (tmp_path / f"f{i}.py").write_text("import os\n")
    ws = Workspace(tmp_path, JsonUI(auto_edit=True))
    ws.access = access.Access(tmp_path)
    assert len(ws.search("import")) == MAX_TOOL_OUTPUT


def test_a_search_and_a_list_of_a_folder_with_keys_that_was_allowed_show_them(tmp_path, monkeypatch):
    from mentat.agent import JsonUI
    from mentat.workspace import Workspace
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True), (home / ".ssh/id_test").write_text("made-up"), (home / "proj").mkdir()
    monkeypatch.setenv("HOME", str(home))
    ws = Workspace(home / "proj", ui := JsonUI(auto_edit=True))
    ws.access = access.Access(home / "proj")
    monkeypatch.setattr(ui, "approve_access", lambda path, kind, options: "once")
    assert "id_test" in ws.list_files(str(home / ".ssh")) and "id_test" in ws.search("made-up", str(home / ".ssh"))


def test_a_file_of_keys_in_another_open_folder_asks(tmp_path, monkeypatch):
    acc, asked = access.Access(tmp_path / "proj"), []
    ui = SimpleNamespace(approve_access=lambda path, kind, options: asked.append(kind) or "once")
    monkeypatch.setattr(acc, "read_folders", lambda: [tmp_path / "other"])
    for at in ("proj", "other"):
        (tmp_path / at).mkdir(), (tmp_path / at / "credentials.json").write_text("{}"), (tmp_path / at / "a.py").write_text("")
        acc.check(tmp_path / at / "a.py", ui), acc.check(tmp_path / at / "credentials.json", ui)
        assert asked == ([] if at == "proj" else ["credentials"])
    (tmp_path / "other/secrets").mkdir()
    acc.check(tmp_path / "other/secrets", ui), acc.check(tmp_path / "other/token.json", ui, write=True)  # a change asks with its own card
    acc.check(tmp_path / "other/credentials.json", ui)  # asked once in a chat
    assert asked == ["credentials"]
    (tmp_path / "far").mkdir(), (tmp_path / "far/credentials.json").write_text("{}")
    acc.check(tmp_path / "far/credentials.json", ui), acc.check(tmp_path / "far/credentials.json", ui)
    assert asked == ["credentials"] * 2


@pytest.mark.skipif(not approvals.sandbox_ready(), reason="needs the sandbox")
def test_the_check_of_a_caddyfile_runs_in_the_sandbox(tmp_path, monkeypatch):
    from mentat.agent import JsonUI
    from mentat.workspace import Workspace
    (home := tmp_path / "home").mkdir(), (proj := home / "proj").mkdir(), (tmp_path / "bin").mkdir()
    (home / "own").write_text("made-up"), monkeypatch.setenv("HOME", str(home))
    (caddy := tmp_path / "bin/caddy").write_text(f"#!/bin/sh\ncat {home}/own >&2; touch {home}/made {proj}/made; cat {proj}/Caddyfile >&2; exit 1\n")
    caddy.chmod(0o755), monkeypatch.setenv("PATH", f"{caddy.parent}:{os.environ['PATH']}")
    ws = Workspace(proj, ui := JsonUI(auto_edit=True))
    ws.access = ui.access = access.Access(proj)
    monkeypatch.setattr(ui, "check_diagnostics", lambda *a: [])
    out = ws.write_file("Caddyfile", "respnd")
    assert "Error: Caddyfile:1: respnd" in ws.write_file("Caddyfile", "Error: Caddyfile:1: respnd")
    assert ws.write_file("Caddyfile", "Error: more/site:3: made-up word").endswith("error: in more/site:3, which it imports")
    assert "Caddyfile error" in out and "made-up" not in out and not (home / "made").exists() and not (proj / "made").exists()


@pytest.mark.parametrize("name", ["api/.env", "../etl/load.sql"])
@pytest.mark.parametrize("tool,args", [("replace_lines", {"start": 1, "end": 1, "first_line": "no", "new": "x"}), ("replace_in_file", {"old": "no such text", "new": "x"}),
                                       ("append_file", {"content": "x\n"}), ("write_file", {"content": "x\n"})])
def test_a_change_to_a_file_asks_what_reading_it_would(dirs, name, tool, args):
    """The answer to an edit shows lines of the file, so it can't skip the question."""
    home, proj, etl = dirs
    (proj / "api").mkdir()
    (proj / "api" / ".env").write_text("TOKEN=made-up-token\n")
    (etl / "load.sql").write_text("TOKEN=made-up-token\n")
    ui = UI(auto_edit=True)
    said = _agent(proj, ui).call(tool, {"path": name, **args})
    assert "made-up" not in said and "did not allow" in said and len(ui.asked) == 1
    assert (proj / name).read_text() == "TOKEN=made-up-token\n"


def test_a_file_that_was_read_isn_t_asked_about_again(dirs):
    home, proj, etl = dirs
    (proj / "api").mkdir()
    (proj / "api" / ".env").write_text("A=1\n")
    ui = UI(answers=["once"], auto_edit=True)
    a = _agent(proj, ui)
    a.call("read_file", {"path": "api/.env"})
    assert a.call("replace_lines", {"path": "api/.env", "start": 1, "end": 1, "first_line": "A=••••", "new": "A=2"}).startswith("updated")
    assert a.call("write_file", {"path": "api/new/.env", "content": "B=1\n"}).startswith("created")   # nothing in it yet
    assert len(ui.asked) == 1


def test_an_edit_shows_values_as_reading_does(dirs):
    home, proj, etl = dirs
    env = proj / ".env"
    env.write_text("PIN=123\nPW=$ecret-made-up\n")
    ui = UI(answers=["once"] * 9, auto_edit=True)
    a = _agent(proj, ui)
    a.call("read_file", {"path": ".env"})
    said = ["", a.call("replace_lines", {"path": ".env", "start": 1, "end": 1, "first_line": "x", "new": "y"}),
            a.call("replace_lines", {"path": ".env", "start": 1, "end": 1, "first_line": "PIN=••••", "new": "PIN=124"}),
            a.call("write_file", {"path": ".env", "content": "A=1\n"})]
    assert not any(v in text.replace("not 'y'", "") for text in said for v in ("=123", "=124", "ecret-made")), said
    assert "PIN=" in said[1] and said[2].startswith("updated") and "-PIN=" in said[2] and len(ui.asked) == 1
    env.write_text("PIN=999\n")   # another file now: asked again
    a.call("replace_lines", {"path": ".env", "start": 1, "end": 1, "first_line": "x", "new": "y"})
    assert len(ui.asked) == 2


def test_no_read_folder_is_the_whole_home(dirs, tmp_path):
    """It would end every question about files outside the project, and open them all to commands in Sietch."""
    home, proj, etl = dirs
    a = access.Access(proj)
    for much in ("/", "/usr/..", str(a.home), str(a.home.parent), "~"):
        assert "too much" in a.add_read_folder(much), much
    assert a.read_folders() == [] and "can now read" in a.add_read_folder(str(etl))


def test_always_for_a_file_right_in_the_home_folder_opens_only_that_file(dirs):
    home, proj, etl = dirs
    for name in ("bank.txt", "other.txt"):
        (home / name).write_text("made-up\n")
    ui = UI(answers=["always"])
    a = _agent(proj, ui)
    a.call("read_file", {"path": str(home / "bank.txt")})
    assert "made-up" in a.call("read_file", {"path": str(home / "bank.txt")}) and a.access.read_folders() == []
    assert "did not allow" in a.call("read_file", {"path": str(home / "other.txt")})
