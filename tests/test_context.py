"""Context pane store (src/mentat/context.py): pins, notes, saved items and the block the model gets."""

import os
import threading
from pathlib import Path

import pytest

from mentat import context as ctx


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "small.py").write_text("def a():\n    return 1\n")
    big = "\n".join(f"def f{i}():\n    return {i}\n" for i in range(400))
    (root / "src" / "big.py").write_text(big)
    (root / "docs").mkdir()
    (root / "docs" / "a.md").write_text("# A\n")
    return root


def test_store_lives_next_to_sessions_and_is_keyed_by_folder(proj, tmp_path):
    s = ctx.Store(proj)
    assert s.dir.parent == tmp_path / "data" / "mentat" / "context"
    assert s.dir.name == ctx.key(proj) and len(s.dir.name) == 16
    assert ctx.model_block(proj) == ""  # nothing stored, nothing sent


def test_pins_small_whole_big_outline_folder_list(proj):
    s = ctx.Store(proj)
    s.pin("src/small.py")
    s.pin(str(proj / "src" / "big.py"))
    s.pin("docs")
    s.pin("src/big.py", 3, 4)
    block = s.model_block()
    assert "Pinned file src/small.py:\ndef a():" in block
    assert "Pinned file src/big.py (outline" in block and "f0:1" in block and "return 399" not in block
    assert "Pinned folder docs:\na.md" in block
    assert "Pinned lines src/big.py 3-4:\n3: \n4: def f1():" in block
    kinds = [p["how"] for p in s.summary()["pins"]]
    assert kinds == ["whole", "outline", "list", "lines"]


def test_pin_outside_folder_is_refused(proj, tmp_path):
    (tmp_path / "secret.txt").write_text("x")
    with pytest.raises(ValueError):
        ctx.Store(proj).pin(str(tmp_path / "secret.txt"))


def test_notes_newest_first_dedup_and_unpin(proj):
    s = ctx.Store(proj)
    s.add_note("Use uv, never pip")
    s.add_note("No layout shift", by="mentat")
    s.add_note("Use uv,   never pip")
    notes = s.load()["notes"]
    assert [n["text"] for n in notes] == ["Use uv, never pip", "No layout shift"]
    assert notes[1]["by"] == "mentat"
    assert s.remove_note(0) and not s.remove_note(5)
    with pytest.raises(ValueError):
        s.add_note("   ")


def test_saved_items_are_named_not_inlined(proj):
    s = ctx.Store(proj)
    a = s.save_item("Bench Dec 17", "# 11 of 15\n" + "x" * 5000, kind="report", by="mentat")
    b = s.save_item("shot.png", b"\x89PNG....")
    assert a["name"] == "Bench Dec 17.md" and b["kind"] == "screenshot"
    block = s.model_block()
    assert "shot.png (screenshot)" in block and "Bench Dec 17.md (report)" in block and "xxxx" not in block
    assert s.read_saved("Bench Dec 17.md").startswith("# 11 of 15")
    assert "image" in s.read_saved("shot.png")
    assert s.read_saved("nope").startswith("error")
    assert s.remove_saved("shot.png") and not (s.saved_dir / "shot.png").exists()


def test_block_stays_inside_budget(proj):
    s = ctx.Store(proj)
    for i in range(40):
        s.add_note(f"note {i} " + "word " * 50)
    s.pin("src/small.py")
    block = s.model_block(budget=300)
    assert ctx.tokens(block) <= 300
    assert "note 39" in block  # newest first


def test_cli_and_panel_share_the_store(proj):
    ctx.Store(proj).add_note("shared")
    assert "shared" in ctx.Store(Path(str(proj) + "/")).model_block()


def test_agent_tools_and_panel_reply(proj, monkeypatch):
    from mentat import agent as agent_mod

    class Fake:
        incognito = False
        context = 32768
        def __init__(self):
            self.ws = type("W", (), {"root": proj})()
            self.ui = None
            self.systems, self.on_saved = 0, lambda name: None
        def _system(self):
            self.systems += 1
        context_tool = agent_mod.Agent.context_tool

    a = Fake()
    assert a.context_tool("note", {"text": "tests need -q"}).startswith("noted")
    assert "saved plan.md (plan)" in a.context_tool("save_item", {"file": "plan.md", "content": "1. x", "kind": "plan"})
    assert a.context_tool("read_saved", {"file": "plan.md"}) == "1. x"
    a.incognito = True
    assert a.context_tool("note", {"text": "x"}).startswith("not saved")
    r = agent_mod.context_reply(a, {"op": "pin", "path": "src/small.py"})
    c = r["context"]
    assert r["type"] == "context" and not r["error"] and a.systems == 1
    assert c["pins"][0]["path"] == "src/small.py" and c["notes"][0]["by"] == "mentat"
    assert any(x["label"] == "Your rules" for x in c["rules"]) and c["window"] == 32768
    assert agent_mod.context_reply(a, {"op": "pin", "path": "/etc/passwd"})["error"]
    assert "Context the person keeps" in agent_mod.project_context(proj)


def test_a_pin_stays_in_the_project(proj, tmp_path):
    """A pinned file that was replaced by a link, or a changed list of pins, sends nothing from elsewhere."""
    s, away = ctx.Store(proj), tmp_path / "away"
    away.mkdir()
    (away / "a.txt").write_text("made-up secret\n")
    s.pin("src/small.py"), s.pin("docs")
    (proj / "src" / "small.py").unlink()
    (proj / "src" / "small.py").symlink_to(away / "a.txt")
    (proj / "docs" / "a.md").unlink(), (proj / "docs").rmdir()
    (proj / "docs").symlink_to(away)
    data = s.load()
    data["pins"] += [{"path": str(away / "a.txt"), "kind": "file"}, {"path": "../away", "kind": "folder"}, {"path": "../away/a.txt", "kind": "lines", "start": 1}]
    s._write(data)
    assert "made-up" not in s.model_block() and "a.txt," not in s.model_block() and [p["how"] for p in s.summary()["pins"]] == ["missing"] * 5
    for name in ("id_rsa", ".npmrc", ".env", "secrets.json"):
        (proj / name).write_text("made-up secret\n")
        (proj / "src" / "small.py").unlink()
        (proj / "src" / "small.py").symlink_to(proj / name)
        assert "made-up" not in s.model_block(), name
    (proj / "src" / "small.py").unlink()
    (proj / "src" / "small.py").symlink_to(proj / "src" / "small.py")   # to itself
    assert "small.py" in s.model_block()
    (proj / "src" / "small.py").unlink()
    os.mkfifo(proj / "src" / "small.py")   # reading it would wait for good
    assert "small.py" in s.model_block()


def test_a_pin_that_changes_while_it_is_read_sends_nothing_else(proj, tmp_path):
    s, pin = ctx.Store(proj), proj / "src" / "small.py"
    (proj / ".env").write_text("made-up secret\n")
    (tmp_path / "away.txt").write_text("made-up secret\n")
    s.pin("src/small.py")
    text, stop = pin.read_text(), threading.Event()

    def swap():
        n = 0
        while not stop.is_set():
            new = tmp_path / f"new{(n := n + 1) % 3}"
            new.unlink(missing_ok=True)
            new.write_text(text) if n % 3 == 0 else new.symlink_to(proj / ".env" if n % 3 == 1 else tmp_path / "away.txt")
            new.replace(pin)
    t = threading.Thread(target=swap)
    t.start()
    try:
        sent = [s._pin_text({"path": "src/small.py"})[1] for _ in range(3000)]
    finally:
        stop.set()
        t.join()
    assert set(sent) == {text, "(missing)"}
