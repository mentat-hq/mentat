"""A tool call that begins inside an unfinished thought isn't run."""
import contextlib
import json
import runpy
import threading
import time

import fake_llama
import pytest

from mentat import agent, llamacpp, llm, nudges, sources, toolfmt
from mentat.orchestrator import Orchestrator

QWEN = "qwen3.8:27b-q3"
TOOL = {"type": "function", "function": {"name": "list_files", "parameters": {"type": "object", "properties": {}}}}
CALL = {"function": {"name": "run_command", "arguments": {"command": "touch invented"}}}


def _stream(*deltas, finish="stop"):
    events = [{"choices": [{"index": 0, "delta": d, "finish_reason": None}]} for d in deltas]
    events.append({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
    return [b"data: " + json.dumps(e).encode() + b"\n" for e in events]


def _read(*deltas, finish="stop", raw=True):
    out = [c.get("message") or {} for c in llamacpp.chunks(_stream(*deltas, finish=finish), raw)]
    return ("".join(m.get("thinking") or "" for m in out), "".join(m.get("content") or "" for m in out),
            [c["function"]["name"] for m in out for c in m.get("tool_calls") or []])


CALL_DELTA = {"tool_calls": [{"index": 0, "id": "x", "function": {"name": "search", "arguments": "{}"}}]}


@pytest.mark.parametrize("text, want", [
    ("<think>\nA plan.\n\nMore.\n</think>\n\nThe answer.", ("A plan.\n\nMore.", "The answer.")),
    ("<think>\n\n</think>\n\nThe answer.", ("", "The answer.")),  # thinking off
    ("<think>\nif a </ b: </thin", ("if a </ b: </thin", "")),  # cut off
    ("No thought, but <think> and </think>.\n", ("", "No thought, but <think> and </think>.\n")),
    ("<thin", ("", "<thin")),
    ("<think>\nx</think>Two\n\nlines, </think> quoted", ("x", "Two\n\nlines, </think> quoted")),
])
def test_a_thought_is_split_off_wherever_the_chunks_break(text, want):
    for size in range(1, len(text) + 1):
        parts = [{"content": text[i:i + size]} for i in range(0, len(text), size)]
        assert _read(*parts)[:2] == want, size


def test_a_call_runs_only_after_a_finished_thought():
    assert _read({"content": "<think>\nLook.\n</think>"}, CALL_DELTA) == ("Look.", "", ["search"])
    assert _read({"content": "I look."}, CALL_DELTA) == ("", "I look.", ["search"])
    assert _read({"reasoning_content": "Look."}, CALL_DELTA, raw=False) == ("Look.", "", ["search"])  # split by the engine
    assert _read({"content": "<think>a"}, CALL_DELTA, raw=False) == ("", "<think>a", ["search"])  # a model without tags
    for start in ("<think>\nA call looks like this: ", "<think>\n", "<think>"):
        with pytest.raises(llamacpp.OpenThoughtCall) as e:
            _read({"content": start}, CALL_DELTA)
        assert toolfmt._bad_tool_call(e.value) and runpy.run_path("bench/ladder/open-thought.py")["GAVE_UP"] in str(e.value)


def test_only_models_that_think_in_tags_are_asked_for_raw_thoughts():
    asks = {m: llamacpp.request(llm.body(m, [], 8192, tools=[TOOL])).get("reasoning_format") for m in sources.catalog()}
    assert {m for m, v in asks.items() if v == "none"} == {"qwen3.8:27b-q3", "qwen3.5:9b", "qwen3.5:4b"}
    assert "reasoning_format" not in llamacpp.request(llm.body(QWEN, [], 8192))  # no tools, no calls


def _server(monkeypatch, replies):
    sent = []

    class Handler(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            sent.append(self.body())
            self.start()
            for c in replies.pop(0):
                self.chunk(c)

    monkeypatch.setattr(agent, "_gpu_util", lambda: None)
    return fake_llama.serve(monkeypatch, Handler), sent


OPEN = [{"message": {"content": "<think>\nA call looks like "}}, {"message": {"tool_calls": [CALL]}}, {"done": True}]


def _answer(text):
    return [{"message": {"content": f"<think>\n\n</think>\n\n{text}"}}, {"done": True, "eval_count": 3}]


def _thinks(sent):
    return [b.get("chat_template_kwargs", {}).get("enable_thinking") for b in sent]


def test_the_worker_asks_again_and_the_second_time_without_a_thought(tmp_path, monkeypatch):
    srv, sent = _server(monkeypatch, [OPEN, OPEN, _answer("All done."), _answer("Again.")])
    try:
        a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
        a.effort = "medium"
        out = a.run("what is in this folder?")
        assert "All done." in out and not (tmp_path / "invented").exists()
        assert _thinks(sent[:3]) == [None, None, False]
        assert sent[1]["messages"][-1]["content"] == nudges.OPEN_THOUGHT_NOTE and not toolfmt.CALL_TAGS.search(nudges.OPEN_THOUGHT_NOTE)
        assert not a.think_off
    finally:
        srv.shutdown()


def test_a_summary_is_asked_once_more_without_a_thought(tmp_path, monkeypatch):
    srv, sent = _server(monkeypatch, [OPEN, _answer("- did it")])
    try:
        a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
        a.messages += [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
        assert a.compact() == "- did it"
        assert _thinks(sent) == [None, False] and not a.think_off
    finally:
        srv.shutdown()


def test_a_thought_comes_back_after_a_good_reply(tmp_path, monkeypatch):
    look = [{"message": {"content": "<think>\nLook.\n</think>\n\n"}},
            {"message": {"tool_calls": [{"function": {"name": "list_dir", "arguments": {"path": "."}}}]}, "done": True}]
    srv, sent = _server(monkeypatch, [OPEN, OPEN, look, OPEN, _answer("All done."), _answer("Again.")])
    try:
        a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
        assert "All done." in a.run("what is in this folder?")
        assert _thinks(sent[:5]) == [None, None, False, None, None]
        assert not any("<think>" in str(m) for b in sent for m in b["messages"])
    finally:
        srv.shutdown()


def test_the_engine_is_told_to_stop_writing(tmp_path, monkeypatch):
    gone = threading.Event()

    class Handler(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            self.body()
            self.start()
            for c in OPEN[:2]:
                self.chunk(c)
            with contextlib.suppress(OSError):
                for _ in range(500):
                    self.chunk({"message": {"tool_calls": [CALL]}})
                    time.sleep(0.01)
                return
            gone.set()

    monkeypatch.setattr(agent, "_gpu_util", lambda: None)
    srv = fake_llama.serve(monkeypatch, Handler)
    try:
        a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
        a.messages.append({"role": "user", "content": "hi"})
        with pytest.raises(llamacpp.OpenThoughtCall):
            a.chat()
        assert gone.wait(4)
        gone.clear()
        with pytest.raises(llamacpp.OpenThoughtCall):
            llm.chat_streamed(llm.body(QWEN, [{"role": "user", "content": "hi"}], 8192, tools=[TOOL]), 20)
        assert gone.wait(4)
    finally:
        srv.shutdown()


def test_a_thought_that_never_ends_is_still_stopped_at_the_limit(tmp_path, monkeypatch):
    srv, sent = _server(monkeypatch, [[{"message": {"content": "<think>\n"}}] + [{"message": {"content": "abcd " * 200}}] * 40])
    try:
        a = agent.Agent(tmp_path, QWEN, agent.TerminalUI(), enable_mcp=False)
        a.messages.append({"role": "user", "content": "hi"})
        assert a.chat()["think_capped"]
    finally:
        srv.shutdown()


def test_the_conductor_asks_again_too(tmp_path, monkeypatch):
    srv, sent = _server(monkeypatch, [OPEN, OPEN, _answer("Hello.")])
    try:
        o = Orchestrator(tmp_path, QWEN, ui=agent.TerminalUI(), enable_mcp=False)
        o._conductor_trace = None
        got = o._front_chat([{"role": "user", "content": "hi"}])
        assert got["message"]["content"] == "Hello." and _thinks(sent) == [None, None, False]
    finally:
        srv.shutdown()
