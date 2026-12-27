"""Offline mode: the model engine stays off the internet.

mentat downloads no models and no engine while it is on. llama.cpp's server itself has nothing to block: it runs as
this user, listens on localhost, always gets `--offline` and has no update check, so no firewall rule or sudo.

When mentat ran on Ollama, this was a firewall rule for Ollama's service. An old one still counts as on, and turning
offline mode off removes it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .system import Runner, sudo_prefix

TABLE = "mentat"
RULES_PATH = Path("/etc/mentat/offline.nft")
FLAG = Path.home() / ".config" / "mentat" / "offline"
UNIT_PATH = Path("/etc/systemd/system/mentat-offline.service")


def is_on() -> bool:
    # Turned on under Ollama before the flag existed, or by hand: still on after a move to llama.cpp
    return FLAG.exists() or was_enabled()


def was_enabled() -> bool:
    """Ollama's rule is set up on this machine. Unlike reading the rule itself, asking systemd needs no sudo."""
    try:
        return subprocess.run(["systemctl", "is-enabled", "--quiet", UNIT_PATH.name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def turn_on(r: Runner) -> None:
    r.write(FLAG, "on\n")


def turn_off(r: Runner, keep: bool = False) -> None:
    """keep: only Ollama's firewall rule goes. Offline mode stays on, for a mentat that is installed again."""
    if keep:
        if not FLAG.exists() and was_enabled():
            turn_on(r)
    elif not r.dry_run:
        FLAG.unlink(missing_ok=True)
    if not RULES_PATH.exists() and not was_enabled():
        return  # no rule left from Ollama, so nothing needs sudo
    remove_rule(r)


def remove_rule(r: Runner) -> None:
    """Take Ollama's firewall rule away."""
    r.run([*sudo_prefix(), "systemctl", "disable", "--now", "mentat-offline.service"], check=False)
    r.run([*sudo_prefix(), "nft", "delete", "table", "inet", TABLE], check=False)
    r.run([*sudo_prefix(), "rm", "-f", str(RULES_PATH), str(UNIT_PATH)], check=False)
