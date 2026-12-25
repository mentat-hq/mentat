"""/undo and /rollback in a chat with a conductor: its workers' edits, in a worktree and in the folder."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, commands, rewind, worktree
from mentat.orchestrator import Orchestrator
from test_conductor_projects import _edit, made, window  # noqa: F401 - the fixtures
from test_project_worktrees import _text

SWITCH = SimpleNamespace(command=lambda *a, **k: "")


class Session:
    """The real session (json_repl) on scripted messages. Each task is one worker's job on the workspace."""

    def __init__(self, root: Path, logs: Path):
        self.root, self.jobs, self.events = root, [], []
        test = self

        class Worker:
            def __init__(self, root, model, ui=None, **kw):
                self.ws, self.actions = agent.Workspace(Path(root), ui), []

            def run(self, brief, images=None):
                test.jobs.pop(0)(self.ws)
                return "Done: it works"
        self.agent = agent.Agent(root, "m", ui=agent.JsonUI(auto_edit=True, out=self), session_file=logs / "s.json", enable_mcp=False)
        self.agent.ui.check_diagnostics = lambda path: []     # else it waits for an editor
        self.conductor = Orchestrator(root, "m", ui=self.agent.ui, worker_factory=Worker, worktrees=True, transcript_dir=logs / "logs",
                                      chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                                          {"function": {"name": "dispatch_worker", "arguments": {}}}]}})

    def write(self, line):
        self.events.append(json.loads(line))

    def flush(self):
        pass

    def run(self, *messages) -> list[str]:
        """Send these, each after the last one's run is over. Returns what `info` said."""
        def lines():
            for m in messages:
                yield json.dumps(m)
                if m["type"] == "task":     # the reader is ahead of the session: wait for the end of this one
                    n = sum(e["type"] == "done" for e in self.events) + 1
                    until = time.monotonic() + 20
                    while sum(e["type"] == "done" for e in self.events) < n and time.monotonic() < until:
                        time.sleep(0.01)
            yield json.dumps({"type": "quit"})
        self.events.clear()
        agent.json_repl(self.agent, lines(), orchestrator=self.conductor, terminal=True)
        return [e["text"] for e in self.events if e["type"] == "info"]

    def ask(self, name: str, text: str) -> None:
        self.jobs.append(lambda ws: ws.write_file(name, text))
        self.run({"type": "task", "text": f"write {name}", "mid": f"{name}{text}"})

    def do(self, line: str) -> str:
        return commands.answer(self.agent, line, SWITCH, None, conductor=self.conductor)

    def text(self, name: str = "a.txt") -> str | None:
        f = self.conductor._work_root() / name
        return f.read_text() if f.exists() else None


def _repo(root: Path) -> None:
    (root / "a.txt").write_text("0\n")
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start"]):
        subprocess.run(["git", *args], cwd=root, check=True)


@pytest.fixture(params=["worktree", "folder"])
def session(request, tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.txt").write_text("0\n")
    if request.param == "worktree":
        _repo(root)
    return Session(root, tmp_path)


def test_undo_goes_back_step_by_step_and_on_from_new_work(session):
    for n in "123":
        session.ask("a.txt", f"{n}\n")
    for want in ("2\n", "1\n"):
        assert "nothing" not in session.do("/undo") and session.text() == want
    session.ask("a.txt", "4\n")
    for want in ("1\n", "0\n"):
        session.do("/undo")
        assert session.text() == want
    assert session.do("/undo") == "nothing to undo" and "undid" in session.conductor.messages[-1]["content"]


def test_undo_after_a_rollback_to_an_undo(session):
    session.ask("a.txt", "1\n")
    session.ask("a.txt", "2\n")
    session.do("/undo")
    session.ask("a.txt", "3\n")
    session.do("/rollback")
    assert session.text() == "1\n"
    session.do("/undo")
    assert session.text() == "0\n"


def test_an_undo_stays_in_the_conductors_memory(session):
    session.ask("a.txt", "1\n")
    assert session.run({"type": "undo"})[0].startswith(("reverted a.txt", "files are back to"))     # the panel's
    session.ask("a.txt", "2\n")
    session.do("/rollback")
    assert session.text() == "0\n" and "undid" in session.conductor.messages[-1]["content"]


def test_the_persons_uncommitted_changes_are_part_of_the_start(tmp_path: Path):
    _repo(tmp_path)
    (tmp_path / "a.txt").write_text("mine\n")
    session = Session(tmp_path, tmp_path)
    session.ask("b.txt", "1\n")
    session.do("/undo")
    assert (session.text(), session.text("b.txt")) == ("mine\n", None) and session.do("/undo") == "nothing to undo"


def test_undo_takes_back_what_a_stopped_worker_left_first(tmp_path: Path):
    _repo(tmp_path)
    session = Session(tmp_path, tmp_path)
    session.ask("a.txt", "1\n")
    (session.conductor.worktree.path / "a.txt").write_text("half\n")
    assert "not committed yet are kept as" in session.do("/undo") and session.text() == "1\n"
    session.do("/undo")
    assert session.text() == "0\n"


def test_rollback_takes_the_last_request_back_with_what_was_said_during_it(session):
    session.ask("a.txt", "1\n")
    kept = len(session.agent.messages)

    def job(ws):
        ws.write_file("a.txt", "2\n")
        requests = session.conductor
        assert requests.busy
        from mentat import requestchat
        requestchat.ask(session.agent, requests, {"mid": "q"}, "what are you doing?", None)
        ws.write_file("b.txt", "new\n")
    session.jobs.append(job)
    session.run({"type": "task", "text": "two files", "mid": "two"})
    assert (session.text(), session.text("b.txt")) == ("2\n", "new\n")
    assert session.do("/rollback") == "rolled back last turn (files rolled back)"
    assert (session.text(), session.text("b.txt"), len(session.agent.messages)) == ("1\n", None, kept)
    assert "two files" not in str(session.conductor.messages)
    session.do("/rollback")
    assert session.text() == "0\n"
    assert session.do("/rollback") == "no checkpoint to restore"


def test_the_panels_rollback_draws_the_chat_again(session):
    session.ask("a.txt", "1\n")
    assert session.run({"type": "rollback"}) == ["rolled back last turn (files rolled back)"] and session.text() == "0\n"
    shown = [e for e in session.events if e["type"] in ("cleared", "restored")]
    assert [e["type"] for e in shown[1:]] == ["cleared", "restored"] and shown[2]["messages"] == []     # shown[0]: the start


def test_undo_covers_every_project(window):  # noqa: F811
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n"))
    ask(a, o, "two", _edit("x = 3\n", "let x = 3\n"))
    seen = []
    for _ in range(3):
        rewind.undo(a, o)
        seen.append(_text(o.worktree))
    assert seen == [("x = 2\n", "let x = 1\n"), ("x = 1\n", "let x = 1\n"), ("x = 1\n", "let x = 1\n")]
    assert rewind.undo(a, o) == "nothing to undo" and worktree.before(o.worktree) is None
