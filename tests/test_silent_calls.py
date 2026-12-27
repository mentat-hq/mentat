"""#429: a warm model call that goes silent with an idle GPU is aborted and asked once more, not waited on."""
import io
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


def test_a_streamed_call_says_what_each_piece_is(base):
    kinds = []
    llm.chat_streamed(_body(), 10, piece=kinds.append)
    assert [k for i, k in enumerate(kinds) if k not in kinds[:i]] == ["thinking", "writing", "drafting"]


def test_silent_warm_model_with_idle_gpu_is_aborted(base):
    _Fake.pause = 5
    t0 = time.monotonic()
    with pytest.raises(llm.Silent):
        llm.chat_streamed(_body(), 10, silent=True, idle=lambda: True)
    assert time.monotonic() - t0 < 2
    assert _Fake.closed.wait(7)  # the connection was dropped, so the engine stops generating


def test_a_stopped_call_ends_at_once_and_frees_the_engine(base):
    _Fake.pause, t0 = 5, time.monotonic()
    with pytest.raises(ConnectionAbortedError):
        llm.chat_streamed(_body(), 10, stopped=lambda: time.monotonic() - t0 > 0.5)
    assert time.monotonic() - t0 < 1.5
    assert _Fake.closed.wait(7)


def test_busy_gpu_is_not_silence(base):
    _Fake.pause = 1.2  # e.g. a tool call being drafted
    data = llm.chat_streamed(_body(), 10, silent=True, idle=lambda: False)
    assert data["message"]["content"] == "ok"


def test_cpu_run_and_cold_calls_are_not_checked(base, monkeypatch):
    assert llm.silence_limit("m") == 0.5
    _Fake.loaded = False
    assert llm.silence_limit("m") == 0    # cold: loading may take minutes
    _Fake.loaded = True
    monkeypatch.setenv("MENTAT_NUM_GPU", "0")
    assert llm.silence_limit("m") == 0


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


def test_worker_rule_exempts_a_busy_or_unknown_gpu():
    old = time.monotonic() - 100
    assert silence.stuck(old, 0, 60)         # GPU idle
    assert not silence.stuck(old, 95, 60)    # busy GPU: reading a long prompt
    assert not silence.stuck(old, None, 60)  # no GPU reading: no evidence
    assert not silence.stuck(time.monotonic(), 0, 60)
    assert silence.gpu_idle(lambda: 3)() and not silence.gpu_idle(lambda: None)()


def test_worker_asks_once_more_then_gives_up(tmp_path):
    a = agent.Agent(tmp_path.resolve(), "m", FakeUI(), auto_checks=False)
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

    def fake(payload, timeout, silent=False, idle=None, stopped=None, piece=None):
        calls.append(payload["stream"])
        if len(calls) == 1:
            raise llm.Silent("the model sent nothing for 60 s")
        return {"message": {"role": "assistant", "content": "ok"}, "prompt_eval_count": 3, "eval_count": 1}

    monkeypatch.setattr(llm, "chat_streamed", fake)
    assert orchestrator._default_chat("m", [{"role": "user", "content": "hi"}], None)["message"]["content"] == "ok"
    assert len(calls) == 2


def test_a_worker_still_reading_its_prompt_is_not_stuck(base, monkeypatch, tmp_path):
    """On a CPU a long prompt takes over 3 minutes to read. The engine's reading progress keeps the conductor's
    watchdog away; the panel's own ticks don't, or a hung engine would never count as stuck."""
    seen = []

    class Reading(_Fake):
        def do_POST(self):  # noqa: N802
            self.body()
            self.start()
            time.sleep(0.8)  # a tick or more, nothing from the engine
            seen.append(ui.last_activity)
            self.wfile.write(b'data: {"choices": [], "prompt_progress": {"total": 9, "processed": 4}}\n\n')
            self.wfile.flush()
            until = time.monotonic() + 5
            while ui.last_activity == start and time.monotonic() < until:
                time.sleep(0.02)
            seen.append(ui.last_activity)
            self.chunk({"message": {"content": "ok"}})
            self.chunk({"done": True, "prompt_eval_count": 9, "eval_count": 1})

    srv = fake_llama.serve(monkeypatch, Reading)
    ui = agent.JsonUI(out=(shown := io.StringIO()))
    a = agent.Agent(tmp_path, "m", ui, context=32768, auto_checks=False)
    a.messages.append({"role": "user", "content": "hi"})
    ui.last_activity = start = time.monotonic()
    try:
        assert a._chat_once()["content"] == "ok"
    finally:
        srv.shutdown()
    assert '"phase": "reading"' in shown.getvalue()  # the panel's tick went out before
    assert seen[0] == start < seen[1]
