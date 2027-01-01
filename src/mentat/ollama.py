"""What is left of Ollama, the engine mentat used before llama.cpp: enough to find it and take it away (ollama_removal.py)."""

from __future__ import annotations

import json
import shutil
import urllib.request
from pathlib import Path

from .system import Runner, sudo_prefix

API = "http://127.0.0.1:11434"
DROPIN = Path("/etc/systemd/system/ollama.service.d/mentat.conf")  # the settings an older mentat gave its service
RULE = Path("/etc/mentat/offline.nft")  # the firewall rule that an older mentat made to keep it off the internet
RULE_UNIT = Path("/etc/systemd/system/mentat-offline.service")  # loads it when the computer starts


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


def remove_rule(r: Runner) -> None:
    """Take the old firewall rule away, if it is there."""
    if not RULE.exists() and not RULE_UNIT.exists():
        return  # nothing needs sudo
    r.run([*sudo_prefix(), "systemctl", "disable", "--now", RULE_UNIT.name], check=False)
    r.run([*sudo_prefix(), "nft", "delete", "table", "inet", "mentat"], check=False)
    r.run([*sudo_prefix(), "rm", "-f", str(RULE), str(RULE_UNIT)], check=False)
