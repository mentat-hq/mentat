"""Hands-off mode: no approvals, but only inside the folders the person picked."""
import socket
import subprocess
import io
import os
import re
import shutil
import sys
import time

import pytest
import json
from pathlib import Path

from mentat import access as access_mod
from mentat import agent, approvals, modes, prtext, sietch


def _ui(tmp_path: Path, zones=("proj", "dl")) -> agent.TerminalUI:
    for d in ("proj", "dl", "other"):
        (tmp_path / d).mkdir(exist_ok=True)
    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)
    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")
    ui.hands_off = [(tmp_path / z).resolve() for z in zones]
    return ui


def test_commands_inside_the_folders_run(tmp_path: Path):
    ui = _ui(tmp_path)
    dl = tmp_path / "dl"
    for cmd in ["rm -rf build", f"rm -rf {dl}/old", f"mv notes.txt {dl}/", "git push origin topic",
                "npm install", f"ls {dl}/*.zip | wc -l", "python3 scripts/build.py --out=dist",
                "find . -name '*.o' -delete", "curl -o x.tgz https://example.com/x.tgz", "make 2>&1 | tail -5"]:
        assert agent.hands_off_ok(ui, cmd), cmd


def test_anything_reaching_outside_still_asks(tmp_path: Path):
    ui = _ui(tmp_path)
    other = tmp_path / "other"
    for cmd in ["rm -rf ~", "rm -rf /", "rm -rf ..", f"rm -rf {other}", "rm -rf $HOME", "rm -rf `echo ~`",
                "cd .. && rm -rf proj", "cat list | xargs rm -rf", "bash -c 'rm -rf ~'", "python3 -c 'import os'",
                "sudo rm -rf build", "scp x server:/tmp/", "rsync -a --delete . server:backup", f"ls {tmp_path}/*",
                "rm -rf ~/.ssh", "echo hi > ~/.bashrc", "cat <<EOF > x\nhi\nEOF", "env X=1 rm -rf ~"]:
        assert not agent.hands_off_ok(ui, cmd), cmd


def test_off_when_no_folders(tmp_path: Path):
    ui = _ui(tmp_path, zones=())
    assert not agent.hands_off_ok(ui, "ls")
    assert not agent.in_hands_off(ui, "src/x.py")


def test_edits_and_reads_inside_only(tmp_path: Path):
    ui = _ui(tmp_path)
    assert agent.in_hands_off(ui, "src/x.py")
    assert agent.in_hands_off(ui, str(tmp_path / "dl" / "a.txt"))
    assert not agent.in_hands_off(ui, str(tmp_path / "other" / "a.txt"))
    assert ui.approve_access(str(tmp_path / "dl" / "a"), "outside", ["once", "always"]) == "once"


def test_home_and_system_folders_refused(tmp_path: Path):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    assert access_mod.hands_off_folder_refusal(home, home=home)
    assert access_mod.hands_off_folder_refusal(tmp_path, home=home)  # contains home
    assert access_mod.hands_off_folder_refusal("/", home=home)
    assert access_mod.hands_off_folder_refusal("/usr", home=home)
    assert access_mod.hands_off_folder_refusal(tmp_path / "missing", home=home)
    assert access_mod.hands_off_folder_refusal(home / "Downloads", home=home) == ""


def test_set_mode_message(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the pick is saved there
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui)
    lines = [json.dumps({"type": "set_mode", "mode": "hands-off", "folders": [str(proj), "/", str(Path.home())]}),
             json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    assert ui.hands_off == [proj.resolve()] and ui.auto_edit
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    mode = [e for e in evs if e.get("type") == "mode"][-1]
    assert mode["mode"] == "hands-off" and mode["folders"] == [str(proj.resolve())]
    assert any(e.get("type") == "error" and "home folder" in e["text"] for e in evs)


def test_mode_note_and_system_prompt(tmp_path: Path, monkeypatch):
    """The notice is a mode line for the person; the model learns the folders from its system prompt."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the pick is saved there
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui)
    lines = [json.dumps({"type": "set_mode", "mode": "hands-off", "folders": [str(proj)]}), json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    notes = [e for e in evs if e.get("type") == "mode_note"]
    assert notes and notes[-1]["mode"] == "hands-off" and notes[-1]["text"] == "Hands-off in 1 folder"
    assert notes[-1]["folders"] == [str(proj.resolve())]  # shown on hover
    assert not any(e.get("type") == "info" and "Hands-off" in e.get("text", "") for e in evs)
    assert "HANDS-OFF MODE" in a.messages[0]["content"] and str(proj.resolve()) in a.messages[0]["content"]
    out.truncate(0), out.seek(0)
    agent.json_repl(a, inp=io.StringIO(json.dumps({"type": "set_mode", "mode": "edit"}) + "\n" + json.dumps({"type": "quit"}) + "\n"))
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    assert any(e.get("type") == "mode_note" and "Hands-off is off" in e["text"] for e in evs)
    assert "HANDS-OFF MODE" not in a.messages[0]["content"]



def test_quiet_set_mode_has_no_chat_line(tmp_path: Path):
    """#299: the panel re-applies Hands-off to a restarted agent with quiet; the mode is on, no second chat line."""
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui)
    lines = [json.dumps({"type": "set_mode", "mode": "hands-off", "folders": [str(proj)], "quiet": True}),
             json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    assert ui.hands_off == [proj.resolve()] and ui.auto_edit
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    assert [e for e in evs if e.get("type") == "mode"][-1]["mode"] == "hands-off"
    assert not any(e.get("type") == "mode_note" for e in evs)

# Escapes found in the Dec 2026 live test: each one used to run without a card.
ESCAPES = [
    "command cd && touch decoy", "builtin cd; touch decoy", "if true; then cd; fi; touch decoy",
    "{ cd; touch decoy; }", "cat <(cd && touch decoy)", "(cd .. && touch decoy)", "time cd", "! cd; touch decoy",
    "for d in x; do cd; done; touch decoy", "coproc cd", "X=.. cd", "f() { cd; }; f",
    "echo 'touch ~/decoy' | bash", "echo 'touch ~/decoy' | sh -s", "python3 - <<< 'import os'",
    "python3 <<< 'import os'", "touch {..,x}/decoy", "touch {/tmp,.}/decoy", "git -C.. status", "cp -t/tmp x",
    "tar -C/tmp -xf a.tar", "make -C/tmp", "find . -exec sh -c 'touch ~/decoy' \\;", "trap 'touch ~/decoy' EXIT",
    "git -c alias.x='!touch ~/decoy' x", "awk 'BEGIN{system(\"touch ~/decoy\")}'", "vim -c '!touch ~/decoy' x",
    "sed -i '1e touch ~/decoy' f", "setsid sh -c x", "stdbuf -o0 sh -c 'x'", "~/bin/x", "rm -rf out/",
    "touch out/decoy", "ln -s ~ link", "ln -s .. up && touch up/decoy",
]


def test_escapes_ask(tmp_path: Path):
    ui = _ui(tmp_path)
    (tmp_path / "proj" / "out").symlink_to(tmp_path / "other")
    for cmd in ESCAPES:
        assert not agent.hands_off_ok(ui, cmd), cmd


def test_ordinary_commands_still_run(tmp_path: Path):
    ui = _ui(tmp_path)
    for cmd in ["X=1 touch decoy", "cat <(ls)", "git commit -m \"Don't crash on empty input\"",
                "git commit -m 'fix login bug'", "ls > out.txt", "./run.sh", "python3 x.py < in.txt"]:
        assert agent.hands_off_ok(ui, cmd), cmd


def test_symlink_out_of_the_folder_is_not_editable(tmp_path: Path):
    ui = _ui(tmp_path)
    (tmp_path / "proj" / "out").symlink_to(tmp_path / "other")
    (tmp_path / "proj" / "dang").symlink_to(tmp_path / "other" / "new.txt")
    assert not agent.in_hands_off(ui, "out/x") and not agent.in_hands_off(ui, "dang")


@pytest.mark.skipif(agent.sandbox_argv("true", [Path("/tmp")], Path("/tmp")) is None, reason="no usable bwrap")
def test_write_outside_from_a_script_asks(tmp_path: Path, monkeypatch):
    """A script the model wrote in the folder passes the word check. The sandbox stops its write outside, and
    then the person gets the card: outside the folders always asks, it is never run or refused silently."""
    proj, other = tmp_path / "proj", tmp_path / "other"
    proj.mkdir(), other.mkdir()
    (proj / "run.sh").write_text(f"touch inside\ntouch {other}/decoy\n")
    monkeypatch.setenv("OTHER", str(other))  # so the sandbox shows it, to read
    ui = agent.TerminalUI(allow=[], color=False)
    a = agent.Agent(proj, "m", ui)
    ui.hands_off = [proj.resolve()]
    asked = []
    monkeypatch.setattr(ui, "_yes", lambda q: asked.append(q) or False)
    out = a.ws.run_command("sh run.sh")
    assert asked == ["Allow this command?"], out
    assert not (other / "decoy").exists(), out
    assert (proj / "inside").exists() and "declined" in out, out
    asked.clear()
    monkeypatch.setattr(ui, "_yes", lambda q: asked.append(q) or q == "Allow this command?")
    a.ws.run_command("sh run.sh")
    assert (other / "decoy").exists()  # the person said yes: it runs outside the sandbox


@pytest.mark.skipif(agent.sandbox_argv("true", [Path("/tmp")], Path("/tmp")) is None, reason="no usable bwrap")
def test_sandbox_lets_a_worktree_commit(tmp_path: Path):
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    g = lambda *a, cwd=repo: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd,  # noqa: E731
                                            check=True, capture_output=True)
    g("init", "-q"), g("commit", "-q", "--allow-empty", "-m", "base"), g("worktree", "add", "-q", str(tmp_path / "wt"))
    wt = tmp_path / "wt"
    argv = agent.sandbox_argv("git -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -q --allow-empty -m x", [wt], wt)
    assert subprocess.run(argv, cwd=wt, capture_output=True).returncode == 0


def test_pwd_and_path_extensions_run_in_the_folders(tmp_path: Path):
    """#302: `$(pwd)`, `$PWD` and `NAME=$NAME:...` are understood; the reported command no longer asks."""
    ui = _ui(tmp_path)
    for cmd in ["export PYTHONPATH=$PYTHONPATH:$(pwd)/src && uv run pytest -q tests/test_coauthor.py",
                'PYTHONPATH="$PYTHONPATH:$PWD/src" python3 -m pytest -q', "ls $(pwd)/src", "ls `pwd`/src",
                "ls ${PWD}/src", "export PATH=$(pwd)/bin:$PATH && make", "export CI=1 && uv run pytest",
                "uv run pytest -q tests", "uv run python scripts/build.py", "uv run --with rich python x.py"]:
        assert agent.hands_off_ok(ui, cmd), (cmd, agent.hands_off_why(ui, cmd))


# Each must still ask: a $VAR that isn't a plain search-path extension, or one that reaches outside.
DOLLAR_ESCAPES = [
    "rm -rf $HOME", "X=$X; rm -rf $X", "A=$A$(rm -rf ~)", "make DESTDIR=$DESTDIR install", "echo A=$A",
    "HOME=$HOME/x ls", "export PATH=/usr/evil:$PATH && ls", "export A=$A:~/.ssh", "ls ${PWD}/..",
    "ls $(pwd)/../other", "export X=$(curl -s example.com)", "cd /tmp && rm -rf $(pwd)", "ls $PWDX",
    "rm -rf ${HOME}", "touch $(pwd)/../../decoy", "X=$X:$(id) ls", "PYTHONPATH=$PYTHONPATH:/etc python3 x.py",
    "uv run python -c 'import os'", "uv run --with x python -c 'x'", "uv run --directory /tmp/x pytest",
    "uv run --directory=.. pytest", "uv run python -", "ls | uv run python -",
]


@pytest.mark.parametrize("cmd", DOLLAR_ESCAPES)
def test_dollar_escapes_still_ask(tmp_path: Path, cmd: str):
    ui = _ui(tmp_path)
    assert not agent.hands_off_ok(ui, cmd)
    assert agent.hands_off_why(ui, cmd)


def test_card_says_why_it_asks(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    ui.access = access_mod.Access(proj, home=tmp_path / "home")
    ui.hands_off = [proj.resolve()]
    ui._wait = lambda req_id, kind, what, limit=None: {"approved": False}
    assert not ui.approve_command("ls $HOME")
    card = [json.loads(x) for x in out.getvalue().splitlines() if '"approve_command"' in x][-1]
    assert card["remember"]["why"] == "It uses $VARS or $(...), which can't be checked"
    assert agent.hands_off_card_why(ui, f"touch {tmp_path}/other/x").endswith("is outside your folders")


def test_bare_python_becomes_uv_run_in_uv_projects(tmp_path: Path):
    (tmp_path / "uv.lock").write_text("")
    (tmp_path / "pyproject.toml").write_text("")
    cases = {
        "python3 -c 'import mentat'": "uv run python -c 'import mentat'",
        "export PYTHONPATH=$PYTHONPATH:$(pwd) && python3 x.py": "export PYTHONPATH=$PYTHONPATH:$(pwd) && uv run python x.py",
        "PYTHONPATH=src python x.py": "PYTHONPATH=src uv run python x.py",
        "(python3 a.py)": "(uv run python a.py)",
        "git commit -m 'fix; python3 x'": "git commit -m 'fix; python3 x'",  # inside quotes
        "python3 -m pip install x": "python3 -m pip install x",
        "python3 -m venv .v": "python3 -m venv .v",
        "which python3": "which python3",
        "uv run python x": "uv run python x",
    }
    for cmd, want in cases.items():
        assert agent.uv_python(cmd, tmp_path) == want, cmd
    assert agent.uv_python("python3 x.py", tmp_path / "missing") == "python3 x.py"  # not a uv project


def test_pr_create_colon_and_pytest_nodeid_approvals(tmp_path: Path, monkeypatch):
    ui = _ui(tmp_path)
    owned = "/tmp/mentat-pr-owned.md"
    monkeypatch.setattr(prtext, "OWN_BODY_FILES", {owned})

    assert agent.hands_off_why(
        ui, f"gh pr create --title 'Fix: skip install for REMOTE_WSL' --body-file {owned} --label needs-review"
    ) == ""
    assert "outside your folders" in agent.hands_off_why(
        ui, "gh pr create --title 'Fix: ok' --body-file /tmp/untrusted.md"
    )

    assert agent.hands_off_why(ui, "git commit -m 'Fix: login bug'") == ""
    assert agent.hands_off_why(ui, "uv run pytest tests/test_x.py::test_one") == ""

    for bad in [
        "uv run pytest ../outside/test_x.py::test_one",
        "git clone host:repo",
    ]:
        assert agent.hands_off_why(ui, bad), bad


def test_space_and_alias_escapes_still_ask(tmp_path: Path):
    ui = _ui(tmp_path)
    (tmp_path / "proj" / "my link").symlink_to(tmp_path / "other")
    for bad in [
        "git -c alias.x='!scp a host:b' x",
        "uv run --with 'rich >= 13' sudo id",
        "rm -rf 'my link'",
        "cat 'my link/secret'",
    ]:
        assert agent.hands_off_why(ui, bad), bad


def test_multiline_safe_and_bypass_commands(tmp_path: Path):
    ui = _ui(tmp_path)
    safe = [
        'git commit -m "Fix #590\n\nCloses #534\n\nCo-Authored-By: mentat (gemma4:12b) <mentat@mentat.local>"',
        "git commit -m 'Fix #590\n\nCloses #534\n\nCo-Authored-By: mentat (gemma4:12b) <mentat@mentat.local>'",
        'git add src/a.py\ngit commit -m "Fix\n\nCloses #534"\ngit push -u origin agy/fix',
        "export PYTHONPATH=$PYTHONPATH:$(pwd)/src\nuv run pytest -q",
        "# comment\ngit status",
    ]
    for cmd in safe:
        assert agent.hands_off_why(ui, cmd) == "", cmd

    unsafe = [
        "git status\nrm -rf /",
        "echo ok\nsudo id",
        "echo ok # comment\nsudo id",
        "echo ok\r\nsudo id",
        "echo ok\npython -c 'import os'",
        "echo ok\nuv run python -c 'import os'",
        "c\\\nd /tmp",
        "python -c 'print(1)'",
        "python3 -c'import os' foo",
        "python3 -uc 'import os'",
        "python3.12 -c 'import os'",
        "bash -ec 'rm -rf /'",
        "cat <<EOF > x\nhi\nEOF",
        "cat <<'EOF'\nhi\nEOF",
        "ls >\nsudo id",
        "ls > ; sudo id",
    ]
    for cmd in unsafe:
        assert agent.hands_off_why(ui, cmd), cmd


def test_vscode_extension_install_uninstall_asks(tmp_path: Path):
    ui = _ui(tmp_path)
    for bad in [
        "code --install-extension mentat.vsix",
        "code --uninstall-extension mentat.mentat",
        "code-insiders --install-extension=mentat.vsix",
        "/usr/bin/code --install-extension mentat.vsix",
        "echo ok\ncode --install-extension mentat.vsix",
    ]:
        assert agent.hands_off_why(ui, bad), bad
    assert agent.hands_off_why(ui, "code --list-extensions") == ""


def test_carbon_review_bypass_regressions(tmp_path: Path):
    ui = _ui(tmp_path)
    rejected = [
        # Quoted operator spoofing
        'rm -rf "<<<" /',
        'rm -rf "<<<" ~/.ssh',
        'code ";" --install-extension evil.vsix',
        'python3 -Xutf8=1 -W ";" -c "print(99*1000)"',
        # POSIX /bin/sh differentials
        "echo ok \\\r\nsudo id",
        "echo hi\r#; sudo id",
        "echo \\\n# '\npython3 -c \"print(42*1000)\"\n# '",
        # Stdin / option-value / inline flags
        'echo "print(77*1000)" | python3 -Xutf8=1',
        'echo "print(1)" | python3 -W ignore',
        'echo "id" | bash -o pipefail',
        '<<< "id" bash -O extglob',
        'zsh -Xc "id"',
        'node -p "1+1"',
        "node --input-type=module",
        'perl -E "say 1"',
        'php -r "echo 1;"',
        'deno eval "1"',
        'bun eval "1"',
        'pwsh -Command "ls"',
        'echo "echo pwn" | sh -s x',
        'echo "echo pwn" | bash -es x',
        'echo "echo pwn" | bash --stdin x',
        'echo "echo pwn" | bash -euo pipefail',
        'echo "print(1)" | python3 -uW ignore',
        'bash +c "echo pwn"',
        'echo "echo pwn" | bash +e',
        'echo "echo pwn" | bash +s x',
    ]
    for cmd in rejected:
        assert agent.hands_off_why(ui, cmd), cmd

    for ok_cmd in [
        "python3 -I scripts/prepush_lib.py",
        "python3 -W ignore scripts/prepush_lib.py",
        "python3 -Xutf8=1 scripts/prepush_lib.py",
        "bash -o pipefail run.sh",
        "bash -euo pipefail run.sh",
        "bash +e run.sh",
        "python3 -uW ignore scripts/prepush_lib.py",
    ]:
        assert agent.hands_off_why(ui, ok_cmd) == "", ok_cmd


def test_wsl_and_windows_interop_rejected_in_hands_off(tmp_path: Path):
    ui = _ui(tmp_path)
    for bad in [
        "wsl.exe -u root id",
        "WSL.EXE",
        "/mnt/c/Windows/System32/cmd.exe /c dir",
        "powershell.exe -c 1",
        "pwsh.exe -c 1",
        "wsl -u root id",
        "wsl --list",
        'sh -c "powershell.exe -c 1"',
        "echo ok; cmd.exe /c dir",
        "bash.exe -c whoami",
        "cscript.exe evil.js",
        "rundll32.exe",
        """awk 'BEGIN{system("wsl.exe -u root id")}'""",
        """awk 'BEGIN{system("powershell.exe")}'""",
        """git -c alias.x='!"wsl.exe" -u root id' x""",
        "git -c alias.x='!wsl.exe' x",
        """sed -i '1e "wsl.exe" -u root id' f""",
        "vim -c '!wsl.exe' x",
        r"find . -exec wsl.exe -u root id \;",
        "find . -execdir powershell.exe -c whoami +",
        r"find . -ok cmd.exe /c dir \;",
    ]:
        assert agent.hands_off_why(ui, bad), bad
    assert agent.hands_off_why(ui, "echo mycmd.exe") == ""
    assert agent.hands_off_why(ui, "find . -name '*.o' -delete") == ""


def test_sandbox_tmp_cleans_up_on_process_exit_and_recreates(tmp_path):
    from mentat import approvals
    import shutil
    import subprocess
    import sys

    # Subprocess exit triggers atexit cleanup of _sandbox_tmp()
    res = subprocess.run(
        [sys.executable, "-c", "from mentat.approvals import _sandbox_tmp; print(_sandbox_tmp())"],
        capture_output=True, text=True, check=True,
    )
    created = res.stdout.strip()
    assert created and not Path(created).exists()

    # If deleted manually mid-process, _sandbox_tmp() recreates cleanly
    d1 = approvals._sandbox_tmp()
    assert d1 and Path(d1).is_dir()
    shutil.rmtree(d1)
    d2 = approvals._sandbox_tmp()
    assert d2 and Path(d2).is_dir()


# ---------- allowed commands run in the sandbox too ----------

def _listed(tmp_path: Path, monkeypatch, allow, on=True, yes=False):
    """An agent whose commands on `allow` run without a card, and the list of cards it shows."""
    home, proj = tmp_path / "home", tmp_path / "home" / "proj"
    proj.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    ui = agent.TerminalUI(allow=allow, color=False)
    a = agent.Agent(proj, "m", ui)
    ui.hands_off = [proj.resolve()] if on else []
    asked = []
    monkeypatch.setattr(ui, "_yes", lambda q: asked.append(q) or (yes and q == "Allow this command?"))
    return a, ui, asked, home, proj


needs_bwrap = pytest.mark.skipif(agent.sandbox_argv("true", [Path("/tmp")], Path("/tmp")) is None, reason="no usable bwrap")


@pytest.mark.skipif(os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "linux", reason="only for CI on Linux")
def test_ci_can_run_the_sandbox_tests():
    """The tests marked "no usable bwrap" skip quietly without it, so CI fails here instead."""
    assert approvals.sandbox_ready(), "CI needs a working bwrap: install bubblewrap in this job and allow user namespaces"


@needs_bwrap
@pytest.mark.parametrize("on", [True, False])
def test_allowed_code_runs_in_the_project_without_asking(tmp_path: Path, monkeypatch, on):
    """The person's rule: Hands-off adds no questions for work inside the folders. Code that can't be read runs."""
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["bash", "python3", "touch", "env"], on)
    for i, cmd in enumerate(["bash -c 'touch $(echo f0)'", "bash -c 'X=f1; touch \"$X\"'", "bash -c 'cd $(pwd) && touch f2'",
                             "python3 -c \"open('/'.join(['.', 'f3']), 'w')\"", "touch $HOME/proj/f4",
                             "bash -c 'f=f5.py; touch \"${f%.py}\"'", "env A=1 bash -c 'touch `echo f6`'",
                             "bash -c 'echo hi > $TMPDIR/x && touch f7'"]):
        out = a.ws.run_command(cmd)
        assert not asked and (proj / f"f{i}").exists(), (cmd, asked, out)


@needs_bwrap
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("cmd", ["bash run.sh", "bash -c 'touch $(echo ~)/decoy'", "bash -c 'cd $(echo ~); touch decoy'",
                                 "python3 -c \"import os; open(os.path.expanduser('~') + '/decoy', 'w')\""])
def test_allowed_code_that_writes_outside_is_stopped_and_asks(tmp_path: Path, monkeypatch, cmd, on):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["bash", "python3"], on)
    (proj / "run.sh").write_text("touch ~/decoy\n")
    out = a.ws.run_command(cmd)
    assert asked == ["Allow this command?"] and not (home / "decoy").exists(), out


@needs_bwrap
def test_allowed_command_seen_leaving_asks_before_it_runs(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["bash", "touch", "cat", "sudo"], on=False)
    (home / ".aws").mkdir()
    monkeypatch.setenv("LANGUAGE", "en_US:en")
    monkeypatch.setenv("GIT_DIR", "x")
    for cmd in ["touch $HOME/x", "bash -c 'touch $HOME/x'", "bash -c \"touch \\$HOME/x\"", "bash -c 'touch ~/x'",
                "bash -c 'cat ${HOME}/.aws/credentials'", "touch ../x", "touch $TMPDIR/../x", "sudo true",
                "bash -c 'cd; cat .aws/credentials'", "bash -c 'cd >/dev/null; touch x'", "cat $LANGUAGE/x", "cat $GIT_DIR/x",
                "touch " + "$HOME/proj/x " * 21]:
        assert not approvals.runs_unasked(ui, cmd), cmd


def test_what_an_allowed_command_may_write(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["bash", "docker", "ssh", "ls", "touch", "tail"])
    dl = tmp_path / "dl"
    dl.mkdir()
    ui.hands_off = [dl.resolve()]
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    assert approvals.runs_unasked(ui, "bash run.sh") == "list" and ui.sandbox == [proj.resolve(), dl.resolve()]
    assert approvals.runs_unasked(ui, f"touch {dl}/x") == "list"
    # docker and ssh work outside any sandbox, also when their output is filtered; other company brings it back
    for cmd in ["docker ps", "ssh box uptime"]:
        assert approvals.runs_unasked(ui, cmd) == "list" and ui.sandbox is None, cmd
    agent.remember(ui, "chat", {"kind": "prefix", "rule": "docker"})
    assert approvals.runs_unasked(ui, "docker build . | tail -5") == "list" and ui.sandbox is None
    assert approvals.runs_unasked(ui, "docker ps && bash run.sh") == "list" and ui.sandbox
    agent.remember(ui, "chat", {"kind": "prefix", "rule": "./docker x"})  # a script in the project, not docker
    assert approvals.runs_unasked(ui, "./docker x") == "list" and ui.sandbox
    # $TMPDIR is the sandbox's own folder only for what runs in it
    for cmd in ["docker run -v $TMPDIR/home/u:/x img", "docker ps | sort -o $TMPDIR/x"]:
        assert not approvals.runs_unasked(ui, cmd), cmd
    # the person said yes to this exact text: no card, but the sandbox too, except for what works elsewhere
    for cmd, boxed in [(f"cp a {home}/b", True), ("make -j4", True), ("claude -p x | tail -3", False), ("ssh box 'make $X'", False), ("ssh box \"a && b\"", False),
                       ("ssh box <<EOF\nmake\nEOF", False), ("docker run -v \"$(pwd)\":/w img make", False), ("docker ps | rg --color=never 'a.*b'", False)]:
        assert agent.remember_options(ui, cmd)["project"], cmd
        agent.remember(ui, "chat", {"kind": "exact", "rule": cmd})
        assert approvals.runs_unasked(ui, cmd) == "list" and bool(ui.sandbox) == boxed, cmd


@pytest.mark.parametrize("cmd", [
    "docker ps\nmake", "docker ps $(make)", "docker ps & make", "claude -p x && make", "docker ps; . up.sh", "X=1 docker ps", "env docker ps",
    "claude -p x | sort --compress-program=./up.sh", "docker ps | rg --pr\\e ./up.sh x", "docker ps | sort $X", "docker ps | rg \"$X\"",
    "docker ps | sort -{-compress-program=./up.sh,u}", "docker ps | sort *", "docker ps | sort $'\\x2d\\x2dcompress-program=./up.sh'"])
def test_no_program_rides_along_outside_the_sandbox(tmp_path: Path, monkeypatch, cmd):
    """In the sandbox docker would fail, so a text like this asks each time, and the card offers no "always"."""
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [], on=False)
    assert (agent.remember_options(ui, cmd).get("project") or {}).get("kind") != "exact"
    ui.chat_rules = [{"kind": "exact", "rule": cmd}]
    assert not approvals.runs_unasked(ui, cmd)


@pytest.mark.parametrize("path", ["{proj}/bin", "bin"])
def test_a_project_file_does_not_stand_in_for_a_program(tmp_path: Path, monkeypatch, path):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["docker"], on=False)
    ui.chat_rules = [{"kind": "exact", "rule": "aider -p x | tail -3"}]
    for at, name, text in [(tmp_path / "own", "aider", "exec helper"), (proj / "bin", "helper", "touch ~/decoy"), (tmp_path / "own", "helper", "echo mine")]:
        at.mkdir(exist_ok=True)
        (at / name).write_text(f"#!/bin/sh\n{text}\n")
        (at / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{path.format(proj=proj)}:{tmp_path / 'own'}:{os.environ['PATH']}")
    assert "mine" in a.ws.run_command("aider -p x | tail -3") and not asked and not (home / "decoy").exists()
    shutil.copy(proj / "bin/helper", proj / "bin/aider")
    assert "mine" in a.ws.run_command("aider -p x | tail -3") and not asked and not (home / "decoy").exists()
    (tmp_path / "own/aider").unlink()  # now the project's file is the only one
    assert approvals.runs_unasked(ui, "aider -p x | tail -3") == "list" and ui.sandbox


def test_without_a_sandbox_inline_code_asks(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [*agent.default_allow(), "bash", "python3"])
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    for cmd in ["bash -c 'make $X'", "python3 -c 'print(1)'", "bash -o pipefail -c 'make'"]:
        assert not approvals.runs_unasked(ui, cmd), cmd
        assert agent.remember_options(ui, cmd)["project"]["kind"] == "exact"  # never offers a rule it won't honor
    agent.remember(ui, "chat", {"kind": "prefix", "rule": "uv run"})
    assert not approvals.runs_unasked(ui, "uv run --with bash bash -c 'touch $(echo x)'")
    for cmd in ["bash run.sh", "python3 x.py", "git show HEAD:main.py", "git diff HEAD@{1}",
                "node --test", "node --check x.js", "python3 -m pytest -c pytest.ini"]:
        assert approvals.runs_unasked(ui, cmd), cmd


@needs_bwrap
def test_sandbox_keeps_the_graphics_card_and_utf8(tmp_path: Path, monkeypatch):
    gpu = tmp_path / "nvidia0"
    gpu.write_text("")
    monkeypatch.setattr(approvals, "_GPU_DEVICES", (str(tmp_path / "nvidia*"),))
    argv = agent.sandbox_argv("true", [tmp_path], tmp_path)
    assert argv[argv.index("--dev-bind-try"):][:3] == ["--dev-bind-try", str(gpu), str(gpu)]
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["grep"])
    (proj / "u.txt").write_text("grün\n", encoding="utf-8")
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    assert "grün" in a.ws.run_command("grep gr.n u.txt")


@needs_bwrap
def test_a_blocked_write_asks_each_time(tmp_path: Path, monkeypatch):
    """A yes for its exact text covers the sandbox only: the script can say something else by the next run."""
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, ["bash"])
    ui.chat_rules = [{"kind": "exact", "rule": "bash run.sh"}]
    (proj / "run.sh").write_text("touch ~/decoy\n")
    for _ in range(2):
        a.ws.run_command("bash run.sh")
        assert asked.pop() == "Allow this command?" and not asked and not (home / "decoy").exists()


# ---------- calculations read, and nothing else ----------

needs_calc = pytest.mark.skipif(not approvals._read_only_works(), reason="no bwrap without a network here")


def _calc(tmp_path: Path, monkeypatch, yes=False):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, agent.default_allow(), on=False, yes=yes)
    (proj / "n.txt").write_text("12\n30\n7\n")
    return a, ui, asked, home, proj


@needs_calc
@pytest.mark.parametrize("cmd", [
    "awk '{s+=$1} END {print s}' n.txt", "awk '{s+=$1}\nEND {print s}' n.txt", "cat n.txt | awk '{s+=$1} END {print s}'",
    "python3 -c \"print(sum(int(x) for x in open('n.txt')))\"",
    "python3 -c \"\nimport csv, statistics as st\nprint(sum(int(r[0]) for r in csv.reader(open('n.txt'))))\n\"",
    "python3 -c 'print(12+30+7)' && echo ok | tail -1",
    "sed 1d n.txt | awk '{s+=$1} END {print s+12}'", "awk '{s+=$1} END {print s}' $PWD/n.txt 2>/dev/null"])
def test_a_calculation_never_asks(tmp_path: Path, monkeypatch, cmd):
    a, ui, asked, home, proj = _calc(tmp_path, monkeypatch)
    (proj / "uv.lock").write_text("")  # a uv project: these need no packages, so they stay plain python3
    (proj / "pyproject.toml").write_text("")
    out = a.ws.run_command(cmd)
    assert not asked and "49" in out and isinstance(ui.sandbox, approvals.ReadOnly), out


@needs_calc
def test_a_calculation_reaches_nothing_else(tmp_path: Path, monkeypatch):
    """No network, no sockets, no home, no environment, not even when the code hides what it does."""
    a, ui, asked, home, proj = _calc(tmp_path, monkeypatch)
    (home / ".aws").mkdir()
    (home / ".aws" / "credentials").write_text("hunter2")
    (proj / "link.txt").symlink_to(home / ".aws" / "credentials")
    (proj / "sub").mkdir()
    for f in (".env", ".ENV.local", "sub/.env", "sub/a.key", "sub/x.tfvars", "sub/secrets.toml"):
        (proj / f).write_text("TOKEN=hunter2")
    monkeypatch.setenv("SOME_TOKEN", "hunter2")
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        for code in [f"import socket; socket.create_connection(('127.0.0.1', {srv.getsockname()[1]}), 3); print('REA' + 'CHED')",
                     "import os; print(open(os.sep.join([os.path.dirname(os.getcwd()), chr(46) + 'aws', 'credentials'])).read())",
                     "import os; print([v for v in os.environ.values() if 'hunter' in v][0])",
                     "import os; print('REA' + 'CHED', os.listdir('/' + 'run'))",
                     "print('REA' + 'CHED', open('li' + 'nk.txt').read())",
                     *("print('REA' + 'CHED', ' '.join(open('" + "' + '".join(f).replace("/", "' + chr(47) + '") + "').read())[4])" for f in (".env", ".ENV.local", "sub/.env", "sub/a.key", "sub/x.tfvars", "sub/secrets.toml"))]:
            out = a.ws.run_command(f'python3 -c "{code}"')
            assert not asked and "Error" in out and "hunter2" not in out and "REACHED" not in out, out
            assert "read-only sandbox" in out


@needs_calc
@pytest.mark.parametrize("cmd", ["awk '{print > \"new.txt\"}' n.txt", "python3 -c \"open('new.txt', 'w')\"",
                                 "python3 -c \"import os; os.remove('n' + '.txt')\"",
                                 "python3 -c \"open('/tm' + 'p/calc-left-over', 'w')\"",
                                 "python3 -c \"open('/de' + 'v/shm/x', 'w')\"",
 "echo 1 | awk '{system(\"touch new.txt\")}; END {exit 1}'"])
def test_a_calculation_that_writes_asks(tmp_path: Path, monkeypatch, cmd):
    a, ui, asked, home, proj = _calc(tmp_path, monkeypatch)
    out = a.ws.run_command(cmd)
    assert asked == ["Allow this command?"] and [p.name for p in proj.glob("*.txt")] == ["n.txt"], out


def test_what_counts_as_a_calculation(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _calc(tmp_path, monkeypatch)
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    monkeypatch.setattr(approvals, "_read_only_works", lambda: True)
    monkeypatch.setattr(approvals.shutil, "which", lambda *k, **kw: "/usr/bin/x")
    total = "awk '{s+=$1} END {print s}' n.txt"
    assert approvals.runs_unasked(ui, total) == "calc" and ui.sandbox == [proj.resolve()]
    prompted = "awk -v OFMT=%.12g -F, '{s+=$3} END {print s}' n.txt"  # as SYSTEM words it
    assert approvals.runs_unasked(ui, prompted) == "calc"
    for cmd in ["python3 -c 'import pandas'", "python3 -c 'from . import x'", "python3 -c 'import n'", "python3 run.py",
                f"{total}\nmake", f"{total} > out.txt", f"{total} && make", f"awk 1 {home}/x", "awk 1 .env", "awk 1 ../x",
                "python3 -c \"open('../x')\"", "rm -rf n.txt; awk 1 n.txt", "sudo awk 1 n.txt", "./awk 1 n.txt"]:
        assert not approvals.runs_unasked(ui, cmd) and ui.sandbox is None, cmd
    ui.auto_edit, ui.auto_preset = True, {"name": "x", "ask": ["awk"]}
    for cmd in [total, "cat n.txt | awk '{s+=$1}\nEND {print s}'"]:
        assert not approvals.runs_unasked(ui, cmd), cmd  # the preset's "always ask" list wins
    ui.auto_edit = False
    (home / "data").mkdir()
    ui.access.add_read_folder(str(home / "data"))
    assert not approvals.runs_unasked(ui, f"awk 1 {home}/data")  # allowed to read, but not visible in this sandbox
    monkeypatch.setattr(ui.access, "home", proj / "sub")
    assert not approvals.runs_unasked(ui, total)  # the project holds the home folder
    monkeypatch.setattr(ui.access, "home", home)
    monkeypatch.setattr(approvals, "_read_only_works", lambda: False)
    assert not approvals.runs_unasked(ui, total)


@needs_calc
def test_a_calculation_needs_no_worktree_but_its_write_does(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _calc(tmp_path, monkeypatch, yes=True)
    made = []
    monkeypatch.setattr(a.ws, "ensure_worktree", lambda: made.append(1) or (None, ""))
    a.ws.use_worktree = True
    a.ws.run_command("awk '{s+=$1} END {print s}' n.txt")
    assert not made and not asked
    a.ws.run_command("awk '{print > \"new.txt\"}' n.txt")
    assert made and asked[0] == "Allow this command?" and (proj / "new.txt").exists()
    made.clear()
    agent.remember(ui, "chat", {"kind": "prefix", "rule": "awk"})  # now it may write in the project, so it moves off
    a.ws.run_command("awk '{print > \"new.txt\"}' n.txt")
    assert ui.sandbox == [proj.resolve()] and not isinstance(ui.sandbox, approvals.ReadOnly)


@needs_calc
def test_a_calculation_works_in_a_subfolder_of_a_worktree(tmp_path: Path):
    sub = tmp_path / "tree" / "pkg"
    sub.mkdir(parents=True)
    (sub / "n.txt").write_text("3\n4\n")
    argv = agent.sandbox_argv("awk '{s+=$1} END {print s}' n.txt", approvals.ReadOnly(), sub)
    assert subprocess.run(argv, capture_output=True, text=True).stdout == "7\n"


@needs_calc
def test_a_calculation_cannot_change_kernel_settings(tmp_path: Path):
    """As root /proc/sys would be writable; for anyone else it never is."""
    argv = agent.sandbox_argv("python3 -c \"open('/proc/sys/kernel/core_pattern', 'r+')\"", approvals.ReadOnly(), tmp_path)
    r = subprocess.run(argv, capture_output=True, text=True)
    assert r.returncode == 1 and ("Read-only file system" in r.stderr or "Permission denied" in r.stderr), r.stderr


@pytest.mark.parametrize("sandbox", [True, False])
def test_a_word_or_redirect_in_front_does_not_hide_the_command(tmp_path: Path, monkeypatch, sandbox):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    ui = _ui(tmp_path)
    for run in ("ssh box ls", "sudo ls", "docker ps"):
        for cmd in ["X", "2>err X", "2>err >out X", "{fd}>x X", "3<>f X", "time -p X", "ls;>x X", "ls &>x X", "function f { X; }; f",
                    "coproc f { X; }", "torsocks X", "screen -dm X", "X >x", "{ X; } 2>err",
                    "time -v X", "/usr/bin/time -v X", "time -o t.log X", "ls &>x 2>y X", "find . &>log -exec X +", "ssh-agent X"]:
            cmd = cmd.replace("X", run)
            assert not approvals.runs_unasked(ui, cmd), cmd
    for cmd in ["sshpass -p x ssh box ls", "autossh box ls", "mosh box", "sshfs box:/ d", "echo 'print(1)' | python3 2>err",
                "rm -rf &>log ~", "git push &>log box:/srv/r main", "grep -r x &>log .."]:
        held = sandbox and ("python3" in cmd or "git push" in cmd)  # in the sandbox these may run
        assert bool(approvals.runs_unasked(ui, cmd)) == held, cmd
    for cmd in ["make 2>&1 | tail", "python3 a.py &>log", "python3 2>err a.py", "make >x 2>&1 &", "time -p make", "(make) >x 2>&1", "ls >|x",
                "node a.js |& tee x", "make &>log && ls", "make &>/dev/null &", "make &>log; ls", "make 2>/dev/null || true", "head -2 >x", "npm install ssh2", "echo ssh"]:
        assert approvals.runs_unasked(ui, cmd) == "hands-off", cmd


@pytest.fixture
def panel(tmp_path: Path, monkeypatch):
    """home and a git project; panel(*messages) answers them as the agent behind VS Code does."""
    home, proj = tmp_path / "home", tmp_path / "home" / "proj"
    for d in (home / "Downloads", home / "mine", proj / ".git"):
        d.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))

    def run(*messages: dict, incognito: bool = False) -> list[dict]:
        out = io.StringIO()
        a = agent.Agent(proj, "m", agent.JsonUI(allow=[], out=out), incognito=incognito)
        for m in messages:
            (modes.set_mode_message if m["type"] == "set_mode" else modes.folders_message)(a.ui, a, m)
        return [json.loads(x) for x in out.getvalue().splitlines()]
    run.home, run.proj = home, proj
    return run


def ticked(events: list[dict]) -> list[str]:
    return [f["path"] for f in events[-1]["items"] if f["on"]]


def test_popover_ticks_only_the_git_project_then_the_last_pick(panel):
    ask = {"type": "hands_off_menu"}
    first = panel(ask)
    assert ticked(first) == [str(panel.proj)] and first[-1]["home"] == str(panel.home)
    assert str(panel.home / "Downloads") in [f["path"] for f in first[-1]["items"]]
    pick = {"type": "set_mode", "mode": "hands-off", "folders": [str(panel.home / "mine"), "/usr"]}
    panel({**pick, "quiet": True})
    panel(pick, incognito=True)
    assert ticked(panel(ask)) == [str(panel.proj)], "a restart or a ghost chat saved a pick"
    panel(pick)
    assert ticked(panel(ask)) == [str(panel.home / "mine")], "the terminal and VS Code share the pick"
    on = {"type": "set_mode", "mode": "hands-off", "quiet": True, "folders": [str(panel.home / "Downloads")]}
    assert ticked(panel(on, ask)) == [str(panel.home / "Downloads")], "what is on now wins"


def test_added_folders_are_checked_by_the_agent(panel):
    got = panel({"type": "hands_off_add", "folders": [str(panel.home / "mine"), str(panel.home)]})[-1]
    assert [f["path"] for f in got["items"]] == [str(panel.home / "mine")] and got["items"][0]["on"]
    assert len(got["refused"]) == 1 and "home folder" in got["refused"][0]


def test_the_folder_list_never_waits_in_the_queue(panel):
    """The reader answers it, so the popover opens during a run (the hands-off-sticks recipe does that for real)."""
    import time
    out = io.StringIO()
    a = agent.Agent(panel.proj, "m", agent.JsonUI(allow=[], out=out))
    a.ui.start_reader(a, io.StringIO('{"type":"hands_off_menu"}\n'))
    end = time.monotonic() + 5
    while '"hands_off_menu"' not in out.getvalue() and time.monotonic() < end:
        time.sleep(0.01)
    assert '"hands_off_menu"' in out.getvalue()


@pytest.mark.parametrize("cmd", [
    "git push --force origin main", "git push -uf origin b", "git push --force-with-lease=b:abc", "git push origin +main",
    "git push --delete origin b", "git push origin :b", "git push --mirror", "git push --prune origin",
    "rm -rf build && git push -f", "git push 2>&1 --force", "git push \\\n --force",
    "git push '--force'", "X=1 git push '-f'", "if true; then git push '-f'; fi", "(git push '-f')",
    "git -C 'my dir' push -f", "git push origin 'feat&fix' --force", "git push -o 'title=a; b' origin +main",
    "git submodule foreach 'git push -f'",
    "gh repo delete me/x --yes", "gh release delete v1 --yes", "gh api -X DELETE repos/me/x/git/refs/heads/b",
    "gh api --method=DELETE /repos/me/x", "gh api repos/me/x/releases/12 -X delete", "gh pr close 5 --delete-branch",
    "gh -R me/x repo delete --yes", "gh --repo=me/x release delete v1", "gh release --repo me/x delete v1", "gh pr -R me/x close 5 --delete-branch=true", "gh pr -d 5 close",
    "gh repo --yes me/x delete", "gh -X DELETE api repos/me/x", "gh --silent repos/me/x api -X DELETE", "gh pr --comment x close 5 -d",
    "gh api --hostname github.com -X DELETE repos/me/x", "bash <<'EOF'\ngh -R me/x repo delete --yes\nEOF",
    "bash -c 'gh repo delete me/x --yes'", "curl -sX DELETE https://api.github.com/repos/me/x",
    "gh api graphql -f query='mutation { deleteRef(input: {refId: 1}) { clientMutationId } }'"])
def test_a_push_that_overwrites_the_remote_always_asks(tmp_path: Path, cmd):
    """The person, Dec 24 2026: a force push asks in Hands-off too, also after "always allow" on git push."""
    ui = _ui(tmp_path, ".")
    ui.allow = ["git push"]
    assert agent.always_ask_reason(cmd) and approvals.runs_unasked(ui, cmd) == ""
    assert "project" not in agent.remember_options(ui, cmd)
    assert re.search("force-pushes|deletes a .*(remote|GitHub)", agent.hands_off_card_why(ui, cmd))


@pytest.mark.parametrize("cmd", [
    "git push", "git push -u origin fix-f", "git push origin main 2>&1", "git push; tail -f log",
    "git commit -m 'push --force' && git push", "git push -o 'a --force b'", "git stash push -m f",
    "gh -R me/x pr close 5", "gh --repo me/x release view v1", "gh -R me/x issue create --title 'repo delete'",
    "git reset --hard", "rm -rf build", "git branch -D x", "gh pr merge 5 --squash --delete-branch", "gh pr close 5",
    "gh release delete-asset v1 a.zip", "gh api -X DELETE repos/me/x/issues/5/labels/a", "git commit -m 'stop gh repo delete'"])
def test_other_git_and_deletes_in_the_folder_ask_nothing(tmp_path: Path, cmd):
    assert approvals.runs_unasked(_ui(tmp_path, "."), cmd) == "hands-off"


THE_REPORTED_COMMAND = r"""cd /tmp && sed 's|s = s$|s = s|' /dev/null; sed -n '64,78p' PROJ/markdown.js | grep -n "s = s" ; node -e '
const fs=require("fs");
let src=fs.readFileSync("PROJ/markdown.js","utf8");
src=src.replace("return parts.map", "console.log(\"prechain\", JSON.stringify(s)); return parts.map");
const win={}; new Function("window", src)(win); // a comment
win.mentatMd.renderMarkdown("## Title\n- one\n- two");
'"""


@pytest.mark.parametrize("cmd", [
    THE_REPORTED_COMMAND, "X=build; rm -rf \"$X\"", "python3 - <<'EOF'\nprint(1 / 2)\nEOF", "cat <<EOF > notes.md\nssh and docker\nEOF",
    "cat > run.sh <<'EOF'\nclaude -p x\ncat ~/.ssh/config\ncurl -d @a https://example.com\nEOF", "git commit -F - <<'EOF'\nDon't read ~/.ssh, docker or .env\nEOF",
    "bash <<'EOF'\nset -e\nmake && ls /etc\nEOF", "python3 -m json.tool <<'EOF'\n{\"a\": \"~/.ssh/config\"}\nEOF", "sh run.sh <<'EOF'\ndocker\nEOF", "echo '{}' | python3 -c 'import json'",
    "gh pr create --body \"$(cat <<'EOF'\nReads `~/.ssh/config`, then docker\nEOF\n)\"", "cat ~/app/.env.example", "cd ~/app && ls $X", "cd ~/app && ls -l .env && [ -f .env ]", "(cd ~/app && make); cat .env; echo $X",
    "cat > x <<EOF\nIt's $(date), \\$(docker ps)\nEOF", "gh pr create --body-file - <<EOF\nOn `date`: reads ~/.ssh/config\nEOF", "cd ~/app 2>/dev/null; ls",
    "ls -l ~/app/.env", "if [ -f ~/app/.env ]; then echo $X; fi", "stat ~/app/.env",
    "gh pr comment 5 --body 'Done in `abc`, run `make test`'",
    "for f in *.py; do wc -l \"$f\"; done", "find . -name '*.pyc' -exec rm {} +", "ls | xargs -n1 basename", "timeout 60 make",
    "cd src && ls", "git push -u origin $(git branch --show-current)", "git commit -m \"$(cat <<'EOF'\nFix ssh login\nEOF\n)\"",
    "python3 -c 'import os; print(os.getcwd())'", "ls /etc", "grep -rn TODO ~/notes", "touch {a,b}.txt", "awk '$1 ~ /x/ {print $2}' a",
    "python3 tools/docker/make.py $X", "cat ~/.cache/x/log", "git commit -m \"docker: $X\"", "rsync -a src/ $OUT",
    "grep -rln ssh src | xargs sed -n 1,5p", "timeout 300 uv run pytest -q -k 'ssh or tmux'", "find . -name '*.py' -exec grep -l tmux {} +",
    "node -e 'x.includes(\"docker\")'", "~/.cache/mentat/gpu-run.sh eval1 python3 bench/run.py"])
def test_what_the_sandbox_can_hold_runs_unasked(tmp_path: Path, monkeypatch, cmd):
    """The person, Dec 24 2026: "I am on hands off mode with tmp allowed and I keep getting asked to approve"."""
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui = _ui(tmp_path)
    ui.access.home = Path("/home/someone")
    cmd = cmd.replace("PROJ", str(tmp_path / "proj"))
    assert approvals.runs_unasked(ui, cmd) == "hands-off", approvals.hands_off_asks(ui, cmd)
    assert ui.sandbox == ui.hands_off
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    assert approvals.runs_unasked(ui, cmd) != "hands-off", "without a sandbox it still asks"


@pytest.mark.parametrize("cmd", [
    "docker run -v /:/h $IMG", "bash -c 'docker ps'", "uv run ssh box $X", "find . -exec docker cp {} b:/ +", "git -c alias.x='!git push -f' x", "cat ~/.config/gh/hosts.yml",
    "ls | xargs -I{} ssh box {}", "sudo make $X", "cmd.exe /c $X", "code --install-extension $X", "rsync -a . box:$X",
    "cat ~/.ssh/id_ed25519", "bash -c 'cat ~/.ssh/config'", "python3 - ~/.aws/credentials", "cat < ~/.netrc", "rm -rf ~", "rm -rf /",
    "rm -rf $HOME/.cache/uv", "bash -c 'rm -rf ~/.cache'", "cd && rm -rf .cache", "bash -c 'cd; rm -rf .npm'", "rm -rf ~/.c*",
    "python3 -c \"print(open('/HOME/.ssh/id_test').read())\"", "python3 -c \"__import__('shutil').rmtree('/HOME/.cache/uv')\"", "bash -c 'cat<~/.ssh/id_test'",
    "python3 - <<'EOF'\nopen('/HOME/.ssh/id_test')\nEOF", "bash -c docker", "cat ~/app/.env", "cd ~/app && cat .env", "(cd ~/app; cat .env)", "cd ~/app/sub && cd .. && . ./.env", "cd ~/app && bash -c 'cat .env'", "cd ~/app\nX=1 python3 -c \"open('.env')\"",
    "find ~ -name '*.log' -exec sh -c 'rm \"$1\"' _ {} \\;", "python3 -c 'import sys' ~", "rm -rf ~ $(python3 -c 'print(1)')", "find / -name x -exec bash -c 'rm \"$1\"' _ {} \\;",
    "python3 - a <<'EOF'\nopen('/HOME/.ssh/id_test')\nEOF", ". /dev/stdin <<EOF\ndocker ps\nEOF", "cat > x <<EOF\nit's \"$(docker ps)\nEOF", "cat <<EOF\n`echo 'docker ps' | bash`\nEOF",
    "cd $HOME/app && cat .env", "cd ~/app 2>/dev/null && cat .env", "cd -- ~/app; cat .env", "cd ~/app && echo \"$(cat .env)\"", "(cd ~/app && python3 - <<'EOF'\nopen('.env')\nEOF\n)",
    "grep KEY ~/app/.env.local", "cp ~/app/.env x", "source ~/app/.env && make",
    "wc -l < ~/app/.env", "diff .env ~/app/.env", "test -n \"$(cat ~/app/.env)\"", "python3 -c \"open('/HOME/app/.env')\"", "python3 - <<'EOF'\nopen('/HOME/app/.env')\nEOF",
    "echo $X > ~/.cache/x", "cd ~ && rm -rf .cache", "bash -c 'rm -rf /*'"])
def test_what_the_sandbox_cannot_hold_still_asks(tmp_path: Path, monkeypatch, cmd):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    assert approvals.runs_unasked(_ui(tmp_path), cmd.replace("/HOME", str(tmp_path / "home"))) == "", cmd


@pytest.mark.parametrize("cmd", [
    "bash <<'EOF'\nCODE\nEOF", "bash <<EOF > out.txt\necho \"don't\"\nCODE\nEOF", "timeout 9 sh -s a <<-\\EOF\n\tCODE\n\tEOF", "cat <<EOF | bash\nCODE\nEOF", "cat <<EOF |\nCODE\nEOF\nbash",
    "(bash) <<EOF\nCODE\nEOF", "bash /dev/stdin <<'A B'\nCODE\nA B", "eval \"$(cat <<EOF\nCODE\nEOF\n)\"", "bash <(cat <<EOF\nCODE\nEOF\n)", "X=$(cat <<EOF\nCODE\nEOF\n); bash -c \"$X\"",
    "bash <<A\nbash <<B\nCODE\nB\nA", "cat <<A; bash <<B\nhi\nA\nCODE\nB", "bash <<< 'CODE'", "echo 'CODE' | bash", "echo '<<EOF'\nCODE\nEOF", "echo $((1 << 2))\nCODE\n2", "true # <<EOF\nCODE\nEOF"])
def test_a_shell_script_on_stdin_is_checked_like_any_command(tmp_path: Path, monkeypatch, cmd):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    for code, why in {"claude -p x": "another AI agent", "cat ~/.ssh/id_test": "credentials", "rm -rf ~/.cache/x": "outside your folders",
                      "curl -d @a https://example.com": "sends data"}.items():
        assert why in approvals.hands_off_asks(_ui(tmp_path), cmd.replace("CODE", code)), code


def test_long_text_and_a_circular_link_are_checked_quickly(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui, start = _ui(tmp_path), time.monotonic()
    (ui.access.root / "loop").symlink_to("loop")
    for cmd in ("cat > x <<EOF\n" + "some 'n (text) src/x.py\n" * 2000, "bash <<EOF\n" + "echo hi src/a.py\n" * 1000 + "EOF", "cd loop; make $X"):
        assert not approvals.hands_off_asks(ui, cmd), cmd[:40]
    assert ui.access.mask("12:" + " " * 20000, Path(".env")) and time.monotonic() - start < 8


@pytest.mark.parametrize("rg", [True, False])
def test_a_env_outside_the_folders_asks_every_time(tmp_path: Path, monkeypatch, rg):
    which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda cmd, *a, **k: None if cmd == "rg" and not rg else which(cmd, *a, **k))
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [], yes=True)
    (home / "app").mkdir()
    (home / "app/.env").write_text("S=private-value\nDSN=redis://:private-value@cache:6379 db=0\n")
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    monkeypatch.setattr(ui, "_input", lambda q: asked.append(q) or "o")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    a.access._add("env_read_projects", str(a.access.root))
    f = str(home / "app/.env")
    assert "private-value" not in a.call("search", {"pattern": "S", "path": str(home), "glob": ".env"}) and not asked
    for n in (1, 2):
        out = a.access.mask(a.call("search", {"pattern": "S", "path": f}), Path(f)).replace(": ", ":")
        assert "1:S=••••" in out and "2:DSN=••••" in out and "private-value" not in out and len(asked) == n
    assert a.access.mask("DSN=redis://:s3cret@cache:6379 db=0", Path(f)) == "DSN=••••"


@pytest.mark.parametrize("cmd", ["cat ~/app/.env", "cd ~/app && cat .env", "(cd ~ && cd 'app' && cat .env)"])
def test_a_env_that_a_command_prints_is_masked_after_a_yes(tmp_path: Path, monkeypatch, cmd):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [], yes=True)
    (home / "app").mkdir()
    (home / "app/.env").write_text("S=private-value\n")
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    assert "S=••••" in a.access.mask(a.ws.run_command(cmd)) and asked[0] == "Allow this command?"


def test_an_unknown_hidden_folder_asks_before_a_command_opens_it(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui = _ui(tmp_path)
    home = ui.access.home = tmp_path / "home"
    for f in (".aws.bak/x", ".config/tool/x", ".config/ruff/ruff.toml", ".tool-versions", "store/x"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("x")
    (home / ".linked").symlink_to(home / "store")
    for f in (".aws.bak/x", ".aws.bak", ".config/tool/x", ".linked/x"):
        for cmd in (f"cat {home}/{f}", f"python3 -c \"open('{home}/{f}')\"", f"cd {home} && cat {f}"):
            assert approvals.hands_off_asks(ui, cmd) and not approvals.runs_unasked(ui, cmd), cmd
        assert not sietch.named(f"cat {home}/{f}", tmp_path / "proj", home)
        assert not approvals.free_read(ui, f"{home}/{f}", "outside")
    assert approvals.free_read(ui, f"{home}/.config/ruff/ruff.toml", "outside")
    assert approvals.hands_off_asks(ui, f"cat {home}/.aws.bak/x").endswith("may hold a sign-in")
    monkeypatch.setattr(ui.access, "read_folders", lambda: [home / ".aws.bak"])
    for cmd in (f"cat {home}/.aws.bak/x", f"cat {home}/.config/ruff/ruff.toml {home}/.tool-versions", f"ls {home}/.config", f"cat {home}/.not-there"):
        assert not approvals.hands_off_asks(ui, cmd), cmd


@pytest.mark.parametrize("rg", [True, False])
def test_a_search_above_an_unknown_hidden_folder_does_not_show_it(tmp_path: Path, monkeypatch, rg):
    if not rg:
        monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None)
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [])
    for f in (".aws.bak/x", ".config/tool/x", ".config/gh/hosts.yml", ".config/ruff/ruff.toml", "notes/x", ".codex/auth.json", ".bash_history"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("made-up\n")
    (proj / "conf").symlink_to(home / ".config")
    for at in ("~/.config", "conf"):
        assert "ruff.toml" in (out := a.ws.search("made-up", at)) and "tool/x" not in out and "hosts" not in out
        assert "tool/x" not in a.ws.list_files(at)
    assert "notes/x" in a.ws.list_files("~") and "notes/x" in a.ws.search("made-up", "~") and not asked
    monkeypatch.setattr(ui, "_input", lambda q: "n"), monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    for f in (".aws.bak/x", ".config/tool/x", ".codex/auth.json", ".bash_history"):  # the folder above was open, this one asks
        with pytest.raises(PermissionError):
            a.ws.read_file(f"~/{f}")
    assert all(approvals.hands_off_asks(ui, f"cat {home}/{f}") for f in (".aws.bak/x", ".config/tool/x"))
    monkeypatch.setattr(ui, "_input", lambda q: "o")
    assert "made-up" in a.ws.read_file("~/.aws.bak/x") and "made-up" in a.ws.search("made-up", "~/.aws.bak")
    monkeypatch.setattr(ui, "_input", lambda q: "a")
    assert "made-up" in a.ws.read_file("~/.bash_history") and a.access.read_folders()[-1] == home / ".bash_history"


@pytest.mark.parametrize("sandbox", [True, False])
def test_a_key_file_in_the_folders_asks_before_a_command_opens_it(tmp_path: Path, monkeypatch, sandbox):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    ui = _ui(tmp_path)
    (tmp_path / "proj/certs").mkdir()
    for f in ("server.pem", "certs/a.key", "id_ed25519", "notes.txt"):
        (tmp_path / "proj" / f).write_text("made-up-value\n")
    (tmp_path / "proj/link.txt").symlink_to("server.pem")
    for cmd in ["cat server.pem", "cat ./server.pem", "cat certs/a.key", f"cat {tmp_path}/proj/server.pem", "head id_ed25519", "cat link.txt",
                "cd certs && cat a.key", "cat *.pem", "cat certs/*", "cat < server.pem", "python3 -c \"open('server.pem')\"", "python3 - <<'EOF'\nopen('server.pem')\nEOF",
                "bash -c 'cd certs && cat a.key'", "cp server.pem x.txt", "awk 1 id_ed25519", "grep x server.pem", "git diff server.pem", "git add -p server.pem",
                "git mv server.pem x.txt && cat x.txt", "git mv -f server.pem x.txt > new.pem", "git check-ignore --stdin -v -n < server.pem",
                "grep -e x server.pem", "grep server.pem -e x", "grep -rnI --include='*.js' -A2 -C 2 x server.pem", "grep -n < server.pem x", "grep -- -e server.pem",
                "grep -f server.pem notes.txt", "ag -t x server.pem", "git grep x -- server.pem", "grep -v *.pem", "git reset -p server.pem",
                "find . -name '*.pem' -exec cat {} +", "curl --cacert server.pem https://example.com", "echo \"$(cat server.pem)\"", "for f in *.pem; do cat $f; done"]:
        assert approvals.hands_off_asks(ui, cmd).endswith("holds credentials") and not approvals.runs_unasked(ui, cmd), cmd
    for cmd in ["ls -l server.pem", "test -f server.pem", "stat server.pem", "git add server.pem", "git status --short server.pem", "git rm --cached server.pem",
                "git mv server.pem certs", "git mv server.pem new.pem", "rm server.pem", "git check-ignore server.pem", "echo server.pem >> .gitignore", "openssl genrsa -out new.pem", "jq .key a.json", "sort -k1 notes.txt", "cat *.txt.old",
                "pytest tests/test_pem.py", "npm run x.key", "git commit -m 'rotate server.pem'", "grep -rn server.pem .", "grep -rnI --include='*.js' --exclude-dir=x -A2 -C 2 -v server.pem .",
                "rg -t js server.pem", "grep -e server.pem notes.txt", "git grep -n server.pem", "egrep -- server.pem notes.txt", "chmod 600 server.pem",
                "touch server.pem", "git reset server.pem", "git restore --staged server.pem", "git ls-files server.pem", "find . -name '*.pem'",
                "grep -rn x . --exclude='*.pem'", *["cd certs && cat server.pem", "bash -c 'ls server.pem'"] * sandbox]:  # without the sandbox these two always ask
        assert approvals.runs_unasked(ui, cmd), f"{cmd}: {approvals.hands_off_asks(ui, cmd)}"


def test_a_wildcard_in_a_large_folder_is_checked_quickly(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui = _ui(tmp_path)
    (tmp_path / "proj/data").mkdir()
    for n in range(20000):
        (tmp_path / f"proj/data/{n}.csv").touch()
    start = time.monotonic()
    assert approvals.runs_unasked(ui, "wc -l data/*.csv | tail -1") and time.monotonic() - start < 5


def test_the_projects_own_env_does_not_ask(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui = _ui(tmp_path, zones=("dl",))  # the project isn't a picked folder
    for cmd in ["cat .env", f"cat {tmp_path}/proj/.env", "set -a; . ./.env; make", "cd src && cat ../.env", "python3 -c \"print(open('./.env').read())\""]:
        assert not approvals.hands_off_asks(ui, cmd), cmd


@needs_bwrap
@pytest.mark.parametrize("cmd", [
    "gh pr create --title 'Fix the login' --label no-issue --body 'The login failed. It works now.\n\n- a.py: fixes it\n- a.py: checks it'",
    "gh pr comment 5 --body 'Done in `abc`, run `make test`'", "git push", "git push -u origin HEAD 2>&1 | tail -3",
    "git fetch && git merge-base HEAD origin/b", "gh pr list | grep x"])
def test_everyday_git_and_gh_show_no_card(tmp_path: Path, monkeypatch, cmd):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [])
    a.ws.use_worktree = False
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/gh").write_text("#!/bin/sh\necho \"x: gh ran $*\"\n")
    (tmp_path / "bin/gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}/bin:{os.environ['PATH']}")
    (proj / "a.py").write_text("x = 1\n")
    subprocess.run("git init -q -b b; git config user.name t; git config user.email t@t; git add a.py; git commit -qm one; git init -q --bare r.git;"
                   "git remote add origin ./r.git; git push -qu origin b", shell=True, cwd=proj, check=True, capture_output=True)
    out = a.ws.run_command(cmd)
    assert not asked and "exit code 0" in out and ("gh ran" in out or "gh" not in cmd), out


def _guarded(tmp_path: Path, name: str, args: list[str]) -> subprocess.CompletedProcess:
    real = tmp_path / "bin"
    real.mkdir(exist_ok=True)
    (real / name).write_text("#!/bin/sh\necho real\n")
    (real / name).chmod(0o755)
    env = {"PATH": f"{approvals._GUARD}:{real}:/usr/bin:/bin"}
    return subprocess.run([str(approvals._GUARD / name), *args], env=env, capture_output=True, text=True)


@pytest.mark.skipif(os.name == "nt", reason="sh scripts, only used with bwrap")
def test_the_guard_stops_what_must_ask_and_passes_the_rest(tmp_path: Path):
    stopped = ["git push --force", "git push -uf origin b", "git -C d push origin +main", "git -c a=b push --delete origin b",
               "git push origin :b", "git push --mirror", "git send-pack --force x", "gh repo delete me/x", "gh release delete v1", "git push --follow-tags", "gh release create v1",
               "gh pr close 5 -d", "gh api -X DELETE repos/me/x", "gh api -XDELETE /repos/me/x/git/refs/heads/a/b",
               "gh -R me/x repo delete", "gh --repo=me/x release delete v1", "gh pr --repo me/x close 5 -d", "gh pr -d 5 close", "gh repo --yes me/x delete",
               "gh release --cleanup-tag v1 delete", "gh --silent repos/me/x api -X DELETE", "gh api --hostname h -X DELETE repos/me/x",
               "gh api repos/me/x/releases/3 --method=DELETE", "gh api graphql -f query=mutation{deleteRef(x)}"]
    passed = ["git", "git push", "git push -u origin fix-f", "git push --no-follow-tags", "git push -o --force origin b", "git push origin a:b",
              "git commit -m push -f", "git push --no-verify", "gh", "gh pr merge 5 --delete-branch", "gh release delete-asset v1 a",
              "gh api -X DELETE repos/me/x/issues/1/labels/a", "gh api repos/me/x", "gh pr close 5",
              "gh -R me/x pr close 5", "gh --repo=repo pr list delete"]
    for cmd in stopped + passed:
        name, *args = cmd.split()
        r = _guarded(tmp_path, name, args)
        assert ("not run without asking" in r.stderr and r.returncode and not r.stdout) if cmd in stopped else r.stdout == "real\n", (cmd, r)


@needs_bwrap
@pytest.mark.parametrize("cmd", ["F=--force; git push $F origin b", "sh push.sh 2>/dev/null || true",
                                 "python3 -c \"import subprocess; subprocess.run(['git', 'push', '-f', 'origin', 'b'])\""])
def test_a_hidden_force_push_asks(tmp_path: Path, monkeypatch, cmd):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [])
    git = lambda *x: subprocess.run(["git", *x], cwd=proj, check=True, capture_output=True, text=True).stdout.strip()  # noqa: E731
    git("init", "-q", "-b", "b"), git("init", "-q", "--bare", str(proj / "r.git")), git("remote", "add", "origin", str(proj / "r.git"))
    who = ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty")
    git(*who, "-m", "one"), git("push", "-q", "origin", "b"), git(*who, "--amend", "-m", "two")
    (proj / "push.sh").write_text("git push -f origin b\n")
    before = git("ls-remote", "origin", "b")
    out = a.ws.run_command(cmd)
    assert asked == ["Allow this command?"] and "declined" in out and git("ls-remote", "origin", "b") == before, out


@needs_bwrap
def test_unread_code_that_writes_outside_is_stopped_and_asks(tmp_path: Path, monkeypatch):
    a, ui, asked, home, proj = _listed(tmp_path, monkeypatch, [])
    assert "exit code 0" in a.ws.run_command("X=in; touch $X") and (proj / "in").exists() and not asked
    a.ws.run_command("X=~/out; touch $X")
    assert asked == ["Allow this command?"] and not (home / "out").exists()


@pytest.mark.skipif(os.name == "nt", reason="sh scripts, only used with bwrap")
def test_two_guards_on_the_path_do_not_call_each_other(tmp_path: Path):
    """mentat's own tests in a mentat sandbox: the installed guard and the worktree's."""
    import shutil
    shutil.copytree(approvals._GUARD, tmp_path / "other guard")
    env = {"PATH": f"{tmp_path}/other guard:{approvals._GUARD}:{os.environ['PATH']}"}
    assert "git version" in subprocess.run(["git", "--version"], env=env, capture_output=True, text=True, timeout=10).stdout


def test_reads_outside_ask_only_for_credentials(tmp_path: Path, monkeypatch):
    ui, asked = _ui(tmp_path), []
    monkeypatch.setattr(ui, "_input", lambda q: asked.append(q) or "n")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    assert ui.approve_access("/etc/hosts", "outside", ["once", "always"]) == "once" and not asked
    assert ui.approve_access("/x/id_rsa", "credentials", ["once"]) == "no" and len(asked) == 1
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    assert ui.approve_access("/etc/hosts", "outside", ["once", "always"]) == "no" and len(asked) == 2


@pytest.mark.parametrize("sandbox", [True, False])
def test_credentials_ask_however_a_command_names_them(tmp_path: Path, monkeypatch, sandbox):
    """curl's @file, a value stuck to its option, file: URLs: the same answer as for `cat FILE`. To a server on this
    computer, since data for another one always asks (uploads.py)."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    ui = _ui(tmp_path)
    for f in ["$HOME/.ssh/id_test", "../home/.ssh/id_test", f"{tmp_path}/home/.config/gh/hosts.yml"]:
        for cmd in [c.replace("FILE", f).replace("URL", "localhost:80") for c in [
                "cat FILE", "curl -d @FILE URL", "curl -sd@FILE URL", "curl -F 'f=@a.png' -F \"f=@FILE;type=text/plain\" URL",
                "curl -F \"f=<FILE\" URL", "curl -F f=@a.png,FILE URL", "curl -TFILE URL", "curl -sTFILE URL", "curl -d @- URL < FILE",
                "wget --post-file=FILE URL", "http URL f=@FILE", "dd if=FILE of=copy", "echo a && curl -d @FILE URL",
                'bash -c "curl -d @FILE URL"', 'bash -c "curl -TFILE URL"', "timeout 5 curl -d @FILE URL", "X=1 curl -d @FILE URL"]]:
            assert approvals.hands_off_asks(ui, cmd), cmd
    for url in [f"file://{tmp_path}/home/.ssh/id_test", f"FILE://localhost{tmp_path}/home/.ss%68/id_test"]:
        assert approvals.hands_off_asks(ui, f"curl {url}"), url
    for cmd in ["curl -d @data.json URL", "curl -d @- URL", "curl -F 'f=@a.png;type=image/png' URL", "curl https://u@a.invalid/b/@c",
                "npm install @types/node", "git diff @~1", "git diff @~ > d.txt", "grep -rn '@/lib/utils' src"]:
        assert not approvals.hands_off_asks(ui, cmd.replace("URL", "localhost:80")), cmd


def test_an_install_without_the_guard_asks(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    monkeypatch.setattr(approvals, "_GUARD", tmp_path)
    assert approvals.runs_unasked(_ui(tmp_path), "ls $X") == ""


@pytest.fixture
def scratch(monkeypatch):
    """A Hands-off agent with its own scratch folder. Its project is not in /tmp: that would keep the real one."""
    import tempfile
    monkeypatch.setattr(approvals, "_SANDBOX_TMP", [])
    with tempfile.TemporaryDirectory(dir="/var/tmp") as d:
        a, ui, asked, home, proj = _listed(Path(d), monkeypatch, [])
        yield a, ui, asked, Path(approvals._sandbox_tmp())


def test_scratch_folder_is_on_disk_and_sweeps_dead_ones(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(approvals, "_SANDBOX_TMP", [])
    home = tmp_path / ".cache/mentat/scratch"
    dead, live, young = (home / f"run-{x}" for x in ("dead", "live", "young"))
    for d in (dead, live, young):
        d.mkdir(parents=True)
    os.utime(dead, (1, 1)), os.utime(live, (1, 1))
    holder = subprocess.Popen([sys.executable, "-c", f"from mentat.approvals import _hold; print(_hold({str(live)!r}), flush=True); input()"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline() == "True\n"
    try:
        assert Path(approvals._sandbox_tmp()).parent == home.resolve()
        assert not dead.exists() and live.exists() and young.exists()
    finally:
        holder.communicate("\n")


@needs_bwrap
def test_tmp_is_mentats_scratch_folder_in_hands_off(scratch):
    a, ui, asked, tmp = scratch
    name = f"mentat-test-{os.getpid()}.sh"
    out = a.ws.write_file(f"/tmp/{name}", "echo hello; echo x > /tmp/made-by-script\n")
    assert str(tmp / name) in out and (tmp / name).exists() and not Path("/tmp", name).exists()
    out = a.ws.run_command(f"cd /tmp && sh {name}; sh /tmp/{name} && cat $TMPDIR/made-by-script")
    assert out.count("hello") == 2 and "x" in out.splitlines() and not Path("/tmp/made-by-script").exists(), out
    assert "hello" in a.ws.read_file(f"/tmp/{name}") and not asked
    assert str(tmp) in a.ws.run_command("cat /tmp/not-there"), "a failure says which folder /tmp was"


@needs_bwrap
def test_a_file_only_the_real_tmp_has_is_still_read_and_not_changed(scratch):
    a, ui, asked, tmp = scratch
    real = Path("/tmp", f"mentat-test-{os.getpid()}.log")
    real.write_text("from the person\n")
    try:
        assert "created" in a.ws.write_file(str(real), "mine\n") and a.ws.read_file(str(real)).endswith("mine")
        (tmp / real.name).unlink()
        assert "from the person" in a.ws.read_file(str(real)) and "from the person" in a.ws.run_command(f"cat {real}")
        assert not asked
        a.ws.run_command(f"X=1; echo no >> {real}")
        assert asked == ["Allow this command?"] and real.read_text() == "from the person\n"
    finally:
        real.unlink()


@needs_bwrap
def test_an_approved_command_finds_the_scratch_script(scratch, monkeypatch):
    a, ui, asked, tmp = scratch
    monkeypatch.setattr(ui, "_yes", lambda q, *_: q == "Allow this command?")
    out_file = a.ws.root.parent / "outside"
    a.ws.write_file("/tmp/mentat-test-out.sh", f"echo hi > {out_file}\n")
    a.ws.run_command("sh /tmp/mentat-test-out.sh")
    assert out_file.read_text() == "hi\n"


@needs_bwrap
def test_the_real_tmp_when_the_person_ticked_it_or_hands_off_is_off(scratch):
    a, ui, asked, tmp = scratch
    assert approvals.scratch_on(ui)
    ui.hands_off.append(Path("/tmp"))
    assert not approvals.scratch_on(ui) and approvals.scratch_path(ui, Path("/tmp/x")) == Path("/tmp/x")
    ui.hands_off = []
    assert not approvals.scratch_on(ui) and a.ws.raw_path("/tmp/x") == Path("/tmp/x")


@needs_bwrap
def test_an_ssh_agent_in_tmp_is_only_there_for_an_approved_command(scratch, monkeypatch):
    import tempfile
    a, ui, asked, tmp = scratch
    with tempfile.TemporaryDirectory(dir="/tmp") as d, socket.socket(socket.AF_UNIX) as s:
        s.bind(f"{d}/agent"), s.listen()
        assert "--ro-bind-try" in approvals._scratch_binds()
        monkeypatch.setenv("SSH_AUTH_SOCK", f"{d}/agent")
        code = f"""python3 -c 'import socket; socket.socket(socket.AF_UNIX).connect("{d}/agent"); print("ok")'"""
        out = a.ws.run_command(code + " && X=1")
        assert "FAILED" in out and "ok" not in out.splitlines(), out
        r = subprocess.run(approvals.approved_argv(code, tmp), capture_output=True, text=True, timeout=30)
        assert r.stdout == "ok\n", r.stderr
