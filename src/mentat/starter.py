"""Starting mentat's page (webhost.py) without a terminal: the entry in the app menu, the start with the computer, the window.

Everything belongs to the person's own account, nothing needs root. On Linux that is a .desktop file with its icon and a
systemd user service, which runs the page without a browser. On Windows mentat runs in WSL, and the entry is a Start menu
shortcut that PowerShell makes from in here. Files that mentat didn't make are left alone.
"""

from __future__ import annotations

import base64
import contextlib
import errno
import fcntl
import json
import os
import pwd
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import settings, tui, web
from .basics import BROWSERS, QUIET, SNAP
from .system import detect_os

ICONS = Path(__file__).resolve().parent / "page" / "icons"
MARK = "# Made by mentat, which writes it again"  # the first line of each file of ours
UNIT = "mentat.service"
BOOTED = Path("/run/systemd/system")  # there when systemd runs this computer
LINGER = Path("/var/lib/systemd/linger")  # a file for each account whose services start before its login
PATIENCE = 15  # seconds for the page to answer
BROWSER_PATIENCE = 30  # seconds for a browser to fetch the page: the first start of one can be slow
X11 = "127.0.0.1__mentat"  # the browser's name for mentat's window there: the address that `open_window` gives it
HIDE = "NoDisplay=true\n"
SUDO = "Run this without sudo: mentat's app entry and its start belong to your own account"


def program() -> Path | None:
    """The lasting `mentat` command. None in a checkout that isn't installed."""
    from . import release
    found = release.command()
    return found and found.absolute()


def _plain(text: object) -> str:
    """As it is, for a file or a command line where these characters mean something else."""
    if odd := re.search(r"[\"'\\$`%\n\r]", str(text)):
        raise ValueError(f"{str(text)!r} has a {odd[0]!r} in it, which can't be in the path of an app")
    return str(text)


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
    _swap(file, text.encode())  # half a file would never count as ours again


# ---------- the app menu ----------

def _data() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _icon() -> Path:
    return _data() / "icons" / "hicolor" / "scalable" / "apps" / "mentat.svg"


def _browser() -> str | None:
    return next((b for b in BROWSERS if shutil.which(b)), None)


def tab_only() -> bool:
    """A desktop whose browsers can't give mentat a window of its own, such as Ubuntu with only Firefox."""
    return _browser() is None and has_screen(screen())


def _snap() -> bool:
    return SNAP.exists() and (_browser() or "").startswith("chromium")


def _file(name: str) -> Path:
    return _data() / "applications" / f"{name}.desktop"


def _wayland() -> str:
    """What the browser names mentat's window on Wayland. On X11 it is X11."""
    return ("msedge" if "edge" in (_browser() or "") else "chrome") + f"-{X11}-Default"


def _made() -> list[Path]:
    """Every entry that this or an older mentat made."""
    names = ("mentat", "mentat-window", "mentat-window-2", X11, f"chrome-{X11}-Default", f"msedge-{X11}-Default")
    return [file for file in map(_file, names) if _ours(file)]


def forget() -> bool:
    """Take the entries away, whichever version made them. An older mentat doesn't know today's names. True if there were any."""
    made = _made()
    for file in made:
        file.unlink()
    return bool(made)


def _kept() -> bool | None:
    """Whether the snap's entry that shows is the one for X11. None without one."""
    if _ours(file := _file(X11)):
        return HIDE not in file.read_text(encoding="utf-8")
    return None


def _on_x11() -> bool:
    """Whether mentat's next window is an X11 one: only where the desktop has no Wayland."""
    env = screen()
    return bool(env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"))


def _entries(mentat: Path, x11: bool | None = None) -> dict[Path, str]:
    """The entry in the app menu. The dock finds it by the name of mentat's window, which is the entry's file name on Wayland
    and its StartupWMClass on X11. Ubuntu's dock refuses a StartupWMClass for a window of the Chromium snap, unless the entry
    starts the snap itself, but not a file name. So there each name has its file, and the one not in use is hidden. The dock
    pins no hidden entry. `x11`: which one to show, else as it is: a repair from a terminal without the desktop must not end a pin."""
    text, files = _entry(mentat), [_file(_wayland()), _file(X11)]
    if not _snap():
        return {files[0]: text + f"StartupWMClass={X11}\n"}
    x11 = _kept() if x11 is None else x11
    shown = files[_on_x11() if x11 is None else x11]
    return {file: text if file == shown else text + HIDE for file in files}


def _entry(mentat: Path) -> str:
    return f"""{MARK}
[Desktop Entry]
Type=Application
Name=mentat
Comment=Code and data with a model on your own computer
Exec="{_plain(mentat)}" web --app
Icon={_plain(_icon())}
Terminal=false
Categories=Development;
Keywords=AI;agent;code;chat;
"""


def _repin(shown: str) -> None:
    """GNOME's dock drops a pin whose entry got hidden or went away. So a pin of mentat's follows to the entry that shows now."""
    pins, env = ["org.gnome.shell", "favorite-apps"], screen()
    try:
        had = subprocess.run(["gsettings", "get", *pins], capture_output=True, text=True, timeout=5, env=env, check=False).stdout.strip()
        now = had
        for old in {_file(X11).name, _file(f"chrome-{X11}-Default").name, _file(f"msedge-{X11}-Default").name} - {shown}:
            if f"'{shown}'" not in now:
                now = now.replace(f"'{old}'", f"'{shown}'")
        if now != had:
            subprocess.run(["gsettings", "set", *pins, now], capture_output=True, timeout=5, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass  # no GNOME: nothing to keep


def install(wsl: bool, x11: bool | None = None) -> list[str]:
    """Put the entry in place, or repair it. Says what happened, never raises. `x11`: as in `_entries`."""
    mentat = program()
    if _sudo() or not mentat:
        return [SUDO if _sudo() else "No app entry: the mentat command isn't installed"]
    try:
        if wsl:
            icon = base64.b64encode((ICONS / "mentat.ico").read_bytes()).decode()
            _shortcut("put", _arguments(mentat), icon=icon)
            return ['mentat is in the Windows Start menu: search for "mentat"']
        for file, text in (entries := _entries(mentat, x11)).items():
            _put(file, text)
        for old in set(_made()) - entries.keys():
            old.unlink()
        _icon().parent.mkdir(parents=True, exist_ok=True)
        _swap(_icon(), (ICONS / "mentat.svg").read_bytes())
        _repin(next(file.name for file, text in entries.items() if HIDE not in text))
    except (OSError, ValueError) as e:
        return [f"No app entry: {e}. `mentat web` in a terminal opens the page too"]
    return ['mentat is in your app menu: search for "mentat"']


def installed(wsl: bool) -> bool:
    """Whether the entry is there and starts today's mentat."""
    mentat = program()
    try:
        if wsl:
            return bool(mentat) and _shortcut("same", _arguments(mentat)) == "yes"
        return bool(mentat) and _icon().read_bytes() == (ICONS / "mentat.svg").read_bytes() and {f: f.read_text(encoding="utf-8") for f in _made()} == _entries(mentat)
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
        if (LINGER / _name()).exists():  # other services of theirs may count on it by now
            said.append("Your own services may still start before you log in. To end that: loginctl disable-linger")
    if (pid := _page()) and _stop(pid):
        said.append("mentat's page is stopped")
    said += filter(None, map(_drop, _windows()))
    if forget():
        _icon().unlink(missing_ok=True)
        said.append("mentat is out of your app menu")
    if wsl:
        try:
            did = _shortcut("remove").splitlines()
            if "removed" in did:
                said.append("mentat is out of the Windows Start menu")
            said += [f"A folder of mentat's window is still there, since the window is open: {x[5:]}" for x in did if x.startswith("left ")]
        except (OSError, ValueError) as e:
            said.append(f"The entry in the Windows Start menu is still there: {e}")
    return said


# ---------- Windows, from inside WSL ----------

# One Linux's entry is "mentat". With mentat in two, each carries its Linux's name, and keeps it when the other goes.
# What it needs comes in on stdin as JSON: other accounts can read a command line. No double quotes in here, they get lost on the way.
# Each Linux has its own entry: ours is the one whose arguments start with this Linux. The first is called mentat, the next mentat (Debian).
SHORTCUT = r"""
$ErrorActionPreference = 'Stop'; $v = [Console]::In.ReadLine() | ConvertFrom-Json;
$menu = [Environment]::GetFolderPath('Programs'); $dir = Join-Path $env:LOCALAPPDATA 'mentat'; $icon = Join-Path $dir ($v.distro + '.ico');
$shell = New-Object -ComObject WScript.Shell; $plain = Join-Path $menu 'mentat.lnk'; $s = $null; $others = @(); $rename = @{};
function Named($distro) { Join-Path $menu ('mentat (' + $distro + ').lnk') };
foreach ($file in @(Get-ChildItem -LiteralPath $menu -Filter 'mentat*.lnk')) {
  if ($file.FullName -ne $plain -and $file.Name -notlike 'mentat (*).lnk') { continue };
  $one = $shell.CreateShortcut($file.FullName);
  if ($one.Arguments -notmatch '^-d ([\w.-]+) -u ' -or -not $one.Arguments.Contains(' web --app')) { continue };
  $to = Named $Matches[1]; if ($file.FullName -eq $plain -and -not (Test-Path -LiteralPath $to)) { $rename[$plain] = $to };
  if ($Matches[1] -ne $v.distro) { $others += $one } elseif (-not $s) { $s = $one }
};
if (-not $others) { $rename = @{} };
if ($v.do -eq 'same' -and $s -and -not $rename.Count -and $s.Arguments -eq $v.arguments -and (Get-Item -LiteralPath $icon -ErrorAction SilentlyContinue).Length) { 'yes' };
if ($v.do -eq 'remove' -and $s) { Remove-Item -LiteralPath $s.FullName; Remove-Item -LiteralPath $icon -ErrorAction SilentlyContinue; 'removed' };
if ($v.do -eq 'remove' -and -not $others) {
  $window = Join-Path $dir 'window'; Remove-Item -LiteralPath $window -Recurse -Force -ErrorAction SilentlyContinue;
  if (Test-Path -LiteralPath $window) { 'left ' + $window }
};
if ($v.do -eq 'put') {
  if ($rename.Count) { Move-Item -LiteralPath $plain -Destination $rename[$plain]; if ($s -and $s.FullName -eq $plain) { $s = $shell.CreateShortcut($rename[$plain]) } };
  if (-not $s) {
    $names = @($plain, (Named $v.distro)); if ($others) { [array]::Reverse($names) };
    $free = $names | Where-Object { -not (Test-Path -LiteralPath $_) } | Select-Object -First 1;
    if (-not $free) { throw 'another mentat.lnk is in the Start menu' }; $s = $shell.CreateShortcut($free)
  };
  New-Item -ItemType Directory -Force -Path $dir | Out-Null; [IO.File]::WriteAllBytes($icon, [Convert]::FromBase64String($v.icon));
  $quiet = @((Join-Path $env:ProgramFiles 'WSL\wslg.exe'), (Join-Path $env:SystemRoot 'System32\wslg.exe')) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1;
  if ($quiet) { $s.TargetPath = $quiet } else { $s.TargetPath = Join-Path $env:SystemRoot 'System32\wsl.exe'; $s.WindowStyle = 7 };
  $s.Arguments = $v.arguments; $s.IconLocation = $icon; $s.Description = 'mentat'; $s.Save()
}
"""
# Edge comes with Windows. Its command line holds the address, which only this Windows account and administrators can read.
# The window's title bar follows Edge's own setting, not the page (tried: theme-color, a manifest). So mentat's window has a folder
# of its own for Edge, with mentat's theme in it, and the person's Edge stays as it is. Edge reads it when its first window opens:
# a change of theme shows in the bar once all of mentat's windows, also another Linux's, were closed.
# Edge files the window's size under the page's address, which is new at each start of the page, and under a wrong name too (_dress).
# So the size it wrote last goes to where it looks for the address that opens now, and those of older addresses go.
WINDOW = r"""
$q = [string][char]34; $v = [Console]::In.ReadLine() | ConvertFrom-Json; $dir = Join-Path $env:LOCALAPPDATA 'mentat\window'; $file = Join-Path $dir 'Default\Preferences';
try {
  New-Item -ItemType Directory -Force -Path (Join-Path $dir 'Default') | Out-Null; $old = '';
  if (Test-Path -LiteralPath $file) { $old = [IO.File]::ReadAllText($file) };
  $new = $old -replace '(\x22color_scheme2?\x22:)\d', ('${1}' + $v.scheme); if ($new -notmatch '\x22color_scheme2?\x22:\d') { $new = $v.fresh };
  $size = [regex]::Matches($new, '\x22localhost_/\x22:(\{[^{}]*\})'); if (-not $size.Count) { $size = [regex]::Matches($new, '\.localhost_/\x22:(\{[^{}]*\})') };
  if ($size.Count) { $new = $new -replace '(\x22app_window_placement\x22:)\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}', ('${1}{' + $q + $v.window + $q + ':' + $size[$size.Count - 1].Groups[1].Value + '}') };
  if ($new -cne $old) { [IO.File]::WriteAllText($file, $new) }
} catch { };
try { Start-Process msedge -ArgumentList ('--app=' + $v.address), ('--user-data-dir=' + $q + $dir + $q), '--no-first-run', '--no-default-browser-check' -ErrorAction Stop }
catch { Start-Process $v.address -ErrorAction Stop }
"""
SCHEMES = {"computer": 0, "light": 1, "dark": 2}  # as Chromium and Edge number them
BARS = {"dark": "#191a1b", "light": "#ebe5da"}  # the page's own colours: --vscode-sideBar-background in page/theme.css
# Windows lets a program take the front only if it had the last input: hence an empty mouse event, which moves and clicks nothing.
# Without it the browser stayed behind mentat's window in 8 of 12 tries, with it in 0 of 15.
LINK = r"""
$a = [Console]::In.ReadLine();
try {
  $c = '[DllImport(~user32.dll~)] public static extern void mouse_event(uint f, uint x, uint y, uint d, System.UIntPtr e); [DllImport(~user32.dll~)] public static extern bool AllowSetForegroundWindow(int id);' -replace '~', [string][char]34;
  $u = Add-Type -PassThru -Name Front -Namespace Mentat -MemberDefinition $c;
  $u::mouse_event(1, 0, 0, 0, [UIntPtr]::Zero); [void]$u::AllowSetForegroundWindow(-1)
} catch { };
Start-Process $a -ErrorAction Stop
"""
LISTENS = """
Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 |
ForEach-Object {{ 'by ' + (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName }}
"""


def _powershell(script: str, line: str = "", env: dict[str, str] | None = None) -> str:
    """What the script prints. ValueError when it fails or Windows can't be reached. `env`: in place of mentat's own."""
    exe = shutil.which("powershell.exe", path=env["PATH"] if env else None) or "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    cwd = "/mnt/c" if os.path.isdir("/mnt/c") else "/"  # a Linux folder makes Windows programs complain
    try:
        done = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", " ".join(script.split())], input=line + "\n",
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=cwd, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"Windows' PowerShell doesn't answer ({type(e).__name__})") from None
    if done.returncode:
        raise ValueError((done.stderr.strip().splitlines() or ["PowerShell stopped with an error"])[0][:200])
    return done.stdout.strip()


def _distro() -> str:
    if not re.fullmatch(r"[\w.-]+", name := os.environ.get("WSL_DISTRO_NAME", "")):
        raise ValueError("WSL doesn't say which Linux this is")
    return name


def _shortcut(do: str, arguments: str = "", **more: str) -> str:
    return _powershell(SHORTCUT, json.dumps({"do": do, "distro": _distro(), "arguments": arguments, **more}))


def _arguments(mentat: Path) -> str:
    """For wslg.exe, which starts a program in WSL without a console window. It takes quotes around a name for a part of
    the name (WSL 3.0.5: "no distribution with the supplied name"). bash -l: with the person's PATH."""
    if re.search(r"\s", _name()):
        raise ValueError(f"{_name()!r} has a space in it, which WSL can't take")
    return f'-d {_distro()} -u {_plain(_name())} --cd ~ -- bash -lc "exec {shlex.quote(_plain(mentat))} web --app"'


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


def _path() -> str:
    """The folders where the page finds programs such as node: those of the terminal that turned the start on, from then on.
    Without what is gone tomorrow (uv's own, a venv), and never a project's: its files don't choose what mentat runs."""
    if _ours(_unit()) and (had := re.search(r'^Environment="PATH=([^"\n]*)"$', _unit().read_text(encoding="utf-8"), re.M)):
        return had[1]
    home = Path.home()
    projects = [Path(f) for f in (*tui.trusted_folders(), os.environ.get("VIRTUAL_ENV")) if f and Path(f) != home]

    def lasts(entry: str) -> bool:
        path = Path(entry)
        real = path.resolve()
        if not path.is_absolute() or "uv" in path.parts or re.search(r"[\"'\\$`%\n\r]", entry):
            return False
        # A tool in a hidden folder of the home folder, such as ~/.nvm, can be a git clone and is still no project
        hidden = path.is_relative_to(home) and path != home and path.relative_to(home).parts[0].startswith(".")
        return not any(p.is_relative_to(f) for p in (path, real) for f in projects) and (
            hidden or not any((f / ".git").exists() for p in (path, real) for f in (p, *p.parents) if f != home))
    return os.pathsep.join(dict.fromkeys(filter(lasts, os.environ.get("PATH", "").split(os.pathsep))))


def _service(mentat: Path) -> str:
    """KillMode and OOMPolicy: the model server that a chat starts also serves the chats in terminals, and its end isn't ours."""
    return f"""{MARK}
[Unit]
Description=mentat's page, on this computer only
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Environment="PATH={_path()}"
ExecStart="{_plain(mentat)}" web --serve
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
            raise ValueError(f"systemd didn't turn it off: {done.stderr.strip()}. To try it yourself: systemctl --user disable {UNIT}")
        if not _unit().exists() and BOOTED.is_dir() and (mentat := program()):
            _put(_unit(), _service(mentat))  # so that setup and updates know
        return False
    if detect_os() == "wsl":
        raise ValueError("Windows starts WSL only when something uses it, so mentat can't start with the computer there. Its icon starts it")
    if not BOOTED.is_dir() or not shutil.which("systemctl"):
        raise ValueError("This Linux doesn't use systemd, so mentat can't start with the computer. Its icon starts it")
    mentat = program()
    if _sudo() or not mentat:
        from . import release
        raise ValueError(SUDO if _sudo() else f"The mentat command isn't installed, and that is what would start. Install mentat first: {release.INSTALL}")
    before, unit = _unit().read_text(encoding="utf-8") if boot() else None, _service(mentat)
    try:
        if before is None and not _unit().exists():  # its link first: killed between the two, it would look turned off for good
            wants.parent.mkdir(parents=True, exist_ok=True)
            wants.unlink(missing_ok=True)
            wants.symlink_to(_unit())
        _put(_unit(), unit)
    except OSError as e:
        raise ValueError(f"The file that starts mentat can't be written: {e}. Look at {_unit()}, then try again") from None
    taken = False
    try:
        for args in (("daemon-reload",), ("enable", UNIT)):
            if (done := _user(*args)).returncode:
                raise ValueError(f"systemd didn't take it: {done.stderr.strip()}. To see whether it runs for you: systemctl --user status")
        taken = True
    finally:  # also after Ctrl+C
        if not taken and before is None:  # left here it would look as if the person had turned it off
            _unit().unlink()
            wants.unlink(missing_ok=True)
        elif not taken:
            _unit().write_text(before, encoding="utf-8")
    if before is not None or (LINGER / _name()).exists():  # they may have turned the start before the login off
        return True
    try:
        early = not subprocess.run(["loginctl", "--no-ask-password", "enable-linger", _name()], capture_output=True, timeout=30, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        early = False
    if early:
        print("  Your own services now start before you log in, mentat's page with them. To end that: loginctl disable-linger")
    else:
        print(f"  mentat starts when you log in. For a start before that, run: sudo loginctl enable-linger {_name()}")
    return True


def gone() -> str:
    """The program that the service starts, if it isn't there any more. systemd takes such a service, and finds out too late."""
    found = re.search(r'^ExecStart="([^"\n]+)"', _unit().read_text(encoding="utf-8"), re.M) if _ours(_unit()) else None
    return found[1] if found and not Path(found[1]).exists() else ""


def declined() -> bool:
    """The person turned the start with the computer off: setup and updates leave it off."""
    return _ours(_unit()) and not boot()


def screen() -> dict[str, str]:
    """The environment for a program with a window. A service that started before the login has no screen in its own."""
    names = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "DBUS_SESSION_BUS_ADDRESS")
    now = {} if has_screen(dict(os.environ)) else dict(
        line.split("=", 1) for line in _user("show-environment").stdout.splitlines() if line.partition("=")[0] in names)
    return {**os.environ, **now}


# ---------- the page that runs ----------

def ask(folders: Sequence[Path] = (), again: bool = False) -> str | None:
    """An address from the page that runs, and its folders on the line after it. None when none runs. `folders`: what it
    should show, which the person trusts. `again`: it should become the installed version, and answers "again" if it can."""
    at = Path.home() / ".local" / "share" / "mentat"
    if not (at / "web.sock").exists():
        return None  # a Bell takes the lock for a moment, and a page that is just starting would give up
    bell = web.Bell(at)
    try:
        if bell.held:  # nobody is behind the socket: a killed mentat left it
            bell.path.unlink(missing_ok=True)
        return None if bell.held else bell.ask(folders, again)
    finally:
        bell._lock.close()


def running() -> int | None:
    """The port of the page that runs."""
    found = re.match(r"\w+://[^/]*:(\d+)/", ask() or "")
    return int(found[1]) if found else None


def _page() -> int | None:
    """The process of the page that runs, if it runs in the background. One in a terminal is the person's to stop."""
    folder = None
    try:
        folder = os.open(Path.home() / ".local" / "share" / "mentat", os.O_PATH)
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(f"/proc/self/fd/{folder}/web.sock")  # as in web.Bell, for a long path
            pid, uid, _gid = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        return pid if uid == os.getuid() and b"--serve" in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0") else None
    except OSError:
        return None
    finally:
        if folder is not None:
            os.close(folder)


def _ended(pid: int, seconds: float | None = None) -> bool:
    """Wait until that process is gone."""
    try:
        fd = os.pidfd_open(pid)
    except OSError:
        return True
    try:
        return bool(select.select([fd], [], [], seconds)[0])
    finally:
        os.close(fd)


def _stop(pid: int) -> bool:
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return True
    return _ended(pid, PATIENCE)


def start() -> bool:
    """Start the page in the background if it isn't running. True once it answers."""
    if ask():
        return True
    proc = None
    if service := _ours(_unit()) and not gone():
        _user("reset-failed", UNIT)
    if not service or _user("start", UNIT).returncode:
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


def _agents(page: int) -> bool:
    """Whether an agent of that page still runs. After an update an idle one ends by itself (daemons.should_exit_for_update)."""
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            if int(stat.read_text(errors="replace").rpartition(")")[2].split()[1]) == page and b"--json" in stat.with_name("cmdline").read_bytes().split(b"\0"):
                return True
        except OSError:
            continue  # it ended meanwhile
    return False


def _open(port: int | None) -> bool:
    """Whether a window or tab shows the page on that port: its connection stays."""
    end = f":{port or 0:04X}"  # as the kernel lists it
    try:
        return any(row.split()[1].endswith(end) and row.split()[3] == "01" for row in Path("/proc/net/tcp").read_text().splitlines()[1:])
    except OSError:
        return False


def _again() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "web.again"


def reopens() -> bool:
    """Whether a window was open at the update that just ended (`renew`). Says it once."""
    try:
        fresh = 0 <= time.time() - _again().stat().st_mtime < 60
        _again().unlink()
    except OSError:
        return False
    return fresh


def become(left: str) -> None:
    """This process becomes the installed mentat's page (web.Door.hand). Comes back only if that failed."""
    mentat = program()
    cmd = [str(mentat)] if mentat else [sys.executable, "-P", "-m", "mentat"]
    try:
        os.chdir(Path.home())
        os.execve(cmd[0], [*cmd, "web", "--serve"], {**os.environ, web.LEFT: left})
    except OSError as e:
        print(f"  [fail] mentat's page can't go on as the new version: {e}. To start it again: mentat web", flush=True)


def _stays() -> None:
    print("  mentat's page is busy, so it stays on the older version until " +
          ("you run: wsl --shutdown" if detect_os() == "wsl" else "the computer or `systemctl --user restart mentat` starts it again"))


def renew() -> None:
    """After an update: a page in the background goes on as the new version, and so does its window, unless a chat is busy. One
    up to 0.2.1252 can only start again, under another address, so a new window opens for the one it leaves behind. The very
    last step of an update, which may run below that page: nothing here waits for its end."""
    if not (page := _page()):
        return
    end = time.monotonic() + PATIENCE
    while _agents(page):
        if time.monotonic() > end:
            return _stays()
        time.sleep(0.05)
    shown = _open(running())
    print("  mentat's page starts again with the new version. " + ("Its window comes back in a moment." if shown else "Open it from your apps, or run: mentat web"), flush=True)
    if shown:
        _again().touch()  # whatever goes wrong from here on, the next start opens a window
    if (said := ask(again=True)) == "again":
        return
    if said == "busy":
        _again().unlink(missing_ok=True)
        return _stays()
    if shown and detect_os() == "wsl":  # a closed terminal takes the way to Windows along, and then no window comes
        print("  Leave this terminal open until the new window is there. Then close the old one.", flush=True)
    if _user("show", "--property=MainPID", "--value", UNIT).stdout.strip() == str(page):
        _user("--no-block", "try-restart", UNIT)
    else:
        subprocess.Popen([sys.executable, "-P", "-c", f"from mentat import starter; starter._stop({page}) and starter.start()"], cwd=Path.home(),
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stay() -> None:
    """In WSL: Windows ends a Linux that no Windows program uses, whatever still runs in it. The program behind the icon, which
    has no window, stays for as long as the page runs. One of them is enough."""
    with open(Path.home() / ".local" / "share" / "mentat" / "web.stay", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        end = time.monotonic() + PATIENCE
        while time.monotonic() < end:  # after an update another page follows
            if page := _page():
                _ended(page)
                end = time.monotonic() + PATIENCE
            time.sleep(0.05)


# ---------- the window ----------

class _Once(ThreadingHTTPServer):
    """Sends the browser on to the page, one time. A command line is open to every account, so the browser gets this
    server's address there and never the page's. It answers only a browser of this account (the kernel says whose it is)
    that has the token, which keeps out a command in mentat's sandbox. No file: the page refuses to be opened from one."""

    daemon_threads = True

    def __init__(self, address: str):
        self.address, self.token, self.opened = address, secrets.token_urlsafe(16), threading.Event()
        super().__init__((web.HOST, 0), _Forward)

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)  # HTTPServer's asks the DNS for this computer's name
        self.server_name, self.server_port = self.server_address[:2]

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


def has_screen(env: dict[str, str]) -> bool:
    return bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))


def _windows() -> list[Path]:
    """The browser's folder for mentat's window alone, for the Chromium snap, which may write only below its own, and for others."""
    return [Path.home() / "snap/chromium/common/mentat", Path.home() / ".local/share/mentat/window"]


def _window() -> Path:
    return _windows()[not _snap()]


def _drop(folder: Path) -> str:
    """Take such a folder away. Says so if a window is open in it: its browser would write it anew."""
    try:
        os.kill(int(os.readlink(folder / "SingletonLock").rpartition("-")[2]), 0)  # "computer-pid", there while the browser runs
    except (OSError, ValueError, OverflowError):
        shutil.rmtree(folder, ignore_errors=True)
    return f"A folder of mentat's window is still there, since the window is open: {folder}" if folder.exists() else ""


def _swap(file: Path, data: bytes) -> None:
    """In one step, also when mentat is started twice at once: nobody reads half a file, and a full disk leaves the old one."""
    new = file.with_name(f"{file.name}.{secrets.token_hex(4)}")
    try:
        new.write_bytes(data)
        os.replace(new, file)
    finally:
        new.unlink(missing_ok=True)


def _dress(folder: Path) -> list[str]:
    """Give the window's title bar mentat's theme and colour. On Wayland the browser draws it, in the desktop's colours unless
    told otherwise, and ignores the page's. On X11 the desktop draws it, and nothing here changes that (tried with Ubuntu's
    mutter 46). A theme of the browser's own has the exact colour, and Chromium takes one from its command line. Chrome doesn't:
    there the bar is only dark or light. The browser reads this when its first window opens. Gives back what the command line needs."""
    theme = settings.load()["theme"]
    scheme, bar = SCHEMES.get(theme, 2), folder / "bar"
    file = folder / "Default" / "Preferences"
    try:
        had = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        had = {}
    new = had if isinstance(had, dict) else {}  # the window's size is in there too
    for part, colours in (("browser", {"color_scheme": scheme, "color_scheme2": scheme, "is_grayscale2": True}), ("extensions", {"system_theme": 0})):
        new[part] = {**(new[part] if isinstance(new.get(part), dict) else {}), "theme": colours}
    # Chromium keeps the window's size under "127.0.0.1_/mentat" with each dot as a step down, and looks for it under the whole name (tried: 159).
    with contextlib.suppress(KeyError, TypeError):
        places = new["browser"]["app_window_placement"]
        places["127.0.0.1_/mentat"] = places["127"]["0"]["0"]["1_/mentat"]
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        file.parent.mkdir(exist_ok=True, mode=0o700)
        _swap(file, json.dumps(new).encode())
        if theme not in BARS:  # as the desktop's, which only the browser can follow
            return []
        colour = [int(BARS[theme][n:n + 2], 16) for n in (1, 3, 5)]
        bar.mkdir(exist_ok=True)
        _swap(bar / "manifest.json", json.dumps({"manifest_version": 3, "name": "mentat", "version": "1", "theme": {
            "colors": dict.fromkeys(("frame", "frame_inactive", "toolbar"), colour)}}).encode())
    except OSError:
        return []  # a bar in another colour is no reason to open no window
    return [f"--load-extension={bar}"]


def open_window(address: str, wsl: bool) -> bool:
    """Open the page in a window of its own, or as a tab where there is only another browser. True once a browser has
    fetched it (on Windows: once one was started)."""
    if wsl:
        try:
            scheme = SCHEMES.get(settings.load()["theme"], 2)
            fresh = {"browser": {"theme": {"color_scheme": scheme, "color_scheme2": scheme}}}
            _powershell(WINDOW, json.dumps({"address": address, "window": f"{urlsplit(address).hostname}_/", "scheme": scheme, "fresh": json.dumps(fresh, separators=(",", ":"))}))
        except ValueError:
            return False
        return True
    env = screen()
    if not has_screen(env):
        return False
    app, x11 = _browser(), _on_x11()
    if _made() and (not installed(False) or _snap() and _kept() != x11):
        install(False, x11)  # another browser or kind of window since: the dock knows it by another name
    with _Once(address) as once:
        threading.Thread(target=once.serve_forever, args=(0.05,), daemon=True).start()
        here = f"http://127.0.0.1:{once.server_port}/mentat?{once.token}"
        try:
            own = [f"--ozone-platform={'x11' if x11 else 'wayland'}", f"--user-data-dir={_window()}", *QUIET, *_dress(_window())] if app else []
            for cmd in ([app, *own, f"--app={here}"] if app else [], ["xdg-open", here]):
                if cmd and shutil.which(cmd[0]) and _fetched(cmd, env, once):
                    return True
        finally:
            once.shutdown()
    return False


COPY = "Copy the link and open it in your browser yourself"


def open_link(url: object) -> None:
    """A link of the page in the person's usual browser: mentat's window has none of their sign-ins."""
    if not isinstance(url, str) or len(url) >= 8000 or not re.fullmatch(r"(?i)https?://[!#-;=?-~]+", url):
        raise ValueError("that is no web address")
    if re.match(r"[^:]+:[/\\]*[^/?#]*@", url):  # browsers take any number of slashes there
        raise ValueError("an address with @ before the site name can hide where it leads")
    if detect_os() == "wsl":
        try:
            _powershell(LINK, url)
        except ValueError as e:
            raise ValueError(f"{str(e).rstrip('.')}. {COPY}") from None
        return
    if not has_screen(env := screen()):
        raise ValueError(f"no desktop is open on the computer that mentat runs on. {COPY}")
    try:
        subprocess.Popen(["xdg-open", url], cwd="/", env=env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise ValueError(f"xdg-open doesn't start ({e.strerror}). {COPY}") from None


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


def suggest() -> int:
    """The first free port: the page's own two, else one after them. None of those that the system hands out by itself."""
    wsl = detect_os() == "wsl"
    return next(port for port in (*web.PORTS, *range(7677, 32768)) if who_has(port, wsl) is None)
