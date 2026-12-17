"""SSH module for mentat (Phase 1): ~/.ssh/config hosts registry, ControlMaster sessions, and remote tools.

Zero dependencies (stdlib + system `ssh`), 100% local/LAN only, refuses to SSH into this machine itself.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SSH_USERS_PATH = Path.home() / ".config" / "mentat" / "ssh_users.json"
_SSH_USER_HOST_RE = re.compile(r"\bssh\b[^\n;|&]*?\b([A-Za-z0-9._-]+)@([A-Za-z0-9._-]+)")


def load_ssh_users(path: Path | None = None) -> dict[str, list[str]]:
    """Return {host: [default_user, other_user, ...]} from ~/.config/mentat/ssh_users.json."""
    p = path or DEFAULT_SSH_USERS_PATH
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[str]] = {}
    for host, users in raw.items():
        if isinstance(users, str) and users.strip():
            out[str(host).lower()] = [users.strip()]
        elif isinstance(users, list):
            cleaned = [str(u).strip() for u in users if isinstance(u, str) and u.strip()]
            if cleaned:
                out[str(host).lower()] = cleaned
    return out


def remember_ssh_user(host: str, user: str, path: Path | None = None) -> None:
    """Remember an SSH username for a host (most recently used becomes index 0 / default)."""
    h, u = host.strip().lower(), user.strip()
    if not h or not u:
        return
    p = path or DEFAULT_SSH_USERS_PATH
    data = load_ssh_users(p)
    existing = [x for x in data.get(h, []) if x != u]
    data[h] = [u] + existing
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2))
    except OSError:
        pass


def extract_ssh_user_host(command: str) -> tuple[str, str] | None:
    """Extract (user, host) from an `ssh ... user@host ...` command string, if present."""
    m = _SSH_USER_HOST_RE.search(command or "")
    return (m.group(1), m.group(2)) if m else None


def format_ssh_users(path: Path | None = None) -> str:
    """Compact 1-line summary for the system prompt."""
    data = load_ssh_users(path)
    if not data:
        return ""
    parts = []
    for host, users in sorted(data.items()):
        if len(users) == 1:
            parts.append(f"{host}={users[0]}")
        else:
            parts.append(f"{host}={users[0]} (default) | {' | '.join(users[1:])}")
    return "\nRemembered SSH users: " + ", ".join(parts) + " (use default unless the task implies another, or ask to pick)."


@dataclass
class HostEntry:
    alias: str
    hostname: str = ""
    user: str = ""
    port: int = 22
    identity_file: str = ""


def parse_ssh_config(path: Path | None = None) -> list[HostEntry]:
    """Parse ~/.ssh/config into concrete HostEntry records (skipping wildcard patterns)."""
    cfg = path or (Path.home() / ".ssh" / "config")
    if not cfg.is_file():
        return []
    entries: list[HostEntry] = []
    current: list[HostEntry] = []
    for raw in cfg.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1].strip()
        if key == "host":
            current = []
            for alias in val.split():
                if "*" in alias or "?" in alias or alias.startswith("!"):
                    continue
                h = HostEntry(alias=alias, hostname=alias)
                entries.append(h)
                current.append(h)
        elif current:
            for h in current:
                if key == "hostname":
                    h.hostname = val
                elif key == "user":
                    h.user = val
                elif key == "port":
                    try:
                        h.port = int(val)
                    except ValueError:
                        pass
                elif key == "identityfile":
                    h.identity_file = os.path.expanduser(val)
    return entries


class SSHManager:
    """Manages persistent ControlMaster SSH sessions and remote_read / remote_write / remote_exec."""

    def __init__(self, *, config_path: Path | None = None, local_hosts: set[str] | None = None,
                 control_dir: Path | None = None):
        self.config_path = config_path
        self.local_hosts = {h.lower() for h in (local_hosts or set())}
        self.control_dir = control_dir or (Path.home() / ".cache" / "mentat" / "ssh")

    def list_hosts(self) -> list[HostEntry]:
        return parse_ssh_config(self.config_path)

    def _is_self(self, host: str) -> bool:
        target = host.strip().lower()
        if target in ("localhost", "127.0.0.1", "::1") or target in self.local_hosts:
            return True
        for h in self.list_hosts():
            if h.alias.lower() == target and h.hostname.lower() in self.local_hosts:
                return True
        return False

    def _control_path(self, host: str) -> Path:
        self.control_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(host.encode()).hexdigest()[:12]
        return self.control_dir / f"cm-{digest}.sock"

    def build_ssh_cmd(self, host: str, remote_cmd: str) -> list[str]:
        if self._is_self(host):
            raise ValueError(f"Refusing to SSH into this machine ({host}); run commands locally instead.")
        cpath = self._control_path(host)
        return [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10",
            "-o", "ControlMaster=auto",
            "-o", f"ControlPath={cpath}",
            "-o", "ControlPersist=10m",
            host,
            remote_cmd,
        ]

    def remote_exec(self, host: str, command: str, timeout: int = 60) -> str:
        cmd = self.build_ssh_cmd(host, command)
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return f"TIMED OUT after {timeout}s on {host}: {command}"
        out = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0:
            return f"FAILED (exit {res.returncode}) on {host}:\n{out}".strip()
        return out.strip() or "(no output)"

    def remote_read(self, host: str, path: str, start: int = 1, end: int = 200) -> str:
        s = max(1, int(start))
        e = max(s, int(end))
        cmd = f"sed -n '{s},{e}p' {shlex.quote(path)}"
        return self.remote_exec(host, cmd)

    def remote_write(self, host: str, path: str, content: str) -> str:
        b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        qpath = shlex.quote(path)
        cmd = f"mkdir -p $(dirname {qpath}) && printf '%s' {shlex.quote(b64)} | base64 -d > {qpath}"
        return self.remote_exec(host, cmd)
