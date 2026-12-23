"""Every Ollama chat request is built by llm.body: same options, never-drop flags, local only (issue 349)."""
import pytest

import fake_llama
from mentat import agent, llm, orchestrator, reviewer


def test_body_has_the_shared_options():
    b = llm.body("m", [{"role": "user", "content": "x"}], 8192, tools=[{"type": "function"}], stream=True)
    assert b["model"] == "m" and b["stream"] is True and b["tools"] == [{"type": "function"}]
    assert b["options"] == llm.chat_options(8192)
    assert "tools" not in llm.body("m", [], 8192)


def test_local_only_is_the_same_function_everywhere():
    assert agent.local_only is llm.local_only
    with pytest.raises(PermissionError):
        llm.local_only("http://example.com:11434")


def test_reviewer_reaches_the_server(monkeypatch):
    sent = []

    class Server(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            sent.append((self.path, self.body()))
            self.start()
            self.chunk({"message": {"content": '{"verdict": "pass", "problems": []}'}, "done": True})

    srv = fake_llama.serve(monkeypatch, Server)
    out = reviewer.ask("m", "r", "", "d")
    srv.shutdown()
    (path, body), = sent
    assert reviewer.parse(out) == (True, []) and path == "/v1/chat/completions"
    assert body["response_format"] == {"type": "json_object"} and body["chat_template_kwargs"] == {"enable_thinking": False}


def test_orchestrator_sends_through_llm(monkeypatch):
    sent = []

    def fake(payload, timeout, silent=False, idle=None):
        sent.append(payload)
        return {"message": {"content": "ok"}}

    monkeypatch.setattr(llm, "chat_streamed", fake)  # streamed so a silent model is caught (#429)
    orchestrator._default_chat("nemotron-3-nano:4b", [{"role": "user", "content": "hi"}], None, num_ctx=8192)
    assert sent[0]["options"]["num_ctx"] == 8192 and sent[0]["options"]["temperature"] == 0.6 and sent[0]["messages"][0]["content"] == "hi"


def test_nemotron_conductor_gets_the_model_card_sampling(monkeypatch):
    from mentat import orchestrator
    monkeypatch.delenv("MENTAT_TEMPERATURE", raising=False)
    assert orchestrator.conductor_sampling("nemotron-3-nano:4b") == {"temperature": 0.6, "top_p": 0.95}
    assert orchestrator.conductor_sampling("gemma4:12b") == {}
    monkeypatch.setenv("MENTAT_TEMPERATURE", "0")
    assert orchestrator.conductor_sampling("nemotron-3-nano:4b") == {}
