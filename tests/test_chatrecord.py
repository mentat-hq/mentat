"""Past chats: every one is listed, and each file is read once."""
import time

import pytest

from mentat import agent, chatrecord
from test_agent import FakeUI, _chat


def test_a_filed_chat_is_read_once(tmp_path, monkeypatch):
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json", enable_mcp=False)
    for t in ("one", "two"):
        _chat(a, t)
        a.reset()
        time.sleep(0.002)
    (tmp_path / "s.history" / "junk.json").write_text("{")
    a.list_sessions()
    monkeypatch.setattr(chatrecord, "_read", lambda p: pytest.fail(f"read {p} again"))
    assert [s["title"] for s in a.list_sessions()] == ["two", "one"]
