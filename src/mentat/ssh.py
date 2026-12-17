"""SSH module for mentat (Phase 1): ~/.ssh/config hosts registry, ControlMaster sessions, and remote tools.

Zero dependencies (stdlib + system `ssh`), 100% local/LAN only, refuses to SSH into this machine itself.
"""

from __future__ import annotations

import base64
import hashlib
import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path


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
