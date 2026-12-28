"""Edit a sent message: the chat and the conductor's memory drop that turn and everything after it, the worker
worktree goes back to the code as it was when the message was sent, and a running worker is stopped first.
Rolling back over changes mentat didn't make asks first (edit_confirm)."""
import io
import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from mentat import agent, rewind, worktree
from mentat.orchestrator import Orchestrator


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.name", "t")
    _git(r, "config", "user.email", "t@t")
    (r / "a.py").write_text("x = 1\n")
    _git(r, "add", "a.py")
    _git(r, "commit", "-q", "-m", "init")
    return r


def _dispatch(*a, **k):
    return {"message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


class UI(agent.JsonUI):
    def check_diagnostics(self, path):
        return []


class Harness:
    """json_repl on a pipe with an orchestrator whose workers each write the file named in the request."""

    def __init__(self, repo, tmp_path, block=False):
        rfd, wfd = os.pipe()
        self.inp, self.feed = os.fdopen(rfd, "r"), os.fdopen(wfd, "w")
        self.out = io.StringIO()
        ui = UI(inp=self.inp, out=self.out, auto_edit=True)
        self.main = agent.Agent(repo, "m", ui)
        self.main.session_file = tmp_path / "s.json"
        self.briefs, self.release = [], threading.Event()
        h = self

        class W:
            def __init__(self, root, model, ui=None, **kw):
                self.ws = agent.Workspace(Path(root), ui)
                self.ws.task_hint = "write files"
                self.actions = []
                self.cancel = threading.Event()
                self.was_cancelled = False

            def run(self, brief, images=None):
                h.briefs.append(brief)
                name = brief.split("write ")[-1].split()[0].strip(".")
                self.ws.write_file(name, "x\n")
                while block and not h.release.is_set():
                    if self.cancel.is_set():
                        self.was_cancelled = True
                        return "(stopped)"
                    time.sleep(0.02)
                return f"Done: wrote {name}"

        self.orch = Orchestrator(repo, "m", ui=ui, worker_factory=W, chat_fn=_dispatch,
                                 worktrees=True, transcript_dir=tmp_path / "logs")
        self.th = threading.Thread(target=agent.json_repl, args=(self.main,),
                                   kwargs={"inp": self.inp, "orchestrator": self.orch}, daemon=True)
        self.th.start()

    def send(self, msg):
        self.feed.write(json.dumps(msg) + "\n")
        self.feed.flush()

    def events(self, kind=None):
        evs = [json.loads(x) for x in self.out.getvalue().splitlines() if x.strip()]
        return [e for e in evs if kind is None or e["type"] == kind]

    def wait(self, kind, n=1, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if len(self.events(kind)) >= n:
                return self.events(kind)
            time.sleep(0.02)
        raise AssertionError(f"no {kind} event: {self.events()}")

    def close(self):
        self.send({"type": "quit"})
        self.th.join(5)


def _two_turns(h):
    h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
    h.wait("done", 1)
    h.send({"type": "task", "text": "please write f2.txt", "mid": "m2"})
    h.wait("done", 2)
    return h.orch.worktree


def test_edit_rewinds_chat_memory_and_code(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    assert (wt.path / "f1.txt").exists() and (wt.path / "f2.txt").exists()
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt"})
    ev = h.wait("rewound")[0]
    h.close()
    assert ev["text"] == "please write g.txt" and ev["note"] == "files rolled back"
    assert [m["content"] for m in ev["messages"] if m["role"] == "user"] == ["please write f1.txt"]
    assert (wt.path / "f1.txt").exists() and not (wt.path / "f2.txt").exists()
    # The rewound turn is gone from the session and from the conductor's memory, so it can't steer the model.
    assert not any("f2.txt" in str(m.get("content")) for m in h.main.messages)
    assert not any("f2.txt" in str(m.get("content")) for m in h.orch.messages)
    # The rollback is a commit of its own: the rewound work is still in the branch history.
    assert "f2.txt" in _git(wt.path, "log", "--stat", "--format=%s")
    assert h.events("edit_confirm") == []


def test_edit_the_first_message_goes_back_to_the_start(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    h.send({"type": "edit_message", "mid": "m1", "text": "please write h.txt"})
    ev = h.wait("rewound")[0]
    h.close()
    assert ev["messages"] == []
    assert not (wt.path / "f1.txt").exists() and not (wt.path / "f2.txt").exists()
    assert (wt.path / "a.py").read_text() == "x = 1\n"


def test_messages_remember_their_code_state(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    h.close()
    users = [m for m in h.main.messages if m.get("role") == "user"]
    assert users[0]["cp"] == "" and users[0]["mid"] == "m1"  # no worktree yet: the start
    assert users[1]["cp"] == worktree.list_checkpoints(wt)[0]["sha"]
    saved = json.loads((tmp_path / "s.json").read_text())
    assert [m.get("mid") for m in saved if m["role"] == "user"] == ["m1", "m2"]  # survives a reload
    assert [m.get("mid") for m in h.main._visible_messages() if m["role"] == "user"] == ["m1", "m2"]


def test_changes_outside_mentat_ask_first(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    (wt.path / "mine.txt").write_text("the person's own edit\n")
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt"})
    card = h.wait("edit_confirm")[0]
    assert card["mid"] == "m2" and card["text"] == "please write g.txt"
    assert any("changed outside mentat" in r for r in card["risks"])
    assert h.events("rewound") == [] and (wt.path / "f2.txt").exists()  # nothing changed yet
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt", "code": "keep"})
    ev = h.wait("rewound")[0]
    assert ev["note"] == "files kept" and (wt.path / "f2.txt").exists() and (wt.path / "mine.txt").exists()
    h.close()


def test_roll_back_anyway_keeps_the_persons_edit_in_history(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    (wt.path / "mine.txt").write_text("the person's own edit\n")
    rollback = {"type": "edit_message", "mid": "m2", "text": "please write g.txt", "code": "rollback"}
    h.send(rollback)   # nobody was asked yet
    h.wait("edit_confirm")
    h.send({**rollback, "mid": "m1"})   # nor about this message
    h.wait("edit_confirm", 2)
    assert h.events("rewound") == [] and (wt.path / "f2.txt").exists()
    h.send({**rollback, "code": "ask"})
    h.wait("edit_confirm", 3)
    h.send(rollback)
    h.wait("rewound")
    h.close()
    assert not (wt.path / "f2.txt").exists() and not (wt.path / "mine.txt").exists()
    assert "mine.txt" in _git(wt.path, "log", "--stat", "--format=%s")  # saved as a checkpoint first


def test_a_commit_that_is_not_a_checkpoint_asks_first(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    (wt.path / "f2.txt").write_text("y\n")
    _git(wt.path, "commit", "-qam", "Real commit for the PR")
    h.send({"type": "edit_message", "mid": "m1", "text": "please write g.txt"})
    card = h.wait("edit_confirm")[0]
    h.close()
    assert any("not mentat's: Real commit for the PR" in r for r in card["risks"])


def test_edit_while_running_stops_the_worker_first(repo, tmp_path):
    h = Harness(repo, tmp_path, block=True)
    h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
    end = time.time() + 5
    while not h.orch.busy and time.time() < end:
        time.sleep(0.02)
    time.sleep(0.2)
    assert h.orch.busy
    h.send({"type": "edit_message", "mid": "m1", "text": "please write g.txt"})
    ev = h.wait("rewound")[0]
    h.close()
    assert h.events("cancelled") and not h.orch.busy
    assert ev["messages"] == [] and h.main.messages[1:] == []
    assert not (h.orch.worktree.path / "f1.txt").exists()


def test_old_messages_without_an_id_are_found_by_position(repo, tmp_path):
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "Summary of earlier work: x"},
            {"role": "assistant", "content": "Understood. Ready to continue."},
            {"role": "user", "content": "one"}, {"role": "assistant", "content": "a"},
            {"role": "user", "content": "two", "mid": "k"}]
    assert rewind.find(msgs, None, 0) == 3
    assert rewind.find(msgs, None, 1) == 5
    assert rewind.find(msgs, "k", None) == 5
    assert rewind.find(msgs, "nope", 7) is None


def test_message_without_code_state_offers_keep_only(repo, tmp_path):
    h = Harness(repo, tmp_path)
    _two_turns(h)
    for m in h.main.messages:
        m.pop("cp", None)  # a chat from before messages remembered their code
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt"})
    card = h.wait("edit_confirm")[0]
    h.close()
    assert card["keep_only"] is True


def _asked_during_the_run(h):
    """A request whose worker has written f1.txt, and a question sent before it ended."""
    h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
    h.wait("edit")
    dispatch, h.orch._chat_fn = h.orch._chat_fn, lambda *a, **k: {"message": {"role": "assistant", "content": "It writes f1.txt."}}
    h.send({"type": "task", "text": "what are you doing?", "mid": "q"})
    h.wait("orch_reply")
    h.orch._chat_fn = dispatch


def test_editing_a_message_sent_during_a_run_keeps_that_runs_work(repo, tmp_path):
    h = Harness(repo, tmp_path, block=True)
    _asked_during_the_run(h)
    h.release.set()
    h.wait("done", 1)
    h.send({"type": "task", "text": "please write f2.txt", "mid": "m2"})
    h.wait("done", 2)
    h.send({"type": "edit_message", "mid": "q", "text": "please write g.txt"})
    ev = h.wait("rewound")[0]
    h.close()
    assert [m["content"] for m in ev["messages"] if m["role"] == "user"] == ["please write f1.txt"]
    assert ev["messages"][-1]["content"].startswith("Done: wrote f1.txt") and "wrote f1.txt" in str(h.orch.messages)   # or it is done again
    files = h.orch.worktree.path
    assert (files / "f1.txt").exists() and not (files / "f2.txt").exists()


def test_editing_a_message_while_the_run_it_came_in_goes_on_keeps_what_is_written(repo, tmp_path):
    h = Harness(repo, tmp_path, block=True)
    _asked_during_the_run(h)
    h.send({"type": "edit_message", "mid": "q", "text": "please write g.txt"})
    h.wait("rewound")
    h.close()
    assert h.events("cancelled") and (h.orch.worktree.path / "f1.txt").exists()


def test_a_message_of_a_run_that_never_ended_asks_first(repo, tmp_path):
    h = Harness(repo, tmp_path)
    _two_turns(h)
    next(m for m in h.main.messages if m.get("mid") == "m2")["mid_run"] = True   # mentat was killed during it
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt"})
    card = h.wait("edit_confirm")[0]
    h.close()
    assert card["risks"] == ["It was sent while mentat worked, so what that run changed after it goes too."]


def test_a_later_worker_says_where_it_started(repo, tmp_path):
    h = Harness(repo, tmp_path)
    wt = _two_turns(h)
    h.close()
    assert [e["base"] for e in h.events("worktree")] == [wt.base, worktree.list_checkpoints(wt)[0]["sha"]]


def _left_unfinished(repo, tmp_path, monkeypatch):
    """A chat whose first request ended in an error and left f1.txt uncommitted."""
    h = Harness(repo, tmp_path)
    worker = h.orch._worker_factory
    run = worker.run
    h.seen = []

    def seen(self, brief, images=None):
        h.seen.append(_git(self.ws.root, "status", "--porcelain"))
        return run(self, brief, images)

    monkeypatch.setattr(worker, "run", lambda *a, **k: run(*a, **k) and "error: the engine stopped")
    h.send({"type": "task", "text": "please write f1.txt", "mid": "m1"})
    h.wait("done", 1)
    monkeypatch.setattr(worker, "run", seen)
    assert "?? f1.txt" in _git(h.orch.worktree.path, "status", "--porcelain")
    return h


def test_undoing_a_request_keeps_what_an_unfinished_one_before_it_left(repo, tmp_path, monkeypatch):
    h = _left_unfinished(repo, tmp_path, monkeypatch)
    h.send({"type": "task", "text": "please write f2.txt", "mid": "m2"})
    h.wait("done", 2)
    h.send({"type": "edit_message", "mid": "m2", "text": "please write g.txt"})
    h.wait("rewound")
    h.close()
    at = h.orch.worktree.path
    assert (at / "f1.txt").exists() and not (at / "f2.txt").exists() and h.events("edit_confirm") == []


def test_a_continue_finds_the_unfinished_edits_uncommitted(repo, tmp_path, monkeypatch):
    h = _left_unfinished(repo, tmp_path, monkeypatch)
    h.send({"type": "task", "text": "continue", "mid": "m2"})
    h.wait("done", 2)
    h.close()
    assert "?? f1.txt" in h.seen[0]


def test_what_the_person_changed_after_an_unfinished_request_is_not_committed_for_them(repo, tmp_path, monkeypatch):
    h = _left_unfinished(repo, tmp_path, monkeypatch)
    (h.orch.worktree.path / "a.py").write_text("mine = 1\n")
    h.send({"type": "task", "text": "please write f2.txt", "mid": "m2"})
    h.wait("done", 2)
    h.close()
    assert "M a.py" in h.seen[0]
