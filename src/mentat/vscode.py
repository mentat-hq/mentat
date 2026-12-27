"""What mentat needs to know about VS Code to take its old extension out (takeout.py). It goes together with that."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

MENTAT_EXT = "mentat.mentat-agent"
DEV_EXT = "mentat.mentat-agent-dev"  # what `mentat try` installed


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments (outside strings) and trailing commas."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(c)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def user_settings_path(os_name: str) -> Path | None:
    if os_name == "windows":
        return Path(os.environ["APPDATA"]) / "Code/User/settings.json"
    if os_name == "macos":
        return Path.home() / "Library/Application Support/Code/User/settings.json"
    if os_name == "linux":
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Code/User/settings.json"
    if os_name == "wsl":
        # The VS Code window runs on Windows; its user settings live there.
        try:
            appdata = subprocess.run(["cmd.exe", "/c", "echo %APPDATA%"], capture_output=True, text=True,
                                     timeout=20, cwd="/mnt/c").stdout.strip()
            if appdata and "%" not in appdata:
                win = subprocess.run(["wslpath", "-u", appdata], capture_output=True, text=True,
                                     timeout=10).stdout.strip()
                return Path(win) / "Code/User/settings.json"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None
