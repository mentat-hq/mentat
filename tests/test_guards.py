"""#382: harness guards in code: EMPTY_DONE (off | shadow | on), and the re-read guard."""
from pathlib import Path

from mentat import churn, guards


def _trips():
    got: list[str] = []
    return got, got.append


def test_modes_and_defaults(monkeypatch):
    for n in guards.NAMES:
        monkeypatch.delenv(f"MENTAT_{n}", raising=False)
    assert guards.mode("EMPTY_DONE") == "shadow"
    assert "TRIMMED_REREAD" not in guards.trace_switches()   # deleted Dec 23: failed its deciding test
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "1")
    sw = guards.trace_switches()
    assert sw["EMPTY_DONE"] and not sw["EMPTY_DONE_SHADOW"]


def test_empty_done_nudges_once_when_a_claimed_change_changed_nothing(monkeypatch):
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "on")
    got, trip = _trips()
    g = guards.EmptyDone("fix the off-by-one in parse()", undo_len=3)
    assert g.check("I've fixed the off-by-one in parse().", [], 3, ("read_file",), trip) == guards.EMPTY_DONE_NOTE
    assert got == ["empty_done"]
    assert g.check("I've fixed it.", [], 3, (), trip) == ""          # once per task
    assert got == ["empty_done"]


def test_empty_done_stays_quiet_when_something_changed_or_nothing_was_claimed(monkeypatch):
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "on")
    got, trip = _trips()
    claim = "I've updated the README."
    assert guards.EmptyDone("update the README", 0).check(claim, [], 1, (), trip) == ""        # an edit was saved
    edit = [{"kind": "edit", "what": "README.md", "status": "ok"}]
    assert guards.EmptyDone("update the README", 0).check(claim, edit, 0, (), trip) == ""
    sed = [{"kind": "command", "what": "sed -i 's/a/b/' README.md && pytest", "status": "failed"}]
    assert guards.EmptyDone("update the README", 0).check(claim, sed, 0, (), trip) == ""   # may write, any status
    gh = [{"kind": "command", "what": "gh pr create --fill", "status": "ok"}]
    assert guards.EmptyDone("make a PR", 0).check("I've created the PR.", gh, 0, (), trip) == ""
    ssh = ("read_file", "remote_write")                     # ssh writes leave no action entry: the tool name tells
    assert guards.EmptyDone("set the hostname on box1", 0).check("I've updated it.", [], 0, ssh, trip) == ""
    # questions, or no change claimed
    assert guards.EmptyDone("what does parse() return?", 0).check("I've checked: it returns a list.", [], 0, (), trip) == ""
    assert guards.EmptyDone("did you add the test?", 0).check("Yes, I added it earlier.", [], 0, (), trip) == ""
    assert guards.EmptyDone("fix parse()", 0).check("I checked parse(): nothing needed changing.", [], 0, (), trip) == ""
    assert guards.EmptyDone("fix parse()", 0).check("The bug was added in v2 by someone.", [], 0, (), trip) == ""
    assert guards.EmptyDone("make sure tests pass", 0).check("Done. All 12 tests pass.", [], 0, (), trip) == ""
    assert guards.EmptyDone("fix parse()", 0).check("Updated plan: read parse() first.", [], 0, (), trip) == ""
    assert guards.EmptyDone("fix parse()", 0, plan=True).check("I've fixed it.", [], 0, (), trip) == ""   # ask mode
    assert got == []


def test_empty_done_catches_other_ways_of_claiming(monkeypatch):
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "shadow")
    for reply in ("I've made the change to parse().", "parse() has been updated.",
                  "Here is the updated code:\n```py\ndef parse(): ...\n```", "We have now fixed the bug."):
        got, trip = _trips()
        assert guards.EmptyDone("fix parse()", 0).check(reply, [], 0, ("read_file", "search"), trip) == ""
        assert got == ["empty_done_shadow"], reply
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "off")
    got, trip = _trips()
    guards.EmptyDone("fix parse()", 0).check("I've fixed it.", [], 0, (), trip)
    assert got == []


def test_empty_done_read_only_commands_do_not_count_as_changes(monkeypatch):
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "on")
    got, trip = _trips()
    reads = [{"kind": "command", "what": c, "status": "ok"} for c in (
        "grep -rn parse src", "git diff", "uv run pytest -q tests/test_x.py", "sed -n 1,20p a.py",
        "node --check x.js", "cat a.py | head -5", "python3 -m pytest 2>&1 | tail -3")]
    assert guards.EmptyDone("fix parse()", 0).check("I fixed parse().", reads, 0, ("run_command",), trip)
    for c in ('cd src && grep -n "foo|bar" x.py', "find . -name '*.py' 2>/dev/null", "git --no-pager diff",
              "python -c 'print(1)'", "ruff check src", "npm test", "timeout 60 pytest -q", "awk '{print $1}' f",
              "nl -ba a.py | sed -n 5,9p", "ls -la", "uv run --group dev pytest -q"):
        assert not guards._writes(c), c
    for c in ("echo hi > a.txt", "npm install", "sed -i s/a/b/ f", "git commit -m x", "cp a b", "patch -p1 < x",
              "printf x >> f", "cat a | tee b", "python3 script.py", "make"):
        assert guards._writes(c), c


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


def test_agent_run_empty_done_nudge_is_in_the_trace(tmp_path, monkeypatch):
    from mentat import agent as agent_mod

    monkeypatch.setenv("MENTAT_EMPTY_DONE", "on")
    events: list[dict] = []
    ui = agent_mod.JsonUI(auto_edit=True)
    ui.emit = events.append
    a = agent_mod.Agent(tmp_path, "m", ui, incognito=True)
    a.auto_checks = False
    replies = iter([{"role": "assistant", "content": "I've fixed the typo in a.txt."},
                    {"role": "assistant", "content": "Nothing needed changing: a.txt has no typo."}])
    sent: list[list[dict]] = []

    def fake_chat():
        sent.append(list(a.messages))
        return next(replies)

    monkeypatch.setattr(a, "chat", fake_chat)
    assert a.run("fix the typo in a.txt") == "Nothing needed changing: a.txt has no typo."
    assert sent[1][-1]["content"] == guards.EMPTY_DONE_NOTE
    rec = next(e["trace"] for e in events if e.get("type") == "trace")
    assert rec["guards"] == {"empty_done": 1} and rec["switches"]["EMPTY_DONE"] is True
