"""The person's own terminal window, in the project's folder: outside the sandbox and without mentat, for what needs their
sign-ins. The page can only ask that it opens. Which program and which folder, and that nothing runs in it, is decided here."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import starter
from .system import detect_os

PLACES = "/usr/local/bin:/usr/bin:/bin:/snap/bin"  # not the PATH that mentat was started with: a project's environment can be in it
# What tells a program its folder. Without one it begins where it is started. The desktop's own choice comes first.
KNOWN = {"gnome-terminal": "--working-directory=", "ptyxis": "--new-window --working-directory=", "kgx": "--working-directory=", "konsole": "--workdir ",
         "xfce4-terminal": "--working-directory=", "mate-terminal": "--working-directory=", "tilix": "--working-directory=", "ghostty": "--working-directory=",
         "kitty": "--directory=", "alacritty": "--working-directory ", "wezterm": "start --cwd ", "foot": "--working-directory=", "xterm": ""}
DESKTOPS = {"KDE": "konsole", "XFCE": "xfce4-terminal", "MATE": "mate-terminal"}
# wsl.exe in a console of its own: Windows shows it in the terminal that the person chose there.
WINDOWS = "$a = [Console]::In.ReadLine(); Start-Process wsl.exe -ArgumentList $a -ErrorAction Stop"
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


def clean(env: dict[str, str], folder: Path) -> dict[str, str]:
    """Without what mentat's own start put there: the shell in that window would find a project's programs before the system's."""
    inside = [folder, *([Path(env["VIRTUAL_ENV"])] if env.get("VIRTUAL_ENV") else [])]
    path = [p for p in env.get("PATH", PLACES).split(os.pathsep) if p.startswith("/") and not any(Path(p).resolve().is_relative_to(f.resolve()) for f in inside)]
    return {**{k: v for k, v in env.items() if not k.startswith(("MENTAT_", "PYTHON", "VIRTUAL_ENV"))}, "PATH": os.pathsep.join(path) or PLACES}


def there() -> bool:
    return detect_os() == "wsl" or bool(starter.has_screen(env := starter.screen()) and command(Path("/"), env))


def start(folder: Path) -> None:
    """ValueError: why it can't."""
    if time.monotonic() - _last[0] < PAUSE:
        return
    _last[0] = time.monotonic()
    if detect_os() == "wsl":
        if not re.fullmatch(r"/[\w./+@~-]*", str(folder), re.ASCII):
            raise ValueError("the folder's name has a sign in it that Windows can't take")
        starter._powershell(WINDOWS, f"-d {starter._distro()} --cd {folder}")
        return
    if not starter.has_screen(env := starter.screen()) or not (words := command(folder, env)):
        raise ValueError("no terminal was found on the computer that mentat runs on")
    try:
        subprocess.Popen(words, cwd=folder, env=clean(env, folder), start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise ValueError(f"{Path(words[0]).name} doesn't start ({e.strerror})") from None
