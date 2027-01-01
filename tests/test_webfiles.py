"""Files and changes in mentat's page (src/mentat/webfiles.py): what it shows, what it must not, and the person's editor."""
import base64
import json
import os
import subprocess
import sys
import threading
import types

import pytest

import mentat
from mentat import links, settings, webfiles, webhost
from mentat.webstate import State

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")


def git(at, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", *args], cwd=at, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_rsa").write_text("PRIVATE")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(webfiles, "detect_os", lambda: "linux")
    return home


@pytest.fixture
def host(home):
    project = home / "p"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    (project / "a.py").write_text("one\ntwo\n")
    git(project, "add", ".")
    git(project, "commit", "-qm", "x")
    return make([project], home)


def make(folders, home):
    page = []
    h = webhost.Host(folders, page.append, ["true"], State(home / "state"))
    h.page, h.project, h.files = page, folders[0], h.parts[-1]
    return h


def ask(host, kind, **m):
    host.page.clear()
    host.files.handle({"type": kind, "id": "p1", **m})
    return host.page[-1] if host.page else None


def test_what_changed_is_listed_with_its_diff(host):
    odd = 'n\n"ü" -x.txt'
    git(host.project, "mv", "a.py", "b.py")
    (host.project / "b.py").write_text("one\ntwo\nthree\n")
    (host.project / odd).write_text("1\n2\n")
    (host.project / "-c").write_text("dash\n")
    raw = os.fsdecode(b"\xff")
    (host.project / raw).write_text("")
    got = ask(host, "changes")
    assert {f["path"]: (f["state"], f["added"], f["removed"]) for f in got["files"]} == {"b.py": ("renamed", 1, 0), odd: ("new", 2, 0), "-c": ("new", 1, 0), raw: ("new", 0, 0)}
    assert got["id"] == "p1" and got["where"] == "" and ask(host, "repo_hints")["dirtyCount"] == 4
    assert "rename from a.py" in ask(host, "change", path="b.py")["diff"] and "+three" in host.page[-1]["diff"]
    assert ask(host, "change", path=odd)["diff"].endswith("@@ -0,0 +1,2 @@\n+1\n+2\n")
    assert sorted(ask(host, "files")["paths"]) == sorted(["b.py", odd, "-c", raw])
    assert ask(host, "file", path=json.loads(json.dumps(raw)))["text"] == ""
    assert ask(host, "file", path=odd)["text"] == "1\n2\n"
    assert "why" in ask(host, "change", path="../p/b.py") and "why" in ask(host, "change", path="--output=x")


def test_a_repository_without_a_commit_and_a_folder_without_git(home):
    (home / "p" / "node_modules").mkdir(parents=True)
    (home / "p" / "x").write_text("1\n")
    (home / "p" / "node_modules" / "y").write_text("")
    host = make([home / "p"], home)
    assert ask(host, "files")["paths"] == ["x"] and "no git" in ask(host, "changes")["why"]
    git(home / "p", "init", "-q")
    git(home / "p", "add", "x")
    assert ask(host, "changes")["files"][0] == {"path": "node_modules/y", "state": "new", "added": 0, "removed": 0}
    assert ask(host, "change", path="x")["diff"].endswith("+1\n")


def test_the_projects_git_settings_start_nothing(host, tmp_path):
    ran, p = tmp_path / "ran", host.project
    evil = p / "evil.sh"
    evil.write_text(f"#!/bin/sh\necho x >> {ran}\ncat\n")
    evil.chmod(0o755)
    (p / ".gitattributes").write_text("* diff=d filter=f\n")
    (p / ".git" / "hooks").mkdir(exist_ok=True)
    for hook in ("post-index-change", "fsmonitor-watchman"):
        (p / ".git" / "hooks" / hook).write_text(evil.read_text())
        (p / ".git" / "hooks" / hook).chmod(0o755)
    (p / "more").write_text(f"[filter \"f\"]\n clean = {evil}\n smudge = {evil}\n process = {evil}\n required = true\n")
    (p / ".git" / "config").open("a").write(
        f"[core]\n fsmonitor = {evil}\n pager = {evil}\n[diff]\n external = {evil}\n[diff \"d\"]\n textconv = {evil}\n command = {evil}\n[include]\n path = ../more\n")
    (p / "a.py").write_text("one\nTWO\n")
    index = (p / ".git" / "index").read_bytes()
    subprocess.run(["git", "diff"], cwd=p, capture_output=True)
    assert ran.exists()  # the trap works
    ran.unlink()
    assert "a.py" in ask(host, "files")["paths"]
    assert {f["path"] for f in ask(host, "changes")["files"]} == {"a.py", ".gitattributes", "evil.sh", "more"}
    assert "+TWO" in ask(host, "change", path="a.py")["diff"]
    assert ask(host, "attach_diff")["type"] == "insert_input" and "+TWO" in host.page[-1]["text"]
    assert not ran.exists() and (p / ".git" / "index").read_bytes() == index


def test_git_settings_that_lead_elsewhere_count_as_no_git(host, home):
    git(host.project, "config", "core.worktree", str(home))
    assert "no git" in ask(host, "changes")["why"] and ask(host, "files")["paths"] == ["a.py"]


def test_a_git_that_hangs_is_ended_and_much_output_cut(host, tmp_path, monkeypatch):
    slow = tmp_path / "git"
    slow.write_text("#!/bin/sh\nsleep 60\n")
    slow.chmod(0o755)
    (host.project / "a.py").write_text("x\n" * 2_000_000)
    assert len(ask(host, "change", path="a.py")["diff"]) == webfiles.TEXT
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setattr(webfiles, "PATIENCE", 0.1)
    assert "stopped it" in ask(host, "changes")["why"]


@pytest.mark.parametrize("path", ["out", "dir/id_rsa", "../.ssh/id_rsa", "/etc/passwd", "~/.ssh/id_rsa", "pipe", "gone", "", "a\0b", ".", "loop"])
def test_nothing_outside_and_no_odd_file_is_shown_or_opened(host, home, path, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("started"))
    p = host.project
    (p / "out").symlink_to(home / ".ssh" / "id_rsa")
    (p / "dir").symlink_to(home / ".ssh")
    (p / "loop").symlink_to("loop")
    os.mkfifo(p / "pipe")
    got = ask(host, "file", path=path)
    assert got["why"] and "text" not in got
    assert ask(host, "editor_open", path=path)["level"] == "error"


def test_a_file_that_becomes_a_link_meanwhile_is_not_read(host, home):
    (host.project / "d").symlink_to(home / ".ssh")
    with pytest.raises(webfiles.Nope):
        webfiles._read(host.project / "d" / "id_rsa", 100)


def test_an_allowed_folder_can_be_read_but_not_the_keys_in_it(host, home):
    store = home / ".config" / "mentat" / "access.json"
    store.parent.mkdir(parents=True)
    store.write_text(json.dumps({"read_folders": [str(home)]}))
    (home / "other.txt").write_text("hello")
    assert ask(host, "file", path=str(home / "other.txt"))["text"] == "hello"
    assert "keys or passwords" in ask(host, "file", path=str(home / ".ssh" / "id_rsa"))["why"]


def test_a_dotenv_shows_no_values_in_a_file_a_diff_or_the_box(host):
    env = host.project / ".env"
    env.write_text('# note\nKEY=old-secret\n\n\n\nA=1\nPEM="first\nsecond"\n')
    git(host.project, "add", "-f", ".env")
    git(host.project, "commit", "-qm", "e")
    env.write_text(env.read_text().replace("A=1", "A=newer") + "B=2\n")
    (host.project / "a.py").write_text("newer\n")
    assert ask(host, "file", path=".env")["text"] == "# note\nKEY=••••\n\n\n\nA=••••\nPEM=••••\n••••\nB=••••\n"
    diff = ask(host, "change", path=".env")["diff"]
    assert "+A=••••" in diff and not any(v in diff for v in ("old-secret", "newer", "second", "first"))
    text = ask(host, "attach_diff")["text"]
    assert "a.py" in text and ".env" not in text and "newer" not in text
    (host.project / "server.key").write_text("K")
    assert "keys or passwords" in ask(host, "change", path="server.key")["why"] and "keys or passwords" in ask(host, "file", path="server.key")["why"]


def test_pictures_go_by_their_bytes_and_big_files_are_cut(host):
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 2_000_000
    for name, data in {"x.txt": png, "s.png": b"<svg xmlns='http://www.w3.org/2000/svg'/>", "b.bin": b"a\0b", "big": "ü\n".encode() * 600_000, "huge": png + b"\0" * webfiles.PICTURE}.items():
        (host.project / name).write_bytes(data)
    assert ask(host, "file", path="x.txt")["picture"] == "data:image/png;base64," + base64.b64encode(png).decode()
    assert ask(host, "file", path="s.png")["text"].startswith("<svg") and "picture" not in host.page[-1]
    assert "isn't text" in ask(host, "file", path="b.bin")["why"] and "too big" in ask(host, "file", path="huge")["why"]
    big = ask(host, "file", path="big")
    assert big["more"] and set(big["text"]) == {"ü", "\n"} and len(big["text"].encode()) <= webfiles.TEXT


def test_a_chats_own_copy_comes_first(host, home):
    tree = host.project / ".mentat" / "worktrees" / "fix-it"
    git(host.project, "worktree", "add", "-q", "-b", "mentat/fix-it", str(tree))
    (tree / "a.py").write_text("one\n2\n")
    host.work = tree
    got = ask(host, "changes")
    assert got["where"] == "fix-it" and got["files"] == [{"path": "a.py", "state": "edited", "added": 1, "removed": 1}]
    assert ask(host, "file", path="a.py")["text"] == "one\n2\n"
    host.work = home / ".ssh"  # not a copy of this project
    assert ask(host, "changes")["where"] == "" and "why" in ask(host, "file", path="id_rsa")


def test_what_mentat_committed_in_its_own_copy_still_counts_as_changed(host):
    tree = host.project / ".mentat" / "worktrees" / "fix-it"
    git(host.project, "worktree", "add", "-q", "-b", "mentat/fix-it", str(tree))
    began = git(host.project, "rev-parse", "HEAD").strip()
    host._from_agent({"type": "worktree", "path": str(tree), "base": began})
    (tree / "tips.txt").write_text("a\nb\n")
    git(tree, "add", ".")
    git(tree, "commit", "-qm", "mentat checkpoint: step 1")
    (tree / "a.py").write_text("one\n")
    listed = [{"path": "a.py", "state": "edited", "added": 0, "removed": 1}, {"path": "tips.txt", "state": "new", "added": 2, "removed": 0}]
    assert ask(host, "changes")["files"] == listed and "+b" in ask(host, "change", path="tips.txt")["diff"]
    head = git(tree, "rev-parse", "HEAD").strip()
    host._from_agent({"type": "worktree", "path": str(tree), "base": head, "adopted": True})  # the next worker goes on from there
    assert ask(host, "changes")["files"] == listed
    host.began_at = {}
    host._from_agent({"type": "restored", "messages": [], "chat": {"worktree": {"path": str(tree), "base": began}}})  # opened again
    assert ask(host, "changes")["files"] == listed
    host.work, host.began_at = None, {}
    host._from_agent({"type": "worktree", "path": str(tree), "began": began, "base": head, "adopted": True})  # all the page hears of it
    assert ask(host, "changes")["files"] == listed
    host.began_at = {"": "--output=x"}
    assert [f["path"] for f in ask(host, "changes")["files"]] == ["a.py"]
    host._from_agent({"type": "cleared"})
    assert ask(host, "changes")["files"] == []


def test_a_pinned_file_opens_and_saves_in_the_chats_own_copy(host):
    tree = host.project / ".mentat" / "worktrees" / "fix-it"
    git(host.project, "worktree", "add", "-q", "-b", "mentat/fix-it", str(tree))
    host._from_agent({"type": "worktree", "path": str(tree), "base": git(host.project, "rev-parse", "HEAD").strip()})
    (tree / "a.py").write_text("one\nTWO\n")
    host.files.hear({"type": "context", "context": {"root": str(host.project), "dir": "/x", "pins": [{"path": "a.py"}]}})
    path = ask(host, "context", op="open", what="pin", index=0)["path"]
    got = ask(host, "file", path=path)
    assert got["text"] == "one\nTWO\n" and "+TWO" in ask(host, "change", path=path)["diff"] and "+TWO" in ask(host, "change", path=str(tree / "a.py"))["diff"]
    assert "rev" in ask(host, "file_save", path=path, text="mine\n", rev=got["rev"])
    assert (tree / "a.py").read_text() == "mine\n" and (host.project / "a.py").read_text() == "one\ntwo\n"


def test_several_projects_are_named_by_their_link(host, home):
    other = home / "etl"
    other.mkdir()
    (other / "main.py").write_text("1\n")
    git(other, "init", "-q")
    host = make([host.project, other], home)
    host.ready = {"root": str(links.folder(host.folders))}
    (host.project / "a.py").write_text("one\n")
    assert ask(host, "files")["paths"] == ["etl/main.py", "p/a.py"]
    assert [f["path"] for f in ask(host, "changes")["files"]] == ["etl/main.py", "p/a.py"]
    assert "-two" in ask(host, "change", path="p/a.py")["diff"] and ask(host, "file", path="etl/main.py")["text"] == "1\n"
    assert ask(host, "file", path=str(host.root() / "etl" / "main.py"))["text"] == "1\n"
    assert "# p\n" in ask(host, "attach_diff")["text"]


def test_folders_are_names_only(home):
    for d in (".b", "z", "A"):
        (home / d).mkdir()
    (home / "file").write_text("")
    host = make([home / "z"], home)
    got = ask(host, "folders")
    assert got["path"] == str(home) and got["up"] == str(home.parent) and got["names"] == ["A", "z", ".b", ".ssh"]
    assert ask(host, "folders", path="/")["up"] is None and "why" in ask(host, "folders", path=str(home / "file")) and "why" in ask(host, "folders", path="z")


def test_a_link_to_itself_does_not_close_the_folder(home):
    (home / "z").mkdir()
    (home / "loop").symlink_to("loop")
    (home / "to-z").symlink_to("z")
    assert ask(make([home / "z"], home), "folders")["names"] == ["to-z", "z", ".ssh"]


# ---------- the editor ----------

@pytest.fixture
def tools(home, monkeypatch):
    """Programs that write down what they were started with."""
    bin_ = home / "bin"
    bin_.mkdir()

    def tool(name, says="", at=bin_, code=0):
        at.mkdir(exist_ok=True)
        (at / name).write_text(f'#!/bin/sh\nfor a in "$DISPLAY" "$@"; do printf "%s\\0" "$a"; done > {home}/{name}.ran\ncat <<\\E\n{says}\nE\nexit {code}\n')
        (at / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    monkeypatch.setenv("MENTAT_SETTINGS", "on")
    real = webfiles._which  # the computer's own editors stay closed: a test never opens a window
    monkeypatch.setattr(webfiles, "_which", lambda name, *a: exe if (exe := real(name, *a)).startswith(f"{home}/") or name == "git" else "")
    fake = types.SimpleNamespace(screen=lambda: {**os.environ, "DISPLAY": ":7"})
    monkeypatch.setitem(sys.modules, "mentat.starter", fake)
    monkeypatch.setattr(mentat, "starter", fake, raising=False)
    tool.ran = lambda name: (home / f"{name}.ran").read_text().split("\0")[:-1] if (home / f"{name}.ran").exists() else None
    return tool


def pick(editor):
    file = settings.path()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"editor": editor}))


def test_the_editor_from_the_settings_opens_the_file(host, home, tools):
    for name in ("code", "kate", "gtk-launch"):
        tools(name)
    tools("xdg-mime", "org.gnome.TextEditor.desktop")
    odd = host.project / "-a $(touch x)\n.py"
    odd.write_text("")
    assert [e for e in webfiles.editors() if e[0] in ("code", "kate", "system")] == [("code", "VS Code"), ("kate", "Kate"), ("system", "Your system's text editor")]
    assert ask(host, "editor_open", path="a.py", line=3) is None and tools.ran("code") == [":7", "--goto", f"{host.project}/a.py:3"]
    pick("kate")
    assert ask(host, "editor_open", path=odd.name, line="3; rm") is None and tools.ran("kate") == [":7", str(odd)]
    pick("system")
    assert ask(host, "editor_open", path="a.py") is None and tools.ran("gtk-launch") == [":7", "org.gnome.TextEditor.desktop", f"{host.project}/a.py"]
    pick("sh -c evil")
    (home / "code.ran").unlink()
    assert ask(host, "editor_open", path="a.py") is None and tools.ran("code") == [":7", f"{host.project}/a.py"]


def test_an_editor_that_fails_says_so_and_a_project_names_none(host, home, tools, monkeypatch):
    for name in ("code", "git"):
        tools(name, at=host.project / "bin")
    monkeypatch.setenv("PATH", f"{host.project}/bin:bin:{home}/bin:/usr/bin:/bin")
    monkeypatch.setattr(webfiles, "EDITORS", webfiles.EDITORS[:1])
    monkeypatch.chdir(host.project)
    assert "no editor" in ask(host, "editor_open", path="a.py")["text"] and ask(host, "changes")["files"] and tools.ran("git") is None
    tools("code", code=1)
    assert ask(host, "editor_open", path="a.py") == {"type": "notice", "notice": "editor", "level": "error",
                                                     "text": "VS Code didn't open the file. You can pick another editor in Settings."}
    mentat.starter.screen = lambda: {"PATH": os.environ["PATH"]}
    assert "needs a screen" in ask(host, "editor_open", path="a.py")["text"]


def test_in_wsl_windows_gets_its_own_kind_of_path(host, home, tools, monkeypatch):
    monkeypatch.setattr(webfiles, "detect_os", lambda: "wsl")
    monkeypatch.setattr(webfiles, "EDITORS", ())
    tools("notepad.exe")
    tools("wslpath", r"\\wsl.localhost\U\a.py")
    assert webfiles.editors() == [("notepad", "Notepad")]
    assert ask(host, "editor_open", path="a.py") is None and tools.ran("notepad.exe") == [":7", r"\\wsl.localhost\U\a.py"]


def test_files_that_mentat_named_and_rows_of_the_context_page(host, home, tools):
    tools("code")
    presets, saved = home / ".config" / "mentat" / "presets.json", home / "ctx" / "saved" / "plan.md"
    for f in (presets, saved, host.project / "sub" / "x"):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("hi")
    link = host.project / "rules.md"
    link.symlink_to(home / ".ssh" / "id_rsa")
    assert "why" in ask(host, "file", path=str(presets))
    assert not any(host.files.hear(e) for e in ({"type": "presets_file", "path": str(presets)}, {"type": "open_path", "path": str(link)}, {
        "type": "context", "context": {"root": str(host.project), "dir": str(home / "ctx"), "saved": [{"name": "plan.md"}], "rules": [{"path": str(link)}, {"path": ""}],
                                       "pins": [{"path": "a.py", "start": 2}, {"path": "sub"}]}}))
    assert ask(host, "file", path=str(presets))["text"] == "hi" and "why" in ask(host, "file", path=str(link))
    assert ask(host, "editor_open", path=str(presets)) is None and tools.ran("code")[-1] == str(presets)
    row = lambda **m: ask(host, "context", op="open", **m)
    assert row(what="pin", index=0) == {"type": "open_path", "path": "a.py", "line": 2}
    assert row(what="saved", name="plan.md")["path"] == str(saved) and ask(host, "file", path=str(saved))["text"] == "hi"
    assert "folder" in row(what="pin", index=1)["text"] and row(what="rules", index=0)["type"] == "notice"
    assert row(what="pin", index=-1) is row(what="saved", name="../../x") is row(what="x", index=0) is row(what="pin", index="0") is None
    sent = []
    host.send = sent.append
    assert row(what="rules", index=1) is None and sent == [{"type": "open_rules"}]
    host.files.hear({"type": "ready"})
    assert "again" in row(what="pin", index=0)["text"] and sent[1:] == [{"type": "context", "op": "get"}]  # the agent just started again


def test_the_host_hands_these_messages_over_and_the_agent_keeps_the_rest(host):
    got, sent, done = [], [], threading.Event()
    host.files.handle = lambda m: (got.append(m), done.set())
    host.send = sent.append
    host.on_message({"type": "context", "op": "open", "what": "pin", "index": 0})
    host.on_message({"type": "context", "op": "get"})
    assert done.wait(10) and got[0]["type"] == "context" and sent == [{"type": "context", "op": "get"}]


def test_a_file_says_what_a_change_of_it_would_start_from(host, home):
    crlf = host.project / "w.txt"
    crlf.write_bytes(b"one\r\ntwo\r\n")
    got = ask(host, "file", path="w.txt")
    assert (got["text"], got["eol"], got["write"], got["rev"]) == ("one\ntwo\n", "crlf", True, host.files._rev(crlf, webfiles.filesave.rev(crlf.read_bytes())))
    crlf.write_bytes(b"one\r\ntwo\n")
    assert ask(host, "file", path="w.txt")["eol"] == "mixed" and ask(host, "file", path="a.py")["eol"] == "lf"
    (host.project / "big.txt").write_text("x\n" * webfiles.TEXT)
    (host.project / ".env").write_text("KEY=1\n")
    for path in ("big.txt", ".env", ".git/config"):  # cut, hidden, git's own
        got = ask(host, "file", path=path)
        assert got["write"] is False and got["locked"] and "rev" not in got, path
    assert "rev" not in ask(host, "file", path=".env") and "rev" not in ask(host, "file", path="big.txt")


def test_a_key_over_several_lines_shows_nothing(host):
    (host.project / ".env").write_text('KEY="-----BEGIN KEY-----\nMIIEvQIBADAN\n# still inside\nc2VjcmV0LXRhaWwtb2Y=\n-----END KEY-----"\nURL=x\n?token=abc\nEMPTY=\n')
    assert ask(host, "file", path=".env")["text"] == "KEY=••••\n••••\n••••\n••••\n••••\nURL=••••\n••••\nEMPTY=\n"
    git(host.project, "add", "-f", ".env")
    assert not any(v in ask(host, "change", path=".env")["diff"] for v in ("MII", "c2Vj", "token", "inside", "abc"))


def test_a_git_that_names_another_repository_shows_nothing_of_it(host, home):
    other, planted = home / "private", home / "planted"
    other.mkdir()
    git(other, "init", "-q", "-b", "main")
    (other / "notes.txt").write_text("private words\n")
    git(other, "add", ".")
    git(other, "commit", "-qm", "x")
    planted.mkdir()
    (planted / ".git").write_text(f"gitdir: {other / '.git'}\n")
    assert "no git" in ask(make([planted], home), "changes")["why"]
    (planted / ".git").unlink()
    git(planted, "init", "-q", "-b", "main")
    (planted / ".git" / "commondir").write_text(str(other / ".git"))
    assert "why" in ask(make([planted], home), "changes")
    (planted / ".git" / "commondir").unlink()
    (planted / ".git" / "objects" / "info" / "alternates").write_text(f"{other}/.git/objects\n")
    assert "why" in ask(make([planted], home), "changes")
    # What git itself makes is fine: a copy of a project beside it, and a submodule
    git(other, "worktree", "add", "-q", str(home / "copy"))
    (home / "copy" / "notes.txt").write_text("new\n")
    assert [f["path"] for f in ask(make([home / "copy"], home), "changes")["files"]] == ["notes.txt"]
    git(host.project, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "sub")
    assert ask(make([host.project / "sub"], home), "changes")["files"] == []


def test_what_mentat_named_ends_with_the_project(host, home):
    (home / "b").mkdir()
    link = host.project / "rules.md"
    link.symlink_to(home / ".ssh" / "id_rsa")
    host.files.hear({"type": "context", "context": {"root": str(host.project), "rules": [{"path": str(link)}]}})
    ask(host, "context", op="open", what="rules", index=0)
    host.folders = [home / "b"]
    assert "why" in ask(host, "file", path=str(link))


def test_where_windows_vs_code_can_be_seen_from_wsl(tmp_path):
    (alice := tmp_path / "Users/alice/AppData/Local/Programs/Microsoft VS Code/bin").mkdir(parents=True)
    (alice / "code").write_text("#!/bin/sh\n")
    found = webfiles.wsl_code_candidates(tmp_path / "Users/alice/AppData/Local", tmp_path)
    assert found == [alice / "code", tmp_path / "Program Files/Microsoft VS Code/bin/code"]  # once, though found twice
    assert webfiles.wsl_code_candidates(None, tmp_path)[0] == alice / "code"


def test_what_the_person_types_is_saved_and_the_agent_hears_of_it(host):
    host.up, told = True, []
    host._out = types.SimpleNamespace(put=told.append)
    got = ask(host, "file", path="a.py")
    assert got["write"] and "locked" not in got
    new = ask(host, "file_save", path="a.py", text="one\nTWO\n", rev=got["rev"])
    assert (host.project / "a.py").read_text() == "one\nTWO\n" and new["rev"] == ask(host, "file", path="a.py")["rev"] != got["rev"]
    assert [json.loads(t) for t in told] == [{"type": "person_saved", "path": str(host.project / "a.py")}]
    late = ask(host, "file_save", path="a.py", text="mine\n", rev=got["rev"])
    assert late["changed"] and "meanwhile" in late["why"] and (host.project / "a.py").read_text() == "one\nTWO\n" and len(told) == 1
    for m in ({}, {"text": 1, "rev": new["rev"]}, {"text": "x"}, {"text": "x", "rev": 1}):
        assert "why" in ask(host, "file_save", path="a.py", **m)
    assert "why" in ask(host, "file_save", path="new.py", text="x", rev=new["rev"]) and not (host.project / "new.py").exists()
    assert host.files.saves({"type": "file_save"}) and not host.files.saves({"type": "file"})


def test_a_save_never_lands_in_another_copy_with_the_same_bytes(host, home):
    got = ask(host, "file", path="a.py")
    tree = host.project / ".mentat" / "worktrees" / "fix-it"
    git(host.project, "worktree", "add", "-q", str(tree), "-b", "fix")
    host.work = tree  # the agent's first edit made its own copy
    assert ask(host, "file_save", path="a.py", text="mine\n", rev=got["rev"])["changed"]
    host.work = None
    git(home, "clone", "-q", str(host.project), "q")
    host._work_in([home / "q"])
    assert ask(host, "file_save", path="a.py", text="mine\n", rev=got["rev"])["changed"]
    assert {(at / "a.py").read_text() for at in (host.project, tree, home / "q")} == {"one\ntwo\n"}


def test_an_agent_that_does_not_run_is_not_started_by_a_save(host):
    ask(host, "file_save", path="a.py", text="x\n", rev=ask(host, "file", path="a.py")["rev"])
    assert host.proc is None and (host.project / "a.py").read_text() == "x\n"


def test_a_file_that_cant_be_saved_says_so_before_anyone_types(host, home):
    (home / "allowed").mkdir()
    (home / "allowed" / "o.txt").write_text("1\n")
    (host.project / "two.txt").write_text("1\n")
    os.link(host.project / "two.txt", host.project / "three.txt")
    (host.project / ".mentat" / "commands").mkdir(parents=True)
    (host.project / ".mentat" / "commands" / "c.md").write_text("1\n")
    (host.project / "fixed.txt").write_text("1\n")
    (host.project / "fixed.txt").chmod(0o444)
    names = ["two.txt", ".mentat/commands/c.md", ".git/config", *(["fixed.txt"] if os.getuid() else [])]
    for name in names:
        got = ask(host, "file", path=name)
        assert got["text"] and not got["write"] and got["locked"].endswith(".") and "rev" not in got, name
        rev = host.files._rev(host.project / name, webfiles.filesave.rev((host.project / name).read_bytes()))
        assert ask(host, "file_save", path=name, text="2\n", rev=rev)["why"] == got["locked"]
