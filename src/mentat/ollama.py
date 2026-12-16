"""Install and configure Ollama on Linux / WSL."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from .models import Tier
from .system import Runner, sudo_prefix

API = "http://127.0.0.1:11434"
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
        r.run(["sh", str(script)])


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
    try:
        return [m["name"] for m in api("/api/tags").get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return []


def has_model(model: str) -> bool:
    names = local_models()
    return model in names or (":" not in model and f"{model}:latest" in names)


def pull(r: Runner, model: str) -> None:
    r.run(["ollama", "pull", model])


def warm_check(model: str) -> dict:
    """Load the model with a tiny prompt; return speed and where it ran."""
    out = api("/api/generate", {"model": model, "prompt": "Reply with: ok", "stream": False,
                                "options": {"num_predict": 16}}, timeout=600)
    tps = out["eval_count"] / out["eval_duration"] * 1e9 if out.get("eval_duration") else 0.0
    loaded = {m["name"]: m for m in api("/api/ps").get("models", [])}
    info = loaded.get(model, {})
    size, vram = info.get("size", 0), info.get("size_vram", 0)
    gpu_pct = round(100 * vram / size) if size else 0
    return {"tokens_per_sec": round(tps, 1), "gpu_percent": gpu_pct,
            "context": info.get("context_length")}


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
