"""The conductor with several projects open: one worktree per project, kept with the chat, undone together."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from mentat import agent, chatswitch, context, links, rewind, worktree
from mentat.orchestrator import Orchestrator
from test_project_worktrees import _text, made   # noqa: F401 - the fixture
from test_projects import _git
from test_worktrees import UI


@pytest.fixture
def window(made, tmp_path: Path, monkeypatch):   # noqa: F811
    """A mentat window on the two projects: (agent, conductor). What a worker does is the test's own."""
    jobs = []

    class Worker:
        def __init__(self, root, model, ui=None, **kw):
            self.ws, self.actions = agent.Workspace(Path(root), ui), []
            self.ws.task_hint = "both sides"

        def run(self, brief, images=None):
            return jobs.pop(0)(self.ws) or "Done: it works"

    def opened():
        a = agent.Agent(made.home, "m", ui=UI(), session_file=tmp_path / "s.json")
        a.load_session()
        o = Orchestrator(made.home, "m", ui=a.ui, worker_factory=Worker, worktrees=True, transcript_dir=tmp_path / "logs",
                         chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                             {"function": {"name": "dispatch_worker", "arguments": {"branch": o.branch}}}]}})
        o.branch = ""   # the branch the conductor names for the work
        chatswitch.attach(a, o, a.chat_record.data["worktree"])
        return a, o

    def ask(a, o, text, job):
        jobs.append(job)
        a.messages.append({"role": "user", "content": text, "mid": text, "cp": rewind.code_mark(o)})
        said = o.run(text)
        a.messages.append({"role": "assistant", "content": said})
        a.save_session()
        return said
    return opened, ask


def _edit(etl: str = "", front: str = ""):
    def job(ws):
        for name, text in (("etl/run.py", etl), ("frontend/src/main.js", front)):
            if text:
                ws.write_file(name, text)
    return job


def test_the_chat_keeps_its_worktrees(window, tmp_path: Path):
    opened, ask = window
    a, o = opened()
    said = ask(a, o, "one", _edit("x = 2\n"))
    assert "etl on branch mentat/one" in said and "1 checkpoint" in said and "frontend" not in said.split("(mentat:")[-1]
    said = ask(a, o, "two", _edit("x = 3\n", "let x = 3\n"))
    assert "frontend on branch mentat/one" in said and "2 checkpoints" in said
    assert "etl/run.py (+1" in o._where_stopped() and "frontend/src/main.js (+1" in o._where_stopped()
    assert (tmp_path / "work" / "etl" / "run.py").read_text() == "x = 1\n"
    a, o = opened()   # the window was reloaded
    assert _text(o.worktree) == ("x = 3\n", "let x = 3\n") and len(worktree.list_checkpoints(o.worktree)) == 2
    seen = []
    ask(a, o, "three", lambda ws: seen.append(ws.read_file("frontend/src/main.js")))
    assert "let x = 3" in seen[0]


def test_going_back_in_the_chat_takes_every_project_back(window):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n"))
    ask(a, o, "two", _edit("x = 3\n", "let x = 3\n"))
    first = worktree.list_checkpoints(o.worktree)[0]["sha"]
    a, o = opened()
    i = rewind.find(a.messages, "two", None)
    assert rewind.plan(o, a.messages[i]) == {"target": first, "risks": [], "note": ""}
    (o.worktree.root / "frontend" / "mine.txt").write_text("by hand\n")
    assert rewind.plan(o, a.messages[i])["risks"] == ["frontend: 1 file changed outside mentat since its last step."]
    assert rewind.rewind(a, o, i) == (True, "files rolled back") and _text(o.worktree) == ("x = 2\n", "let x = 1\n")
    a, o = opened()
    i = rewind.find(a.messages, "one", None)
    assert rewind.plan(o, a.messages[i])["target"] == "" and rewind.rewind(a, o, i)[0]   # to before any worktree
    assert _text(o.worktree) == ("x = 1\n", "let x = 1\n")


def test_the_panels_undo_is_kept_with_the_chat(window):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n", "let x = 2\n"))
    ask(a, o, "two", _edit("x = 3\n"))
    points = worktree.list_checkpoints(o.worktree)
    assert o.restore_checkpoint(points[0]["sha"])[0] and _text(o.worktree) == ("x = 2\n", "let x = 2\n")
    a, o = opened()
    assert len(worktree.list_checkpoints(o.worktree)) == 3
    assert o.restore_checkpoint(points[1]["sha"])[0] and _text(o.worktree)[0] == "x = 3\n"


def test_each_worker_says_where_it_started_and_the_panel_can_go_back_there(window):
    opened, ask = window
    a, o = opened()
    told = []
    a.ui.emit = lambda ev: told.append(ev["base"]) if ev["type"] == "worktree" else None
    ask(a, o, "one", _edit("x = 2\n"))
    ask(a, o, "two", _edit("x = 3\n", "let x = 3\n"))
    first = worktree.list_checkpoints(o.worktree)[0]["sha"]
    assert told[:2] == ["start", first]
    assert o.restore_checkpoint(first)[0] and _text(o.worktree) == ("x = 2\n", "let x = 1\n")
    assert o.restore_checkpoint("start")[0] and _text(o.worktree) == ("x = 1\n", "let x = 1\n")


def test_a_filed_chat_gets_back_only_what_is_still_its_own(window):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n", "let x = 2\n"))
    chatswitch.mark(a, o)
    info = json.loads(json.dumps(a.chat_record.data["worktree"]))
    assert set(chatswitch._marked(info).trees) == {"etl", "frontend"}
    _git(o.worktree.trees["etl"].path, "switch", "-qc", "somebody-elses")
    assert set(chatswitch._marked(info).trees) == {"frontend"}


def test_a_new_chat_leaves_no_empty_worktrees(window, tmp_path: Path):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", lambda ws: ws.ensure_worktrees(["etl", "frontend"]) and None)
    root = o.worktree.root
    o.clear()
    assert o.worktree is None and not root.exists() and "mentat/" not in _git(tmp_path / "work" / "etl", "branch")


def test_work_on_the_chats_own_branch_goes_on_in_its_worktrees(window):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n"))
    was = o.worktree
    for branch in ("main", "mentat/one"):
        o.branch = branch
        ask(a, o, branch, _edit(front=f"// {branch}\n"))
        assert o.worktree.path == was.path and len(o.worktree.trees) == 2, branch
    o.branch = "elsewhere"
    ask(a, o, "new", _edit("x = 9\n"))
    assert o.worktree.path != was.path and was.root.exists()   # the work before stays


def test_a_worktree_that_was_deleted_is_made_again(window):
    opened, ask = window
    a, o = opened()
    ask(a, o, "one", _edit("x = 2\n"))
    shutil.rmtree(o.worktree.trees["etl"].path)
    assert rewind.code_mark(o) is None and len(o.worktree.points) == 1
    seen = []
    ask(a, o, "two", lambda ws: seen.append(ws.read_file("etl/run.py")))
    assert "x = 2" in seen[0]


def test_going_back_says_which_project_stays(window, tmp_path: Path):
    (tmp_path / "notes").mkdir()
    home = links.folder([tmp_path / "work" / "etl", tmp_path / "notes"])
    opened, ask = window
    a, o = opened()
    o.root = home
    ask(a, o, "one", lambda ws: [ws.write_file(f, "x = 2\n") for f in ("etl/run.py", "notes/todo.txt")] and None)
    assert o.worktree.plain == ["notes"] and "notes without one" in o.worktree_line()
    assert rewind.plan(o, a.messages[-2])["risks"] == ["notes's files stay as they are: it has no worktree."]


def test_scratch_files_go_in_each_project(window):
    opened, ask = window

    def job(ws):
        ws.write_file("etl/tests/test_run.py", "def test_x():\n    pass\n")
        ws.write_file("etl/debug_run.py", "print(1)\n")
    a, o = opened()
    assert "Removed scratch files the worker left: etl/debug_run.py" in ask(a, o, "one", job)


def test_saved_items_belong_to_the_workspace(made):   # noqa: F811
    made.ensure("etl", "x")
    assert context.Store(made.root).project == context.Store(made.home).project == made.home
    assert links.workspace(made.home) == made.home
