"""Starting mentat without VS Code (src/mentat/starter.py), with a made-up home and stand-ins for every other program."""
import json
import os
import signal
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("mentat's page runs on Linux and WSL", allow_module_level=True)

from mentat import starter, web

REAL = {name: getattr(starter, name) for name in ("ask", "remove")}  # conftest.py keeps other tests off them
SRC = Path(starter.__file__).resolve().parents[1]
ADDRESS = "http://m1.localhost:6767/#the-code"
LOG = f"""#!{sys.executable}
import json, os, sys
with open(sys.argv[0] + ".log", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\\n")
"""
SYSTEMCTL = LOG + """
wants = os.path.expanduser("~/.config/systemd/user/default.target.wants/mentat.service")
word = sys.argv[2]
if os.path.exists(sys.argv[0] + ".fail"): sys.exit("no bus")
if word == "enable":
    os.makedirs(os.path.dirname(wants), exist_ok=True)
    if not os.path.islink(wants): os.symlink("../mentat.service", wants)
if word == "disable": os.unlink(wants)
if word == "show-environment": print("LANG=C\\nDISPLAY=:5\\nDBUS_SESSION_BUS_ADDRESS=unix:path=/run/bus")
"""
BROWSER = LOG + """
import http.client
address = sys.argv[-1].removeprefix("--app=").removeprefix("http://")
host, _, path = address.partition("/")
con = http.client.HTTPConnection(host)
con.request("GET", "/" + path)
try: got = con.getresponse()
except OSError: sys.exit(1)
with open(sys.argv[0] + ".went", "w") as f: f.write(got.getheader("Location") or "")
"""
POWERSHELL = LOG + """
said, saved = sys.stdin.readline(), sys.argv[0] + ".lnk"
with open(sys.argv[0] + ".stdin", "a") as f: f.write(said)
if "WScript" in sys.argv[-1]:
    v = json.loads(said)
    if v["do"] == "put": open(saved, "w").write(v["arguments"])
    elif os.path.exists(saved): print(open(saved).read() if v["do"] == "show" else os.unlink(saved) or "removed")
if "Get-NetTCPConnection" in sys.argv[-1]: print(os.environ.get("LISTENS", ""))
"""
# In place of `python -P -m mentat web --serve`: a page that answers until it is stopped
PAGE = f"""#!{sys.executable}
import os, signal, sys
sys.path.insert(0, {str(SRC)!r})
from pathlib import Path
from mentat import web
open(sys.argv[0] + ".pid", "w").write(str(os.getpid()))
if sys.argv[1:] != ["-P", "-m", "mentat", "web", "--serve"]: sys.exit(3)
bell = web.Bell(Path.home() / ".local/share/mentat")
if not bell.held: sys.exit(4)
bell.answer(lambda: {ADDRESS!r} + "\\n/work")
signal.pause()
"""


@pytest.fixture
def pc(tmp_path, monkeypatch):
    home, fakes = tmp_path / "home", tmp_path / "bin"
    mentat = home / ".local" / "bin" / "mentat"
    mentat.parent.mkdir(parents=True)
    fakes.mkdir()
    mentat.touch()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(fakes))  # nothing of the real computer
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "SUDO_USER", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(starter, "program", lambda: mentat)
    monkeypatch.setattr(starter, "BOOTED", tmp_path)
    monkeypatch.setattr(starter, "detect_os", lambda: "linux")
    for name, real in REAL.items():
        monkeypatch.setattr(starter, name, real)

    def fake(name, text):
        (fakes / name).write_text(text)
        (fakes / name).chmod(0o755)
        return fakes / name

    def log(name):
        file = fakes / f"{name}.log"
        return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []
    fake("systemctl", SYSTEMCTL)
    fake("loginctl", LOG)
    it = SimpleNamespace(home=home, bin=fakes, mentat=mentat, fake=fake, log=log)
    yield it
    if (pid := fakes / "page.pid").exists():
        try:
            os.kill(int(pid.read_text()), signal.SIGKILL)
        except ProcessLookupError:
            pass


# ---------- the app menu ----------

def test_the_entry_starts_mentat_and_an_old_one_is_repaired(pc):
    file, icon = pc.home / ".local/share/applications/mentat.desktop", pc.home / ".local/share/icons/hicolor/scalable/apps/mentat.svg"
    assert not starter.installed(False)
    assert "app menu" in starter.install(False)[0] and starter.installed(False)
    lines = file.read_text().splitlines()
    assert f'Exec="{pc.mentat}" web --app' in lines and f"Icon={icon}" in lines and b"<svg" in icon.read_bytes()
    file.write_text(file.read_text().replace(str(pc.mentat), "/gone/mentat"))
    assert not starter.installed(False)
    starter.install(False)
    assert starter.installed(False)
    assert len(starter.remove(False)) == 1 and not file.exists() and not icon.exists() and starter.remove(False) == []


def test_an_entry_that_someone_else_made_stays(pc):
    file = pc.home / ".local/share/applications/mentat.desktop"
    file.parent.mkdir(parents=True)
    file.write_text("[Desktop Entry]\nName=mine\n")
    assert "No app entry" in starter.install(False)[0] and not starter.installed(False)
    assert starter.remove(False) == [] and "Name=mine" in file.read_text()


def test_the_entry_is_valid_also_with_an_odd_path(pc):
    entry = starter._entry(Path('/home/a b/100%/$x"y/mentat'))
    assert r'Exec="/home/a b/100%%/\\$x\\"y/mentat" web --app' in entry.splitlines()
    if os.path.exists(check := "/usr/bin/desktop-file-validate"):
        (pc.home / "x.desktop").write_text(entry)
        assert subprocess.run([check, pc.home / "x.desktop"], capture_output=True, text=True, check=True).stdout == ""


def test_nothing_is_made_for_root_by_sudo_or_without_the_command(pc, monkeypatch):
    monkeypatch.setattr(starter.os, "geteuid", lambda: 0)
    monkeypatch.setenv("SUDO_USER", "me")
    assert starter.install(False) == [starter.SUDO]
    with pytest.raises(ValueError, match="without sudo"):
        starter.boot(True)
    monkeypatch.delenv("SUDO_USER")
    monkeypatch.setattr(starter, "program", lambda: None)
    assert "isn't installed" in starter.install(False)[0] and not starter.installed(False)
    assert not (pc.home / ".local/share").exists() and not (pc.home / ".config").exists()


def test_the_windows_shortcut_is_made_shown_and_removed(pc, monkeypatch):
    pc.fake("powershell.exe", POWERSHELL)
    assert not starter.installed(True)
    assert "Start menu" in starter.install(True)[0] and starter.installed(True)
    made = (pc.bin / "powershell.exe.lnk").read_text()
    assert made.startswith('-d "Ubuntu-24.04" -u "') and made.endswith(f'-- bash -lc "exec {pc.mentat} web --app"')
    assert starter.remove(True) == ["mentat is out of the Windows Start menu"] and starter.remove(True) == []
    monkeypatch.delenv("WSL_DISTRO_NAME")
    assert "No app entry" in starter.install(True)[0]
    assert '"' not in starter.SHORTCUT + starter.WINDOW + starter.LISTENS  # lost on the way to Windows


# ---------- the start with the computer ----------

def test_boot_makes_a_service_and_off_keeps_it_for_the_icon(pc, monkeypatch, capsys):
    monkeypatch.setenv("PATH", f"{pc.bin}:/home/x/.cache/uv/archive-v0/1/bin:/opt/node:{pc.bin}")
    assert starter.boot() is False and starter.boot(False) is False and pc.log("systemctl") == [] and not starter.declined()
    assert starter.boot(True) is True is starter.boot()
    unit = (pc.home / ".config/systemd/user/mentat.service").read_text()
    assert f'ExecStart="{pc.mentat}" web --serve' in unit and f'Environment="PATH={pc.bin}:/opt/node"' in unit
    assert "Restart=on-failure" in unit and "StartLimitBurst=" in unit
    assert pc.log("systemctl") == [["--user", "daemon-reload"], ["--user", "enable", "mentat.service"]]
    assert pc.log("loginctl")[0][:2] == ["--no-ask-password", "enable-linger"] and capsys.readouterr().out == ""
    assert not starter.declined() and starter.boot(False) is False is starter.boot() and starter.declined()
    assert pc.log("systemctl")[-1] == ["--user", "disable", "mentat.service"]  # what runs now goes on
    assert (pc.home / ".config/systemd/user/mentat.service").exists()
    starter.boot(True)
    assert starter.remove(False) == ["mentat no longer starts with the computer"] and not starter.boot()
    assert not (pc.home / ".config/systemd/user/mentat.service").exists()


def test_boot_says_why_it_cannot(pc, monkeypatch, capsys):
    pc.fake("loginctl", "#!/bin/sh\nexit 1\n")
    assert starter.boot(True) and "sudo loginctl enable-linger" in capsys.readouterr().out
    starter.boot(False)
    (pc.bin / "systemctl.fail").touch()
    with pytest.raises(ValueError, match="no bus"):
        starter.boot(True)
    monkeypatch.setattr(starter, "BOOTED", pc.home / "none")
    with pytest.raises(ValueError, match="systemd"):
        starter.boot(True)
    monkeypatch.setattr(starter, "detect_os", lambda: "wsl")
    with pytest.raises(ValueError, match="Windows starts WSL"):
        starter.boot(True)
    assert starter.boot() is False


# ---------- the page that runs ----------

def test_start_waits_until_the_page_answers(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    assert starter.ask() is None and starter.running() is None
    assert starter.start() and starter.running() == 6767 and starter.ask() == f"{ADDRESS}\n/work"
    pid = (pc.bin / "page.pid").read_text()
    assert starter.start() and (pc.bin / "page.pid").read_text() == pid  # the same one
    os.kill(int(pid), signal.SIGKILL)
    os.waitpid(int(pid), 0)
    assert (pc.home / ".local/share/mentat/web.sock").exists()
    assert starter.ask() is None and not (pc.home / ".local/share/mentat/web.sock").exists()
    assert starter.start() and starter.running() == 6767


def test_start_goes_through_the_service_when_there_is_one(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    starter.boot(True)
    page = f"\nif word == 'start':\n    if os.fork() == 0:\n        os.close(1), os.close(2)\n        os.execv({str(pc.bin / 'page')!r}, ['page', '-P', '-m', 'mentat', 'web', '--serve'])\n"
    pc.fake("systemctl", SYSTEMCTL + page)
    assert starter.start() and pc.log("systemctl")[-2:] == [["--user", "reset-failed", "mentat.service"], ["--user", "start", "mentat.service"]]


def test_start_gives_up_when_the_page_ends(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", "#!/bin/sh\nexit 1\n")))
    monkeypatch.setattr(starter, "PATIENCE", 600)
    assert starter.start() is False


# ---------- the window ----------

def test_the_browser_gets_the_address_and_the_command_line_does_not(pc):
    pc.fake("chromium", BROWSER)
    pc.fake("xdg-open", BROWSER)
    assert starter.open_window(ADDRESS, False)
    (words,) = pc.log("chromium")
    assert words[0].startswith("--app=http://127.0.0.1:") and "the-code" not in str(words) and pc.log("xdg-open") == []
    assert (pc.bin / "chromium.went").read_text() == ADDRESS
    (pc.bin / "chromium").unlink()
    assert starter.open_window(ADDRESS, False)  # a tab in the browser they use
    assert (pc.bin / "xdg-open.went").read_text() == ADDRESS and "the-code" not in str(pc.log("xdg-open"))


def test_another_account_that_reads_the_command_line_gets_nothing(pc, monkeypatch):
    pc.fake("chromium", BROWSER)
    pc.fake("xdg-open", BROWSER)
    monkeypatch.setattr(web, "owner", lambda peer, here: os.getuid() + 1)
    assert starter.open_window(ADDRESS, False) is False
    assert pc.log("chromium") and pc.log("xdg-open") and not list(pc.bin.glob("*.went"))


def test_it_works_once_and_only_with_the_token(pc):
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None

    def get(path):
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.build_opener(Stay, urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{once.server_port}{path}", timeout=10)
        return e.value.code, e.value.headers["Location"]

    with starter._Once(ADDRESS) as once:
        starter.threading.Thread(target=once.serve_forever, args=(0.05,), daemon=True).start()
        assert get("/mentat") == get("/mentat?x") == (403, None) and not once.opened.is_set()
        assert get(f"/mentat?{once.token}") == (303, ADDRESS) and once.opened.is_set()
        assert get(f"/mentat?{once.token}") == (403, None)
        once.shutdown()


def test_without_a_screen_there_is_no_window(pc, monkeypatch):
    pc.fake("chromium", BROWSER)
    monkeypatch.delenv("DISPLAY")
    assert starter.screen()["DISPLAY"] == ":5" and starter.screen()["HOME"] == str(pc.home)  # from the session, for a service
    (pc.bin / "systemctl.fail").touch()
    assert starter.open_window(ADDRESS, False) is False and pc.log("chromium") == []


def test_windows_gets_the_address_on_stdin(pc):
    assert starter.open_window(ADDRESS, True) is False  # no PowerShell
    pc.fake("powershell.exe", POWERSHELL)
    assert starter.open_window(ADDRESS, True)
    assert "the-code" not in str(pc.log("powershell.exe")) and (pc.bin / "powershell.exe.stdin").read_text() == ADDRESS + "\n"


# ---------- the port ----------

def test_a_taken_port_is_named_and_the_next_one_suggested(pc, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as one, socket.create_server(("127.0.0.1", 0)) as two:
        taken, free = one.getsockname()[1], two.getsockname()[1]
        name = starter.who_has(taken, False)
        assert name and not name.startswith("python")  # this test's own program, such as pytest
        two.close()
        assert starter.who_has(free, False) is None and starter.suggest((taken, free)) == free
        assert starter.suggest((taken,)) not in (taken, 0)
    with socket.socket() as held:  # kept, without a server on it
        held.bind(("127.0.0.1", 0))
        assert starter.who_has(held.getsockname()[1], False) == ""


def test_in_wsl_windows_is_asked_too(pc, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    assert starter.who_has(port, True) is None  # Windows doesn't say
    pc.fake("powershell.exe", POWERSHELL)
    for said, name in (("by Spotify", "Spotify"), ("by ", ""), ("by wslrelay", None), ("", None)):
        monkeypatch.setenv("LISTENS", said)
        assert starter.who_has(port, True) == name
    assert f"-LocalPort {port} " in pc.log("powershell.exe")[-1][-1]
