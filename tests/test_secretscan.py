"""mentat looks for secrets before it commits or pushes (#373). Every key here is made up and put together at run time."""
import subprocess
import time
from pathlib import Path

import pytest

from mentat import agent, links, projects, secretscan

AWS = "AKIA" + "Q3XJ7ZPLM2KVNT5W"
GITHUB = "ghp_" + "a8Kd0Lq2Zx7Vn4Rt6Yb1Mc9Wp3Hs5Jf0GeQu"
RANDOM = "q8Zr2Lx0" + "Vn5Tc7Yb3Mw9Kd1P"
KEY = "-----BEGIN RSA " + "PRIVATE KEY-----"
BODY = "MIIEowIBAAKCAQEA" + "x7Qm" * 12


def git(at: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=at, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    root = tmp_path.resolve() / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "work")
    git(root, "config", "core.hooksPath", ".git/hooks")   # not the person's own global hook, which may scan too
    (root / "a.py").write_text("x = 1\ny = 2\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "first")
    git(tmp_path, "init", "-q", "--bare", "origin.git")
    git(root, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(root, "push", "-q", "origin", "work")
    return root


def scan(command, root):
    return [str(f) for f in secretscan.scan_command(command, root)]


def pushed(root):
    """What a push says about everything in the folder, committed now."""
    git(root, "add", "-A")
    git(root, "commit", "-qm", "checkpoint")
    return [f.split(",")[0] for f in scan("git push", root)]


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=["git"], auto_edit=True, color=False)
        self.asked: list[str] = []
        self.infos: list[str] = []

    def approve_command(self, command):
        self.asked.append(command)
        return True

    def info(self, text):
        self.infos.append(text)


@pytest.mark.parametrize("line, rule", [
    (f'id = "{AWS}"', "aws-access-token"), (GITHUB, "github-pat"), (f'API_TOKEN="{RANDOM}"', "generic-api-key"),
    (f'"client_secret": "{RANDOM}",', "generic-api-key"), (f"export DB_PASSWORD={RANDOM}", "generic-api-key"),
    ("api_key: 3f2b8c1e-" + "9d4a-4e7b-8a6c-5b0e7d2f9c13", "generic-api-key"),
    ('SERVICE_TOKEN="' + "ey" + "JhbGciOiJIUzI1NiJ9.ey" + RANDOM * 8 + "." + RANDOM + '"', "jwt")])
def test_a_line_with_a_secret(line, rule):
    assert secretscan.scan_line(line)[0] == rule
    assert secretscan.scan_line(line + "  # gitleaks:allow") is None


@pytest.mark.parametrize("line", [
    "AKIAIOSFODNN7EXAMPLE", 'token = os.environ["GITHUB_TOKEN"]', 'password = "your-password-goes-here-1"',
    "secret_key = settings.get_secret_value(name)", "max_tokens=4096", f'commit = "{"0123456789abcdef" * 2}"',
    "token = response.headers.get('x-token-2')",
    "clientSecret: process.env.AUTH0_CLIENT_SECRET,", "SECRET_KEY = settings.S3_SECRET_ACCESS_KEY",
    "secretName: postgres-credentials-v2-production", "tokenizer = 'sentence-transformers/all-MiniLM-L6-v2'",
    "tokenizer_path = models/qwen3.8-27b-q3/tokenizer.json", 'token_endpoint = "/api/v1/oauth2/token/refresh"',
    "const accessToken = oauth2Client.credentials.access_token;", "token = base64EncodedCredentials",
    "apiKey: config.s3BucketAccessKey,", "password: this.form.value.password2Confirm,",
    "PRIVATE_KEY_PATH=/etc/ssl/private/server-2024.key.pem", 'key = "ghp_' + "x" * 36 + '"'])
def test_a_line_without_one(line):
    assert secretscan.scan_line(line) is None


def test_a_push_reads_every_commit_no_remote_has(repo):
    (repo / "b.py").write_text(f"\nk = '{AWS}'\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "checkpoint")
    (repo / "b.py").write_text("k = 1\n")
    git(repo, "commit", "-qam", "out again")
    sha = git(repo, "rev-parse", "--short=8", "HEAD~1").strip()
    want = [f"b.py:2 (aws-access-token, commit {sha})"]
    assert scan("git push origin HEAD:work", repo) == scan("gh pr create --fill", repo) == want
    git(repo, "switch", "-qc", "other", "origin/work")
    assert scan("git push origin work", repo) == scan("git push --all", repo) == want   # a branch that isn't checked out
    git(repo, "push", "-q", "origin", "work")
    assert scan("git push", repo) == []


def test_commit_and_push_go_apart(repo):
    out = agent.Workspace(repo, _UI()).run_command("echo k > new.py && git add -A && git commit -m x && git push")
    assert "Run the push as its own command" in out and not (repo / "new.py").exists()


def test_a_change_too_large_to_scan_says_so(repo, monkeypatch):
    monkeypatch.setattr(secretscan, "SECONDS", 0)
    (repo / "a.py").write_text("x = 3\n" * 50)
    ws = agent.Workspace(repo, _UI())
    ws.run_command("git push")
    assert any("too large to scan" in i for i in ws.ui.infos)


def test_a_long_line_is_quick():
    start = time.monotonic()
    for text in ("a1b2" * 50_000, "token" * 40_000):
        assert secretscan.scan_line(text) is None
    assert time.monotonic() - start < 2


def test_private_keys_need_a_body(repo):
    (repo / "k.pem").write_text(f"{KEY}\n{BODY}\n")
    (repo / "doc.md").write_text(f"A key starts with `{KEY}`.\n\nMore text.\n")
    (repo / "sum.md").write_text(f"`{KEY}`\nSee docs/security/private/keys/handling/guidelines/overview\n{'0a1b2c3d' * 8}\n")
    assert pushed(repo) == ["k.pem:1 (private-key"]


def test_the_projects_gitleaks_file_counts(repo):
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    (repo / ".gitleaks.toml").write_text(f"[[allowlists]]\npaths = ['''a\\.py''']\nregexes = ['''{AWS}''']\ncondition = \"AND\"\n")
    (repo / "b.py").write_text(f"k = '{AWS}'\n")
    assert pushed(repo) == ["b.py:1 (aws-access-token"]


def test_the_push_does_not_run_and_the_value_is_not_repeated(repo):
    ws = agent.Workspace(repo, _UI())
    before = git(repo, "rev-parse", "origin/work")
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    git(repo, "commit", "-qam", "checkpoint")
    out = ws.run_command("git push origin work")
    assert "NOT RUN" in out and "a.py:1 (aws-access-token, commit" in out
    assert ws.ui.asked == [] and any("a.py:1" in i for i in ws.ui.infos)
    assert AWS not in out + "".join(ws.ui.infos) and git(repo, "rev-parse", "origin/work") == before


def test_outside_a_git_repo_the_command_just_runs(tmp_path):
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    assert "NOT RUN: this looks" not in ws.run_command("git push")


def test_every_way_to_commit(repo):
    (repo / "a.py").write_text(f"x = 1\ny = 2\nk = '{AWS}'\n")
    (repo / "sub").mkdir()
    (repo / "sub" / "new file.py").write_text(f"\n\nk = '{AWS}'\n")
    tracked, new = "a.py:3 (aws-access-token)", "sub/new file.py:3 (aws-access-token)"
    index = (repo / ".git" / "index").read_bytes()
    objects = sorted((repo / ".git" / "objects").rglob("*"))
    assert scan("git add a.py && git commit -m 'x; y'", repo) == [tracked]
    assert scan("git add -A && git commit -m x", repo) == [tracked, new]
    assert scan("git add . ; git commit -m x", repo) == [tracked, new]
    assert scan("cd sub && git add 'new file.py' && git commit -m x", repo) == [new]
    assert scan(f"git -C {repo} commit -am x", repo) == [tracked]
    assert scan("git commit -m x a.py", repo) == [tracked]
    assert scan("git commit -m x", repo) == []     # nothing staged: the secret stays out of the commit
    assert scan("git status && ls", repo) == []
    for other in ("(git add a.py && git commit -m x)", "if true; then git add a.py && git commit -m x; fi",
                  "git add a.py & git commit -m x", "time git commit -am x", "sudo /usr/bin/git commit -am x",
                  "bash -c 'git commit -am x'", "bash -ce 'git commit -am x'",
                  "git add a.py nope.py; git add a.py 2>&1 > log && git commit -m x", 'cd "$(pwd)" && git commit -am x',
                  'cd "$(git rev-parse --show-toplevel)/sub" && cd .. && git add a.py && git commit -m x',
                  'cd "$TOP" && cd sub && git add ../a.py && git commit -m x', "(cd /tmp && ls); git commit -am x",
                  "git commit -am \"$(cat <<'EOF'\nfix(x): it's (\nEOF\n)\" && cd .."):
        assert scan(other, repo) == [tracked], other
    assert (repo / ".git" / "index").read_bytes() == index
    assert sorted((repo / ".git" / "objects").rglob("*")) == objects
    git(repo, "add", "a.py")
    assert scan("git commit -m x", repo) == [tracked]


def test_options_of_the_command_never_run(repo, tmp_path):
    (repo / "a.py").write_text("z\n")
    mark = tmp_path / "ran"
    scan(f"git -c core.fsmonitor='touch {mark}' add -A && git commit -m x", repo)
    with pytest.raises(secretscan.PartlyScanned):   # so what it adds isn't known
        scan(f"git add $(touch {mark}) && git commit -m x", repo)
    assert not mark.exists()


def test_removing_a_secret_is_fine(repo):
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    git(repo, "commit", "-qam", "leak")
    git(repo, "push", "-q", "origin", "work")
    (repo / "a.py").write_text("k = 1\n")
    assert scan("git commit -am x", repo) == []


def test_git_never_runs_in_another_project(repo, tmp_path):
    mark = tmp_path / "ran"
    for evil in (tmp_path / "evil", repo / "vendored"):
        evil.mkdir()
        git(evil, "init", "-q")
        git(evil, "config", "filter.x.clean", f"touch {mark}; cat")
        (evil / ".gitattributes").write_text("* filter=x\n")
        for command in (f"cd {evil} && git add -A && git commit -m x", f"git -C {evil} add . && git -C {evil} commit -m x"):
            with pytest.raises(OSError):
                scan(command, repo)
    git(repo, "config", "core.fsmonitor", f"touch {mark}")
    scan("git commit -am x", repo)
    assert not mark.exists()


def test_the_commit_does_not_run_and_the_value_is_not_repeated(repo):
    ws = agent.Workspace(repo, _UI())
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    head = git(repo, "rev-parse", "HEAD")
    out = ws.run_command("git commit -am x")
    assert "NOT RUN" in out and "a.py:1 (aws-access-token)" in out
    assert ws.ui.asked == [] and any("a.py:1" in i for i in ws.ui.infos)
    assert AWS not in out + "".join(ws.ui.infos) and git(repo, "rev-parse", "HEAD") == head
    (repo / "a.py").write_text("k = 1\n")
    ws.run_command("git -c user.name=t -c user.email=t@localhost commit -am x")
    assert git(repo, "rev-parse", "HEAD") != head


def test_the_panel_gets_a_card_without_the_value(repo):
    ui, events = agent.JsonUI(), []
    ui.emit = events.append
    (repo / "a.py").write_text(f"k = '{AWS}'\n" * 7)
    agent.Workspace(repo, ui).run_command("git commit -am x")
    card = next(e for e in events if e["type"] == "secret_found")
    assert card["more"] == 2 and card["found"][0] == {"file": "a.py", "line": 1, "rule": "aws-access-token", "commit": ""}
    assert AWS not in str(events)


@pytest.fixture
def two(repo, tmp_path, monkeypatch):
    """A chat's folder with links to two projects, etl and frontend. A third beside etl, `other`, isn't open."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for at in ("a/etl", "a/other", "b/frontend"):
        git(tmp_path, "clone", "-q", "-b", "work", "origin.git", at)
        git(tmp_path / at, "config", "core.hooksPath", ".git/hooks")
    return links.folder([tmp_path / "a" / "etl", tmp_path / "b" / "frontend"])


def scan_two(command, root):
    return [str(f).split(" ")[0] for f in secretscan.scan_command(command, root, inside=projects.inside(root))]


def add_key(at, commit=True):
    (at / "b.py").write_text(f"k = '{AWS}'\n")
    if commit:
        git(at, "add", ".")
        git(at, "commit", "-qm", "checkpoint")


@pytest.mark.parametrize("command", [
    "git -C etl push && git -C frontend push", "cd etl && git push && cd ../frontend && git push",
    "(cd etl && git push) && (cd frontend && git push)", "cd frontend && (cd ../etl && git push); git push",
    "cd frontend && x=\"$(cd ../etl && git push)\"; git push", "(cd etl && git push) # it's (done\ncd frontend && git push",
    "bash -c 'cd etl && git push' 2>&1; cd frontend && git push", "pushd etl && git push; popd; pushd frontend && git push",
    "cd etl && git push; cd - && cd etl/../frontend && git push", "cd etl && git push & cd frontend && git push",
    "for p in etl frontend; do (cd $p && git push); done",
    "git --git-dir=etl/.git push; git --git-dir frontend/.git --work-tree frontend push",
    "cd etl && gh pr create --fill && cd ../frontend && gh pr create --fill"])
def test_every_project_a_command_pushes_is_scanned(two, command):
    assert scan_two(command, two) == []
    add_key(two / "frontend")
    assert scan_two(command, two) == ["frontend/b.py:1"]
    add_key(two / "etl")
    assert sorted(scan_two(command, two)) == ["etl/b.py:1", "frontend/b.py:1"]


def test_every_project_a_command_commits_in_is_scanned_by_its_own_allow_list(two):
    command = "cd etl && git add -A && git commit -m 'fix(etl): x' && cd ../frontend && git add -A && git commit -m x"
    for name in ("etl", "frontend"):
        add_key(two / name, commit=False)
    assert scan_two(command, two) == ["etl/b.py:1", "frontend/b.py:1"]
    (two / "etl" / ".gitleaks.toml").write_text(f"[allowlist]\nregexes = ['''{AWS}''']\n")
    assert scan_two(command, two) == ["frontend/b.py:1"]


def test_a_project_that_is_not_open_leaves_the_others_scanned(two, tmp_path):
    add_key(tmp_path / "a" / "other")
    ws = agent.Workspace(two, _UI())
    # git and `cd -P` go by the real folder, and `other` lies beside that one.
    for command in ("cd etl && git push && git -C ../other push", "cd -P etl && git push && cd ../other && git push"):
        assert ws._secrets_in(command) == ""
        assert ws.ui.infos.pop() == "(no secret scan for a part of this command: it works in another git project)"
    add_key(two / "etl")
    assert scan_two(command, two) == ["etl/b.py:1"]


def test_a_commit_and_a_push_in_two_projects_need_not_go_apart(two, tmp_path):
    command = "cd etl && git add -A && git commit -m x && cd ../frontend && git push"
    assert scan_two(command, two) == []
    add_key(two / "etl", commit=False)
    add_key(two / "frontend")
    assert scan_two(command, two) == ["etl/b.py:1", "frontend/b.py:1"]
    etl, side = tmp_path / "a" / "etl", tmp_path / "side"
    git(etl, "worktree", "add", "-q", "-b", "side", str(side))
    with pytest.raises(secretscan.PushApart):   # beside the projects
        scan_two("git commit -am x; git push", two)
    with pytest.raises(secretscan.PushApart):   # two worktrees share their commits
        secretscan.scan_command(f"git commit -am x && git -C {side} push --all", etl, side)


def test_one_project_takes_no_extra_calls_of_git(repo, monkeypatch):
    calls, real = [], secretscan._git
    monkeypatch.setattr(secretscan, "_git", lambda *a, **kw: calls.append(a) or real(*a, **kw))
    add_key(repo)
    for command, found, n in (("git push", ["b.py:1"], 1), ("git commit -m x", [], 4), ("git status", [], 0)):
        assert scan_two(command, repo) == found and len(calls) == n
        calls.clear()


@pytest.mark.parametrize("command", [
    'FRONT=$PWD/frontend; cd etl && git push && cd "$FRONT" && git push', "cd etl && git push; X=../../b; git -C ${X}/y push",
    'cd frontend && git push; cd etl; cd "$OLDPWD/../etl" && git push', 'cd etl && cd ../frontend && git push && cd "$OLDPWD" && git push',
    'cd etl && git push; cd "$(cat ../where)" && git push', "cd etl && git push; cd `cat ../where` && git push"])
def test_a_folder_in_a_variable_can_be_any_project(two, command):
    for name in ("etl", "frontend"):
        add_key(two / name)
    assert sorted(scan_two(command, two)) == ["etl/b.py:1", "frontend/b.py:1"]
    for same in ('"$(git rev-parse --show-toplevel)"', "$(git rev-parse --show-toplevel)", '"$(pwd)"', "`pwd`"):
        assert scan_two(f"cd etl && cd {same} && git push", two) == ["etl/b.py:1"]   # the project it is in


@pytest.mark.parametrize("command, said", [
    ("echo k > new.py && git add new.py && git commit -m x", True), ("git add $FILES && git commit -m x", True),
    ("git add {a,new}.py && git commit -m x", True),
    ("git add nope.py && git commit -m x", False), ("echo k > a.log && git add old.log && git commit -m x", False),
    ("ls && git add -A 2>&1 > out && git commit -m x", False)])
def test_an_add_that_cannot_be_tried_first_is_said(repo, command, said):
    (repo / ".gitignore").write_text("*.log\n")
    (repo / "old.log").write_text("x\n")
    ws = agent.Workspace(repo, _UI())
    assert ws._secrets_in(command) == ""
    assert ws.ui.infos == ["(no secret scan for a part of this command: what a `git add` in it takes isn't known yet)"] * said


def test_the_persons_own_checkouts_are_scanned_from_a_chats_worktrees(two, tmp_path):
    for name, at in (("etl", "a/etl"), ("frontend", "b/frontend")):
        git(tmp_path / at, "worktree", "add", "-q", "-b", "side", str(tmp_path / "trees" / name))
    add_key(two / "frontend")
    chat = links.fill(two.with_name(f"{two.name}-1"), {name: tmp_path / "trees" / name for name in ("etl", "frontend")})
    found = secretscan.scan_command(f"git -C {tmp_path / 'b/frontend'} push && git -C frontend push", chat, two, projects.inside(chat))
    assert [f.file for f in found] == ["frontend/b.py"]


def test_an_add_that_takes_too_long_leaves_the_rest_scanned(repo, monkeypatch):
    real = secretscan._git

    def slow(cwd, *args, env=None):
        if args[0] == "add" and "sub" in args:
            Path(env["GIT_INDEX_FILE"] + ".lock").touch()   # as git leaves it when it is stopped
            raise OSError("the change is too large to scan")
        return real(cwd, *args, env=env)
    monkeypatch.setattr(secretscan, "_git", slow)
    command = "git add sub; git add a.py && git commit -m x"
    (repo / "a.py").write_text("x = 3\n")
    with pytest.raises(secretscan.PartlyScanned, match="too large"):
        scan(command, repo)
    (repo / "a.py").write_text(f"k = '{AWS}'\n")
    assert scan(command, repo) == ["a.py:1 (aws-access-token)"]


def test_a_project_the_command_makes_is_not_the_one_around_it(repo):
    add_key(repo, commit=False)
    for make in ("mkdir new && cd new && git init", "git clone x new && cd new"):
        with pytest.raises(OSError, match="isn't there yet"):
            scan(f"{make} && git add . && git commit -m x", repo)
    assert scan("mkdir new && cd new && git add -A && git commit -m x", repo) == ["b.py:1 (aws-access-token)"]
    # When the clone fails, the lines after it work in the project itself.
    for command in ("git clone -q x new\ncd new\ngit add -A\ngit commit -qm x\ngit push -q",
                    "git -c a=b clone x new; cd new; git push; cd ..; git commit -am x", "gh repo clone x new; cd new; git commit -am x; git push",
                    "cd typo; git add -A; git commit -m x; git push origin init"):
        with pytest.raises(secretscan.PushApart):
            scan(command, repo)
    assert scan("cd typo; git push origin init", repo) == []
    assert scan("git init -q new; pushd new; git add -A; git commit -m x", repo) == ["b.py:1 (aws-access-token)"]
    assert scan("cd typo; git add -A; git commit -m clone", repo) == ["b.py:1 (aws-access-token)"]


def test_an_undo_point_with_a_secret_says_so_once(repo):
    ui, said = agent.TerminalUI(allow=[], auto_edit=True), []
    ui.info = said.append
    ws = agent.Workspace(repo, ui, use_worktree=True)
    ws.write_file("b.py", "b = 1\n")
    assert ws.checkpoint("one") and not [t for t in said if "secret" in t]
    ws.write_file("conf.py", f"x = 1\nkey = '{AWS}'\n")
    assert ws.checkpoint("two")
    told = [t for t in said if "looks like a secret" in t]
    assert len(told) == 1 and "conf.py:2" in told[0] and AWS not in told[0]
    ws.write_file("b.py", "b = 2\n")
    assert ws.checkpoint("three") and len([t for t in said if "looks like a secret" in t]) == 1
    assert "NOT RUN: this looks like a secret" in ws.run_command("git push origin HEAD")


def test_an_undo_point_over_two_projects_names_the_secret_in_the_second(repo, tmp_path):
    other = tmp_path.resolve() / "other"
    git(tmp_path, "clone", "-q", str(repo), str(other))
    ui, said = agent.TerminalUI(allow=[], auto_edit=True), []
    ui.info = said.append
    ws = agent.Workspace(links.folder([repo, other]), ui, use_worktree=True)
    ws.write_file("repo/b.py", "b = 1\n")
    ws.write_file("other/conf.py", f"key = '{GITHUB}'\n")
    assert ws.checkpoint("one") and ["other/conf.py:1" in t for t in said if "looks like a secret" in t] == [True]
    ws.write_file("repo/b.py", "b = 2\n")   # the other project stays where it is: nothing new to tell
    assert ws.checkpoint("two") and len([t for t in said if "looks like a secret" in t]) == 1


def test_an_undo_point_that_cant_be_looked_at_says_so(repo, monkeypatch):
    ui, said = agent.TerminalUI(allow=[], auto_edit=True), []
    ui.info = said.append
    ws = agent.Workspace(repo, ui, use_worktree=True)
    ws.write_file("b.py", "b = 1\n" * 50000)
    monkeypatch.setattr(secretscan, "SECONDS", 0)
    assert ws.checkpoint("one") and any("couldn't look for secrets" in t for t in said)
