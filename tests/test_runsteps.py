"""/rollback without a worktree takes back all that a run did, also what its commands changed or deleted, after a restart too."""

from __future__ import annotations

import errno
import os
import subprocess
from pathlib import Path

import pytest

from mentat import agent, runsteps, undostore
from mentat.runsteps import GAP, Steps
from test_take_back import Session, _repo

SH = """python3 -c "
import os, shutil
open('data.bin', 'wb').write(bytes(range(256)))
os.remove('gone.txt'); shutil.rmtree('old'); os.makedirs('new/deep'); open('new/deep/f', 'w').write('f')" """


def look(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}


def command(line: str = SH):
    def job(ws):
        said = ws.run_command(line)
        assert "exit code 0" in said, said
    return job


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "old").mkdir(parents=True)
    for name in ("a.txt", "data.bin", "gone.txt", "old/x", "old/y"):
        (root / name).write_text(f"{name} 0\n")
    return root


@pytest.fixture
def session(root, tmp_path) -> Session:
    return again(root, tmp_path)


def again(root: Path, tmp_path: Path) -> Session:
    """mentat on this folder, as after a restart."""
    s = Session(root, tmp_path)
    s.agent.ui.approve_command = lambda *a, **k: True
    if s.agent.load_session():
        s.conductor.load_history(s.agent._visible_messages())
    return s


def turn(s: Session, *jobs) -> None:
    def job(ws):
        for j in jobs:
            j(ws)
    s.jobs.append(job)
    s.run({"type": "task", "text": "do it", "mid": f"m{len(s.agent.messages)}"})


def edit(name: str, text: str):
    return lambda ws: ws.write_file(name, text)


def test_what_commands_changed_and_deleted_comes_back(session, root):
    was = look(root)
    turn(session, edit("a.txt", "1\n"), command(), edit("a.txt", "2\n"), edit("new/deep/f", "g\n"))
    assert look(root) != was and not (root / "old").exists()
    assert session.do("/rollback") == "rolled back last turn (files rolled back)"
    assert look(root) == was and session.do("/rollback") == "no checkpoint to restore"


def test_it_survives_a_restart_one_request_after_the_other(session, root, tmp_path):
    states = [look(root)]
    turn(session, edit("a.txt", "1\n"), command())
    states.append(look(root))
    turn(session, command("rm a.txt"), edit("b.txt", "b\n"))
    s = again(root, tmp_path)
    for was in reversed(states):
        assert s.do("/rollback") == "rolled back last turn (files rolled back)" and look(root) == was
    assert s.do("/rollback") == "no checkpoint to restore"


def test_an_undo_before_it_does_not_get_in_its_way(session, root):
    was = look(root)
    turn(session, edit("a.txt", "1\n"), command("echo 2 > a.txt; rm gone.txt"), edit("a.txt", "3\n"))
    assert session.do("/undo").startswith("reverted a.txt")
    assert "kept" not in session.do("/rollback") and look(root) == was


def test_what_you_change_between_two_steps_stays(session, root):
    turn(session, edit("a.txt", "1\n"), lambda ws: [(root / n).write_text("mine\n") for n in ("mine.txt", "a.txt")], command())
    assert session.do("/rollback") == "rolled back last turn (files rolled back; kept a.txt, changed after mentat's edit)"
    assert (root / "a.txt").read_text() == (root / "mine.txt").read_text() == "mine\n" and (root / "old/x").exists()


def test_what_you_change_while_a_card_waits_stays(session, root):
    def yes(*a, **k):
        (root / "mine.txt").write_text("mine\n")
        (root / "gone.txt").write_text("mine\n")
        return True
    session.agent.ui.approve_command = yes
    turn(session, command())
    session.do("/rollback")
    assert (root / "gone.txt").read_text() == (root / "mine.txt").read_text() == "mine\n" and (root / "old/x").exists()


def test_only_steps_that_changed_something_are_noted(session):
    turn(session, command("true"), edit("a.txt", "1\n"), command("cat a.txt"))
    noted = session.agent.messages[1]["steps"]
    assert len(noted) == 1 and len(noted[0]) == 2


def test_a_worktree_and_a_ghost_chat_keep_no_states(tmp_path):
    (repo := tmp_path / "repo").mkdir()
    _repo(repo)
    s = again(repo, tmp_path)
    turn(s, edit("a.txt", "1\n"), command("echo 2 > b.txt"))
    assert s.agent.messages[1]["steps"] == []
    (plain := tmp_path / "plain").mkdir()
    s = again(plain, tmp_path / "logs")
    s.run({"type": "set_incognito", "on": True})
    turn(s, edit("a.txt", "1\n"), command("echo 2 > b.txt"))
    assert "steps" not in s.agent.messages[1] and s.do("/rollback").startswith("rolled back") and not (plain / "a.txt").exists()
    assert not any(undostore.Store(p).file.exists() for p in (repo, plain))


@pytest.mark.parametrize("fails", [undostore.Refused("Too big."), OSError(errno.ENOSPC, "No space left on device")])
def test_without_a_state_the_edits_go_back_and_it_says_so(session, root, monkeypatch, fails):
    def take(self, label=""):
        raise fails
    monkeypatch.setattr(undostore.Store, "take", take)
    turn(session, edit("a.txt", "1\n"), command("rm gone.txt"))
    assert session.agent.messages[1]["steps"] == [[]]
    assert session.do("/rollback") == f"rolled back last turn (files rolled back; {GAP})"
    assert (root / "a.txt").read_text() == "a.txt 0\n" and not (root / "gone.txt").exists()


def test_a_full_disk_part_way_leaves_the_chat_to_try_again(session, root, monkeypatch):
    was = look(root)
    turn(session, command("rm gone.txt"), command("rm a.txt"))
    said, real, calls = len(session.agent.messages), undostore.Store.back, []

    def back(self, a, b):
        calls.append(a)
        if len(calls) == 2:
            raise OSError(errno.ENOSPC, "No space left on device", "gone.txt")
        return real(self, a, b)
    monkeypatch.setattr(undostore.Store, "back", back)
    assert session.do("/rollback") == "Not everything is back yet, so do it again when this is solved: gone.txt: No space left on device"
    assert len(session.agent.messages) == said
    assert session.do("/rollback") == "rolled back last turn (files rolled back)" and look(root) == was


def test_states_that_are_forgotten_are_not_half_used(session, root):
    turn(session, command("rm gone.txt"))
    undostore.Store(root).file.unlink()
    assert GAP in session.do("/rollback") and not (root / "gone.txt").exists()


def test_changing_an_earlier_message_takes_all_later_runs_back(session, root):
    was = look(root)
    turn(session, command())
    turn(session, command("echo x > a.txt"))
    session.run({"type": "edit_message", "mid": session.agent.messages[1]["mid"], "text": "do it better"})
    assert look(root) == was


def test_the_chat_without_a_conductor(root, tmp_path, monkeypatch):
    was = look(root)

    def chat():
        a = agent.Agent(root, "m", ui=agent.JsonUI(auto_edit=True, out=open(os.devnull, "w")), session_file=tmp_path / "d.json")
        a.ui.approve_command, a.ui.check_diagnostics = lambda *x, **k: True, lambda path: []
        a.load_session()
        return a
    a, calls = chat(), [[{"function": {"name": "run_command", "arguments": {"command": SH}}}], []]
    monkeypatch.setattr(a, "chat", lambda *x, **k: {"role": "assistant", "content": "ok", "tool_calls": calls.pop(0) if calls else []})
    a.run("do it")
    assert look(root) != was and a.ws.steps is None
    a = chat()
    assert a.rollback_turn().startswith("rolled back turn (reverted ") and look(root) == was and len(a.messages) == 1


def test_names_are_few_and_can_be_printed():
    assert runsteps.named([os.fsdecode(b"\xff")]) == "\\xff"
    assert runsteps.named("abcdefg") == "a, b, c, d, e and 2 more"


def test_a_folder_of_links_says_that_it_keeps_nothing(tmp_path, monkeypatch):
    ws = agent.Workspace(tmp_path, agent.TerminalUI(allow=[], auto_edit=True, color=False))
    monkeypatch.setattr(runsteps.links, "of", lambda root: ["a"])
    steps = Steps(pairs := [])
    steps.begin(ws)
    steps.end()
    assert pairs == [[]]


def test_a_repository_that_gets_no_worktree_keeps_states(root, tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)     # without a commit
    was = look(root)
    s = again(root, tmp_path)
    turn(s, edit("a.txt", "1\n"), command())
    s.do("/rollback")
    assert {k: v for k, v in look(root).items() if not k.startswith(".git")} == {k: v for k, v in was.items() if not k.startswith(".git")}
