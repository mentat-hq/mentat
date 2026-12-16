"""Local-only stdio MCP (Model Context Protocol) client for mentat agent.

Discovers local stdio MCP servers from Mentat, Kiro, and KiroCrew configs.
Strictly ignores remote HTTP/SSE (`url`) servers to preserve the zero-outbound invariant.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def config_paths(root: Path, home: Path | None = None) -> list[Path]:
    h = home or Path.home()
    return [
        root / ".mentat" / "mcp.json",
        h / ".config" / "mentat" / "mcp.json",
        root / ".kiro" / "settings" / "mcp.json",
        h / ".kiro" / "settings" / "mcp.json",
        root / ".kirocrew" / "mcp.json",
        h / ".kirocrew" / "mcp.json",
    ]


def discover_servers(root: Path, home: Path | None = None) -> dict[str, dict]:
    """Return enabled local stdio MCP server definitions keyed by server name."""
    found: dict[str, dict] = {}
    for path in config_paths(root, home=home):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(errors="replace"))
        except (OSError, json.JSONDecodeError):
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            continue
        for name, cfg in servers.items():
            if name in found or not isinstance(cfg, dict):
                continue
            if cfg.get("disabled") is True:
                continue
            if cfg.get("url") or cfg.get("serverUrl"):
                continue  # Refuse remote HTTP/SSE MCP servers
            cmd = cfg.get("command")
            if isinstance(cmd, str) and cmd.strip():
                found[name] = {
                    "command": cmd.strip(),
                    "args": [str(a) for a in (cfg.get("args") or [])],
                    "env": {str(k): str(v) for k, v in (cfg.get("env") or {}).items()},
                }
    return found


class StdioMCPClient:
    """Minimal JSON-RPC 2.0 client over a local stdio MCP subprocess."""

    def __init__(self, name: str, command: str, args: list[str], env: dict[str, str], cwd: Path):
        self.name = name
        self._seq = 0
        merged_env = {**os.environ, **env}
        self._proc = subprocess.Popen(
            [command, *args],
            cwd=cwd,
            env=merged_env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self._rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "mentat", "version": "0.1.0"},
        })
        self._notify("notifications/initialized", {})

    def _notify(self, method: str, params: dict) -> None:
        assert self._proc.stdin
        self._proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n")
        self._proc.stdin.flush()

    def _rpc(self, method: str, params: dict) -> dict:
        assert self._proc.stdin and self._proc.stdout
        self._seq += 1
        req_id = self._seq
        self._proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}) + "\n")
        self._proc.stdin.flush()
        for line in self._proc.stdout:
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
        raise RuntimeError(f"MCP server {self.name} closed unexpectedly")

    def list_tools(self) -> list[dict]:
        res = self._rpc("tools/list", {})
        return res.get("tools") or []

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


class MCPHub:
    """Manages discovered local stdio MCP servers and exposes their tools in Ollama format."""

    def __init__(self, root: Path, home: Path | None = None):
        self.root = root
        self.home = home
        self._clients: dict[str, StdioMCPClient] = {}
        self._tools: list[dict] = []
        self._routes: dict[str, tuple[str, str]] = {}
        self._loaded = False

    def load(self) -> list[dict]:
        if self._loaded:
            return self._tools
        self._loaded = True
        for sname, cfg in discover_servers(self.root, home=self.home).items():
            try:
                client = StdioMCPClient(sname, cfg["command"], cfg["args"], cfg["env"], self.root)
                tools = client.list_tools()
                self._clients[sname] = client
                for t in tools:
                    tname = t.get("name", "")
                    if not tname:
                        continue
                    full = f"mcp__{sname}__{tname}"
                    self._routes[full] = (sname, tname)
                    self._tools.append({
                        "type": "function",
                        "function": {
                            "name": full,
                            "description": t.get("description") or f"MCP tool {sname}:{tname}",
                            "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                        },
                    })
            except Exception:
                continue
        return self._tools

    def has_tool(self, name: str) -> bool:
        return name in self._routes

    def call(self, name: str, args: dict) -> str:
        sname, tname = self._routes[name]
        return self._clients[sname].call_tool(tname, args)

    def close(self) -> None:
        for c in self._clients.values():
            c.close()
        self._clients.clear()
