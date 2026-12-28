"""One record per chat: its id, worktree, jobs, pull request, saved items and pictures stay with it."""
import base64
import json
import os

import pytest

from mentat import agent, chatrecord
from test_agent import FakeUI, _chat
from test_chatswitch import _switch, _task
from test_edit_message import Harness, repo  # noqa: F401 (fixture)

PNG = base64.b64encode(b"\x89PNG one").decode()
PR = "https://github.com/a/b/pull/7"


def _now(h):
    _switch(h, {"type": "list_sessions"}, "sessions")
    return h.events("sessions")[-1]["current"]


def test_a_chat_gets_its_own_things_back(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    h.send({"type": "task", "text": "please write a.txt", "mid": "m1", "images": [PNG]})
    h.wait("done")
    h.main.on_saved("plan.md")
    a = _now(h)
    assert a["worktree"]["path"] == str(h.orch.worktree.path) and a["saved"] == ["plan.md"]
    job = a["jobs"][0]
    assert (job["state"], job["mid"], job["branch"]) == ("done", "m1", h.orch.worktree.branch)
    assert job["ended"] >= job["started"] > 0
    assert [p["mid"] for p in a["pictures"]] == ["m1"] and (tmp_path / "images" / a["pictures"][0]["file"]).is_file()

    _switch(h, {"type": "clear"})
    assert _now(h) is None
    _task(h, "b.txt")
    b = _now(h)
    assert b["id"] != a["id"] and [j["title"] for j in b["jobs"]] != [job["title"]]
    assert b["saved"] == b["pictures"] == [] and b["worktree"]["path"] != a["worktree"]["path"]

    for _ in range(2):  # the id is the same every time the chat is opened
        _switch(h, {"type": "load_session", "id": a["id"]}, "restored")
        back = _now(h)
        assert back == {**a, "worktree": back["worktree"]} and back["worktree"]["path"] == a["worktree"]["path"]
        _switch(h, {"type": "load_session", "id": b["id"]}, "restored")
        assert _now(h)["jobs"] == b["jobs"]
    h.close()
    h = Harness(repo, tmp_path)  # a reloaded window
    h.wait("restored")
    assert _now(h)["id"] == b["id"]
    _task(h, "c.txt")
    assert [j["n"] for j in _now(h)["jobs"]] == [b["jobs"][0]["n"], b["jobs"][0]["n"] + 1]  # no number twice
    h.close()


def test_a_ghost_chats_record_is_never_on_disk(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    h.send({"type": "task", "text": "please write zanzibar.txt", "mid": "m1", "images": [PNG]})
    h.wait("done")
    h.main.on_saved("zanzibar.md")
    assert h.main.chat_record.data["jobs"] and _now(h) is None
    ghost = h.main.chat_record.data["id"]
    _switch(h, {"type": "clear"})
    h.close()
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and "repo" not in p.parts
                and (b"zanzibar" in p.read_bytes() or ghost.encode() in p.read_bytes())]
    assert not (tmp_path / "images").exists() and not (tmp_path / "s.chat.json").exists()


def test_taking_a_message_back_takes_its_job_and_picture(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    for n, name in enumerate(("f1.txt", "f2.txt"), 1):
        h.send({"type": "task", "text": f"please write {name}", "mid": f"m{n}",
                "images": [base64.b64encode(name.encode()).decode()]})
        h.wait("done", n)
    _switch(h, {"type": "edit_message", "mid": "m2", "text": "x"}, "rewound")
    now = _now(h)
    h.close()
    assert [j["mid"] for j in now["jobs"]] == [p["mid"] for p in now["pictures"]] == ["m1"]
    assert json.loads((tmp_path / "s.chat.json").read_text())["jobs"] == now["jobs"]


def _agent(tmp_path):
    return agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "s.json")


def test_two_windows_do_not_overwrite_each_others_chat(tmp_path):
    a, b = _agent(tmp_path), _agent(tmp_path)
    _chat(a, "in the panel")
    a.chat_record.pr(PR)
    _chat(b, "in the terminal")
    assert [s["title"] for s in b.list_sessions()] == ["in the panel"]
    b.load_history_session(b.list_sessions()[0]["id"])
    assert b.chat_record.data["pr"] == PR and [s["title"] for s in b.list_sessions()] == ["in the terminal"]
    c = _agent(tmp_path)
    c.reset()  # a new chat in a window that never opened the saved one leaves it alone
    assert c.load_session() and c.chat_record.data["pr"] == PR


def test_one_chat_open_in_two_windows_becomes_two(tmp_path):
    a, b = _agent(tmp_path), _agent(tmp_path)
    _chat(a, "shared")
    b.load_session()
    for w, text in ((b, "more in b"), (a, "more in a"), (b, "again b"), (a, "again a")):
        _chat(w, text)
    assert a.chat_record.data["id"] != b.chat_record.data["id"] and len(a.list_sessions()) == 1
    a.reset()
    said = [json.loads(f.read_text())["messages"] for f in (tmp_path / "s.history").glob("*.json")]
    texts = sorted(" ".join(m["content"] for m in ms if m["role"] == "user") for ms in said)
    assert texts == ["shared more in a again a", "shared more in b again b"]


def _kept(tmp_path):
    """What the person said in every chat that is left in a file, with its pull request."""
    files = [json.loads(f.read_text()) for f in (tmp_path / "s.history").glob("*.json")]
    if (tmp_path / "s.json").is_file():
        files.append({"messages": json.loads((tmp_path / "s.json").read_text()),
                      "chat": json.loads((tmp_path / "s.chat.json").read_text())})
    return sorted((" ".join(m["content"] for m in f["messages"] if m["role"] == "user"), f["chat"]["pr"]) for f in files)


@pytest.mark.parametrize("leave", ["new chat", "old chat"])
def test_leaving_a_chat_keeps_what_another_window_added(tmp_path, leave):
    a = _agent(tmp_path)
    _chat(a, "old")
    a.reset()
    old = a.list_sessions()[0]["id"]
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    _chat(b, "more in b")
    b.chat_record.pr(PR)
    a.reset() if leave == "new chat" else a.load_history_session(old)
    assert _kept(tmp_path) == [("old", ""), ("shared", ""), ("shared more in b", PR)]
    _chat(a, "next")
    assert sorted(s["title"] for s in a.list_sessions()) == ["old", "shared", "shared"][leave == "old chat":]
    b.reset()
    texts = [t for t, _ in _kept(tmp_path)]
    assert ("shared more in b", PR) in _kept(tmp_path) and len(texts) == 4 - (leave == "old chat")


def test_leaving_a_chat_keeps_a_pull_request_another_window_opened(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    b.chat_record.pr(PR)  # in the middle of a run: no message yet
    a.chat_record.worktree(None)  # New chat notes the worktree before it files the chat
    a.reset()
    assert ("shared", PR) in _kept(tmp_path)


def test_an_older_copy_never_replaces_a_newer_one_in_the_history(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    a.reset()
    b.reset()
    assert _kept(tmp_path) == [("shared", "")]  # the same chat, once
    sid = a.list_sessions()[0]["id"]
    a.load_history_session(sid)
    b.load_session()
    _chat(a, "more in a")
    a.reset()
    b.reset()
    assert _kept(tmp_path) == [("shared", ""), ("shared more in a", "")]


def test_opening_a_chat_that_another_window_goes_on_with(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    a.reset()
    _chat(b, "more in b")
    a.load_history_session(b.chat_record.data["id"])
    assert _kept(tmp_path) == [("shared", ""), ("shared more in b", "")]


def test_a_touched_file_is_no_other_version(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "one")
    os.utime(a.session_file, (1, 1))
    _chat(a, "two")
    os.utime(a.session_file, (1, 1))
    a.reset()
    assert _kept(tmp_path) == [("one two", "")]


def test_a_half_written_file_is_not_deleted(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    _chat(b, "more in b")
    b.chat_record.pr(PR)
    half = b.session_file.read_text()[:-20]
    b.session_file.write_text(half)
    a.chat_record.saved("note")
    a.reset()
    assert b.session_file.read_text() == half
    assert json.loads(b.session_file.with_suffix(".chat.json").read_text())["pr"] == PR


def test_only_opening_a_chat_in_a_second_window_does_not_split_it(tmp_path):
    a = _agent(tmp_path)
    _chat(a, "shared")
    b = _agent(tmp_path)
    b.load_session()
    b.chat_record.worktree(None)
    _chat(a, "more")
    assert a.list_sessions() == [] and _kept(tmp_path) == [("shared more", "")]


def test_condensing_keeps_the_chat_and_files_a_copy(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    _chat(a, "long work")
    a.chat_record.pr(PR)
    mine = a.chat_record.view()
    monkeypatch.setattr(a, "chat", lambda *_a, **_k: {"content": "short"})
    a.compact()
    assert a.chat_record.view() == mine == json.loads((tmp_path / "s.chat.json").read_text())
    assert [(s["title"], s["id"] != mine["id"]) for s in a.list_sessions()] == [("long work", True)]


def test_a_chat_remembers_the_project_files_it_worked_with(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _task(h, "sub/b.txt")
    h.orch._spawn_worker().on_touched("sub/b.txt")  # a worker reports to the chat it works for
    a = _now(h)
    assert a["files"] == ["sub/b.txt"]
    assert [e["path"] for e in h.events("touched")] == ["sub/b.txt"]
    _switch(h, {"type": "clear"})
    _task(h, "c.txt")
    assert _now(h)["files"] == []
    _switch(h, {"type": "load_session", "id": a["id"]}, "restored")
    assert h.events("restored")[-1]["chat"]["files"] == ["sub/b.txt"]
    h.close()


def test_a_run_puts_the_files_it_read_in_the_record(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "calc.py").write_text("x = 1\n")
    a = agent.Agent(root, "m", ui=FakeUI(), session_file=tmp_path / "s.json")
    a.set_incognito(True)
    replies = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "calc.py"}}}]},
               {"role": "assistant", "content": "x is 1."}]
    a.chat = lambda: replies.pop(0)
    a.run("what is x in calc.py?")
    assert a.chat_record.view()["files"] == ["calc.py"] and not list(tmp_path.glob("s*"))  # a ghost chat's stays in memory


def test_only_files_that_were_really_read_or_changed_count(tmp_path, monkeypatch):
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("x = 1\n")
    (tmp_path / "out.py").write_text("x = 1\n")
    a = agent.Agent(root, "m", ui=FakeUI(), session_file=tmp_path / "s.json")
    for tool, path, result, ran in [("read_file", "src/none.py", "1: x", True), ("read_file", "src/a.py", "error: no", True),
                                    ("read_file", "src/a.py", "Already read", False), ("read_file", "../out.py", "1: x", True),
                                    ("outline", "src", "a.py", True), ("search", "src/a.py", "1: x", True),
                                    ("write_file", "src/a.py", "NOT WRITTEN: big", True), ("read_file", None, "1: x", True)]:
        chatrecord.touch(a, tool, {"path": path}, result, ran)
        assert a.chat_record.view()["files"] == []
    chatrecord.touch(a, "read_file", {"path": str(root / "src" / "a.py")}, "1: x = 1", True)
    chatrecord.touch(a, "replace_lines", {"path": "src/../src/a.py"}, "edited", True)
    assert a.chat_record.view()["files"] == ["src/a.py"]
    (root / "a.py").write_text("")
    (root / "lib").mkdir()
    (root / "lib" / "a.py").write_text("")
    chatrecord.touch(a, "read_file", {"path": "lib/a.py"}, "1:", True)
    assert a.chat_record.view()["files"] == ["src/a.py", "a.py", "lib/a.py"]  # a.py alone may mean the one at the top
    monkeypatch.setattr(chatrecord, "MAX_FILES", 2)
    for name in "bc":
        a.chat_record.touched(name)
    assert a.chat_record.view()["files"] == ["b", "c"]


@pytest.mark.parametrize("record", [None, "[]", "not json", '{"id": "../x", "jobs": 3, "worktree": "x"}',
                                    '{"id": "12", "files": [3, "/etc/a.py", "../a.py", "a/../b.py", "", "\\u0000/a.py"], "jobs": [{"n": 4, "state": "running"}]}'])
def test_an_old_or_broken_record_still_opens(tmp_path, record):
    (tmp_path / "s.json").write_text(json.dumps([{"role": "user", "content": "hi"}]))
    if record:
        (tmp_path / "s.chat.json").write_text(record)
    a = _agent(tmp_path)
    assert a.load_session() == 1
    got = a.chat_record.view()
    assert got["id"].isdigit() and got["worktree"] is None and got["files"] == []
    assert got["jobs"] == ([{"n": 4, "state": "stopped"}] if record and "running" in record else [])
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
