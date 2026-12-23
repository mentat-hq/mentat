"""#429: a warm model call that goes silent with an idle GPU is aborted and asked once more, not waited on."""
import threading
import time

import pytest

from mentat import agent, llm, orchestrator, silence
import fake_llama
from test_agent import FakeUI


class _Fake(fake_llama.Handler):
    pause = 0.0       # silence before the reply, in seconds
    closed = threading.Event()

    def do_POST(self):  # noqa: N802
        self.body()
        self.start()
        try:
            self.chunk({"message": {"thinking": "hm"}})
            deadline = time.monotonic() + _Fake.pause
            while time.monotonic() < deadline:
                time.sleep(0.05)
            self.chunk({"message": {"content": "ok", "tool_calls": [{"function": {"name": "react", "arguments": {}}}]}})
            self.chunk({"done": True, "prompt_eval_count": 7, "eval_count": 2})
        except (BrokenPipeError, ConnectionResetError):
            _Fake.closed.set()


@pytest.fixture
def base(monkeypatch):
    monkeypatch.setenv("MENTAT_SILENT_SECONDS", "0.5")
    monkeypatch.delenv("MENTAT_SLOW", raising=False)
    monkeypatch.delenv("MENTAT_NUM_GPU", raising=False)
    _Fake.loaded, _Fake.pause = True, 0.0
    _Fake.closed.clear()
    srv = fake_llama.serve(monkeypatch, _Fake)
    yield
    srv.shutdown()


def _body():
    return llm.body("m", [{"role": "user", "content": "hi"}], 8192)


def test_streamed_reply_has_the_non_streamed_shape(base):
    data = llm.chat_streamed(_body(), 10, silent=True)
    assert data["done"] and data["prompt_eval_count"] == 7 and data["done_reason"] == "stop"
    assert data["message"]["content"] == "ok" and data["message"]["thinking"] == "hm"
    assert data["message"]["tool_calls"][0]["function"]["name"] == "react"


def test_silent_warm_model_with_idle_gpu_is_aborted(base):
    _Fake.pause = 5
    t0 = time.monotonic()
    with pytest.raises(llm.Silent):
        llm.chat_streamed(_body(), 10, silent=True, idle=lambda: True)
    assert time.monotonic() - t0 < 2
    assert _Fake.closed.wait(7)  # the connection was dropped, so the engine stops generating


def test_busy_gpu_is_not_silence(base):
    _Fake.pause = 1.2  # e.g. a tool call being drafted
    data = llm.chat_streamed(_body(), 10, silent=True, idle=lambda: False)
    assert data["message"]["content"] == "ok"


def test_cpu_run_and_cold_calls_are_not_armed(base, monkeypatch):
    assert llm.armed("m") == (0.5, True)
    _Fake.loaded = False
    assert llm.armed("m")[0] == 0    # cold: loading may take minutes
    _Fake.loaded = True
    monkeypatch.setenv("MENTAT_NUM_GPU", "0")
    assert llm.armed("m")[0] == 0


def test_loaded_reads_the_servers_models(base, monkeypatch):
    assert llm.loaded("m") is True and llm.loaded("other") is False
    _Fake.loaded = False
    assert llm.loaded("m") is False
    monkeypatch.setenv("MENTAT_LLAMACPP_API", "http://127.0.0.1:9")
    assert llm.loaded("m") is None


def test_silent_limit_reads_env_and_slow_tier(monkeypatch):
    monkeypatch.delenv("MENTAT_SILENT_SECONDS", raising=False)
    monkeypatch.delenv("MENTAT_SLOW", raising=False)
    assert llm.silent_limit() == 60
    monkeypatch.setenv("MENTAT_SLOW", "3")
    assert llm.silent_limit() == 180
    monkeypatch.setenv("MENTAT_SILENT_SECONDS", "0")
    assert llm.silent_limit() == 0


def test_worker_rule_exempts_cold_load_and_busy_or_unknown_gpu():
    old = time.monotonic() - 100
    assert not silence.stuck(None, old, 0, 60, early=False)  # queued or loading
    assert silence.stuck(None, old, 0, 60, early=True)        # warm, nothing yet, GPU idle
    assert not silence.stuck(old, old, 95, 60, early=True)    # busy GPU: drafting a tool call
    assert not silence.stuck(old, old, None, 60, early=True)  # no GPU reading: no evidence
    assert not silence.stuck(old, time.monotonic(), 0, 60, early=True)
    assert silence.gpu_idle(lambda: 3)() and not silence.gpu_idle(lambda: None)()


def test_worker_asks_once_more_then_gives_up(tmp_path):
    a = agent.Agent(tmp_path.resolve(), "m", FakeUI(), enable_mcp=False, auto_checks=False, reviewer="off")
    calls = []

    def once():
        calls.append(1)
        if len(calls) == 1:
            raise llm.Silent("the model sent nothing for 60 s")
        return {"role": "assistant", "content": "done"}

    a._chat_once = once  # type: ignore[method-assign]
    assert a.chat()["content"] == "done" and len(calls) == 2

    def always():
        raise llm.Silent("the model sent nothing for 60 s")

    a._chat_once = always  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="twice in a row"):
        a.chat()
    assert not agent._ollama_transient(RuntimeError("the model sent nothing for 60 s, twice in a row (#429)"))


def test_orchestrator_asks_once_more(monkeypatch):
    calls = []

    def fake(payload, timeout, base=None, silent=False, idle=None):
        calls.append(payload["stream"])
        if len(calls) == 1:
            raise llm.Silent("the model sent nothing for 60 s")
        return {"message": {"role": "assistant", "content": "ok"}, "prompt_eval_count": 3, "eval_count": 1}

    monkeypatch.setattr(llm, "chat_streamed", fake)
    assert orchestrator._default_chat("m", [{"role": "user", "content": "hi"}], None)["message"]["content"] == "ok"
    assert len(calls) == 2
