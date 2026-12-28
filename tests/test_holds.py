"""What the sandbox covers is looked after while programs run in it (holds.py). The runs are real; home is a made-up one."""
import subprocess
import time

import pytest

from mentat import approvals, sietch
from mentat.holds import HOLDS, covers
from test_sietch import place, real  # noqa: F401


def start(place, command, keep=()):  # noqa: F811 - as run_command does, for a program that goes on
    home, proj = place
    had = sietch.repositories([proj])
    argv = approvals.sandbox_argv(f"({command}) >/dev/null 2>&1 &", [proj], proj, home, keep=list(keep))
    sietch.tell([proj], had)
    subprocess.run(argv, timeout=30)
    return had


def ends(seconds=5.0):
    end = time.monotonic() + seconds
    while sietch.ROOM.left():  # one "no" is the answer: asked again while the room closes, it says yes for a moment, to be careful
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


@pytest.fixture
def repo(place):  # noqa: F811
    sietch.ROOM.end()
    subprocess.run(["git", "init", "-q"], cwd=place[1], check=True)
    yield place[1]
    sietch.ROOM.end()
    sietch.settle([place[1]], sietch.repositories([place[1]]))


@real
def test_plain_settings_from_outside_stay(place, repo):  # noqa: F811
    had = start(place, "sleep 60")
    assert sietch.settle([repo], had) == "" and sietch.ROOM.left()
    subprocess.run(["git", "config", "user.name", "x"], cwd=repo, check=True)
    assert ends()
    assert "changed outside" in sietch.settle([repo], had) and "name = x" in (repo / ".git/config").read_text()


@real
def test_what_starts_programs_does_not_stay(place, repo):  # noqa: F811
    had = start(place, "while :; do git config core.fsmonitor x; mkdir -p .git/hooks; echo x > .git/hooks/pre-commit; done")
    assert sietch.settle([repo], had) == ""
    while subprocess.run(["git", "config", "user.name", "x"], cwd=repo, capture_output=True).returncode:  # the loop above has the lock
        pass
    (repo / ".git/hooks").rename(repo / ".git/before")
    assert ends()
    sietch.git_words(("status",), repo)
    text = (repo / ".git/config").read_text()
    assert "fsmonitor" not in text and not (repo / ".git/hooks/pre-commit").exists(), text


@real
def test_other_changes_end_nothing(place, repo):  # noqa: F811
    git = ["git", "-c", "user.name=a", "-c", "user.email=a@example.com"]
    subprocess.run([*git, "commit", "-qm", "x", "--allow-empty"], cwd=repo, check=True), subprocess.run(["git", "worktree", "add", "-q", "--detach", "in"], cwd=repo, check=True)
    # Not into "in": there it would write to the worktree's own git folder while that is being removed below
    had = start(place, "while :; do git status --ignore-submodules=all; touch b; mv b c; done")
    assert sietch.settle([repo], had) == ""
    for words in (["add", "-A"], ["branch", "-f", "x"], [*git[1:], "commit", "-qm", "x", "--allow-empty"]):
        subprocess.run(["git", *words], cwd=repo, capture_output=True)
    for words in (["add", "-q", "--detach", "../w"], ["remove", "--force", "../w"], ["remove", "--force", "in"]):
        subprocess.run(["git", "worktree", *words], cwd=repo, check=True)
    (repo / "d").write_text("x"), (repo / ".git/hooks/post-merge").write_text("x")
    time.sleep(0.3)
    assert sietch.ROOM.left() and sietch.settle([repo], had) == "" and (repo / ".git/hooks/post-merge").exists()


@real
@pytest.mark.parametrize("name", ["dev/other/.env", ".m2/settings.xml"])
def test_a_new_sign_in_in_an_open_folder_ends_what_runs(place, repo, name):  # noqa: F811
    home = place[0]
    (home / ".m2").mkdir(), [(home / f".m2/{n}").touch() for n in range(301)]  # too many to show one by one
    subprocess.run(["git", "init", "-q"], cwd=home / "dev/other", check=True)  # so it is shown as a whole
    had = start(place, "sleep 60", keep=[home / "dev/other"])
    (home / "new").write_text("K=2"), (home / "dev/other/plan.csv").write_text("x")
    time.sleep(0.2)
    assert sietch.ROOM.left()
    (home / "new").replace(home / name)
    assert ends() and "changed outside" in sietch.settle([repo], had)


@real
def test_a_silent_disk_keeps_nothing_running(place, repo, monkeypatch):  # noqa: F811
    had = start(place, "sleep 60")
    monkeypatch.setattr(HOLDS, "blind", "This disk doesn't tell")
    assert "doesn't tell" in sietch.settle([repo], had) and not sietch.ROOM.left()


def test_only_covers_on_the_disk_count(monkeypatch):
    monkeypatch.setattr("os.path.lexists", lambda p: True)
    words = ["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/h", "--ro-bind-try", "/h/.m2", "/h/.m2", "--bind", "/h/p", "/h/p", "--ro-bind", "/e", "/h/.netrc",
             "--ro-bind", "/e", "/h/.m2/settings.xml", "--ro-bind", "/e", "/h/p/.env", "--ro-bind-try", "/h/p/.git/config", "/h/p/.git/config"]
    got = {str(p) for p in covers(words, {"/h/p/.git/config"}, {"/h/.m2/new", "/h/.ssh/new"})}
    assert got == {"/h", "/h/.m2/settings.xml", "/h/p/.env", "/h/p/.git/config", "/h/.m2/new"}
