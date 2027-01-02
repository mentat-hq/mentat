"""What stands behind the page (src/mentat/webhost.py): which of its messages reach the agent, and `mentat web`."""
import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from mentat import approvals, cli, devchannel, release, roomnet, sietch, starter, tui, web, webhost, webprojects
from mentat.webprojects import near
from mentat.webstate import State

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")

# Says what it got. "die" ends it, "hang" makes it deaf.
AGENT = """
import json, os, sys, time
def say(**m): print(json.dumps(m), flush=True)
say(type="ready", model="m", root=os.getcwd(), mode="edit")
for line in sys.stdin:
    m = json.loads(line)
    say(type="got", m=m)
    if m.get("text") == "die": print("out of memory", file=sys.stderr); sys.exit(3)
    if m.get("text") == "hang": time.sleep(60)
    if m.get("text") == "warn": print("SyntaxWarning: invalid escape", file=sys.stderr); time.sleep(0.2); say(type="path", path=os.environ["PATH"])
    if m["type"] == "cancel": say(type="cancelled")
"""


def until(ready):
    end = time.monotonic() + 10
    while not (got := ready()):
        assert time.monotonic() < end, "waited 10 s"
        time.sleep(0.01)
    return got


@pytest.fixture
def host(tmp_path):
    page = []
    h = webhost.Host([tmp_path], page.append, [sys.executable, "-c", AGENT], State(tmp_path / "state"))
    h.page = page
    h.got = lambda: [m["m"] for m in page if m.get("type") == "got"]
    h.kinds = lambda: [m.get("type") for m in page]
    h.on_message({"type": "webview_ready"})
    until(lambda: h.up)
    yield h
    h.close()


def passed(host, message):
    """What the agent gets for it."""
    before = len(host.got())
    host.on_message(message)
    host.on_message({"type": "here"})
    until(lambda: {"type": "here"} in host.got()[before:])
    return host.got()[before:-1]


def test_a_message_reaches_the_agent_with_only_the_fields_it_may_have(host):
    assert passed(host, {"type": "task", "text": "hi", "mid": "a1", "allow": ["rm"], "images": []}) == [{"type": "task", "text": "hi", "mid": "a1"}]
    assert passed(host, {"type": "approval", "id": "c1", "approved": "yes", "remember": "global", "secret": "x" * 1025}) == [
        {"type": "approval", "id": "c1", "approved": False}]
    assert passed(host, {"type": "approval", "id": "c1", "approved": True, "remember": "chat"}) == [
        {"type": "approval", "id": "c1", "approved": True, "remember": "chat"}]
    assert passed(host, {"type": "run_undo", "mid": "a1", "paths": ["a", 1, None], "forward": "yes", "x": 1}) == [{"type": "run_undo", "mid": "a1", "paths": ["a"], "forward": False}]
    assert passed(host, {"type": "run_changes", "mid": "a1", "paths": ["a"]}) == [{"type": "run_changes", "mid": "a1", "brief": False}]
    chart = {"type": "chart_open", "id": "p-1", "path": "t.csv", "what": {"chart": "compare"}, "was": [], "step": "day"}
    assert passed(host, {**chart, "x": 1}) == [chart] and passed(host, {**chart, "what": "x"}) == []
    build = {"type": "chart_build", "id": "p-2", "path": "t.csv", "at": {"y": "v"}, "kind": "trend", "per": "day", "where": [], "course": True}
    assert passed(host, {**build, "x": 1}) == [build] and passed(host, {**build, "path": 1}) == []
    assert passed(host, {**build, "type": "chart_file"}) == [{"type": "chart_file", "id": "p-2", "path": "t.csv"}]
    cells = {"type": "table_rows", "id": "p-3", "path": "t.csv", "was": "1 2", "from": 0, "to": 500, "columns": [0]}
    assert passed(host, {**cells, "x": 1}) == [cells] and passed(host, {**cells, "id": 1}) == []
    assert passed(host, {**cells, "type": "table_open"}) == [{"type": "table_open", "id": "p-3", "path": "t.csv", "was": "1 2"}]
    assert passed(host, {**cells, "type": "table_bars"}) == [{"type": "table_bars", "id": "p-3", "path": "t.csv", "was": "1 2", "columns": [0]}]
    rule = {"type": "revoke_rule", "scope": "chat", "kind": "prefix", "rule": "docker restart", "host": "loki"}
    assert passed(host, {**rule, "all": True}) == [rule]


@pytest.mark.parametrize("message", [
    {"type": "quit"}, {"type": "add_read_folder"}, {"type": "set_profile", "profile": "root"}, {"type": "set_history_days", "days": 1},
    {"type": "set_allow", "items": ["rm"]}, {"type": "settings", "msg": {"type": "set", "key": "allowCommands", "value": ["rm"]}},
    {"type": "context", "op": "pin"}, {"type": "context", "op": "x"}, {"type": "host_rule", "alias": "a b"}, {"type": "restore_checkpoint", "sha": "HEAD"},
    {"type": "run_undo", "paths": ["a"]}, {"type": ["task"], "text": "x"}, {"type": {"a": 1}}, {"type": None}, {}])
def test_what_the_page_may_not_ask_never_reaches_the_agent(host, message):
    assert passed(host, message) == []


def test_a_page_that_shows_ends_the_start_up_windows_way_back(host, monkeypatch, tmp_path):
    """However it was opened: by the icon, by `mentat web`, or again after an update."""
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(webhost, "__version__", "0.2.2001")
    release.replaced("0.2.2000", "0.2.2001")
    assert not release.was_good("0.2.2001")
    host.on_message({"type": "webview_ready"})
    assert release.was_good("0.2.2001")


def test_a_page_that_opens_again_gets_the_state_and_the_draft(host):
    host.on_message({"type": "draft", "text": "half a"})
    host.page.clear()
    host.on_message({"type": "webview_ready"})
    until(lambda: {"type": "attach"} in host.got())
    assert host.page[0]["type"] == "ready" and {"type": "insert_input", "text": "half a"} in host.page


def test_an_agent_that_dies_in_a_run_starts_again_in_the_same_mode(host):
    host.on_message({"type": "set_mode", "mode": "ask"})
    host.page.clear()
    host.on_message({"type": "task", "text": "die"})
    until(lambda: "ready" in host.kinds())
    said = next(m for m in host.page if m["type"] == "cancelled")
    assert said["gone"] and "exit code 3: out of memory" in said["text"]
    until(lambda: {"type": "set_mode", "mode": "ask", "quiet": True} in host.got())
    assert next(m for m in host.page if m["type"] == "ready")["mode"] == "ask"


@pytest.mark.parametrize("code", [75, 1])
def test_a_message_sent_before_mentat_is_ready_goes_back_into_the_box(tmp_path, code):
    page = []
    h = webhost.Host([tmp_path], page.append, [sys.executable, "-c", f"import sys; sys.exit(print('Getting ready.', file=sys.stderr) or {code})"], State(tmp_path / "state"))

    def says(text, back):
        if code == 75:  # it stands beside the line about the download
            return {"type": "notice", "notice": "not-ready", "level": "warn" if back else "info", "text": text}
        return {"type": "info", "gone": True, "text": f"mentat did not start: {text} " + ("Send it to start mentat again." if back else "Your next message starts it again.")}
    try:
        h.on_message({"type": "webview_ready"})
        until(lambda: says("Getting ready.", False) in page)
        assert any(m.get("gone") for m in page)  # the line "Starting mentat" goes
        page.clear()
        h.on_message({"type": "task", "text": "hi", "images": ["x"]})
        until(lambda: says("Getting ready. Your message is in the box.", True) in page)
        assert {"type": "cancelled", "back": True, "text": "hi", "gone": True} in page and not h.running and h.draft == "hi"
        h.on_message({"type": "list_sessions"})  # what the page asks after each run
        assert h.proc is None and [m["type"] for m in page].count("starting") == 1  # it is not started over and over
    finally:
        h.close()


def test_a_warning_ends_nothing_and_your_own_programs_are_found(host, monkeypatch):
    host.page.clear()
    host.on_message({"type": "task", "text": "warn"})
    path = until(lambda: [m for m in host.page if m["type"] == "path"])[0]["path"]
    assert path.startswith(f"{Path.home()}/.local/bin{os.pathsep}")  # where uv is; the desktop's own PATH lacks it
    assert host.up and "cancelled" not in host.kinds() and not any("SyntaxWarning" in json.dumps(m) for m in host.page)


def test_a_ghost_chat_stays_one_when_its_agent_starts_again(host):
    host._from_agent({"type": "incognito", "on": True})
    host.on_message({"type": "task", "text": "die"})
    until(lambda: host.up and host.proc and "--incognito" in host.proc.args)
    host._from_agent({"type": "incognito", "on": False})
    host.on_message({"type": "task", "text": "die"})
    until(lambda: host.up and host.proc and "--incognito" not in host.proc.args)


def test_messages_that_wait_without_a_run_come_back_with_the_page(host):
    host.on_message({"type": "queue", "items": [{"id": 1, "text": "later"}], "paused": True})
    host._from_agent({"type": "restored", "run": []})
    assert host.page[-1]["queue"] == [{"id": 1, "text": "later"}] and host.page[-1]["paused"]


@pytest.mark.parametrize("kind", ["restored", "rewound"])
def test_what_the_model_is_told_of_an_undo_is_not_drawn_as_an_answer(host, kind):
    asked = {"role": "user", "content": "hello"}
    host._from_agent({"type": kind, "messages": [asked, {"role": "assistant", "content": "(the person undid the last edit)", "undone": True}]})
    assert host.page[-1]["messages"] == [asked]


def test_the_next_message_runs_on_after_the_answer_to_the_first(host):
    host.on_message({"type": "task", "text": ""})
    assert not host.busy()  # the agent wouldn't answer that
    host._from_agent({"type": "ready"})
    for mid in ("1", "2"):
        host.on_message({"type": "task", "text": mid, "mid": mid})
    host._from_agent({"type": "taken", "mid": "1", "run": True})
    host._from_agent({"type": "done"})
    assert host.busy() and host.open([host.folders[0].parent])  # the second is still on its way
    host._from_agent({"type": "taken", "mid": "2", "run": True})
    host._from_agent({"type": "done"})
    assert not host.busy()
    host._from_agent({"type": "run_start", "run": 1})
    assert host.busy()
    host.on_message({"type": "task", "text": "an answer in words", "mid": "3"})
    host._from_agent({"type": "done"})
    host._from_agent({"type": "taken", "mid": "3", "run": False})
    assert not host.busy()


def test_a_message_waits_for_the_update(host):
    host.engine.work["update"] = None
    host.on_message({"type": "task", "text": "go on"})
    assert not host.busy() and {"type": "cancelled", "back": True, "text": "go on"} in host.page and host.draft == "go on"


def test_stop_ends_an_agent_that_does_not_answer(host, monkeypatch):
    monkeypatch.setattr(webhost, "GRACE", 0.2)
    host.on_message({"type": "task", "text": "hang"})
    until(lambda: any(m.get("text") == "hang" for m in host.got()))
    host.page.clear()
    host.on_message({"type": "stop"})
    until(lambda: "ready" in host.kinds())
    assert "didn't respond" in next(m for m in host.page if m["type"] == "cancelled")["text"]


def test_a_project_cannot_stand_in_for_mentat(tmp_path):
    (tmp_path / "mentat").mkdir()
    (tmp_path / "mentat" / "__init__.py").write_text("")
    (tmp_path / "mentat" / "__main__.py").write_text("open('ran', 'w').close()")
    h = webhost.Host([tmp_path], lambda m: None, state=State(tmp_path / "state"))
    h._command = [*h.command[:4], "--version"]  # the start of the real one
    h.start()
    until(lambda: h.proc is None)
    assert h.command[1:4] == ["-P", "-m", "mentat"] and not (tmp_path / "ran").exists()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "project").mkdir()
    monkeypatch.setattr(webhost.web, "PORTS", (0,))
    return tmp_path


def test_a_stop_that_reaches_another_thread_ends_the_page_too(home):
    tui.remember_trust(home / "project")
    code = ("import signal, sys, threading, time\nfrom mentat import web, webhost\nweb.PORTS = (0,)\n"
            "def stop():\n    time.sleep(1)\n    signal.pthread_kill(threading.get_ident(), signal.SIGTERM)\n    time.sleep(60)\n"
            "threading.Thread(target=stop, daemon=True).start()\n"
            "sys.exit(webhost.run([], False, browser=False))")
    assert subprocess.run([sys.executable, "-c", code], cwd=home, env={**os.environ, "HOME": str(home / "home")}, capture_output=True, timeout=20).returncode == 0


def test_a_folder_nobody_trusted_starts_nothing(home, capsys, monkeypatch):
    monkeypatch.setattr(webhost, "Host", lambda *a: pytest.fail("started"))
    assert cli.main(["web", "--no-open", "--dir", str(home / "project")]) == 1
    assert "trust" in capsys.readouterr().out
    assert web.Bell(home / "home" / ".local" / "share" / "mentat").held  # and lets the next one start


def test_a_project_cannot_say_that_it_is_trusted(home):
    for name in (".mentat", ".config/mentat"):
        d = home / "project" / name
        d.mkdir(parents=True)
        (d / "access.json").write_text(json.dumps({"trusted_folders": [str(home / "project")]}))
    assert not tui.is_trusted(home / "project")
    assert cli.main(["web", "--no-open", "--dir", str(home / "project")]) == 1


def test_a_second_start_shows_the_page_that_runs(home, capsys):
    bell, asked = web.Bell(home / "home" / ".local" / "share" / "mentat"), []
    bell.answer(lambda wanted: asked.extend(wanted) or "http://m1.localhost:6767/#code\n/work")
    tui.remember_trust(home / "project")
    try:
        assert cli.main(["web", "--no-open", "--dir", str(home / "project")]) == 0
    finally:
        bell.close()
    out = capsys.readouterr().out
    assert asked == [str(home / "project")] and "already runs, for /work" in out and "http://m1.localhost:6767/#code" in out


@pytest.mark.parametrize("wsl", [True, False])
def test_a_link_goes_to_the_usual_browser(host, monkeypatch, wsl):
    opened = []
    monkeypatch.setattr(webhost, "detect_os", lambda: "wsl" if wsl else "linux")
    monkeypatch.setattr(webhost.starter, "open_link", opened.append)
    host.on_message({"type": "open_link", "url": "https://x.example/"})
    host._jobs.submit(int).result()
    host._jobs.shutdown()
    assert opened == ["https://x.example/"]
    assert ('data-links="windows"' in webhost.page_and_files()[0]("n", "p")) == wsl


def test_the_page_has_every_file_it_names_and_only_scripts_with_its_nonce():
    page, files = webhost.page_and_files()
    html = page("N0", "default-src 'none'")
    names = webhost.re.findall(r'(?:src|href)="/media/([^"]+)"', html)
    assert {*names, "editor.min.js", "term.min.js"} == set(files) and "{{" not in html  # these come with the first file and the first terminal
    scripts = webhost.re.findall(r"<script[^>]*>", html)
    assert ' data-theme="dark">' in html  # the first drawing has it already: no flash
    assert len(scripts) == 6 and all('nonce="N0"' in s for s in scripts) and "host.js" in scripts[1]


def test_the_tab_shows_the_apps_icon_and_a_light_one_in_a_light_browser():
    page, _ = webhost.page_and_files()
    [icon] = webhost.re.findall(r'<link rel="icon"[^>]*href="data:image/svg\+xml;base64,([^"]+)"', page("N0", web.policy("N0")))
    drawn, app = webhost.base64.b64decode(icon).decode(), (webhost.PAGE / "icons" / "mentat.svg").read_text()
    colors = webhost.re.findall(r'(?:fill|stroke)="(#\w+)"', app)
    light = webhost.re.findall(r"#\w+", webhost.LIGHT_ICON)
    assert drawn.startswith(app.strip().removesuffix("</svg>")) and "prefers-color-scheme: light" in drawn
    assert len(light) == len(colors) == 3 and not set(light) & set(colors)


def test_the_box_sees_nothing_of_the_pages_port_and_cannot_stand_in_for_it(monkeypatch):
    """A room copies this computer's servers in, and its own out: not on the page's ports."""
    room = object.__new__(roomnet.RoomNet)
    room.lock, room.proc, room.port, room.inside, room.outside = web.threading.RLock(), "room", 1, {}, {}
    made = []
    monkeypatch.setattr(roomnet, "listening", lambda proc: {web.PORTS[0], 5001} if proc == "room" else {web.PORTS[1], 5002})
    monkeypatch.setattr(roomnet, "_own_proxies", set)
    monkeypatch.setattr(room, "_make", lambda listen, free: made.extend(listen) or {}, raising=False)
    monkeypatch.setattr(roomnet.socket, "create_server", lambda at, **k: made.append(at[1]) or (_ for _ in ()).throw(OSError()))
    room.sync()
    assert sorted(made) == [5001, 5002]


def test_the_socket_that_gives_an_address_is_hidden_from_commands():
    assert any(".local/share/mentat" in str(p) for p in sietch._PRIVATE)


def test_the_key_is_not_in_what_the_agent_gets(host):
    door = web.Door(lambda *a: "", {}, host.on_message, ports=(0,))
    try:
        key = door.redeem(door.address().partition("#")[2])
        with open(f"/proc/{host.proc.pid}/environ", "rb") as env, open(f"/proc/{host.proc.pid}/cmdline", "rb") as argv:
            assert key.encode() not in env.read() + argv.read()
        assert key not in repr(os.environ)
    finally:
        door.close()


def test_an_agent_that_prints_a_lot_while_the_page_sends_a_lot_can_still_be_stopped(tmp_path):
    busy = """
import json, sys, threading, time
def answer():
    for line in sys.stdin: print(json.dumps({"type": "got", "size": len(line)}), flush=True)
threading.Thread(target=answer, daemon=True).start()
for _ in range(20000): print(json.dumps({"type": "token", "text": "x" * 500}), flush=True)
time.sleep(60)
"""
    seen = []
    h = webhost.Host([tmp_path], seen.append, [sys.executable, "-c", busy], State(tmp_path / "state"))
    h.on_message({"type": "webview_ready"})
    began = threading.Thread(target=lambda: [h.on_message({"type": "task", "text": "x" * 300_000}) for _ in range(40)] and h.close(), daemon=True)
    began.start()
    began.join(20)
    assert not began.is_alive()


@pytest.mark.skipif(not approvals.sandbox_ready(), reason="no usable bwrap")
def test_a_sandboxed_command_cannot_ask_for_an_address(request, monkeypatch):
    """Else a command that Qwen runs could say yes to its own next card."""
    home = Path(tempfile.mkdtemp())  # Linux takes no more than 107 characters for the socket's path
    request.addfinalizer(lambda: shutil.rmtree(home))
    project = home / "p"
    project.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    bell = web.Bell(home / ".local" / "share" / "mentat")
    bell.answer(lambda wanted: "an address")
    (project / "ring.py").write_text(f"import socket; s = socket.socket(socket.AF_UNIX); s.connect('{bell.path}'); s.sendall(b'[]\\n'); print(s.recv(999).decode())")
    try:
        plain = subprocess.run([sys.executable, project / "ring.py"], capture_output=True, text=True, timeout=30)
        assert plain.stdout == "an address\n", plain.stderr
        boxed = subprocess.run(approvals.sandbox_argv(f"{sys.executable} ring.py", [project], project, home), capture_output=True, text=True, timeout=30)
        assert not boxed.stdout and "s.connect" in boxed.stderr
    finally:
        bell.close()


# ---------- projects ----------

@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(tui, "_store", lambda: tmp_path / "access.json")


def answer(host, kind, message):
    host.page.clear()
    host.on_message(message)
    until(lambda: kind in host.kinds())
    return next(m for m in host.page if m["type"] == kind)


def test_a_new_project_asks_first_and_starts_there_after_a_yes(host, store, tmp_path):
    new = tmp_path / "new"
    (new / ".mentat").mkdir(parents=True)
    host.on_message({"type": "set_mode", "mode": "ask"})
    before = host.proc
    asked = answer(host, "project_ask", {"type": "project_open", "id": "p1", "path": str(new)})
    assert asked == {"type": "project_ask", "id": "p1", "path": str(new), "name": "new", "rules": True}
    assert host.proc is before and not tui.is_trusted(new)
    ready = answer(host, "ready", {"type": "project_trust", "id": "p2", "path": str(new), "yes": True})
    assert ready["root"] == str(new) and tui.is_trusted(new) and before.poll() is not None
    assert [k for k in host.kinds() if k != "got"][:2] == ["project", "cleared"] and host.mode is None  # each project has its own mode
    listed = answer(host, "projects", {"type": "projects", "id": "p3"})
    assert listed["now"] == str(new) and listed["items"][0]["path"] == str(new)
    left = answer(host, "projects", {"type": "project_forget", "path": str(new)})["items"]
    assert str(new) not in [p["path"] for p in left] and new.is_dir()


def test_what_is_typed_outlives_a_switch_of_projects_and_a_reload(host, store, tmp_path):
    (tmp_path / "b").mkdir()
    tui.remember_trust(tmp_path / "b")
    host.on_message({"type": "draft", "text": "half a"})
    answer(host, "ready", {"type": "project_open", "path": str(tmp_path / "b")})
    host.on_message({"type": "webview_ready"})
    until(lambda: {"type": "insert_input", "text": "half a"} in host.page)


def test_old_words_make_room_for_what_a_terminal_opens(host, store, tmp_path):
    (tmp_path / "b").mkdir()
    host.on_message({"type": "draft", "text": "half a"})
    host.shown = lambda: False
    host.projects.want([tmp_path / "b"])
    assert host.folders == [tmp_path / "b"] and host.draft == ""
    host.on_message({"type": "draft", "text": "half a"})
    host.projects.wanted = [tmp_path]
    host.on_message({"type": "webview_ready"})
    until(lambda: host.folders == [tmp_path])
    assert host.draft == "" and "insert_input" not in host.kinds()


def test_words_of_a_ghost_chat_are_not_kept_in_another_project(host, store, tmp_path):
    (tmp_path / "b").mkdir()
    host.on_message({"type": "draft", "text": "secret"})
    host.ghost = True
    host.open([tmp_path / "b"])
    assert host.draft == ""


@pytest.mark.parametrize("folder, said", [
    ("~", "~"), ("~/Documents", "~/Documents"), ("~/Documents/analysis", "~/Documents/analysis"), ("~/Documents/analysis/2026", "~/Documents/analysis/2026"), ("~/Documents/analysis/2026/may", "~/…/2026/may"),
    ("/", "/"), ("/srv/data", "/srv/data"), ("/srv/data/lab/tablets/new", "/…/tablets/new"),
    ("/mnt/c/Users/alex/Documents", "/mnt/c/Users/alex/Documents"), ("/mnt/c/Users/alex/Documents/lab", "/mnt/c/…/Documents/lab")])
def test_the_list_says_where_a_project_lies_in_few_words(folder, said):
    assert near(Path(folder).expanduser()) == said


def test_a_yes_counts_only_for_the_folder_that_was_asked_about(host, store, tmp_path):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
    host.on_message({"type": "project_trust", "path": str(tmp_path / "a"), "yes": True})
    answer(host, "project_ask", {"type": "project_open", "path": str(tmp_path / "a")})
    host.on_message({"type": "project_trust", "path": str(tmp_path / "b"), "yes": True})
    answer(host, "projects", {"type": "projects"})
    assert tui.trusted_folders() == [] and host.folders == [tmp_path]
    late = answer(host, "project", {"type": "project_trust", "id": "p9", "path": str(tmp_path / "b"), "yes": True})
    assert late["id"] == "p9" and "changed" in late["why"]  # the page isn't left waiting


def test_a_request_that_breaks_still_gets_its_answer(host, monkeypatch):
    part = next(p for p in host.parts if "projects" in p.KINDS)
    monkeypatch.setattr(part, "handle", lambda m: 1 / 0)
    assert "division" in answer(host, "failed", {"type": "projects", "id": "p7"})["why"]


def test_a_tried_mentat_never_takes_the_ports_of_yours(tmp_path, monkeypatch):
    asked = []

    def door(page, files, take, wsl, ports, left):
        asked.append(ports)
        raise web.PortsTaken("taken")

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(web, "Door", door)
    monkeypatch.setattr(devchannel, "my_dir", lambda: tmp_path / "tried")
    for sha in ("", "abc"):
        monkeypatch.setattr(devchannel, "is_me", lambda sha=sha: sha)
        webhost.run([tmp_path], wsl=False, browser=False)
    assert asked == [web.PORTS, (0,)]


@pytest.mark.parametrize("stop, code", [(False, 1), (True, 0)])
def test_an_update_becomes_the_new_version_unless_mentat_is_stopped(tmp_path, monkeypatch, stop, code):
    became, handed, hand = [], [], web.Door.hand

    def slow(self, lock, **more):
        handed.append(more)
        if stop:
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(0.1)
        return hand(self, lock, **more)

    was = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(web, "PORTS", (0,))
    monkeypatch.setattr(web.Door, "hand", slow)
    monkeypatch.setattr(starter, "become", became.append)

    def update():
        until((at := tmp_path / ".local/share/mentat/web.sock").exists)
        caller = web.Bell(at.parent)  # the real starter.ask is out of reach in tests
        until(lambda: caller.ask(again=True) == "again")
        caller._lock.close()

    threading.Thread(target=update, daemon=True).start()
    try:
        assert webhost.run([tmp_path], wsl=False, quiet=True) == code
    finally:
        for s, handler in was.items():
            signal.signal(s, handler)
    assert len(became) == (not stop) and handed == [{"draft": "", "queue": {"items": [], "paused": False}}]
    for left in became:
        os.close(int(left.split()[0]))  # the lock and the sockets went with their objects


@pytest.mark.parametrize("path, why", [(str(Path.home()), "home folder"), ("/no/such/folder", "can't be found")])
def test_a_folder_that_cannot_be_a_project_says_why(host, store, path, why):
    assert why in answer(host, "project", {"type": "project_open", "path": path})["why"]


def test_no_project_changes_during_a_run(host, store, tmp_path):
    (tmp_path / "b").mkdir()
    host.on_message({"type": "task", "text": "work"})
    assert "Stop the run" in answer(host, "project", {"type": "project_open", "path": str(tmp_path / "b")})["why"]


def says(host, say, after=0.0):
    """The page's answer: at once, or `after` seconds after the question, however late that comes on a busy machine."""
    asked = host.kinds().count("project_leave")

    def answer():
        if after:
            until(lambda: host.kinds().count("project_leave") > asked)
            time.sleep(after)
        host.on_message({"type": "project_leave", "say": say})

    threading.Thread(target=answer, daemon=True).start()


def test_a_terminals_project_opens_only_once_the_page_lets_go_of_what_is_typed(host, tmp_path):
    (other := tmp_path / "b").mkdir()
    says(host, "asks", 0.3)   # the page can't save it, so it asks the person
    assert host.projects.want([other]) == webprojects.ASKS and host.folders == [tmp_path]
    says(host, "yes")
    until(lambda: "cleared" in host.kinds())
    assert host.folders == [other] and [k for k in host.kinds() if k in ("project", "cleared")] == ["project", "cleared"]
    says(host, "yes", 0.3)   # nothing is typed there
    assert host.projects.want([tmp_path]) == "" and host.folders == [tmp_path]
    host.shown = lambda: False
    assert host.projects.want([other]) == "" and host.folders == [other]


def test_a_late_yes_does_not_answer_the_next_one_who_asks(host, tmp_path, monkeypatch):
    (other := tmp_path / "b").mkdir()
    real, asked = host.open, threading.Event()
    monkeypatch.setattr(host, "open", lambda folders, then=lambda: None: (real(folders, then), asked.wait(5))[0] if folders == [other] else real(folders, then))
    says(host, "asks", 0.1)
    assert host.projects.want([other]) == webprojects.ASKS
    says(host, "yes")
    until(lambda: host.folders == [other] and "cleared" in host.kinds())
    threading.Timer(0.2, asked.set).start()   # only now that opening ends, and somebody waits already
    says(host, "yes", 1)
    assert host.projects.want([tmp_path]) == "" and host.folders == [tmp_path]


def test_after_a_no_or_a_folder_that_went_nothing_opens(host, tmp_path):
    (other := tmp_path / "b").mkdir()
    says(host, "asks", 0.3)
    assert host.projects.want([other]) == webprojects.ASKS
    host.projects.handle({"type": "project_leave", "say": "no"})
    host.projects.handle({"type": "project_leave", "say": "yes"})   # nobody asked for that one
    assert host.folders == [tmp_path] and "cleared" not in host.kinds()
    says(host, "asks", 0.3)
    host.projects.want([other])
    other.rmdir()
    host.projects.handle({"type": "project_leave", "say": "yes"})
    assert host.folders == [tmp_path] and any("can't be found" in m.get("text", "") for m in host.page if m["type"] == "notice")


def test_a_page_that_does_not_answer_keeps_its_project_until_one_loads(host, tmp_path, monkeypatch):
    monkeypatch.setattr(webprojects, "PATIENCE", 0.4)
    (other := tmp_path / "b").mkdir()
    assert host.projects.want([other]) == webprojects.SILENT and host.folders == [tmp_path]
    host.on_message({"type": "webview_ready"})
    until(lambda: "cleared" in host.kinds())
    assert host.folders == [other]


def test_no_project_is_asked_for_during_a_run(host, tmp_path):
    (tmp_path / "b").mkdir()
    host.on_message({"type": "task", "text": "work"})
    assert host.projects.want([tmp_path / "b"]) == "" and host.folders == [tmp_path] and "project_leave" not in host.kinds()


def test_a_window_closed_a_moment_ago_holds_nothing_up(host, tmp_path):
    """The computer takes one more line for it, so only the next one shows that nobody reads."""
    (other := tmp_path / "b").mkdir()
    door = web.Door(lambda nonce, policy: "", {}, lambda m: None, False, (0,))
    ours, theirs = socket.socketpair()

    def stream():
        with contextlib.suppress(OSError):
            first = iter([lambda line: None, lambda line: None])   # the empty line at the start, and the one that is lost
            door.stream(lambda line: next(first, ours.sendall)(line))
    threading.Thread(target=stream, daemon=True).start()
    try:
        until(lambda: door._tab is not None)
        theirs.close()
        host.publish, host.shown = door.publish, lambda: door._tab is not None
        assert host.projects.want([other]) == "" and host.folders == [other]
    finally:
        door.close()


@pytest.mark.parametrize("waits", [webprojects.ASKS, webprojects.SILENT])
def test_no_new_window_ends_the_page_that_asks(home, capsys, monkeypatch, waits):
    tui.remember_trust(home / "project")
    said, opened = "http://m1.localhost:6767/#code\n/work\n" + waits, []
    bell = web.Bell(home / "home" / ".local" / "share" / "mentat")
    bell.answer(lambda wanted: said)
    try:
        assert cli.main(["web", "--no-open", "--dir", str(home / "project")]) == 0
    finally:
        bell.close()
    out = capsys.readouterr().out
    assert waits in out and ("#code" in out) == (waits == webprojects.SILENT)
    for name, does in {"has_screen": lambda env: True, "start": lambda: True, "ask": lambda folders: said,
                       "open_window": lambda address, wsl: opened.append(address) or True}.items():
        monkeypatch.setattr(starter, name, does)
    monkeypatch.setattr(cli, "detect_os", lambda: "linux")
    assert cli._open_page([home / "project"]) and len(opened) == (waits == webprojects.SILENT)
    assert waits in capsys.readouterr().out


def test_a_mode_comes_back_with_its_project_but_hands_off_never(tmp_path):
    state = State(tmp_path / "state")
    h = webhost.Host([tmp_path], lambda m: None, ["true"], state)
    h._from_page("set_auto_preset", {"id": "careful"})
    h._from_page("set_mode", {"mode": "hands-off", "folders": ["/x"]})
    h.close()
    assert webhost.Host([tmp_path], lambda m: None, ["true"], state).mode == {"type": "set_mode", "mode": "auto", "preset": "careful"}


def test_what_the_page_says_of_an_analysis_reaches_mentat(tmp_path):
    h = webhost.Host([tmp_path], lambda m: None, ["true"], State(tmp_path / "state"))
    for kind, m in (("analysis_open", {"id": "1", "path": "h.mentat"}), ("analysis_run", {"id": "1", "path": "h.mentat", "given": {"press": "P1"}, "charts": ["a"], "asked": True}), ("analysis_stop", {"path": "h.mentat"})):
        assert h._from_page(kind, {"type": kind, **m}) == {"type": kind, **m}
    assert h._from_page("analysis_run", {"path": "h.mentat"}) is None
    h.close()


def test_without_a_project_a_message_waits_in_the_box(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    page = []
    h = webhost.Host([], page.append, ["true"], State(tmp_path / "state"))
    h.on_message({"type": "task", "text": "hello"})
    assert {"type": "cancelled", "back": True, "text": "hello"} in page and h.draft == "hello" and page[-1] == {"type": "project_needed"} and not h.running
    h.close()


def test_settings_reach_an_idle_agent_at_once_and_a_busy_one_after_its_run(host):
    first = host.proc
    host.settings_changed()
    until(lambda: host.up)
    second = host.proc
    host.on_message({"type": "task", "text": "work"})
    host.settings_changed()
    assert first is not second and host.proc is second and host.stale
    host.on_message({"type": "stop"})
    until(lambda: not host.running)
    host.on_message({"type": "task", "text": "more"})
    assert host.proc is not second and not host.stale


def test_files_that_are_being_dropped_hold_the_project_until_the_page_is_a_new_one(host, tmp_path):
    host.on_message({"type": "drop_begin", "id": "1", "files": [{"name": "a.csv", "size": 5}]})
    until(lambda: host.drops.now)
    assert host.busy() == "Files are still being added." and host.drops.piece(f"{host.drops.now.id} 0 0", b"123")
    host.on_message({"type": "webview_ready"})
    until(lambda: not host.drops.now and not list(host.drops.waits.iterdir()))
    assert not host.drops.busy()


def test_a_drop_says_that_the_chats_own_copy_has_not_got_the_file(host, tmp_path):
    (tmp_path / "copy").mkdir()
    for at, apart in ((None, False), (tmp_path / "copy", True)):
        if at:
            host._from_agent({"type": "worktree", "path": str(at), "base": "abc", "branch": "b"})
        host.on_message({"type": "drop_begin", "id": "1", "files": [{"name": "a.csv", "size": 0}]})
        drop = until(lambda: host.drops.now)
        host.page.clear()
        host.on_message({"type": "drop_end", "id": "2", "drop": drop.id})
        assert until(lambda: next((m for m in host.page if m.get("type") == "drop_end"), None))["apart"] is apart
