"""Commands in the sandbox and the abstract sockets outside it (scope.py), and those that print a saved password."""
import os
import re
import socket
import subprocess

import pytest
from test_hands_off import _ui
from test_sietch import place, real  # noqa: F401

from mentat import agent, approvals, focused, scope, sietch

BUS = "unix:abstract=/tmp/dbus-AbC,guid=1"
CALL = "python3 -c \"import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(chr(0) + sys.argv[1]); print(s.recv(9))\" "


@pytest.fixture
def old(monkeypatch):
    """A Linux before 6.12, where the launcher itself says that it can't, and a session bus without a file."""
    monkeypatch.setattr(scope, "_START", scope._START.replace("(0, 0, 1)", "(0, 0, 1 << 60)"))  # a bit that no kernel knows
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", BUS)
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    scope.words.cache_clear(), scope._bus.cache_clear()
    yield
    scope.words.cache_clear(), scope._bus.cache_clear()


def run(place, command):  # noqa: F811
    r = subprocess.run(approvals.sandbox_argv(command, [place[1]], place[1], place[0]), capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout + r.stderr


@real
@pytest.mark.skipif(not scope.words(), reason=f"Linux {os.uname().release} can't scope")
@pytest.mark.parametrize("room", [True, False])
def test_a_command_reaches_no_abstract_socket_outside(place, monkeypatch, room):  # noqa: F811
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    if not room:
        monkeypatch.setattr(sietch.ROOM, "failed", True), monkeypatch.setattr(sietch.ROOM, "closed", False)
    name = f"mentat-test-{os.getpid()}-{room}"
    with socket.socket(socket.AF_UNIX) as s:
        s.bind("\0" + name)
        s.listen()
        code, out = run(place, f"grep -c {name} /proc/net/unix; {CALL}{name}")
        assert code and out.startswith("1\n") and "PermissionError" in out, out  # there, but out of reach
    serve = f"python3 -c \"import socket; s = socket.socket(socket.AF_UNIX); s.bind(chr(0) + '{name}2'); s.listen(); print('up', flush=True); s.accept()[0].send(b'hi')\""
    code, out = run(place, f"{serve} > up & until [ -s up ]; do sleep 0.1; done; {CALL}{name}2")
    assert (code, out) == (0, "b'hi'\n")  # its own ones work


@real
def test_it_stands_after_the_room_and_before_bwrap(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scope, "words", lambda: ("SCOPE",))
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: ["nsenter", "-p", "--"])
    argv = approvals.sandbox_argv("true", [place[1]], place[1], place[0])
    at = argv.index("SCOPE")
    assert argv[at - 1] == "--" and os.path.basename(argv[at + 1]) == "bwrap"
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: ["nsenter", "-p", "-n", "--"])  # its own network: apart already
    assert "SCOPE" not in approvals.sandbox_argv("true", [place[1]], place[1], place[0])


@real
def test_an_older_linux_asks_and_never_runs_it_open(place, old, monkeypatch):  # noqa: F811
    assert scope.words() == () and scope.open_bus() and not approvals.sandbox_ready()
    assert approvals.sandbox_argv("true", [place[1]], place[1], place[0]) is None
    assert sietch.stopped_working() and "6.12" in sietch.missing()
    ui, asked = agent.TerminalUI(allow=agent.default_allow(), color=False), []
    ws = agent.Agent(place[1], "m", ui, incognito=True).ws
    ws.branch_guard = False
    monkeypatch.setattr(ui, "_yes", lambda q, kind="": bool(asked.append(q)))
    for ui.hands_off in ([place[1]], None):
        for command in ("touch made.txt", "python3 -c \"open('made.txt', 'w')\"", "git status && touch made.txt"):
            ws.run_command(command)
            assert asked and not (place[1] / "made.txt").exists(), (ui.hands_off, command)
            asked.clear()
    called = []
    monkeypatch.setattr(focused.stopping, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(sietch, "named", lambda *a: [])
    assert focused.pytest(place[1], ["a.py"], zones=[place[1]]).ok is None and not called  # its own test run doesn't start either


@real
def test_an_older_linux_with_a_bus_in_a_file_goes_on(place, old, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    assert run(place, "echo hi") == (0, "hi\n")


@real
def test_when_the_network_cut_fails_too_it_asks(place, old, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MENTAT_NETGATE", "1")
    assert approvals.sandbox_ready()
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: setattr(sietch.ROOM, "failed", True) or [])
    monkeypatch.setattr(sietch.ROOM, "failed", False)
    assert approvals.sandbox_argv("true", [place[1]], place[1], place[0]) is None


@pytest.mark.parametrize("command", [
    "secret-tool lookup service db", "echo $(secret-tool lookup service db)", "bash -c 'secret-tool search a b'", "kwallet-query -r db kdewallet", "keyctl print 123", "keyctl pipe 123",
    "security find-generic-password -s db -w", "security dump-keychain -d", "gpg --armor --export-secret-keys me", "gh auth token", "X=1 gh auth token | cat", "gh auth status --show-token",
    "printf 'host=github.com\\n' | git credential fill", "pass show db/prod", "cd . && pass show db", "keyring get db me", "op read op://a/b/c", "bw get password db",
    "python3 -c \"import keyring; print(keyring.get_password('db', 'me'))\"", "python3 <<'E'\nfrom keyring import x\nimport keyring\nkeyring.get_password('a', 'b')\nE"])
def test_printing_a_saved_password_asks_every_time(tmp_path, command):
    ui = _ui(tmp_path)
    assert "saved password" in approvals.hands_off_asks(ui, command)
    ui.hands_off = None
    assert "saved password" in approvals.always_ask_reason(command)
    assert approvals.remember_options(ui, command).keys() == {"why"}


@pytest.mark.parametrize("command", [
    "secret-tool store --label=x service db", "secret-tool clear service db", "kwallet-query -l kdewallet", "keyctl show", "security find-generic-password -s db", "gpg --list-secret-keys", "gpg --export me",
    "gh auth status", "gh pr list", "git credential-cache exit", "git config credential.helper", "pass ls", "pass insert db", "npm run pass show", "grep -rn 'secret-tool lookup' docs",
    "git commit -m 'use gh auth token'", "python3 -c \"import keyring; print(keyring.get_keyring())\"", "echo pass show", "man secret-tool"])
def test_the_rest_does_not(tmp_path, command):
    assert not re.search("saved password", approvals.push_overwrites(command))
