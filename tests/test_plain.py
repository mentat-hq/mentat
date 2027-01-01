"""The chat without the input box (plain.py), as a pipe uses it."""
import io
import json
import time
from pathlib import Path

import pytest

from mentat import agent, plain


@pytest.mark.parametrize("error, says", [(KeyboardInterrupt, "(stopped)"), (OSError("no engine"), "no engine. Try again. If it stays, run `mentat doctor --speed`")])
def test_an_error_or_a_stop_ends_the_run_not_the_chat(tmp_path, monkeypatch, error, says):
    a = agent.Agent(tmp_path, "m", agent.TerminalUI(color=False))
    said, sent = [], []

    def run(task, images=None):
        sent.append(task)
        if task == "one":
            raise error
        a.messages += [{"role": "user", "content": task}, {"role": "assistant", "content": "It is done."}]
    monkeypatch.setattr(a, "run", run)
    monkeypatch.setattr(a, "compact", lambda: sent.append("compact"))
    monkeypatch.setattr(a.ui, "info", said.append)
    monkeypatch.setattr("sys.stdin", io.StringIO("/quote\none\n\ntwo\n/quote why?\n/quote\n/compact\n"))
    assert plain.repl(a) == 0
    assert sent == ["one", "two", "> It is done.\n\nwhy?", "compact"]
    assert said[0] == "no answer to quote yet" and says in said[1]
    assert said[2:] == ["write your message after /quote", "conversation compacted"]


def test_a_terminal_without_codes_gets_no_colour(monkeypatch):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert not agent.TerminalUI().color


def test_ctrl_c_ends_the_command_and_keeps_the_chat_in_order(tmp_path, monkeypatch):
    """The command has its own session, so Ctrl+C doesn't reach it by itself (#1215)."""
    ui, said = agent.TerminalUI(color=False, allow=["sleep"]), []
    ui.auto_edit = True
    ui.approve_command = lambda *a, **k: True
    a = agent.Agent(tmp_path, "m", ui, session_file=tmp_path / "s.json")
    pid = tmp_path / "pid"
    calls = [{"function": {"name": "run_command", "arguments": {"command": f"sh -c 'sleep 60 & echo $! > {pid}; echo up; wait'"}}}]
    monkeypatch.setattr(a, "chat", lambda: {"role": "assistant", "content": "", "tool_calls": calls})

    def info(text):
        said.append(text)
        if text.strip() == "up":
            raise KeyboardInterrupt
    monkeypatch.setattr(ui, "info", info)
    monkeypatch.setattr("sys.stdin", io.StringIO("go\n"))
    assert plain.repl(a) == 0 and said[-1] == "\n(stopped)"
    until = time.monotonic() + 5
    while _runs(int(pid.read_text())):
        assert time.monotonic() < until, "the command goes on"
        time.sleep(0.02)
    saved = json.loads((tmp_path / "s.json").read_text())
    assert [m["role"] for m in saved[-3:]] == ["assistant", "tool", "assistant"]
    assert "cancelled" in saved[-2]["content"] and "Stopped by the person" in saved[-1]["content"]


def _runs(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False
