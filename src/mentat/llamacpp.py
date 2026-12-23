"""llama.cpp's server as mentat's engine (docs/plans/llama-server.md). Off unless MENTAT_ENGINE=llamacpp, or that
word in ~/.config/mentat/engine (which the CLI and the VS Code panel both follow).

This part picks the engine and asks the server which models it has. The chat itself comes next.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CONFIG = Path.home() / ".config" / "mentat" / "engine"
API = "http://127.0.0.1:11435"
KEY_FILE = Path.home() / ".local" / "share" / "mentat" / "engine" / "key"  # readable by this user only

# Never through a proxy: these calls stay on this machine and carry the server's key.
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def on() -> bool:
    choice = os.environ.get("MENTAT_ENGINE", "").strip()  # wins over the file, so `ollama` is always a way back
    if not choice:
        try:
            choice = CONFIG.read_text().strip()
        except (OSError, ValueError):
            return False
    return choice.lower() == "llamacpp"


def api() -> str:
    """Where the server listens. MENTAT_LLAMACPP_API (tests, a hand-started server) only takes this machine."""
    url = os.environ.get("MENTAT_LLAMACPP_API", "").rstrip("/")
    try:
        parts = urllib.parse.urlparse(url)
        local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1") and parts.port
    except ValueError:
        local = False
    return url if local else API


def headers() -> dict[str, str]:
    out = {"Content-Type": "application/json"}
    try:
        key = Path(os.environ.get("MENTAT_LLAMACPP_KEY_FILE") or KEY_FILE).read_text().strip()
    except OSError:
        key = ""
    return {**out, "Authorization": f"Bearer {key}"} if key else out


# ---------------------------------------------------------------- which models

def models(timeout: float = 3) -> list[dict]:
    """The server's models: {"name", "loaded"}. A server started for one model gives no status: it is loaded.
    Raises OSError or ValueError when it doesn't answer."""
    with _open(urllib.request.Request(api() + "/models", headers=headers()), timeout=timeout) as resp:
        data = json.loads(resp.read() or b"{}").get("data") or []
    # The server rewrites a name like "x:0.8b" as if it named a quantization; an alias keeps mentat's own name.
    return [{"name": (m.get("aliases") or [m.get("id")])[0],
             "loaded": (m.get("status") or {}).get("value", "loaded") == "loaded"} for m in data]


def running() -> bool:
    try:
        with _open(api() + "/health", timeout=2) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        return e.code == 503  # up, still loading
    except (OSError, ValueError):
        return False
