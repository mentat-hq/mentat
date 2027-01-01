"""Starting mentat without VS Code (src/mentat/starter.py), with a made-up home and stand-ins for every other program."""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("mentat's page runs on Linux and WSL", allow_module_level=True)

from mentat import cli, settings, starter, web

REAL = {name: getattr(starter, name) for name in ("ask", "remove", "renew")}  # conftest.py keeps other tests off them
SRC = Path(starter.__file__).resolve().parents[1]
ADDRESS = "http://m1.localhost:6767/#the-code"
WAYLAND = "chrome-127.0.0.1__mentat-Default.desktop"  # the name of mentat's window on Wayland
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
    elif os.path.exists(saved): print(os.unlink(saved) or "removed" if v["do"] == "remove" else "yes" if open(saved).read() == v["arguments"] else "")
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
signal.signal(signal.SIGTERM, lambda *a: sys.exit())
bell.answer(lambda folders: {ADDRESS!r} + "\\n" + (", ".join(folders) or "/work"))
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
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "SUDO_USER", "WAYLAND_DISPLAY", "VIRTUAL_ENV"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(starter, "program", lambda: mentat)
    monkeypatch.setattr(starter, "BOOTED", tmp_path)
    monkeypatch.setattr(starter, "LINGER", tmp_path / "linger")
    monkeypatch.setattr(starter, "SNAP", tmp_path / "snap-chromium")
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
    file, icon = pc.home / f".local/share/applications/{WAYLAND}", pc.home / ".local/share/icons/hicolor/scalable/apps/mentat.svg"
    assert not starter.installed(False)
    assert "app menu" in starter.install(False)[0] and starter.installed(False)
    lines = file.read_text().splitlines()
    assert f'Exec="{pc.mentat}" web --app' in lines and f"Icon={icon}" in lines and b"<svg" in icon.read_bytes()
    file.write_text(file.read_text().replace(str(pc.mentat), "/gone/mentat"))
    assert not starter.installed(False)
    starter.install(False)
    assert starter.installed(False)
    assert len(starter.remove(False)) == 1 and not file.exists() and not icon.exists() and starter.remove(False) == []


def test_a_full_disk_leaves_no_empty_icon(pc, monkeypatch):
    starter.install(False)
    icon, whole, write = starter._icon(), starter._icon().read_bytes(), Path.write_bytes

    def full(self, data):  # room for the entry, not for the icon
        write(self, b"" if (no_room := self.name.startswith("mentat.svg")) else data)
        if not no_room:
            return
        raise OSError(28, "No space left on device")
    icon.write_bytes(b"")  # what an older mentat left there
    assert not starter.installed(False)
    starter.install(False)
    assert icon.read_bytes() == whole and starter.installed(False)
    monkeypatch.setattr(Path, "write_bytes", full)
    assert "No space left" in starter.install(False)[0]
    assert icon.read_bytes() == whole and starter.installed(False) and [f.name for f in icon.parent.iterdir()] == ["mentat.svg"]


def test_the_dock_can_tell_and_pin_mentats_window(pc, tmp_path, monkeypatch):
    """The names were measured with Chrome 159 and Chromium 159 on Ubuntu 26.04, and with Chromium on X11. The dock finds an
    entry by its file name or StartupWMClass, takes only the file name for the snap, and pins no hidden entry."""
    apps = pc.home / ".local/share/applications"

    def shown():
        """File name and StartupWMClass of the visible entry, and how many there are in all."""
        texts = {f.name: f.read_text() for f in apps.iterdir()}
        (name, text), = [x for x in texts.items() if "NoDisplay=true" not in x[1]]
        assert all(f'Exec="{pc.mentat}" web --app' in x for x in texts.values())  # also what a hidden one starts
        return name, "".join(x.partition("=")[2] for x in text.splitlines() if x.startswith("StartupWMClass=")), len(texts)

    apps.mkdir(parents=True)
    for old in ("mentat", "mentat-window", "mentat-window-2"):
        (apps / f"{old}.desktop").write_text(starter.MARK + "\n[Desktop Entry]\n")
    assert not starter.installed(False)
    starter.install(False)  # takes the old ones away
    assert shown() == (WAYLAND, "127.0.0.1__mentat", 1) and starter.installed(False)
    pc.fake("microsoft-edge", BROWSER)
    assert not starter.installed(False)
    starter.install(False)
    assert shown() == ("ms" + WAYLAND.replace("chrome", "edge"), "127.0.0.1__mentat", 1)

    pc.fake("chromium", BROWSER)
    starter.SNAP.touch()
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    def opened():
        assert starter.open_window(ADDRESS, False) and starter.installed(False)  # opening repairs the entry
        return shown()[0], "--ozone-platform=x11" in pc.log("chromium")[-1]
    assert opened() == (WAYLAND, False) and shown() == (WAYLAND, "", 2)
    monkeypatch.delenv("WAYLAND_DISPLAY")
    assert opened() == ("127.0.0.1__mentat.desktop", True)  # an X11 desktop
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert starter.installed(False) and starter.install(False) and shown()[0] == "127.0.0.1__mentat.desktop"  # only a window changes it
    assert opened() == (WAYLAND, False)
    (apps / "mentat.desktop").write_text(starter.MARK)
    assert not starter.installed(False)  # an old one beside it
    assert starter.remove(False) and not list(apps.iterdir()) and not starter.forget()
    (apps / "127.0.0.1__mentat.desktop").write_text("[Desktop Entry]\n")
    assert "isn't mentat's" in starter.install(False)[0]


def test_a_pin_in_the_dock_follows_mentats_entry(pc, monkeypatch):
    """GNOME forgets a pin whose entry is hidden: up to 0.2.1252 the one for X11 could be the visible one on a Wayland desktop."""
    pins = pc.home / "pins"
    pc.fake("gsettings", LOG + f"""
if sys.argv[1] == "get": print(open({str(pins)!r}).read())
else: open({str(pins)!r}, "w").write(sys.argv[4])
""")
    pc.fake("chromium", BROWSER)
    starter.SNAP.touch()
    x11 = "127.0.0.1__mentat.desktop"
    pins.write_text(f"['firefox.desktop', '{x11}', 'code.desktop']")
    starter.install(False, True)
    assert [w[0] for w in pc.log("gsettings")] == ["get"]  # it shows: nothing to change
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert starter.open_window(ADDRESS, False)
    assert pins.read_text() == f"['firefox.desktop', '{WAYLAND}', 'code.desktop']"
    for other in ("@as []", "['firefox.desktop']", f"['{x11}', '{WAYLAND}']"):  # not pinned stays so, and none twice
        pins.write_text(other)
        starter.install(False, False)
        assert pins.read_text() == other


def test_an_entry_that_someone_else_made_stays(pc):
    file = pc.home / f".local/share/applications/{WAYLAND}"
    file.parent.mkdir(parents=True)
    file.write_text("[Desktop Entry]\nName=mine\n")
    assert "No app entry" in starter.install(False)[0] and not starter.installed(False)
    assert starter.remove(False) == [] and "Name=mine" in file.read_text()


def test_the_entry_is_valid_also_with_an_odd_path(pc, monkeypatch):
    entry = starter._entry(Path("/home/a b/Müller (1)/mentat"))
    assert 'Exec="/home/a b/Müller (1)/mentat" web --app' in entry.splitlines()
    assert 'ExecStart="/home/a b/Müller (1)/mentat" web --serve' in starter._service(Path("/home/a b/Müller (1)/mentat"))
    if os.path.exists(check := "/usr/bin/desktop-file-validate"):
        (pc.home / "x.desktop").write_text(entry)
        assert subprocess.run([check, pc.home / "x.desktop"], capture_output=True, text=True, check=True).stdout == ""
    for odd in "'\"\\$`%\n":  # they mean something else in one of the files
        monkeypatch.setattr(starter, "program", lambda odd=odd: Path(f"/home/a{odd}b/mentat"))
        assert "can't be in the path" in starter.install(False)[0] and "can't be in the path" in starter.install(True)[0]
        with pytest.raises(ValueError, match="can't be in the path"):
            starter.boot(True)
    assert not (pc.home / ".config/systemd").exists()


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
    assert made.startswith("-d Ubuntu-24.04 -u ") and made.endswith(f'-- bash -lc "exec {pc.mentat} web --app"')
    assert starter.remove(True) == ["mentat is out of the Windows Start menu"] and starter.remove(True) == []
    assert all(json.loads(line)["distro"] == "Ubuntu-24.04" for line in (pc.bin / "powershell.exe.stdin").read_text().splitlines())
    monkeypatch.delenv("WSL_DISTRO_NAME")
    assert "No app entry" in starter.install(True)[0]
    assert '"' not in starter.SHORTCUT + starter.WINDOW + starter.LISTENS  # lost on the way to Windows


# ---------- the start with the computer ----------

def test_boot_makes_a_service_and_off_keeps_it_for_the_icon(pc, monkeypatch, capsys):
    monkeypatch.setenv("PATH", f"{pc.bin}:/home/x/.cache/uv/archive-v0/1/bin:/opt/node:{pc.bin}")
    assert starter.boot() is False and not starter.declined() and pc.log("systemctl") == []
    assert starter.boot(True) is True is starter.boot()
    unit = (pc.home / ".config/systemd/user/mentat.service").read_text()
    assert f'ExecStart="{pc.mentat}" web --serve' in unit and f'Environment="PATH={pc.bin}:/opt/node"' in unit
    assert "Restart=on-failure" in unit and "StartLimitBurst=" in unit
    assert pc.log("systemctl") == [["--user", "daemon-reload"], ["--user", "enable", "mentat.service"]]
    assert pc.log("loginctl")[0][:2] == ["--no-ask-password", "enable-linger"] and "before you log in" in capsys.readouterr().out
    assert not starter.declined() and starter.boot(False) is False is starter.boot() and starter.declined()
    assert pc.log("systemctl")[-1] == ["--user", "disable", "mentat.service"]  # what runs now goes on
    assert (pc.home / ".config/systemd/user/mentat.service").exists()
    (pc.bin.parent / "linger").mkdir()
    (pc.bin.parent / "linger" / starter._name()).touch()
    starter.boot(True)
    assert len(pc.log("loginctl")) == 1 and capsys.readouterr().out == ""  # it is on already
    assert starter.remove(False)[0] == "mentat no longer starts with the computer" and not starter.boot()
    assert not (pc.home / ".config/systemd/user/mentat.service").exists()


def test_the_service_never_finds_a_program_in_a_project(pc, monkeypatch):
    keep = [pc.home / ".nvm/versions/bin", pc.bin.parent / "opt/go/bin"]
    drop = [pc.home / "code/x/node_modules/.bin", pc.bin.parent / "venv/bin", pc.bin.parent / "trusted/bin", pc.bin.parent / "link", pc.bin.parent / "100%"]
    for git in (pc.home, pc.home / ".nvm", pc.home / "code/x"):
        (git / ".git").mkdir(parents=True)
    drop[2].mkdir(parents=True)
    drop[3].symlink_to(drop[2])
    monkeypatch.setenv("VIRTUAL_ENV", str(drop[1].parent))
    monkeypatch.setattr(starter.tui, "trusted_folders", lambda: [str(pc.home), str(drop[2].parent)])
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, [pc.bin, ".", *drop, *keep])))
    assert starter._path() == os.pathsep.join(map(str, [pc.bin, *keep]))
    starter.boot(True)
    monkeypatch.setenv("PATH", f"{pc.bin}:/another")  # an update, started from anywhere
    starter.boot(True)
    assert starter._path() == os.pathsep.join(map(str, [pc.bin, *keep]))


def test_off_is_remembered_before_it_was_ever_on(pc):
    assert starter.boot(False) is False and starter.declined() and pc.log("systemctl") == []


def test_boot_says_why_it_cannot(pc, monkeypatch, capsys):
    pc.fake("loginctl", "#!/bin/sh\nexit 1\n")
    assert starter.boot(True) and "sudo loginctl enable-linger" in capsys.readouterr().out
    (pc.bin / "systemctl.fail").touch()
    with pytest.raises(ValueError, match="no bus"):
        starter.boot(True)
    assert starter.boot()  # it was on, and stays on
    (pc.bin / "systemctl.fail").unlink()
    starter.boot(False)
    (pc.bin / "systemctl.fail").touch()
    with pytest.raises(ValueError, match="no bus"):
        starter.boot(True)
    assert not starter.declined()  # the next setup or update tries again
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
    assert starter.ask([Path("/a"), Path("/b")]) == f"{ADDRESS}\n/a, /b"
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


def test_a_service_whose_mentat_is_gone_is_not_used(pc, monkeypatch):
    """systemctl says 0 for it: it only finds out later that there is no such program."""
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    starter.boot(True)
    assert starter.gone() == ""
    unit = pc.home / ".config/systemd/user/mentat.service"
    unit.write_text(unit.read_text().replace(str(pc.mentat), "/gone/mentat"))
    assert starter.gone() == "/gone/mentat" and starter.start() and "start" not in [x[1] for x in pc.log("systemctl")]
    assert starter.boot(True) and starter.gone() == ""


def test_an_update_starts_an_idle_page_again_and_leaves_a_busy_one(pc, monkeypatch, capsys):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    starter.renew()  # none runs
    assert starter.start() and capsys.readouterr().out == ""
    page, ran = starter._page(), []
    assert page == int((pc.bin / "page.pid").read_text())
    monkeypatch.setattr(starter, "subprocess", SimpleNamespace(**{**vars(subprocess), "Popen": lambda cmd, **kw: ran.append(cmd)}))
    monkeypatch.setattr(starter, "PATIENCE", 0)
    monkeypatch.setattr(starter, "_agents", lambda pid: pid == page)
    starter.renew()
    assert ran == [] and "busy" in capsys.readouterr().out
    monkeypatch.setattr(starter, "_agents", lambda pid: False)
    starter.renew()  # not systemd's page: a program that outlives the update does it
    assert f"_stop({page})" in ran[0][-1] and "starts again" in capsys.readouterr().out
    pc.fake("systemctl", SYSTEMCTL + f"\nif word == 'show': print({page})\n")
    starter.renew()
    assert len(ran) == 1 and pc.log("systemctl")[-1] == ["--user", "--no-block", "try-restart", "mentat.service"]


def test_an_older_page_leaves_word_for_its_window(pc, monkeypatch, capsys):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    assert starter.start()
    monkeypatch.setattr(starter, "subprocess", SimpleNamespace(**{**vars(subprocess), "Popen": lambda cmd, **kw: None}))
    with socket.create_server(("127.0.0.1", 0)) as page:
        monkeypatch.setattr(starter, "running", lambda: page.getsockname()[1])
        starter.renew()
        assert "Open it from your apps" in capsys.readouterr().out and not starter.reopens()  # no window was open
        with socket.create_connection(page.getsockname()):
            starter.renew()
            assert "Leave this terminal" not in (out := capsys.readouterr().out) and "comes back" in out
            monkeypatch.setattr(starter, "detect_os", lambda: "wsl")  # there the terminal is the way to the browser
            starter.renew()
            assert "Leave this terminal open until the new window is there" in capsys.readouterr().out
            monkeypatch.setattr(starter, "detect_os", lambda: "linux")
            assert starter.reopens() and not starter.reopens()  # once
            starter.renew()
    os.utime(pc.home / ".local/share/mentat/web.again", (0, 0))
    assert not starter.reopens()  # that start never came


def test_a_page_that_can_go_on_is_asked_first(pc, monkeypatch, capsys):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    assert starter.start()
    ran, said = [], "again"
    monkeypatch.setattr(starter, "subprocess", SimpleNamespace(**{**vars(subprocess), "Popen": lambda cmd, **kw: ran.append(cmd)}))
    monkeypatch.setattr(starter, "ask", lambda folders=(), again=False: said if again else None)
    monkeypatch.setattr(starter, "_open", lambda port: True)
    starter.renew()
    assert ran == [] and "comes back" in capsys.readouterr().out and starter.reopens()  # for when the new version doesn't start
    said = "busy"  # a message came in between
    starter.renew()
    assert ran == [] and "stays on the older version" in capsys.readouterr().out and not starter.reopens()


def test_a_page_that_cannot_become_the_new_version_says_so(pc, monkeypatch, capsys):
    monkeypatch.setattr(starter, "program", lambda: pc.home / "gone")
    monkeypatch.chdir(pc.home)
    starter.become("5 6 7")
    assert "can't go on" in capsys.readouterr().out


def test_a_page_with_an_agent_is_seen(pc):
    assert not starter._agents(os.getpid())
    with subprocess.Popen([sys.executable, "-c", "import signal; print(flush=True); signal.pause()", "--json"], stdout=subprocess.PIPE) as proc:
        proc.stdout.readline()
        assert starter._agents(os.getpid()) and not starter._agents(proc.pid)
        proc.kill()


def test_the_page_that_went_on_after_uninstall_is_stopped(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    starter.start()
    page = starter._page()
    threading.Thread(target=os.waitpid, args=(page, 0), daemon=True).start()  # the test is its parent
    assert starter.remove(False) == ["mentat's page is stopped"] and starter._page() is None


def test_the_icon_in_windows_stays_as_long_as_the_page(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", PAGE)))
    starter.start()
    page, waited = starter._page(), []

    def ended(pid):
        waited.append(pid)
        starter.stay()  # a second click on the icon: one is enough, it returns
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    monkeypatch.setattr(starter, "_ended", ended)
    monkeypatch.setattr(starter, "PATIENCE", 0.2)
    starter.stay()
    assert waited == [page]


def test_start_gives_up_when_the_page_ends(pc, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(pc.fake("page", "#!/bin/sh\nexit 1\n")))
    monkeypatch.setattr(starter, "PATIENCE", 600)
    assert starter.start() is False


@pytest.mark.parametrize("written", [False, True])
def test_a_start_killed_while_it_is_turned_on_doesnt_look_turned_off(pc, monkeypatch, written):
    real = starter._put

    def killed(file, text):
        if written:
            real(file, text)
        raise KeyboardInterrupt
    monkeypatch.setattr(starter, "_put", killed)
    with pytest.raises(KeyboardInterrupt):
        starter.boot(True)
    assert not starter.declined()
    monkeypatch.setattr(starter, "_put", real)
    assert starter.boot(True) and starter.boot() and not starter.declined()


# ---------- the window ----------

def _went(browser):
    """Where the stand-in browser was sent. It writes that down after its fetch, and open_window waits only for the fetch."""
    file, end = browser.with_name(browser.name + ".went"), time.monotonic() + 10
    while not (file.exists() and file.read_text()) and time.monotonic() < end:
        time.sleep(0.02)
    return file.read_text()


def test_the_browser_gets_the_address_and_the_command_line_does_not(pc):
    pc.fake("chromium", BROWSER)
    pc.fake("xdg-open", BROWSER)
    assert starter.open_window(ADDRESS, False)
    (words,) = pc.log("chromium")
    assert words[-1].startswith("--app=http://127.0.0.1:") and "the-code" not in str(words) and pc.log("xdg-open") == []
    assert _went(pc.bin / "chromium") == ADDRESS
    (pc.bin / "chromium").unlink()
    assert starter.open_window(ADDRESS, False)  # a tab in the browser they use
    assert _went(pc.bin / "xdg-open") == ADDRESS and "the-code" not in str(pc.log("xdg-open"))


def test_only_a_desktop_without_chromium_is_tab_only(pc, monkeypatch):
    assert starter.tab_only()
    with monkeypatch.context() as server:
        server.setattr(starter, "screen", dict)
        assert not starter.tab_only()
    pc.fake("chromium", BROWSER)
    assert not starter.tab_only()


@pytest.mark.parametrize("snap", [False, True])
def test_the_windows_title_bar_has_mentats_theme(pc, monkeypatch, snap):
    """Measured with Chromium 159 on Ubuntu's mutter: these colours, whatever the desktop's own are."""
    monkeypatch.delenv("MENTAT_SETTINGS", raising=False)
    pc.fake("chromium", BROWSER)
    if snap:
        starter.SNAP.touch()
    folder = pc.home / ("snap/chromium/common/mentat" if snap else ".local/share/mentat/window")
    prefs, bar = folder / "Default/Preferences", folder / "bar"

    def opened(theme):
        settings.save({"theme": theme})
        assert starter.open_window(ADDRESS, False)
        words, now = pc.log("chromium")[-1], json.loads(prefs.read_text())
        assert f"--user-data-dir={folder}" in words and now["extensions"]["theme"] == {"system_theme": 0}
        return now["browser"]["theme"]["color_scheme2"], f"--load-extension={bar}" in words
    css = re.findall(r"--vscode-sideBar-background: (#\w+);", (SRC / "mentat/page/theme.css").read_text())
    assert css == [starter.BARS["dark"], starter.BARS["light"]]
    assert opened("dark") == (2, True)
    assert json.loads((bar / "manifest.json").read_text())["theme"]["colors"]["frame"] == [0x19, 0x1a, 0x1b]
    prefs.write_text(json.dumps({"browser": {"window": "its place", "app_window_placement": {"127": {"0": {"0": {"1_/mentat": {"right": 700}}}}}}, "extensions": {"theme": {"id": "x"}, "more": 1}}))  # the browser wrote it
    assert opened("light") == (1, True) and opened("computer") == (0, False)
    now = json.loads(prefs.read_text())
    assert now["browser"]["window"] == "its place" and now["extensions"]["more"] == 1
    assert now["browser"]["app_window_placement"]["127.0.0.1_/mentat"] == {"right": 700}  # where the browser looks for the size it kept
    prefs.write_text("{half")
    assert opened("dark") == (2, True)
    assert folder.stat().st_mode & 0o77 == 0 and sorted(x.name for x in bar.iterdir()) == ["manifest.json"]  # no drafts left
    (folder / "SingletonLock").symlink_to(f"pc-{os.getpid()}")
    assert any("window is open" in x and str(folder) in x for x in starter.remove(False)) and folder.exists()
    (folder / "SingletonLock").unlink()
    other = next(x for x in starter._windows() if x != folder)  # of another browser, before
    other.mkdir(parents=True)
    assert not any("window" in x for x in starter.remove(False)) and not folder.exists() and not other.exists()
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.touch()  # it can't be made: a window all the same
    settings.save({"theme": "dark"})
    assert starter.open_window(ADDRESS, False)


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
        assert get(f"/mentat?{once.token}") == (303, ADDRESS) and once.opened.wait(5)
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
    said = json.loads((pc.bin / "powershell.exe.stdin").read_text())
    assert "the-code" not in str(pc.log("powershell.exe")) and said["address"] == ADDRESS
    assert said["scheme"] == 2 and json.loads(said["fresh"]) == {"browser": {"theme": {"color_scheme": 2, "color_scheme2": 2}}}  # mentat's theme


PWSH = shutil.which("pwsh")


@pytest.mark.skipif(not PWSH, reason="needs PowerShell, which GitHub's runners have")
def test_the_window_on_windows_keeps_its_size(pc, monkeypatch):
    """Edge files the size under the address, whose random part is new at each start: {"mOLD": {"localhost_/": {...}}}."""
    monkeypatch.setenv("LOCALAPPDATA", str(pc.home))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(pc.home))   # PowerShell leaves a .dotnet there, and test_own_home.py looks into all tests' own
    pc.fake("powershell.exe", f"#!/bin/sh\nexec '{PWSH}' \"$@\"\n")
    pc.fake("msedge", LOG)
    file = pc.home / "mentat/window/Default/Preferences"
    size, older = {"bottom": 600, "left": 0, "maximized": False, "right": 775}, {"bottom": 732, "right": 1050}

    def opened(name: str, browser: dict) -> dict:
        file.write_text(json.dumps({"browser": {"theme": {"color_scheme": 2, "color_scheme2": 2}, **browser}, "other": {"a": [1]}}, separators=(",", ":")))
        assert starter.open_window(f"http://{name}.localhost:6767/#code", True)
        now = json.loads(file.read_text())
        assert now["other"] == {"a": [1]} and now["browser"]["theme"]["color_scheme"] == 2
        return now["browser"].get("app_window_placement")

    file.parent.mkdir(parents=True)
    assert opened("mnew", {}) is None
    assert opened("mnew", {"app_window_placement": {"mold": {"localhost_/": size}}}) == {"mnew.localhost_/": size}
    both = {"mnew": {"localhost_/": size}, "mnew.localhost_/": older}  # changed since it was put there
    assert opened("mnext", {"app_window_placement": both}) == {"mnext.localhost_/": size}
    assert opened("mnext", {"app_window_placement": {"mnew.localhost_/": size}}) == {"mnext.localhost_/": size}  # not changed


def test_links_open_in_the_usual_browser(pc, monkeypatch):
    with pytest.raises(ValueError, match="xdg-open"):
        starter.open_link("https://x.example/")
    pc.fake("xdg-open", LOG)
    with pytest.raises(ValueError):
        starter.open_link("file:///etc/passwd")
    with monkeypatch.context() as m, pytest.raises(ValueError, match="no desktop"):
        m.setattr(starter, "screen", dict)
        starter.open_link("https://x.example/")
    starter.open_link("https://x.example/?b=1#d")
    end = time.monotonic() + 10
    while not pc.log("xdg-open") and time.monotonic() < end:
        time.sleep(0.02)
    assert pc.log("xdg-open") == [["https://x.example/?b=1#d"]]


def test_links_with_another_site_before_at_are_refused(pc):
    pc.fake("xdg-open", LOG)
    for bad in ("https://github.com@evil.example/login", "https://user:pass@evil.example/", "https://@evil.example/", "https://github.com\\@evil.example/x", "https:///github.com@evil.example/login"):
        with pytest.raises(ValueError, match="@"):
            starter.open_link(bad)
    assert pc.log("xdg-open") == []
    good = ["https://github.com/@me/repo", "https://x.example/path?email=a@b.example#c@d"]
    for n, url in enumerate(good, 1):
        starter.open_link(url)
        end = time.monotonic() + 10
        while len(pc.log("xdg-open")) < n and time.monotonic() < end:
            time.sleep(0.02)
    assert pc.log("xdg-open") == [[u] for u in good]


def test_windows_opens_only_web_links(pc, monkeypatch):
    monkeypatch.setattr(starter, "detect_os", lambda: "wsl")
    pc.fake("powershell.exe", POWERSHELL)
    for bad in ("file:///C:/x.exe", "calc.exe", "https://x.example/ calc", "https://x.example/\ncalc.exe", 'https://x.example/"', "ms-settings:", "", None, ["https://x.example"], "https://" + "x" * 9000):
        with pytest.raises(ValueError):
            starter.open_link(bad)
    assert not pc.log("powershell.exe")
    starter.open_link("https://x.example/Conway's?b=1&c=2#d")
    assert (pc.bin / "powershell.exe.stdin").read_text() == "https://x.example/Conway's?b=1&c=2#d\n" and "x.example" not in str(pc.log("powershell.exe"))


# ---------- the port ----------

def test_a_taken_port_is_named_and_the_next_one_suggested(pc, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as one, socket.create_server(("127.0.0.1", 0)) as two:
        taken, free = one.getsockname()[1], two.getsockname()[1]
        name = starter.who_has(taken, False)
        assert name and not name.startswith("python")  # this test's own program, such as pytest
        two.close()
        monkeypatch.setattr(web, "PORTS", (taken, free))
        assert starter.who_has(free, False) is None and starter.suggest() == free
        monkeypatch.setattr(web, "PORTS", (taken, taken))
        assert 7677 <= starter.suggest() < 32768
    with socket.socket() as held:  # kept, without a server on it
        held.bind(("127.0.0.1", 0))
        assert starter.who_has(held.getsockname()[1], False) == ""


def test_with_both_ports_taken_setup_finds_one_and_the_page_uses_it(pc, monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_SETTINGS", raising=False)
    with socket.create_server(("127.0.0.1", 0)) as one, socket.create_server(("127.0.0.1", 0)) as two:
        monkeypatch.setattr(web, "PORTS", ports := (one.getsockname()[1], two.getsockname()[1]))
        with pytest.raises(web.PortsTaken):
            web.Door(lambda nonce, policy: "", {}, lambda m: None, ports=ports)
        cli._page_port(False, ask=False)
        port = settings.load()["webPort"]
        assert f"uses port {ports[0]}" in capsys.readouterr().out and port not in (0, *ports)
        door = web.Door(lambda nonce, policy: "", {}, lambda m: None, ports=(port, *ports))  # as webhost.run does
        assert door.server_port == port
        door.close()
        cli._page_port(False, ask=False)
        assert capsys.readouterr().out == "" and settings.load()["webPort"] == port


def test_in_wsl_windows_is_asked_too(pc, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    assert starter.who_has(port, True) is None  # Windows doesn't say
    pc.fake("powershell.exe", POWERSHELL)
    for said, name in (("by Spotify", "Spotify"), ("by ", ""), ("by wslrelay", None), ("", None)):
        monkeypatch.setenv("LISTENS", said)
        assert starter.who_has(port, True) == name
    assert f"-LocalPort {port} " in pc.log("powershell.exe")[-1][-1]
