"""MCP config discovery (mentat, Kiro, Claude Code, Antigravity), approvals and visibility."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

from mentat import agent, approvals, mcp, skipped

SERVER = """\
import json, os, sys
tag = sys.argv[1] if len(sys.argv) > 1 else "echo"
tools = [{"name": n, "description": n, "inputSchema": {"type": "object", "properties": {}}} for n in ("ping", "whoami", "hidden")]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        res = {"protocolVersion": "2024-11-05", "capabilities": {}}
    elif m["method"] == "tools/list":
        res = {"tools": tools}
    else:
        n = m["params"]["name"]
        res = {"content": [{"type": "text", "text": tag + ":" + n + ":" + os.environ.get("TOK", "")}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": res}), flush=True)
"""


@pytest.fixture()
def env(tmp_path: Path):
    root, home = tmp_path / "proj", tmp_path / "home"
    root.mkdir()
    home.mkdir()
    srv = tmp_path / "srv.py"
    srv.write_text(SERVER)
    return root, home, srv


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def _local(srv: Path, tag: str, **extra) -> dict:
    return {"command": sys.executable, "args": [str(srv), tag], **extra}


def test_reads_every_supported_config_location(env):
    root, home, srv = env
    _write(root / ".mcp.json", {"mcpServers": {"claude_proj": _local(srv, "a")}})
    _write(home / ".claude.json", {
        "mcpServers": {"claude_user": _local(srv, "b"), "claude_http": {"type": "http", "url": "https://x.example/mcp"}},
        "projects": {str(root.resolve()): {"mcpServers": {"claude_local": _local(srv, "c")}},
                     "/some/other/project": {"mcpServers": {"elsewhere": _local(srv, "z")}}},
    })
    _write(home / ".gemini" / "config" / "mcp_config.json", {"mcpServers": {"agy": _local(srv, "d"),
                                                                            "agy_remote": {"serverUrl": "https://x.example"}}})
    _write(home / ".gemini" / "antigravity" / "mcp_config.json", {"mcpServers": {"agy2": _local(srv, "e")}})
    _write(root / ".kiro" / "settings" / "mcp.json", {"mcpServers": {"kiro_ws": _local(srv, "f")}})
    _write(home / ".kiro" / "settings" / "mcp.json", {"mcpServers": {"kiro_user": _local(srv, "g")}})
    _write(home / ".config" / "mentat" / "mcp.json", {"mcpServers": {"mentat_user": _local(srv, "h")}})
    found = mcp.discover_servers(root, home=home)
    assert set(found) == {"claude_proj", "claude_user", "claude_local", "agy", "agy2", "kiro_ws", "kiro_user", "mentat_user"}
    states = {e["name"]: e["state"] for e in mcp.scan(root, home=home)}
    assert states["claude_http"] == "skipped" and states["agy_remote"] == "skipped"
    assert "elsewhere" not in states


def test_empty_config_file_is_ignored(env):
    root, home, _ = env
    p = home / ".gemini" / "config" / "mcp_config.json"
    p.parent.mkdir(parents=True)
    p.write_text("")
    assert mcp.scan(root, home=home) == []


def test_name_clash_keeps_project_server_and_reports_the_other(env):
    root, home, srv = env
    _write(root / ".kiro" / "settings" / "mcp.json", {"mcpServers": {"tools": _local(srv, "proj")}})
    _write(home / ".claude.json", {"mcpServers": {"tools": _local(srv, "user")}})
    entries = mcp.scan(root, home=home)
    assert [e["state"] for e in entries] == ["ready", "skipped"]
    assert "Kiro (project)" in entries[1]["error"]


def test_env_placeholders_expand_and_missing_ones_fail_clearly(env, monkeypatch):
    root, home, srv = env
    monkeypatch.setenv("MENTAT_T_DIR", str(srv.parent))
    monkeypatch.delenv("MENTAT_T_MISSING", raising=False)
    _write(root / ".mcp.json", {"mcpServers": {
        "ok": {"command": sys.executable, "args": ["${MENTAT_T_DIR}/srv.py", "${MENTAT_T_TAG:-dflt}"],
               "env": {"TOK": "${MENTAT_T_DIR}"}},
        "bad": {"command": sys.executable, "args": ["${MENTAT_T_MISSING}"]},
    }})
    hub = mcp.MCPHub(root, home=home, approve=lambda *_: True)
    try:
        hub.load()
        assert hub.call("mcp__ok__whoami", {}) == f"dflt:whoami:{srv.parent}"
        bad = next(e for e in hub.entries if e["name"] == "bad")
        assert bad["state"] == "failed" and "MENTAT_T_MISSING" in bad["error"]
    finally:
        hub.close()


def test_disabled_tools_are_hidden(env):
    root, home, srv = env
    _write(root / ".kiro" / "settings" / "mcp.json", {"mcpServers": {"k": _local(srv, "k", disabledTools=["hidden"])}})
    hub = mcp.MCPHub(root, home=home, approve=lambda *_: True)
    try:
        names = [t["function"]["name"] for t in hub.load()]
        assert names == ["mcp__k__ping", "mcp__k__whoami"]
    finally:
        hub.close()


def test_new_server_needs_one_time_approval_that_is_remembered(env):
    root, home, srv = env
    _write(root / ".mcp.json", {"mcpServers": {"s": _local(srv, "s")}})
    asked: list[str] = []
    hub = mcp.MCPHub(root, home=home, approve=lambda n, d: asked.append(n) or False)
    assert hub.load() == [] and hub.entries[0]["state"] == "not approved"
    hub2 = mcp.MCPHub(root, home=home, approve=lambda n, d: asked.append(n) or True)
    try:
        assert len(hub2.load()) == 3
    finally:
        hub2.close()
    hub3 = mcp.MCPHub(root, home=home, approve=lambda n, d: asked.append(n) or False)
    try:
        assert len(hub3.load()) == 3  # remembered, not asked again
    finally:
        hub3.close()
    assert asked == ["s", "s"]
    stored = (home / ".config" / "mentat" / "mcp-approved.json").read_text()
    assert str(srv) not in stored  # only a hash and the name are stored


def test_changed_command_asks_again(env):
    root, home, srv = env
    _write(root / ".mcp.json", {"mcpServers": {"s": _local(srv, "one")}})
    h = mcp.MCPHub(root, home=home, approve=lambda *_: True)
    h.load()
    h.close()
    _write(root / ".mcp.json", {"mcpServers": {"s": _local(srv, "two")}})
    h2 = mcp.MCPHub(root, home=home, approve=lambda *_: False)
    assert h2.load() == []


def test_startup_failures_are_reported_not_swallowed(env):
    root, home, srv = env
    crash = srv.parent / "crash.py"
    crash.write_text("import sys; sys.stderr.write('boom: missing token'); sys.exit(3)\n")
    _write(root / ".mcp.json", {"mcpServers": {
        "crash": {"command": sys.executable, "args": [str(crash)]},
        "nocmd": {"command": "definitely-not-a-real-mcp-binary"},
    }})
    hub = mcp.MCPHub(root, home=home, approve=lambda *_: True)
    hub.load()
    errs = {e["name"]: e["error"] for e in hub.entries}
    assert "boom: missing token" in errs["crash"]
    assert "command not found" in errs["nocmd"]
    assert "Failed: crash" in hub.summary()


@pytest.mark.parametrize("answers_first", [False, True])
def test_a_server_that_died_before_mentat_wrote_reports_its_own_message(env, monkeypatch, answers_first):
    """The write then fails with a broken pipe: the person must see why the server stopped, not that."""
    root, home, srv = env
    crash = srv.parent / "crash.py"
    crash.write_text("import sys\n" + ("sys.stdin.readline(); print('{\"id\": 1, \"result\": {}}', flush=True)\n"
                                       if answers_first else "") + "sys.exit('boom: missing token')\n")
    notify = mcp.StdioMCPClient._notify
    if answers_first:
        monkeypatch.setattr(mcp.StdioMCPClient, "_notify", lambda self, *a: (self._proc.wait(10), notify(self, *a)))
    else:  # __init__ starts the reader thread right before its first write
        class Late(mcp.threading.Thread):
            def start(self):
                super().start()
                self.join(10)
        monkeypatch.setattr(mcp.threading, "Thread", Late)
    with pytest.raises(RuntimeError, match="^server exited: boom: missing token$"):
        mcp.StdioMCPClient("crash", sys.executable, [str(crash)], {}, root)


def test_online_risk_flags_package_runners():
    assert mcp.online_risk("npx", ["-y", "@modelcontextprotocol/server-github"])
    assert mcp.online_risk("/usr/bin/docker", ["run", "x"])
    assert mcp.online_risk("uvx", ["mcp-server-fetch"])
    assert not mcp.online_risk("python3", ["/home/me/srv.py"])


class _ApproveUI:
    def __init__(self):
        self.infos: list[str] = []
        self.asked: list[str] = []

    def approve_command(self, command: str) -> bool:
        self.asked.append(command)
        return True

    def info(self, text: str) -> None:
        self.infos.append(text)


def test_agent_announces_mcp_once_and_stats_list_servers(env, monkeypatch):
    root, home, srv = env
    monkeypatch.setenv("HOME", str(home))
    _write(root / ".mcp.json", {"mcpServers": {"s": _local(srv, "s")}})
    a = agent.Agent(root, "m", agent.TerminalUI(color=False))
    ui = _ApproveUI()
    a.ui = ui  # type: ignore[assignment]
    a.mcp.home = home
    a.mcp.approvals = mcp._Approvals(home)
    try:
        a.tools()
        a.tools()
        assert len(ui.asked) == 1 and "start MCP server 's'" in ui.asked[0]
        assert ui.infos == ["MCP: 1 server, 3 tools (s)"]
        assert a.get_stats()["mcp_servers"] == ["s (3 tools)"]
    finally:
        a.mcp.close()


def test_kirocrew_new_paths_and_legacy_precedence(env):
    root, home, srv = env
    _write(root / ".kiro" / "crew" / "mcp.json", {
        "mcpServers": {"proj_new": _local(srv, "pn"), "shared_proj": _local(srv, "sp_new")}
    })
    _write(root / ".kirocrew" / "mcp.json", {
        "mcpServers": {"proj_legacy": _local(srv, "pl"), "shared_proj": _local(srv, "sp_old")}
    })
    _write(home / ".kiro" / "crew" / "mcp.json", {
        "mcpServers": {"user_new": _local(srv, "un"), "shared_user": _local(srv, "su_new")}
    })
    _write(home / ".kirocrew" / "mcp.json", {
        "mcpServers": {"user_legacy": _local(srv, "ul"), "shared_user": _local(srv, "su_old")}
    })

    found = mcp.discover_servers(root, home=home)
    assert set(found) == {"proj_new", "shared_proj", "proj_legacy", "user_new", "shared_user", "user_legacy"}
    assert found["shared_proj"]["args"][1] == "sp_new"
    assert found["shared_user"]["args"][1] == "su_new"

    entries = mcp.scan(root, home=home)
    skipped = [e for e in entries if e["state"] == "skipped"]
    assert len(skipped) == 2
    assert any(e["name"] == "shared_proj" and "KiroCrew (project)" in e["error"] for e in skipped)
    assert any(e["name"] == "shared_user" and "KiroCrew (user)" in e["error"] for e in skipped)


def test_kirocrew_home_env_var(env, monkeypatch):
    root, home, srv = env
    custom_crew = srv.parent / "custom_crew"
    _write(custom_crew / "mcp.json", {"mcpServers": {"env_srv": _local(srv, "env")}})
    _write(home / ".kiro" / "crew" / "mcp.json", {"mcpServers": {"default_srv": _local(srv, "dflt")}})

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("KIROCREW_HOME", str(custom_crew))

    # Explicit home= ignores host KIROCREW_HOME so tests stay isolated.
    assert set(mcp.discover_servers(root, home=home)) == {"default_srv"}

    # home=None honors KIROCREW_HOME.
    assert set(mcp.discover_servers(root)) == {"env_srv"}

    # Blank KIROCREW_HOME falls back to ~/.kiro/crew.
    monkeypatch.setenv("KIROCREW_HOME", "   ")
    assert set(mcp.discover_servers(root)) == {"default_srv"}


def test_kiro_agents_discovery(env):
    root, home, srv = env
    _write(root / ".kiro" / "agents" / "alpha.json", {"mcpServers": {"proj_agent": _local(srv, "pa")}})
    _write(home / ".kiro" / "agents" / "beta.json", {"mcpServers": {"user_agent": _local(srv, "ua")}})
    # Ignored non-.json files, directories named *.json, and malformed JSON.
    _write(home / ".kiro" / "agents" / "agent_config.json.example", {"mcpServers": {"ignored_ex": _local(srv, "ex")}})
    (home / ".kiro" / "agents" / "dir.json").mkdir(parents=True)
    (home / ".kiro" / "agents" / "broken.json").write_text("{not valid json")

    found = mcp.discover_servers(root, home=home)
    assert set(found) == {"proj_agent", "user_agent"}
    sources = {e["name"]: e["source"] for e in mcp.scan(root, home=home)}
    assert sources["proj_agent"] == "Kiro (project agent, alpha)"
    assert sources["user_agent"] == "Kiro (user agent, beta)"


def test_an_approval_covers_one_project_and_its_environment(env, tmp_path: Path):
    root, home, srv = env
    other = tmp_path / "cloned"

    def started(folder: Path, yes: bool, **extra) -> bool:
        _write(folder / ".mcp.json", {"mcpServers": {"s": _local(srv, "s", **extra)}})
        hub = mcp.MCPHub(folder, home=home, approve=lambda *_: yes)
        try:
            return bool(hub.load())
        finally:
            hub.close()
    assert started(root, True) and started(root, False)  # asked once
    assert not started(other, False)
    assert not started(root, False, env={"PYTHONPATH": "lib"})


def test_a_users_server_is_approved_per_project(env, tmp_path: Path):
    root, home, srv = env
    _write(home / ".config" / "mentat" / "mcp.json", {"mcpServers": {"s": _local(srv, "s")}})
    for folder, yes, starts in [(root, True, True), (root, False, True), (tmp_path / "cloned", False, False)]:
        hub = mcp.MCPHub(folder, home=home, approve=lambda *_, yes=yes: yes)
        assert bool(hub.load()) == starts
        hub.close()


@pytest.mark.parametrize("mode", ["hands-off", "aggressive"])
@pytest.mark.parametrize("sandbox", [True, False])
def test_no_mode_says_yes_to_a_server(env, monkeypatch, mode, sandbox):
    root, home, _ = env
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    monkeypatch.setattr(skipped, "WAIT_S", 0.3)
    (root / "srv.py").write_text(SERVER + "\n")
    _write(root / ".mcp.json", {"mcpServers": {"s": {"command": "python3", "args": ["srv.py"]}}})
    out = io.StringIO()
    ui = agent.JsonUI(allow=agent.default_allow(), out=out)
    a = agent.Agent(root, "m", ui)
    a.mcp.home, a.mcp.approvals = home, mcp._Approvals(home)
    said: list[dict] = [{}]
    monkeypatch.setattr(ui, "_wait", lambda *_, **__: said[0])
    if mode == "hands-off":
        ui.hands_off = [root.resolve()]
    else:
        ui.auto_edit, ui.auto_preset = True, agent.auto_preset("aggressive")
    try:
        assert not a.mcp.load()
        card = next(json.loads(x) for x in out.getvalue().splitlines() if '"approve_command"' in x)
        assert "start MCP server 's'" in card["command"] and set(card["remember"]) == {"why"}
        for _ in range(3 if mode == "hands-off" else 0):  # each worker has its own hub: no second card, and no stop
            a.mcp._loaded = False
            assert not a.mcp.load()
        assert out.getvalue().count('"approve_command"') == 1 and not skipped.stuck(ui, a)
        if mode == "hands-off":
            assert "start MCP server 's'" in skipped.report(ui, "Done.")
        a.mcp._loaded = False
        skipped.here(ui)  # they wrote again
        said[0] = {"approved": True}
        assert len(a.mcp.load()) == 3
        said[0] = {}
        assert skipped.call(ui, a.call, "mcp__s__ping", {}).startswith("NOT RUN")
        said[0] = {"approved": True}
        skipped.here(ui)
        assert skipped.call(ui, a.call, "mcp__s__ping", {}).startswith("echo:ping")
        assert not ui.force_card and ui.ask_kind == "command"
    finally:
        a.mcp.close()


def test_a_server_start_in_the_terminal_does_not_wait_for_good(env, monkeypatch):
    ui = agent.TerminalUI(color=False)
    ui.hands_off = [env[0]]
    monkeypatch.setattr(skipped, "WAIT_S", 0.1)
    monkeypatch.setattr(ui, "_yes", lambda *_: skipped.typed(ui))
    monkeypatch.setattr(skipped.select, "select", lambda *_: ([], [], []))
    assert not mcp.ask(ui, "start MCP server 's'", "why")
    assert [s["text"] for s in skipped.of(ui).steps] == ["start MCP server 's'"]
    skipped.here(ui)
    ui.chat_rules = [{"kind": "exact", "rule": "start MCP server 's'"}]
    assert not mcp.ask(ui, "start MCP server 's'", "why", start=True)  # its text alone is no approval
