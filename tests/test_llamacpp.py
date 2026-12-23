"""llama.cpp's server as the engine (docs/plans/llama-server.md): the request it gets, the reply mentat reads."""
import contextlib
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import threading

import pytest

from mentat import agent, gpugate, gpuqueue, gputurn, llamacpp, llm, ollama, toolfmt

REAL = os.environ.get("MENTAT_TEST_LLAMACPP", "")  # read here: conftest clears MENTAT_* around each test
CALL = {"function": {"name": "read_file", "arguments": {"path": "é.py"}}}


def _sse(*events, done=True):
    lines = [b": ping\n", b"\n"] + [b"data: " + json.dumps(e).encode() + b"\n" for e in events]
    return lines + ([b"data: [DONE]\n"] if done else [])


def _delta(finish=None, **delta):
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


USAGE = {"choices": [], "usage": {"prompt_tokens": 900, "completion_tokens": 7},
         "timings": {"cache_n": 880, "prompt_n": 20, "prompt_ms": 12.5, "predicted_ms": 70}}


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """A llama-server stand-in: answers with `events`, keeps what it was sent."""
    monkeypatch.setattr(gpuqueue, "LOCK", str(tmp_path / "no-lock"))  # not this machine's real GPU queue
    class Server(http.server.BaseHTTPRequestHandler):
        sent, events, status = [], [], 200

        def log_message(self, *a):
            pass

        def _reply(self, body):
            self.send_response(self.status)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._reply(json.dumps({"data": [
                {"id": "gemma4-12b", "aliases": ["gemma4:12b"], "status": {"value": "loaded"}},
                {"id": "plain", "aliases": [], "status": {"value": "unloaded"}}]}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            Server.sent.append((self.path, self.headers.get("Authorization"), body))
            self._reply(b"".join(self.events))

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", f"http://127.0.0.1:{srv.server_port}")
    yield Server
    srv.shutdown()
    srv.server_close()


def test_on_by_default_and_only_this_machine(monkeypatch, tmp_path):
    assert not llamacpp.on()  # conftest chose Ollama
    conf = tmp_path / "engine"
    conf.write_text("llamacpp\n")
    monkeypatch.setattr(llamacpp, "CONFIG", conf)
    assert not llamacpp.on()  # MENTAT_ENGINE=ollama (conftest) wins over the file
    monkeypatch.delenv("MENTAT_ENGINE")
    assert llamacpp.on()
    conf.unlink()
    assert llamacpp.on()
    conf.write_text("ollama\n")
    assert not llamacpp.on()
    assert json.loads(llm.wire(llm.body("m", [], 8192)))["options"]["num_ctx"] == 8192  # Ollama's own format
    for url in ("http://example.com:1", "http://127.0.0.1:1@example.com:80", "https://127.0.0.1:1", "http://127.0.0.1:x"):
        monkeypatch.setenv("MENTAT_LLAMACPP_API", url)
        assert llamacpp.api() == llamacpp.API


def test_request_sends_every_sampling_value(monkeypatch):
    r = llamacpp.request(llm.body("gemma4:12b", [], 8192, options=ollama.chat_options(8192, num_predict=50), think=False,
                                  format="json"))
    assert (r["temperature"], r["top_k"], r["top_p"], r["min_p"]) == (1, 64, 0.95, 0.0)
    assert r["max_tokens"] == 50 and r["response_format"] == {"type": "json_object"}
    assert r["chat_template_kwargs"] == {"enable_thinking": False}
    assert not {"options", "num_ctx", "truncate", "shift", "format", "think"} & set(r)
    monkeypatch.setenv("MENTAT_TEMPERATURE", "0")
    monkeypatch.setenv("MENTAT_SEED", "7")
    r = llamacpp.request(llm.body("not-in-catalog", [], 8192))
    assert (r["temperature"], r["seed"], r["top_k"]) == (0, 7, 40) and "max_tokens" not in r


def test_every_catalog_model_has_readable_sampling():
    from mentat import sources
    for name in sources.catalog():
        assert set(llamacpp._model_sampling(name)) <= set(llamacpp.SAMPLING)


def test_messages_get_ids_text_arguments_and_images():
    out = llamacpp._messages([
        {"role": "user", "content": "old"}, {"role": "assistant", "content": "a", "thinking": "gone"},
        {"role": "user", "content": "look", "images": ["QUJD"]},
        {"role": "assistant", "content": "", "thinking": "kept", "tool_calls": [CALL, CALL]},
        {"role": "tool", "tool_name": "read_file", "content": "1"}, {"role": "tool", "content": "2"},
        {"role": "tool", "content": "orphan"}])
    assert "reasoning_content" not in out[1] and out[3]["reasoning_content"] == "kept"
    assert out[2]["content"][1]["image_url"]["url"] == "data:image/png;base64,QUJD"
    assert out[3]["tool_calls"][1] == {"id": "call_1", "type": "function",
                                       "function": {"name": "read_file", "arguments": '{"path": "é.py"}'}}
    assert [(m["tool_call_id"], m["name"]) for m in out[4:]] == [
        ("call_0", "read_file"), ("call_1", "read_file"), ("call_0", "")]


def test_reply_becomes_mentats_shape(engine, tmp_path, monkeypatch):
    key = tmp_path / "key"
    key.write_text("s3cret\n")
    monkeypatch.setenv("MENTAT_LLAMACPP_KEY_FILE", str(key))
    engine.events = _sse(
        {**_delta(content=None), "prompt_progress": {"total": 900, "processed": 890}}, _delta(reasoning_content="hm"),
        _delta(content="ok"), _delta(tool_calls=[{"index": 0, "id": "x", "function": {"name": "read_file", "arguments": "{"}}]),
        _delta(tool_calls=[{"index": 0, "function": {"arguments": '"path":"a"}'}}]), _delta("tool_calls"), USAGE)
    got = llm.chat(llm.body("m", [{"role": "user", "content": "hi"}], 8192), 5, "http://127.0.0.1:11434")
    assert got["message"] == {"role": "assistant", "content": "ok", "thinking": "hm",
                              "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "a"}}}]}
    assert (got["prompt_eval_count"], got["cached_count"], got["eval_count"]) == (900, 880, 7)
    assert got["done_reason"] == "stop" and got["eval_duration"] == 70_000_000
    path, auth, _ = engine.sent[-1]
    assert path == "/v1/chat/completions" and auth == "Bearer s3cret"


def test_cut_broken_and_dropped_replies():
    half = _delta(tool_calls=[{"index": 0, "function": {"name": "f", "arguments": '{"a'}}])
    cut = list(llamacpp.chunks(_sse(half, _delta("length"), USAGE)))[-1]
    assert cut["done_reason"] == "length" and "tool_calls" not in cut["message"]
    with pytest.raises(RuntimeError) as e:
        list(llamacpp.chunks(_sse(half, _delta("tool_calls"), USAGE)))
    assert toolfmt._bad_tool_call(e.value)
    assert not any(c.get("done") for c in llamacpp.chunks(_sse(_delta(content="x"), done=False)))
    assert list(llamacpp.chunks(_sse({"error": {"message": "boom"}}))) == [{"error": "boom"}]


def test_too_long_prompt_is_the_same_error_as_ollamas(engine):
    engine.status = 400
    engine.events = [b'{"error":{"code":400,"message":"request (38686 tokens) exceeds the available context size"}}']
    with pytest.raises(RuntimeError) as e:
        llm.chat(llm.body("m", [], 8192), 5)
    assert agent._context_exceeded(e.value) and "(38686 tokens)" in str(e.value)


def test_model_names_and_loaded(engine):
    assert [m["name"] for m in llamacpp.models()] == ["gemma4:12b", "plain"]
    assert llm.loaded("gemma4:12b") is True and llm.in_memory("plain") is False
    assert ollama.running() and not llm.behind_gate()


@pytest.mark.skipif(not REAL, reason="set MENTAT_TEST_LLAMACPP=http://127.0.0.1:PORT")
def test_real_server_calls_a_tool(monkeypatch):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", REAL)
    monkeypatch.setenv("MENTAT_TEMPERATURE", "0")
    tools = [{"type": "function", "function": {"name": "read_file", "description": "Read a file", "parameters": {
        "type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
    ask = [{"role": "user", "content": "What is in calc.py? Use the read_file tool."}]
    model = llamacpp.models()[0]["name"]
    first = llm.chat(llm.body(model, ask, 8192, tools=tools), 120)
    assert first["message"]["tool_calls"][0]["function"] == {"name": "read_file", "arguments": {"path": "calc.py"}}
    ask += [first["message"], {"role": "tool", "tool_name": "read_file", "content": "SECRET = 4711"}]
    second = llm.chat(llm.body(model, ask, 8192, tools=tools), 120)
    assert "4711" in second["message"]["content"] and second["cached_count"] > 0
    with pytest.raises(RuntimeError, match="exceeds the available context"):
        llm.chat(llm.body(model, [{"role": "user", "content": "word " * 40000}], 8192), 120)


# ---------------------------------------------------------------- taking turns on the GPU (gputurn.py)

@pytest.fixture
def lock(tmp_path, monkeypatch):
    path = tmp_path / "gpu.lock"
    path.touch()
    os.utime(path, (1, 1))
    monkeypatch.setattr(gpuqueue, "LOCK", str(path))
    monkeypatch.setattr(gputurn, "_free_ollama", lambda model: None)
    return path


def _job(lock):
    job = subprocess.Popen(["flock", str(lock), "sh", "-c", "echo on; sleep 30"], stdout=subprocess.PIPE, start_new_session=True)
    job.stdout.readline()
    return job


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
def test_a_call_waits_for_the_job_that_has_the_gpu(engine, lock):
    engine.events, before = _sse(_delta(content="ok"), _delta("stop"), USAGE), len(engine.sent)
    job, socks = _job(lock), []
    try:
        conn, path = llm.open_stream(5)
        got = llm.stream(conn, path, llm.wire(llm.body("m", [], 8192)), socks)
        assert next(got) == {"progress": {}} and len(engine.sent) == before  # waiting is progress, not silence
        os.killpg(job.pid, signal.SIGKILL)
        assert list(got)[-1]["done"] and len(engine.sent) == before + 1
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(job.pid, signal.SIGKILL)
        job.wait()
    assert lock.stat().st_mtime > 1  # stamped for gpu-wait.sh
    assert subprocess.run(["flock", "-n", str(lock), "true"]).returncode == 0  # and given back


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
def test_a_call_stopped_while_it_waits_never_reaches_the_server(engine, lock):
    job, before = _job(lock), len(engine.sent)
    try:
        conn, path = llm.open_stream(5)
        got = llm.stream(conn, path, llm.wire(llm.body("m", [], 8192)), [])
        next(got)
        llm.abort(conn, [])
    finally:
        os.killpg(job.pid, signal.SIGKILL)
        job.wait()
    assert list(got) == [] and len(engine.sent) == before


def test_ctrl_c_ends_the_call_that_waits(monkeypatch, tmp_path):
    a = agent.Agent.__new__(agent.Agent)
    conn, _ = llm.open_stream(5)

    def once():
        a._call = conn, []
        raise KeyboardInterrupt
    a._chat_once = once
    with pytest.raises(KeyboardInterrupt):
        a.chat()
    assert not conn.auto_open


def test_native_windows_has_no_fcntl():
    code = "import sys; sys.modules['fcntl'] = None; import mentat.llm"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def test_a_job_that_holds_the_lock_does_not_wait_for_itself(engine, lock, monkeypatch):
    monkeypatch.setattr(gpugate, "under_lock", lambda pid: True)
    engine.events = _sse(_delta(content="ok"), _delta("stop"), USAGE)
    assert llm.chat(llm.body("m", [], 8192), 5)["message"]["content"] == "ok"
    assert lock.stat().st_mtime == 1


def test_ollamas_idle_models_leave_before_ours_loads(monkeypatch):
    calls = []
    monkeypatch.setattr(gputurn.subprocess, "run", lambda cmd, **k: calls.append(cmd) or subprocess.CompletedProcess(
        cmd, 0, "NAME ID\ngemma4:12b x\n"))
    monkeypatch.setattr(llamacpp, "models", lambda: [{"name": "m", "loaded": True}])
    gputurn._free_ollama("m")
    assert calls == []
    gputurn._free_ollama("other")
    assert calls == [["ollama", "ps"], ["ollama", "stop", "gemma4:12b"]]
