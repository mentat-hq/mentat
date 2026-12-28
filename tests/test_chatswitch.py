"""Leaving a chat leaves everything of it behind: the conductor's memory, the worktree, what was allowed "for this
chat", and a running worker's report."""
import io
import json
import subprocess
import time
from pathlib import Path

import pytest

from mentat import agent, chatrecord, cli, plain, resume, rewind, ssh, worktree
from mentat.orchestrator import Orchestrator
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
    chat = h.events("restored")[-1]["chat"]  # the Overview lists the workers of this chat only
    assert chat["id"] == sid and [(j["state"], j["branch"]) for j in chat["jobs"]] == [("done", old.branch)]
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
    assert len(h.events("restored")[-1]["chat"]["jobs"]) == 1
    assert h.orch.worktree.path == old.path and "new.txt" not in _said(h.orch.messages)


def test_a_chat_filed_before_records_gets_its_worktree_back(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    old, _new, sid = _two_chats(h)
    f = tmp_path / "s.history" / f"{sid}.json"
    data = json.loads(f.read_text())
    data["messages"][-1]["worktree"] = data.pop("chat")["worktree"]
    f.write_text(json.dumps(data))
    _switch(h, {"type": "load_session", "id": sid}, "restored")
    h.close()
    assert h.orch.worktree.path == old.path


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


LEAVE = {"new chat": {"type": "clear"}, "ghost chat": {"type": "set_incognito", "on": True},
         "ghost off": {"type": "set_incognito", "on": False}, "a saved chat": {"type": "load_session"}}


@pytest.mark.parametrize("ghost", [False, True])
@pytest.mark.parametrize("way", LEAVE)
def test_a_running_worker_keeps_its_chat_open(repo, tmp_path, way, ghost):  # noqa: F811
    if way == "ghost off" and not ghost:
        pytest.skip("there is no ghost chat to leave")
    h = Harness(repo, tmp_path, block=True)
    _task_until_it_runs(h, "old.txt")
    h.send({"type": "cancel"})
    h.wait("cancelled")
    _switch(h, {"type": "clear"})
    if ghost:
        _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    _task_until_it_runs(h, "new.txt")
    _allow(h.main)
    wt, saved, seen = h.orch.worktree, h.main.list_sessions(), len(h.events())
    msg = {**LEAVE[way], **({"id": saved[0]["id"]} if way == "a saved chat" else {})}
    for tries in (1, 2):
        _switch(h, msg, "note")
        assert h.events("note")[-1]["text"] == "A worker is running: stop it first."
        assert h.orch.busy and not h.main.cancel.is_set() and h.orch.worktree is wt and h.main.incognito == ghost
        assert len({e["id"] for e in h.events("note")}) == tries  # each try is answered
    new = h.events()[seen:]
    assert len(_allowed(h.main)) == 3 and "new.txt" in _said(h.main.messages) and h.main.list_sessions() == saved
    assert not [e for e in new if e["type"] == "cleared" and not e.get("idle")]
    drawn = [e for e in new if e["type"] == "restored"]  # a panel that emptied itself gets the run back, now and later
    assert len(drawn) == (2 if way in ("new chat", "ghost chat") else 0)
    assert all("new.txt" in e["run"][0]["text"] for e in drawn) and h.main.ui.run_log.before is not None
    h.send({"type": "cancel"})  # stopped: now it can be left, also before the worker has wound down
    _switch(h, msg, "restored" if way == "a saved chat" else "cleared")
    assert len(h.events("note")) == 2 and not h.orch.busy and not h.main.cancel.is_set() and h.orch.pending_steer == []
    assert (h.orch.worktree is None or h.orch.worktree.path != wt.path)
    assert "new.txt" not in _said(h.orch.messages) + _said(h.main.messages)
    assert (wt.path / "new.txt").exists()  # its edits stay
    h.close()
    if ghost:
        assert not [f for f in tmp_path.rglob("*.json") if "new.txt" in f.read_text()]
        return
    filed = [json.loads(f.read_text()) for f in (tmp_path / "s.history").glob("*.json")]
    chat = next(c for c in filed if "new.txt" in str(c["messages"]))
    assert "(stopped)" in chat["messages"][-1]["content"] and chat["chat"]["worktree"]["path"] == str(wt.path)
    assert [j["state"] for j in chat["chat"]["jobs"]] == ["stopped"]


def _task_until_it_runs(h, name):
    h.send({"type": "task", "text": f"please write {name}"})
    end = time.time() + 10
    while not (h.orch.busy and h.orch.worktree and (h.orch.worktree.path / name).exists()):
        assert time.time() < end
        time.sleep(0.02)


def test_stop_waits_for_a_run_that_is_only_starting(tmp_path):
    """The worker thread runs before it says busy, and clears the Stop event first."""
    import threading
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))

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


GHOST = {"type": "set_incognito", "on": True}
WAYS_OUT = {"open a saved chat": "load_session", "new chat": {"type": "clear"}, "another ghost chat": GHOST,
            "ghost off": {"type": "set_incognito", "on": False}, "close the window": None}


@pytest.mark.parametrize("way", WAYS_OUT)
def test_nothing_of_a_ghost_chat_is_kept(repo, tmp_path, monkeypatch, way):  # noqa: F811
    """A marker typed in a ghost chat is in no file, no git name and nothing a later chat sends the model."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    h = Harness(repo, tmp_path)
    _two_chats(h)
    _switch(h, GHOST, "incognito")
    _task(h, "ghost.txt because of zanzibar")
    assert "zanzibar" in _said(h.orch.messages) and h.orch.worktree.branch == "mentat/ghost-chat"
    assert "zanzibar" in h.events("checkpoint")[-1]["label"]  # the open panel still names the step
    msg = WAYS_OUT[way]
    if msg is None:
        h.close()
        h = Harness(repo, tmp_path)  # a new window: a new agent on the same files
    elif msg == "load_session":
        _switch(h, {"type": msg, "id": h.main.list_sessions()[0]["id"]}, "restored")
    else:
        _switch(h, msg, "incognito")
    sent = []
    real = h.orch._chat_fn
    h.orch._chat_fn = lambda *a, **k: (sent.append(repr((a, k))), real(*a, **k))[1]
    h.briefs.clear()
    _task(h, "next.txt")
    h.close()
    ghost_again = way == "another ghost chat"
    assert h.orch.ghost == h.main.ws.ghost == ghost_again  # a later normal chat saves as usual
    assert ("ghost" in h.orch.worktree.branch) == ghost_again
    assert sent and h.briefs and "zanzibar" not in " ".join(sent + h.briefs)
    assert not [f for f in tmp_path.rglob("*") if "zanzibar" in f.name
                or (f.is_file() and b"zanzibar" in f.read_bytes())]
    git = subprocess.run(["git", "log", "--all", "--format=%D %B"], cwd=repo, capture_output=True, text=True).stdout
    assert "ghost chat" in git and "zanzibar" not in git  # its edits stay, on a branch that doesn't say why


def _branch(root):
    return subprocess.run(["git", "branch", "--show-current"], cwd=root, capture_output=True, text=True).stdout.strip()


@pytest.mark.parametrize("how", ["single agent", "started as a ghost", "worker without a worktree"])
def test_a_ghost_chats_branch_does_not_quote_it(repo, monkeypatch, how):  # noqa: F811
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    ui = agent.JsonUI(out=io.StringIO())
    a = agent.Agent(repo, "m", ui=ui, incognito=how == "started as a ghost")
    if how == "single agent":
        a.set_incognito(True)
    if how == "worker without a worktree":
        orch = Orchestrator(repo, "m", ui=ui)
        orch.ghost = True
        a = orch._spawn_worker()
    a.ws.task_hint = "please hide zanzibar"
    assert a.ws.ensure_branch()[0] and _branch(repo) == "mentat/ghost-chat"


@pytest.mark.parametrize("slim", ["0", "1"])
def test_a_ghost_chats_worker_saves_no_notes_or_traces(tmp_path, monkeypatch, slim):
    monkeypatch.setenv("MENTAT_SLIM_TOOLS", slim)
    saved = []
    monkeypatch.setattr(agent.trace_mod, "save", lambda rec, incognito=False: saved.append(incognito))
    orch = Orchestrator(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    names = [t["function"]["name"] for t in orch._spawn_worker().tools()]
    orch.ghost = True
    w = orch._spawn_worker()
    assert [t["function"]["name"] for t in w.tools()] == names  # the same prompt in both
    assert w.context_tool("note", {"text": "zanzibar"}).startswith("not saved")
    w.trace = agent.trace_mod.Trace("m", "worker", context=1000)
    w._finish_trace("done")
    assert saved == [True] and not list(tmp_path.rglob("*zanzibar*"))


@pytest.mark.parametrize("how", ["single agent", "started as a ghost", "worker"])
def test_a_ghost_chat_does_not_save_ssh_users(tmp_path, monkeypatch, how):
    store = tmp_path / "ssh_users.json"
    monkeypatch.setattr(ssh, "DEFAULT_SSH_USERS_PATH", store)
    monkeypatch.setattr(ssh, "parse_ssh_config", lambda *a: [])
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake_ssh = bindir / "ssh"
    fake_ssh.write_text("#!/bin/sh\nexit 0\n")
    fake_ssh.chmod(0o755)
    ui = agent.JsonUI(out=io.StringIO())
    ui.approve_command = lambda cmd: True
    if how == "worker":
        orch = Orchestrator(tmp_path, "m", ui=ui)
        orch.ghost = True
        a = orch._spawn_worker()
    else:
        a = agent.Agent(tmp_path, "m", ui=ui, incognito=how == "started as a ghost")
        if how == "single agent":
            a.set_incognito(True)
    a.ws.check_env["PATH"] = str(bindir)
    assert a.ws.run_command("ssh ghostuser@secret-box.lan uptime").startswith("exit code 0")
    assert not store.exists()
    later = agent.Agent(tmp_path, "m", ui=ui)
    assert "ghostuser" not in later.messages[0]["content"] and "secret-box.lan" not in later.messages[0]["content"]
    # A normal chat still remembers SSH users for later chats.
    later.ws.check_env["PATH"] = str(bindir)
    assert later.ws.run_command("ssh realuser@normal-box.lan uptime").startswith("exit code 0")
    assert ssh.load_ssh_users(store) == {"normal-box.lan": ["realuser"]}
    after = agent.Agent(tmp_path, "m", ui=ui)
    assert "normal-box.lan=realuser" in after.messages[0]["content"]
    if how != "worker":  # out of the ghost chat, the same agent remembers again
        a.set_incognito(False)
        assert a.ws.run_command("ssh backuser@back-box.lan uptime").startswith("exit code 0")
        assert ssh.load_ssh_users(store)["back-box.lan"] == ["backuser"]


@pytest.mark.parametrize("flags", [["--json"], ["--json", "--incognito"], ["--once", "hi"], ["--once", "--incognito", "hi"]])
def test_starting_with_incognito_tells_the_conductor(tmp_path, monkeypatch, flags):
    seen = []
    monkeypatch.setattr(cli.engine, "start", lambda: None)
    monkeypatch.setattr(cli.agent, "json_repl", lambda a, orchestrator: seen.append(orchestrator.ghost) or 0)
    monkeypatch.setattr(Orchestrator, "run", lambda self, task: seen.append(self.ghost) or "")
    args = cli.build_parser().parse_args(["agent", "--dir", str(tmp_path), "--orchestrator", *flags])
    assert cli.cmd_agent(args) == 0 and seen == ["--incognito" in flags]


@pytest.mark.parametrize("flags", [["--json"], ["--once", "hi"]])
def test_the_orchestrators_workers_start_in_the_mode_given(tmp_path, monkeypatch, flags):
    seen = []
    note = lambda orch: seen.append((orch.ui.hands_off, orch.ui.auto_edit, orch.plan_only))  # noqa: E731
    monkeypatch.setattr(cli.engine, "start", lambda: None)
    monkeypatch.setattr(cli.agent, "json_repl", lambda a, orchestrator: note(orchestrator) or 0)
    monkeypatch.setattr(Orchestrator, "run", lambda self, task: note(self) or "")
    args = cli.build_parser().parse_args(["agent", "--dir", str(tmp_path), "--orchestrator", "--hands-off", str(tmp_path), *flags])
    assert cli.cmd_agent(args) == 0 and seen == [([tmp_path.resolve()], True, False)]


@pytest.mark.parametrize("where", ["terminal", "panel"])
def test_starting_with_incognito_keeps_the_saved_chat(tmp_path, monkeypatch, where):
    f = tmp_path / "s.json"
    f.write_text(json.dumps([{"role": "user", "content": "my saved chat"}]))
    out = io.StringIO()
    ui = agent.TerminalUI(color=False) if where == "terminal" else agent.JsonUI(out=out)
    a = agent.Agent(tmp_path, "m", ui=ui, session_file=f, incognito=True)
    if where == "terminal":
        monkeypatch.setattr("sys.stdin", io.StringIO("/clear\n"))
        plain.repl(a)
        assert a.incognito and "my saved chat" in f.read_text()
        return
    agent.json_repl(a, inp=io.StringIO('{"type":"set_incognito","on":true}\n'))
    assert "my saved chat" not in out.getvalue() and "my saved chat" in f.read_text()
    ms = f.stat().st_mtime_ns // 1_000_000
    agent.json_repl(a, inp=io.StringIO('{"type":"clear"}\n'))
    assert [c["title"] for c in a.list_sessions()] == ["my saved chat"] and a.list_sessions()[0]["id"] == str(ms)  # its own date
    assert not f.exists() and len(a.messages) == 1


def test_terminal_clear_and_resume(tmp_path, monkeypatch):
    a = agent.Agent(tmp_path, "m", ui=agent.TerminalUI(color=False), session_file=tmp_path / "s.json")
    seen = []
    monkeypatch.setattr(a.ui, "info", lambda text: seen.append((text.split("(")[0].strip(), len(_allowed(a)))))

    def typed(*lines):
        seen.clear()
        _allow(a)
        monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(lines) + "\n"))
        plain.repl(a)
        return seen

    # nothing saved to resume: still the same chat, with what it allowed
    assert typed("/resume", "/clear") == [("no saved chat for this folder", 3), ("new conversation", 0)]
    (tmp_path / "s.json").write_text(json.dumps([{"role": "user", "content": "hi"}]))
    a.checkpoints = [(1, 0)]
    assert typed("/resume") == [("resumed: hi", 0)]
    assert a.checkpoints == [] and _said(a.messages) == "hi"


def test_a_deleted_chat_takes_its_workers_transcripts_along(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    logs = h.orch.transcript_dir = agent.worker_log_dir(h.main.session_file)
    _old, _new, sid = _two_chats(h)
    text = lambda: " ".join(f.read_text() for f in logs.glob("*.json"))  # noqa: E731
    assert "old.txt" in text() and "new.txt" in text()
    assert "new.txt" in agent.latest_worker_log(logs, chatrecord.logs_of(h.main.chat_record.data)).read_text()
    assert h.main.delete_sessions([sid]) == 1
    assert "old.txt" not in text() and "new.txt" in text()
    (logs / "stray.json").write_text("{}")
    h.main.clear_history()
    assert "new.txt" in text() and not (logs / "stray.json").exists()   # the open chat keeps its own
    h.close()


def test_deleting_a_chat_keeps_the_transcripts_that_another_chat_names(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    logs = h.orch.transcript_dir = agent.worker_log_dir(h.main.session_file)
    _old, _new, sid = _two_chats(h)
    filed = h.main._history_dir() / f"{sid}.json"
    (names,) = [chatrecord.logs_of(json.loads(filed.read_text())["chat"])]
    copy = filed.with_name("123.json")
    copy.write_text(filed.read_text())   # as condensing leaves it
    assert names and h.main.delete_sessions([sid, sid]) == 1 and all((logs / n).exists() for n in names)
    assert h.main.delete_sessions(["123"]) == 1 and not any((logs / n).exists() for n in names)
    h.close()


def test_the_names_of_transcripts_in_a_saved_chat_stay_in_their_folder(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _two_chats(h)
    folder = h.main._history_dir()
    kept = folder.parent / "kept.json"
    kept.write_text("{}")
    for jobs in ([{"n": 1, "logs": ["../kept.json", str(kept), 3, "a.json"]}], [{"n": 4, "state": "stopped"}], "x", [3], None):
        (folder / "123.json").write_text(json.dumps({"chat": {"jobs": jobs}, "messages": []}))
        assert h.main.delete_sessions(["123"]) == 1 and kept.exists()
    (folder / "123.json").write_text("[]")
    assert h.main.delete_sessions(["123", "../kept"]) == 1 and kept.exists()
    h.close()


def test_a_file_that_mentat_did_not_name_is_no_chat(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _old, _new, sid = _two_chats(h)
    chat = h.main._history_dir() / f"{sid}.json"
    for name in ("0" + sid, "notes", "-1", "\u0661"):
        (chat.parent / f"{name}.json").write_text(chat.read_text())
        assert [c["id"] for c in h.main.list_sessions()] == [sid] and h.main.filed_chat(name) is None
    h.close()


def test_a_ghost_chat_stays_when_the_chat_to_open_is_not_there(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    _task(h, "secret.txt")
    _switch(h, {"type": "load_session", "id": "123"}, "error")
    assert h.main.incognito and "secret.txt" in _said(h.main.messages)
    h.close()


def test_the_conductor_keeps_nothing_of_the_chat_it_left(tmp_path):
    orch = Orchestrator(tmp_path, "m")
    before = {k: v for k, v in vars(orch).items() if isinstance(v, (list, str, tuple, type(None)))}
    for k in ("issues_read", "_edit_reverts", "_undo_all", "actions", "last_plan", "last_worker_log", "asked", "_request_images", "_request"):
        setattr(orch, k, ["made up"])
    orch.clear()
    assert {k: getattr(orch, k) for k in before} == before


def test_the_terminal_keeps_a_ghost_chat_when_the_chat_to_open_is_gone(repo, tmp_path):  # noqa: F811
    h = Harness(repo, tmp_path)
    _switch(h, {"type": "set_incognito", "on": True}, "incognito")
    _task(h, "secret.txt")
    assert not resume.Chats(h.main, h.orch).open("123")
    assert h.main.incognito and "secret.txt" in _said(h.main.messages)
    h.close()
