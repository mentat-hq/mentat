"""A chart made in the Chart Builder is kept in its chat (src/mentat/chartchip.py), and no model reads it."""
import json

import pytest
from test_agent import FakeUI
from test_webhost import host, passed  # noqa: F401  (host: a fixture)

from mentat import agent, badcalls, chartbuild, chartchip, llamacpp, rewind, webfiles

CHART = {"path": "t.csv", "what": {"chart": "bar", "x": "press"}, "head": "Rows by press.", "made": True}


@pytest.fixture
def chat(tmp_path):
    return agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json")


def make(a, **more):
    said: list[dict] = []
    a.ui.emit = said.append
    chartbuild.start(a.ui, a, None, {"type": "chart_made", "chart": CHART | more})
    return said


def again(a, tmp_path):
    b = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json")
    b.load_session()
    return b._visible_messages()


def drawn(messages):
    return [m["content"] or m["charts"][0]["what"]["x"] for m in messages]


def test_it_follows_the_last_message_and_is_there_after_a_restart(chat, tmp_path):
    chat.messages += [{"role": "user", "content": "hi", "mid": "1"}, {"role": "assistant", "content": "Hello."}, {"role": "tool", "content": "x"}]
    [note] = make(chat)
    assert note["type"] == "note" and note["charts"] == [CHART] and make(chat) == []  # the same one again
    chat.messages.append({"role": "user", "content": "more", "mid": "2"})
    chat.save_session()
    assert drawn(chat._visible_messages()) == drawn(again(chat, tmp_path)) == ["hi", "Hello.", "press", "more"]
    sent = json.dumps(llamacpp.request({"model": "m", "messages": chat.messages, "options": {}}))
    assert "Rows by press" not in sent and "t.csv" not in sent


def test_in_an_empty_chat_it_stays_above_the_first_message(chat, tmp_path):
    make(chat)
    assert drawn(chat._visible_messages()) == ["press"] and again(chat, tmp_path) == []
    chat.messages.append({"role": "user", "content": "hi", "mid": "1"})
    chat.save_session()
    make(chat, what={"chart": "bar", "x": "dryer"})
    assert drawn(chat._visible_messages()) == drawn(again(chat, tmp_path)) == ["press", "hi", "dryer"]


def test_another_chat_does_not_get_it(chat):
    make(chat)
    chat.chat_record.data["id"] = "77"
    chat.messages.append({"role": "user", "content": "hi", "mid": "1"})
    chat.save_session()
    assert drawn(chat._visible_messages()) == ["hi"]


def test_a_runs_own_state_from_before_it_is_no_chart(chat):
    """orchestrator.py keeps the unsaved files of a run as `before` on its message."""
    make(chat)
    chat.messages.append({"role": "user", "content": "hi", "mid": "1", "cp": "a", "cp_end": "b", "before": {"": "c"}})
    chat.save_session()
    assert drawn(chat._visible_messages()) == ["press", "hi"] and chat.messages[1]["before"] == {"": "c"}


def test_the_first_message_sent_anew_keeps_what_was_made_before_it(chat, tmp_path):
    make(chat)
    chat.messages += [{"role": "user", "content": "hi", "mid": "1"}, {"role": "assistant", "content": "Hello."}]
    chat.save_session()
    for back in (lambda: rewind.rewind(chat, None, 1, "keep"), chat.rollback_turn):
        chat.checkpoints = [(1, 0)]
        back()
        assert drawn(chat._visible_messages()) == ["press"]
        chat.messages.append({"role": "user", "content": "hey", "mid": "2"})
        chat.save_session()
        assert drawn(chat._visible_messages()) == drawn(again(chat, tmp_path)) == ["press", "hey"]


def test_one_made_while_the_chat_is_condensed_stays(chat, tmp_path, monkeypatch):
    chat.messages += [{"role": "user", "content": "hi", "mid": "1"}, {"role": "assistant", "content": "Hello."}]
    monkeypatch.setattr(badcalls, "summary", lambda a: bool(make(a)) and {"content": "- did things"})
    chat.compact()
    assert drawn(chat._visible_messages())[-1] == drawn(again(chat, tmp_path))[-1] == "press"


def test_a_full_disk_does_not_end_the_thread_that_hears_the_page(chat, monkeypatch):
    chat.messages.append({"role": "user", "content": "hi", "mid": "1"})

    def full():
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(chat, "save_session", full)
    assert len(make(chat)) == 1 and drawn(chat._visible_messages()) == ["hi", "press"]


def test_only_what_a_chart_has_comes_from_the_page(host):  # noqa: F811
    asked = {"type": "chart_made", "chart": CHART}
    assert passed(host, {"type": "chart_made", "chart": CHART | {"x": 1, "step": 3}}) == [asked]
    for wrong in (None, {}, CHART | {"path": ""}, CHART | {"what": {}}, CHART | {"head": "x" * chartchip.LONGEST}):
        assert passed(host, {"type": "chart_made", "chart": wrong}) == []


def test_a_data_file_says_that_it_can_be_charted():
    got: list[dict] = []
    files = webfiles.Files.__new__(webfiles.Files)
    files.host = type("Host", (), {"publish": staticmethod(got.append)})
    files._file = lambda path: {"text": ""}
    for name in ("a.csv", "B.PARQUET", "a.txt"):
        files.handle({"type": "file", "path": name})
    assert [m.get("chart", False) for m in got] == [True, True, False]


def test_an_unchanged_file_opens_without_warning_and_odd_rows_mark_changes(tmp_path, monkeypatch, duckdb):
    import os
    from test_chartpage import UI
    from mentat import chartpage
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    f = tmp_path / "odd.csv"
    f.write_text("code,group,v\n007,d1,37.77491\n008,D1,\n009,d1,37.77491\n")
    built = chartbuild.built(f, {"at": {"x": "group"}})
    asked = chartchip.asked({"type": "chart_made", "chart": {"path": "odd.csv", "what": built["what"], "head": built["title"], "made": True}})
    a = agent.Agent(tmp_path, "m", UI(), session_file=tmp_path / "s.json")
    a.messages.append({"role": "user", "content": "hi", "mid": "1"})
    chartbuild.start(a.ui, a, None, asked)
    chartbuild.start(a.ui, a, None, asked)
    [saved] = a._visible_messages()[-1]["charts"]
    os.utime(f, ns=(1, 1))  # as git does
    chartbuild.start(a.ui, a, None, asked)
    assert a._visible_messages()[-1]["charts"] == [saved] and len([m for m in a._visible_messages() if m.get("charts")]) == 1
    a.ui.sent.clear()
    chartpage.message(a.ui, a, None, {"id": "p-1", **saved})
    assert a.ui.sent[-1]["changed"] is False and a.ui.sent[-1]["title"] == saved["head"]
    f.write_text("code,group,v\n007,d1,37.77491\n")
    a.ui.sent.clear()
    chartpage.message(a.ui, a, None, {"id": "p-2", **saved})
    assert a.ui.sent[-1]["changed"] is True
