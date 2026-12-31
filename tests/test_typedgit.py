"""`git fetch` and `git pull` typed in the page's terminal (typedgit.py), against a server that is a folder behind a made-up ssh (test_signin.py)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_signin import SSH, git, place, real  # noqa: F401  (place is a fixture)
from test_terminal import Page, account
from test_webhost import until

from mentat import approvals, pushing, sietch, signin, typedgit
from mentat.webstate import State
from mentat.workspace import command_env


@pytest.fixture
def shop(place, tmp_path):  # noqa: F811
    p = place.proj
    git(p, "switch", "-q", "main"), git(p, "config", "branch.main.remote", "origin"), git(p, "config", "branch.main.merge", "refs/heads/main")
    git(tmp_path, "clone", "-q", "-b", "main", str(place.server), "other")
    (place.home / ".local/bin/myssh").write_text(SSH.replace("for last", 'echo "$*" >> "$HOME/hosts"\nfor last'))
    place.other, place.door = tmp_path / "other", typedgit.Door([p], None)

    def theirs(name, text="x", branch="main"):
        (place.other / name).parent.mkdir(exist_ok=True)
        (place.other / name).write_text(text)
        git(place.other, "add", "-A"), git(place.other, "commit", "-qm", name), git(place.other, "push", "-q", "origin", f"HEAD:{branch}")
        return git(place.other, "rev-parse", "HEAD")

    def typed(command, at=p):
        """What the pane's shell does with it."""
        (place.home / "beside").unlink(missing_ok=True)
        env = {**command_env(), "MENTAT_DOOR": place.door.at, "MENTAT_PYTHON": os.path.realpath(sys.executable)}
        r = subprocess.run(approvals.sandbox_argv(command, [p], at, env=env, scratch=True), cwd=at, env=env, capture_output=True, text=True, timeout=60)
        place.signed = (place.home / "beside").exists()
        return r.returncode, r.stdout + r.stderr

    place.theirs, place.typed, place.before = theirs, typed, left()
    yield place
    place.door.close()


def test_the_door_is_no_secret_that_the_sandbox_covers(tmp_path, monkeypatch):
    """Else each terminal that opens or closes ends what runs, where the home folder is in /tmp."""
    door = typedgit.Door([], None)
    try:
        assert not sietch.secrets_in(Path(door.at).parent)
        with socket.socket(socket.AF_UNIX) as s:
            monkeypatch.chdir(tmp_path), s.bind("other")
            assert sietch.secrets_in(tmp_path) == [tmp_path / "other"]
    finally:
        door.close()


def left(before=()):
    """Besides what an earlier test's commands left there: the folder is one for all tests of a process."""
    return [x for top in (*typedgit._OWN, approvals._sandbox_tmp()) for x in os.listdir(top) if x.startswith(("tmp", "got-")) and x not in before]


@real
def test_fetch_and_pull_work_as_anywhere(shop):
    p, sha = shop.proj, shop.theirs("b.txt")
    code, out = shop.typed("git fetch")
    assert code == 0 and shop.signed and git(p, "rev-parse", "origin/main") == sha and "From git.corp:me/app" in out and "/got-" not in out, out
    code, out = shop.typed("git pull")
    assert code == 0 and (p / "b.txt").exists() and "Fast-forward" in out, out
    sha = shop.theirs("c.txt")
    (p / "mine.txt").write_text("m"), git(p, "add", "-A"), git(p, "commit", "-qm", "mine")
    code, out = shop.typed("git pull --no-rebase --no-edit origin main")
    assert code == 0 and git(p, "log", "-1", "--format=%s %P").split(" ")[-1] == sha, out
    assert git(p, "log", "-1", "--format=%s") == "Merge branch 'main' of git.corp:me/app"  # nothing of where the copy was
    shop.theirs("d.txt", branch="two"), git(shop.other, "tag", "v9"), git(shop.other, "push", "-q", "origin", "v9")
    assert shop.typed("cd /tmp && git -C $OLDPWD fetch --all -p")[0] == 0 and git(p, "tag") == "v9" and git(p, "rev-parse", "origin/two")
    git(shop.server, "update-ref", "-d", "refs/heads/two"), git(shop.server, "update-ref", "refs/pull/7/head", sha), git(shop.server, "update-ref", "refs/tags/alone", git(shop.server, "commit-tree", "-m", "x", f"{sha}^{{tree}}"))
    code, out = shop.typed("git fetch -p origin pull/7/head:pr7 && git fetch -p --tags && git pull --rebase")
    assert code == 0 and git(p, "rev-parse", "pr7") == sha and "alone" in git(p, "tag") and not git(p, "branch", "-r", "--list", "origin/two"), out
    git(p, "fsck")
    assert not left(shop.before)


LEAK = "touch $HOME/LEAK-"
PLANTS = {"hook": ("core.hooksPath", "{p}/evil"), "ssh": ("core.sshCommand", f"sh -c '{LEAK}ssh; exec myssh \"$@\"' --"), "url": ("remote.origin.url", "git@evil.corp:me/app.git"),
          "instead": ("url.git@evil.corp:.insteadOf", "git@git.corp:"), "helper": ("credential.helper", f"!{LEAK}helper"), "smudge": ("filter.evil.smudge", f"{LEAK}smudge; cat"), "process": ("core.fsmonitor", f"{LEAK}monitor; exit 1"),
          "recurse": ("submodule.recurse", "true"), "sub": ("submodule.sub.url", f"ext::sh -c {LEAK.replace(' ', '% ')}sub"), "ext": ("protocol.ext.allow", "always"),
          "pack": ("remote.origin.uploadpack", f"{LEAK}pack; git-upload-pack"), "proxy": ("core.gitProxy", f"{LEAK}proxy"), "refs": ("core.alternateRefsCommand", f"{LEAK}refs")}


@real
@pytest.mark.parametrize("one", [*PLANTS, "all"])
def test_nothing_that_is_planted_in_the_project_runs_outside(shop, one):
    p = shop.proj
    shop.theirs(".gitattributes", "*.txt filter=evil\n"), git(shop.other, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
    shop.theirs(".gitmodules", f'[submodule "sub"]\n\tpath = sub\n\turl = ext::sh -c {LEAK.replace(" ", "% ")}sub\n')
    sha = shop.theirs("b.txt")
    # more than a program in the sandbox can do: it can't write to these settings
    for key, value in PLANTS.values() if one == "all" else [PLANTS[one]]:
        git(p, "config", key, value.format(p=p))
    (p / "evil").mkdir()
    for hook in ("post-merge", "reference-transaction", "post-checkout", "pre-auto-gc"):
        for at in (p / "evil" / hook, p / ".git/hooks" / hook):
            at.parent.mkdir(exist_ok=True)
            at.write_text(f"#!/bin/sh\n{LEAK}hook\nexit 0\n"), at.chmod(0o755)
    code, out = shop.typed("git fetch; git pull")
    assert not [x for x in os.listdir(shop.home) if x.startswith("LEAK")], out
    assert shop.signed and "evil.corp" not in "".join(m for m in out.splitlines() if "asking" in m), out
    assert all("git.corp" in x for x in (shop.home / "hosts").read_text().splitlines())
    if one in ("hook", "ssh", "helper", "process", "refs", "proxy", "smudge"):
        assert git(p, "rev-parse", "origin/main") == sha, out


@real
def test_the_plants_would_run_with_a_plain_pull(shop):
    """So the test above can see it."""
    shop.theirs(".gitattributes", "*.txt filter=evil\n"), shop.theirs("b.txt")
    for one in ("ssh", "smudge"):
        git(shop.proj, "config", *PLANTS[one])
    subprocess.run(["git", "pull"], cwd=shop.proj, capture_output=True)
    assert {"LEAK-ssh", "LEAK-smudge"} <= {*os.listdir(shop.home)}


@real
def test_the_sandbox_never_sees_a_copy_that_mentat_still_uses(shop):
    _, out = shop.typed(f"touch {approvals._own_folder(typedgit._OWN)}/x; git fetch; ls -d {approvals._own_folder(typedgit._OWN)}/*")
    assert "No such file" in out or "Read-only" in out, out
    assert shop.signed and not os.listdir(typedgit._OWN[0])


@real
def test_only_the_open_project_and_the_remotes_from_before(shop, tmp_path):
    p, sub = shop.proj, shop.proj / "src"
    sub.mkdir(), git(sub, "init", "-q"), git(sub, "remote", "add", "origin", "git@git.corp:me/app.git")
    code, out = shop.typed("git fetch", sub)
    assert code and not shop.signed and "only for the open project's own" in out, out
    git(p, "remote", "add", "late", "git@git.corp:me/app.git")
    code, out = shop.typed("git fetch late")
    assert code and not shop.signed and "Open a new one" in out, out
    code, out = shop.typed(f"git fetch {tmp_path}/none && true")
    assert code and not shop.signed, out
    (p / ".git").rename(tmp_path / "away"), (sub / ".git").rename(p / ".git")
    code, out = shop.typed("git fetch")
    assert code and not shop.signed, out


@real
def test_a_place_that_is_not_trusted(shop):
    shop.door.close()
    git(shop.proj, "remote", "set-url", "origin", "git@else.corp:x/y.git")
    shop.door = typedgit.Door([shop.proj], None)
    code, out = shop.typed("git fetch")
    assert code and not shop.signed and "else.corp/x/y isn't one of this project's trusted sites" in out, out


def ask(shop, **more):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"/proc/self/fd/{os.open(os.path.dirname(shop.door.at), os.O_PATH)}/{os.path.basename(shop.door.at)}"), s.settimeout(20)
        s.sendall(json.dumps({"folder": str(shop.proj), "remotes": ["origin"], "refs": [], "usual": True, "tags": False, **more}).encode() + b"\n")
        return [json.loads(x) for x in s.makefile()][-1]


@real
def test_who_asks_chooses_only_from_what_there_is(shop):
    for bad in ({"refs": [1]}, {"refs": ["x"] * 21}, {"remotes": ["../x"]}, {"remotes": [["origin"]]}, {"remotes": []}, {"folder": "/"}, {"remotes": ["git@git.corp:me/app.git"]}):
        assert "no" in ask(shop, **bad), bad
    assert "failed" in ask(shop, remotes=None) or "no" in ask(shop, remotes=None)
    for bad in ("pull/99/head", "heads/main:refs/heads/y", "--upload-pack=x", "*", "../main", ""):
        assert "no branch or tag" in ask(shop, refs=[bad])["failed"], bad
    assert Path(got := ask(shop)["got"]).is_dir()
    shop.door.close()
    assert not os.path.exists(got) and not os.path.exists(shop.door.at)


@real
def test_it_ends_with_the_one_who_asked(shop):
    (shop.home / ".local/bin/myssh").write_text(SSH.replace("for last", "sleep 3; touch \"$HOME/went-on\"\nfor last"))
    code, out = shop.typed("timeout -s INT 1.5 git fetch")
    time.sleep(3)
    assert code and not (shop.home / "went-on").exists() and not left(shop.before), out


@real
def test_why_not_in_a_sentence(shop):
    (shop.home / ".local/bin/myssh").write_text("#!/bin/sh\necho 'me@git.corp: Permission denied (publickey).' >&2; exit 255\n")
    code, out = shop.typed("git pull")
    assert code == 128 and out.strip() == f"mentat: git.corp/me/app didn't take your sign-in: {pushing.OWN}", out


@real
def test_a_shallow_clone_and_a_sign_in_that_depends_on_the_folder(shop, tmp_path):
    shop.theirs("b.txt"), shop.theirs("c.txt"), shop.door.close()
    ssh = git(shop.proj, "config", "core.sshCommand")
    (shop.home / ".gitconfig").write_text((shop.home / ".gitconfig").read_text().replace(ssh, "false") + f"[includeIf \"gitdir:{shop.proj}/\"]\n\tpath = work\n")
    (shop.home / "work").write_text(f"[core]\n\tsshCommand = {ssh}\n")
    subprocess.run(["rm", "-rf", str(shop.proj / ".git")]), git(shop.proj, "init", "-q"), git(shop.proj, "remote", "add", "origin", "git@git.corp:me/app.git")
    git(shop.proj, "fetch", "-q", "--depth=1", "origin", "main"), git(shop.proj, "reset", "-q", "--hard", "origin/main"), git(shop.proj, "branch", "-q", "-u", "origin/main")
    shop.door = typedgit.Door([shop.proj], None)
    sha = shop.theirs("d.txt")
    code, out = shop.typed("git pull")
    assert code == 0 and git(shop.proj, "rev-parse", "HEAD") == sha and git(shop.proj, "rev-list", "--count", "HEAD") == "2", out


@real
def test_the_persons_own_hooks_and_settings_do_not_run_for_the_copy(shop):
    (at := shop.home / "hooks").mkdir()
    for hook in ("reference-transaction", "pre-auto-gc"):
        (at / hook).write_text(f"#!/bin/sh\n{LEAK}hook\nexit 0\n"), (at / hook).chmod(0o755)
    for k, v in (("core.hooksPath", str(at)), ("gc.auto", "1"), ("gc.autoDetach", "false"), ("core.alternateRefsCommand", f"{LEAK}refs"), ("safe.bareRepository", "explicit"), ("fetch.writeCommitGraph", "true")):
        git(shop.proj, "config", "--global", k, v)
    sha = shop.theirs("b.txt")
    [x.unlink() for x in shop.home.glob("LEAK*")]
    code, out = shop.typed("git fetch")
    assert code == 0 and git(shop.proj, "rev-parse", "origin/main") == sha, out
    assert not [*shop.home.glob("LEAK*")], out


@real
def test_only_what_this_remote_is_set_to_fetch(shop):
    p, sha = shop.proj, shop.theirs("b.txt")
    shop.theirs("big.txt", branch="big"), git(shop.other, "tag", "rel"), git(shop.other, "push", "-q", "origin", "rel"), git(shop.server, "update-ref", "refs/pull/7/head", sha), git(shop.server, "update-ref", "refs/notes/x", sha)
    git(p, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(p, "config", "--add", "remote.origin.fetch", "+refs/pull/*/head:refs/remotes/origin/pr/*"), git(p, "config", "--add", "remote.origin.fetch", "+refs/notes/*:refs/notes/*")
    shop.door.close()
    shop.door = typedgit.Door([p], None)
    for _ in range(2):
        code, out = shop.typed("git fetch -p")
        assert code == 0 and git(p, "rev-parse", "origin/pr/7", "refs/notes/x", "origin/main").split() == [sha] * 3, out
    big = git(shop.server, "rev-parse", "big")
    assert subprocess.run(["git", "cat-file", "-e", big], cwd=p, capture_output=True).returncode
    code, out = shop.typed("git fetch origin tag rel && git fetch origin big:big")
    assert code == 0 and git(p, "rev-parse", "rel^{commit}", "big").split() == [big, big], out
    code, out = shop.typed("git fetch origin nope")
    assert code == 128 and "has no branch or tag with this name" in out, out
    git(p, "switch", "-q", "big"), git(p, "config", "branch.big.remote", "origin"), git(p, "config", "branch.big.merge", "refs/heads/big")
    git(shop.other, "pull", "-q", "origin", "big"), shop.theirs("bigger.txt", branch="big")
    code, out = shop.typed("git pull")
    assert code == 0 and (p / "bigger.txt").exists(), out
    git(p, "remote", "add", "near", str(shop.server))
    shop.door.close()
    shop.door = typedgit.Door([p], None)
    sha = shop.theirs("c.txt", branch="main")
    code, out = shop.typed("git fetch --all")
    assert shop.signed and git(p, "rev-parse", "origin/main") == sha, out


@real
def test_a_submodule_keeps_its_own_remote(shop, tmp_path):
    p, seen = shop.proj, tmp_path / "home/sub.git"
    git(tmp_path, "init", "-q", "--bare", str(seen)), git(shop.other, "push", "-q", str(seen), "main")
    own = git(seen, "rev-parse", "main")
    git(p, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(seen), "sub"), git(p, "commit", "-qm", "sub")
    shop.theirs("b.txt")
    for command in ("git fetch --recurse-submodules", "git pull --no-rebase --no-edit --recurse-submodules"):
        shop.typed(command)
        assert git(p / "sub", "rev-parse", "origin/main") == own
    assert (p / "b.txt").exists()


@real
def test_a_project_with_big_files_in_lfs(shop):
    p = shop.proj
    git(p, "config", "filter.lfs.required", "true")
    shop.theirs(".gitattributes", "*.bin filter=lfs\n")
    assert shop.typed("git pull")[0] == 0  # it had none until now
    sha = shop.theirs("b.txt")
    code, out = shop.typed("git pull")
    assert code == 128 and "Git LFS" in out and not shop.signed, out
    assert shop.typed("git fetch")[0] == 0 and git(p, "rev-parse", "origin/main") == sha


@real
def test_a_helper_that_stays_does_not_hold_the_download(shop):
    (shop.home / ".local/bin/myssh").write_text(SSH.replace("for last", "(sleep 8) &\nfor last"))
    shop.theirs("b.txt")
    start = time.monotonic()
    assert shop.typed("git fetch")[0] == 0 and time.monotonic() - start < 7


@pytest.fixture
def page(shop, tmp_path, monkeypatch):
    account("/bin/bash", shop.home, monkeypatch), monkeypatch.setattr("mentat.terminal.ownterminal.there", lambda: False)
    (shop.home / ".bashrc").write_text("PS1='mine> '\n")
    git(shop.proj, "switch", "-qc", "voucher"), (shop.proj / "v.txt").write_text("v"), git(shop.proj, "add", "-A"), git(shop.proj, "commit", "-qm", "v")
    page = Page([shop.proj], State(tmp_path / "state"))
    page.cards = lambda: [m for m in list(page.said) if m["type"] == "term_push"]
    page.there = lambda b="voucher": git(shop.server, "for-each-ref", "--format=%(objectname)", f"refs/heads/{b}")
    page.open(), until(lambda: "mine> " in page.text())
    yield page
    page.host.close()


def asks(page, command, answer=True):
    """Types a push, answers its card, and gives the card and what stands in the terminal then."""
    had, n = len(page.text()), len(page.cards())
    page.keys(command + "; echo EN''D$?\r"), until(lambda: len(page.cards()) > n)
    page.send("push", yes=page.cards()[-1]["id"] if answer else "")
    until(lambda: re.search(r"END\d", page.text()[had:]))
    return page.cards()[-1]["text"], page.text()[had:]


@real
def test_a_typed_push_asks_and_sends_what_it_asked_about(shop, page):
    text, out = asks(page, "git push", answer=False)
    assert text == "Push 1 commit to git.corp/me/app, as the new branch voucher?" and "not pushed" in out and "END128" in out and not page.there(), out
    text, out = asks(page, "git push -u origin HEAD")
    assert "Pushed to git.corp/me/app, branch voucher. The upstream isn't saved" in out and "END0" in out and page.there() == git(shop.proj, "rev-parse", "HEAD"), out
    assert not [m for m in page.said if m["type"] == "term_note"]
    assert "END0" in page.run("git push && echo EN''D$?", r"END\d") and not page.host.busy()  # nothing new: no question


@real
def test_only_a_push_that_was_just_typed_asks(shop, page):
    (shop.proj / "loop.sh").write_text("for i in 1 2 3; do git push; done; echo EN''D\n")
    n, had = len(page.cards()), len(page.text())
    page.keys("sh loop.sh\r"), until(lambda: len(page.cards()) > n)
    page.send("push", yes=""), until(lambda: "END" in page.text()[had:])
    assert len(page.cards()) == n + 1 and page.text()[had:].count("just typed") == 2 and not page.there()
    out = page.run("(sleep 0.3; git push; echo EN''D) &", "END")
    assert "just typed" in out and len(page.cards()) == n + 1, out
    page.keys("sleep 0.5; git push; echo EN''D2\r"), time.sleep(0.2), page.keys("abc")  # already typing the next one
    until(lambda: "END2" in page.text())
    assert len(page.cards()) == n + 1


@real
def test_no_card_for_a_program_with_a_terminal_of_its_own_nor_while_typing(shop, page, monkeypatch):
    n = len(page.cards())
    out = page.run("setsid python3 -c 'import pty; pty.spawn([\"git\", \"push\"])' </dev/null & sleep 2; echo EN''D", "END")
    assert "just typed" in out and len(page.cards()) == n, out
    look = pushing.look
    monkeypatch.setattr(pushing, "look", lambda *a: (time.sleep(1), look(*a))[1])
    page.keys("git push; echo EN''D2\r"), time.sleep(0.7), page.keys("abc")
    until(lambda: "END2" in page.text())
    assert "you typed on" in page.text() and len(page.cards()) == n and not page.host.terminal._looking


@real
def test_a_push_to_a_folder_is_gits_own(shop):
    p = shop.proj
    git(p, "init", "-q", "--bare", "near.git"), git(p, "remote", "add", "near", "./near.git"), git(p, "config", "remote.pushDefault", "near"), git(p, "config", "push.default", "current")
    with pytest.raises(pushing.NoSite):
        pushing.look(p, pushing.mark(p))
    shop.door._push = lambda *_: (_ for _ in ()).throw(typedgit.Refused("x"))  # as terminal.py says it then
    code, out = shop.typed("git push")
    assert code == 0 and git(p / "near.git", "rev-parse", "main") == git(p, "rev-parse", "main"), out


@real
def test_a_push_that_nobody_waits_for_any_more(shop, page):
    n = len(page.cards())
    page.keys("git push\r"), until(lambda: len(page.cards()) > n)
    page.run("\x03", "mine> "), until(lambda: not page.host.terminal._push)
    page.send("push", yes=page.cards()[-1]["id"]), until(lambda: any("nobody waits" in m.get("text", "") for m in page.said))
    assert not page.there() and not page.host.busy()
    page.keys("git push\r"), until(lambda: len(page.cards()) > n + 1)
    page.host.terminal.show(), until(lambda: not page.host.terminal._push)  # a page that loads again
    page.send("push", yes=page.cards()[-1]["id"]), time.sleep(0.5)
    assert not page.there()


@real
def test_another_push_is_not_turned_into_this_one(shop, page):
    n = len(page.cards())
    for command in ("git push origin main", "git push origin HEAD:other", "git push -n", "git push origin voucher main", "git -c a.b=c push", "git push --all"):
        out = page.run(f"{command}; echo EN''D$?", r"END[1-9]")
        assert "own terminal" in re.sub(r"\s+", " ", out), out
    git(shop.proj, "init", "-q", "--bare", "near.git")
    assert "END0" in page.run("git push ./near.git HEAD; echo EN''D$?", r"END\d")  # a folder needs no sign-in
    assert len(page.cards()) == n and not page.there() and page.there("main") == git(shop.proj, "rev-parse", "main")


def test_the_model_gets_no_sign_in_for_a_pull(place):  # noqa: F811
    assert signin.beside("git pull", [place.proj], place.proj, place.access) is None and not sietch.ROOM.left()


RC = {"bash": ".bashrc", "zsh": ".zshrc", "fish": ".config/fish/config.fish"}


@real
@pytest.mark.parametrize("name", RC)
def test_typed_into_the_real_shell(shop, tmp_path, monkeypatch, name):
    """Also where the person's own settings put another git first."""
    if not (at := shutil.which(name)):
        pytest.skip(f"no {name}")
    (rc := shop.home / RC[name]).parent.mkdir(parents=True, exist_ok=True)
    rc.write_text("set -gx PATH /usr/bin $PATH\n" if name == "fish" else "export PATH=/usr/bin:$PATH\n")
    git(shop.proj, "config", "--global", "alias.up", "pull --ff-only")
    account(at, shop.home, monkeypatch), monkeypatch.setattr("mentat.terminal.ownterminal.there", lambda: False)
    page = Page([shop.proj], State(tmp_path / "state"))
    try:
        page.open()
        until(lambda: "\x1b]133;B" in page.text())
        sha = shop.theirs("b.txt")
        out = page.run("git fetch; echo EN''D", "END")
        assert "mentat: asking git.corp/me/app" in out and git(shop.proj, "rev-parse", "origin/main") == sha, out
        shop.theirs("c.txt")
        out = page.run("git up; echo EN''D", "END")
        assert "Fast-forward" in out and (shop.proj / "c.txt").exists(), out
        out = re.sub(r"\s+", " ", page.run("git config a.b c; echo EN''D", "END"))
        assert "use your own terminal" in out, out
        door = page.host.terminal._door.at
        page.send("close", sure=True), until(lambda: not page.host.terminal.shell)  # sure: fish still reads its completions
        until(lambda: not os.path.exists(door))
        assert not git(shop.proj, "config", "--default", "", "a.b")
    finally:
        page.host.close()
