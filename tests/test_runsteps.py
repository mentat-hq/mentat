"""/rollback without a worktree takes back all that a run did, also what its commands changed or deleted, after a restart too."""

from __future__ import annotations

import errno
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import agent, chatswitch, guards, runsteps, undostore, workspace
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
    def take(self, label="", within=None, since=None):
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

    def back(self, a, b, later):
        calls.append(a)
        if len(calls) == 2:
            raise OSError(errno.ENOSPC, "No space left on device", "gone.txt")
        return real(self, a, b, later)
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


def direct(root: Path, tmp_path: Path, *commands: str, **kw) -> agent.Agent:
    """A chat without a conductor whose model runs these commands."""
    a = agent.Agent(root, "m", ui=agent.JsonUI(auto_edit=True, out=open(os.devnull, "w")), session_file=tmp_path / "d.json", **kw)
    a.ui.approve_command, a.ui.check_diagnostics = lambda *x, **k: True, lambda path: []
    a.load_session()
    calls = [[{"function": {"name": "run_command", "arguments": {"command": c}}}] for c in commands]
    a.chat = lambda *x, **k: {"role": "assistant", "content": "ok", "tool_calls": calls.pop(0) if calls else []}
    return a


def test_the_chat_without_a_conductor(root, tmp_path):
    was = look(root)
    a = direct(root, tmp_path, SH)
    a.run("do it")
    assert look(root) != was and a.ws.steps is None
    a = direct(root, tmp_path)
    assert a.rollback_turn().startswith("rolled back turn (reverted ") and look(root) == was and len(a.messages) == 1


def test_a_condensed_chat_says_what_it_can_not_take_back(root, tmp_path):
    a = direct(root, tmp_path, "rm gone.txt")
    a.run("do it")
    guards.condense(a, mid_run=False)
    assert GAP in a.rollback_turn()


def test_a_full_disk_at_the_end_still_ends_the_run(root, tmp_path, monkeypatch):
    a = direct(root, tmp_path, "rm gone.txt")

    def full():
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(a, "save_session", full)
    with pytest.raises(OSError, match="No space"):
        a.run("do it")
    assert not a.busy


def test_a_ghost_chat_without_a_conductor_keeps_nothing(root, tmp_path):
    a = direct(root, tmp_path, "rm gone.txt", incognito=True)
    a.run("do it")
    assert not (root / "gone.txt").exists() and "steps" not in a.messages[1] and not undostore.Store(root).file.exists()


def test_whatever_fails_at_the_end_the_report_comes(session, monkeypatch):
    def start(**kw):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(runsteps, "threading", type("T", (), {"Thread": start}))
    turn(session, edit("a.txt", "1\n"))
    assert not session.conductor.busy


def test_what_you_change_while_a_command_asks_again_stays(session, root, monkeypatch):
    cards, logs = [], ["it pushes to main"]
    monkeypatch.setattr(workspace, "read_guard_log", lambda stopped: logs.pop(0) if logs else "")

    def yes(*a, **k):
        cards.append(a)
        if len(cards) == 2:
            for name in ("mine.txt", "a.txt"):
                (root / name).write_text("mine\n")
        return True
    session.agent.ui.approve_command = yes
    turn(session, lambda ws: ws.run_command("rm gone.txt"))
    session.do("/rollback")
    assert len(cards) == 2 and (root / "a.txt").read_text() == (root / "mine.txt").read_text() == "mine\n" and (root / "gone.txt").exists()


def test_no_state_in_between_is_left(session, root):
    (root / "fix.sh").write_text("echo 2 > a.txt\n")
    was = look(root)
    turn(session, edit("a.txt", "1\n"), command("sh fix.sh"), lambda ws: ws.read_file("a.txt"), edit("a.txt", "a.txt 0\n"))
    session.do("/rollback")
    assert look(root) == was


def test_after_two_undos_nothing_is_called_kept(session, root):
    was = look(root)
    turn(session, edit("a.txt", "1\n"), edit("a.txt", "2\n"), edit("a.txt", "3\n"))
    session.do("/undo")
    session.do("/undo")
    assert "kept" not in session.do("/rollback") and look(root) == was


def test_a_slow_disk_never_holds_a_run_up(session, root, tmp_path, monkeypatch):
    tries = []
    monkeypatch.setattr(runsteps, "ONE", 0)
    monkeypatch.setattr(undostore, "_Scan", lambda *a, real=undostore._Scan: tries.append(1) or real(*a))
    turn(session, edit("a.txt", "1\n"), command("rm gone.txt"), command("echo 2 > b.txt"))
    turn(again(root, tmp_path), command("rm data.bin"))     # the next mentat doesn't wait again either
    assert len(tries) == 1
    assert session.do("/rollback") == f"rolled back last turn (files rolled back; {GAP})"


class Clock:
    """Each state reads for `cost` seconds, and first waits `wait` for a store in use."""
    def __init__(self, monkeypatch, cost=0.0, wait=0.0):
        self.now, self.cost, self.wait = 0.0, cost, wait
        monkeypatch.setattr(runsteps, "monotonic", lambda: self.now)

        def take(store, label="", within=None, since=None, real=undostore.Store.take):
            n = real(store, label, within, since)
            self.now += self.cost + self.wait
            store.took = self.cost
            return n
        monkeypatch.setattr(undostore.Store, "take", take)

    def steps(self, session, root, count: int, work: float) -> list:
        steps = Steps(pairs := [])
        ws = agent.Workspace(root, session.agent.ui)
        for i in range(count):
            steps.begin(ws)
            (root / "b.txt").write_text(f"{self.now} {i}")
            self.now += work
            steps.end()
        return [len(p) for p in pairs]


def test_states_get_a_small_part_of_a_run(session, root, monkeypatch):
    clock, slow = Clock(monkeypatch, cost=6), undostore.Store(root)._slow
    assert clock.steps(session, root, 9, 200) == [2] * 9 and not slow.exists()      # a tenth of a long run is fine
    assert clock.steps(session, root, 9, 1) == [2, 2, 0] and slow.exists()          # more than that isn't, and the gap is noted


def test_waiting_for_another_mentat_ends_with_the_run(session, root, monkeypatch):
    clock = Clock(monkeypatch, wait=6)
    assert clock.steps(session, root, 9, 1) == [2, 2, 0] and not undostore.Store(root)._slow.exists()
    clock.wait = 0
    assert clock.steps(session, root, 9, 1) == [2] * 9


def test_a_store_in_use_after_each_step_counts_too(session, root, monkeypatch):
    clock = Clock(monkeypatch)

    def changed(store, a, b, wait=30):
        clock.now += wait
        raise OSError(errno.EBUSY, "in use")
    monkeypatch.setattr(undostore.Store, "changed", changed)
    assert clock.steps(session, root, 9, 0) == [2] * 5 + [0] and clock.now <= 30


def test_what_came_after_the_last_state_is_not_called_undone(session, root, monkeypatch):
    clock = Clock(monkeypatch, cost=runsteps.SOME * 0.6)
    turn(session, command("rm gone.txt"), edit("a.txt", "1\n"), command("rm data.bin"), edit("a.txt", "2\n"))
    assert clock.now < 30 and [len(p) for p in session.agent.messages[1]["steps"]] == [2, 0]
    assert session.do("/rollback") == f"rolled back last turn (files rolled back; {GAP})"
    assert (root / "gone.txt").exists() and (root / "a.txt").read_text() == "a.txt 0\n" and not (root / "data.bin").exists()


def test_a_store_in_use_loses_nothing(session, root, monkeypatch):
    was = look(root)
    real = sqlite3.connect
    monkeypatch.setattr(undostore.sqlite3, "connect", lambda f, timeout=30, **k: real(f, timeout=0.2, **k))
    turn(session, command("rm gone.txt"))
    other = real(undostore.Store(root).file, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    assert "in use" in session.do("/rollback")
    steps = Steps(pairs := [])
    ws = agent.Workspace(root, session.agent.ui)
    steps.begin(ws)
    steps.end()
    other.execute("ROLLBACK")
    other.close()
    steps.begin(ws)
    (root / "b.txt").write_text("b")
    steps.end()
    assert [len(p) for p in pairs] == [0, 2]
    (root / "b.txt").unlink()
    assert session.do("/rollback").endswith("(files rolled back)") and look(root) == was


def test_a_chat_opened_again_goes_back_too(tmp_path, root):
    was = look(root)
    s = again(root, tmp_path)
    turn(s, command())
    chatswitch.start_over(s.agent, s.conductor)
    turn(s, command("echo x > other.txt"))
    assert "resumed" in s.chats.command("do it")
    assert s.do("/rollback") == "rolled back last turn (files rolled back)"
    assert look(root) == was | {"other.txt": b"x\n"}


def test_a_chat_with_a_worktree_goes_back_after_it_was_closed_unless_that_is_gone(tmp_path):
    (repo := tmp_path / "repo").mkdir()
    _repo(repo)
    s = Session(repo, tmp_path)
    s.ask("a.txt", "1\n")
    s.ask("a.txt", "2\n")
    chatswitch.start_over(s.agent, s.conductor)
    s.chats.command("a.txt")
    assert s.do("/rollback").startswith("rolled back last turn") and s.text() == "1\n"
    where = s.conductor.worktree.path
    chatswitch.start_over(s.agent, s.conductor)
    where.rename(tmp_path / "away")
    s.chats.command("a.txt")
    assert s.conductor.worktree is None and s.do("/rollback") == "no checkpoint to restore"


def test_a_message_during_a_run_begins_no_turn(session):
    from mentat import requestchat
    turn(session, edit("a.txt", "1\n"), lambda ws: requestchat.ask(session.agent, session.conductor, {"mid": "q"}, "what now?", None),
         edit("b.txt", "2\n"))
    noted = [m.get("steps") for m in session.agent.messages if m["role"] == "user"]
    assert len(noted[0]) == 2 and noted[1] is None


def test_each_step_is_saved_at_once(session, root, tmp_path):
    """mentat may be killed in the middle of the next one."""
    was, seen = look(root), []
    turn(session, command("rm gone.txt"), lambda ws: seen.append((tmp_path / "s.json").read_text()), command("rm a.txt"))
    (tmp_path / "s.json").write_text(seen[0])
    (root / "a.txt").write_bytes(was["a.txt"])
    assert again(root, tmp_path).do("/rollback").startswith("rolled back") and look(root) == was


def test_mentat_can_still_be_imported_on_windows():
    """Setup runs there, and its os has none of these."""
    gone = "import os\nfor n in ('O_DIRECTORY', 'O_NOFOLLOW', 'O_NONBLOCK'): delattr(os, n)\nimport mentat.cli"
    assert subprocess.run([sys.executable, "-c", gone], check=False).returncode == 0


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


def test_a_calculation_in_the_read_only_sandbox_keeps_no_state(root, monkeypatch):
    ws = agent.Workspace(root, agent.TerminalUI(allow=[], auto_edit=True, color=False))

    def yes(*a, **k):
        ws.ui.sandbox = workspace.ReadOnly([])
        return True
    monkeypatch.setattr(ws.ui, "approve_command", yes)
    monkeypatch.setattr(workspace, "sandbox_argv", lambda *a, **k: ["true"])
    ws.steps = Steps(pairs := [])
    monkeypatch.setattr(ws.steps, "_take", lambda root=None: pytest.fail("took a state"))
    ws.run_command("python3 -c 'print(1)'")
    assert pairs == []


@pytest.mark.parametrize("when", ["before", "check", "editor"])
def test_what_you_save_while_an_edit_is_checked_stays(session, root, monkeypatch, when):
    def mine(*a, **k):
        for name in ("old/x", "mine.txt"):
            (root / name).write_text("mine\n")
    real = workspace.edittx.EditCheck
    for name in {"before": ["before"], "check": ["after"]}.get(when, []):
        monkeypatch.setattr(real, name, lambda self, *a, do=getattr(real, name): mine() or do(self, *a))
    if when == "editor":
        session.agent.ui.check_diagnostics = lambda path: mine() or []
    turn(session, edit("a.txt", "1\n"), edit("deep/er/new.txt", "1\n"))
    assert (root / "mine.txt").exists() and session.do("/rollback") == "rolled back last turn (files rolled back)"
    assert (root / "old/x").read_text() == (root / "mine.txt").read_text() == "mine\n"
    assert (root / "a.txt").read_text() == "a.txt 0\n" and not (root / "deep").exists()


def test_an_edit_that_its_check_took_back_is_no_step(session, root, monkeypatch):
    monkeypatch.setattr(workspace.edittx.EditCheck, "after", lambda self, *a: self.reverted.append({}) or "it broke")
    was = look(root)
    turn(session, edit("a.txt", "1\n"), edit("new/f", "1\n"))
    assert len(session.agent.messages[1]["steps"]) == 1 and (root / "a.txt").read_text() == "a.txt 0\n"
    (root / "a.txt").write_text("mine\n")
    assert "kept" not in session.do("/rollback") and look(root) == {**was, "a.txt": b"mine\n"}


def test_a_file_that_grew_too_big_comes_back(session, root, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 20)
    was = look(root)
    grow = "for i in 1 2 3 4 5 6; do echo more >> a.txt; done"
    turn(session, command(grow), command(grow), command("chmod 0 gone.txt; echo x > old/CACHEDIR.TAG; rm old/x; echo 2 > old/y; echo 2 > old/z"))
    said = session.do("/rollback")
    assert said == "rolled back last turn (files rolled back; old/z can't be put back: too big, closed or a skipped folder)", said
    (root / "old/z").unlink()
    assert look(root) == was


def test_a_file_that_grew_too_big_and_that_you_changed_stays(session, root, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 20)
    turn(session, command("seq 100 > a.txt"))
    (root / "a.txt").write_text("mine " * 20)
    assert "kept a.txt, changed after mentat's edit" in session.do("/rollback") and (root / "a.txt").read_text() == "mine " * 20


def test_an_edit_that_was_refused_leaves_the_step_before_it(session, root, tmp_path):
    was, other = look(root), tmp_path / "other.txt"
    other.write_text("1\n")
    session.agent.ui.approve_edit = lambda *a, **k: other.write_text("mine\n") and True
    said = []
    turn(session, command("rm gone.txt"), lambda ws: said.append(ws._write(other, "2\n")))
    assert "nothing written" in said[0] and session.do("/rollback") == "rolled back last turn (files rolled back)" and look(root) == was


def test_a_big_file_that_became_a_folder_stops_nothing(session, root, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 20)
    turn(session, command("rm gone.txt"), command("seq 100 > a.txt"), command("rm a.txt; mkdir a.txt; echo mine > a.txt/f"))
    assert "a.txt" in session.do("/rollback") and (root / "gone.txt").exists()


def test_a_folder_that_became_a_cache_one_command_before(session, root):
    was = look(root)
    turn(session, command("echo x > old/CACHEDIR.TAG; echo 1 > old/new"), command("rm old/x; echo 2 > old/y; echo 2 > old/new"), edit("a.txt", "1\n"))
    said = session.do("/rollback")
    assert "old/new can't be put back" in said
    (root / "old/new").unlink()
    assert look(root) == was


def test_a_run_is_shown_goes_back_in_part_and_comes_again_after_a_restart(session, root, tmp_path):
    turn(session, edit("a.txt", "new\n"), command())
    first = look(root)
    messages = [m for m in again(root, tmp_path).agent.messages if "steps" in m]
    got = runsteps.seen(root, messages)
    rows = {f["path"]: f for f in got["files"]}
    assert not got["gap"] and {f["at"] for f in got["files"]} == {"now"}
    assert {p: f["state"] for p, f in rows.items()} == {"a.txt": "edited", "data.bin": "edited", "gone.txt": "deleted",
                                                        "new/deep/f": "new", "old/x": "deleted", "old/y": "deleted"}
    assert (rows["a.txt"]["added"], rows["a.txt"]["removed"]) == (1, 1) and "+new\n" in rows["a.txt"]["diff"]
    assert rows["data.bin"]["diff"] is None and rows["data.bin"]["sizes"] == [11, 256]
    done = runsteps.move(root, messages, ["gone.txt", "old/x"])
    assert done.done == ["gone.txt", "old/x"] and not (root / "old/y").exists() and (root / "a.txt").read_text() == "new\n"
    assert {f["path"] for f in runsteps.seen(root, messages)["files"] if f["at"] == "was"} == {"gone.txt", "old/x"}
    runsteps.move(root, messages, ["gone.txt", "old/x"], forward=True)
    assert look(root) == first


def test_a_run_with_a_step_that_was_not_kept_says_so(root):
    assert runsteps.seen(root, [{"steps": [[]]}, {}]) == {"files": [], "gap": True}
    assert not runsteps.move(root, [{"steps": [[1]]}], ["a.txt"]).done


def test_a_big_file_leaves_room_for_the_others_and_lines_end_as_in_git(root, monkeypatch):
    monkeypatch.setattr(runsteps, "TEXT", 50)
    monkeypatch.setattr(runsteps, "ALL_TEXT", 90)
    (root / "z.txt").write_text("1\n")
    a = undostore.Store(root).take()
    (root / "a.txt").write_text("x" * 60)
    (root / "z.txt").write_text("1\x0c2\u20283\n")
    b = undostore.Store(root).take()
    rows = {f["path"]: f for f in runsteps.seen(root, [{"steps": [[a, b]]}])["files"]}
    assert rows["a.txt"]["diff"] is None and (rows["z.txt"]["added"], rows["z.txt"]["removed"]) == (1, 1)
