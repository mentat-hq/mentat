"""Condensing leaves the chat's copy and its title alone, waits for the worker, and a damaged chat record does no harm
(#1301, #1302, #1262)."""
import json

import pytest

from mentat import agent
from mentat.resume import Chats
from test_agent import FakeUI, _chat
from test_chatswitch import _switch, _task_until_it_runs
from test_edit_message import Harness, repo  # noqa: F401 (fixture)
from test_termchat import talk  # noqa: F401 (fixture)


def _agent(tmp_path, monkeypatch):
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json")
    monkeypatch.setattr(a, "chat", lambda *_a, **_k: {"content": "- did it"})
    return a


def _full(*_a):
    raise OSError("no space left")


def _filed(tmp_path):
    return [json.loads(f.read_text()) for f in sorted((tmp_path / "s.history").glob("*.json"))]


@pytest.mark.parametrize("quiet", [False, True])
def test_the_copy_ends_where_the_chat_did_and_the_title_stays(tmp_path, monkeypatch, quiet):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    _chat(a, "and the logout")
    before = json.loads(a.session_file.read_text())
    a._task_idx = 3
    a.compact(quiet=quiet)
    assert [c["messages"] for c in _filed(tmp_path)] == [before]
    assert agent.chatdates.current(a)["title"] == "fix the login"
    assert next(c for c in a.top_chats()["chats"] if c["current"])["title"] == "fix the login"
    _chat(a, "more")
    a.compact()     # a second time: the title still isn't the summary's
    other = _agent(tmp_path, monkeypatch)
    assert Chats(other)._last()["title"] == "fix the login"     # the terminal's list, before the chat is opened
    other.load_session()    # a reloaded window
    other.reset()
    assert [c["title"] for c in other.list_sessions()] == ["fix the login"] * 3


@pytest.mark.parametrize("quiet", [False, True])
def test_a_chat_over_the_budget_is_filed_whole_under_its_title(tmp_path, monkeypatch, quiet):
    a = _agent(tmp_path, monkeypatch)
    a.context = 8192
    monkeypatch.setattr(a, "chat", lambda: (a.fit_context(a.tools()), {"content": "- did it"})[1])    # as before each request
    _chat(a, "fix the login")
    for i in range(12):
        _chat(a, f"turn {i} " + "word " * 600)
    before = json.loads(a.session_file.read_text())
    a._task_idx = len(a.messages) - 2
    monkeypatch.setattr(agent.chatrecord, "put", _full)
    with pytest.raises(OSError):
        a.compact(quiet=quiet)
    assert len(a.messages) < len(before) and a.messages[a._task_idx]["content"].startswith("turn 11")
    monkeypatch.undo()
    a.messages[1:], a._task_idx = [dict(m) for m in before], len(before) - 1
    monkeypatch.setattr(a, "chat", lambda: (a.fit_context(a.tools()), {"content": "- did it"})[1])
    a.compact(quiet=quiet)
    assert [(c["title"], c["messages"] == before) for c in _filed(tmp_path)] == [("fix the login", True)]
    assert agent.chatdates.current(a)["title"] == "fix the login"


def test_a_summary_that_fails_leaves_the_chat_as_it_was(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    before = list(a.messages)

    def fails():
        raise RuntimeError("engine gone")
    monkeypatch.setattr(a, "chat", fails)
    with pytest.raises(RuntimeError):
        a.compact()
    assert a.messages == before and _filed(tmp_path) == []


def _replies(a, monkeypatch, *replies):
    left, asked = list(replies), []
    monkeypatch.setattr(a, "chat", lambda: (asked.append(a.think_off), left.pop(0))[1])
    return asked


def test_an_empty_summary_is_asked_for_again_without_thinking(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    a._task_idx = 1
    asked = _replies(a, monkeypatch, {"content": "", "thinking": "hm " * 50, "done_reason": "length"}, {"content": "- did it"})
    assert a.compact(quiet=True) == "- did it" and asked == [False, True] and not a.think_off
    assert "- did it" in a.messages[a._task_idx]["content"]


@pytest.mark.parametrize("second", ["", "- half a sum"])
def test_a_run_goes_on_with_its_own_record_when_the_summary_is_missing_or_cut(tmp_path, monkeypatch, second):
    # Dec 28: two of three summaries of a run came back empty and it went on with "(no summary)".
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    a._task_idx = 1
    a.actions = [{"kind": "edit", "what": "login.py", "status": "ok"},
                 agent.action_entry("run_command", {"command": "pytest -q | tail -3"}, "exit code 0\n2 failed, 1 passed in 0.1s")]
    _replies(a, monkeypatch, {"content": ""}, {"content": second, "done_reason": "length"})
    a.compact(quiet=True)
    task = a.messages[a._task_idx]["content"]
    assert "(no summary)" not in task and second in task
    assert "Files changed with the edit tools: login.py" in task and "Last check: pytest -q | tail -3: 2 failed, 1 passed in 0.1s" in task


def test_a_cut_off_summary_is_kept_when_asking_again_fails(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    a._task_idx = 1
    left = [{"content": "- half a sum", "done_reason": "length"}]

    def chat():
        if left:
            return left.pop()
        raise RuntimeError("bad request")
    monkeypatch.setattr(a, "chat", chat)
    assert a.compact(quiet=True).startswith("- half a sum\n\nFrom mentat's own record") and not a.think_off


@pytest.mark.parametrize("second", [{"content": " "}, {"content": "- half a sum", "done_reason": "length"}])
def test_a_chat_is_not_emptied_for_an_empty_or_cut_off_summary(tmp_path, monkeypatch, second):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    before = [dict(m) for m in a.messages]
    _replies(a, monkeypatch, {"content": ""}, second)
    with pytest.raises(RuntimeError, match="stays as it was"):
        a.compact()
    assert a.messages == before and _filed(tmp_path) == []


def test_a_condensed_chat_that_is_emptied_is_named_by_its_next_message(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "fix the login")
    a.compact()
    del a.messages[1:]
    a.save_session()
    _chat(a, "write the docs")
    assert agent.chatdates.current(a)["title"] == "write the docs"


@pytest.mark.parametrize("sid", ['"../x"', "12", "null", '"²"', '"0012"'])
def test_a_record_with_a_wrong_id_is_repaired_when_it_is_read(tmp_path, monkeypatch, sid):
    a = _agent(tmp_path, monkeypatch)
    _chat(a, "cleared")
    record = tmp_path / "s.chat.json"
    record.write_text(f'{{"id": {sid}, "pr": "u", "title": 5}}')
    title = Chats(_agent(tmp_path, monkeypatch))._last()["title"]
    a = _agent(tmp_path, monkeypatch)
    assert title == "cleared" and a.load_session()
    assert json.loads(record.read_text()) == a.chat_record.view() and a.chat_record.view()["pr"] == "u"
    a.reset()   # New chat
    assert _agent(tmp_path, monkeypatch).load_session() == 0
    assert [c["title"] for c in a.list_sessions()] == ["cleared"]


BAD = {"id": "12", "title": 5, "jobs": [None, 3, {"n": "x"}, {"n": 4, "state": "running", "mid": []}], "saved": [None, "plan.md", {}],
       "pictures": [None, {}, {"file": 3}, {"file": "a.img", "mid": "m"}],
       "request": {"text": "fix it", "mid": {}, "asked": "x", "pr": 5, "added": [None, {}, {"id": [], "text": "x"}, {"id": "i", "text": "also this"}]}}


def test_wrong_entries_are_skipped_and_the_chat_opens(repo, tmp_path):  # noqa: F811
    (tmp_path / "s.json").write_text(json.dumps([{"role": "user", "content": "hi"}, {"role": "assistant", "content": "ok"}]))
    (tmp_path / "s.chat.json").write_text(json.dumps(BAD))
    h = Harness(repo, tmp_path)
    got = h.wait("restored")[0]["chat"]
    want = {"id": "12", "title": "", "jobs": [{"n": 4, "state": "stopped"}], "saved": ["plan.md"],
            "pictures": [{"file": "a.img", "mid": "m"}], "request": {"text": "fix it", "added": [{"id": "i", "text": "also this"}]}}
    assert {k: got[k] for k in want} == want
    assert json.loads((tmp_path / "s.chat.json").read_text()) == got    # so the next save finds this chat there
    h.main.chat_record.cut([{"mid": "x"}])
    _switch(h, {"type": "clear"})
    path = tmp_path / "s.history" / "12.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "chat": {**BAD, "request": {"text": 3}}}))
    _switch(h, {"type": "load_session", "id": "12"}, "restored")    # one from the history too
    got = h.events("restored")[-1]["chat"]
    assert got["jobs"] == want["jobs"] and got["request"] is None
    h.close()


def test_compact_is_refused_while_a_worker_runs(repo, tmp_path, monkeypatch):  # noqa: F811
    h = Harness(repo, tmp_path, block=True)
    monkeypatch.setattr(h.main, "chat", lambda *_a, **_k: {"content": "- did it"})
    _task_until_it_runs(h, "a.txt")
    said = list(h.main.messages)
    h.send({"type": "compact"})
    assert h.wait("note")[-1]["text"] == "A worker is running: stop it first."
    assert h.events("done") == [] and h.main.messages == said
    h.release.set()
    h.wait("done")
    h.send({"type": "compact"})
    assert h.wait("done", 2)[-1]["text"] == "- did it"
    h.close()


def test_the_terminal_does_not_send_compact_while_a_worker_ends(talk, monkeypatch):  # noqa: F811
    monkeypatch.setattr("mentat.rewind.running", lambda _: True)
    talk.inp.send_text("/compact\r")
    talk.shows("a worker is running: stop it first")
    talk.ask("next")    # the row is free, and nothing was sent before this
    assert [m["type"] for m in talk.got] == ["task"]
