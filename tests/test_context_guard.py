"""Context overflow guard (ctxguard): mentat must never let Ollama silently drop the system prompt or the task.

The fake Ollama below behaves like the real one (server/prompt.go): if the prompt is longer than num_ctx and the
request doesn't say "truncate": false, it quietly drops the oldest non-system messages. With "truncate": false it
refuses with "the input length exceeds the context length". It counts len(json)/TOKEN_RATIO tokens."""
import http.server
import json
import threading
from pathlib import Path

import pytest

from mentat import agent, ctxguard, llm, orchestrator, reviewer, tripwires
from test_agent import FakeUI

TASK = "TASK-MARKER: rename foo to bar in calc.py"
SYSTEM_MARK = "You are mentat"


class _FakeOllama(http.server.BaseHTTPRequestHandler):
    ratio = 3.4          # chars per token this fake "tokenizer" uses
    seen: list[dict] = []
    reply_override: dict | None = None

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
        if _FakeOllama.reply_override:
            done.update(_FakeOllama.reply_override)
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
    _FakeOllama.reply_override = None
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


def test_calibration_ema_adapts_both_ways_and_clamps():
    cal = ctxguard.Calibration()
    # Lighter text moves cpt up smoothly, capped at 3.8.
    cal.observe(30000, 5000)   # seen = 6 * 0.95 = 5.7 -> 0.7*3.0 + 0.3*5.7 = 3.81 -> clamped 3.8
    assert cal.cpt == pytest.approx(3.8)
    # Denser text pulls cpt downward smoothly (not permanently locked to a single spike).
    cal2 = ctxguard.Calibration()
    cal2.observe(30000, 15000)  # seen = 2 * 0.95 = 1.9 -> 0.7*3.0 + 0.3*1.9 = 2.67
    assert cal2.cpt == pytest.approx(2.67)
    # Subsequent lighter text recovers upward instead of staying ratcheted down.
    prev = cal2.cpt
    cal2.observe(30000, 7500)   # seen = 4 * 0.95 = 3.8
    assert cal2.cpt > prev
    # Extreme dense input clamps at MIN_CHARS_PER_TOKEN.
    cal3 = ctxguard.Calibration(cpt=1.6)
    cal3.observe(30000, 60000)  # seen = 0.475 -> 0.7*1.6 + 0.3*0.475 = 1.2625 -> clamped 1.5
    assert cal3.cpt == ctxguard.MIN_CHARS_PER_TOKEN
    # Incremental prefix-cache-hit delta (chars / tokens > 8.0) is ignored so cpt does not jump to 3.8.
    cal4 = ctxguard.Calibration(cpt=2.4)
    cal4.observe(30000, 200)    # 150 chars/token cache-hit delta -> ignored
    assert cal4.cpt == pytest.approx(2.4)
    cal4.observe(30000, 3500)   # 8.57 > 8.0 -> ignored
    assert cal4.cpt == pytest.approx(2.4)


def test_full_window_is_reported_loudly():
    assert "CONTEXT OVERFLOW" in ctxguard.check_counts(30000, 32760, 8, 32768)
    assert "CONTEXT OVERFLOW" in ctxguard.check_counts(90000, 30000, 100, 32768)
    assert ctxguard.check_counts(10000, 9800, 300, 32768) == ""
    assert ctxguard.check_counts(10000, 200, 300, 32768) == ""  # prefix cache: few new tokens is fine
    # #605: output-length cut (done_reason='length') with room in prompt is NOT silent prompt truncation;
    # returning '' lets cut_continue recover cleanly instead of raising ContextOverflow.
    assert ctxguard.check_counts(15000, 15000, 17768, 32768, done_reason="length") == ""


def test_worker_options_caps_num_predict_unless_explicit():
    opts = ctxguard.worker_options({"num_ctx": 32768}, {}, 32768, sent_est=10000)
    assert opts["num_predict"] == 9600
    tight = ctxguard.worker_options({"num_ctx": 8192}, {}, 8192, sent_est=7000)
    assert tight["num_predict"] == 8192 - 7000 - 256
    floor = ctxguard.worker_options({"num_ctx": 8192}, {}, 8192, sent_est=8100)
    assert floor["num_predict"] == 512
    explicit = ctxguard.worker_options({"num_ctx": 32768}, {"num_predict": 2048}, 32768, sent_est=10000)
    assert explicit["num_predict"] == 2048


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


def test_worker_chat_once_refuses_post_call_overflow(tmp_path, fake, monkeypatch):
    """#485/#605: worker _chat_once raises ContextOverflow on genuine prompt overflow, while allowing
    done_reason='length' output cuts to return normally so cut_continue can recover."""
    logged: list[str] = []
    monkeypatch.setattr(agent, "_log_overflow", logged.append)
    a = _agent(tmp_path, ctx=8192)
    a.messages.append({"role": "user", "content": "hi"})
    fake.reply_override = {"prompt_eval_count": 8184, "eval_count": 8, "done_reason": "stop"}
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        a.chat()
    assert len(logged) == 1 and "CONTEXT OVERFLOW" in logged[0]
    assert any("CONTEXT OVERFLOW" in m for m in a.ui.messages)

    # Genuine prompt overflow with done_reason == "length" (prompt filled window) is refused.
    logged.clear()
    a2 = _agent(tmp_path, ctx=8192)
    a2.messages.append({"role": "user", "content": "hi"})
    fake.reply_override = {"prompt_eval_count": 8185, "eval_count": 7, "done_reason": "length"}
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        a2.chat()
    assert len(logged) == 1

    # Output-length cut with plenty of prompt headroom returns normally (does NOT raise ContextOverflow).
    logged.clear()
    a3 = _agent(tmp_path, ctx=32768)
    a3.messages.append({"role": "user", "content": "hi"})
    fake.reply_override = {"prompt_eval_count": 15000, "eval_count": 17768, "done_reason": "length"}
    reply = a3.chat()
    assert reply["done_reason"] == "length"
    assert logged == []


def test_compact_refuses_overflow_and_rolls_back_prompt(tmp_path, fake):
    """#485: compaction overflow refuses cleanly and pops its appended summarize prompt."""
    # Post-call overflow: history must not be wiped and summarize prompt must not linger.
    a = _agent(tmp_path, ctx=8192)
    _big_turn(a, n=1, size=2000)
    before = list(a.messages)
    fake.reply_override = {"prompt_eval_count": 8184, "eval_count": 8, "done_reason": "stop"}
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        a.compact(quiet=True)
    assert a.messages == before
    assert a.plan is False and a.quiet is False

    # Pre-flight overflow: untouchable task alone exceeds budget, no request sent, prompt popped.
    fake.seen.clear()
    fake.reply_override = None
    a2 = _agent(tmp_path, ctx=4096)
    a2.messages.append({"role": "user", "content": "x" * 30000})
    a2._task_idx = len(a2.messages) - 1
    a2.messages.append({"role": "assistant", "content": "working"})
    before_len = len(a2.messages)
    with pytest.raises(ctxguard.ContextOverflow):
        a2.compact(quiet=True)
    assert fake.seen == []
    assert len(a2.messages) == before_len
    assert "Summarize our work" not in a2.messages[-1]["content"]
    assert a2.plan is False and a2.quiet is False


def test_specialist_preflight_and_post_call_overflow_refused(tmp_path, monkeypatch):
    """#485: consult_specialist fits pre-flight (refusing without cutting), calibrates, and refuses overflow."""
    logged: list[str] = []
    monkeypatch.setattr(agent, "_log_overflow", logged.append)
    called = []

    def fail_if_called(*a, **k):
        called.append(True)
        return {"message": {"content": "ok"}}

    monkeypatch.setattr(llm, "chat", fail_if_called)
    a = _agent(tmp_path, ctx=4096)
    with pytest.raises(ctxguard.ContextOverflow):
        a.consult_specialist("ux", "p" * 30000)
    assert called == []  # refused pre-flight without sending

    # Post-call overflow: logs and raises ContextOverflow.
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": "advice"},
        "prompt_eval_count": 4090, "eval_count": 6, "done_reason": "stop",
    })
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        a.consult_specialist("ux", "short question")
    assert len(logged) == 1 and logged[0].startswith("specialist: CONTEXT OVERFLOW")

    # Normal reply calibrates ctx_cal downward when tokens are denser than default.
    a2 = _agent(tmp_path, ctx=16384)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": "good advice"},
        "prompt_eval_count": 2000, "eval_count": 10, "done_reason": "stop",
    })
    assert a2.consult_specialist("ux", "n" * 4000) == "good advice"
    assert a2.ctx_cal.cpt < ctxguard.CHARS_PER_TOKEN


def test_conductor_default_chat_uses_precall_estimate_and_refuses_overflow(monkeypatch):
    """#485: orchestrator._default_chat refuses pre-flight, checks pre-call sent_est, and raises on overflow."""
    logged: list[str] = []
    monkeypatch.setattr(agent, "_log_overflow", logged.append)
    monkeypatch.setattr(orchestrator.ollama_mod, "check_gate", lambda: None)
    monkeypatch.setattr(orchestrator, "_CAL", ctxguard.Calibration())

    # Pre-flight: untouchable user message exceeds window -> refuses before chat_streamed.
    called = []
    monkeypatch.setattr(llm, "chat_streamed", lambda *a, **k: called.append(True) or {"message": {"content": "ok"}})
    with pytest.raises(ctxguard.ContextOverflow):
        orchestrator._default_chat("m", [{"role": "system", "content": "sys"},
                                         {"role": "user", "content": "u" * 40000}], None, num_ctx=4096)
    assert called == []

    # Pre-call sent_est must be computed BEFORE _CAL.observe mutates _CAL.cpt.
    cal = ctxguard.Calibration()
    monkeypatch.setattr(orchestrator, "_CAL", cal)
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "d" * 6000}]
    expected_pre_est = ctxguard.estimate(msgs, None, cal)
    seen_est: list[int] = []
    real_check = ctxguard.check_counts

    def spy_check(sent_est, pec, ec, num_ctx, done_reason=""):
        seen_est.append(sent_est)
        return real_check(sent_est, pec, ec, num_ctx, done_reason)

    monkeypatch.setattr(ctxguard, "check_counts", spy_check)
    monkeypatch.setattr(llm, "chat_streamed", lambda *a, **k: {
        "message": {"content": "ok"},
        "prompt_eval_count": 3000, "eval_count": 10, "done_reason": "stop",
    })
    orchestrator._default_chat("m", msgs, None, num_ctx=16384)
    assert cal.cpt < ctxguard.CHARS_PER_TOKEN
    assert seen_est == [expected_pre_est]  # pre-call estimate, not post-observe inflated estimate

    # Post-call overflow: logs and raises ContextOverflow.
    monkeypatch.setattr(ctxguard, "check_counts", real_check)
    monkeypatch.setattr(llm, "chat_streamed", lambda *a, **k: {
        "message": {"content": "ok"},
        "prompt_eval_count": 8184, "eval_count": 8, "done_reason": "length",
    })
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        orchestrator._default_chat("m", [{"role": "user", "content": "hi"}], None, num_ctx=8192)
    assert len(logged) == 1 and logged[0].startswith("orchestrator: CONTEXT OVERFLOW")


def test_reviewer_preflight_fit_and_post_call_overflow_refused(monkeypatch):
    """#485: reviewer.ask refuses pre-flight via ctxguard.fit without cutting and raises on post-call overflow."""
    monkeypatch.setattr(reviewer, "_CAL", ctxguard.Calibration())
    called = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: called.append(True) or {"message": {"content": "{}"}})
    with pytest.raises(ctxguard.ContextOverflow):
        reviewer.ask("http://127.0.0.1:11434", "qwen3:4b", "fix", "", "+" + "x" * 10000, num_ctx=2048)
    assert called == []

    # Post-call prompt overflow (prompt_eval_count >= num_ctx - 8).
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": '{"verdict": "pass", "problems": []}'},
        "prompt_eval_count": 16376, "eval_count": 8, "done_reason": "length",
    })
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        reviewer.ask("http://127.0.0.1:11434", "qwen3:4b", "fix", "", "+x=1", num_ctx=16384)


def test_tripwires_preflight_and_post_call_overflow_refused(monkeypatch):
    """#485: tripwires.ask_yes_no runs pre-flight ctxguard.fit, calibrates, and raises on post-call overflow."""
    cal = ctxguard.Calibration()
    monkeypatch.setattr(tripwires, "_CAL", cal)
    called = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: called.append(True) or {"message": {"content": "{}"}})
    with pytest.raises(ctxguard.ContextOverflow):
        tripwires.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "p" * 20000, ["repeating?"], num_ctx=2048)
    assert called == []

    # Post-call overflow raises ContextOverflow (and Watchdog.step fails open cleanly).
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": '{"1": "yes"}'},
        "prompt_eval_count": 16380, "eval_count": 4, "done_reason": "stop",
    })
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        tripwires.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "packet", ["repeating?"], num_ctx=16384)

    # Normal dense reply calibrates tripwires._CAL downward.
    cal2 = ctxguard.Calibration()
    monkeypatch.setattr(tripwires, "_CAL", cal2)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": '{"1": "no"}'},
        "prompt_eval_count": 2000, "eval_count": 5, "done_reason": "stop",
    })
    raw, _ = tripwires.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "p" * 4000, ["q?"], num_ctx=16384)
    assert raw == '{"1": "no"}'
    assert cal2.cpt < ctxguard.CHARS_PER_TOKEN


def test_max_ctx_clamp_applies_to_all_guard_paths(monkeypatch):
    """#485: MENTAT_MAX_CTX clamps options['num_ctx']; prepare and verify_reply must enforce the clamped window."""
    monkeypatch.setenv("MENTAT_MAX_CTX", "8192")
    monkeypatch.setattr(agent, "_log_overflow", lambda _line: None)
    monkeypatch.setattr(orchestrator.ollama_mod, "check_gate", lambda: None)
    monkeypatch.setattr(orchestrator, "_CAL", ctxguard.Calibration())
    monkeypatch.setattr(reviewer, "_CAL", ctxguard.Calibration())
    monkeypatch.setattr(tripwires, "_CAL", ctxguard.Calibration())

    called = []
    monkeypatch.setattr(llm, "chat_streamed", lambda *a, **k: called.append("stream") or {"message": {"content": "ok"}})
    monkeypatch.setattr(llm, "chat", lambda *a, **k: called.append("chat") or {"message": {"content": "{}"}})

    # Pre-flight: each prompt fits unclamped 32k/16k, but exceeds clamped 8192 -> refused without calling Ollama.
    with pytest.raises(ctxguard.ContextOverflow):
        orchestrator._default_chat("m", [{"role": "system", "content": "s"},
                                         {"role": "user", "content": "u" * 24000}], None, num_ctx=32768)
    with pytest.raises(ctxguard.ContextOverflow):
        reviewer.ask("http://127.0.0.1:11434", "qwen3:4b", "fix", "", "+" + "d" * 12000, code="c" * 16000,
                     num_ctx=16384)
    with pytest.raises(ctxguard.ContextOverflow):
        tripwires.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "p" * 25000, ["q?"], num_ctx=16384)
    assert called == []

    # Post-call: 8186+6 tokens would pass against unclamped 32k/16k, but overflows clamped 8192.
    overflow = {"message": {"content": '{"verdict": "pass", "problems": []}'},
                "prompt_eval_count": 8186, "eval_count": 6, "done_reason": "stop"}
    monkeypatch.setattr(llm, "chat_streamed", lambda *a, **k: overflow)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: overflow)

    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        orchestrator._default_chat("m", [{"role": "user", "content": "hi"}], None, num_ctx=32768)
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        reviewer.ask("http://127.0.0.1:11434", "qwen3:4b", "fix", "", "+x=1", num_ctx=16384)
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        tripwires.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "pkt", ["q?"], num_ctx=16384)


def test_orchestrator_turn1_overflow_rolls_back_and_turn2_succeeds(tmp_path):
    """#485: a Turn-1 ContextOverflow must drop the oversized user message so Turn 2 isn't poisoned."""
    # Orchestrator.submit() path
    calls: list[list[dict]] = []

    def chat_fn(model, msgs, tools=None):
        calls.append([dict(m) for m in msgs])
        if any(m.get("role") == "user" and len(str(m.get("content", ""))) > 1000 for m in msgs):
            raise ctxguard.ContextOverflow("too big")
        return {"message": {"role": "assistant", "content": "Hello!"}}

    orch = orchestrator.Orchestrator(tmp_path, "m", ui=FakeUI(), chat_fn=chat_fn)
    with pytest.raises(ctxguard.ContextOverflow):
        orch.submit("x" * 5000)
    assert [m for m in orch.messages if m.get("role") == "user"] == []
    reply, running = orch.submit("hi")
    assert reply == "Hello!" and not running
    assert [m["content"] for m in orch.messages if m.get("role") == "user"] == ["hi"]

    # Orchestrator.run() path
    orch2 = orchestrator.Orchestrator(tmp_path, "m", ui=FakeUI(), chat_fn=chat_fn)
    with pytest.raises(ctxguard.ContextOverflow):
        orch2.run("y" * 5000)
    assert [m for m in orch2.messages if m.get("role") == "user"] == []
    assert orch2.run("hi") == "Hello!"
    assert [m["content"] for m in orch2.messages if m.get("role") == "user"] == ["hi"]

    # Overflow during _read_front bad-reaction retry in submit() is also rolled back cleanly.
    attempt = [0]

    def bad_react_then_overflow(model, msgs, tools=None):
        attempt[0] += 1
        if attempt[0] == 1:
            return {"message": {"role": "assistant", "content": "",
                                "tool_calls": [{"function": {"name": "react", "arguments": {"emoji": "🔥"}}}]}}
        raise ctxguard.ContextOverflow("CONTEXT OVERFLOW on retry")

    orch3 = orchestrator.Orchestrator(tmp_path, "m", ui=FakeUI(), chat_fn=bad_react_then_overflow)
    with pytest.raises(ctxguard.ContextOverflow, match="retry"):
        orch3.submit("hello")
    assert [m for m in orch3.messages if m.get("role") == "user"] == []


def test_orchestrator_mid_run_overflow_reraises_and_drops_msg(tmp_path):
    """#485: mid-run ContextOverflow while worker_active=True must re-raise and drop msg (never swallowed)."""
    def always_overflow(model, msgs, tools=None):
        raise ctxguard.ContextOverflow("CONTEXT OVERFLOW: full")

    orch = orchestrator.Orchestrator(tmp_path, "m", ui=FakeUI(), chat_fn=always_overflow)
    orch.busy = True
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        orch.submit("mid-run huge message")
    assert [m for m in orch.messages if m.get("role") == "user"] == []


def test_a_pasted_screenshot_is_not_counted_as_text():
    shot = {"role": "user", "content": "What does this say?", "images": ["A" * 82_000]}  # a 61 KB PNG
    messages = [{"role": "system", "content": "s" * 3000}, shot]
    assert ctxguard.estimate(messages) < 1000 + ctxguard.IMAGE_TOKENS + 100
    assert ctxguard.fit(messages, 32768) == [] and messages[1]["images"] == shot["images"]
    cal = ctxguard.Calibration()
    ctxguard.verify_reply(ctxguard.prompt_chars(messages), 2000, {"prompt_eval_count": 1500}, 32768, cal)
    assert cal.cpt == ctxguard.CHARS_PER_TOKEN  # the picture's tokens must not count as dense text
    assert not ctxguard.is_over_high(messages, 32768, swa=False)
