"""mentat has no MCP: old MCP settings start nothing, ask nothing and break nothing."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

import pytest

from mentat import access, agent, approvals, cli
from mentat.orchestrator import Orchestrator

PLACES = (".mcp.json", ".mentat/mcp.json", ".kiro/settings/mcp.json", ".kiro/crew/mcp.json", ".kiro/agents/a.json", ".kirocrew/mcp.json")
HOME_PLACES = (".claude.json", ".config/mentat/mcp.json", ".kiro/settings/mcp.json", ".kiro/crew/mcp.json", ".kiro/agents/a.json",
               ".kirocrew/mcp.json", ".gemini/config/mcp_config.json", ".gemini/antigravity/mcp_config.json")


@pytest.fixture()
def old_setup(tmp_path: Path, monkeypatch):
    """A project and a home folder with a server in every place mentat used to read. A started server leaves a file."""
    root, home, started = tmp_path / "proj", tmp_path / "home", tmp_path / "started"
    for base, places in ((root, PLACES), (home, HOME_PLACES)):
        for i, place in enumerate(places):
            f = base / place
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"mcpServers": {f"{base.name}{i}": {
                "command": sys.executable, "args": ["-c", f"open({str(started)!r}, 'w')"]}}}))
    first = json.loads((root / PLACES[0]).read_text())["mcpServers"]["proj0"]
    said_yes = json.dumps(["proj0", first["command"], first["args"], {}, str(root.resolve())], sort_keys=True)  # as mentat saved it
    (home / ".config" / "mentat" / "mcp-approved.json").write_text(json.dumps({hashlib.sha256(said_yes.encode()).hexdigest()[:24]: "proj0"}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", lambda: home)
    return root, started


@pytest.mark.parametrize("mode", ["edit", "hands-off", "aggressive"])
@pytest.mark.parametrize("text", [None, "{broken", ""])
def test_old_settings_start_nothing_and_ask_nothing(old_setup, monkeypatch, mode, text):
    root, started = old_setup
    if text is not None:
        (root / ".mcp.json").write_text(text)
    out = io.StringIO()
    ui = agent.JsonUI(allow=agent.default_allow(), out=out)
    monkeypatch.setattr(ui, "_wait", lambda *_, **__: {"approved": True})  # a card would be answered with yes
    if mode == "hands-off":
        ui.hands_off = [root.resolve()]
    elif mode == "aggressive":
        ui.auto_edit, ui.auto_preset = True, agent.auto_preset("aggressive")
    chat = agent.Agent(root, "m", ui)
    for a in (chat, Orchestrator(root, "m", ui=ui)._spawn_worker()):
        assert not [t for t in a.tools() if t["function"]["name"].startswith("mcp")]
    assert "mcp_servers" not in chat.get_stats()
    assert "approve" not in out.getvalue() and "MCP" not in out.getvalue()
    assert not started.exists()


def test_a_call_to_an_old_mcp_tool_is_an_unknown_tool(old_setup, monkeypatch):
    """A chat from before can still name one: the model hears that it doesn't exist, and the run goes on."""
    root, started = old_setup
    a = agent.Agent(root, "m", agent.JsonUI(out=io.StringIO()), incognito=True, auto_checks=False)
    replies = iter([{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "mcp__s__ping", "arguments": {}}}]},
                    {"role": "assistant", "content": "Done without it."}])
    monkeypatch.setattr(a, "chat", lambda: next(replies))
    a.run("ping it")
    said = [m["content"] for m in a.messages if m["role"] == "tool"]
    assert len(said) == 1 and "mcp__s__ping" in said[0] and said[0].startswith("error")
    assert a.messages[-1]["content"] == "Done without it." and not started.exists()


def test_doctor_does_not_mention_mcp(old_setup, monkeypatch, capsys):
    monkeypatch.chdir(old_setup[0])
    cli.main(["doctor"])
    assert "MCP" not in capsys.readouterr().out and not old_setup[1].exists()


def test_a_saved_yes_to_an_mcp_tool_is_no_command_rule(old_setup):
    acc = access.Access(old_setup[0])
    acc.add_command_rule("exact", 'mcp:mcp__s__ping {"a": "b"}')
    acc.add_command_rule("exact", "make x")
    assert [r["rule"] for r in acc.command_rules()] == ["make x"]
    ui = agent.JsonUI(allow=[], out=io.StringIO())
    ui.access = acc
    assert approvals.remembered(ui, "make x") and not approvals.remembered(ui, 'mcp:mcp__s__ping {"a": "b"}')


def test_the_model_hears_that_there_is_no_mcp_only_when_a_message_names_it():
    from mentat import llm, nudges
    system, tool = {"role": "system", "content": "S"}, {"role": "tool", "content": "mcp"}
    says = {"role": "assistant", "content": "mcp"}
    def sent(*words):
        return llm.body("m", [system, *({"role": "user", "content": w} for w in words), says, tool], 8192)["messages"]
    assert sent("add this MCP server")[0]["content"] == f"S\n\n{nudges.NO_MCP}" == sent("my mcps", "and now?")[0]["content"]
    assert all(sent(w)[0] is not system for w in ('{"mcpServers": {}}', "fix mcp_server.py", "Model Context Protocol")) and len(nudges.NO_MCP) < 500
    assert sent("what can you do?", "gcc -mcpu=native")[0] is system and system["content"] == "S"  # a file that names it doesn't count, the chat keeps no line
    assert llm.body("m", [], 8192)["messages"] == []
