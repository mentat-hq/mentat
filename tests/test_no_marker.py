"""gemma's thinking markers never reach the panel or the saved chat (#808)."""
import io
import json

import fake_llama
import pytest

from mentat import agent

MARK = "<|channel>thought"


def ask(monkeypatch, tmp_path, *parts):
    """(what the panel showed, what the chat keeps) for a reply that arrives in these parts."""
    class Server(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            self.body()
            self.start()
            for part in parts:
                self.chunk({"message": {"content": part}})
            self.chunk({"done": True, "prompt_eval_count": 7, "eval_count": 2})

    srv = fake_llama.serve(monkeypatch, Server)
    try:
        out = io.StringIO()
        a = agent.Agent(tmp_path, "m", agent.JsonUI(inp=io.StringIO(), out=out), 8192, enable_mcp=False, incognito=True)
        a.messages.append({"role": "user", "content": "hi"})
        reply = a.chat()
    finally:
        srv.shutdown()
    events = [json.loads(line) for line in out.getvalue().splitlines()]
    return "".join(e["text"] for e in events if e["type"] == "say").strip(), reply["content"].strip()


@pytest.mark.parametrize("cut", [0, *range(1, len(MARK))])
def test_the_marker_is_gone_whole_and_split_over_two_chunks(monkeypatch, tmp_path, cut):
    parts = [p for p in ("I'll read it. ", MARK[:cut], MARK[cut:], "\nDone.") if p]
    for text in ask(monkeypatch, tmp_path, *parts):
        assert "channel" not in text and "thought" not in text
        assert text.split() == ["I'll", "read", "it.", "Done."]


@pytest.mark.parametrize("parts", [("Hi <channel|>", "there."), ("Hi <chan", "nel|>there."), ("Hi <|channel>", "there.")])
def test_its_other_markers_are_gone_too(monkeypatch, tmp_path, parts):
    assert ask(monkeypatch, tmp_path, *parts) == ("Hi there.", "Hi there.")


def test_a_reply_that_ends_with_the_marker(monkeypatch, tmp_path):
    assert ask(monkeypatch, tmp_path, "I'll read it.", MARK) == ("I'll read it.", "I'll read it.")


@pytest.mark.parametrize("parts", [
    ("I thought the ", "channel was a <", "b> tag, a < b and x <| y."),
    ("The list is empty: <",),
    ("It ends in <|chan",),
    ("It ends in <|", "channel"),
])
def test_ordinary_text_stays_as_it_is(monkeypatch, tmp_path, parts):
    assert ask(monkeypatch, tmp_path, *parts) == ("".join(parts), "".join(parts))
