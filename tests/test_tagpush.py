"""A push that sends a tag always asks: it can publish a release."""
import os
import subprocess
import time
from pathlib import Path

import pytest

from mentat import agent, approvals, signin, tagpush
from mentat.access import Access
from test_signin import git, place, real, run  # noqa: F401 (place is a fixture)

PUBLISH = "pushes a tag, which can publish a release"


@pytest.fixture
def repo(tmp_path):
    """A project with a branch and a tag, and `git push` always allowed in it."""
    proj = tmp_path / "proj"
    proj.mkdir()
    for args in (["init", "-q", "-b", "fix"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["remote", "add", "origin", "git@git.corp:me/app.git"], ["tag", "nightly"], ["branch", "topic"], ["branch", "3.12"]):
        git(proj, *args)
    ui = agent.TerminalUI(allow=["git push", "cd", "gh"], color=False)
    ui.access = Access(proj, home=tmp_path / "home")
    ui.access.add_command_rule("prefix", "git push")
    return ui


def asks(ui, command):
    """The reason, when every mode asks: Edit with an always-allow, Auto's widest preset, Hands-off."""
    why = approvals.always_ask_reason(command, ui.access)
    allowed = approvals._auto_allowed(ui, command) or approvals.remembered(ui, command)
    ui.hands_off = [ui.access.root]
    free = approvals.hands_off_asks(ui, command)
    ui.hands_off = []
    assert not (why and allowed), command
    assert bool(why) == ("a tag" in free or "on GitHub" in free), (command, why, free)
    return why


@pytest.mark.parametrize("command", [
    "git push --tags", "git push origin --tag", "git push --follow-tags", "git push --fol origin fix", "git push origin fix '--tags'",
    "git push origin nightly", "git push origin fix nightly", "git push origin 'nightly'", "git push origin nightly:nightly", "git push origin fix:nightly", "git push origin nightly:other",
    "git push origin refs/tags/nightly", "git push origin tags/nightly", "git push origin HEAD:refs/tags/new", "git push origin tag nightly",
    "git push origin 'refs/*:refs/*'", "git push origin v1.2.3", "git push origin v7", "git push origin HEAD:1.0.0",
    "git tag new && git push origin new", "git tag -a new -m x; git push origin new", "T=nightly; git push origin $T", "cd . && git push origin nightly",
    "bash -c 'git push origin nightly'", "git push origin nightl?", "git push origin nightl[y]", "git push origin {nightly,fix}", "git pu\\sh origin nightly", "env -i git push origin nightly",
    "uv run git push origin nightly", "git send-pack git@git.corp:me/app.git nightly", 'echo "$(git push origin nightly)"', "T=fix; read T <f; git push origin $T", "git push -o a -o b origin nightly",
    "git -c push.default=upstream -c branch.fix.merge=refs/tags/v9 push", "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=push.followTags git push", "T=night; T+=ly; git push origin $T", "T=fix; . ./vars.sh; git push origin $T",
    "p=push; git $p origin nightly", "g=git; $g push origin nightly", "sudo -u git git push origin nightly", "/usr/bin/gh api repos/me/x/releases -f tag_name=v1", "gh api repos/me/x/git/refs -f ref=$R", "gh api repos/me/x/git/refs -f sha=1 -F ref=@r.txt", "git tag | xargs git push origin", "git push origin $(git describe)",
    "git -c push.followTags=true push", "git config push.followTags true && git push", "git -c remote.origin.push=refs/tags/nightly push",
    "gh release create v1 a.zip", "gh release -R me/x upload v1 a.zip", "gh release edit v1 --draft=false", "gh api repos/me/x/releases -f tag_name=v1",
    "gh api -X POST /repos/me/x/git/refs -f ref=refs/tags/v1 -f sha=1", "curl -d '{}' https://api.github.com/repos/me/x/releases"])
def test_what_sends_a_tag_asks_in_every_mode(repo, command):
    assert asks(repo, command)


@pytest.mark.parametrize("command", [
    "git push", "git push -u origin HEAD", "git push origin fix", "git push origin fix:topic", "git push --no-follow-tags origin fix", "git push origin fix-v1.2", "git push origin release/1.2", "git push origin 3.12", "git push -u origin $(git branch --show-current)", "git commit -m \"$(cat a.txt)\" && git push",
    "git tag new && git push origin fix", "git fetch --tags", "gh release view v1", "gh release list", "gh release download v1", "gh api repos/me/x/releases", "curl -fsSL https://api.github.com/repos/me/x/releases/latest", "git commit -m 'push --tags' && git push"])
def test_a_push_of_branches_and_a_look_at_releases_ask_nothing_more(repo, command):
    assert not asks(repo, command)


@pytest.mark.parametrize("settings", [["push.followTags", "true"], ["remote.origin.push", "refs/tags/*:refs/tags/*"], ["remote.origin.push", "nightly"], ["remote.origin.mirror", "true"], ["branch.fix.merge", "refs/tags/v9"]])
def test_settings_that_send_tags_make_a_bare_push_ask(repo, settings):
    assert not asks(repo, "git push")
    git(repo.access.root, "config", *settings)
    assert asks(repo, "git push") == PUBLISH
    git(repo.access.root, "config", settings[0], {"push.followTags": "false", "remote.origin.mirror": "false"}.get(settings[0], "refs/heads/fix"))
    assert not asks(repo, "git push")


def test_the_push_is_judged_in_the_folder_it_runs_in(repo, tmp_path):
    other = repo.access.root / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    git(other, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"), git(other, "tag", "beta")
    assert asks(repo, "git -C other push origin beta") and asks(repo, "cd other && git push origin beta")
    assert not asks(repo, "git push origin beta")
    repo.access.runs_in = other                                         # a worktree that the command runs in
    assert approvals.always_ask_reason("git push origin beta", repo.access) == PUBLISH


@real
def test_beside_the_sandbox_no_tag_gets_the_sign_in(place):  # noqa: F811
    p = place.proj
    git(p, "tag", "nightly")
    for c in ("git push origin nightly", "git push --tags", "git push --follow-tags", "git push origin HEAD:refs/tags/x"):
        assert signin.beside(c, [p], p, place.access) is None, c
    # a tag that a step before the push makes, under a name that no one has seen
    (p / "build.sh").write_text("git tag mentat/z; git commit -q --allow-empty -m z\n")
    code, out = run(place, "sh build.sh && git push origin mentat/z")
    assert code and "refs/heads/mentat/z" in out and git(place.server, "tag") == ""
    assert run(place, "git push origin mentat/x:mentat/new")[0] == 0 and run(place, "git push -u origin mentat/x")[0] == 0
    assert "mentat/new" in git(place.server, "branch") and git(p, "rev-parse", "--abbrev-ref", "@{u}") == "origin/mentat/x"
    (p / "head.sh").write_text("git switch -q -c mentat/late; git update-ref refs/tags/HEAD HEAD\n")
    assert (got := run(place, "sh head.sh && git push -u origin HEAD"))[0] == 0, got
    assert git(place.server, "tag") == "" and "mentat/late" in git(place.server, "branch")
    (p / "moved.sh").write_text("git tag v9.9.9; git symbolic-ref HEAD refs/tags/v9.9.9\n")
    run(place, "sh moved.sh && git push origin HEAD")
    assert git(place.server, "tag") == ""
    git(p, "symbolic-ref", "HEAD", "refs/heads/mentat/late"), git(p, "update-ref", "-d", "refs/tags/HEAD"), git(p, "switch", "-q", "--detach")
    assert run(place, "git push origin HEAD")[0] and git(place.server, "tag") == ""
    git(p, "switch", "-q", "mentat/x"), git(p, "tag", "-a", "-m", "x", "annotated")
    (p / "on.sh").write_text("git config push.followTags true\n")
    run(place, "sh on.sh && git push origin HEAD")
    assert git(place.server, "tag") == ""


@pytest.mark.parametrize("program, args, stops", [
    ("git", "push --tags", True), ("git", "push origin refs/tags/v1", True), ("git", "push origin tag v1", True), ("git", "push --follow-tags", True), ("git", "push origin fix", False),
    ("gh", "release create v1", True), ("gh", "release -R me/x edit v1", True), ("gh", "release view v1", False), ("gh", "release delete v1", True)])
def test_the_guard_in_the_sandbox_stops_it_too(tmp_path, program, args, stops):
    fake = tmp_path / program
    fake.write_text("#!/bin/sh\necho ran\n"), fake.chmod(0o755)
    log = tmp_path / "log"
    r = subprocess.run([Path(approvals.__file__).parent / "guard" / program, *args.split()], capture_output=True, text=True,
                       env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "MENTAT_GUARD_LOG": str(log)})
    assert (r.returncode == 77) is stops and ("ran" in r.stdout) is not stops
    assert not stops or any(x in log.read_text() for x in ("pushes a tag", "publishes or changes a release on GitHub", "deletes a release on GitHub"))


def test_a_push_names_branches_only():
    assert tagpush.only_branches(["push", "-u", "origin", "a", "HEAD", "b:c", "HEAD:refs/heads/d", "refs/heads/e"]) == [
        "push", "-u", "origin", "refs/heads/a", tagpush.HEAD, "b:refs/heads/c", "HEAD:refs/heads/d", "refs/heads/e"]


def test_a_long_command_is_judged_quickly(repo):
    start = time.monotonic()
    for word in ("gh api ", "curl -d ", "git push ", "repos/a/b/releases "):
        approvals.push_overwrites(word * 1000)
    for word in ("$(a) ", "git ", "`a` "):
        approvals.always_ask_reason("git push " + word * 1000, repo.access)
    assert time.monotonic() - start < 10


def test_on_another_computer_a_version_name_asks():
    assert approvals.always_ask_reason("git push origin v1.2.3") == PUBLISH and not approvals.always_ask_reason("git push origin main")
