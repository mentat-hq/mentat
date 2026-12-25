"""The chat without the input box (plain.py), as a pipe uses it."""
import io

import pytest

from mentat import agent, plain


@pytest.mark.parametrize("error, says", [(KeyboardInterrupt, "(stopped)"), (OSError("no engine"), "no engine. Is it running?")])
def test_an_error_or_a_stop_ends_the_run_not_the_chat(tmp_path, monkeypatch, error, says):
    a = agent.Agent(tmp_path, "m", agent.TerminalUI(color=False), enable_mcp=False)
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
