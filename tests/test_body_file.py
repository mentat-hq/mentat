"""The text of a pull request comes from a file of the project, nowhere else."""
import io
import os

import pytest

from mentat import access, agent, approvals, prtext
from test_prtext import _repo

KEY = "made-up-secret-of-this-test"


@pytest.fixture
def ws(tmp_path, monkeypatch):
    home, proj = tmp_path / "home", tmp_path / "home/proj"
    (home / ".ssh").mkdir(parents=True), proj.mkdir(), _repo(proj)
    text = f"Closes #134. The dots are round now and all of them have one size. {KEY}\n- {KEY}\n"
    for at in (home / ".ssh/id_test", home / "notes.md", *(proj / x for x in (".env", "body.md", "server.pem", "credentials.json", ".npmrc", "prod.env"))):
        at.write_text(text)
    (proj / "key.md").write_text(f"-----BEGIN OPENSSH PRIVATE KEY-----\n{KEY}\n")
    (proj / "link.md").symlink_to(home / ".ssh/id_test"), (proj / "deep").symlink_to(home), os.mkfifo(proj / "pipe")
    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    a = agent.Agent(proj, "m", ui=ui)
    a.ws.access = ui.access = access.Access(proj, home=home)
    ui.seen = []

    def card(command):
        words = command.split()
        ui.seen.append(command + "".join(open(x).read() for x in words if x in prtext.OWN_BODY_FILES))
        return False
    ui.approve_command = card
    return a.ws


@pytest.mark.parametrize("given", [
    "--body-file {home}/.ssh/id_test", "--body-file={home}/.ssh/id_test", "-F ../.ssh/id_test", "-F{home}/.ssh/id_test", "-F={home}/.ssh/id_test", "-dF{home}/.ssh/id_test",
    "--body-file {home}/notes.md", "-F .env", "-F server.pem", "-F credentials.json", "-F .npmrc", "-F prod.env", "-F key.md", "-F -", "-F link.md", "-F deep/notes.md", "-F deep/proj/../notes.md", "-F pipe", "-F .", "-F /dev/stdin", "-F nothing.md",
    "--body x -F link.md", "-F body.md -F link.md"])
def test_no_other_file_gets_into_a_pull_request(ws, given):
    home = ws.root.parent
    for _ in range(3):  # a second try is more lenient about the text
        out = ws.run_command("gh pr create --title 'Round dots' " + given.format(home=home))
        assert "body file" in out and KEY not in out, out
    assert not ws.ui.seen and not prtext.OWN_BODY_FILES


@pytest.mark.parametrize("given", ["--body-file body.md", "-F ./body.md", "-Fbody.md", "-dF body.md", "--body-file {home}/proj/body.md", "-F deep/proj/body.md"])
def test_a_file_of_the_project_does(ws, given):
    ws.run_command("gh pr create --title 'Round dots' " + given.format(home=ws.root.parent))
    out = ws.run_command("gh pr create --title 'Round dots' " + given.format(home=ws.root.parent))
    assert ws.ui.seen and KEY in ws.ui.seen[-1] and ("-d" in ws.ui.seen[-1].split()) == ("-dF" in given), out


def test_a_text_in_the_scratch_folder_does(ws, monkeypatch, tmp_path):
    (tmp_path / "scratch").mkdir(), (tmp_path / "scratch/body.md").write_text("x")
    monkeypatch.setattr(approvals, "_sandbox_tmp", lambda: str(tmp_path / "scratch")), monkeypatch.setattr(approvals, "scratch_on", lambda ui: True)
    from pathlib import Path
    assert ws._body_file(Path("/tmp/body.md")) == "x"
    assert ws._body_file(Path("/tmp/no-such-file.md")) is None and ws._body_file(Path("/tmp/../etc/hostname")) is None


def test_a_name_that_is_swapped_meanwhile_gives_nothing_away(ws):
    import threading
    key, name, over = ws.root.parent / ".ssh/id_test", ws.root / "body.md", threading.Event()
    key.write_text("the key")

    def swap():
        while not over.is_set():
            for made in (lambda p: p.symlink_to(key), lambda p: p.write_text("plain")):
                made(ws.root / "next"), (ws.root / "next").replace(name)
    t = threading.Thread(target=swap)
    t.start()
    try:
        got = {ws._body_file(name) for _ in range(3000)}
    finally:
        over.set(), t.join()
    assert "plain" in got and "the key" not in got


def test_words_that_only_look_like_glued_options_stay():
    assert prtext._apart("-dFbody.md") == ["-d", "-F", "body.md"] and prtext._apart("-d") == ["-d"] and prtext._apart("--draft") == ["--draft"]


def test_a_value_is_no_option(ws):
    new, body, err = prtext.rewrite_gh_create("gh pr create --title '-t flag works again' --label '-pending' --body '-b was read as a flag. Now it is text (closes #134).' -lbug -d", ws.root, {}, lenient=True)
    assert not err and "flag works again' --body-file" in new and "--label -pending" in new and "-l bug -d" in new and "was read as a flag" in body, (new, body, err)


def test_a_folder_leaves_nothing_open(ws):
    before = len(os.listdir("/proc/self/fd"))
    assert not any(ws._body_file(ws.root) for _ in range(20)) and len(os.listdir("/proc/self/fd")) <= before
