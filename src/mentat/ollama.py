"""What is left of Ollama, the engine mentat used before llama.cpp: enough to find it and take it away (ollama_removal.py)."""

from __future__ import annotations

import json
import shutil
import urllib.request
from pathlib import Path

from .system import Runner, sudo_prefix

API = "http://127.0.0.1:11434"
DROPIN = Path("/etc/systemd/system/ollama.service.d/mentat.conf")  # the settings an older mentat gave its service


def installed() -> bool:
    return shutil.which("ollama") is not None


def api(path: str, timeout: float = 5) -> dict:
    with urllib.request.urlopen(API + path, timeout=timeout) as resp:
        return json.loads(resp.read() or b"{}")


def remove_config(r: Runner) -> None:
    if DROPIN.exists() or r.dry_run:
        r.run([*sudo_prefix(), "rm", "-f", str(DROPIN)])
        r.run([*sudo_prefix(), "systemctl", "daemon-reload"])
        r.run([*sudo_prefix(), "systemctl", "restart", "ollama"], check=False)
