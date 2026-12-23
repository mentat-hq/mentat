"""Install and configure Ollama on Linux / WSL."""

from __future__ import annotations

import contextlib
import ipaddress
import json
import shlex
import socket
import os
import shutil
import sys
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
DEFAULT_NUM_CTX = 32768
# Sent with every conductor call (#366): Ollama's 5 min default unloads an idle conductor during a long worker
# run, and the next handoff reloads it. Each loaded model keeps its own runner and prefix cache, so on 16 GB the
# conductor, worker and a small reviewer all stay resident. Workers keep Ollama's default, so a big worker model
# doesn't hold the GPU for long after a session.
KEEP_ALIVE = "30m"


def chat_options(num_ctx: int = DEFAULT_NUM_CTX, **extra) -> dict:
    """Unified Ollama options dict (#84) so identical num_ctx is sent on every call and KV cache is preserved."""
    from .hardware import max_ctx
    opts: dict = {"num_ctx": max_ctx(int(num_ctx or DEFAULT_NUM_CTX))}
    if os.environ.get("MENTAT_NUM_GPU", "").isdigit():  # hardware tiers: 0 = simulate a machine without a GPU
        opts["num_gpu"] = int(os.environ["MENTAT_NUM_GPU"])
    if os.environ.get("MENTAT_SEED", "").isdigit():  # bench: a fixed sampling seed (#366)
        opts["seed"] = int(os.environ["MENTAT_SEED"])
    temp = os.environ.get("MENTAT_TEMPERATURE", "").strip()
    if temp:  # headless runs that must repeat (#376); unset = the model's own default
        try:
            t = float(temp)
            if 0 <= t < float("inf"):  # nan and inf would make the request invalid JSON
                opts["temperature"] = t
        except ValueError:
            pass
    opts.update(extra)
    return opts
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


# `mentat doctor` (#463): Ollama's API has no login, so find addresses that other machines can reach.

def _loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False  # any other name could point anywhere
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback


def _parse_proc(text: str, ports: set[int]) -> list[tuple[str, int]]:
    """Listening (state 0A) sockets on `ports` from /proc/net/tcp or tcp6 text."""
    found = []
    for line in text.splitlines()[1:]:
        try:
            _, local, _, state = line.split()[:4]
            addr, port = local.split(":")
            # the address is a run of 32-bit words, each written in the machine's byte order
            raw = b"".join(int(addr[i:i + 8], 16).to_bytes(4, sys.byteorder) for i in range(0, len(addr), 8))
            if state == "0A" and int(port, 16) in ports:
                found.append((str(ipaddress.ip_address(raw)), int(port, 16)))
        except ValueError:
            continue
    return found


def _listening(ports: set[int]) -> list[tuple[str, int]]:
    """(address, port) of the real listening sockets; empty when none are found or they can't be read."""
    texts = []
    for path in ("/proc/net/tcp", "/proc/net/tcp6"):  # Linux and WSL
        with contextlib.suppress(OSError):
            texts.append(Path(path).read_text(errors="replace"))
    if texts:
        return [s for t in texts for s in _parse_proc(t, ports)]
    found = []
    if shutil.which("lsof"):
        for port in ports:
            try:
                out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
                                     capture_output=True, text=True, errors="replace", timeout=5).stdout
            except (OSError, subprocess.TimeoutExpired):
                continue
            for f in (line.split() for line in out.splitlines()):
                if len(f) > 5 and f[-1] == "(LISTEN)":
                    host = f[-2].rsplit(":", 1)[0].strip("[]")
                    if host == "*":
                        host = "::" if f[4] == "IPv6" else "0.0.0.0"
                    found.append((host, port))
    return found


def _parse_host(value: str) -> tuple[str, int]:
    """An OLLAMA_HOST value as (host, port): [scheme://]host[:port], [v6], bare v6 or ":port"."""
    s = value.strip().strip("\"'").strip()
    if not s:
        return "127.0.0.1", 11434
    scheme, sep, rest = s.partition("://")
    s = (rest if sep else s).split("/")[0]
    default = {"http": 80, "https": 443}.get(scheme.lower(), 11434) if sep else 11434
    if s.startswith("["):
        host, _, tail = s[1:].partition("]")
        port = tail[1:]
    elif s.count(":") == 1:
        host, port = s.split(":")
    else:
        host, port = s, ""
    return host or "0.0.0.0", int(port) if port.isdecimal() else default


def _systemd_host() -> str:
    """The address the ollama service is set to (Ollama's default when unset), or "" without such a service."""
    try:
        out = subprocess.run(["systemctl", "show", "ollama", "-p", "LoadState", "-p", "Environment"],
                             capture_output=True, text=True, errors="replace", timeout=5).stdout
        if "LoadState=loaded" not in out.splitlines():
            return ""
        env = next((ln for ln in out.splitlines() if ln.startswith("Environment=")), "")
        pairs = shlex.split(env.removeprefix("Environment="))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""
    return dict(p.split("=", 1) for p in pairs if "=" in p).get("OLLAMA_HOST") or "127.0.0.1"


def exposed() -> list[str]:
    """Non-loopback addresses Ollama listens on, such as "0.0.0.0:11434". Never raises, no network requests."""
    configured = _parse_host(_systemd_host() or os.environ.get("OLLAMA_HOST", ""))
    urls = [API, *([GATE_DIRECT] if GATE_DROPIN.exists() else [])]
    ports = {configured[1], *(_parse_host(url)[1] for url in urls)}
    found = _listening(ports) or [configured]   # the setting only counts when no real socket says otherwise
    return sorted({f"[{h}]:{p}" if ":" in h else f"{h}:{p}" for h, p in found if not _loopback(h)})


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


def pull(r: Runner, model: str, check: bool = True) -> bool:
    return r.run(["ollama", "pull", model], check=check).returncode == 0


# A small, permanent file in Ollama's registry (qwen3:0.6b's config). Fetching it goes through the
# same redirect to Cloudflare R2 storage that model downloads use, so it tells us quickly whether
# downloads from ollama.com will work on this network.
PROBE_BLOB = ("https://registry.ollama.ai/v2/library/qwen3/blobs/"
              "sha256:b0830f4ff6a0220cfd995455206353b0ed23c0aee865218b154b7a75087b4e55")
HF_PROBE = "https://huggingface.co/api/models/Qwen/Qwen3-8B-GGUF"


def reachable(url: str, timeout: float = 15) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "mentat"}),
                                    timeout=timeout) as resp:
            resp.read(256)
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


def tool_check(model: str) -> tuple[bool, str]:
    """Ask the model a question it can only answer by calling a tool. True if it calls the tool
    with valid arguments, which mentat depends on."""
    tools = [{"type": "function", "function": {
        "name": "read_file", "description": "Read a file from the project and return its text.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
    try:
        out = api("/api/chat", {"model": model, "stream": False, "tools": tools, "options": {"temperature": 0},
                                "messages": [{"role": "user", "content":
                                              "What is in the file calc.py? Use the read_file tool."}]},
                  timeout=600)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return False, f"request failed: {e}"
    calls = (out.get("message") or {}).get("tool_calls") or []
    for c in calls:
        fn = c.get("function") or {}
        args = fn.get("arguments") or {}
        if fn.get("name") == "read_file" and isinstance(args, dict) and "calc.py" in str(args.get("path", "")):
            return True, "calls tools correctly"
    text = ((out.get("message") or {}).get("content") or "").strip().replace("\n", " ")
    return False, f"no valid tool call (replied: {text[:80]!r})"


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
