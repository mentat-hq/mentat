"""A crash while a chat is saved never loses it, and a damaged file never opens as an empty chat."""
import errno
import json
import os
import time

import pytest

from mentat import agent, chatdates, chatrecord, resume
from test_agent import FakeUI, _chat


def _agent(tmp_path):
    return agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json")


def _said(a):
    return [m["content"] for m in a.messages[1:] if m["role"] == "user"]


@pytest.mark.parametrize("at", ["fsync", "replace"])
def test_a_save_that_ends_halfway_leaves_the_chat(tmp_path, monkeypatch, at):
    a = _agent(tmp_path)
    _chat(a, "one")
    before = a.session_file.read_bytes()

    def stop(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(*((chatrecord.os, "fsync") if at == "fsync" else (chatrecord.Path, "replace")), stop)
    with pytest.raises(OSError):
        _chat(a, "two")
    monkeypatch.undo()
    assert a.session_file.read_bytes() == before and not list(tmp_path.glob("*.tmp"))
    b = _agent(tmp_path)
    assert b.load_session() and _said(b) == ["one"]


@pytest.mark.parametrize("keep", [1.0, 0.6, 0.0])
def test_a_damaged_chat_opens_with_what_can_be_read_and_says_so(tmp_path, keep):
    a = _agent(tmp_path)
    for text in ("one", "two", "three"):
        _chat(a, text)
    whole = a.session_file.read_text()
    broken = whole[:int((len(whole) - 1) * keep)]
    a.session_file.write_text(broken)
    title = "one"
    assert chatdates.before_start(a.session_file, len)["current"]["title"] == title
    assert [r["title"] for r in resume.Chats(_agent(tmp_path)).rows()] == [title]
    b = _agent(tmp_path)
    assert b.load_session()
    said = _said(b)
    assert said == ["one", "two", "three"][:len(said)] and (len(said) == 3) == (keep == 1.0) and bool(said) == (keep > 0)
    last = b._visible_messages()[-1]["content"]
    assert "damaged" in last
    copy = next((tmp_path / "s.history").glob("*.damaged"))
    assert copy.read_text() == broken and last.endswith(f"{copy}.")
    c = _agent(tmp_path)  # it is whole again, with one note
    assert c.load_session() == len(b.messages) - 1 and len(list(copy.parent.glob("*.damaged"))) == 1
    c.reset()
    row = c.list_sessions()[0]
    assert row["title"] == title and c.delete_sessions([row["id"]]) == 1 and not copy.exists()


def test_bytes_that_are_no_text_do_not_stop_the_start(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.session_file.write_bytes(a.session_file.read_bytes()[:-1] + b"\xff\x00\xfe")
    b = _agent(tmp_path)
    assert b.load_session() and _said(b) == ["one"]


def test_a_new_chat_keeps_the_damaged_one_it_replaces(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.session_file.write_text(a.session_file.read_text()[:-1])
    b = _agent(tmp_path)  # the terminal: always a new chat
    _chat(b, "other")
    assert [s["title"] for s in b.list_sessions()] == ["one"] and list((tmp_path / "s.history").glob("*.damaged"))
    b.load_history_session(b.list_sessions()[0]["id"])
    assert "damaged" in b._visible_messages()[-1]["content"]


def test_an_empty_chat_is_not_a_damaged_one(tmp_path):
    a = _agent(tmp_path)
    assert a.load_session() == 0
    a.save_session()
    assert json.loads(a.session_file.read_text()) == [] and _agent(tmp_path).load_session() == 0
    assert not (tmp_path / "s.history").exists()


def test_what_a_crash_left_of_a_save_goes_at_a_later_start(tmp_path):
    (tmp_path / "s.history").mkdir()
    old = [tmp_path / "s.12.tmp", tmp_path / "s.chat.12.tmp", tmp_path / "s.history" / "5.12.tmp"]
    others = [tmp_path / "s.13.tmp", tmp_path / "other.12.tmp"]
    for f in old + others:
        f.write_text("half")
    for f in [*old, others[1]]:
        os.utime(f, (time.time() - 7200,) * 2)
    _agent(tmp_path)
    assert not any(f.exists() for f in old) and all(f.exists() for f in others)


def _refuse(monkeypatch, number, *names):
    def no(*_, **__):
        raise OSError(number, os.strerror(number))
    for name in names:
        monkeypatch.setattr(chatrecord.Path if name == "read_bytes" else chatrecord if name == "put" else chatrecord.shutil, name, no)


@pytest.mark.parametrize("back", [True, False])
def test_a_chat_that_cannot_be_read_right_now_is_never_replaced(tmp_path, monkeypatch, back):
    a = _agent(tmp_path)
    _chat(a, "one")
    before = a.session_file.read_bytes()
    b = _agent(tmp_path)
    _refuse(monkeypatch, errno.EACCES, "read_bytes", "copyfile")
    assert b.load_session() and "can't be read (Permission denied)" in b._visible_messages()[-1]["content"]
    monkeypatch.undo()
    assert b.session_file.read_bytes() == before
    if not back:
        _refuse(monkeypatch, errno.EACCES, "read_bytes", "copyfile")
    _chat(b, "two")
    monkeypatch.undo()
    assert _said(b) == ["two"] and json.loads(b.session_file.read_text())[-2]["content"] == "two"
    if back:  # it can be read again: the chat is in the history
        assert "one" in [s["title"] for s in b.list_sessions()]
    else:
        assert before in [f.read_bytes() for f in (tmp_path / "s.history").glob("*.damaged")]


def _refuse_first(monkeypatch, path, times):
    """The first reads of this file fail, as when a backup or a virus scanner holds it."""
    left, read = [times], chatrecord.Path.read_bytes

    def held(self):
        if self == path and left[0]:
            left[0] -= 1
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
        return read(self)
    monkeypatch.setattr(chatrecord.Path, "read_bytes", held)


def _files(tmp_path):
    return {str(f.relative_to(tmp_path)): f.read_text() for f in tmp_path.rglob("*") if f.is_file()}


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(chatrecord, "TRIES", (0, 0, 0))


@pytest.mark.parametrize("name", ["s.json", "s.chat.json"])
def test_a_file_held_for_a_moment_opens_as_always(tmp_path, monkeypatch, quick, name):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.chat_record.pr("https://github.com/a/b/pull/1")
    before = _files(tmp_path)
    _refuse_first(monkeypatch, tmp_path / name, 2)
    b = _agent(tmp_path)
    assert b.load_session() and _said(b) == ["one"] and b.chat_record.data == a.chat_record.data
    assert _files(tmp_path) == before


def test_a_file_held_for_longer_is_left_alone_until_the_next_save(tmp_path, monkeypatch, quick):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.chat_record.pr("https://github.com/a/b/pull/1")
    a.mark_inflight("one")
    before = _files(tmp_path)
    _refuse_first(monkeypatch, a.session_file, 4)
    b = _agent(tmp_path)
    assert b.load_session() == 1 and "stays as it is" in b._visible_messages()[-1]["content"]
    assert b.recover_inflight() is None
    b.chat_record.pr("https://github.com/a/b/pull/2")
    b.reset()  # New chat: the note is no chat to keep
    assert _files(tmp_path) == before
    assert b.load_session() and _said(b) == ["one"] and b.chat_record.data["pr"].endswith("/1")


def test_what_is_said_after_the_note_is_a_chat_of_its_own(tmp_path, monkeypatch, quick):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.chat_record.pr("https://github.com/a/b/pull/1")
    _refuse_first(monkeypatch, a.session_file, 4)
    b = _agent(tmp_path)
    b.load_session()
    _chat(b, "two")
    assert chatdates.current(b)["title"] == "two" and not list(tmp_path.rglob("*.damaged"))
    [old] = b.list_sessions()
    assert old["title"] == "one" and b.load_history_session(old["id"]) and _said(b) == ["one"]
    assert b.chat_record.data["pr"].endswith("/1") and [s["title"] for s in b.list_sessions()] == ["two"]


@pytest.mark.parametrize("back", [True, False])
def test_a_record_that_cannot_be_read_is_not_replaced(tmp_path, monkeypatch, quick, back):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.chat_record.pr("https://github.com/a/b/pull/1")
    record = tmp_path / "s.chat.json"
    before, kept = _files(tmp_path), record.read_bytes()
    _refuse_first(monkeypatch, record, 4 if back else 99)
    b = _agent(tmp_path)
    assert b.load_session() == 1 and "stays as it is" in b._visible_messages()[-1]["content"] and _files(tmp_path) == before
    if not back:
        monkeypatch.setattr(chatrecord, "_read", lambda p, read=chatrecord._read: None if p == record else read(p))
    _chat(b, "two")
    assert _said(b) == ["two"] and [s["title"] for s in b.list_sessions()] == ["one"]
    if back:
        b.load_history_session(b.list_sessions()[0]["id"])
        assert _said(b) == ["one"] and b.chat_record.data["pr"].endswith("/1")
    else:
        monkeypatch.undo()
        assert next((tmp_path / "s.history").glob("*.chat.damaged")).read_bytes() == kept


def test_the_note_alone_is_saved_as_any_other_message(tmp_path, monkeypatch, quick):
    a = _agent(tmp_path)
    _chat(a, "one")
    _refuse_first(monkeypatch, a.session_file, 4)
    b = _agent(tmp_path)
    b.load_session()
    _chat(b, "two")
    del b.messages[2:]  # "two" is taken back
    b.save_session()
    c = _agent(tmp_path)
    assert c.load_session() == 1 and c.messages[1] == b.messages[1] and c.chat_record.data["id"] == b.chat_record.data["id"]


def test_a_filed_chat_held_for_longer_is_listed_the_next_time(tmp_path, monkeypatch, quick):
    a = _agent(tmp_path)
    _chat(a, "one")
    a.reset()
    _refuse_first(monkeypatch, next((tmp_path / "s.history").glob("*.json")), 4)
    assert a.list_sessions() == [] and [s["title"] for s in a.list_sessions()] == ["one"]


def test_a_filed_chat_that_cannot_be_read_is_not_replaced(tmp_path, monkeypatch, quick):
    a = _agent(tmp_path)
    _chat(a, "one")
    sid = a.archive_session()
    filed = tmp_path / "s.history" / f"{sid}.json"
    before = filed.read_bytes()
    _refuse_first(monkeypatch, filed, 4)
    assert a.archive_session() != sid and filed.read_bytes() == before


@pytest.mark.parametrize("text", ["", '[{"role": "user", "content": "hi"}, {"ro', '[{"role": "user", "content": "hi"}]'])
def test_a_chat_without_a_record_opens_on_a_full_disk(tmp_path, monkeypatch, text):
    f = tmp_path / "s.json"
    f.write_text(text)
    a = _agent(tmp_path)
    a.mark_inflight("go on")
    _refuse(monkeypatch, errno.ENOSPC, "put", "copyfile")
    assert a.load_session() and _said(a) == ["hi"][:bool(text)]
    assert "go on" in a.recover_inflight()
    assert f.read_text() == text
    monkeypatch.undo()
    _chat(a, "later")
    texts = [p.read_text() for p in tmp_path.rglob("*") if p.is_file()]
    assert any(t == text for t in texts) or '"hi"' in a.session_file.read_text()


def test_a_damaged_chat_opens_on_a_full_disk(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    for text in ("one", "two"):
        _chat(a, text)
    broken = a.session_file.read_text()[:-30]
    a.session_file.write_text(broken)
    b = _agent(tmp_path)
    _refuse(monkeypatch, errno.ENOSPC, "put", "copyfile")
    assert b.load_session() and _said(b)[0] == "one"
    with pytest.raises(OSError):
        _chat(b, "three")
    assert a.session_file.read_text() == broken
    monkeypatch.undo()
    _chat(b, "four")
    assert next((tmp_path / "s.history").glob("*.damaged")).read_text() == broken


@pytest.mark.parametrize("done", [0, 1])
def test_a_tool_call_without_its_result_gets_one(tmp_path, done):
    calls = [{"function": {"name": n, "arguments": {}}} for n in ("read_file", "outline")]
    said = [{"role": "user", "content": "go"}, {"role": "assistant", "content": "", "tool_calls": calls},
            *[{"role": "tool", "tool_name": "read_file", "content": "x"}] * done]
    f = tmp_path / "s.json"
    f.write_text(json.dumps(said)[:-1] + ', {"role": "to')
    got, whole = chatrecord.read_chat(f)
    assert not whole and got[:len(said)] == said and got[-1]["damaged"]
    assert [m["tool_name"] for m in got if m["role"] == "tool"] == ["read_file", "outline"]
