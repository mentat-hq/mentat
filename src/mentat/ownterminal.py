"""The person's own terminal window, in the project's folder: outside the sandbox and without mentat, for what needs their
sign-ins. The page can only ask that it opens. Which program and which folder, and that nothing runs in it, is decided here."""
from __future__ import annotations

import os
import pwd
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import starter, tui
from .system import detect_os

PLACES = "/usr/local/bin:/usr/bin:/bin:/snap/bin"  # not the PATH that mentat was started with: a project's environment can be in it
# What tells a program its folder. Without one it begins where it is started. The desktop's own choice comes first.
KNOWN = {"gnome-terminal": "--working-directory=", "ptyxis": "--new-window --working-directory=", "kgx": "--working-directory=", "konsole": "--workdir ",
         "xfce4-terminal": "--working-directory=", "mate-terminal": "--working-directory=", "tilix": "--working-directory=", "ghostty": "--working-directory=",
         "kitty": "--directory=", "alacritty": "--working-directory ", "wezterm": "start --cwd ", "foot": "--working-directory=", "xterm": ""}
DESKTOPS = {"KDE": "konsole", "XFCE": "xfce4-terminal", "MATE": "mate-terminal"}
# wsl.exe in a console of its own: Windows shows it in the terminal that the person chose there.
WINDOWS = "$a = [Console]::In.ReadLine(); Start-Process wsl.exe -ArgumentList $a -ErrorAction Stop"
# What such a program may have of mentat's own environment, which a project's can be mixed into: how to reach the screen, and the language.
SCREEN = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP")
PLAIN = re.compile(r"DBUS_SESSION_BUS_ADDRESS|XDG_RUNTIME_DIR|XDG_SESSION_TYPE|DESKTOP_SESSION|LANG|LANGUAGE|LC_[A-Z]+|TZ|SSH_AUTH_SOCK|GTK_IM_MODULE|QT_IM_MODULE|XMODIFIERS|"
                   r"WSL_DISTRO_NAME|WSL_INTEROP")
PAUSE = 2.0  # seconds: a double click opens one
_last = [0.0]


def command(folder: Path, env: dict[str, str]) -> list[str]:
    """[] when there is none."""
    named = [DESKTOPS[d] for d in env.get("XDG_CURRENT_DESKTOP", "").split(":") if d in DESKTOPS]
    for name in [*named, *KNOWN]:
        if exe := shutil.which(name, path=PLACES):
            words = KNOWN[name].split(" ")
            return [exe, *words[:-1], *([words[-1] + str(folder)] if words[-1] or words[:-1] else [])]
    return []


def clean(env: dict[str, str], folders: list[Path]) -> dict[str, str]:
    """Only what is known to be harmless: the shell in that window has none of the sandbox around it."""
    inside = [f.resolve() for f in [*folders, *([Path(env["VIRTUAL_ENV"])] if env.get("VIRTUAL_ENV") else [])]]
    path = [p for p in env.get("PATH", PLACES).split(os.pathsep) if p.startswith("/") and not any(Path(p).resolve().is_relative_to(f) for f in inside)]
    kept = {k: v for k, v in env.items() if (k in SCREEN or PLAIN.fullmatch(k)) and not any(str(f) in v for f in [*folders, *inside])
            and not (k.startswith("L") and "/" in v)}  # a language can be a folder, too
    me = pwd.getpwuid(os.getuid())
    return {**kept, "HOME": me.pw_dir, "USER": me.pw_name, "LOGNAME": me.pw_name, "SHELL": me.pw_shell, "PATH": os.pathsep.join(path) or PLACES}


def _by_the_session(words: list[str], folder: Path, env: dict[str, str]) -> bool:
    """The login session starts it, with the environment that the person's other programs have, and nothing of mentat's."""
    if not (exe := shutil.which("systemd-run", path=PLACES)):
        return False
    try:
        return not subprocess.run([exe, "--user", "--collect", "--quiet", "--property=Type=exec", "--property=KillMode=process", f"--working-directory={folder}", *(f"--setenv={k}={env[k]}" for k in SCREEN if k in env), "--", *(w.replace("$", "$$") for w in words)],  # KillMode: what was left running goes on without the window
                                  env=env, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        return False


def there() -> bool:
    return detect_os() == "wsl" or bool(starter.has_screen(env := starter.screen()) and command(Path("/"), env))


def start(folders: list[Path]) -> None:
    """In the first of the project's folders. ValueError: why it can't."""
    if time.monotonic() - _last[0] < PAUSE:
        return
    _last[0] = time.monotonic()
    folder = folders[0].resolve()
    if folder != folders[0] and not tui.is_trusted(folder):
        raise ValueError("the project's folder leads to another one now")
    if detect_os() == "wsl":
        if not re.fullmatch(r"/[\w./+@~-]*", str(folder), re.ASCII):
            raise ValueError(f"{folder} has a space or another sign in it that mentat can't hand to Windows. Open WSL yourself and go to that folder")
        starter._powershell(WINDOWS, f"-d {starter._distro()} --cd {folder}", clean(dict(os.environ), folders))
        return
    if not starter.has_screen(env := starter.screen()) or not (words := command(folder, env)):
        raise ValueError("no desktop or no terminal program was found on the computer that mentat runs on. mentat's own terminal needs neither")
    env = clean(env, folders)
    if _by_the_session(words, folder, env):
        return
    try:
        subprocess.Popen(words, cwd=folder, env=env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise ValueError(f"{Path(words[0]).name} doesn't start ({e.strerror}). Open it yourself and go to {folder}") from None
