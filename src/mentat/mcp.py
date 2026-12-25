"""Local-only stdio MCP (Model Context Protocol) client for the mentat agent.

Discovers local stdio MCP servers from the configs of mentat, Kiro, KiroCrew, Claude Code and
Antigravity. Remote HTTP/SSE servers are always skipped to keep the zero-outbound invariant.
A server's command can still reach the network itself (npx, uvx, docker...), so each new server
needs a one-time approval and risky launchers are flagged.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from . import __version__

START_TIMEOUT = 30.0   # seconds for initialize + tools/list
CALL_TIMEOUT = 300.0   # seconds for one tool call
# Launchers that typically download packages or images, or talk to the network directly.
ONLINE_RISK = {"npx", "npm", "pnpx", "pnpm", "bunx", "bun", "yarn", "uvx", "pipx", "docker", "podman",
               "curl", "wget", "deno"}
_VAR_RX = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def _agent_sources(agents_dir: Path, scope: str) -> list[tuple[str, Path, str]]:
    """Return sorted Kiro agent JSON config entries for a project or user agents dir."""
    try:
        if not agents_dir.is_dir():
            return []
        return [
            (f"Kiro ({scope} agent, {p.stem})", p, "plain")
            for p in sorted(agents_dir.glob("*.json"))
            if p.is_file()
        ]
    except OSError:
        return []


def config_sources(root: Path, home: Path | None = None) -> list[tuple[str, Path, str]]:
    """(label, path, kind) in precedence order: project configs first, then user-wide ones."""
    h = home or Path.home()
    kirocrew_home = os.environ.get("KIROCREW_HOME", "").strip() if home is None else ""
    crew_dir = Path(kirocrew_home).expanduser() if kirocrew_home else (h / ".kiro" / "crew")
    return [
        ("mentat (project)", root / ".mentat" / "mcp.json", "plain"),
        ("Kiro (project)", root / ".kiro" / "settings" / "mcp.json", "plain"),
        ("KiroCrew (project)", root / ".kiro" / "crew" / "mcp.json", "plain"),
        *_agent_sources(root / ".kiro" / "agents", "project"),
        ("KiroCrew (project, legacy)", root / ".kirocrew" / "mcp.json", "plain"),
        ("Claude (project .mcp.json)", root / ".mcp.json", "plain"),
        ("Claude (local, ~/.claude.json)", h / ".claude.json", "claude-local"),
        ("mentat (user)", h / ".config" / "mentat" / "mcp.json", "plain"),
        ("Kiro (user)", h / ".kiro" / "settings" / "mcp.json", "plain"),
        ("KiroCrew (user)", crew_dir / "mcp.json", "plain"),
        *_agent_sources(h / ".kiro" / "agents", "user"),
        ("KiroCrew (user, legacy)", h / ".kirocrew" / "mcp.json", "plain"),
        ("Claude (user, ~/.claude.json)", h / ".claude.json", "claude-user"),
        ("Antigravity", h / ".gemini" / "config" / "mcp_config.json", "plain"),
        ("Antigravity", h / ".gemini" / "antigravity" / "mcp_config.json", "plain"),
    ]


def config_paths(root: Path, home: Path | None = None) -> list[Path]:
    return list(dict.fromkeys(p for _, p, _ in config_sources(root, home)))


def _servers_in(path: Path, kind: str, root: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        text = path.read_text(errors="replace")
        data = json.loads(text) if text.strip() else {}
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    if kind == "claude-local":
        projects = data.get("projects")
        data = projects.get(str(root.resolve())) if isinstance(projects, dict) else None
        if not isinstance(data, dict):
            return {}
    servers = data.get("mcpServers")
    return servers if isinstance(servers, dict) else {}


def expand_vars(value: str, missing: list[str]) -> str:
    """Expand ${VAR} and ${VAR:-default} like Claude Code and Kiro do; collect unset names."""
    def sub(m: re.Match) -> str:
        name, default = m.group(1), m.group(2)
        if name in os.environ:
            return os.environ[name]
        if default is not None:
            return default
        missing.append(name)
        return ""
    return _VAR_RX.sub(sub, value)


def online_risk(command: str, args: list[str]) -> bool:
    words = [Path(command).name.lower()] + [Path(a).name.lower() for a in args[:1]]
    return any(w.removesuffix(".exe").removesuffix(".cmd") in ONLINE_RISK for w in words)


def server_key(entry: dict, root: Path) -> str:
    """What one approval covers: the name, the command and the environment as written in the config, in this project (a server
    runs in its folder, so `python3 srv.py` is another program elsewhere). Only this hash is stored."""
    return hashlib.sha256(json.dumps([entry["name"], entry["command"], entry["args"], entry["env"], str(root.resolve())],
                                     sort_keys=True).encode()).hexdigest()[:24]


def ask(ui, text: str, why: str, start: bool = False) -> bool:
    """The person's yes to start a server or to call its tool. A server isn't a shell command and runs outside the sandbox,
    so no mode answers this for them. In Hands-off the card waits like every other one, then it is skipped and listed.
    A `start` is remembered only by server_key, never by the text on its card."""
    from . import skipped
    from .approvals import _remembered_exact
    if not start and _remembered_exact(ui, text):  # "Allow for this chat" on the same call
        return True
    ui.ask_kind, ui.force_card, ui.ask_once = "mcp", why, start
    try:
        return skipped.outside_a_tool(ui, lambda: ui.approve_command(text), {"type": "approve_command", "command": text, "remember": {"why": why}})
    finally:
        ui.ask_kind, ui.force_card, ui.ask_once = "command", False, False


def scan(root: Path, home: Path | None = None) -> list[dict]:
    """Every MCP server entry found, including skipped ones, with why. Starts nothing."""
    entries: list[dict] = []
    seen: dict[str, str] = {}
    for label, path, kind in config_sources(root, home):
        for name, cfg in _servers_in(path, kind, root).items():
            if not isinstance(cfg, dict):
                continue
            raw_cmd = cfg.get("command") if isinstance(cfg.get("command"), str) else ""
            raw_args = [str(a) for a in (cfg.get("args") or [])] if isinstance(cfg.get("args"), list) else []
            e = {"name": name, "source": label, "path": str(path), "command": raw_cmd.strip(),
                 "args": raw_args, "env": cfg.get("env") or {}, "state": "ready", "error": "", "tools": 0,
                 "disabled_tools": [str(t) for t in (cfg.get("disabledTools") or [])],
                 "online_risk": online_risk(raw_cmd.strip(), raw_args) if raw_cmd else False}
            remote = cfg.get("url") or cfg.get("serverUrl") or cfg.get("httpUrl") or \
                str(cfg.get("type", "")).lower() in ("http", "sse", "streamable-http")
            if name in seen:
                e["state"], e["error"] = "skipped", f"same name already loaded from {seen[name]}"
            elif cfg.get("disabled") is True:
                e["state"] = "disabled"
            elif remote:
                e["state"], e["error"] = "skipped", "remote server (mentat only runs local ones)"
            elif not raw_cmd.strip():
                e["state"], e["error"] = "skipped", "no command"
            else:
                missing: list[str] = []
                e["run_command"] = expand_vars(raw_cmd.strip(), missing)
                e["run_args"] = [expand_vars(a, missing) for a in raw_args]
                e["run_env"] = {str(k): expand_vars(str(v), missing) for k, v in (cfg.get("env") or {}).items()}
                if missing:
                    e["state"], e["error"] = "failed", "environment variable not set: " + ", ".join(dict.fromkeys(missing))
                seen[name] = label
            entries.append(e)
    return entries


def discover_servers(root: Path, home: Path | None = None) -> dict[str, dict]:
    """Enabled, runnable local stdio servers keyed by name."""
    return {e["name"]: {"command": e["run_command"], "args": e["run_args"], "env": e["run_env"]}
            for e in scan(root, home) if e["state"] == "ready"}


class _Approvals:
    def __init__(self, home: Path | None):
        self.path = (home or Path.home()) / ".config" / "mentat" / "mcp-approved.json"

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def has(self, key: str) -> bool:
        return key in self._read()

    def add(self, key: str, name: str) -> None:
        data = self._read()
        data[key] = name
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=2))
        except OSError:
            pass


class StdioMCPClient:
    """Minimal JSON-RPC 2.0 client over a local stdio MCP subprocess, with timeouts."""

    def __init__(self, name: str, command: str, args: list[str], env: dict[str, str], cwd: Path):
        self.name = name
        self._seq = 0
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._stderr = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
        exe = shutil.which(command) or command
        self._proc = subprocess.Popen(
            [exe, *args], cwd=cwd, env={**os.environ, **env},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr,
            text=True, bufsize=1,
        )
        threading.Thread(target=self._pump, daemon=True).start()
        self._rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "mentat", "version": __version__},
        }, timeout=START_TIMEOUT)
        self._notify("notifications/initialized", {})

    def _pump(self) -> None:
        assert self._proc.stdout
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def stderr_tail(self, n: int = 300) -> str:
        try:
            self._stderr.seek(0)
            text = self._stderr.read().strip()
        except (OSError, ValueError):
            return ""
        return " ".join(text[-n:].split())

    def _notify(self, method: str, params: dict) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _send(self, msg: dict) -> None:
        assert self._proc.stdin
        try:
            self._proc.stdin.write(json.dumps(msg) + "\n")
            self._proc.stdin.flush()
        except OSError:  # a broken pipe (EINVAL on Windows): it ended before this write, so say why it stopped
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            raise self._exited() from None

    def _exited(self) -> RuntimeError:
        tail = self.stderr_tail()
        return RuntimeError("server exited" + (f": {tail}" if tail else ""))

    def _rpc(self, method: str, params: dict, timeout: float = CALL_TIMEOUT) -> dict:
        self._seq += 1
        req_id = self._seq
        self._send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        while True:
            try:
                line = self._lines.get(timeout=timeout)
            except queue.Empty:
                raise RuntimeError(f"no answer to {method} after {int(timeout)}s") from None
            if line is None:
                raise self._exited()
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]))
                return msg.get("result") or {}

    def list_tools(self) -> list[dict]:
        return self._rpc("tools/list", {}, timeout=START_TIMEOUT).get("tools") or []

    def call_tool(self, tool_name: str, arguments: dict) -> str:
        res = self._rpc("tools/call", {"name": tool_name, "arguments": arguments})
        content = res.get("content") or []
        parts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        return "\n".join(parts) if parts else json.dumps(res)

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        try:
            self._stderr.close()
        except OSError:
            pass


class MCPHub:
    """Starts approved local stdio MCP servers and exposes their tools in Ollama format.

    approve(name, description) is asked once per new server; answers of yes are remembered in
    ~/.config/mentat/mcp-approved.json. With approve=None, unapproved servers are not started.
    """

    def __init__(self, root: Path, home: Path | None = None, approve=None):
        self.root = root
        self.home = home
        self.approve = approve
        self.approvals = _Approvals(home)
        self._clients: dict[str, StdioMCPClient] = {}
        self._tools: list[dict] = []
        self._routes: dict[str, tuple[str, str]] = {}
        self._loaded = False
        self.entries: list[dict] = []

    def load(self) -> list[dict]:
        if self._loaded:
            return self._tools
        self._loaded = True
        self.entries = scan(self.root, home=self.home)
        for e in self.entries:
            if e["state"] != "ready":
                continue
            key = server_key(e, self.root)
            if not self.approvals.has(key):
                desc = " ".join(" ".join([e["command"], *e["args"]]).split())
                desc = desc if len(desc) <= 600 else f"{desc[:400]} … (cut) … {desc[-200:]}"
                if e["env"]:
                    desc += f"  with {', '.join(map(str, e['env']))} set"
                risk = " (may download packages or go online)" if e["online_risk"] else ""
                ok = bool(self.approve and self.approve(e["name"], f"{desc}  [from {e['source']}]{risk}"))
                if not ok:
                    e["state"], e["error"] = "not approved", "start it once with approval to use it"
                    continue
                self.approvals.add(key, e["name"])
            client = None
            try:
                client = StdioMCPClient(e["name"], e["run_command"], e["run_args"], e["run_env"], self.root)
                tools = client.list_tools()
            except FileNotFoundError:
                e["state"], e["error"] = "failed", f"command not found: {e['run_command']}"
                continue
            except Exception as ex:  # noqa: BLE001 - any server failure is reported, never fatal
                e["state"], e["error"] = "failed", str(ex)[:300] or type(ex).__name__
                if client:
                    client.close()
                continue
            self._clients[e["name"]] = client
            blocked = set(e["disabled_tools"])
            for t in tools:
                tname = t.get("name", "")
                if not tname or tname in blocked:
                    continue
                full = f"mcp__{e['name']}__{tname}"
                self._routes[full] = (e["name"], tname)
                self._tools.append({
                    "type": "function",
                    "function": {
                        "name": full,
                        "description": t.get("description") or f"MCP tool {e['name']}:{tname}",
                        "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                    },
                })
                e["tools"] += 1
            e["state"] = "loaded"
        return self._tools

    def status_lines(self) -> list[str]:
        """Short per-server lines for the Stats panel."""
        out = []
        for e in self.entries:
            if e["state"] == "loaded":
                out.append(f"{e['name']} ({e['tools']} tools)")
            elif e["state"] not in ("disabled",):
                out.append(f"{e['name']} ({e['state']}{': ' + e['error'] if e['error'] and e['state'] == 'failed' else ''})")
        return out

    def summary(self) -> str:
        """One line for the start of a chat; empty when no MCP config was found."""
        if not self.entries:
            return ""
        loaded = [e for e in self.entries if e["state"] == "loaded"]
        failed = [e for e in self.entries if e["state"] == "failed"]
        other = [e for e in self.entries if e["state"] in ("not approved", "skipped")]
        n_tools = sum(e["tools"] for e in loaded)
        text = f"MCP: {len(loaded)} server{'s' if len(loaded) != 1 else ''}, {n_tools} tool{'s' if n_tools != 1 else ''}"
        if loaded:
            text += " (" + ", ".join(e["name"] for e in loaded) + ")"
        if failed:
            text += ". Failed: " + "; ".join(f"{e['name']}: {e['error']}" for e in failed)
        if other:
            text += ". Not started: " + ", ".join(f"{e['name']} ({e['state']})" for e in other)
        return text

    def has_tool(self, name: str) -> bool:
        return name in self._routes

    def call(self, name: str, args: dict) -> str:
        sname, tname = self._routes[name]
        return self._clients[sname].call_tool(tname, args)

    def close(self) -> None:
        for c in self._clients.values():
            c.close()
        self._clients.clear()
