"""One record per chat: its id and worktree stay with it."""
import base64
import json

import pytest

from mentat import agent, chatrecord
from test_agent import FakeUI, _chat
from test_chatswitch import _switch, _task
from test_edit_message import Harness, repo  # noqa: F401 (fixture)

PNG = base64.b64encode(b"\x89PNG one").decode()
WT = {"path": "/gone", "branch": "mentat/x"}


def _now(h):
    _switch(h, {"type": "list_sessions"}, "sessions")
    return h.events("sessions")[-1]["current"]


def test_a_chats_id_and_worktree_last(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _task(h, "a.txt")
    a = _now(h)
    assert a["worktree"]["path"] == str(h.orch.worktree.path)
    _switch(h, {"type": "clear"})
    assert _now(h) is None
    _task(h, "b.txt")
    b = _now(h)
    assert b["id"] != a["id"] and b["worktree"]["path"] != a["worktree"]["path"]
    for _ in range(2):  # the same id every time the chat is opened
        for chat in (a, b):
            _switch(h, {"type": "load_session", "id": chat["id"]}, "restored")
            assert _now(h)["id"] == chat["id"] and _now(h)["worktree"]["path"] == chat["worktree"]["path"]
    h.close()
    h = Harness(repo, tmp_path)  # a reloaded window
    h.wait("restored")
    assert _now(h)["id"] == b["id"]
    h.close()


def test_a_ghost_chats_record_is_never_on_disk(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    h.send({"type": "task", "text": "please write zanzibar.txt", "mid": "m1", "images": [PNG]})
    h.wait("done")
    assert h.main.chat_record.data["worktree"] and _now(h) is None
    ghost = h.main.chat_record.data["id"]
    _switch(h, {"type": "clear"})
    h.close()
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and "repo" not in p.parts
                and (b"zanzibar" in p.read_bytes() or ghost.encode() in p.read_bytes())]
    assert not (tmp_path / "images").exists() and not (tmp_path / "s.chat.json").exists()


def _agent(tmp_path):
    return agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json", enable_mcp=False)


def test_two_windows_do_not_overwrite_each_others_chat(tmp_path):
    a, b = _agent(tmp_path), _agent(tmp_path)
    _chat(a, "in the panel")
    a.chat_record.worktree(WT)
    _chat(b, "in the terminal")
    assert [s["title"] for s in b.list_sessions()] == ["in the panel"]
    b.load_history_session(b.list_sessions()[0]["id"])
    assert b.chat_record.data["worktree"] == WT and [s["title"] for s in b.list_sessions()] == ["in the terminal"]
    c = _agent(tmp_path)
    c.reset()  # a new chat in a window that never opened the saved one leaves it alone
    assert c.load_session() and c.chat_record.data["worktree"] == WT


def test_condensing_keeps_the_chat_and_files_a_copy(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    _chat(a, "long work")
    a.chat_record.worktree(WT)
    mine = a.chat_record.view()
    monkeypatch.setattr(a, "chat", lambda *_a, **_k: {"content": "short"})
    a.compact()
    assert a.chat_record.view() == mine == json.loads((tmp_path / "s.chat.json").read_text())
    assert [(s["title"], s["id"] != mine["id"]) for s in a.list_sessions()] == [("long work", True)]


@pytest.mark.parametrize("record", [None, "[]", "not json", '{"id": "../x", "worktree": "x"}'])
def test_an_old_or_broken_record_still_opens(tmp_path, record):
    (tmp_path / "s.json").write_text(json.dumps([{"role": "user", "content": "hi"}]))
    if record:
        (tmp_path / "s.chat.json").write_text(record)
    a = _agent(tmp_path)
    assert a.load_session() == 1
    got = a.chat_record.view()
    assert got["id"].isdigit() and got["worktree"] is None
    a.reset()
    assert [s["id"] for s in a.list_sessions()] == [got["id"]]


def test_a_filed_chat_is_read_once(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    for t in ("one", "two"):
        _chat(a, t)
        a.reset()
    (tmp_path / "s.history" / "junk.json").write_text("{")
    a.list_sessions()
    monkeypatch.setattr(chatrecord, "_read", lambda p: pytest.fail(f"read {p} again"))
    assert [s["title"] for s in a.list_sessions()] == ["two", "one"]
