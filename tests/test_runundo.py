"""The page asks what a run changed, and undoes or redoes chosen files, through the agent (runundo.py)."""
from __future__ import annotations

import pytest

from mentat import agent, rewind, runcommits, runundo, worktree
from test_edit_message import Harness, _git, repo   # noqa: F401 - the fixture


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
