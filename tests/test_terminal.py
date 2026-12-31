"""The page's terminal (src/mentat/terminal.py): a real shell in the sandbox, with a made-up home folder and account."""
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from mentat import approvals, settings, sietch, terminal, webhost
from mentat.webstate import State
from test_webhost import until

real = pytest.mark.skipif(not approvals.sandbox_ready(), reason="no usable bwrap")
MARKS = re.compile(r"\x1b\]133;(\w(?:;\d+)?)(?:;mentat)?\x07")


class Page:
    def __init__(self, folders, state):
        self.said, self.here = [], True
        self.host = webhost.Host(folders, self.said.append, [sys.executable, "-c", "input()"], state)
        self.host.shown = lambda: self.here
        self.n = 0

    def send(self, kind, **more):
        self.host.on_message({"type": f"term_{kind}", "turn": self.turn(), **more})

    def turn(self):
        return next((m.get("turn") for m in reversed(self.said) if m["type"] == "term" and m["on"]), 0)

    def open(self):
        self.send("open", rows=24, cols=100)
        until(lambda: self.text() or not self.on())

    def keys(self, text):
        self.n += 1
        self.send("keys", text=text, n=self.n)

    def text(self):
        return "".join(m["text"] for m in list(self.said) if m["type"] == "term_out")

    def run(self, command, wait):
        """Types it and waits for this in the output."""
        had = len(self.text())
        self.keys(command + "\r")
        until(lambda: re.search(wait, self.text()[had:]))
        return self.text()[had:]

    def on(self):
        return next((m["on"] for m in reversed(self.said) if m["type"] == "term"), False)

    def why(self):
        return next(m["why"] for m in reversed(self.said) if m["type"] == "term" and not m["on"])


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "dev/shop").mkdir(parents=True), (home / ".ssh").mkdir()
    (home / ".ssh/id_x").write_text("k3y"), (home / ".bashrc").write_text("PS1='mine> '\nalias hi='echo hello $((40+2))'\nexport MY_TOKEN=k3y\n")
    monkeypatch.setattr(terminal.ownterminal, "there", lambda: False)
    monkeypatch.setenv("HOME", str(home))
    account("/bin/bash", home, monkeypatch)
    sietch.ROOM.end()
    yield home
    sietch.ROOM.end()


def account(shell, home, monkeypatch):
    monkeypatch.setattr(terminal.pwd, "getpwuid", lambda n: SimpleNamespace(pw_shell=shell, pw_dir=str(home)))


@pytest.fixture
def page(home, tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q"], cwd=home / "dev/shop", check=True)
    page = Page([home / "dev/shop"], State(tmp_path / "state"))
    yield page
    page.host.close()


def ours():
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
    return [ln for ln in out.splitlines() if re.search(r"sleep 42\d\d$", ln)]


@real
def test_your_own_shell_inside_the_sandbox(page, home):
    page.open()
    assert "hello 42" in page.run("hi", r"hello 42")
    out = page.run("tty; pwd; cat ~/.ssh/id_x; echo [$MY_TOKEN]; echo x > ~/z; stty size; echo EN''D", r"END")
    assert "/dev/pts/" in out and "/dev/shop" in out and "k3y" not in out and "24 100" in out and not (home / "z").exists()
    page.send("size", rows=30, cols=90)
    assert "30 90" in page.run("stty size", r"30 90")
    page.run("echo made > new.txt; echo EN''D", "END")
    assert (home / "dev/shop/new.txt").read_text() == "made\n"


@real
@pytest.mark.parametrize("name", ["bash", "zsh", "fish"])
def test_marks_for_each_command_and_your_settings_stay(page, home, monkeypatch, name):
    if not (at := shutil.which(name)):
        pytest.skip(f"no {name} here")
    account(at, home, monkeypatch)
    (home / ".zshrc").write_text("PS1='mine> '\n"), (home / ".config/fish").mkdir(parents=True)
    (home / ".config/fish/config.fish").write_text("function fish_prompt; echo -n 'mine> '; end\n")
    page.open()
    until(lambda: "mine> " in page.text())
    out = page.run("sh -c 'exit 7'", r"133;D;7.*mine> ")
    marks = [m for m in MARKS.findall(out) if m[0] in "ABCD"]
    assert marks[:1] == ["C"] and "D;7" in marks and (name == "fish" or marks[-2:] == ["A", "B"]), marks


@real
def test_nothing_goes_on_after_it_closes(page):
    left = "(setsid nohup sleep 4242 >/dev/null 2>&1 &); sleep 4243 & disown; trap '' HUP TERM; echo RE''ADY"
    page.open()
    for how in ("x", "exit", "close"):
        page.n = 0
        page.open()
        page.run(left, "READY")
        until(lambda: len(ours()) == 2)
        if how == "exit":
            page.keys("exit\r")
        elif how == "x":
            page.send("close", sure=True)
        else:
            page.host.close()
        until(lambda: not page.on() and not ours())
        assert page.why() == ""


@real
def test_no_window_ends_it_and_a_page_that_loads_again_finds_it(page, monkeypatch):
    page.open()
    page.run("echo EA''RLY", "EARLY")
    page.host.on_message({"type": "webview_ready"})
    again = until(lambda: next((m for m in page.said if m["type"] == "term" and "EARLY" in m.get("text", "")), None))
    assert again["on"] and again["shell"] == "bash" and again["n"] > 0
    page.n = 0  # that page counts from one again
    page.run("echo LA''TER", "LATER")
    monkeypatch.setattr(terminal, "ALONE", 0.3)
    page.here = False
    until(lambda: not page.on())
    assert "closed" in page.why()
    page.open()
    assert not page.on() and page.why() == "No page shows it."


@real
def test_a_flood_waits_for_the_page(page):
    page.open()
    page.keys("yes\r")
    until(lambda: len(page.text()) >= terminal.KEPT)
    time.sleep(0.3)
    much = len(page.text())
    assert much < terminal.KEPT + 100_000
    page.send("seen", n=1 << 50), page.send("seen", n=True), page.send("seen", n="1")  # nothing that was never sent
    time.sleep(0.2)
    assert len(page.text()) == much
    page.send("seen", n=page.said[-1]["n"])
    until(lambda: len(page.text()) > much)
    until(lambda: page.host.busy() == "yes still runs in the terminal. End it first.")
    assert page.host.open([page.host.folders[0].parent])
    page.send("close")
    until(lambda: any(m == {"type": "term_runs", "text": "yes still runs in the terminal."} for m in page.said))
    assert page.on()
    page.send("close", sure=True)
    until(lambda: not page.on())


@real
def test_a_program_in_the_background_counts(page):
    page.open()
    page.run("echo EN''D", "END")
    until(lambda: not page.host.busy())
    page.run("sleep 4242 & (setsid tail -f /dev/null &); echo EN''D", "END")
    until(lambda: "sleep" in (busy := page.host.busy()) and "tail" in busy and busy.endswith("still run in the terminal. End them first."))


@real
def test_a_programs_name_hides_nothing(page, home):
    shutil.copy(os.path.realpath("/bin/sh"), home / "dev/shop/bwrap")
    page.open()
    page.run("echo EN''D", "END")
    page.run("(./bwrap -c 'sleep 77; :' &); echo EN''D", "END")
    until(lambda: page.host.busy() == "bwrap, sleep still run in the terminal. End them first.")


@real
def test_another_project_gets_nothing_of_the_last_one(page, home, monkeypatch):
    page.open()
    page.run("echo EN''D", "END")
    host, old = page.host, page.host.terminal.shell
    (home / "dev/other").mkdir()
    end = old.end
    monkeypatch.setattr(old, "end", lambda *a: None)  # it takes its time
    with host.terminal.lock:
        old._stopped = True
        page.send("open", rows=24, cols=80)  # asked for in the old project
        old._stopped = False
    assert host.open([home / "dev/other"]) == ""
    told = len(page.said)
    host.terminal._out(old, "of the last one")
    host.on_message({"type": "webview_ready"})
    end()
    until(lambda: host.terminal.shell is None)
    time.sleep(0.3)
    assert host.terminal.shell is None and "of the last one" not in str(page.said[told:]) and "END" not in str(page.said[told:])
    page.n = 0
    page.open()
    until(lambda: page.on())
    assert "/dev/other" in page.run("pwd", r"dev/\w+")
    assert host.open([home / "dev/other"]) == "" and page.on()  # the same one again: it stays


@real
def test_a_late_message_of_another_tab_counts_for_nothing(page):
    page.open()
    page.run("echo EN''D", "END")
    old = page.turn()
    page.host.on_message({"type": "webview_ready"})
    until(lambda: page.turn() != old)
    page.send("keys", turn=old, text="echo wro''ng\r", n=999), page.send("close", turn=old, sure=True), page.send("size", turn=old, rows=5, cols=5)
    for bad in (None, True, "1"):
        page.send("close", turn=bad, sure=True)
    page.n = 0
    out = page.run("stty size; echo RI''GHT", "RIGHT")
    assert "24 100" in out and "wrong" not in page.text() and page.on()


@real
def test_what_your_settings_start_does_not_count(page, home):
    (home / ".bashrc").write_text("(setsid sleep 4243 &)\nPS1='mine> '\n")
    page.open()
    page.run("echo EN''D", "END")
    until(lambda: ours())
    assert not page.host.busy()
    page.run("sleep 4244 & echo EN''D", "END")
    until(lambda: page.host.busy() == "sleep still runs in the terminal. End it first.")


@real
def test_opened_while_the_last_one_ends(page):
    page.open()
    page.run("echo EN''D", "END")
    old = page.host.terminal.shell
    with page.host.terminal.lock:  # it can't be over in between
        old.end()
        page.send("open", rows=24, cols=80), page.send("keys", text="for the old one", n=99)
    until(lambda: page.host.terminal.shell not in (old, None) and page.on())
    page.n = 0
    page.run("echo NE''W", "NEW")
    assert "for the old one" not in page.text()


@real
def test_what_could_come_next_in_the_shells_own_folder(page, home, monkeypatch):
    monkeypatch.setenv("MENTAT_SETTINGS", "")
    rows = lambda line: next((m["rows"] for m in reversed(page.said) if m["type"] == "term_rows" and m["line"] == line), None)
    (home / "dev/shop/web").mkdir(), (home / "dev/shop/web/Makefile").write_text("build:\n"), (home / "Makefile").write_text("outside:\n")
    (home / "dev/shop/web/up").symlink_to(home)
    page.open()
    assert "\x1b]133;A;mentat\x07" in page.run("cd web; echo EN''D", r"END\r[^$]*mine> ")
    page.send("ask", line="make "), page.send("ask", line=7), page.send("ask", line="make " + "x" * 600)
    until(lambda: rows("make "))
    assert rows("make ") == [("build ", "build", "")]
    page.run("bash --norc -c 'read -s -p Pass; echo'& fg 2>/dev/null; true", "Pass")
    until(lambda: page.host.terminal.shell.hides())
    page.send("ask", line="git ch")
    time.sleep(0.3)
    assert rows("git ch") is None
    page.run("", "mine> ")
    settings.save({"suggest": False})
    page.send("ask", line="git ch")
    time.sleep(0.3)
    assert rows("git ch") is None
    settings.save({"suggest": True})
    marks = r"133;A([^\x07]*)\x07[^$]*$"
    assert re.search(marks, page.run("set -o vi; echo EN''D", r"END\r[^$]*mine> "))[1] == "" and re.search(marks, page.run("set -o emacs; echo EN''D", r"END\r[^$]*mine> "))[1] == ";mentat"
    page.run("cd up; echo EN''D", "END")
    page.send("ask", line="git ch"), page.send("ask", line="make ")
    until(lambda: rows("make ") is not None)
    assert "outside" not in str(rows("make "))


@real
def test_the_push_button_asks_and_sends_what_it_asked_about(page, home, monkeypatch):
    shop, sent, late = home / "dev/shop", [], threading.Event()
    git = lambda *a, at=shop: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=at, check=True, capture_output=True, text=True).stdout.strip()
    git("remote", "add", "origin", "git@git.corp:me/app.git"), git("switch", "-qc", "voucher"), git("commit", "-qm", "one", "--allow-empty")
    monkeypatch.setattr(terminal.pushing, "_words", lambda p: None), monkeypatch.setattr(terminal.pushing, "_site", lambda *a: ({}, "main"))
    monkeypatch.setattr(terminal.pushing, "send", lambda p, was: (sent.append((p.branch, was)), late.wait(20), "Pushed.")[-1])
    said = lambda kind: [m for m in list(page.said) if m["type"] == f"term_{kind}"]
    ask = lambda: (n := len(said("push")), page.send("push"), until(lambda: len(said("push")) > n), said("push")[-1])[-1]
    page.open()
    assert [m["push"] for m in page.said if m["type"] == "term" and m["on"]] == [True]
    first = ask()
    assert first["text"] == "Push 1 commit to git.corp/me/app, as the new branch voucher?" and first["calm"]
    git("switch", "-qc", "other")  # the same commit
    second = ask()
    page.send("push", yes=first["id"]), page.send("push", yes=second["id"]), page.send("push", yes=True)  # one answer to each question, and only to the last
    time.sleep(0.3)
    assert not sent
    had, look = len(said("push")), terminal.pushing.look
    monkeypatch.setattr(terminal.pushing, "look", lambda *a: (time.sleep(0.3), look(*a))[1])
    page.send("push"), page.send("push"), until(lambda: len(said("push")) > had), time.sleep(1)  # two quick clicks, one question
    assert len(said("push")) == had + 1
    page.send("push", yes=ask()["id"])
    until(lambda: sent)
    assert sent == [("other", terminal.pushing.mark(shop))] and page.host.busy() == "A push is under way."
    page.send("push"), until(lambda: said("note")[-1]["text"] == "A push is under way.")
    page.send("close"), until(lambda: not page.host.terminal.shell), late.set()  # the shell ended meanwhile: the page still hears of it
    until(lambda: any(m["type"] == "notice" and m["text"] == "Pushed." for m in list(page.said)))
    assert not page.host.busy() and len(sent) == 1
    page.open()
    out = page.run("mkdir src; cd src; git init -q; git remote add origin git@git.corp:me/app.git; git -c user.name=t -c user.email=t@t commit -qm x --allow-empty; git branch --show-current; echo EN''D", "END")
    asked = len(said("push"))
    page.send("push", yes=None), until(lambda: len(said("push")) > asked)
    assert "branch other?" in said("push")[-1]["text"], out  # the project's own, not the one that was made in the shell


def test_a_page_that_was_cut_off_hears_that_no_shell_is_left(page):
    page.host.on_message({"type": "webview_ready"})
    assert page.why() == ""


@real
def test_an_end_before_it_has_started_counts(page):
    page.send("open", rows=24, cols=80), page.send("close")
    until(lambda: not page.on() and not page.host.terminal.shell)
    assert page.why() == "" and not sietch.ROOM.busy()


@real
def test_a_shell_in_vi_mode_says_so_at_its_first_prompt(page, home):
    (home / ".inputrc").write_text("set editing-mode vi\n")
    page.open()
    until(lambda: "mine> " in page.text())
    assert "133;A\x07" in page.text() and "mentat\x07" not in page.text()


@real
def test_strict_settings_in_bash(page, home):
    (home / ".bashrc").write_text("set -u\nPS1='mine> '\n")
    page.open()
    page.run("sh -c 'exit 7'", r"133;D;7.*mine> ")
    assert "unbound" not in page.text()


@real
def test_only_what_the_messages_may_hold(page):
    for m in ({"text": "x"}, {"n": 1}):
        page.send("keys", **m)
    page.send("open", rows=True, cols=80), page.send("open", rows=9999, cols=80), page.send("open")
    assert not page.on() and page.host.terminal.shell is None
    page.open()
    page.keys("echo on''ce\r")
    page.send("keys", text="echo tw''ice\r", n=page.n)
    page.send("keys", text="x" * (terminal.TYPED + 1), n=99), page.send("keys", text=7, n=99), page.send("size", rows=-1, cols=5)
    until(lambda: "once" in page.text())
    assert "\ntwice" not in page.run("echo EN''D", "END")
    page.keys("sleep 30\r")
    until(lambda: page.host.busy())
    many = "y" * 60_000
    for _ in range(40):  # it doesn't read
        page.keys(many)
    assert [m for m in page.said if m["type"] == "notice" and "doesn't read" in m["text"]]


@real
def test_hidden_typing_is_told(page):
    page.open()
    page.run("stty -echo; read -p 'Pass''word: ' x; stty echo", "Password: ")
    until(lambda: page.said[-1].get("hides"))


@real
def test_settings_that_change_outside_end_it_and_say_so(page, home):
    page.open()
    page.run("echo EN''D", "END")
    subprocess.run(["git", "config", "user.name", "x"], cwd=home / "dev/shop", check=True)
    until(lambda: not page.on())
    assert "changed outside" in page.why()


def test_never_without_the_sandbox(page, monkeypatch):
    monkeypatch.setattr(sietch, "missing", lambda: "Needs Linux or WSL")
    page.send("open", rows=24, cols=80)
    until(lambda: not page.on())
    assert page.why() == "Needs Linux or WSL" and page.host.terminal.shell is None


@real
def test_nor_where_a_try_got_out_of_it(page, monkeypatch):
    monkeypatch.setattr(terminal, "_held", []), monkeypatch.setattr(sietch, "failing", lambda: "Sietch doesn't hold")
    page.send("open", rows=24, cols=80)
    until(lambda: not page.on())
    assert page.why() == "Sietch doesn't hold" and page.host.terminal.shell is None


@real
def test_a_second_kind_of_program_uses_the_same_way(home):
    """What another part of mentat needs for its output: words, folders, and whom to tell."""
    text, over = [], threading.Event()
    p = terminal.Program("tests", ["sh", "-c", "echo running; exit 0"], [home / "dev/shop"], text.append, lambda why: over.set())
    p.thread.start()
    assert over.wait(20) and "running" in "".join(text)
