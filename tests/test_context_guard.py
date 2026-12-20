"""Context overflow guard (ctxguard): mentat must never let Ollama silently drop the system prompt or the task.

The fake Ollama below behaves like the real one (server/prompt.go): if the prompt is longer than num_ctx and the
request doesn't say "truncate": false, it quietly drops the oldest non-system messages. With "truncate": false it
refuses with "the input length exceeds the context length". It counts len(json)/TOKEN_RATIO tokens."""
import http.server
import json
import threading
from pathlib import Path

import pytest

from mentat import agent, ctxguard, orchestrator
from test_agent import FakeUI

TASK = "TASK-MARKER: rename foo to bar in calc.py"
SYSTEM_MARK = "You are mentat"


class _FakeOllama(http.server.BaseHTTPRequestHandler):
    ratio = 3.4          # chars per token this fake "tokenizer" uses
    seen: list[dict] = []

    def do_POST(self):  # noqa: N802
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        num_ctx = int(req["options"]["num_ctx"])
        msgs = list(req["messages"])

        def toks(ms):
            return int(len(json.dumps(ms) + json.dumps(req.get("tools") or [])) / self.ratio)

        dropped = 0
        if toks(msgs) > num_ctx:
            if req.get("truncate") is False:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": f"request ({toks(msgs)} tokens) exceeds the available "
                                                       f"context size ({num_ctx} tokens), try increasing it"}).encode())
                _FakeOllama.seen.append({"refused": True, "tokens": toks(msgs)})
                return
            system = [m for m in msgs if m["role"] == "system"]
            rest = [m for m in msgs if m["role"] != "system"]
            while len(rest) > 1 and toks(system + rest) > num_ctx:
                rest.pop(0)
                dropped += 1
            msgs = system + rest
        text = json.dumps(msgs)
        _FakeOllama.seen.append({"refused": False, "tokens": toks(msgs), "dropped": dropped,
                                 "task": TASK in text, "truncate": req.get("truncate"), "shift": req.get("shift")})
        stream = req.get("stream", True)
        done = {"message": {"role": "assistant", "content": "ok"}, "done": True, "done_reason": "stop",
                "prompt_eval_count": toks(msgs), "eval_count": 2}
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson" if stream else "application/json")
        self.end_headers()
        self.wfile.write((json.dumps(done) + ("\n" if stream else "")).encode())

    def log_message(self, *a):
        pass


@pytest.fixture(autouse=True)
def _isolate_host(monkeypatch, tmp_path):
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path / "no-ssh"))
    monkeypatch.setattr(agent.ssh_mod, "DEFAULT_SSH_USERS_PATH", tmp_path / "no-ssh-users.json")
    monkeypatch.setattr(agent.gpuqueue, "available", lambda: False)
    monkeypatch.setattr(agent, "user_rules_path", lambda: tmp_path / "no-user-rules.md")


@pytest.fixture
def fake(monkeypatch):
    _FakeOllama.seen = []
    _FakeOllama.ratio = 3.4
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(agent.ollama, "API", url)
    monkeypatch.setenv("MENTAT_OLLAMA_API", url)
    monkeypatch.setattr(agent.ollama, "running", lambda: True)
    monkeypatch.setattr(agent, "_gpu_util", lambda: None)
    monkeypatch.setattr(agent, "_log_overflow", lambda line: None, raising=False)
    yield _FakeOllama
    srv.shutdown()


def _agent(tmp_path: Path, ctx: int = 8192) -> agent.Agent:
    a = agent.Agent(tmp_path.resolve(), "m", FakeUI(), context=ctx, enable_mcp=False, auto_checks=False,
                    reviewer="off")
    a.ws.branch_guard = False
    return a


def _big_turn(a: agent.Agent, n: int = 4, size: int = 8000) -> None:
    """The task, then n full-size tool results in the last few messages (trim() never masks those)."""
    a.messages.append({"role": "user", "content": TASK})
    a._task_idx = len(a.messages) - 1
    for i in range(n):
        a.messages.append({"role": "assistant", "content": "",
                           "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": f"f{i}.py"}}}]})
        a.messages.append({"role": "tool", "tool_name": "read_file", "content": f"{i}: " + "x = 1  # pad\n" * (size // 13)})


def test_big_tool_outputs_never_push_the_task_out(tmp_path, fake):
    """Old code sent ~11k tokens into an 8k window: Ollama silently dropped the task message."""
    a = _agent(tmp_path, ctx=8192)
    _big_turn(a)
    a.chat()
    last = fake.seen[-1]
    assert not last["refused"]
    assert last["dropped"] == 0
    assert last["task"], "the task message was dropped by Ollama"
    assert last["tokens"] <= 8192
    assert SYSTEM_MARK in a.messages[0]["content"]
    assert a.messages[a._task_idx]["content"] == TASK


def test_every_request_asks_ollama_to_refuse_not_truncate(tmp_path, fake):
    a = _agent(tmp_path)
    a.messages.append({"role": "user", "content": "hi"})
    a.chat()
    assert fake.seen[-1]["truncate"] is False and fake.seen[-1]["shift"] is False


def test_estimate_too_low_is_refused_then_fixed_not_lost(tmp_path, fake):
    """Text that packs more tokens per character than the estimate: Ollama refuses (truncate=false), mentat counts
    more conservatively, shortens and asks again. Nothing is ever dropped silently."""
    fake.ratio = 1.9  # measured on odin for number-dense text
    a = _agent(tmp_path, ctx=16384)
    _big_turn(a, n=4, size=8000)
    a.chat()
    assert sum(s["refused"] for s in fake.seen) == 1  # one refusal, then calibrated on its exact token count
    assert fake.seen[-1]["refused"] is False and fake.seen[-1]["task"]
    assert any(s["refused"] for s in fake.seen) or a.ctx_cal.cpt < ctxguard.CHARS_PER_TOKEN
    assert all(s.get("dropped", 0) == 0 for s in fake.seen)


def test_mid_run_compaction_keeps_the_task_word_for_word(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    _big_turn(a, n=2, size=2000)
    monkeypatch.setattr(a, "chat", lambda: {"role": "assistant", "content": "- read f0.py and f1.py"})
    a.compact(quiet=True)
    task = a.messages[a._task_idx]
    assert a._task_idx > 0 and TASK in task["content"] and "read f0.py" in task["content"]
    assert a.messages[0]["role"] == "system"


def test_untouchable_parts_too_big_is_a_clear_error_not_a_silent_loss():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "y" * 60000}]
    with pytest.raises(ctxguard.ContextOverflow):
        ctxguard.fit(msgs, 4096)


def test_fit_masks_oldest_first_and_spares_system_and_task():
    msgs = [{"role": "system", "content": "S" * 3000}, {"role": "user", "content": TASK}]
    for i in range(10):
        msgs.append({"role": "tool", "content": f"out{i}\n" + "z" * 6000})
    msgs.append({"role": "user", "content": "go on"})
    done = ctxguard.fit(msgs, 8192, protect={1})
    assert done
    assert msgs[0]["content"] == "S" * 3000 and msgs[1]["content"] == TASK
    assert ctxguard.estimate(msgs) <= ctxguard.budget(8192)
    assert ctxguard.MASK_NOTE in msgs[2]["content"]          # oldest masked
    assert ctxguard.MASK_NOTE not in msgs[-2]["content"]     # newest kept (maybe cut, never masked)


def test_calibration_only_gets_more_careful():
    cal = ctxguard.Calibration()
    cal.observe(30000, 5000)   # 6 chars/token: ignored, we keep over-counting
    assert cal.cpt == ctxguard.CHARS_PER_TOKEN
    cal.observe(30000, 15000)  # 2 chars/token: taken
    assert cal.cpt < 2.0


def test_full_window_is_reported_loudly():
    assert "CONTEXT OVERFLOW" in ctxguard.check_counts(30000, 32760, 8, 32768)
    assert "CONTEXT OVERFLOW" in ctxguard.check_counts(90000, 30000, 100, 32768)
    assert ctxguard.check_counts(10000, 9800, 300, 32768) == ""
    assert ctxguard.check_counts(10000, 200, 300, 32768) == ""  # prefix cache: few new tokens is fine


def test_orchestrator_chat_is_fitted_and_never_truncated(fake):
    msgs = [{"role": "system", "content": "You are mentat, the orchestrator"},
            {"role": "user", "content": TASK}]
    for i in range(30):
        msgs += [{"role": "assistant", "content": f"reply {i} " + "w" * 1500},
                 {"role": "user", "content": f"more {i} " + "q" * 1500}]
    msgs.append({"role": "user", "content": "latest"})
    before = json.dumps(msgs)
    orchestrator._default_chat("m", msgs, None, num_ctx=8192)
    last = fake.seen[-1]
    assert last["truncate"] is False and not last["refused"] and last["dropped"] == 0
    assert last["task"], "task dropped after trim"
    assert json.dumps(msgs) == before  # the stored history is untouched; only the copy sent was fitted


def test_real_ollama_refusal_is_recognised():
    """The exact error odin's Ollama 0.40.22 returned with "truncate": false (probe, Dec 18 2026)."""
    err = '{"error":"request (87977 tokens) exceeds the available context size (32768 tokens), try increasing it"}'
    assert agent._context_exceeded(err)
    assert not agent._context_exceeded('{"error":"model not found"}')
