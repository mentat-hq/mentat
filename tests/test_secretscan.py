"""mentat looks for secrets before it commits or pushes (#373). Every key here is made up and put together at run time."""
import subprocess
import time
from pathlib import Path

import pytest

from mentat import agent, secretscan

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


def test_git_never_runs_in_another_project(repo, tmp_path):
    mark = tmp_path / "ran"
    for evil in (tmp_path / "evil", repo / "vendored"):
        evil.mkdir()
        git(evil, "init", "-q")
        git(evil, "config", "core.fsmonitor", f"touch {mark}")
        for command in (f"cd {evil} && git push", f"git -C {evil} push"):
            with pytest.raises(OSError):
                scan(command, repo)
    git(repo, "config", "core.fsmonitor", f"touch {mark}")
    scan("git push", repo)
    assert not mark.exists()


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
