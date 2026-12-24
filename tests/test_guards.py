"""#382: the re-read guard, and what a compaction makes the run forget."""
from pathlib import Path

from mentat import churn, guards


def _trips():
    got: list[str] = []
    return got, got.append


def _read(g: churn.RereadGuard, p: Path, a: int, b: int) -> tuple[str, dict]:
    args = {"path": "f.py", "start": a, "end": b}
    note = g.check(args, p)
    msg = {"role": "tool", "content": "x"}
    if not note:
        g.record(args, p, "\n".join(f"{n}: def f{n}():" for n in range(a, b + 1)))
        g.bind(msg)
    return note, msg


def test_a_masked_read_counts_as_unread(tmp_path):
    p = tmp_path / "f.py"
    p.write_text("\n".join(f"def f{n}(): pass" for n in range(1, 60)))
    got, trip = _trips()
    g = churn.RereadGuard()
    _, msg = _read(g, p, 1, 40)
    g.masked({"role": "tool", "content": "x"})      # another message (equal, not the same): nothing removed
    assert g.files["f.py"]["reads"] != []
    g.masked(msg)
    assert _read(g, p, 1, 40)[0] == ""
    assert _read(g, p, 1, 40)[0] == ""
    assert _read(g, p, 1, 40)[0].startswith("NOT READ")   # 3rd unmasked read
    g.forget_messages()
    assert got == [] and g.by_msg == []


def test_after_compaction_forgets_messages(tmp_path):
    from mentat import agent as agent_mod, memory

    a = agent_mod.Agent(tmp_path, "m", agent_mod.JsonUI(auto_edit=True), incognito=True)
    a.wm = memory.WorkingMemory(tmp_path)
    a.wm.by_msg = {1: "x"}
    a.rereads = churn.RereadGuard()
    a.rereads.by_msg = [({}, ("f.py", 1, 2, "h"))]
    a.messages = [{"role": "system", "content": ""}, {"role": "user", "content": "fix parse()"}]
    guards.after_compaction(a)
    assert a.wm.by_msg == {} and a.rereads.by_msg == [] and a.messages[-1]["content"] == "fix parse()"
