"""Install and configure Ollama on Linux / WSL."""

from __future__ import annotations

import json
import socket
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import llamacpp
from .models import Tier
from .system import Runner, root_via_wsl, sudo_prefix

API = "http://127.0.0.1:11434"
# Tests (scripts/uicheck) point the agent at a scripted fake Ollama. Only this machine is accepted.
_override = os.environ.get("MENTAT_OLLAMA_API", "").rstrip("/")
if _override.startswith(("http://127.0.0.1:", "http://localhost:")):
    API = _override
DEFAULT_API = API

# The GPU gate (gpugate.py, `gpu-gate.sh on`) moves Ollama to 11433 and listens on 11434 itself. If the gate
# is down, mentat talks to Ollama directly instead of failing, and goes back once the gate answers again.
GATE_DROPIN = Path("/etc/systemd/system/ollama.service.d/zz-gpu-gate.conf")
GATE_DIRECT = "http://127.0.0.1:11433"
_gate = {"checked": 0.0, "direct": False}


def _port_open(base: str, timeout: float = 0.3) -> bool:
    host, port = base.rsplit("//", 1)[1].rsplit(":", 1)
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return True
    except OSError:
        return False


def check_gate(every: float = 10.0) -> str:
    """Point API past a dead GPU gate (or back once it is up). Returns a one-line note when it switches."""
    global API
    if llamacpp.on() or API not in (DEFAULT_API, GATE_DIRECT) or DEFAULT_API != "http://127.0.0.1:11434" or not GATE_DROPIN.exists():
        return ""
    now = time.time()
    if now - _gate["checked"] < every:
        return ""
    _gate["checked"] = now
    gate_up = _port_open(DEFAULT_API)
    if not gate_up and not _gate["direct"] and _port_open(GATE_DIRECT):
        API, _gate["direct"] = GATE_DIRECT, True
        return "GPU gate not answering: talking to Ollama directly"
    if gate_up and _gate["direct"]:
        API, _gate["direct"] = DEFAULT_API, False
        return "GPU gate back: Ollama calls take turns again"
    return ""


INSTALL_URL = "https://ollama.com/install.sh"
DROPIN = Path("/etc/systemd/system/ollama.service.d/mentat.conf")
LEGACY_DROPINS = [Path("/etc/systemd/system/ollama.service.d/localcoder.conf")]  # earlier name of this tool


def installed() -> bool:
    return shutil.which("ollama") is not None


def has_systemd() -> bool:
    try:
        out = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.stdout.strip() not in ("", "offline")


PACKAGE_INSTALL = {
    "apt-get": ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q"],
    "dnf": ["dnf", "install", "-y"],
    "pacman": ["pacman", "-S", "--noconfirm"],
    "zypper": ["zypper", "--non-interactive", "install"],
}


def missing_prereqs() -> list[str]:
    """Ollama's installer needs curl, and zstd to unpack its .tar.zst download."""
    return [tool for tool in ("curl", "zstd") if not shutil.which(tool)]


def install_prereqs(r: Runner) -> None:
    missing = missing_prereqs()
    if not missing:
        return
    for manager, cmd in PACKAGE_INSTALL.items():
        if shutil.which(manager):
            if manager == "apt-get":
                r.run([*sudo_prefix(), "apt-get", "update", "-q"], check=False)
            r.run([*sudo_prefix(), *cmd, *missing])
            return
    raise RuntimeError(f"install {' and '.join(missing)} with your package manager, then run setup again")


def install(r: Runner) -> None:
    install_prereqs(r)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "ollama-install.sh"
        r.run(["curl", "-fsSL", INSTALL_URL, "-o", str(script)])
        # started from Windows: run the installer as root via `wsl -u root` so it never asks for a sudo password
        # wsl.exe does not carry the Linux environment over, so pass proxy settings along explicitly
        proxy = [f"{k}={os.environ[k]}" for k in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE", "https_proxy", "http_proxy")
                 if os.environ.get(k)]
        via = root_via_wsl()
        r.run([*via, *(["env", *proxy] if via and proxy else []), "sh", str(script)])


def dropin_content(tier: Tier) -> str:
    return (
        "# Written by mentat. Remove with: mentat uninstall\n"
        "[Service]\n"
        f'Environment="OLLAMA_CONTEXT_LENGTH={tier.context}"\n'
        'Environment="OLLAMA_FLASH_ATTENTION=1"\n'
        'Environment="OLLAMA_KV_CACHE_TYPE=q8_0"\n'
        'Environment="OLLAMA_HOST=127.0.0.1:11434"\n'
    )


def configure(r: Runner, tier: Tier) -> None:
    r.write(DROPIN, dropin_content(tier), sudo=True)
    for legacy in LEGACY_DROPINS:
        if legacy.exists():
            r.run([*sudo_prefix(), "rm", "-f", str(legacy)])
    r.run([*sudo_prefix(), "systemctl", "daemon-reload"])
    r.run([*sudo_prefix(), "systemctl", "enable", "ollama"], check=False)
    r.run([*sudo_prefix(), "systemctl", "restart", "ollama"])
    if not r.dry_run:
        wait_ready()


def api(path: str, payload: dict | None = None, timeout: float = 5) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read() or b"{}")


def running() -> bool:
    if llamacpp.on():
        return llamacpp.running()
    try:
        api("/api/version", timeout=2)
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_ready(seconds: float = 30) -> None:
    end = time.time() + seconds
    while time.time() < end:
        if running():
            return
        time.sleep(1)
    raise RuntimeError(f"Ollama did not answer on {API} within {seconds:.0f}s (check: systemctl status ollama)")


def local_models() -> list[str]:
    if llamacpp.on():
        try:
            return [m["name"] for m in llamacpp.models()]
        except (OSError, ValueError):
            return []
    return own_models()


def own_models() -> list[str]:
    """Ollama's models, whichever engine mentat uses."""
    try:
        return [m["name"] for m in api("/api/tags").get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return []


def has_model(model: str) -> bool:
    names = local_models()
    return model in names or (":" not in model and f"{model}:latest" in names)


def read_dropin() -> str | None:
    try:
        return DROPIN.read_text()
    except OSError:
        return None


def remove_config(r: Runner) -> None:
    if DROPIN.exists() or r.dry_run:
        r.run([*sudo_prefix(), "rm", "-f", str(DROPIN)])
        r.run([*sudo_prefix(), "systemctl", "daemon-reload"])
        r.run([*sudo_prefix(), "systemctl", "restart", "ollama"], check=False)
