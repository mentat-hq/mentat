"""MENTAT_CLOSE_THINKING: the engine ends a worker's long thought, and the thought stays in view (a test, off by default)."""
import fake_llama
import pytest

from mentat import agent, llamacpp, llm, toolfmt
from mentat.orchestrator import Orchestrator

QWEN = "qwen3.8:27b-q3"


@pytest.fixture
def server(monkeypatch):
    monkeypatch.delenv("MENTAT_WORKER_THINK", raising=False)
    monkeypatch.delenv("MENTAT_WORKER_OPTIONS", raising=False)
    monkeypatch.setattr(agent, "_gpu_util", lambda: None)
    sent = []

    class Handler(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            sent.append(self.body())
            self.start()
            self.chunk({"message": {"content": f"<think>\nThe fix goes in a.py. {toolfmt.CLOSE_NOTE}\n</think>\n\n"}})
            self.chunk({"message": {"tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "a.py"}}}]}, "done": True})

    srv = fake_llama.serve(monkeypatch, Handler)
    yield sent
    srv.shutdown()


def worker(tmp_path):
    said = []
    ui = agent.TerminalUI()
    ui.info = said.append
    a = Orchestrator(tmp_path, QWEN, ui=ui, enable_mcp=False)._spawn_worker()
    a.ui = ui
    a.messages.append({"role": "user", "content": "hi"})
    return a, said


def test_off_by_default(server, tmp_path):
    worker(tmp_path)[0]._chat_once()
    assert "thinking_budget_tokens" not in server[0] and toolfmt.think_cap() == toolfmt.THINK_CAP


def test_a_worker_leaves_room_for_the_action_and_keeps_its_thought(server, tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CLOSE_THINKING", "1")
    a, said = worker(tmp_path)
    reply = a._chat_once()
    assert server[0]["max_tokens"] - server[0]["thinking_budget_tokens"] == llamacpp.CLOSE_ROOM
    assert server[0]["reasoning_budget_message"] == toolfmt.CLOSE_NOTE
    assert "goes in a.py" in reply["thinking"] and reply["tool_calls"]
    assert any(s.startswith("(ended a thought of") and "a tool call" in s for s in said)
    assert toolfmt.think_cap({"close_thinking": "x"}) == toolfmt.CLOSED_CAP > toolfmt.think_cap({}) == toolfmt.THINK_CAP
    a.condensing = True  # a summary of old messages has no action to leave room for
    a._chat_once()
    assert "thinking_budget_tokens" not in server[1]


def test_a_direct_chat_and_a_short_reply_are_left_alone(server, tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CLOSE_THINKING", "1")
    a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
    a.messages.append({"role": "user", "content": "hi"})
    a._chat_once()
    assert "thinking_budget_tokens" not in server[0]
    least = llamacpp.CLOSE_ROOM + llamacpp.CLOSE_MIN
    for tokens, want in ((least, llamacpp.CLOSE_MIN), (least - 1, None)):
        body = llm.body(QWEN, [], 32768, options=llm.chat_options(32768, num_predict=tokens), close_thinking="enough")
        assert llamacpp.request(body).get("thinking_budget_tokens") == want
