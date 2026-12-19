"""Headless runs: the answer stays separate from the thinking (#375, #380) and sampling can be fixed (#376)."""
import io
from pathlib import Path

from mentat import agent, nudges, ollama
from test_agent import FakeUI


def test_answer_left_in_thinking_is_asked_for_once(tmp_path: Path):
    a = agent.Agent(tmp_path, "nemotron-3-nano:4b", FakeUI(), plan=True)
    replies = iter([{"role": "assistant", "content": "", "thinking": 'so: {"Type": "Bug"}'},
                    {"role": "assistant", "content": '{"Type": "Bug"}'}])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    assert a.run("triage") == '{"Type": "Bug"}'
    assert sum(m.get("content") == nudges.EMPTY_REPLY_NOTE for m in a.messages) == 1


def test_still_empty_shows_the_end_of_the_thinking(tmp_path: Path):
    a = agent.Agent(tmp_path, "nemotron-3-nano:4b", FakeUI(), plan=True)
    a.chat = lambda: {"role": "assistant", "content": " ", "thinking": "long musing\n\nAnswer: 42"}  # type: ignore[method-assign]
    out = a.run("q")
    assert out.startswith(nudges.EMPTY_REPLY_LEAD) and out.endswith("long musing\n\nAnswer: 42")
    assert sum(m.get("content") == nudges.EMPTY_REPLY_NOTE for m in a.messages) == 1


def test_cut_off_thinking_still_gets_the_fallback(tmp_path: Path):
    """Thinking that runs into the length limit: after the continue nudges, ask for the answer, then fall back."""
    a = agent.Agent(tmp_path, "nemotron-3-nano:4b", FakeUI(), plan=True)
    a.chat = lambda: {"role": "assistant", "content": "", "thinking": "Answer: 42", "done_reason": "length"}  # type: ignore[method-assign]
    assert a.run("q").endswith("Answer: 42")
    assert sum(m.get("content") == agent.CONTINUE_CUT for m in a.messages) == agent.MAX_NUDGES


def test_thinking_tail_keeps_the_last_paragraphs():
    t = "\n\n".join(f"p{i} " + "x" * 400 for i in range(10))
    tail = nudges.thinking_tail(t, limit=1000)
    assert tail.startswith("p8") and tail.endswith("x") and len(tail) <= 1000


def test_piped_stdout_gets_only_the_answer(monkeypatch):
    out, err = io.StringIO(), io.StringIO()  # StringIO.isatty() is False: stdout is a pipe
    monkeypatch.setattr("sys.stdout", out)
    monkeypatch.setattr("sys.stderr", err)
    ui = agent.TerminalUI()
    ui.think("pondering")
    ui.info("(continuing)")
    ui.say('{"a": 1}')
    assert out.getvalue() == '{"a": 1}' and "pondering" in err.getvalue() and "(continuing)" in err.getvalue()


def test_temperature_and_seed_reach_every_call(monkeypatch):
    monkeypatch.delenv("MENTAT_TEMPERATURE", raising=False)
    assert "temperature" not in ollama.chat_options()
    monkeypatch.setenv("MENTAT_TEMPERATURE", "0")
    monkeypatch.setenv("MENTAT_SEED", "42")
    o = ollama.chat_options()
    assert o["temperature"] == 0.0 and o["seed"] == 42
    for bad in ("warm", "nan", "inf", "-1"):
        monkeypatch.setenv("MENTAT_TEMPERATURE", bad)
        assert "temperature" not in ollama.chat_options()
