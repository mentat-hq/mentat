"""Every Ollama chat request is built by llm.body: same options, never-drop flags, local only (issue 349)."""
import io
import json

import pytest

from mentat import agent, llm, ollama, orchestrator, reviewer


def _capture(monkeypatch, reply=None):
    sent = []

    def fake_urlopen(req, timeout=0):
        sent.append((req.full_url, json.loads(req.data), timeout))
        return io.BytesIO(json.dumps(reply or {"message": {"content": "ok"}}).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_body_has_options_and_no_silent_loss():
    b = llm.body("m", [{"role": "user", "content": "x"}], 8192, tools=[{"type": "function"}], stream=True)
    assert b["model"] == "m" and b["stream"] is True and b["tools"] == [{"type": "function"}]
    assert b["options"] == ollama.chat_options(8192)
    assert b["truncate"] is False and b["shift"] is False
    assert "tools" not in llm.body("m", [], 8192)


def test_local_only_is_the_same_function_everywhere():
    assert agent.local_only is llm.local_only
    with pytest.raises(PermissionError):
        llm.chat(llm.body("m", [], 1), 1, "http://example.com:11434")


def test_specialist_and_reviewer_send_through_llm(monkeypatch):
    sent = _capture(monkeypatch, {"message": {"content": '{"verdict": "pass", "problems": []}'}})
    reviewer.ask("http://127.0.0.1:11434", "m", "r", "", "d")
    url, payload, _ = sent[0]
    assert url.endswith("/api/chat") and payload["format"] == "json" and payload["think"] is False
    assert payload["keep_alive"] == reviewer.REVIEW_KEEP_ALIVE and payload["truncate"] is False


def test_orchestrator_sends_through_llm(monkeypatch):
    sent = []

    def fake(payload, timeout, base=None, silent=False, idle=None):
        sent.append(payload)
        return {"message": {"content": "ok"}}

    monkeypatch.setattr(llm, "chat_streamed", fake)  # streamed so a silent model is caught (#429)
    orchestrator._default_chat("m", [{"role": "user", "content": "hi"}], None, num_ctx=8192)
    assert sent[0]["shift"] is False and sent[0]["truncate"] is False


def test_conductor_calls_keep_the_model_loaded(monkeypatch):
    # #366: without keep_alive Ollama unloads an idle conductor after 5 min of worker run, and reloads it at the
    # next handoff.
    from mentat import llm, ollama, orchestrator, silence
    sent = {}
    monkeypatch.setattr(ollama, "check_gate", lambda: None)
    monkeypatch.setattr(silence, "once_more", lambda f: (sent.update(captured=True), {"message": {"content": "ok"}})[1])
    real = llm.body
    monkeypatch.setattr(llm, "body", lambda *a, **k: sent.update(real(*a, **k)) or sent)
    orchestrator._default_chat("nemotron-3-nano:4b", [{"role": "user", "content": "hi"}])
    assert sent["keep_alive"] == ollama.KEEP_ALIVE and sent["options"]["temperature"] == 0.6
    assert "keep_alive" not in real("m", [], 8192)  # workers keep Ollama's default


def test_nemotron_conductor_gets_the_model_card_sampling(monkeypatch):
    from mentat import orchestrator
    monkeypatch.delenv("MENTAT_TEMPERATURE", raising=False)
    assert orchestrator.conductor_sampling("nemotron-3-nano:4b") == {"temperature": 0.6, "top_p": 0.95}
    assert orchestrator.conductor_sampling("gemma4:12b") == {}
    monkeypatch.setenv("MENTAT_TEMPERATURE", "0")
    assert orchestrator.conductor_sampling("nemotron-3-nano:4b") == {}
