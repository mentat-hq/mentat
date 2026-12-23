"""Offline mode: the model engine stays off the internet.

llama.cpp: mentat downloads no models and no engine while it is on. The server itself has nothing to block: it runs
as this user, listens on localhost, always gets `--offline` and has no update check, so no firewall rule or sudo.

Ollama: a firewall rule so its service can only talk over localhost.

The model itself can't open connections; this guards against the Ollama program doing so
(update checks, cloud features). Pulling new models needs `mentat offline off` first.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from . import llamacpp
from .system import Runner, sudo_prefix

TABLE = "mentat"
RULES_PATH = Path("/etc/mentat/offline.nft")
FLAG = Path.home() / ".config" / "mentat" / "offline"
UNIT_PATH = Path("/etc/systemd/system/mentat-offline.service")


def rules(user: str = "ollama") -> str:
    return (
        f"table inet {TABLE} {{\n"
        "  chain output {\n"
        "    type filter hook output priority 0; policy accept;\n"
        f'    meta skuid "{user}" oifname != "lo" counter drop\n'
        "  }\n"
        "}\n"
    )


UNIT = f"""[Unit]
Description=mentat offline mode (block internet for the ollama user)
After=network-pre.target
Before=ollama.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f {RULES_PATH}
ExecStop=/usr/sbin/nft delete table inet {TABLE}

[Install]
WantedBy=multi-user.target
"""


def is_on() -> bool:
    # Turned on under Ollama before the flag existed, or by hand: still on after a move to llama.cpp
    return FLAG.exists() or was_enabled() or (not llamacpp.on() and _rule_on())


def was_enabled() -> bool:
    """Ollama's rule is set up on this machine. Unlike reading the rule itself, asking systemd needs no sudo."""
    try:
        return subprocess.run(["systemctl", "is-enabled", "--quiet", UNIT_PATH.name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _rule_on() -> bool:
    nft = shutil.which("nft") or "/usr/sbin/nft"
    try:
        out = subprocess.run([*sudo_prefix(non_interactive=True), nft, "list", "table", "inet", TABLE],
                             capture_output=True, text=True, timeout=10)
        if not out.stderr.startswith("sudo:"):
            return out.returncode == 0
        # sudo wants a password here, so the rule can't be read: the unit that loads it still tells.
        unit = subprocess.run(["systemctl", "is-active", "--quiet", UNIT_PATH.name], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return unit.returncode == 0


def turn_on(r: Runner) -> None:
    r.write(FLAG, "on\n")
    if llamacpp.on():
        return
    if not shutil.which("nft") and not Path("/usr/sbin/nft").exists():
        pm = ["dnf", "install", "-y"] if not shutil.which("apt-get") and shutil.which("dnf") else ["apt-get", "install", "-y"]
        r.run([*sudo_prefix(), *pm, "nftables"])
    r.write(RULES_PATH, rules(), sudo=True)
    r.write(UNIT_PATH, UNIT, sudo=True)
    r.run([*sudo_prefix(), "systemctl", "daemon-reload"])
    r.run([*sudo_prefix(), "systemctl", "enable", "--now", "mentat-offline.service"])
    r.run([*sudo_prefix(), "systemctl", "restart", "mentat-offline.service"])


def turn_off(r: Runner) -> None:
    if not r.dry_run:
        FLAG.unlink(missing_ok=True)
    if llamacpp.on() and not RULES_PATH.exists():
        return  # no rule left from Ollama, so nothing needs sudo
    remove_rule(r)


def remove_rule(r: Runner) -> None:
    """Take Ollama's firewall rule away."""
    r.run([*sudo_prefix(), "systemctl", "disable", "--now", "mentat-offline.service"], check=False)
    r.run([*sudo_prefix(), "nft", "delete", "table", "inet", TABLE], check=False)
    r.run([*sudo_prefix(), "rm", "-f", str(RULES_PATH)], check=False)
