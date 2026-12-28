"""Remembered command approvals: the card only offers what will be honored, and it is honored."""
import time
from pathlib import Path

import pytest

from mentat import access as access_mod
from mentat import agent, approvals, workspace

SSH_HEREDOC = ("ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 user@192.0.2.10 "
               "\"cat <<'EOF' > /home/user/stack/authelia/users_database.yml\nusers:\n  x: 1\nEOF\"")


def _ui(tmp_path: Path) -> agent.TerminalUI:
    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)
    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")
    (tmp_path / "proj").mkdir(exist_ok=True)
    return ui


def test_multiline_ssh_offers_exact_rule_and_it_matches_next_time(tmp_path: Path):
    ui = _ui(tmp_path)
    opts = agent.remember_options(ui, SSH_HEREDOC)
    assert opts["project"] == {"kind": "exact", "rule": SSH_HEREDOC}  # a bare "ssh" prefix would never match this
    assert not agent.remembered(ui, SSH_HEREDOC)
    agent.remember(ui, "project", opts["project"])
    assert agent.remembered(ui, SSH_HEREDOC)
    fresh = _ui(tmp_path)  # new agent process (Stop/restart): still remembered
    assert agent.remembered(fresh, SSH_HEREDOC)


def test_simple_command_saves_prefix(tmp_path: Path):
    ui = _ui(tmp_path)
    opts = agent.remember_options(ui, "ssh box uptime")
    assert opts["project"] == {"kind": "prefix", "rule": "ssh"}
    agent.remember(ui, "chat", opts["project"])
    assert agent.remembered(ui, "ssh box 'df -h'")
    assert not agent.remembered(ui, "ssh box uptime; reboot")
    assert agent.command_prefix("npm test -- --watch") == "npm test"
    assert agent.command_prefix("uv run pytest -q") == "uv run pytest"


def test_chat_rules_clear_with_new_chat(tmp_path: Path):
    ui = _ui(tmp_path)
    a = agent.Agent(tmp_path / "proj", "m", ui)
    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")
    agent.remember(ui, "chat", {"kind": "prefix", "rule": "make build"})
    assert agent.remembered(ui, "make build")
    a.reset()
    assert not agent.remembered(ui, "make build")


def test_destructive_and_secret_commands_never_remembered(tmp_path: Path):
    ui = _ui(tmp_path)
    for cmd in ["rm -rf build", "find . -name '*.o' -delete", "git push --force origin main", "git branch -D old",
                "git reset --hard HEAD~1", "sudo systemctl restart x", "git worktree add ../wt main",
                "git commit --no-verify -m x", "git rebase -i HEAD~3", "git commit --amend --no-edit",
                "git stash drop", "git stash clear", "cat ~/.ssh/id_ed25519", "cat .env"]:
        opts = agent.remember_options(ui, cmd)
        assert "project" not in opts and opts["why"].startswith("Asks every time"), cmd
        agent.remember(ui, "chat", {"kind": "exact", "rule": cmd})
        assert not agent.remembered(ui, cmd), cmd
    assert agent.always_ask_reason("git push origin main") == ""
    assert agent.always_ask_reason("git worktree list") == ""
    assert agent.always_ask_reason("git stash list") == ""


def test_revoke_project_rule(tmp_path: Path):
    ui = _ui(tmp_path)
    agent.remember(ui, "project", {"kind": "prefix", "rule": "docker compose ps"})
    assert agent.remembered(ui, "docker compose ps")
    assert ui.access.remove_command_rule("prefix", "docker compose ps")
    assert not agent.remembered(ui, "docker compose ps")


def test_allow_add_extends_defaults(tmp_path: Path):
    from mentat import cli
    args = cli.build_parser().parse_args(["agent", "--dir", str(tmp_path), "--allow-add", "ssh,make test"])
    allow = agent.split_allow(args.allow)
    for extra in agent.split_allow(args.allow_add):
        allow.append(extra)
    assert "git status" in allow and "ssh" in allow


def test_ssh_batch_mode_and_clear_results(tmp_path: Path):
    assert agent.ssh_batch_mode("ssh host ls") == "ssh -o BatchMode=yes host ls"
    assert agent.ssh_batch_mode("ssh -o BatchMode=no host") == "ssh -o BatchMode=no host"
    assert agent.ssh_batch_mode("sshfs a b") == "sshfs a b"
    ui = agent.TerminalUI(allow=["false", "true"], color=False)
    ws = agent.Workspace(tmp_path, ui)
    assert ws.run_command("false").startswith("FAILED (exit code 1)")
    assert ws.run_command("true").startswith("exit code 0")
    e = agent.action_entry("run_command", {"command": "ssh x"}, "FAILED (exit code 255)\nPermission denied")
    assert e["status"] == "failed"
    assert agent.action_entry("run_command", {"command": "x"}, "NOT RUN: the person declined")["status"] == "declined"


def test_never_ssh_to_itself(tmp_path: Path, monkeypatch):
    me = agent.Identity("boxy", "me", {"boxy", "boxy.lan", "localhost", "myalias"}, {"127.0.0.1", "10.0.0.7"})
    monkeypatch.setattr(workspace, "_IDENTITY", me)
    ui = agent.TerminalUI(allow=[], color=False)
    ws = agent.Workspace(tmp_path, ui)
    for cmd in ["ssh boxy uptime", "ssh -o ConnectTimeout=5 -p 22 me@10.0.0.7 'ss -tlnp'", "ssh myalias", "ssh localhost ls"]:
        out = ws.run_command(cmd)
        assert out.startswith("NOT RUN") and "this machine (boxy)" in out, cmd
    assert agent.ssh_target("ssh -i key -l bob other.host df -h") == ("other.host", "df -h")
    assert not me.is_self("otherbox")
    assert "hostname boxy" in me.describe() and "10.0.0.7" in me.describe()


def test_local_identity_detects_this_machine():
    import socket
    me = agent.local_identity(refresh=True)
    assert me.is_self(socket.gethostname()) and me.is_self("127.0.0.1") and me.user


def test_split_chain():
    assert agent.split_chain('ps aux | grep -E "a|b" | grep -v grep') == ["ps aux", 'grep -E "a|b"', "grep -v grep"]
    assert agent.split_chain("git status && git log --oneline -5") == ["git status", "git log --oneline -5"]
    assert agent.split_chain("make 2>&1 | tail -n 20") == ["make", "tail -n 20"]
    assert agent.split_chain("pgrep x >/dev/null || echo none") == ["pgrep x", "echo none"]
    assert agent.split_chain("head -12 f.txt") == ["head -12 f.txt"]
    for cmd in ["echo hi > out.txt", "cat $(ls)", "ls `pwd`", 'echo "$(id)"', "sleep 9 &", "a &&", "x\ny", "wc < f"]:
        assert agent.split_chain(cmd) is None, cmd


def test_pipe_remembers_prefixes_not_the_exact_text(tmp_path: Path):
    ui = _ui(tmp_path)
    opts = agent.remember_options(ui, 'ps aux | grep -E "eval|tasks"')
    assert opts["project"] == {"kind": "prefix", "rule": "ps", "parts": ["ps"]}  # grep is already allowlisted
    agent.remember(ui, "project", opts["project"])
    fresh = _ui(tmp_path)
    assert ui.access.command_rules() == [{"kind": "prefix", "rule": "ps"}]
    assert agent.remembered(fresh, "ps aux | grep bench | grep -v grep")
    assert agent.remembered(fresh, "ps -ef")
    assert not agent.remembered(fresh, "ps aux | xargs kill")  # xargs isn't covered
    assert not agent.remembered(fresh, "ps aux > procs.txt")  # writes a file


def test_chain_of_two_unlisted_commands(tmp_path: Path):
    ui = _ui(tmp_path)
    opts = agent.remember_options(ui, "git fetch origin && git checkout -b topic origin/main")
    assert opts["project"]["parts"] == ["git fetch", "git checkout"]
    agent.remember(ui, "chat", opts["project"])
    assert agent.remembered(ui, "git fetch origin main && git checkout -b other origin/main")
    assert not agent.remembered(ui, "git fetch && git push origin main")


def test_chain_of_allowlisted_parts_needs_no_rule(tmp_path: Path):
    ui = _ui(tmp_path)
    assert agent.remembered(ui, "git status && git log --oneline -5")
    assert not agent.remembered(ui, "git status && git push")
    assert not agent.remembered(ui, "ls && cat ~/.ssh/id_ed25519")
    assert not agent.remembered(ui, "git log && git branch -D old")


def test_chain_with_a_file_write_stays_exact(tmp_path: Path):
    ui = _ui(tmp_path)
    cmd = "git log -p x | grep y > out.txt"
    assert agent.remember_options(ui, cmd)["project"] == {"kind": "exact", "rule": cmd}


def test_vscode_extension_commands_always_ask(tmp_path: Path):
    ui = _ui(tmp_path)
    for cmd in [
        "code --install-extension foo.vsix",
        "code --uninstall-extension mentat.mentat",
        "code-insiders --install-extension=foo.vsix",
        'code ";" --install-extension evil.vsix',
        "code \\\n --install-extension foo.vsix",
    ]:
        assert agent.always_ask_reason(cmd), cmd
        opts = agent.remember_options(ui, cmd)
        assert "why" in opts and "project" not in opts, cmd
    assert agent.always_ask_reason("code --list-extensions") == ""


def test_wsl_and_windows_interop_always_ask(tmp_path: Path):
    ui = _ui(tmp_path)
    for cmd in [
        "wsl.exe",
        "wsl.exe -u root id",
        "wsl -u root id",
        "wsl -d Ubuntu -u root -- whoami",
        "wsl -du root id",
        "wsl --user=root id",
        "wsl --user root id",
        "powershell.exe -c whoami",
        "pwsh.exe -c whoami",
        "cmd.exe /c whoami",
        "WSL.EXE",
        "PowerShell.EXE",
        "CMD.EXE",
        "/mnt/c/Windows/System32/cmd.exe /c dir",
        '"/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"',
        "FOO=1 wsl.exe",
        "echo ok; powershell.exe -c 1",
        "echo ok \\\nwsl -u root id",
        "echo ok \\\r\nwsl -u root id",
        "wsl --user  root id",
        'wsl --user="root" id',
        'wsl --user "root" id',
        "wsl --user 'root' id",
        "wsl -uroot id",
        "wsl --system",
        "bash.exe -c whoami",
        "wslg.exe -u root id",
        "powershell.\\\nexe -c whoami",
        "cmd.\\\nexe /c whoami",
        "wsl -\\\nu root id",
        "wsl --\\\nuser root id",
        'wsl "-u" root id',
        "wsl '-u' root id",
        r"wsl \-u root id",
        r"\wsl.exe -u root id",
        "w's'l.exe",
        "echo \\\\\nw's'l.exe",
        "</dev/null w's'l.exe",
        '</dev/null wsl "-u" root id',
        "exec w's'l.exe",
        'command wsl "-u" root id',
        'env wsl "-u" root id',
        'wsl "--USER=root" id',
        'wsl "--SYSTEM"',
    ]:
        assert agent.always_ask_reason(cmd), cmd
        opts = agent.remember_options(ui, cmd)
        assert "project" not in opts and "chat" not in opts, cmd
        assert opts["why"].startswith("Asks every time"), cmd
        agent.remember(ui, "chat", {"kind": "exact", "rule": cmd})
        assert not agent.remembered(ui, cmd), cmd
    for safe_cmd in ["wsl --list", "wsl --status", "echo mycmd.exe", "env -u FOO wsl --list"]:
        assert agent.always_ask_reason(safe_cmd) == "", safe_cmd


def test_always_ask_redos_and_auto_allowed(tmp_path: Path):
    from mentat import approvals
    t0 = time.monotonic()
    assert approvals.always_ask_reason('wsl "' + "\\" * 45) == ""
    assert approvals.always_ask_reason('code "' + "\\" * 45) == ""
    assert time.monotonic() - t0 < 0.1

    ui = _ui(tmp_path)
    ui.allow = [*ui.allow, "wsl", "wsl.exe", "sudo"]
    for cmd in ["wsl -u root id", "wsl.exe -u root id", "sudo rm -rf build"]:
        assert not approvals._auto_allowed(ui, cmd), cmd


def test_a_cd_to_where_commands_start_is_dropped(tmp_path: Path):
    ui = _ui(tmp_path)
    root = (tmp_path / "proj").resolve()
    (root / "sub").mkdir()
    (tmp_path / "other").mkdir()
    (tmp_path / "link").symlink_to(root)
    (root / "a.txt").write_text("one\n")
    asked = []
    ui._yes = lambda q: asked.append(q) or False
    ws = agent.Workspace(root, ui)
    for cd in (f"cd {root} && ", f"cd '{root}' && ", f'cd "{root}/";', f"cd {tmp_path}/link &&\n", "cd . && ", "cd ./ && "):
        assert workspace.drop_cd_here(cd + "cat a.txt | head -1", root) == "cat a.txt | head -1", cd
        assert "one" in ws.run_command(cd + "cat a.txt") and not asked, cd
    for cmd in ("cd sub && ls", f"cd {root}/sub && ls", f"cd {tmp_path}/other && ls", "cd .. && ls", "cd && ls", "cd ~ && ls", "cd - && ls",
                f"cd {root}/../proj && ls", f"cd {root}x && ls", f"cd {root} /tmp && ls", f"cd {root} & ls", f"cd {root} || ls",
                f"cd {root}", f"cd {root} && ", f"cd\n{root} && ls", f"cd {root}\nls", f"cd $X{root} && ls", f"cd {root}{{,}} && ls"):
        assert workspace.drop_cd_here(cmd, root) == cmd, cmd
    assert "NOT RUN" in ws.run_command(f"cd {root} && touch new") and asked  # what follows is judged as before
    assert "NOT RUN" in ws.run_command(f"cd {root} && cat ../other/x") and len(asked) == 2
    for cmd in ("cd ./sub && ls", f"cd {root};; ls", f"cd '{root}\0' && ls"):
        assert workspace.drop_cd_here(cmd, root) == cmd, cmd


def test_checks_see_the_command_behind_a_cd(tmp_path: Path, monkeypatch):
    ui = _ui(tmp_path)
    ui.allow += ["ssh"]
    ws = agent.Workspace(ui.access.root, ui)
    (ws.root / "README.md").write_text("read me\n")
    monkeypatch.setattr(workspace.ssh_mod, "parse_ssh_config", lambda *a: [workspace.ssh_mod.HostEntry(alias="prodbox")])
    for cd in ("", f"cd {ws.root} && "):
        assert "Use remote_exec" in ws.run_command(cd + "ssh prodbox uptime")
        assert "is a file, not a command" in ws.run_command(cd + "README.md")
    monkeypatch.setenv("OLDPWD", str(tmp_path))
    assert "OLDPWD" not in workspace.command_env()


def test_hands_off_runs_a_command_behind_a_cd_to_the_project(tmp_path: Path):
    ui = _ui(tmp_path)
    asked = []
    ui._yes = lambda q: asked.append(q) or False
    ui.hands_off = [ui.access.root]
    ws = agent.Workspace(ui.access.root, ui)
    assert "NOT RUN" not in ws.run_command(f"cd {ws.root} && touch x") and not asked and (ws.root / "x").exists()
    assert "NOT RUN" in ws.run_command(f"cd {ws.root} && cd .. && touch y") and asked


def test_host_rules_apply_to_every_ssh_in_a_command(tmp_path: Path, monkeypatch):
    ui = _ui(tmp_path)
    ui.allow += ["ssh", "cat", "echo"]
    ui._yes = lambda q: False
    ws = agent.Workspace(ui.access.root, ui)
    monkeypatch.setattr(workspace.ssh_mod, "parse_ssh_config", lambda *a: [workspace.ssh_mod.HostEntry(alias="prodbox")])
    for cmd in ["ssh prodbox uptime", "ls && ssh prodbox uptime", "ls; ssh me@prodbox uptime | head -3", "ssh other ls || ssh prodbox ls",
                "ls\nssh prodbox ls", "echo $(ssh prodbox ls)", "X=1 ssh prodbox ls", "for i in 1 2; do ssh prodbox ls; done",
                "cat <<EOF | ssh prodbox tee x\nhi\nEOF", "cat <<EOF\nhi\nEOF\nssh prodbox ls",
                "cat s.sh | ssh prodbox", "cat s.sh | (ssh prodbox)", "ssh prodbox < s.sh", "ls && ssh prodbox <<EOF\nls\nEOF",
                "cat a\\ #b; ssh prodbox ls", 'ls && ssh prodbox "df -h $(pwd)"', "wc -c <<< hi\nssh prodbox ls"]:
        assert "Use remote_exec" in ws.run_command(cmd), cmd
    for cmd in ["echo 'x; ssh prodbox ls'", "grep 'ssh prodbox ls' a.txt", "cat > d.md <<'EOF'\nssh prodbox ls\nEOF", "ls # ssh prodbox ls",
                "cat $(date) ssh prodbox ls", "ssh -N -L 8080:localhost:80 prodbox & sleep 0"]:
        assert "remote_exec" not in ws.run_command(cmd), cmd
    assert 'command="uptime")' in (out := ws.run_command("ssh prodbox uptime && ls")) and "other steps" in out
    assert "other steps" not in ws.run_command("ssh prodbox uptime")


def test_each_command_copes_with_odd_text():
    n = 20000
    for text in ("(" * n, "$(" * n, "`" * n, "$(a" * n + ")" * n, "X=1 " * n, "'", '"', "\\", "<<a " * n, "cat <<<" + "a" * n, ")" * n,
                 "cat <<a\n" * 2000, "time " * n, "2>" * n):
        t = time.monotonic()
        workspace.each_command(text)
        assert time.monotonic() - t < 3, text[:20]


@pytest.mark.parametrize("command, rule, also, asks", [
    ("gh pr view 5", "gh pr view", ["gh pr view 6 --json title"], ["gh pr merge 5", "gh pr close 5", "gh repo delete x/y"]),
    ("az group list --output table", "az group list --output table", [], ["az group delete --name x", "az vm list"]),
    ("snow object list table", "snow object list table", [], ["snow object drop table x", "snow sql -q 'drop table x'"]),
    ("aws --profile dev s3 ls s3://b", "aws --profile dev s3 ls", ["aws --profile dev s3 ls s3://c"],
     ["aws --profile dev s3 rm s3://b", "aws --profile prod s3 rb s3://b", "aws --profile dev --debug s3 rm s3://b"]),
    ("aws s3 ls", "aws s3 ls", ["aws s3 ls s3://b"], ["aws s3 rm s3://b/x", "aws s3 --debug rm s3://b/x"]),
    ("npm run build", "npm run build", ["npm run build -- --watch"], ["npm run deploy"]),
    ("npx wrangler whoami", "npx wrangler whoami", [], ["npx wrangler r2 bucket delete b", "npx rimraf src"]),
    ("uv run gh pr view 5", "uv run gh pr view", [], ["uv run gh pr merge 5", "uv run gh api -X DELETE x"]),
    ("uv run --group dev python x.py", "uv run --group dev python", ["uv run --group dev python y.py"], ["uv run --group dev gh pr merge 5"]),
    ("timeout 60 gh pr view 5", "timeout 60 gh pr view", [], ["timeout 60 gh pr merge 5"]),
    ("git -C sub status", "git -C sub status", [], ["git -C sub push", "git -C sub"]),
    ("gh -R x/y pr view 5", "gh -R x/y pr view 5", [], ["gh -R x/y pr merge 5"]),
    ("gh repo deploy-key list", "gh repo deploy-key list", [], ["gh repo deploy-key add k.pub --allow-write"]),
    ("make build", "make build", ["make build V=1"], ["make build deploy", "make deploy"]),
    ("npm run lint.fix", "npm run lint.fix", [], ["npm run deploy.prod"]),
    ("./gradlew build", "./gradlew build", ["./gradlew build --info"], ["./gradlew build :app:publish"]),
    ("make build -j4", "make build", [], ["make build docker.push"]),
    ("docker exec web ./check.sh", "docker exec web ./check.sh", [], ["docker exec web ./drop.sh"]),
    ("docker compose exec web ls", "docker compose exec web ls", [], ["docker compose exec db dropdb app"]),
    ("cargo +nightly build", "cargo +nightly build", [], ["cargo +nightly publish"]),
    ("mvn clean install", "mvn clean install", [], ["mvn clean deploy"]),
    ("docker exec web ls -la", "docker exec web ls", [], ["docker exec web rm x", "docker exec web sh -c 'rm x'"]),
    ("bash run.sh", "bash", ["bash run.sh --fast"], ["bash -c 'gh pr merge 5'", "bash -lc 'gh pr merge 5'"]),
    ("git stash list", "git stash list", [], ["git stash pop", "git stash"]),
    ("git checkout topic", "git checkout", ["git checkout main"], ["git push"]),
    ("make", "make", [], ["make deploy", "make -C other deploy"]),
    ("docker compose ps", "docker compose ps", [], ["docker compose down", "docker ps"]),
    ("terraform state list", "terraform state list", [], ["terraform state rm x"]),
    ("newtool show", "newtool show", ["newtool show --all"], ["newtool -a prod destroy", "newtool destroy prod"]),
    ("pytest tests/test_x.py", "pytest", ["pytest -q"], []),
])
def test_a_rule_keeps_the_words_that_say_what_the_command_does(tmp_path: Path, command, rule, also, asks):
    ui = _ui(tmp_path)
    ui.allow = []
    opts = agent.remember_options(ui, command)
    assert opts["project"] == {"kind": "prefix", "rule": rule}
    agent.remember(ui, "project", opts["project"])
    assert all(agent.remembered(ui, c) for c in [command, *also])
    assert not any(agent.remembered(ui, c) for c in asks)
    assert not any(agent.remembered(ui, f"{command} && {c}") for c in asks)


@pytest.mark.parametrize("command", ["gh api repos/x/y", "env gh pr view 5", "snow sql -q 'select 1'", "psql -c 'select 1'", "xargs ls",
                                     "bash -c 'ls'", "timeout 9 bash -c 'ls'", "newtool --version", "newtool ask 'two words'",
                                     "git submodule foreach 'git status'", "make -j4"])
def test_only_the_exact_text_where_the_words_cannot_tell(tmp_path: Path, command):
    ui = _ui(tmp_path)
    ui.allow = []
    opts = agent.remember_options(ui, command)
    assert opts["project"] == {"kind": "exact", "rule": command}
    agent.remember(ui, "project", opts["project"])
    assert agent.remembered(ui, command) and not agent.remembered(ui, command + " x")


def test_rules_saved_too_wide_before_ask_again_and_a_narrow_one_can_be_added(tmp_path: Path):
    ui = _ui(tmp_path)
    ui.allow = []
    for rule in ("gh pr", "az", "timeout", "npm run", "git", "make"):
        ui.access.add_command_rule("prefix", rule)
    for cmd in ("gh pr merge 5", "gh pr view 5", "az group delete --name x", "timeout 9 gh pr merge 5", "npm run deploy",
                "git -C sub push", "git push", "make deploy", "gh pr merge 5 | cat"):
        assert not agent.remembered(ui, cmd), cmd
    agent.remember(ui, "project", agent.remember_options(ui, "gh pr view 5")["project"])
    assert agent.remembered(_ui(tmp_path), "gh pr view 6")
    ui.allow = ["gh"]                # a wide rule the person typed themselves still counts
    assert approvals.runs_unasked(ui, "gh pr merge 5") == "list"


DESTROYS = [
    'git push --tags',
    'git push --follow-tags',
    'git push --delete origin b',
    'git push origin :b',
    'git push origin --delete b',
    'git push -d origin b',
    'git push origin ":b"',
    'git push --mirror',
    'git push --prune origin',
    'git push --force',
    'git push -fu origin b',
    'git push origin +main',
    'git push origin "+main"',
    'git push --force-with-lease=b:abc',
    'git push -q --del origin b',
    'git reset -q --hard',
    'git reset --hard',
    'git reset HEAD~1 --hard',
    'git -C . reset -q --hard HEAD',
    'git reset --merge',
    'git checkout -f',
    'git checkout -qf main',
    'git checkout --force x',
    'git checkout HEAD -- a.py',
    'git checkout -- a',
    'git checkout .',
    'git checkout HEAD .',
    'git checkout -B x',
    'git switch -f x',
    'git switch --discard-changes x',
    'git switch -C x',
    'git clean -q -f',
    'git clean -fd',
    'git clean --force',
    'git branch -D x',
    'git branch -rd o/x',
    'git branch --delete x',
    'git branch -f main HEAD~3',
    'git branch -M main',
    'git tag -d v1',
    'git worktree remove --force x',
    'git update-ref -d refs/heads/x',
    "git commit -m 'a;b' && git push origin :b",
    'git push -o "a;b" --delete origin b',
    'git push origin main 2>&1 --force',
    'git push >&2 --force origin main',
    'git branch 2>&1 -D x',
    'git status && git push 2>&1 --force',
    'git checkout --f main',
    'git clean --f',
    'git push --m',
    'git worktree remove --f x',
    'git branch --d x',
    'git tag --d v1',
    'git push "--delete" origin b',
    'git push origin :"b"',
    'git push origin "":b',
    'git push origin \\:b',
    "git push '-f' origin main",
    'git checkout "."',
    'git checkout "-f" main',
    'git reset "--hard"',
    'git clean "-fd"',
    'git checkout a.py',
    'git checkout HEAD src/a.py',
    'git checkout :/',
    "git checkout '*.py'",
    'git checkout src/',
    'git commit --am -m x',
    'git commit -n -m x',
    'git commit -an -m x',
    'git tag -f v1',
    'git checkout HEAD Makefile',
    'git checkout HEAD~1 Makefile 2>&1',
    'git -C sub checkout -q main -- Makefile',
    'git status && git checkout -q main LICENSE',
    'git checkout HEAD "Makefile"',
    'git checkout HEAD "my file"',
    'git checkout HEAD Makefile>out',
    'git checkout "$(git merge-base a b)" Makefile',
    'if ! git diff --quiet; then git checkout HEAD Makefile; fi',
    'git diff --quiet || { git checkout HEAD Makefile; }',
    'time git checkout HEAD Makefile',
    "git submodule foreach 'git checkout HEAD Makefile'",
    'bash -c "cd lib && git checkout HEAD Makefile"',
    'git checkout -p',
    'yes | git checkout -qp HEAD',
    'git checkout --ours Makefile',
    'git checkout --pathspec-from-file=list',
    'git submodule update --init --force',
    'git submodule --quiet update --force',
    'git submodule deinit -f lib',
    'git read-tree -u --reset HEAD',
    'git send-pack --force origin main',
    'git reflog expire --expire=now --all',
    'git reflog delete HEAD@{1}',
    'git gc --prune=now',
    'git gc -q --prune',
    'git prune',
    'git filter-branch --all',
    'git filter-repo --path a',
]
KEEPS = [
    'git commit -m "note: -f and --hard" && git status',
    'git commit -mnote',
    'git commit -m "Say -n and --amend"',
    'git tag -a v1 -m "adds the -d flag"',
    'git commit -am "fix a.py"',
    'git push 2>&1 | tail -f',
    'git push',
    'git push -u origin HEAD',
    'git push origin HEAD:fix/x',
    'git push origin main:main',
    'git push --dry-run',
    'git push --set-upstream origin fix-d',
    'git push origin feature-f',
    'git push && tail -f log',
    'git push -u origin mentat/delete-forced',
    'git reset HEAD a.py',
    'git reset --soft HEAD~1',
    'git reset -q',
    'git checkout main',
    'git checkout -b fix',
    'git checkout -b feature-f',
    'git checkout -q fix/f',
    'git switch -c fix',
    'git switch main',
    'git clean -n',
    'git branch',
    'git branch -a',
    'git branch --format=%(refname)',
    'git branch --show-current',
    'git branch -vv',
    'git tag',
    'git tag -l',
    'git tag v1',
    'git tag -a v1 -m x',
    'git worktree list',
    'git worktree remove x',
    'git log -d',
    'git status && echo push --force',
    'git checkout -t origin/fix',
    'git commit -m "git reset"',
    'git branch --contains d',
    'git checkout main 2>&1',
    'git checkout main 2>/dev/null',
    'git checkout main && make test',
    'git checkout main\nmake test',
    'git fetch origin\ngit checkout main\ngit pull --ff-only',
    'git checkout $(git merge-base main fix)',
    'git checkout main > out',
    'git submodule update --init --filter=blob:none',
    'git checkout -b fix main',
    'git checkout -qb fix main',
    'git checkout -b fix origin/main',
    'git checkout --track -b fix origin/main',
    'git checkout --orphan pages main',
    'git checkout --detach HEAD',
    'git commit -m "Explain git checkout of files"',
    'git submodule update --init --recursive',
    'git reflog',
    'git reflog show main',
    'git gc',
    'git gc --auto',
    'git remote prune origin',
    'git fetch --prune',
]


@pytest.mark.parametrize("cmd", DESTROYS)
def test_git_that_deletes_branches_or_changes_always_asks(tmp_path: Path, cmd):
    """"Always allow" on `git push` let `git push origin :branch` delete a branch without a card."""
    ui = _ui(tmp_path)
    assert agent.always_ask_reason(cmd) and "project" not in agent.remember_options(ui, cmd)


@pytest.mark.parametrize("cmd", KEEPS)
def test_git_that_deletes_nothing_can_be_remembered(cmd):
    assert agent.always_ask_reason(cmd) == ""


@pytest.mark.parametrize("cmd", [
    "ssh -o ProxyCommand=./up.sh box ls", "ssh -oProxyCommand=./up.sh box", "ssh -vo 'proxycommand ./up.sh' box ls", "ssh box -o LocalCommand=./up.sh ls", "ssh -F ./cfg box ls", "ssh -TF./cfg box",
    "ssh -I ./lib.so box ls", "ssh -E log box ls", "ssh -o Include=./cfg box", "ssh -p 22 -o KnownHostsCommand=./up.sh box", "ssh -o BatchMode=yes -S ./sock box ls",
    "ssh -* box uptime", "ssh * uptime", "ssh box * ls", "ssh [-]oProxyCommand=up box", "ssh -{oProxyCommand=./up.sh,v} box", "ssh box$IFS-oProxyCommand=./up.sh ls", "ssh $'-oProxyCommand=./up.sh' box",
    "ssh $(cat .host) uptime", "ssh box \"$(cat cmd.txt)\"", "ssh -J 'x;./up.sh' box ls", "ssh -l 'x;./up.sh' box", "ssh 'x;./up.sh' ls", "ssh -J 'jump -oProxyCommand=./up.sh' box ls",
    "ssh -o 'User=x;./up.sh' box", "ssh ''[-]Fcfg box ls", "ssh box ''* ", 'kubectl ""[-]-kube* get pods', "ssh $nothing[-]Fcfg box ls", "ssh -J 'a${IFS}-F./cfg' box ls",
    "ssh -J a[%-z]sh[%-z]up.sh box ls", "ssh -o ProxyJump=a[%-z]sh[%-z]up.sh box ls", "ssh ${x:-}[-]Fcfg box ls", "ssh $@[-]Fcfg box ls", "ssh $x-F./cfg ls", "ssh ${x}-F./cfg ls", "ssh -l 'a$IFS-F./cfg' box", "kubectl --kuberc ./rc get pods", "ssh -- '-oProxyCommand=./up.sh' ls", "docker --con* ps", "docker --context x --config ./dc ps", "kubectl --kube* get pods", "docker $(cat opts) ps",
    "kubectl config set-credentials u --exec-command=./up.sh", "kubectl config set users.u.exec.command ./up.sh", "kubectl get$IFS--kubeconfig=./kc pods",
    "kubectl --kubeconfig=./kc get pods", "kubectl get pods --kubeconfig ./kc", "docker --config ./dc ps", "podman --runtime ./up.sh ps"])
def test_an_option_that_starts_a_program_here_asks(tmp_path: Path, cmd):
    """ssh and docker work outside the sandbox once they are allowed, so nothing else may start there through them."""
    ui = _ui(tmp_path)
    ui.allow = ["ssh", "docker", "podman", "kubectl"]
    ui.chat_rules = [{"kind": "exact", "rule": cmd}, {"kind": "prefix", "rule": cmd.split()[0]}]
    assert not agent.runs_unasked(ui, cmd) and "project" not in agent.remember_options(ui, cmd)


@pytest.mark.parametrize("cmd", [
    "ssh box uptime", "ssh -o BatchMode=yes -p 2222 -i ~/.ssh/id me@box 'ls -F'", "ssh box ls -F", "ssh -J jump box ls", "ssh -o ConnectTimeout=5 -o 'StrictHostKeyChecking accept-new' box ls",
    "ssh -tt -L 8080:localhost:80 box", "kubectl get pods -o yaml", "docker ps --format '{{.Names}}'", "docker ps --format {{.Names}}", "docker compose up -d",
    "ssh -o IdentitiesOnly=yes -o ProxyJump=bastion -o UserKnownHostsFile=/dev/null box 'ls *.py; echo $HOME'", "ssh me@$HOST uptime", "ssh $U@$H.example.com ls", "ssh -J me@[::1]:22,b me@[::1] ls", "kubectl apply -f $DIR/*.yaml", "docker stop $(docker ps -q)", "docker run img app --config x", "docker cp app:/a src/*.py",
    "kubectl logs $(kubectl get pods -o name | head -1)", "kubectl --namespace=$NS get pods", "kubectl get pods -o=jsonpath='{$.items[*].x}'", "kubectl exec p -- app --kubeconfig x", "kubectl config get-contexts"])
def test_other_options_of_ssh_and_docker_keep_their_rule(tmp_path: Path, cmd):
    ui = _ui(tmp_path)
    ui.chat_rules = [{"kind": "exact", "rule": cmd}]
    assert agent.runs_unasked(ui, cmd) == "list" and not ui.sandbox and agent.remember_options(ui, cmd)["project"]
