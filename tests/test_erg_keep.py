"""Secrets of a sign-in (src/mentat/erg/keep.py), against a stand-in for the password store on its bus, and against the real one where a store answers."""
import os
import socket
import threading
import time

import pytest
from jeepney import DBusAddress, HeaderFields, MessageType, Parser, new_error, new_method_return, new_signal
from jeepney.io import blocking

from mentat.erg import keep, winsql

STORE = os.environ.get("MENTAT_TEST_STORE", "")  # read here, since each test starts without mentat's variables
NAME, SECRET = "snowflake acme token", 'S3cr"et\r\nä'
HOME, PROMPT = "/org/freedesktop/secrets/collection/login", "/org/freedesktop/secrets/prompt/p1"


class Store:
    """The bus and the store in one, as GNOME Keyring: an item in a locked store is listed, and its secret is refused until the person unlocks it."""

    def __init__(self, place):
        self.items, self.calls, self.locked, self.slow, self.there, self.home, self.no = {}, [], False, False, True, HOME, False
        self.mute = self.odd = False
        self.place = os.open(place, os.O_RDONLY)  # a socket's path may have 107 characters
        self.at = f"/proc/self/fd/{self.place}/bus"
        self.s = socket.socket(socket.AF_UNIX)
        self.s.bind(self.at)
        self.s.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                c = self.s.accept()[0]
            except OSError:
                return
            threading.Thread(target=self.talk, args=[c], daemon=True).start()

    def talk(self, c):
        with c, c.makefile("rb") as f:
            f.read(1)
            while (line := f.readline().split()) and line[0] != b"BEGIN":
                c.sendall(b"OK 1234\r\n" if line[0] == b"AUTH" else b"AGREE_UNIX_FD\r\n")
            parser, serial = Parser(), iter(range(1, 999))
            while True:
                while (m := parser.get_next_message()) is None:
                    if not (data := f.read1()):
                        return
                    parser.add_data(data)
                if m.header.message_type is MessageType.method_call:
                    for out in self.answer(m, m.header.fields[HeaderFields.member], m.body, m.header.fields[HeaderFields.path]):
                        c.sendall(out.serialise(serial=next(serial)))

    def answer(self, m, what, body, path):
        if what == "Hello":
            return [new_method_return(m, "s", (":1.1",))]
        if what == "AddMatch":
            return [new_method_return(m)]
        self.calls.append(what)
        if self.slow:
            return []
        if not self.there:
            return [new_error(m, "org.freedesktop.DBus.Error.ServiceUnknown", "s", ("no store",))]
        match what:
            case "OpenSession":
                assert body[0] == "plain"
                if self.odd:
                    return [new_method_return(m)]
                return [new_method_return(m, "vo", (("s", ""), "/session"))]
            case "SearchItems":
                found = [at for at, (about, _) in self.items.items() if body[0].items() <= about.items()]
                return [new_method_return(m, "aoao", ([], found) if self.locked else (found, []))]
            case "ReadAlias":
                return [new_method_return(m, "o", (self.home,))]
            case "Unlock":
                return [new_method_return(m, "aoo", ([], PROMPT) if self.locked else (body[0], "/"))]
            case "Prompt":
                self.locked = self.no
                if self.mute:
                    return [new_method_return(m)]
                return [new_method_return(m), new_signal(DBusAddress(PROMPT, interface="org.freedesktop.Secret.Prompt"), "Completed", "bv", (self.no, ("ao", [])))]
        if self.locked:
            return [new_error(m, "org.freedesktop.Secret.Error.IsLocked", "s", ("locked",))]
        match what:
            case "CreateItem":
                about = body[0]["org.freedesktop.Secret.Item.Attributes"][1]
                at = next((at for at, (old, _) in self.items.items() if old == about), f"{path}/{len(self.items) + 1}")
                self.items[at] = about, bytes(body[1][2])
                return [new_method_return(m, "oo", (at, "/"))]
            case "GetSecret":
                return [new_method_return(m, "(oayays)", (("/session", b"", self.items[path][1], "text/plain"),))]
            case "Delete":
                del self.items[path]
                return [new_method_return(m, "o", ("/",))]
        raise AssertionError(what)


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch, request):
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_again", 0.0)
    monkeypatch.setattr(keep, "_later", 0.0)
    monkeypatch.setattr(keep, "detect_os", lambda: "linux")
    monkeypatch.setenv("HOME", str(tmp_path))
    if request.node.name == "test_a_real_store":
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", STORE)
        yield None
        return
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus,guid=1")
    s, real = Store(tmp_path), blocking.open_dbus_connection
    monkeypatch.setattr(blocking, "open_dbus_connection", lambda bus, **k: real(f"unix:path={s.at}", **k))  # never the real one of this computer
    yield s
    s.s.close()
    os.close(s.place)


def again():
    """As after a new start of mentat."""
    keep._known.clear()


def test_a_secret_is_there_after_a_new_start_and_its_name_is_no_open_text(store):
    assert keep.put(NAME, "an older one") and keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET and keep.find("snowflake other token") is None
    assert len(store.items) == 1 and "acme" not in str(store.items)
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None
    again()
    assert keep.find(NAME) is None and not store.items


def test_what_secret_tool_kept_is_still_found(store):
    store.items[HOME + "/1"] = keep._about(NAME) | {"xdg:schema": "org.freedesktop.Secret.Generic"}, SECRET.encode()
    assert keep.find(NAME) == SECRET
    keep.put(NAME, "new")
    assert [kept for _, kept in store.items.values()] == [b"new"]


def test_a_locked_store_asks_the_person(store):
    keep.put(NAME, SECRET)
    again()
    store.locked = True
    assert keep.find(NAME) == SECRET
    store.locked = True
    assert keep.put(NAME, "new")
    store.locked = True
    keep.drop(NAME, "new")
    assert keep.find(NAME) is None and not store.items


def test_a_person_who_does_not_unlock_it_is_asked_once(store):
    keep.put(NAME, SECRET)
    again()
    store.locked = store.no = True
    assert keep.find(NAME) is None
    assert not keep.put(NAME, "new") and keep.find(NAME) == "new"
    assert store.calls.count("Prompt") == 1


@pytest.mark.parametrize("known", ["old", "new"])
def test_a_refused_one_leaves_the_newer_one_of_another_window_or_chat(store, known):
    keep.put(NAME, "new")
    keep._known[NAME] = known
    keep.drop(NAME, "old")
    assert keep.find(NAME) == "new"


def test_a_store_that_never_answers_is_waited_for_once(store, monkeypatch):
    monkeypatch.setattr(keep, "_WAIT", 1)
    store.slow = True
    start = time.monotonic()
    assert keep.find(NAME) is None
    assert not keep.put(NAME, SECRET) and keep.find(NAME) == SECRET
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None and time.monotonic() - start < 10 and len(store.calls) == 1
    store.slow = False
    monkeypatch.setattr(keep, "_again", 0.0)  # the pause is over
    assert keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET


@pytest.mark.parametrize("bus", [None, "", "unix:abstract=/tmp/dbus-x,guid=1", "unix:path=/run/user/1000/bus;unix:abstract=/tmp/dbus-x", "unix:path=/home/me/bus", "unix:path=/run/../home/me/bus",
                                 "unix:path=/run/user/1000/bus,abstract=evil", "unix:path=/run/user/1000/bus,path=/home/me/bus", "unix:path=/run/%2e%2e/home/me/bus"])
def test_without_a_store_that_the_sandbox_hides_it_is_known_until_mentat_ends(store, monkeypatch, bus):
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    if bus is None:
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    else:
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    assert not keep.put(NAME, SECRET) and keep.find(NAME) == SECRET and not store.calls
    again()
    assert keep.find(NAME) is None


def test_a_question_that_nobody_answers_ends(store, monkeypatch):
    monkeypatch.setattr(keep, "_WAIT", 1)
    store.locked = store.mute = True
    assert not keep.put(NAME, SECRET) and not keep.put(NAME, SECRET) and store.calls.count("Prompt") == 1


@pytest.mark.parametrize("what", [{"there": False}, {"home": "/"}, {"odd": True}])
def test_a_computer_with_no_store_says_so_at_once_and_asks_nothing(store, what):
    vars(store).update(what)
    start = time.monotonic()
    assert not keep.put(NAME, SECRET) and keep.find(NAME) == SECRET
    assert time.monotonic() - start < 2 and "Prompt" not in store.calls and "CreateItem" not in store.calls


def test_a_bus_that_is_not_there_is_no_store(store, monkeypatch):
    monkeypatch.setattr(blocking, "open_dbus_connection", lambda bus, **k: (_ for _ in ()).throw(FileNotFoundError(bus)))
    assert not keep.put(NAME, SECRET) and keep.find(NAME) == SECRET


def test_the_usual_place_of_the_bus_counts(store, monkeypatch):
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET


# Turns the text round and writes it in hex, which is enough to see that nothing is kept as it was
POWERSHELL = """#!/usr/bin/env python3
import pathlib, sys, time
here = pathlib.Path(__file__).parent
with open(here / "calls", "a") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
text = sys.stdin.read().strip()
if (here / "slow").exists(): time.sleep(20)
if (here / "blocked").exists(): sys.exit("blocked: " + text)
print(bytes.fromhex(text).decode()[::-1] if "ConvertTo-SecureString;" in sys.argv[-1] else text[::-1].encode().hex())
"""


@pytest.fixture
def windows(store, tmp_path, monkeypatch):
    """WSL: no store on the bus, and Windows' PowerShell."""
    store.there = False
    exe = tmp_path / "powershell.exe"
    exe.write_text(POWERSHELL)
    exe.chmod(0o755)
    monkeypatch.setattr(winsql, "_WINDOWS", str(exe))
    monkeypatch.setattr(keep, "detect_os", lambda: "wsl")
    return tmp_path


def test_in_wsl_windows_encrypts_it(windows):
    assert keep.put(NAME, "an older one") and keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET and keep.find("snowflake other token") is None
    [at] = (windows / ".local/share/mentat/kept").iterdir()
    assert at.stat().st_mode & 0o777 == 0o600 and at.parent.stat().st_mode & 0o777 == 0o700 and "S3cr" not in at.read_text()
    assert "S3cr" not in (calls := (windows / "calls").read_text()) and "acme" not in calls
    keep.drop(NAME, "an older one")
    assert keep.find(NAME) == SECRET
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None and not at.exists()


def test_in_wsl_it_is_on_the_disk_before_it_takes_its_place(windows, monkeypatch):
    done, sync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (sync(fd), done.append(os.fstat(fd).st_size > 64)))
    monkeypatch.setattr(os, "replace", lambda a, b: (replace(a, b), done.append("replaced")))
    assert keep.put(NAME, SECRET) and done == [True, "replaced"]


def test_in_wsl_one_secret_is_no_other(windows):
    keep.put(NAME, SECRET)
    os.replace(keep._sealed(NAME), keep._sealed("another"))
    assert keep.find("another") is None


def test_in_wsl_a_brief_one_costs_no_call(windows):
    assert not keep.put(NAME, SECRET, brief=True) and keep.find(NAME) == SECRET and not (windows / "calls").exists()
    again()
    assert keep.find(NAME) is None


def test_a_store_that_comes_later_takes_the_place_of_what_windows_encrypted(windows, store):
    assert keep.put(NAME, "an old one")
    store.there = True
    assert keep.put(NAME, SECRET) and not keep._sealed(NAME).exists()


def test_a_sign_in_of_another_window_stays_while_an_old_one_is_looked_at(windows, monkeypatch):
    assert keep.put(NAME, "an old one")
    real = keep._windows

    def slow(script, text):
        said = real(script, text)
        keep._sealed(NAME).write_text("a new one")
        return said
    monkeypatch.setattr(keep, "_windows", slow)
    keep.drop(NAME, "an old one")
    assert keep._sealed(NAME).read_text() == "a new one"


@pytest.mark.parametrize("how", ["blocked", "gone", "slow"])
def test_where_windows_does_not_answer_it_is_known_until_mentat_ends(windows, monkeypatch, how):
    monkeypatch.setattr(keep, "_WAIT", 1)
    (windows / "powershell.exe").unlink() if how == "gone" else (windows / how).touch()
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    start = time.monotonic()
    assert not keep.put(NAME, SECRET) and not keep.put(NAME, SECRET) and keep.find(NAME) == SECRET
    assert time.monotonic() - start < 2.5 and not (windows / ".local").exists()


def test_a_computer_that_is_not_wsl_never_asks_windows(windows, monkeypatch):
    monkeypatch.setattr(keep, "detect_os", lambda: "linux")
    assert not keep.put(NAME, SECRET) and not (windows / "calls").exists()


@pytest.mark.skipif(not STORE, reason="only where MENTAT_TEST_STORE is the DBUS_SESSION_BUS_ADDRESS of a real store")
def test_a_real_store():
    name = "mentat's own test"
    try:
        assert keep.put(name, SECRET * 400)
        again()
        assert keep.find(name) == SECRET * 400
    finally:
        keep.drop(name, SECRET * 400)
    assert keep.find(name) is None
