"""#382: harness guards in code: EMPTY_DONE, TRIMMED_REREAD, AUTO_NOTES (off | shadow | on)."""
from pathlib import Path

from mentat import churn, guards


def _trips():
    got: list[str] = []
    return got, got.append


def test_modes_and_defaults(monkeypatch):
    for n in guards.NAMES:
        monkeypatch.delenv(f"MENTAT_{n}", raising=False)
    assert guards.mode("EMPTY_DONE") == "shadow" and guards.mode("TRIMMED_REREAD") == "shadow"
    assert guards.mode("AUTO_NOTES") == "off"
    assert guards.trace_switches()["TRIMMED_REREAD_SHADOW"]
    assert not guards.trace_switches(read_ledger=True)["TRIMMED_REREAD_SHADOW"]   # READ_LEDGER replaces it
    monkeypatch.setenv("MENTAT_EMPTY_DONE", "1")
    monkeypatch.setenv("MENTAT_TRIMMED_REREAD", "off")
    sw = guards.trace_switches()
    assert sw["EMPTY_DONE"] and not sw["EMPTY_DONE_SHADOW"]
    assert not sw["TRIMMED_REREAD"] and not sw["TRIMMED_REREAD_SHADOW"]
    assert sw["AUTO_NOTES"] is False and "AUTO_NOTES_SHADOW" not in sw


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
        g.went_through(args)
        g.record(args, p, "\n".join(f"{n}: def f{n}():" for n in range(a, b + 1)))
        g.bind(msg)
    return note, msg


def test_trimmed_reread_gives_the_saved_note_then_the_text(tmp_path):
    p = tmp_path / "f.py"
    p.write_text("\n".join(f"def f{n}(): pass" for n in range(1, 60)))
    got, trip = _trips()
    g = churn.RereadGuard(trimmed="on", trip=trip)
    _, msg = _read(g, p, 1, 40)
    g.masked({"role": "tool", "content": "x"})      # another message (equal, not the same): nothing removed
    assert _read(g, p, 5, 30)[0] == ""
    g = churn.RereadGuard(trimmed="on", trip=trip)
    _, msg = _read(g, p, 1, 40)
    g.masked(msg)                                   # trim() removed that output
    note, _ = _read(g, p, 5, 30)
    assert note.startswith("NOT READ") and "removed to save space" in note and g.kind == "trimmed_reread"
    assert _read(g, p, 5, 30)[0] == ""              # asking again right away gets the text
    assert g.masked_reads["f.py"] == [(1, 4), (31, 40)]   # lines in view again are not "removed" any more
    assert _read(g, p, 32, 40)[0].startswith("NOT READ")   # the rest of the removed range still is
    p.write_text(p.read_text() + "\n# changed\n")   # a changed file: removals no longer apply
    assert _read(g, p, 32, 40)[0] == ""
    assert got == []


def test_trimmed_reread_shadow_counts_only_reads_that_ran(tmp_path):
    p = tmp_path / "f.py"
    p.write_text("\n".join(f"def f{n}(): pass" for n in range(1, 60)))
    got, trip = _trips()
    g = churn.RereadGuard(trimmed="shadow", trip=trip)
    _, msg = _read(g, p, 1, 40)
    g.masked(msg)
    assert _read(g, p, 1, 40)[0] == "" and got == ["trimmed_reread_shadow"]
    _, msg = _read(g, p, 1, 40)                      # in view again: no new trip
    assert got == ["trimmed_reread_shadow"]
    g.masked(msg)
    g.check({"path": "f.py", "start": 1, "end": 40}, p)   # would trip, but another guard answered it
    g.went_through({"command": "ls"})                     # the next call is something else
    assert got == ["trimmed_reread_shadow"]


def test_trimmed_reread_off_keeps_the_old_rule(tmp_path):
    p = tmp_path / "f.py"
    p.write_text("\n".join(f"def f{n}(): pass" for n in range(1, 60)))
    got, trip = _trips()
    g = churn.RereadGuard(trip=trip)
    _, msg = _read(g, p, 1, 40)
    g.masked(msg)
    assert _read(g, p, 1, 40)[0] == ""
    assert _read(g, p, 1, 40)[0] == ""
    assert _read(g, p, 1, 40)[0].startswith("NOT READ") and g.kind == "reread"   # 3rd unmasked read
    g.forget_messages()
    assert got == [] and g.by_msg == []


def test_auto_note_lists_the_newest_facts():
    class WM:
        facts = {str(i): f"fact {i}" for i in range(30)}
    note = guards.auto_note(WM())
    assert note.startswith("(Notes mentat wrote") and "- fact 29" in note
    assert "- fact 9\n" not in note and note.count("\n- ") == guards.AUTO_NOTES_MAX
    assert guards.auto_note(type("E", (), {"facts": {}})()) == ""


def test_after_compaction_adds_notes_to_the_task_and_forgets_messages(tmp_path, monkeypatch):
    from mentat import agent as agent_mod, memory, trace

    monkeypatch.setenv("MENTAT_AUTO_NOTES", "on")
    a = agent_mod.Agent(tmp_path, "m", agent_mod.JsonUI(auto_edit=True), incognito=True)
    a.trace = trace.Trace("m", "agent")
    a.wm = memory.WorkingMemory(tmp_path)
    a.wm.facts = {"k": "searched parse: no matches"}
    a.wm.by_msg = {1: "x"}
    a.rereads = churn.RereadGuard()
    a.rereads.by_msg = [({}, ("f.py", 1, 2, "h"))]
    a.messages = [{"role": "system", "content": ""}, {"role": "user", "content": "fix parse()"}]
    guards.after_compaction(a)
    assert "- searched parse: no matches" in a.messages[-1]["content"]
    assert a.wm.by_msg == {} and a.rereads.by_msg == [] and a.trace.guards == {"auto_notes": 1}
    a.wm.facts = {"k2": "read parse.py: lines 1-20"}
    guards.after_compaction(a)
    assert a.messages[-1]["content"].count("(Notes mentat wrote from your tool results before the compaction.") == 1
    assert "- read parse.py: lines 1-20" in a.messages[-1]["content"]
    assert "- searched parse: no matches" not in a.messages[-1]["content"]
    a.working_memory = True                                   # WORKING_MEMORY already uses the facts
    a.messages[-1]["content"] = "fix parse()"
    guards.after_compaction(a)
    assert a.messages[-1]["content"] == "fix parse()"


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
