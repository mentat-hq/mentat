"""Starting mentat's page (webhost.py) without a terminal: the entry in the app menu, the start with the computer, the window.

Everything belongs to the person's own account, nothing needs root. On Linux that is a .desktop file with its icon and a
systemd user service, which runs the page without a browser. On Windows mentat runs in WSL, and the entry is a Start menu
shortcut that PowerShell makes from in here. Files that mentat didn't make are left alone.
"""

from __future__ import annotations

import base64
import errno
import json
import os
import pwd
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import web
from .system import detect_os

ICONS = Path(__file__).resolve().parent / "page" / "icons"
MARK = "# Made by mentat, which writes it again"  # the first line of each file of ours
UNIT = "mentat.service"
BOOTED = Path("/run/systemd/system")  # there when systemd runs this computer
PATIENCE = 15  # seconds for the page to answer
BROWSER_PATIENCE = 30  # seconds for a browser to fetch the page: the first start of one can be slow
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable")
SUDO = "Run this without sudo: mentat's app entry and its start belong to your own account"


def program() -> Path | None:
    """The lasting `mentat` command. None in a checkout that isn't installed."""
    from .cli import _installed_mentat
    found = _installed_mentat()
    return found and found.absolute()


def _sudo() -> bool:
    return os.geteuid() == 0 and bool(os.environ.get("SUDO_USER"))


def _ours(file: Path) -> bool:
    try:
        return file.read_text(encoding="utf-8").startswith(MARK)
    except (OSError, UnicodeDecodeError):
        return False


def _put(file: Path, text: str) -> None:
    if file.exists() and not _ours(file):
        raise FileExistsError(f"{file} isn't mentat's, so it stays as it is")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


# ---------- the app menu ----------

def _data() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _desktop() -> Path:
    return _data() / "applications" / "mentat.desktop"


def _icon() -> Path:
    return _data() / "icons" / "hicolor" / "scalable" / "apps" / "mentat.svg"


def _entry(mentat: Path) -> str:
    word = re.sub(r'(["`$\\])', r"\\\1", str(mentat)).replace("\\", "\\\\").replace("%", "%%")
    # StartupWMClass: what Chromium names the window that `open_window` makes, so that the dock shows this icon for it
    return f"""{MARK}
[Desktop Entry]
Type=Application
Name=mentat
Comment=Code and data with a model on your own computer
Exec="{word}" web --app
Icon={_icon()}
Terminal=false
Categories=Development;
Keywords=AI;agent;code;chat;
StartupWMClass=127.0.0.1__mentat
"""


def install(wsl: bool) -> list[str]:
    """Put the entry in place, or repair it. Says what happened, never raises."""
    mentat = program()
    if _sudo() or not mentat:
        return [SUDO if _sudo() else "No app entry: the mentat command isn't installed"]
    try:
        if wsl:
            icon = base64.b64encode((ICONS / "mentat.ico").read_bytes()).decode()
            _shortcut("put", arguments=_arguments(mentat), icon=icon)
            return ['mentat is in the Windows Start menu: search for "mentat"']
        _put(_desktop(), _entry(mentat))
        _icon().parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ICONS / "mentat.svg", _icon())
    except (OSError, ValueError) as e:
        return [f"No app entry: {e}. `mentat web` in a terminal opens the page too"]
    return ['mentat is in your app menu: search for "mentat"']


def installed(wsl: bool) -> bool:
    """Whether the entry is there and starts today's mentat."""
    mentat = program()
    try:
        if wsl:
            return bool(mentat) and _shortcut("show") == _arguments(mentat)
        return bool(mentat) and _icon().is_file() and _desktop().read_text(encoding="utf-8") == _entry(mentat)
    except (OSError, ValueError):
        return False


def remove(wsl: bool) -> list[str]:
    """Take away what `install` and `boot` made."""
    said = []
    if _ours(_unit()):
        _user("disable", "--now", UNIT)
        _unit().unlink(missing_ok=True)
        _user("daemon-reload")
        said.append("mentat no longer starts with the computer")
        if (Path("/var/lib/systemd/linger") / _name()).exists():  # other services of theirs may count on it by now
            said.append("Your own services may still start before you log in. To end that: loginctl disable-linger")
    if _ours(_desktop()):
        _desktop().unlink()
        _icon().unlink(missing_ok=True)
        said.append("mentat is out of your app menu")
    if wsl:
        try:
            if _shortcut("remove"):
                said.append("mentat is out of the Windows Start menu")
        except (OSError, ValueError) as e:
            said.append(f"The entry in the Windows Start menu is still there: {e}")
    return said


# ---------- Windows, from inside WSL ----------

# What it needs comes in on stdin as JSON: other accounts can read a command line. No double quotes in here, they get lost on the way.
SHORTCUT = r"""
$ErrorActionPreference = 'Stop'; $v = [Console]::In.ReadLine() | ConvertFrom-Json;
$at = Join-Path ([Environment]::GetFolderPath('Programs')) 'mentat.lnk'; $dir = Join-Path $env:LOCALAPPDATA 'mentat'; $icon = Join-Path $dir 'mentat.ico';
$there = Test-Path -LiteralPath $at; $s = (New-Object -ComObject WScript.Shell).CreateShortcut($at);
if ($there -and $s.Arguments -notlike '*web --app*') { if ($v.do -eq 'put') { throw 'another mentat.lnk is in the Start menu' }; exit 0 };
if ($v.do -eq 'show') { if ($there) { $s.Arguments } };
if ($v.do -eq 'remove' -and $there) { Remove-Item -LiteralPath $at; Remove-Item -LiteralPath $icon -ErrorAction SilentlyContinue; 'removed' };
if ($v.do -eq 'put') {
  New-Item -ItemType Directory -Force -Path $dir | Out-Null; [IO.File]::WriteAllBytes($icon, [Convert]::FromBase64String($v.icon));
  $quiet = @((Join-Path $env:ProgramFiles 'WSL\wslg.exe'), (Join-Path $env:SystemRoot 'System32\wslg.exe')) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1;
  if ($quiet) { $s.TargetPath = $quiet } else { $s.TargetPath = Join-Path $env:SystemRoot 'System32\wsl.exe'; $s.WindowStyle = 7 };
  $s.Arguments = $v.arguments; $s.IconLocation = $icon; $s.Description = 'mentat'; $s.Save()
}
"""
# Edge comes with Windows. Its command line holds the address, which only this Windows account and administrators can read.
WINDOW = """
$a = [Console]::In.ReadLine(); try { Start-Process msedge -ArgumentList ('--app=' + $a) -ErrorAction Stop } catch { Start-Process $a -ErrorAction Stop }
"""
LISTENS = """
Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 |
ForEach-Object {{ 'by ' + (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName }}
"""


def _powershell(script: str, line: str = "") -> str:
    """What the script prints. ValueError when it fails or Windows can't be reached."""
    exe = shutil.which("powershell.exe") or "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    cwd = "/mnt/c" if os.path.isdir("/mnt/c") else "/"  # a Linux folder makes Windows programs complain
    try:
        done = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", " ".join(script.split())], input=line + "\n",
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=cwd, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"Windows' PowerShell doesn't answer ({type(e).__name__})") from None
    if done.returncode:
        raise ValueError((done.stderr.strip().splitlines() or ["PowerShell stopped with an error"])[0][:200])
    return done.stdout.strip()


def _shortcut(do: str, **more: str) -> str:
    return _powershell(SHORTCUT, json.dumps({"do": do, **more}))


def _arguments(mentat: Path) -> str:
    """For wslg.exe, which starts a program in WSL without a console window. bash -l: with the person's PATH."""
    distro = os.environ.get("WSL_DISTRO_NAME")
    if not distro:
        raise ValueError("WSL doesn't say which Linux this is")
    return f'-d "{distro}" -u "{_name()}" --cd ~ -- bash -lc "exec {shlex.quote(str(mentat))} web --app"'


# ---------- the start with the computer ----------

def _name() -> str:
    return pwd.getpwuid(os.getuid()).pw_name


def _unit() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / UNIT


def _user(*args: str) -> subprocess.CompletedProcess:
    """`systemctl --user`, also where the login didn't say how to reach it."""
    env = {"XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}", **os.environ}
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 1, "", str(e))


def _service(mentat: Path) -> str:
    """The PATH is the one of the terminal that turned it on, or mentat wouldn't find tools such as node.
    KillMode and OOMPolicy: the model server that a chat starts also serves the chats in terminals, and its end isn't ours."""
    def word(text: str) -> str:
        return text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    kept = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p.startswith("/") and "/uv/" not in p]  # uv's are gone tomorrow
    path = os.pathsep.join(dict.fromkeys(kept))
    return f"""{MARK}
[Unit]
Description=mentat's page, on this computer only
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Environment="PATH={word(path)}"
ExecStart="{word(str(mentat)).replace("$", "$$")}" web --serve
Restart=on-failure
RestartSec=2
KillMode=process
OOMPolicy=continue

[Install]
WantedBy=default.target
"""


def boot(on: bool | None = None) -> bool:
    """Whether the page starts with the computer. True or False sets it, from the next start on. ValueError: it can't be."""
    wants = _unit().parent / "default.target.wants" / UNIT
    if on is None:
        return _ours(_unit()) and wants.is_symlink()
    if not on:
        if boot() and (done := _user("disable", UNIT)).returncode:
            raise ValueError(f"systemd didn't turn it off: {done.stderr.strip()}")
        return False
    if detect_os() == "wsl":
        raise ValueError("Windows starts WSL only when something uses it, so mentat can't start with the computer there. Its icon starts it")
    if not BOOTED.is_dir() or not shutil.which("systemctl"):
        raise ValueError("This Linux doesn't use systemd, so mentat can't start with the computer. Its icon starts it")
    mentat = program()
    if _sudo() or not mentat:
        raise ValueError(SUDO if _sudo() else "The mentat command isn't installed")
    try:
        _put(_unit(), _service(mentat))
    except OSError as e:
        raise ValueError(str(e)) from None
    for args in (("daemon-reload",), ("enable", UNIT)):
        if (done := _user(*args)).returncode:
            raise ValueError(f"systemd didn't take it: {done.stderr.strip()}")
    try:
        early = not subprocess.run(["loginctl", "--no-ask-password", "enable-linger", _name()], capture_output=True, timeout=30, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        early = False
    if not early:
        print(f"  mentat starts when you log in. For a start before that, run: sudo loginctl enable-linger {_name()}")
    return True


def declined() -> bool:
    """The person turned the start with the computer off: setup and updates leave it off."""
    return _ours(_unit()) and not boot()


def screen() -> dict[str, str]:
    """The environment for a program with a window. A service that started before the login has no screen in its own."""
    names = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "DBUS_SESSION_BUS_ADDRESS")
    now = {} if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") else dict(
        line.split("=", 1) for line in _user("show-environment").stdout.splitlines() if line.partition("=")[0] in names)
    return {**os.environ, **now}


# ---------- the page that runs ----------

def ask() -> str | None:
    """An address from the page that runs, and its folders on the lines after it. None when none runs."""
    folder = Path.home() / ".local" / "share" / "mentat"
    if not (folder / "web.sock").exists():
        return None  # a Bell takes the lock for a moment, and a page that is just starting would give up
    bell = web.Bell(folder)
    try:
        if bell.held:  # nobody is behind the socket: a killed mentat left it
            bell.path.unlink(missing_ok=True)
        return None if bell.held else bell.ask()
    finally:
        bell._lock.close()


def running() -> int | None:
    """The port of the page that runs."""
    found = re.match(r"\w+://[^/]*:(\d+)/", ask() or "")
    return int(found[1]) if found else None


def start() -> bool:
    """Start the page in the background if it isn't running. True once it answers."""
    if ask():
        return True
    proc = None
    if _ours(_unit()):
        _user("reset-failed", UNIT)
    if not _ours(_unit()) or _user("start", UNIT).returncode:
        proc = subprocess.Popen([sys.executable, "-P", "-m", "mentat", "web", "--serve"], cwd=Path.home(), start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + PATIENCE
    while time.monotonic() < end:
        if ask():
            return True
        if proc and proc.poll():
            return False
        time.sleep(0.05)
    return False


# ---------- the window ----------

class _Once(ThreadingHTTPServer):
    """Sends the browser on to the page, one time. A command line is open to every account, so the browser gets this
    server's address there and never the page's. It answers only a browser of this account (the kernel says whose it is)
    that has the token, which keeps out a command in mentat's sandbox. No file: the page refuses to be opened from one."""

    daemon_threads = True

    def __init__(self, address: str):
        self.address, self.token, self.opened = address, secrets.token_urlsafe(16), threading.Event()
        super().__init__((web.HOST, 0), _Forward)

    def verify_request(self, request, client_address) -> bool:
        return web.owner(client_address, self.server_address[:2]) == os.getuid()


class _Forward(BaseHTTPRequestHandler):
    server: _Once
    timeout = 5

    def do_GET(self) -> None:
        address, right = self.server.address, secrets.compare_digest(self.path.encode(), f"/mentat?{self.server.token}".encode())
        self.send_response(303 if right and address else 403)
        if right and address:
            self.server.address = ""
            self.send_header("Location", address)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()
        if right and address:
            self.server.opened.set()

    def log_message(self, *args) -> None:
        pass


def open_window(address: str, wsl: bool) -> bool:
    """Open the page in a window of its own, or as a tab where there is only another browser. True once a browser has
    fetched it (on Windows: once one was started)."""
    if wsl:
        try:
            _powershell(WINDOW, address)
        except ValueError:
            return False
        return True
    env = screen()
    if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        return False
    app = next((b for b in BROWSERS if shutil.which(b)), None)
    with _Once(address) as once:
        threading.Thread(target=once.serve_forever, args=(0.05,), daemon=True).start()
        here = f"http://127.0.0.1:{once.server_port}/mentat?{once.token}"
        try:
            for cmd in ([app, f"--app={here}"] if app else [], ["xdg-open", here]):
                if cmd and shutil.which(cmd[0]) and _fetched(cmd, env, once):
                    return True
        finally:
            once.shutdown()
    return False


def _fetched(cmd: list[str], env: dict[str, str], once: _Once) -> bool:
    proc = subprocess.Popen(cmd, cwd="/", env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + BROWSER_PATIENCE
    while time.monotonic() < end:
        if once.opened.wait(0.05):
            return True
        if proc.poll():
            return False  # it couldn't start
    return False


# ---------- the port ----------

def _free(port: int) -> bool:
    """As the page needs it (web.Door): on both of this computer's own addresses."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((host, port))
        except OSError as e:
            if e.errno == errno.EADDRINUSE:
                return False
    return True


def _listener(port: int, proc: Path = Path("/proc")) -> str:
    """The program that listens there. "" when it belongs to another account: then only root may know."""
    sockets = set()
    for name in ("tcp", "tcp6"):
        try:
            rows = [row.split() for row in (proc / "net" / name).read_text().splitlines()[1:]]
        except OSError:
            continue
        sockets |= {f"socket:[{row[9]}]" for row in rows if row[3] == "0A" and int(row[1].rpartition(":")[2], 16) == port}
    for fd in proc.glob("[0-9]*/fd/*") if sockets else ():
        try:
            if os.readlink(fd) not in sockets:
                continue
            words = (fd.parents[1] / "cmdline").read_text(errors="replace").split("\0")
            name = Path(words[0]).name
            if name.startswith("python"):  # what it runs says more
                name = next((Path(w).name for w in words[1:] if w and not w.startswith("-")), name)
            return name
        except OSError:
            continue  # it ended, or isn't ours to look at
    return ""


def who_has(port: int, wsl: bool) -> str | None:
    """The name of the program that listens on this port, "" when that can't be told, None when the port is free."""
    if not _free(port):
        return _listener(port)
    if wsl:
        try:
            said = _powershell(LISTENS.format(port=port))
        except ValueError:
            return None  # Windows doesn't say
        if said.startswith("by") and said != "by wslrelay":  # that one is WSL's own, on its way out
            return said[2:].strip()
    return None


def suggest(ports: tuple[int, ...] = web.PORTS) -> int:
    """The first free port of these, else one that the system picks."""
    wsl = detect_os() == "wsl"
    for port in ports:
        if who_has(port, wsl) is None:
            return port
    while True:
        with socket.create_server((web.HOST, 0)) as s:
            port = s.getsockname()[1]
        if who_has(port, wsl) is None:
            return port
