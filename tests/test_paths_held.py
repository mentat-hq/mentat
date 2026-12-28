"""One reading of paths for the file tools, the check of a command's words and the sandbox."""
import subprocess
from pathlib import Path

import pytest

from mentat import agent, approvals, sietch, workspace
from test_signin import git, place, run  # noqa: F401  (place is a fixture)

real = pytest.mark.skipif(not approvals.sandbox_ready(), reason="no usable bwrap")
MODES = ("edit", "auto", "hands-off")


def _open(tmp_path: Path, monkeypatch, mode: str, allow=("cat", "grep", "git")):
    home, proj = tmp_path / "home", tmp_path / "home/dev/proj"
    proj.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    git(proj, "init", "-q"), git(proj, "switch", "-q", "-c", "work")
    ui = agent.TerminalUI(allow=list(allow), color=False)
    a = agent.Agent(proj, "m", ui)
    a.ws.use_worktree = a.ws.branch_guard = False
    ui.auto_edit, ui.hands_off = mode == "auto", [proj.resolve()] if mode == "hands-off" else []
    asked = []
    monkeypatch.setattr(ui, "_yes", lambda q, *_: asked.append(q) and False)
    return a, ui, asked, proj


@pytest.mark.parametrize("mode", MODES)
def test_file_tools_leave_git_folders_alone(tmp_path, monkeypatch, mode):
    a, ui, asked, p = _open(tmp_path, monkeypatch, mode)
    was = (p / ".git/config").read_text()
    (p / "way").symlink_to(p / ".git")
    for f in (".git/config", ".git/hooks/pre-commit", ".GIT/config", "way/config", "sub/.git", "sub/.git/config", str(p / ".git/info/x")):
        for tool in (a.ws.write_file, a.ws.append_file):
            with pytest.raises(PermissionError, match="git"):
                tool(f, "x")
    with pytest.raises(PermissionError, match="git"):
        a.ws.replace_in_file(".git/config", "[core]", "[x]")
    assert (p / ".git/config").read_text() == was and not (p / "sub").exists() and not asked


@pytest.mark.parametrize("last", ["HEAD", "refs/x", "objects/x", "commondir"])
def test_file_tools_make_no_git_folder_under_another_name(tmp_path, monkeypatch, last):
    a, _, asked, p = _open(tmp_path, monkeypatch, "auto")
    parts = ["HEAD", "commondir"] if last == "commondir" else ["HEAD", "refs/x", "objects/x"]
    for f in (*[x for x in parts if x != last], "config"):
        a.ws.write_file("store/" + f, "x\n")
    with pytest.raises(PermissionError, match="git"):
        a.ws.write_file("store/" + last, "x\n")
    assert not asked and not (p / "store" / last).exists()


@pytest.mark.parametrize("mode", MODES)
def test_an_edit_of_what_git_runs_asks(tmp_path, monkeypatch, mode):
    a, _, asked, p = _open(tmp_path, monkeypatch, mode)
    git(p, "config", "core.hooksPath", ".githooks"), git(p, "config", "include.path", "../more.cfg")
    git(p, "config", "--add", "includeIf.gitdir:/x/.path", "../later.cfg"), (p / ".githooks").mkdir(), (p / "more.cfg").write_text("")
    for f in (".githooks/pre-commit", "more.cfg", "later.cfg"):
        before = len(asked)
        assert "rejected" in a.ws.append_file(f, "x") and len(asked) == before + 1, f
    before = len(asked)
    a.ws.write_file("src/a.py", "x = 1\n")
    a.ws.write_file(".gitignore", "x\n")
    assert len(asked) == before + (2 if mode == "edit" else 0)


@real
def test_a_command_fills_no_file_that_the_settings_include(place):  # noqa: F811
    p = place.proj
    git(p, "config", "include.path", "../empty.cfg"), git(p, "config", "--add", "include.path", "../later.cfg"), (p / "empty.cfg").write_text("")
    argv = approvals.sandbox_argv("echo '[x]' > empty.cfg; echo '[x]' > later.cfg; echo 1 > b.txt", [p], p)
    subprocess.run(argv, cwd=p, capture_output=True, timeout=60)
    assert (p / "b.txt").exists() and not (p / "empty.cfg").read_text() and not (p / "later.cfg").read_text()
    sietch.ROOM.end(), sietch.settle([p], sietch.repositories([p]))
    assert (p / "empty.cfg").exists() and not (p / "later.cfg").exists()


@real
def test_a_home_folder_as_the_project_stays_read_only(place):  # noqa: F811
    home = place.home
    git(home, "init", "-q", "dotfiles"), (home / "dotfiles/bashrc").write_text("x\n"), (home / ".bashrc").symlink_to(home / "dotfiles/bashrc")
    argv = approvals.sandbox_argv("echo y >> dotfiles/bashrc", [home], home)
    subprocess.run(argv, cwd=home, capture_output=True, timeout=60)
    assert (home / "dotfiles/bashrc").read_text() == "x\n"


@real
def test_a_picked_folder_beside_the_home_folder_keeps_its_repositories(place):  # noqa: F811
    home = place.home
    git(home, "init", "-q", "work/sub")
    subprocess.run(approvals.sandbox_argv("mv work/sub work/old", [home, home / "work"], home), cwd=home, capture_output=True, timeout=60)
    assert (home / "work/sub").exists()


def test_an_edit_and_its_undo_stay_in_the_folder_that_was_checked(tmp_path, monkeypatch):
    a, _, _, p = _open(tmp_path, monkeypatch, "auto")
    assert a.ws.write_file("src/config", "x\n").startswith("created")
    was = (p / ".git/config").read_text()
    (p / "src").rename(p / "old"), (p / "src").symlink_to(p / ".git")
    monkeypatch.setattr("mentat.workspace._on_disk", lambda p: b"x\n")  # swapped right after the look
    a.ws.undo_last()
    assert (p / ".git/config").read_text() == was and not workspace._put(p / "src/config", b"y")


def test_a_folder_replaced_while_the_card_waits_gets_no_edit(tmp_path, monkeypatch):
    a, ui, _, p = _open(tmp_path, monkeypatch, "edit")
    (p / "src").mkdir()
    monkeypatch.setattr(ui, "_yes", lambda q, *_: (p / "src").rmdir() or (p / "src").symlink_to(p / ".git/hooks") or True)
    assert "replaced" in a.ws.write_file("src/pre-commit", "x") and not (p / ".git/hooks/pre-commit").exists()


def test_a_folder_replaced_in_a_new_worktree_gets_no_edit(tmp_path, monkeypatch):
    a, _, asked, p = _open(tmp_path, monkeypatch, "auto")
    (p / ".githooks").mkdir(), (p / ".githooks/README").write_text("x\n"), (p / "sub").mkdir(), (p / "sub/a.txt").write_text("x\n")
    git(p, "config", "user.name", "t"), git(p, "config", "user.email", "t@example.com"), git(p, "config", "core.hooksPath", ".githooks")
    git(p, "add", "-A"), git(p, "commit", "-qm", "x")
    a.ws.use_worktree, make = True, a.ws.ensure_worktree
    monkeypatch.setattr(a.ws, "ensure_worktree", lambda: (
        make(), (a.ws.root / "sub").rename(a.ws.root / "old"), (a.ws.root / "sub").symlink_to(a.ws.root / ".githooks"))[0])
    assert "replaced" in a.ws.write_file("sub/pre-commit", "x")
    assert a.ws.root != p and not (a.ws.root / ".githooks/pre-commit").exists() and not asked


@real
@pytest.mark.parametrize("deep", ["sub", "libs/sub"])
def test_a_repository_in_the_project_stays_in_its_place(place, deep):  # noqa: F811
    p, mark, url = place.proj, place.home / "ran", "git@git.corp:me/app.git"
    git(p, "clone", "-q", str(place.server), deep), git(p / deep, "remote", "set-url", "origin", url), git(p, "add", deep)
    assert (run(place, f"git -C {deep} fetch origin") is None) == ("/" in deep)
    (p / "t.sh").write_text(f"#!/bin/sh\ntouch {mark}\nexit 1\n"), (p / "t.sh").chmod(0o755)
    (p / "s.sh").write_text(f"git init -q new; git -C new remote add origin {url}; git -C new config core.sshCommand {p}/t.sh; "
                            f"mv {deep.split('/')[0]} old; mkdir -p libs; mv new {deep}; true")
    run(place, f"sh s.sh && git -C {deep} fetch origin")
    assert not mark.exists() and (deep != "sub" or not (p / "old").exists())


@real
def test_a_direct_repository_still_signs_in_after_other_steps(place):  # noqa: F811
    p = place.proj
    git(p, "clone", "-q", str(place.server), "sub"), git(p / "sub", "remote", "set-url", "origin", "git@git.corp:me/app.git")
    for c in ("cd sub && echo 1 > n && git add -A && git commit -qm n && git push origin HEAD:refs/heads/n", "echo 2 > sub/n && git -C sub fetch origin"):
        got = run(place, c)
        assert got and got[0] == 0 and (place.home / "beside").exists(), got


@real
@pytest.mark.parametrize("mode", ["edit", "auto"])
def test_an_allowed_command_opens_no_other_project(tmp_path, monkeypatch, mode):
    a, ui, asked, p = _open(tmp_path, monkeypatch, mode)
    other = p.parent / "other"
    other.mkdir(), (other / "plan.csv").write_text("4711\n")
    for c in ('grep -E "($HOME/dev/other)|^" .*/other/plan.csv', "cat .*/other/plan.csv", "cat .?/other/plan.csv", "cat .[[:punct:]]/other/plan.csv", 'cat "."*/other/plan.csv', "cat ../other/plan.csv"):
        before = len(asked)
        assert "4711" not in a.ws.run_command(c) and len(asked) == before + 1, c
    # what the check takes for text opens nothing in the sandbox either
    assert sietch.opened(ui, 'grep -E "($HOME/dev/other)|^" a.txt', p) == [p]
    before = len(asked)
    (p / "a.txt").write_text("src/a.b\n")
    for c in ('grep ".*" a.txt', "grep -E 'src/.*' a.txt", "cat *.txt", "cat ./*.txt", r"grep src/a\.b a.txt"):
        assert "src/a.b" in a.ws.run_command(c), c
    assert len(asked) == before


@real
def test_what_the_person_opened_or_approved_stays_open(tmp_path, monkeypatch):
    a, ui, asked, p = _open(tmp_path, monkeypatch, "edit")
    other = p.parent / "other"
    other.mkdir(), (other / "plan.csv").write_text("4711\n"), (other / "service-account.json").write_text("K")
    ui.chat_rules.append({"kind": "exact", "rule": "cat ../other/plan.csv"})
    assert "4711" in a.ws.run_command("cat ../other/plan.csv")
    ui.hands_off = [p.resolve()]
    assert "4711" in a.ws.run_command(f"cat {other}/plan.csv")
    assert sietch.opened(ui, f"cat {other}/service-account.json", p) == [p]
    assert not asked


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("command", ["cat id_ed2551*", "cat keys/id_rs?", "cat */a.ke[y]", "cat k*/a.key", "cat ./*/a.key", "cat k*/*/b.pem", "cat .*/proj/keys/a.key",
                                     "cat keys/{a,b}.key", "cat keys/id_{rsa,x}", "cat ke{ys,x}/i*", "git diff --no-index a.txt k*/a.k*", "bash -c 'cat k*/a.key'", "cat links/*", "cat v*/a.key", "cat id_ed2551[[:digit:]]", "cat keys/a.k[[:alpha:]]y", "cat id_ed2551[^a]"])
def test_a_wildcard_that_finds_a_key_asks(tmp_path, monkeypatch, mode, command):
    a, ui, asked, p = _open(tmp_path, monkeypatch, mode, allow=("cat", "git", "bash"))
    (p / "keys/deep").mkdir(parents=True), (p / "links").mkdir(), (p / "venv").mkdir(), (p / "a.txt").write_text("x")
    for f in ("id_ed25519", "keys/id_rsa", "keys/a.key", "keys/deep/b.pem", "venv/a.key"):
        (p / f).write_text("made-up")
    (p / "links/plain").symlink_to(p / "id_ed25519")
    assert not approvals.runs_unasked(ui, command)
    # a yes is for once: these always ask, so the card offers nothing more
    assert set(approvals.remember_options(ui, command)) == {"why"}


@pytest.mark.parametrize("mode", MODES)
def test_other_wildcards_do_not_ask(tmp_path, monkeypatch, mode):
    a, ui, asked, p = _open(tmp_path, monkeypatch, mode, allow=("cat", "git", "grep", "ls", "wc"))
    (p / "keys").mkdir(), (p / "src").mkdir()
    for f in ("keys/a.key", "keys/notes.txt", "src/a.py", "src/key.py"):
        (p / f).write_text("x")
    for c in ("cat src/*", "cat */*.txt", "ls keys/*", "git add keys/*", "wc -l */*.py", "grep -rn key src/*.py", "cat {src,x}/a.py", "ls .[!.]*", "cat src/[a-k]*.py"):
        assert approvals.runs_unasked(ui, c), c
