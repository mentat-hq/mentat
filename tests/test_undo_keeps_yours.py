"""/undo and a rollback take back mentat's edits, never what you saved after them."""

from pathlib import Path

import pytest

from mentat import agent, rewind


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=["python3"], auto_edit=True, color=False)

    def approve_command(self, *a, **k):
        return True


@pytest.fixture
def ws(tmp_path: Path):
    (tmp_path / "a.txt").write_text("x = 1\n")
    return agent.Workspace(tmp_path.resolve(), _UI())


@pytest.mark.parametrize("yours", ["x = 2\nmine = 1\n", None])
def test_a_file_changed_or_deleted_after_the_edit_is_left_alone(ws, yours):
    f = ws.root / "a.txt"
    ws.replace_in_file("a.txt", "x = 1", "x = 2")
    ws.write_file("new.txt", "n\n")
    f.unlink()
    if yours:
        f.write_text(yours)
    assert ws.undo_step() == "reverted new.txt" and not (ws.root / "new.txt").exists()
    assert ws.undo_step() == "kept a.txt, changed after mentat's edit"
    assert (f.read_text() if f.exists() else None) == yours
    assert ws.undo_step() == "nothing to undo"


def test_a_file_mentat_made_and_you_filled_is_not_deleted(ws):
    ws.write_file("new.txt", "n\n")
    (ws.root / "new.txt").write_text("n\nmine\n")
    assert ws.undo_step().startswith("kept new.txt") and (ws.root / "new.txt").read_text() == "n\nmine\n"


def test_your_change_between_two_edits_stops_the_undo_there(ws):
    f = ws.root / "a.txt"
    ws.replace_in_file("a.txt", "x = 1", "x = 2")
    f.write_text("x = 2\nmine = 1\n")
    ws.replace_in_file("a.txt", "x = 2", "x = 3")
    assert ws.undo_to(0) == ([], "kept a.txt, changed after mentat's edit")
    assert f.read_text() == "x = 2\nmine = 1\n"


def test_what_mentats_own_command_changed_is_taken_back(ws):
    f = ws.root / "a.txt"
    ws.replace_in_file("a.txt", "x = 1", "x=2")
    assert "exit code 0" in ws.run_command("""python3 -c "open('a.txt', 'w').write('x = 2')" """)
    assert f.read_text() == "x = 2"
    assert ws.undo_step() == "reverted a.txt" and f.read_text() == "x = 1\n"


def test_a_command_does_not_make_your_change_mentats(ws):
    ws.replace_in_file("a.txt", "x = 1", "x = 2")
    (ws.root / "a.txt").write_text("mine\n")
    ws.run_command("python3 -c 1")
    assert ws.undo_step().startswith("kept") and (ws.root / "a.txt").read_text() == "mine\n"


def test_a_rolled_back_turn_says_what_it_kept(tmp_path: Path):
    (tmp_path / "a.txt").write_text("x = 1\n")
    a = agent.Agent(tmp_path, "gpt-oss:20b", _UI())
    a.checkpoints.append((len(a.messages), 0))
    a.ws.replace_in_file("a.txt", "x = 1", "x = 2")
    a.ws.write_file("new.txt", "n\n")
    (tmp_path / "a.txt").write_text("mine\n")
    assert a.rollback_turn() == "rolled back turn (reverted new.txt; kept a.txt, changed after mentat's edit)"
    assert (tmp_path / "a.txt").read_text() == "mine\n"


@pytest.mark.parametrize("made", [False, True])
def test_a_new_file_of_yours_where_mentat_removed_one_stays(ws, made):
    name = "new.txt" if made else "a.txt"
    ws.write_file(name, "x = 2\n")
    ws.run_command(f"""python3 -c "import os; os.remove('{name}')" """)
    assert not (ws.root / name).exists()
    (ws.root / name).write_bytes(b"\xff mine")
    assert ws.undo_step().startswith("kept") and (ws.root / name).read_bytes() == b"\xff mine"


def test_an_edit_you_took_back_yourself_does_not_stop_the_one_before(ws):
    ws.replace_in_file("a.txt", "x = 1", "x = 2")
    ws.replace_in_file("a.txt", "x = 2", "x = 3")
    (ws.root / "a.txt").write_text("x = 2\n")
    assert ws.undo_to(0) == (["a.txt"], "") and (ws.root / "a.txt").read_text() == "x = 1\n"


def test_a_kept_edit_needs_its_tests_again(ws):
    ws.replace_in_file("a.txt", "x = 1", "x = 2")
    ws.tests_ok_at = 1
    ws.write_file("b.txt", "b\n")
    (ws.root / "b.txt").write_text("mine\n")
    ws.undo_step()
    assert ws.tests_ok_at is None


def test_editing_an_old_message_says_what_every_turn_kept(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", _UI())
    at = len(a.messages)
    for name in ("a.txt", "b.txt", "c.txt"):
        a.checkpoints.append((len(a.messages), len(a.ws.undo)))
        a.messages.append({"role": "user", "content": name})
        a.ws.write_file(name, "x\n")
        if name != "b.txt":
            (tmp_path / name).write_text("mine\n")
    assert rewind._undo_in_place(a, at) == "files rolled back; kept c.txt, a.txt, changed after mentat's edit"
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == ["a.txt", "c.txt"]
