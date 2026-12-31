"""The page asks what a run changed, and undoes or redoes chosen files, through the agent (runundo.py)."""
from __future__ import annotations

import io

import pytest

from mentat import agent, links, rewind, runcommits, runundo, worktree
from test_edit_message import Harness, _git, repo   # noqa: F401 - the fixture
from test_projects import _repo
from test_take_back import Session


@pytest.fixture
def chat(repo, tmp_path):   # noqa: F811
    made = []

    def start(plain: bool = False):
        if plain:
            import shutil
            shutil.rmtree(repo / ".git")
        made.append(Harness(repo, tmp_path))
        return made[-1]
    yield start
    for h in made:
        h.close()


def _task(h, name, n):
    h.send({"type": "task", "text": f"please write {name}", "mid": f"m{n}"})
    h.wait("done", n)


def _ask(h, **msg) -> dict:
    n = len(h.events("run_changes"))
    h.send(msg)
    return h.wait("run_changes", n + 1)[-1]


def _at(ev) -> dict:
    return {f["path"]: f["at"] for f in ev["files"]}


@pytest.mark.parametrize("plain", [False, True])
def test_a_run_is_undone_and_redone_and_the_model_hears_of_it(chat, plain, repo):   # noqa: F811
    h = chat(plain)
    _task(h, "f1.txt", 1)
    _task(h, "f2.txt", 2)
    at = repo if plain else h.orch.worktree.path
    got = _ask(h, type="run_changes", mid="m1")
    assert _at(got) == {"f1.txt": "now"} and not got["gap"] and "+x" in got["files"][0]["diff"] and "why" not in got
    before = len(h.main.messages)
    got = _ask(h, type="run_undo", mid="m1", paths=["f1.txt", "f2.txt"])
    assert got["done"] == ["f1.txt"] and _at(got) == {"f1.txt": "was"} and not (at / "f1.txt").exists() and (at / "f2.txt").exists()
    assert len(h.main.messages) == before + 1 and h.main.messages[-1]["undone"] and "f1.txt" in h.main.messages[-1]["content"]
    assert h.orch.messages[-1]["content"] == '(the person undid what the run for "please write f1.txt" did to f1.txt)'
    got = _ask(h, type="run_undo", mid="m1", paths=["f1.txt"], forward=True)
    assert _at(got) == {"f1.txt": "now"} and (at / "f1.txt").read_text() == "x\n" and "brought back" in h.orch.messages[-1]["content"]


def test_a_file_that_the_person_changed_stays_and_nobody_is_told(chat):
    h = chat()
    _task(h, "f1.txt", 1)
    (h.orch.worktree.path / "f1.txt").write_text("mine\n")
    before = len(h.main.messages)
    got = _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])
    assert (got["done"], got["kept"]) == ([], ["f1.txt"]) and _at(got) == {"f1.txt": "other"} and len(h.main.messages) == before
    assert (h.orch.worktree.path / "f1.txt").read_text() == "mine\n"


def test_keys_and_the_values_of_an_env_file_never_reach_the_page(chat):
    h = chat()
    _task(h, "id_rsa", 1)
    f = _ask(h, type="run_changes", mid="m1")["files"][0]
    assert f["diff"] is None and f["hidden"]
    wt = h.orch.worktree
    entry = next(m for m in h.main.messages if m.get("mid") == "m1")
    (wt.path / ".env").write_text("API_KEY=hunter2\n")
    worktree.checkpoint(wt, "step")
    entry["cp_end"] = rewind.code_mark(h.orch)
    got = _ask(h, type="run_changes", mid="m1")
    env = next(f for f in got["files"] if f["path"] == ".env")
    assert "API_KEY=" in env["diff"] and "hunter2" not in str(got)


def test_not_while_a_worker_runs_and_not_for_a_message_that_is_gone(chat, monkeypatch):
    h = chat()
    _task(h, "f1.txt", 1)
    monkeypatch.setattr(rewind, "running", lambda o: True)
    assert _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])["why"] == rewind.RUNS and (h.orch.worktree.path / "f1.txt").exists()
    monkeypatch.undo()
    got = _ask(h, type="run_undo", mid="nope", paths=["f1.txt"])
    assert "isn't in this chat" in got["why"] and got["files"] == [] and (h.orch.worktree.path / "f1.txt").exists()
    _git(h.orch.worktree.path, "reset", "-q", "--hard", h.orch.worktree.base)
    assert "not on its branch" in _ask(h, type="run_changes", mid="m1")["why"]


@pytest.mark.parametrize("reopened", [False, True])
def test_what_a_run_that_was_cut_off_left_can_be_undone(chat, reopened):
    h = chat()
    real = h.orch._worker_factory

    class Stopped(real):
        def run(self, brief, images=None):
            super().run(brief, images)
            raise RuntimeError("cut off")
    h.orch._worker_factory = Stopped
    _task(h, "f1.txt", 1)
    if reopened:
        sid = h.main.chat_record.data["id"]
        h.send({"type": "clear"})
        h.wait("cleared")
        h.send({"type": "load_session", "id": sid})
        h.wait("restored")
    got = _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])
    assert got["done"] == ["f1.txt"] and not got["gap"] and not (h.orch.worktree.path / "f1.txt").exists()


def _change(h, change) -> None:
    """More work of the first run."""
    wt = h.orch.worktree
    change(wt.path)
    worktree.checkpoint(wt, "step")
    next(m for m in h.main.messages if m.get("mid") == "m1")["cp_end"] = rewind.code_mark(h.orch)


def test_keys_under_a_new_name_never_reach_the_page(chat, repo):   # noqa: F811
    (repo / ".env").write_text("# settings\nAPI_KEY=hunter2\n")
    (repo / "id_rsa").write_text("-----BEGIN KEY-----\nabcdefgh\n")
    _git(repo, "add", "-A", "-f")
    _git(repo, "commit", "-qm", "keys")
    h = chat()
    _task(h, "f1.txt", 1)

    def change(at):
        (at / ".env").rename(at / "settings.txt")
        (at / "id_rsa").rename(at / "notes.txt")
        (at / "notes.txt").write_text("and more\nabcdefgh\n")
        (at / "fine.txt").write_text("# settings\n")
    _change(h, change)
    got = _ask(h, type="run_changes", mid="m1")
    rows = {f["path"]: f for f in got["files"]}
    assert "hunter2" not in str(got) and "abcdefgh" not in str(got) and rows["settings.txt"]["hidden"] and rows["notes.txt"]["hidden"]
    assert rows["fine.txt"]["diff"] and rows["f1.txt"]["diff"]


def test_a_link_to_itself_and_any_other_fault_get_an_answer(chat, monkeypatch):
    h = chat()
    _task(h, "f1.txt", 1)
    _change(h, lambda at: (at / "loop").symlink_to("loop"))
    assert _at(_ask(h, type="run_changes", mid="m1")) == {"f1.txt": "now", "loop": "now"}
    monkeypatch.setattr(runcommits, "seen", lambda *a: 1 / 0)
    assert "ZeroDivisionError" in _ask(h, type="run_changes", mid="m1")["why"]
    monkeypatch.undo()
    assert "why" not in _ask(h, type="run_changes", mid="m1")


def test_a_ghost_chat_says_that_nothing_was_kept(chat):
    h = chat(plain=True)
    h.main.incognito = True
    _task(h, "f1.txt", 1)
    got = _ask(h, type="run_changes", mid="m1")
    assert got["files"] == [] and got["gap"]


@pytest.mark.parametrize("plain", [False, True])
def test_the_note_stays_as_long_as_it_is_true(chat, plain, repo):   # noqa: F811
    h = chat(plain)
    _task(h, "f1.txt", 1)
    _task(h, "f2.txt", 2)
    _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])
    h.send({"type": "rollback"})
    h.wait("restored")
    there = ((repo if plain else h.orch.worktree.path) / "f1.txt").exists()
    assert there is not plain
    for messages in (h.main.messages, h.orch.messages):
        assert any("the person undid" in str(m.get("content")) for m in messages) is plain


def test_a_turn_taken_back_leaves_the_note_on_an_earlier_run():
    chat = [{"role": "user", "mid": "m1"}, {"role": "user", "mid": "m2"}, {"undone": True, "of": "m1"}, {"undone": True, "of": "m2"}, {"undone": True}]
    assert runundo.cut(chat, 1) == [chat[0], chat[2]]


def test_a_brief_answer_has_no_lines_and_an_opened_chat_knows_its_runs(chat):
    h = chat()
    _task(h, "f1.txt", 1)
    got = _ask(h, type="run_changes", mid="m1", brief=True)
    assert got["brief"] and got["files"] == [{"path": "f1.txt", "state": "new", "at": "now", "sizes": [0, 2], "added": 1, "removed": 0}]
    asked, report = h.main._visible_messages()[-2:]
    assert asked["changed"] and report["of"] == "m1"
    points = len(h.events("checkpoint"))
    _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])
    assert len(h.events("checkpoint")) == points + 1 and "of" not in h.main._visible_messages()[-1]


def test_a_run_that_changed_nothing_has_no_button():
    assert not any(runundo.changed(m) for m in ({}, {"steps": []}, {"cp": "a", "cp_end": "a"}, {"cp": ""}))
    assert runundo.changed({"steps": [[1, 2]]}) and runundo.changed({"cp": "", "cp_end": "a"}) and runundo.changed({"cp": "a", "cp_end": "a", "cp_left": True})


@pytest.mark.parametrize("plain", [False, True])
def test_the_terminal_does_the_same_by_number(chat, plain, repo):   # noqa: F811
    h = chat(plain)

    def do(words=""):
        return runundo.typed(h.main, h.orch, words.split())
    assert do() == "no run in this chat changed files"
    _task(h, "f1.txt", 1)
    _task(h, "f2.txt", 2)
    for m in h.main.messages:
        m.pop("mid", None)      # as in the terminal
    at = repo if plain else h.orch.worktree.path
    assert do().splitlines() == ['"please write f2.txt" changed 1 file:', "   1  f2.txt  +1 new",
                                 "/undo run all takes them back, /undo run 1 only the first, /undo run show 1 shows its lines", "/undo run @2 shows the run before"]
    assert "+x" in do("show 1") and do("back all").startswith("nothing to bring back") and do("7").startswith("nothing to undo")
    assert do("@2 1") == "undid f1.txt" and not (at / "f1.txt").exists() and (at / "f2.txt").exists()
    assert "undone" in do("@2") and "/undo run @2 back all brings them again" in do("@2")
    assert do("@2 back all") == "brought back f1.txt" and (at / "f1.txt").exists()
    (at / "f2.txt").write_text("mine\n")
    assert "changed after the run, stays" in do() and do("all").startswith("nothing to undo") and do("@3").startswith("this chat has 2 runs")
    assert {do("x"), do("back show 1"), do("back show"), do("@two all"), do("@")} == {runundo.USAGE}


def test_names_and_lines_with_codes_are_only_text_in_the_terminal(chat, monkeypatch):
    h = chat(True)
    _task(h, "f1.txt", 1)
    evil = {"path": "a\n   2  b.txt", "state": "new", "at": "now", "sizes": [0, 9], "added": 1, "removed": 0, "diff": "--- a\n+++ b\n+\x1b[8mhid\x07den\tx\r"}
    monkeypatch.setattr(runundo, "_seen", lambda *_: {"files": [evil], "gap": False})
    listed, shown = (runundo.typed(h.main, h.orch, w.split()) for w in ("", "show 1"))
    assert "\n   2  b.txt" not in listed and "a\\n   2  b.txt" in listed
    assert shown.split("\n")[-1] == "+\\x1b[8mhid\\x07den\tx"


def test_a_first_run_that_leaves_its_new_worktree_alone_changed_nothing(chat, monkeypatch, repo):   # noqa: F811
    h = chat()
    kept = next(p for p in repo.iterdir() if p.is_file())
    write = agent.Workspace.write_file      # the same text again: a worktree, but nothing in it differs
    monkeypatch.setattr(agent.Workspace, "write_file", lambda ws, name, text: write(ws, kept.name, kept.read_text()))
    _task(h, "f1.txt", 1)
    asked = next(m for m in h.main.messages if m.get("mid") == "m1")
    assert h.orch.worktree is not None and asked["cp"] == "" and not runundo.changed(asked)
    assert _ask(h, type="run_changes", mid="m1")["files"] == []


@pytest.mark.parametrize("told", [False, True])
def test_what_the_person_saved_between_two_runs_stays(chat, told):
    h = chat()
    _task(h, "f1.txt", 1)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    (at / "mine.txt").write_text("mine\n")
    if told:
        worktree.tell_saved(h.main, h.orch, str(at / "a.py"))
    _task(h, "f2.txt", 2)
    assert _at(_ask(h, type="run_changes", mid="m2")) == {"f2.txt": "now"}
    got = _ask(h, type="run_undo", mid="m2", paths=["f2.txt", "a.py", "mine.txt"])
    assert got["done"] == ["f2.txt"] and not (at / "f2.txt").exists()
    assert (at / "a.py").read_text() == "x = 'mine'\n" and (at / "mine.txt").exists()
    # Editing a message goes back further, over what only that run's undo point holds: it asks.
    for mid in ("m2", "m1"):
        h.send({"type": "edit_message", "mid": mid, "text": "please write g.txt"})
    cards = h.wait("edit_confirm", 2)
    said = "What you changed yourself in a.py goes too." if told else "What was changed by hand between two runs goes too."
    assert all(said in c["risks"] for c in cards) and h.events("rewound") == []


def test_a_file_that_both_changed_goes_back_to_what_the_person_saved(chat):
    h = chat()
    _task(h, "f1.txt", 1)
    at = h.orch.worktree.path
    (at / "f1.txt").write_text("mine\n")
    _task(h, "f1.txt", 2)
    assert (at / "f1.txt").read_text() == "x\n"
    assert _ask(h, type="run_undo", mid="m2", paths=["f1.txt"])["done"] == ["f1.txt"] and (at / "f1.txt").read_text() == "mine\n"


def test_a_run_that_changed_nothing_does_not_get_what_the_person_saved(chat, monkeypatch):
    h = chat()
    _task(h, "f1.txt", 1)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    monkeypatch.setattr(h.orch._worker_factory, "run", lambda self, brief, images=None: "Done: looked")
    _task(h, "f2.txt", 2)
    entry = next(m for m in h.main.messages if m.get("mid") == "m2")
    assert not runundo.changed(entry) and (at / "a.py").read_text() == "x = 'mine'\n"


def _cut_off(h, monkeypatch) -> list:
    """The first run ends in an error. What git says is unsaved when each later worker starts."""
    worker, seen = h.orch._worker_factory, []
    run = worker.run
    monkeypatch.setattr(worker, "run", lambda *a, **k: run(*a, **k) and "error: the engine stopped")
    _task(h, "f1.txt", 1)

    def look(self, brief, images=None):
        seen.append(_git(self.ws.root, "status", "--porcelain"))
        return run(self, "write f2.txt", images)
    monkeypatch.setattr(worker, "run", look)
    return seen


def test_looking_at_what_a_cut_off_run_left_saves_nothing(chat, monkeypatch):
    h = chat()
    seen = _cut_off(h, monkeypatch)
    got = _ask(h, type="run_changes", mid="m1", brief=True)
    assert _at(got) == {"f1.txt": "now"} and not got["gap"]
    h.send({"type": "task", "text": "continue", "mid": "m2"})
    h.wait("done", 2)
    assert seen == ["?? f1.txt"]
    assert _at(_ask(h, type="run_changes", mid="m2")) == {"f1.txt": "now", "f2.txt": "now"}     # it went on with them


def test_a_continue_keeps_what_the_person_changed_since(chat, monkeypatch):
    h = chat()
    seen = _cut_off(h, monkeypatch)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    h.send({"type": "task", "text": "continue", "mid": "m2"})
    h.wait("done", 2)
    assert "a.py" in seen[0] and "f1.txt" in seen[0]
    assert _ask(h, type="run_undo", mid="m2", paths=["f2.txt", "a.py"])["done"] == ["f2.txt"]
    assert (at / "a.py").read_text() == "x = 'mine'\n"


def test_without_the_files_before_the_run_nothing_is_undone(chat, monkeypatch):
    h = chat()
    _task(h, "f1.txt", 1)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    monkeypatch.setattr(worktree, "files_now", lambda t: "")
    _task(h, "f2.txt", 2)
    got = _ask(h, type="run_undo", mid="m2", paths=["f2.txt", "a.py"])
    assert got["why"] == runcommits.NOT_KEPT and (at / "f2.txt").exists() and "mine" in (at / "a.py").read_text()


@pytest.mark.parametrize("wrote", [True, False])
def test_a_cut_off_run_and_its_continue_leave_what_the_person_saved_before_both(chat, monkeypatch, wrote):
    h = chat()
    _task(h, "f0.txt", 1)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    (at / "mine.txt").write_text("mine\n")
    worker = h.orch._worker_factory
    run = worker.run
    monkeypatch.setattr(worker, "run", lambda *a, **k: (not wrote or run(*a, **k)) and "error: the engine stopped")
    _task(h, "f1.txt", 2)
    left = {"f1.txt": "now"} if wrote else {}
    assert _at(_ask(h, type="run_changes", mid="m2")) == left
    monkeypatch.setattr(worker, "run", lambda self, brief, images=None: run(self, "write f2.txt", images))
    h.send({"type": "task", "text": "continue", "mid": "m3"})
    h.wait("done", 3)
    assert _at(_ask(h, type="run_changes", mid="m2")) == {}
    assert _ask(h, type="run_undo", mid="m2", paths=["a.py", "mine.txt"], forward=True)["done"] == []
    assert _at(_ask(h, type="run_changes", mid="m3")) == left | {"f2.txt": "now"}
    got = _ask(h, type="run_undo", mid="m3", paths=["f1.txt", "f2.txt", "a.py", "mine.txt"])
    assert got["done"] == [*left, "f2.txt"] and "mine" in (at / "a.py").read_text() and (at / "mine.txt").exists()
    assert _ask(h, type="run_undo", mid="m3", paths=["f2.txt", "a.py"], forward=True)["done"] == ["f2.txt"] and "mine" in (at / "a.py").read_text()


def test_a_run_that_threw_the_persons_changes_away_can_bring_them_back(chat, monkeypatch):
    h = chat()
    _task(h, "f1.txt", 1)
    at = h.orch.worktree.path
    (at / "a.py").write_text("x = 'mine'\n")
    monkeypatch.setattr(h.orch._worker_factory, "run", lambda self, brief, images=None: self.ws.write_file("a.py", "x = 1\n"))
    _task(h, "f2.txt", 2)
    assert (at / "a.py").read_text() == "x = 1\n"
    assert _ask(h, type="run_undo", mid="m2", paths=["a.py"])["done"] == ["a.py"] and "mine" in (at / "a.py").read_text()


def test_a_plain_folder_is_only_marked_missing_for_a_run_that_edited_it(tmp_path):
    etl = _repo(tmp_path / "etl", {"run.py": "x = 1\n"})
    notes = tmp_path / "notes"
    notes.mkdir()
    home = links.folder([etl, notes])
    s = Session(home, tmp_path / "logs")
    s.jobs.append(lambda ws: (ws.write_file("etl/run.py", "x = 2\n"), ws.write_file("notes/todo.txt", "buy milk\n")))
    s.run({"type": "task", "text": "update both", "mid": "m1"})
    assert s.conductor.worktree.plain == ["notes"]
    s.run({"type": "run_changes", "mid": "m1"})
    got = next(e for e in s.events if e["type"] == "run_changes")
    assert got["gap"] and [f["path"] for f in got["files"]] == ["etl/run.py"]
    listed = runundo.typed(s.agent, s.conductor, [])
    assert "notes" in listed and "no worktree" in listed
    # A later run that only edits git files must not report a gap, even though wt.plain still lists notes.
    s.jobs.append(lambda ws: ws.write_file("etl/run.py", "x = 3\n"))
    s.run({"type": "task", "text": "update git only", "mid": "m2"})
    s.run({"type": "run_changes", "mid": "m2"})
    got2 = next(e for e in s.events if e["type"] == "run_changes")
    assert not got2["gap"] and [f["path"] for f in got2["files"]] == ["etl/run.py"]
    listed2 = runundo.typed(s.agent, s.conductor, [])
    assert "notes" not in listed2 and "missing" not in listed2
    assert runundo.typed(s.agent, s.conductor, ["all"]) == "undid etl/run.py"


def test_nothing_changes_when_the_worktree_is_on_another_branch(chat):
    h = chat()
    _task(h, "f1.txt", 1)
    wt = h.orch.worktree
    _git(wt.path, "checkout", "-q", "-b", "other")
    other_tip = _git(wt.path, "rev-parse", "other")
    got = _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])
    assert "why" in got and "other" in got["why"] and wt.branch in got["why"]
    assert _git(wt.path, "rev-parse", "other") == other_tip and (wt.path / "f1.txt").exists()
    _git(wt.path, "checkout", "-q", wt.branch)
    assert _ask(h, type="run_undo", mid="m1", paths=["f1.txt"])["done"] == ["f1.txt"] and not (wt.path / "f1.txt").exists()


def test_undoing_a_run_without_a_worktree_forgets_only_that_its_tests_passed(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n")
    (root / "test_ok.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n")
    a = agent.Agent(root, "m", ui=agent.JsonUI(auto_edit=True, out=io.StringIO()), session_file=tmp_path / "s.json")
    a.ui.approve_command = lambda *x, **k: True
    a.ui.check_diagnostics = lambda path: []
    a.load_session()
    calls = [
        [{"function": {"name": "write_file", "arguments": {"path": "a.py", "content": "x = 2\n"}}}],
        [{"function": {"name": "run_command", "arguments": {"command": "python3 -m unittest test_ok.py"}}}],
    ]
    a.chat = lambda *x, **k: {"role": "assistant", "content": "ok", "tool_calls": calls.pop(0) if calls else []}
    a.run("edit and test")
    assert (root / "a.py").read_text() == "x = 2\n" and a.ws.tests_passed()
    said = runundo.typed(a, None, ["all"])
    assert said.startswith("undid a.py") and (root / "a.py").read_text() == "x = 1\n" and not a.ws.tests_passed()
    a.ui.approve_command = lambda *x, **k: False
    assert "run the project's tests first" in a.ws.run_command("gh pr merge 1")
    assert "has changed since you read it" in a.ws.write_file("a.py", "x = 2\n")    # from what the model still remembers
    a.ws.read_file("a.py")
    a.ui.approve_command = lambda *x, **k: False
    a.ws.write_file("a.py", "x = 3\n")
    assert "run the project's tests first" in a.ws.run_command("gh pr merge 1")
    a.ui.approve_command = lambda *x, **k: True
    a.ws.run_command("python3 -m unittest test_ok.py")
    assert a.ws.tests_passed()
    a.ui.approve_command = lambda *x, **k: False
    assert "declined" in a.ws.run_command("gh pr merge 1")


def test_a_failed_check_still_counts_after_an_undo_in_a_folder_of_projects(tmp_path):
    for name in ("etl", "web"):
        _repo(tmp_path / "all" / name, {"run.py": "x = 1\n"})
    ws = agent.Agent(tmp_path / "all", "m", ui=agent.JsonUI(auto_edit=True, out=io.StringIO()), session_file=tmp_path / "s.json").ws
    ws.checks_seen |= {"bash scripts/prepush.sh in etl": (False, "FAIL"), "pytest -q in etl": (True, "1 passed")}
    ws.checks_epoch |= {"bash scripts/prepush.sh in etl": 0, "pytest -q in etl": 0}
    assert "prepush.sh failed" in ws._checks_missing("etl", "merge")
    ws.forget_passes()
    assert "prepush.sh failed" in ws._checks_missing("etl", "merge") and list(ws.checks_seen) == ["bash scripts/prepush.sh in etl"]
