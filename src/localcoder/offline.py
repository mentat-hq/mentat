"""Strict offline mode: a firewall rule so the Ollama service can only talk over localhost.

The model itself can't open connections; this guards against the Ollama program doing so
(update checks, cloud features). Pulling new models needs `localcoder offline off` first.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .system import Runner, sudo_prefix

TABLE = "localcoder"
RULES_PATH = Path("/etc/localcoder/offline.nft")
UNIT_PATH = Path("/etc/systemd/system/localcoder-offline.service")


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
Description=localcoder offline mode (block internet for the ollama user)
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
    nft = shutil.which("nft") or "/usr/sbin/nft"
    try:
        out = subprocess.run([*sudo_prefix(), "-n", nft, "list", "table", "inet", TABLE]
                             if sudo_prefix() else [nft, "list", "table", "inet", TABLE],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0


def turn_on(r: Runner) -> None:
    if not shutil.which("nft") and not Path("/usr/sbin/nft").exists():
        r.run([*sudo_prefix(), "apt-get", "install", "-y", "nftables"])
    r.write(RULES_PATH, rules(), sudo=True)
    r.write(UNIT_PATH, UNIT, sudo=True)
    r.run([*sudo_prefix(), "systemctl", "daemon-reload"])
    r.run([*sudo_prefix(), "systemctl", "enable", "--now", "localcoder-offline.service"])
    r.run([*sudo_prefix(), "systemctl", "restart", "localcoder-offline.service"])


def turn_off(r: Runner) -> None:
    r.run([*sudo_prefix(), "systemctl", "disable", "--now", "localcoder-offline.service"], check=False)
    r.run([*sudo_prefix(), "nft", "delete", "table", "inet", TABLE], check=False)
