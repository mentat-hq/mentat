"""#384: every agent run leaves one trace record; its shape is frozen in docs/trace-schema.md."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from mentat import trace

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "trace-schema.md").read_text()


def _doc_table(heading: str) -> set[str]:
    part = DOC.split(heading, 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `([a-z_]+)` \|", part, re.M))


def test_fields_match_the_doc():
    assert _doc_table("## Version 1 fields") | _doc_table("## Version 2") | _doc_table("## Version 3") | _doc_table("## Version 4") | _doc_table("## Version 5") == set(trace.FIELDS)
    assert trace.VERSION == 5, "bump the version only with a new section in docs/trace-schema.md"


def test_every_guard_trip_in_the_loop_is_documented():
    src = "\n".join((ROOT / "src" / "mentat" / f).read_text() for f in ("agent.py", "guards.py", "churn.py", "switches.py"))
    names = {n for call in re.findall(r"\btrip\((.*)\)\s*$", src, re.M) for n in re.findall(r'(?<!== )"([a-z_]+)"', call)}
    assert names, "the loop records no guard trips"
    missing = names - _doc_table("## Guard names")
    assert not missing, f"guard names missing from docs/trace-schema.md: {sorted(missing)}"


def test_record_counts_turns_tokens_searches_edits_and_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_TRACE_SOURCE", "bench")
    t = trace.Trace("gemma4:12b", "worker", {"SOME_SWITCH": False}, context=32768, parent_id="req1")
    t.model_call({"prompt_eval_count": 900, "prompt_eval_duration": 2_500_000_000, "eval_count": 40,
                  "eval_duration": 1_000_000_000, "done_reason": "stop"}, prompt_chars=3000)
    t.compaction()
    t.model_call({"prompt_eval_count": 50, "eval_count": 10, "done_reason": "length"})
    t.tool("search", {"pattern": "def run"}, None)
    t.tool("run_command", {"command": "grep -rn 'def run' ."}, {"kind": "command", "status": "ok"})
    t.tool("search", {"pattern": "def run"}, None, ran=False)       # a guard answered: not a search that ran
    t.tool("replace_in_file", {"path": "a.py"}, {"kind": "edit", "what": "a.py", "status": "failed"})
    t.tool("replace_in_file", {"path": "a.py"}, {"kind": "edit", "what": "a.py", "status": "ok"})
    t.tool("write_file", {"path": "a.py"}, {"kind": "edit", "what": "a.py", "status": "ok"})
    t.tool("write_file", {"path": "b.py"}, {"kind": "edit", "what": "b.py", "status": "declined"})
    t.tool("write_file", {"path": "c.py"}, {"kind": "edit", "what": "c.py", "status": "failed"}, ran=False)
    t.trims += 3
    t.guard("loop_nudge")
    t.guard("loop_nudge")
    rec = t.finish("done")
    assert list(rec) == list(trace.FIELDS)
    assert rec["schema"] == "mentat.trace" and rec["version"] == 5 and rec["role"] == "worker"
    assert rec["source"] == "bench" and rec["parent_id"] == "req1" and len(rec["run_id"]) == 16
    assert rec["context"] == 32768
    assert rec["turns"] == 2 and rec["prompt_tokens"] == [900, 50] and rec["prompt_eval_ms"] == [2500, 0]
    assert rec["prompt_chars"] == [3000, 0] and rec["done_reasons"] == ["stop", "length"]
    assert rec["eval_tokens"] == [40, 10] and rec["eval_ms"] == [1000, 0]
    assert rec["compactions"] == [1] and rec["trims"] == 3
    assert rec["tool_calls"] == 8 and rec["guarded_calls"] == 2 and rec["tools"]["search"] == 1
    assert rec["repeated_searches"] == 1          # grep for the same thing counts as the same search
    assert rec["edits"] == 2 and rec["edit_failures"] == 1 and rec["edits_declined"] == 1
    assert rec["files_edited"] == 1
    assert rec["guards"] == {"loop_nudge": 2}
    t.model_call({"eval_count": 1})
    assert t.finish("cancelled") == rec and rec["end"] == "done" and rec["turns"] == 2   # closed once, a copy
    assert rec["eval_tokens"] == [40, 10]
    json.dumps(rec)                                  # plain JSON

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("MENTAT_TRACE")
    p = trace.save(rec)
    assert p is not None and json.loads(p.read_text().splitlines()[0])["turns"] == 2
    assert trace.save(rec, incognito=True) is None
    monkeypatch.setenv("MENTAT_TRACE", "0")
    assert trace.save(rec) is None


def test_end_of_reads_the_stop_messages():
    assert trace.end_of("Stopped after 200 steps. Say 'continue' to keep going.") == "max_turns"
    assert trace.end_of("Stopped: mentat ran 12 searches since its last edit") == "search_stop"
    assert trace.end_of("Stopped: read_file kept giving the same result.") == "loop_stop"
    assert trace.end_of("Fixed it.") == "done"
    assert trace.end_of("NOT finished: checks still fail after 3 repair tries") == "unfinished"
    assert trace.Trace("m", "agent").finish("weird")["end"] == "error"


def test_agent_run_emits_one_trace(tmp_path, monkeypatch):
    """A whole run through Agent.run: one trace event with the turn and the tool call in it."""
    from mentat import agent as agent_mod

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    (tmp_path / "a.txt").write_text("hello\n")
    events: list[dict] = []
    ui = agent_mod.JsonUI(auto_edit=True)
    ui.emit = events.append
    a = agent_mod.Agent(tmp_path, "m", ui, incognito=True)
    a.auto_checks = False
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "read_file", "arguments": {"path": "a.txt"}}}]},
        {"role": "assistant", "content": "It says hello."},
    ])

    def fake_chat():
        a.trace.model_call({"prompt_eval_count": 100, "eval_count": 5})
        return next(replies)

    monkeypatch.setattr(a, "chat", fake_chat)
    assert a.run("what does a.txt say?") == "It says hello."
    recs = [e["trace"] for e in events if e.get("type") == "trace"]
    assert len(recs) == 1
    rec = recs[0]
    assert rec["end"] == "done" and rec["role"] == "agent" and rec["turns"] == 2
    assert rec["tools"] == {"read_file": 1} and rec["source"] == "use" and rec["parent_id"] == ""
    assert not (tmp_path / "data" / "mentat" / "traces").exists()   # incognito: nothing on disk


def test_v3_fields_bench_sink_and_trace_report(tmp_path, monkeypatch):
    import importlib.util
    from mentat import ctxguard

    monkeypatch.setenv("MENTAT_TASK_ID", "issue-495")
    t = trace.Trace("gemma4:12b", "worker", context=16384, parent_id="req9")
    t.approval("command", "once")
    t.approval("edit", "always")
    t.approval("bad_kind", "deny")  # ignored
    t.fail(trace.classify_error(ctxguard.ContextOverflow("too big")))
    rec = t.finish("error")
    assert rec["version"] == 5 and rec["task_id"] == "issue-495" and rec["outcome"] == ""
    assert rec["error_class"] == "context_overflow"
    assert rec["approvals"] == [{"kind": "command", "decision": "once"}, {"kind": "edit", "decision": "always"}]

    p = trace.save_bench([rec], task_id="pr342", outcome="pass", folder=tmp_path)
    assert p is not None and p.is_file()
    saved = json.loads(p.read_text().splitlines()[0])
    assert saved["task_id"] == "pr342" and saved["outcome"] == "pass"

    spec = importlib.util.spec_from_file_location("trace_report", ROOT / "scripts" / "trace_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    table = mod.render_table(mod.load_records([p]))
    assert "pr342" in table and "pass" in table and "context_overfl" in table


def test_orchestrator_emits_conductor_trace_record(tmp_path, monkeypatch):
    from mentat import agent as agent_mod, orchestrator

    events: list[dict] = []
    ui = agent_mod.JsonUI(auto_edit=True)
    ui.emit = events.append
    orch = orchestrator.Orchestrator(tmp_path, "qwen3.5:4b", ui=ui, transcript_dir=None)
    orch._chat_fn = lambda model, msgs, tools: {
        "message": {"role": "assistant", "content": "Hello!"},
        "prompt_eval_count": 120, "eval_count": 8, "done_reason": "stop",
    }
    assert orch.run("hi") == "Hello!"
    cond = [e["trace"] for e in events if e.get("type") == "trace" and e["trace"]["role"] == "conductor"]
    assert len(cond) == 1
    assert cond[0]["model"] == "qwen3.5:4b" and cond[0]["turns"] == 1 and cond[0]["end"] == "done"


def test_removed_messages_of_a_long_main_chat_are_counted(tmp_path, monkeypatch, capsys):
    """#685: the real front-model call on a chat that no longer fits, then the condensing report."""
    import importlib.util
    from mentat import agent as agent_mod, llm, orchestrator

    sent: list[dict] = []

    def reply(payload, *a, **k):
        sent.append(payload)
        return {"message": {"role": "assistant", "content": "Hello!"}, "prompt_eval_count": 5000, "eval_count": 8}

    monkeypatch.setattr(llm, "chat_streamed", reply)
    monkeypatch.setattr(orchestrator, "_CAL", orchestrator.ctxguard.Calibration())
    events: list[dict] = []
    ui = agent_mod.JsonUI(auto_edit=True)
    ui.emit = events.append
    orch = orchestrator.Orchestrator(tmp_path, "m", ui=ui, transcript_dir=None)
    assert orch.run("hi") == "Hello!"
    orch.messages += [{"role": "user" if i % 2 else "assistant", "content": f"{i} " + "word " * 100} for i in range(600)]
    stored = len(orch.messages)
    assert orch.run("and now?") == "Hello!"
    short, long = [e["trace"] for e in events if e.get("type") == "trace"]
    assert short["removed_messages"] == short["shortened_messages"] == [0] and len(orch.messages) >= stored
    gone = stored + 1 - (len(sent[-1]["messages"]) - 1)   # the new request came in, one note stands for the rest
    assert long["removed_messages"] == [gone] and gone > 0
    for rec, body in ((short, sent[0]), (long, sent[1])):   # what was really sent, tools included
        assert rec["prompt_chars"] == [orchestrator.ctxguard.prompt_chars(body["messages"], body["tools"])]
    orch.messages[1:] = [{"role": "user" if i % 2 else "assistant", "content": "word " * 700} for i in range(60)]
    assert orch.run("long ones") == "Hello!"
    cut = [e["trace"] for e in events if e.get("type") == "trace"][-1]
    assert cut["removed_messages"] == [0] and cut["shortened_messages"][0] > 0   # condensed without a removal

    worker = trace.Trace("w", "worker", context=8192)
    worker.model_call({"prompt_eval_count": 7000, "eval_count": 1}, prompt_chars=24000)
    worker.compaction()
    worker.trims += 2
    old = {k: v for k, v in short.items() if k != "removed_messages"} | {"version": 3, "model": "old"}
    path = tmp_path / "t.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in (short, long, cut, worker.finish("done"), old)))
    spec = importlib.util.spec_from_file_location("trace_report", ROOT / "scripts" / "trace_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main([str(path), "--condensing"]) == 0
    out = capsys.readouterr().out
    rows = {ln.split()[1]: ln.split() for ln in out.splitlines() if ln.startswith(("conductor", "worker"))}
    #                      runs, condensed, summaries, hidden, shortened, removed
    assert rows["m"][3:7] == ["3", "2", "-", "-"] and rows["m"][8] == str(gone)
    assert rows["w"][2:] == ["8192", "1", "1", "1", "2", "-", "-", "7000", "24000"]
    assert "old" not in rows and "Left out: 1 main chat record(s)" in out


def _answers(ui):
    rows: list[tuple[str, str]] = []
    ui.answered = lambda kind, decision: rows.append((kind, decision))
    return rows


def test_panel_cards_say_what_the_person_answered():
    from mentat import agent as agent_mod
    ui = agent_mod.JsonUI()
    ui.emit = lambda ev: None
    replies: list[dict] = []
    ui._wait = lambda *a, **k: replies.pop(0)
    rows = _answers(ui)
    yes, no = {"type": "approval", "approved": True}, {"type": "approval", "approved": False}
    replies += [yes, no, {**yes, "remember": "chat"}, {**no, "remember": "chat"}, {**yes, "remember": "project"}, no]
    ui.approve_edit("a.txt", "+x")
    ui.approve_command("make x")
    ui.approve_command("make y")
    ui.approve_command("make z")
    ui.approve_remote("h", "ls", {})
    ui.ssh_prompt("hostkey", "h", {})
    assert rows == [("edit", "once"), ("command", "deny"), ("command", "always"), ("command", "deny"),
                    ("ssh", "always"), ("ssh", "deny")]
    rows.clear()
    replies += [{"type": "approval", "choice": c} for c in ("once", "always", "no")]
    for _ in range(3):
        ui.approve_access("/x", "outside", ["once", "always"])
    assert rows == [("outside_folder", d) for d in ("once", "always", "deny")]
    rows.clear()
    replies += [{}, {}, {}]   # Stop while the card waits: nobody answered
    assert not ui.approve_edit("a.txt", "+x") and not ui.approve_command("make q")
    assert ui.approve_access("/x", "outside", ["once"]) == "no"
    ui.auto_edit = True       # Auto mode: no card, no row
    assert ui.approve_edit("a.txt", "+x") and rows == []


def test_terminal_prompts_say_what_the_person_answered(monkeypatch):
    from mentat import agent as agent_mod
    ui = agent_mod.TerminalUI(color=False)
    typed: list[str] = []
    ui._input = lambda prompt: typed.pop(0)
    rows = _answers(ui)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr(agent_mod, "remember", lambda *a: "saved")
    typed += ["y", "n", "n", "y", "y", "y", "n", "y", "a", ""]
    ui.approve_edit("a.txt", "+x")
    ui.approve_edit("a.txt", "+x")
    ui.approve_command("make x")
    ui.approve_command("make x")
    ui.approve_command("make x")
    ui.approve_remote("h", "ls", {})
    ui.approve_access("/x", "outside", ["once", "always"])
    ui.approve_access("/x", "outside", ["once", "always"])
    assert typed == []
    assert rows == [("edit", "once"), ("edit", "deny"), ("command", "deny"), ("command", "always"),
                    ("command", "once"), ("ssh", "once"), ("outside_folder", "always"), ("outside_folder", "deny")]
    rows.clear()
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert not ui.approve_edit("a.txt", "+x") and not ui.approve_command("make x")
    assert not ui.approve_remote("h", "ls", {})[0] and rows == []


def test_a_run_saves_its_approvals_without_any_text(tmp_path, monkeypatch):
    from mentat import agent as agent_mod
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    events: list[dict] = []
    ui = agent_mod.JsonUI()
    ui.emit = events.append
    ui._wait = lambda *a, **k: {"type": "approval", "approved": False}
    a = agent_mod.Agent(tmp_path, "m", ui, incognito=True)
    a.auto_checks = False
    assert not ui.approve_command("make x")
    replies = iter([{"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "write_file", "arguments": {"path": "secret-name.txt", "content": "x"}}}]},
        {"role": "assistant", "content": "You said no."}])

    def fake_chat():
        ui.approve_command("make x")
        a.trace.model_call({"prompt_eval_count": 1, "eval_count": 1})
        return next(replies)

    monkeypatch.setattr(a, "chat", fake_chat)
    a.run("write secret-name.txt")
    rec = [e["trace"] for e in events if e.get("type") == "trace"][-1]
    assert rec["approvals"] == [{"kind": k, "decision": "deny"} for k in ("command", "edit", "command")]


def test_a_record_says_how_the_run_started(tmp_path, monkeypatch):
    from mentat import agent as agent_mod
    from mentat.orchestrator import Orchestrator

    for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@localhost"], ["add", "."], ["commit", "-qm", "x"]):
        (tmp_path / "a.txt").write_text("1\n")
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(trace, "via", "page")
    a = agent_mod.Agent(tmp_path, "m", agent_mod.JsonUI(auto_edit=True), incognito=True)
    monkeypatch.setattr(agent_mod.Agent, "chat", lambda self: {"role": "assistant", "content": "Fine."})
    a.run("hello")
    want = {"via": "page", "chat": a.chat_record.data["id"], "mode": "auto", "commit": head, "changed": False}
    assert want["chat"] and {k: a.trace.record[k] for k in want} == want
    (tmp_path / "a.txt").write_text("2\n")
    orch = Orchestrator(tmp_path, "m", ui=a.ui, chat_fn=lambda *x: {})
    orch.record, orch.plan_only = a.chat_record, True
    w = orch._spawn_worker()   # a worker's record names the chat it works for
    w.run("hello")
    assert {k: w.trace.record[k] for k in want} == {**want, "mode": "ask", "changed": True}


@pytest.mark.parametrize("words, via", [(["--json", "--saved"], "page"), (["--json"], "json"), ([], "terminal")])
def test_each_way_to_start_mentat_has_its_name(tmp_path, monkeypatch, words, via):
    from mentat import cli, settings

    monkeypatch.setattr(trace, "via", "")
    monkeypatch.setattr(settings, "fill", lambda *a: 1 / 0)   # the first thing after it
    with pytest.raises(ZeroDivisionError):
        cli.main([*words, "--dir", str(tmp_path)])
    assert trace.via == via
