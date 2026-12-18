"""The conductor's react tool: an emoji on the person's message instead of a reply (short acks, mid-run notes)."""
import io
import json
import threading
from pathlib import Path

from mentat import agent
from mentat.orchestrator import ORCHESTRATOR_SYSTEM, ORCHESTRATOR_TOOLS, Orchestrator, reaction_emoji, take_reaction
from test_worker_chips import EmitUI


def _react(emoji, content=""):
    return {"message": {"role": "assistant", "content": content,
                        "tool_calls": [{"function": {"name": "react", "arguments": {"emoji": emoji}}}]}}


def test_react_is_a_conductor_tool_with_a_short_rule():
    assert "react" in {t["function"]["name"] for t in ORCHESTRATOR_TOOLS}
    assert "react(emoji)" in ORCHESTRATOR_SYSTEM and "Never react instead of answering" in ORCHESTRATOR_SYSTEM


def test_reaction_emoji_normalises_names_and_junk():
    assert reaction_emoji("👀") == "👀"
    assert reaction_emoji(":thumbsup:") == "👍"
    assert reaction_emoji("heart") == "❤️"
    assert reaction_emoji("sure ✅") == "✅"
    assert reaction_emoji("a long sentence") == "👍"
    emoji, rest = take_reaction([{"function": {"name": "react", "arguments": {"emoji": "eyes"}}},
                                 {"function": {"name": "steer_worker", "arguments": {"instruction": "x"}}}])
    assert emoji == "👀" and [c["function"]["name"] for c in rest] == ["steer_worker"]


def test_ack_gets_a_reaction_and_no_reply(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: _react("👍", "Got it!"))
    reply, running = orch.submit("ok thanks")
    assert (reply, running) == ("", False) and orch.reaction == "👍"
    assert orch.messages[-1] == {"role": "user", "content": "ok thanks"}  # nothing for gemma to copy as text


def test_react_never_replaces_work_the_person_asked_for(tmp_path: Path):
    ran = threading.Event()

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], enable_mcp=False)
        w.run = lambda brief, images=None: (ran.set(), "done")[1]  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, worker_factory=factory,
                        chat_fn=lambda m, msgs, t: _react("👍"))
    done = threading.Event()
    reply, running = orch.submit("fix the rail colour", on_done=lambda *a: done.set())
    assert reply is None and running and done.wait(3) and ran.is_set()


def test_mid_run_steer_gets_a_thumbs_up_instead_of_a_reply(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: {"message": {
        "content": "", "tool_calls": [{"function": {"name": "steer_worker", "arguments": {"instruction": "use amber"}}}]}})
    got = []

    class W:
        def add_steer(self, item):
            got.append(item)

    orch.busy, orch.active_worker = True, W()
    reply, running = orch.submit("make it amber instead")
    assert (reply, running) == ("", True) and orch.reaction == "👍" and got[0]["text"] == "use amber"


def test_json_repl_emits_and_saves_the_reaction(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    events = []
    ui = agent.JsonUI()
    ui.emit = events.append  # type: ignore[method-assign]
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, chat_fn=lambda m, msgs, t: _react("❤️"))
    agent.json_repl(a, io.StringIO(json.dumps({"type": "task", "text": "thanks!"}) + "\n"), orchestrator=orch)
    assert {"type": "reaction", "emoji": "❤️"} in events
    done = [e for e in events if e["type"] == "done"]
    assert done and done[-1]["text"] == "" and done[-1].get("reacted")
    user = [m for m in a.messages if m.get("role") == "user"][-1]
    assert user["reaction"] == "❤️"
    assert any(m.get("reaction") == "❤️" for m in a._visible_messages())
    assert not [m for m in a.messages[1:] if m.get("role") == "assistant"]


def test_a_reaction_written_as_text_becomes_a_reaction(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False,
                        chat_fn=lambda m, msgs, t: {"message": {"content": "(reacted 👀)"}})
    assert orch.submit("thanks") == ("", False) and orch.reaction == "👀"
