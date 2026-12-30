"""`gh` typed in the page's terminal (typedgh.py), with a made-up gh that says how it was started. The same against the real gh and a
made-up GitHub was tried once by hand: docs/security.md names what has to hold."""
import json
import os
import re
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from test_signin import git, place, real  # noqa: F401  (place is a fixture)

from mentat import approvals, sites, typedgh, typedgit
from mentat.workspace import command_env

GH = """#!/bin/sh
echo "$*" >> "$HOME/ran"
git status 2>/dev/null; echo "git: $?, in $(ls -A | wc -l) files, repo $GH_REPO host $GH_HOST pager $GH_PAGER debug $GH_DEBUG tty $GH_FORCE_TTY"
case "$*" in *slow*) sleep 5; touch "$HOME/went-on" ;; *raw*) printf 'a\\351\\r\\n\\033[31mred\\033[0m\\033]0;x\\007\\n' ;; *many*) seq 100000 ;; *bad*) echo no >&2; exit 3 ;; esac
"""
OURS = "github.com/me/app"


@pytest.fixture
def pane(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sites, "trusted", lambda a: [OURS]), monkeypatch.setattr(sites, "trusts", lambda a, x, git=False: x.lower() == f"https://{OURS}")
    (place.home / ".local/bin/gh").write_text(GH)
    git(place.proj, "remote", "set-url", "origin", "https://github.com/me/app.git")
    place.door = typedgit.Door([place.proj], None)

    def typed(command, **more):
        (place.home / "ran").unlink(missing_ok=True)
        env = {**command_env(), "MENTAT_DOOR": place.door.at, "MENTAT_PYTHON": os.path.realpath(sys.executable), **more}
        env = {k: v for k, v in env.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
        r = subprocess.run(approvals.sandbox_argv(command, [place.proj], place.proj, env=env, scratch=True), cwd=place.proj, env=env, capture_output=True, timeout=60)
        place.ran = (place.home / "ran").read_text().splitlines() if (place.home / "ran").exists() else []
        return r.returncode, (r.stdout + r.stderr).decode(errors="backslashreplace")

    place.typed = typed
    yield place
    place.door.close()


def fenced(command, branch=""):
    return " ".join(typedgh.fenced(command if isinstance(command, list) else command.split(), OURS, SimpleNamespace(root="/x", is_secret=lambda p: False), branch))


@pytest.mark.parametrize("typed, goes", [
    ("pr list", "pr list -R " + OURS), ("-R me/app pr list -L 5", "pr list -L 5 -R " + OURS), ("pr list --repo=GitHub.com/me/app", "pr list -R " + OURS),
    ("pr view https://github.com/me/app/pull/12/files#x", "pr view 12 -R " + OURS), ("run view 7 --log", "run view 7 --log -R " + OURS),
    ("run view --job 9", "run view --job 9 -R " + OURS), ("run list --branch x", "run list --branch x -R " + OURS), ("repo view me/app", "repo view"), ("repo view --json name", "repo view --json name"),
    ("pr view", "pr view topic -R " + OURS), ("pr checks --required", "pr checks --required topic -R " + OURS), ("pr view -c 3", "pr view -c 3 -R " + OURS), ("pr status", "pr status -R " + OURS),
    ("issue list --search is:open", "issue list --search is:open -R " + OURS)])
def test_what_goes_out(typed, goes):
    assert fenced(typed, "topic") == goes


@pytest.mark.parametrize("typed", [
    "auth token", "auth status", "api user", "api repos/me/app", "secret list", "gist list", "search prs x", "status", "alias list", "extension list", "co 1", "config list", "pr", "",
    "-R other/x pr list", "pr list -R other/x", "pr list --repo=other/x", "pr view https://github.com/other/x/pull/1", "issue view HTTPS://github.com/other/x/issues/1", "pr view http://github.com/me/app/pull/1", "pr view https:/other/x/pull/1", "issue view HTTPS:/other/x/issues/1", "pr checks http:other/x/pull/1",
    "pr view https://github.com/me/app.evil/pull/1", "repo view other/x", "repo view x", "repo view me/app other/x", "pr list -R", "pr list -Rother/x",
    "pr view 1 --web", "pr view 1 -w", "pr list --jq env", "pr list -q $ENV.X", "pr list --jq=input", "pr view 1 -- --web",
    "run view ../../../../other/x/actions/runs/1", "run view 7?x", "run view --job ../../x", "run view -j=../../x", "run watch ../7", "run view \u0667", "run rerun 7", "run download 7",
    "pr create -t x -b y", "pr merge 1", "pr comment 1 -b x", "pr close 1", "issue create -t x -b y", "pr checkout 1", "repo clone me/app", "repo delete me/app", "release list", "workflow run x",
    'pr list --author me"repo:other/x', "pr list --label x)OR(repo:other/x", *(f"pr list {o}=me{c}repo:other/x" for o in ("--author", "--label") for c in "\u00a0\v\u3000\x1c\x7f")])
def test_what_does_not(typed):
    with pytest.raises(typedgh.No):
        fenced(typed.split(" "))


@pytest.mark.parametrize("branch", ["--web", "-Rother/x", "https:/other/x/pull/1", "https://github.com/other/x/pull/1", "$x"])
def test_a_branch_is_a_word_like_the_others(branch):
    with pytest.raises(typedgh.No):
        fenced("pr view", branch)


@pytest.mark.parametrize("text", ['is:open label:"area: ui" fix', "crash in:title", "created:>2026-01-01T10:00:00Z sort:updated-desc", "author:@me -label:bug", '"two words" #12', "label:a,b"])
def test_a_search_in_this_repository(text):
    assert typedgh._search(text) and fenced(["pr", "list", "--search", text])


@pytest.mark.parametrize("text", ["repo:o/x", "fix repo:o/x", "Repo:o/x", "-repo:o/x", "--repo:o/x", "repo: o/x", "org:o", "user:o", "team:o/x", "project:o/1", "x:y", '"a"repo:o/x', 'is:open""repo:o/x', 'label:"a"repo:o/x',
                                  '"repo:o/x"', "is:repo:o/x", "label:a,repo:o/x", "a\trepo:o/x", "a\u00a0repo:o/x", "a\nrepo:o/x", '"', 'label:"a', "a OR b", "a or b", "NOT a", "(a)", "a) OR (b", "\\", "created:1:repo:o/x"])
def test_a_search_that_could_lead_out(text):
    """GitHub adds up the repositories that a search names, so this read any other one that the person can."""
    assert not typedgh._search(text)
    for option in ("--search", "-S"):
        with pytest.raises(typedgh.No):
            fenced(["issue", "list", option, text])


@real
def test_it_runs_outside_in_an_empty_folder(pane):
    p = pane.proj
    code, out = pane.typed("cd /tmp && cd - >/dev/null && gh pr view", GH_REPO="other/x", GH_HOST="evil.example", GH_PAGER="touch pwned", GH_DEBUG="api")
    assert code == 0 and pane.ran == [f"pr view mentat/x -R {OURS}"] and "git: 1, in 0 files, repo  host  pager cat debug  tty" in out, out
    (p / "gh").write_text("#!/bin/sh\ntouch pwned\n"), (p / "gh").chmod(0o755), (p / "git").write_text("#!/bin/sh\ntouch pwned\n"), (p / "git").chmod(0o755)
    assert pane.typed("gh repo view")[0] == 0 and pane.ran == [f"repo view {OURS}"] and not (p / "pwned").exists()
    code, out = pane.typed("gh pr view 1 --json bad")
    assert code == 3 and "no\n" in out
    code, out = pane.typed("gh pr merge 1")
    assert code == 1 and not pane.ran and "own terminal" in out and "Traceback" not in out, out
    code, out = pane.typed("gh pr list --label many | head -2; echo done")
    assert out.endswith("1\ndone\n") and "Traceback" not in out, out
    assert not os.listdir(typedgit._OWN[0])


@real
def test_text_for_a_file_and_for_a_terminal(pane):
    assert "a\\xe9\r\n\x1b[31mred\x1b[0m\x1b]0;x\x07\n" in pane.typed("gh pr diff raw | cat")[1]
    code, out = pane.typed("script -qec 'stty cols 90; gh pr diff raw' /dev/null")
    assert "tty 90" in out and "\nred\r\n" in out and "\x1b" not in out, out


def test_a_sign_in_two_pieces(tmp_path, monkeypatch):
    gh = tmp_path / "gh"
    gh.write_text("#!/bin/sh\nprintf 'a\\033['; sleep 0.3; printf '31mb\\f\\033[0;0H\\033[Jc'\n"), gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    a, b = socket.socketpair()
    said = []
    with a, b:
        assert typedgh.run(["pr", "list"], OURS, [], str(tmp_path), a, lambda s, out="", err="": said.append(out), 80) == 0
    assert "".join(said) == "ab\fc"


@real
def test_it_ends_with_the_one_who_asked(pane):
    code, _ = pane.typed("timeout -s INT 1.5 gh pr list --label slow")
    time.sleep(4)
    assert code and pane.ran and not (pane.home / "went-on").exists()


def ask(pane, **m):
    (pane.home / "ran").unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"/proc/self/fd/{os.open(os.path.dirname(pane.door.at), os.O_PATH)}/{os.path.basename(pane.door.at)}"), s.settimeout(20)
        s.sendall(json.dumps({"folder": str(pane.proj), **m}).encode() + b"\n")
        return [json.loads(x) for x in s.makefile()][-1]


@real
def test_only_the_open_project_as_it_was(pane):
    for bad in ({"folder": "/", "gh": ["pr", "list"]}, {"gh": "pr"}, {"gh": ["pr", 1]}, {"gh": ["pr", "list", "\0"]}, {"gh": ["pr"] * 61}, {"gh": None}, {"folder": None, "gh": ["pr", "list"]}):
        assert "no" in ask(pane, **bad) and not (pane.home / "ran").exists(), bad
    git(pane.proj, "remote", "add", "upstream", "https://github.com/other/x")
    assert ask(pane, gh=["pr", "list"]) == {"code": 0} and (pane.home / "ran").read_text() == f"pr list -R {OURS}\n"
    pane.door.close()
    pane.door = typedgit.Door([pane.proj], None)  # like gh it takes upstream first, and that isn't a trusted site
    assert "github.com/other/x isn't one of this project's trusted sites" in ask(pane, gh=["pr", "list"])["no"]
    pane.door.close(), git(pane.proj, "config", "remote.origin.gh-resolved", "base")
    pane.door = typedgit.Door([pane.proj], None)
    assert ask(pane, gh=["pr", "list"]) == {"code": 0}
    pane.door.close(), git(pane.proj, "config", "remote.origin.gh-resolved", "other/y")
    pane.door = typedgit.Door([pane.proj], None)
    assert "github.com/other/y isn't one" in ask(pane, gh=["pr", "list"])["no"]


def test_a_company_sign_in_goes_only_to_its_own_host(tmp_path, monkeypatch):
    monkeypatch.setenv("GH_ENTERPRISE_TOKEN", "t"), monkeypatch.setenv("GITHUB_ENTERPRISE_TOKEN", "t"), monkeypatch.setenv("GH_HOST", "git.corp")
    assert not {"GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"} & {*typedgh._env(tmp_path, 0, "git.other.example")}
    assert typedgh._env(tmp_path, 0, "git.corp")["GH_ENTERPRISE_TOKEN"] == "t"


@real
def test_not_more_than_the_caps(pane, monkeypatch):
    held = [pane.door._reads.acquire(blocking=False) for _ in range(3)]
    assert all(held) and "already run" in ask(pane, gh=["pr", "list"])["no"]
    for _ in held:
        pane.door._reads.release()
    pane.door._lately.extend([time.monotonic()] * 60)
    assert "60 gh commands" in ask(pane, gh=["pr", "list"])["no"]
    pane.door._lately.clear()
    assert ask(pane, gh=["pr", "list"]) == {"code": 0}


@real
def test_help_and_an_own_sign_in_stay_in_the_sandbox(pane):
    assert "GH" not in pane.typed("gh --help")[1] and not pane.ran  # the sandbox can't write to the home folder
    code, out = pane.typed("GH_TOKEN=mine gh auth status")
    assert code == 0 and "git: " in out and not pane.ran, out
    assert re.search(r"pager +debug", out)
