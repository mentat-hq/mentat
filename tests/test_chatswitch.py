"""Leaving a chat leaves everything of it behind: the conductor's memory, the worktree, what was allowed "for this
chat", and a running worker's report."""
import io
import json
import time
from pathlib import Path

import pytest

from mentat import agent, rewind, worktree
from test_edit_message import Harness, repo  # noqa: F401 (fixture)


def _allow(a):
    a.ui.chat_rules.append({"kind": "prefix", "rule": "npm publish"})
    a.ssh.session_rules.append({"host": "h", "kind": "exact", "rule": "reboot"})
    a.access.session_ok.add(Path("/outside/file"))


def _allowed(a):
    return [*a.ui.chat_rules, *a.ssh.session_rules, *a.access.session_ok]


def _said(messages):
    return " ".join(str(m.get("content")) for m in messages[1:])


def _task(h, name):
    n = len(h.events("done"))
    h.send({"type": "task", "text": f"please write {name}"})
    h.wait("done", n + 1)


def _switch(h, msg, last="cleared"):
    n = len(h.events(last))
    h.send(msg)
    h.wait(last, n + 1)


def _two_chats(h):
    """An old chat (old.txt) in the history and the open one (new.txt). Returns both worktrees and the old id."""
    _task(h, "old.txt")
    old = h.orch.worktree
    _switch(h, {"type": "clear"})
    _task(h, "new.txt")
    return old, h.orch.worktree, h.main.list_sessions()[0]["id"]


def test_opening_an_old_chat_leaves_the_other_one_behind(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    old, new, sid = _two_chats(h)
    assert old.path != new.path
    _allow(h.main)
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    assert _allowed(h.main) == []
    assert "old.txt" in _said(h.orch.messages) and "new.txt" not in _said(h.orch.messages)
    assert h.orch.worktree.path == old.path  # its own worktree, so a follow-up sees its files
    # and back again: the chat just left still has its own
    _switch(h, {"type": "load_session", "id": h.main.list_sessions()[0]["id"]}, "restored")
    assert h.orch.worktree.path == new.path and "old.txt" not in _said(h.orch.messages)
    h.close()


def test_a_reloaded_window_keeps_the_opened_chats_worktree(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    old, _new, sid = _two_chats(h)
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    h.close()
    h = Harness(repo, tmp_path)
    h.wait("restored")
    h.close()
    assert h.orch.worktree.path == old.path and "new.txt" not in _said(h.orch.messages)


def test_a_condensed_chat_gets_its_worktree_back(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _old, new, sid = _two_chats(h)
    h.main.messages[1:] = [{"role": "user", "content": "Summary of earlier work: x"}]
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    _switch(h, {"type": "load_session", "id": h.main.list_sessions()[0]["id"]}, "restored")
    h.close()
    assert h.orch.worktree.path == new.path


@pytest.mark.parametrize("by", ["nobody", "a later chat"])
def test_a_chat_whose_worktree_is_gone_starts_a_fresh_one(repo, tmp_path, monkeypatch, by):  # noqa: F811
    h = Harness(repo, tmp_path)
    old, _new, sid = _two_chats(h)
    worktree.remove(old, delete_branch=True)
    if by == "a later chat":  # the same name again: not this chat's work
        monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:00:00Z")  # the same second would give the same commit
        _switch(h, {"type": "clear"})
        _task(h, "old.txt")
        assert h.orch.worktree.path == old.path
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    assert h.orch.worktree is None
    h.close()


def test_a_chat_that_cannot_be_opened_changes_nothing(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _old, new, _sid = _two_chats(h)
    _allow(h.main)
    _switch(h, {"type": "load_session", "id": "123"}, "error")
    assert len(_allowed(h.main)) == 3 and h.orch.worktree.path == new.path and "new.txt" in _said(h.orch.messages)
    h.close()


def test_ghost_chats_share_nothing_with_the_chats_around_them(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _old, _new, sid = _two_chats(h)
    ghost = {"type": "set_incognito", "on": True}
    for msg in (ghost, ghost, {"type": "clear"}, ghost, {"type": "set_incognito", "on": False}):
        _allow(h.main)
        _switch(h, msg, "incognito")
        assert _allowed(h.main) == [] and h.orch.worktree is None and len(h.orch.messages) == 1, msg
    _switch(h, ghost, "incognito")
    _task(h, "secret.txt")
    _allow(h.main)
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    h.close()
    assert _allowed(h.main) == [] and "secret.txt" not in _said(h.orch.messages) and not h.main.incognito
    assert not [f for f in tmp_path.rglob("*.json") if "secret.txt" in f.read_text()]


@pytest.mark.parametrize("ghost", [False, True])
def test_new_chat_during_a_run_stops_it_and_keeps_its_report_out(repo, tmp_path, ghost):  # noqa: F811
    h = Harness(repo, tmp_path, block=True)
    if ghost:
        _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    h.send({"type": "task", "text": "please write old.txt"})
    end = time.time() + 10
    while not (h.orch.worktree and (h.orch.worktree.path / "old.txt").exists()):
        assert time.time() < end
        time.sleep(0.02)
    wt = h.orch.worktree
    h.orch.pending_steer.append({"id": None, "text": "for the old chat"})
    _switch(h, {"type": "clear"})
    assert not h.orch.busy and not h.main.cancel.is_set()
    assert h.orch.worktree is None and h.orch.pending_steer == []
    assert _said(h.orch.messages) == "" and _said(h.main.messages) == ""
    assert (wt.path / "old.txt").exists()  # its edits stay
    h.close()
    filed = h.main.list_sessions()
    if ghost:
        assert filed == [] and not list(tmp_path.glob("logs/*"))
    else:
        saved = json.loads((tmp_path / "s.history" / f"{filed[0]['id']}.json").read_text())["messages"]
        assert "(stopped)" in saved[-1]["content"] and saved[-1]["worktree"]["path"] == str(wt.path)


def test_a_run_that_will_not_stop_keeps_its_chat(repo, tmp_path, monkeypatch):  # noqa: F811
    h = Harness(repo, tmp_path)
    _task(h, "a.txt")
    _allow(h.main)
    monkeypatch.setattr(rewind, "stop", lambda *a: False)
    for msg in ({"type": "clear"}, {"type": "set_incognito", "on": True}, {"type": "load_session", "id": "1"}):
        _switch(h, msg, "error")
        assert "a.txt" in str(h.events("restored")[-1]["messages"])
    h.close()
    assert len(_allowed(h.main)) == 3 and "a.txt" in _said(h.main.messages) and not h.main.incognito


def test_stop_waits_for_a_run_that_is_only_starting(tmp_path):
    """The worker thread runs before it says busy, and clears the Stop event first."""
    import threading
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), enable_mcp=False)

    class Orch:
        busy = False

    def run():
        time.sleep(0.1)
        a.cancel.clear()
        a.cancel.wait(5)

    o = Orch()
    o.bg_thread = threading.Thread(target=run, daemon=True)
    o.bg_thread.start()
    assert rewind.stop(o, a, timeout=3) and not o.bg_thread.is_alive()


def test_terminal_clear_and_resume(tmp_path, monkeypatch):
    a = agent.Agent(tmp_path, "m", ui=agent.TerminalUI(color=False), session_file=tmp_path / "s.json", enable_mcp=False)
    seen = []
    monkeypatch.setattr(a.ui, "info", lambda text: seen.append((text.split("(")[0].strip(), len(_allowed(a)))))

    def typed(*lines):
        seen.clear()
        _allow(a)
        monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(lines) + "\n"))
        agent.repl(a)
        return seen

    # nothing saved to resume: still the same chat, with what it allowed
    assert typed("/resume", "/clear") == [("no saved chat for this folder", 3), ("new conversation", 0)]
    (tmp_path / "s.json").write_text(json.dumps([{"role": "user", "content": "hi"}]))
    a.checkpoints = [(1, 0)]
    assert typed("/resume") == [("resumed the saved chat", 0)]
    assert a.checkpoints == [] and _said(a.messages) == "hi"
