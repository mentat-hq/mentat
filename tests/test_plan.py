"""Plan before editing (#68): symbol check, big-file gate, final gate, step-by-step workers."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, plan
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI

BIG_JS = "class Provider {\n  _onWebviewMessage(msg) {\n    return 1;\n  }\n}\n" + "".join(f"// {i}\n" for i in range(600))


def _agent(tmp_path: Path, auto: bool = True) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = auto
    a = agent.Agent(tmp_path, "gemma4:12b", ui, enable_mcp=False)
    a.ws.ensure_branch = lambda: (True, "")
    return a


def test_plan_rejects_made_up_symbols(tmp_path: Path):
    (tmp_path / "ext.js").write_text(BIG_JS)
    a = _agent(tmp_path)
    bad = a.call("submit_plan", {"files": "ext.js", "symbols": "ext.js:openSettings, _getSettingsHtml",
                                 "steps": "1. add a settings panel"})
    assert bad.startswith("NOT ACCEPTED") and "openSettings" in bad and "_getSettingsHtml" in bad
    assert "Real functions in ext.js: Provider, _onWebviewMessage" in bad
    assert a.work_plan is None
    good = a.call("submit_plan", {"files": "ext.js, new.js", "symbols": "MentatViewProvider._onWebviewMessage".replace("MentatViewProvider", "Provider"),
                                  "steps": "1. handle a new message\n2. add new.js"})
    assert good.startswith("plan accepted")
    assert a.work_plan.steps == ["handle a new message", "add new.js"] and not a.work_plan.big


def test_big_file_edit_needs_plan(tmp_path: Path):
    (tmp_path / "ext.js").write_text(BIG_JS)
    (tmp_path / "huge.js").write_text(BIG_JS + "".join(f"// h{i}\n" for i in range(1000)))
    (tmp_path / "small.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    # Whole-file write_file on a >500-line file and any edit on a >1500-line file still require submit_plan.
    refused = a.call("write_file", {"path": "ext.js", "content": BIG_JS + "// x\n"})
    assert refused.startswith("NOT WRITTEN") and "submit_plan" in refused
    refused_huge = a.call("replace_in_file", {"path": "huge.js", "old": "return 1;", "new": "return 2;"})
    assert refused_huge.startswith("NOT WRITTEN") and "submit_plan" in refused_huge
    # Small localized hunk (<=40 lines) on a 500-1500 line file skips submit_plan (#431); >40-line hunk does not.
    big_old = "".join(f"// {i}\n" for i in range(45))
    assert a.call("replace_in_file", {"path": "ext.js", "old": big_old, "new": big_old}).startswith("NOT WRITTEN")
    assert a.call("replace_in_file", {"path": "ext.js", "old": "return 1;", "new": "return 2;"}).startswith("updated")
    assert a.call("replace_lines", {"path": "ext.js", "start": 2, "end": 1, "first_line": "  _onWebviewMessage(msg) {",
                                    "new": "// inserted"}).startswith("updated")
    assert a.call("replace_in_file", {"path": "small.py", "old": "x = 1", "new": "x = 2"}).startswith("updated")
    a.call("submit_plan", {"files": "huge.js", "symbols": "_onWebviewMessage", "steps": "1. return 2"})
    assert a.call("replace_in_file", {"path": "huge.js", "old": "return 1;", "new": "return 2;"}).startswith("updated")


def test_person_can_reject_plan_in_edit_mode(tmp_path: Path):
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    a = _agent(tmp_path, auto=False)
    a.ui._answer = "no, also update the tests"
    out = a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"})
    assert out.startswith("NOT ACCEPTED") and "also update the tests" in out
    a.ui._answer = "yes"
    same = a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"})
    assert same.startswith("NOT ACCEPTED: the plan leaves out") and "update the tests" in same
    steps = "1. change f\n2. update the tests for f"
    assert a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": steps}).startswith("plan accepted")


def test_yes_with_an_addition_is_not_a_plain_yes(tmp_path: Path):
    # Dec 18, mentat on #161: "Yes, and also ... Add a test for both." was accepted as "yes" and the rest lost
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    a = _agent(tmp_path, auto=False)
    a.ui._answer = "Yes, and also add a test for both."
    out = a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"})
    assert out.startswith("NOT ACCEPTED YET") and "add a test for both" in out
    a.ui._answer = "Yes, go."
    steps = "1. change f\n2. add a test for both cases"
    assert a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": steps}).startswith("plan accepted")


def test_final_gate_nudges_once_for_untouched_planned_file(tmp_path: Path):
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    (tmp_path / "b.py").write_text("def g():\n    pass\n")
    a = _agent(tmp_path)
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "submit_plan", "arguments": {
            "files": "a.py, b.py", "symbols": "f, g", "steps": "1. change f\n2. change g"}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file", "arguments": {
            "path": "a.py", "old": "pass", "new": "return 1"}}}]},
        {"role": "assistant", "content": "All done."},
        {"role": "assistant", "content": "Done, really."},
    ])
    a.chat = lambda: next(replies)
    out = a.run("change f and g")
    assert any("Your plan lists b.py" in str(m.get("content")) for m in a.messages)
    assert out.startswith("Plan check: not changed yet: b.py.")


def test_plan_is_big_for_huge_files_or_many_files(tmp_path: Path):
    huge = tmp_path / "huge.js"
    huge.write_text("function a() {}\n" + "".join(f"// {i}\n" for i in range(1600)))
    p = plan.parse("huge.js", "a", "1. x\n2. y\n3. z\n4. w")
    assert plan.check(p, lambda r: tmp_path / r)[0] and not p.big  # one big file, few steps: one worker
    p = plan.parse("huge.js, other.js", "a", "1. x\n2. y")
    assert plan.check(p, lambda r: tmp_path / r)[0] and p.big
    p = plan.parse("huge.js", "a", "\n".join(f"{i}. s{i}" for i in range(1, 7)))
    assert plan.check(p, lambda r: tmp_path / r)[0] and p.big
    p2 = plan.parse("a, b, c, d", "", "1. x")
    assert plan.check(p2, lambda r: tmp_path / r)[0] and p2.big


class _StepWorker:
    briefs: list[str] = []

    def __init__(self, root, model, **kw):
        self.model, self.actions, self.messages = model, [], []
        self.stepwise, self.preset_plan, self.step, self.work_plan = False, None, None, None
        self.was_cancelled = False

    def add_steer(self, item):
        pass

    def run(self, brief, images=None):
        _StepWorker.briefs.append(brief)
        if self.preset_plan is None:  # first worker writes a big plan and does step 1
            self.work_plan = plan.Plan(["huge.js"], ["a"], ["add the message", "add the panel", "save settings"], big=True)
        else:
            self.work_plan = self.preset_plan
        self.actions = [{"kind": "edit", "what": "huge.js", "status": "ok"}]
        return f"Done: step {self.step or 1}. Next: nothing."


def test_orchestrator_runs_big_plan_one_step_per_worker(tmp_path: Path):
    _StepWorker.briefs = []

    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_StepWorker, chat_fn=chat)
    out = orch.run("Add an Allowed commands UI")
    assert orch.worker_runs == 3
    assert "Do ONLY step 2 now: add the panel" in _StepWorker.briefs[1]
    assert "[x] 1. add the message" in _StepWorker.briefs[1] and "Done: step 1" in _StepWorker.briefs[1]
    assert "Do ONLY step 3 now: save settings" in _StepWorker.briefs[2]
    assert out.startswith("Finished all 3 plan steps.")


class _EditingStepWorker(_StepWorker):
    def __init__(self, root, model, **kw):
        super().__init__(root, model, **kw)
        self.root = root
        self.reviewer = "auto"
        self.ws = type("WS", (), {})()
        self.ws.undo = []

    def run(self, brief, images=None):
        out = super().run(brief, images)
        f = self.root / "huge.js"
        old = f.read_text() if f.exists() else None
        self.ws.undo.append((f, old))
        f.write_text((old or "") + f"// step {self.step or 1}\n")
        return out


def test_step_run_gets_one_review_of_the_whole_diff(tmp_path: Path, monkeypatch):
    from mentat import ollama, reviewer
    _StepWorker.briefs = []
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    seen = []

    def fake_ask(api, model, request, plan_text, diff, timeout=300, code="", full=False, num_ctx=None):
        seen.append(diff)
        return "PROBLEMS:\n- huge.js: step 2 comment is wrong"

    monkeypatch.setattr(reviewer, "ask", fake_ask)

    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_EditingStepWorker, chat_fn=chat)
    out = orch.run("Add an Allowed commands UI")
    assert len(seen) == 1 and "+// step 1" in seen[0] and "+// step 3" in seen[0]
    assert orch.worker_runs == 4  # 3 steps + 1 repair worker
    assert "step 2 comment is wrong" in _StepWorker.briefs[-1]
    assert "(review fixes)" in out


def test_commas_inside_a_step_do_not_split_it():
    # Seen when mentat fixed #10: "remove docstrings, constants, comments, and functions" became 4 steps
    raw = ("1. Modify src/mentat/vscode.py: remove Cline-related docstrings, constants, comments, and functions. "
           "2. Modify src/mentat/cli.py: remove Cline logic from cmd_models, cmd_use, and setup_linux. "
           "3. Modify src/mentat/ollama.py: remove the Cline mention.")
    p = plan.parse("src/mentat/vscode.py, src/mentat/cli.py", "a, b", raw)
    assert len(p.steps) == 3
    assert p.steps[0].endswith("comments, and functions.")
    assert p.files == ["src/mentat/vscode.py", "src/mentat/cli.py"] and p.symbols == ["a", "b"]
    assert plan.parse("x", "", "1. a, b\n2. c").steps == ["a, b", "c"]
    assert plan.parse("x", "", "do a, then b; then c").steps == ["do a, then b", "then c"]
    assert plan.parse("x", "", ["a, b", "c"]).steps == ["a, b", "c"]


def test_plan_must_cover_every_numbered_point_of_the_request(tmp_path: Path):
    # Dec 18, PR 215 review: four numbered points, and mentat's plan had only the first.
    (tmp_path / "cli.py").write_text("def cmd_use():\n    pass\n")
    a = _agent(tmp_path)
    a.ws.task_hint = ("Original request:\nReview of PR 215, please fix these and push: 1) CI fails in "
                      "tests/test_agent.py::test_cli_agent_parser_and_defaults. Mock the tier detection in that test. "
                      "2) `mentat use` now only downloads. Make it set mentat.model in the VS Code user settings. "
                      "3) The PR description lists files that are not in this PR. Rewrite it from the real diff. "
                      "4) Remove the blank lines left where code was deleted.\n\nOrchestrator notes:\n1) x 2) y")
    one = {"files": "cli.py", "symbols": "cmd_use", "steps": "1. Mock tier detection in test_cli_agent_parser_and_defaults."}
    out = a.call("submit_plan", one)
    assert out.startswith("NOT ACCEPTED: the plan leaves out")
    assert "mentat.model" in out and "real diff" in out and "blank lines" in out and "Mock the tier" not in out
    full = dict(one, steps="1. Mock tier detection in test_cli_agent_parser_and_defaults\n"
                           "2. cmd_use sets mentat.model in the VS Code user settings\n"
                           "3. Rewrite the PR description from the real diff\n"
                           "4. Remove the blank lines left where code was deleted")
    assert a.call("submit_plan", full).startswith("plan accepted")


def test_an_addition_left_out_again_is_sent_back(tmp_path: Path):
    # Dec 18, #122: after "yes, and also run git in the worktree and move the cleanup after the finally block",
    # the next plan had neither; it went to the person again and was waved through.
    (tmp_path / "orch.py").write_text("def run_worker():\n    pass\n")
    a = _agent(tmp_path, auto=False)
    first = {"files": "orch.py", "symbols": "run_worker", "steps": "1. Remove duplicated logic in run_worker\n2. Add a test"}
    a.ui._answer = ("yes, and also: run both git ls-files calls with cwd=self._work_root() (the worker's worktree), "
                    "and move the cleanup out of the finally block to after it, because summary is not set when Stop raises.")
    assert a.call("submit_plan", first).startswith("NOT ACCEPTED YET")
    a.ui._answer = "yes"
    again = a.call("submit_plan", dict(first, steps="1. Remove duplicated logic in run_worker\n"
                                                    "2. Check the cleanup in the finally block is indented\n3. Add a test"))
    assert again.startswith("NOT ACCEPTED: the plan leaves out") and "_work_root" in again
    good = dict(first, steps="1. Remove duplicated logic in run_worker\n2. Move the cleanup after the finally block\n"
                             "3. Run git ls-files with cwd=self._work_root()\n4. Add a test")
    assert a.call("submit_plan", good).startswith("plan accepted")


def test_coverage_gives_up_after_two_sends(tmp_path: Path):
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    a = _agent(tmp_path)
    a.ws.task_hint = "1) rename f to g everywhere 2) document the new name in README"
    p = {"files": "a.py", "symbols": "f", "steps": "1. change things"}
    assert a.call("submit_plan", p).startswith("NOT ACCEPTED")
    assert a.call("submit_plan", p).startswith("NOT ACCEPTED")
    assert a.call("submit_plan", p).startswith("plan accepted")
    # Dec 18, #212: gemma sent the same plan three times; the missing asks become the plan's last steps
    assert a.work_plan.steps == ["change things", "(asked by the person) rename f to g everywhere",
                                 "(asked by the person) document the new name in README"]


def test_plan_file_in_a_misspelt_folder_is_sent_back(tmp_path: Path):
    # Dec 18: 'src/mentant/...' (for src/mentat) in mentat's plans for #10 and three times for #212.
    (tmp_path / "src" / "mentat").mkdir(parents=True)
    (tmp_path / "src" / "mentat" / "cli.py").write_text("def main():\n    pass\n")
    a = _agent(tmp_path)
    out = a.call("submit_plan", {"files": "src/mentant/cli.py", "symbols": "", "steps": "1. change main\n2. test"})
    assert "did you mean src/mentat/cli.py" in out
    ok = a.call("submit_plan", {"files": "src/mentat/cli.py, docs/new/guide.md", "symbols": "",
                                "steps": "1. change main\n2. write the guide"})
    assert ok.startswith("plan accepted")  # a new folder with no near match is fine


class _BreakingFixWorker(_EditingStepWorker):
    """The review fix-up worker edits huge.js and leaves a red check behind."""

    def run(self, brief, images=None):
        out = super().run(brief, images)
        if "reviewer model" in brief:
            self.actions.append({"kind": "command", "what": "check: pytest", "status": "failed", "detail": "1 failed"})
        return out


def test_step_run_review_fixup_that_breaks_checks_is_undone(tmp_path: Path, monkeypatch):
    """#296: snapshot before the reviewer-driven fix-up; checks red after it -> its edits are undone."""
    from mentat import ollama, reviewer
    _StepWorker.briefs = []
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: {"text": "PROBLEMS:\n- huge.js: wrong", "eval_count": 9})
    events: list[dict] = []

    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_BreakingFixWorker, chat_fn=chat)
    orch.ui.emit = events.append
    orch.ui.next_message = lambda: None
    out = orch.run("Add an Allowed commands UI")
    text = (tmp_path / "huge.js").read_text()
    assert "(review fixes undone)" in out and "pytest" in out
    assert text.count("// step") == 3, text            # the fix-up's line is gone, the 3 steps stay
    assert any(a.get("detail") == "REVERTED: review fix-up broke checks" for a in orch.actions)
    rec = next(e["trace"] for e in events if e.get("type") == "trace" and e["trace"]["role"] == "review")
    assert rec["version"] == 4 and rec["reviews"][0]["outcome"] == "flag" and rec["reviews"][0]["eval_tokens"] == 9
    assert rec["parent_id"] == orch.trace_id


def test_step_run_unreadable_review_is_not_a_pass(tmp_path: Path, monkeypatch):
    from mentat import ollama, reviewer
    _StepWorker.briefs = []
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: {"text": '{"verdict": "pro', "done_reason": "length"})

    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_EditingStepWorker, chat_fn=chat)
    orch.run("Add an Allowed commands UI")
    rv = [a for a in orch.actions if str(a.get("what", "")).startswith("review: ")]
    assert rv and rv[0]["status"] == "failed" and rv[0]["detail"].startswith("UNPARSED")
    assert orch.worker_runs == 3   # no fix-up worker for a reply nobody could read


def test_method_mismatch():
    msg = plan.method_mismatch("fetch MINIX 3.3.0 ISO", "cross-build from source")
    assert msg == "The request says fetch; your plan says cross-build. Do what the request says, or ask why not."
    msg2 = plan.method_mismatch("compile the binary", "download release")
    assert msg2 == "The request says compile; your plan says download. Do what the request says, or ask why not."
    assert plan.method_mismatch("fetch MINIX", "fetch and build from source") == ""
    vmsg = plan.method_mismatch("fetch MINIX 3.3.0", "fetch official iso")
    assert vmsg == "The request names version 3.3.0; your plan doesn't. Use that version, or ask why not."
    assert plan.method_mismatch("fetch MINIX 3.3.0", "fetch official 3.3.0 iso") == ""
    assert plan.method_mismatch("check disk usage", "run df and inspect output") == ""


def test_approach_switch_off_unchanged(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("MENTAT_APPROACH", raising=False)
    a = _agent(tmp_path)
    out = a.call("run_command", {"command": "touch a.txt"})
    assert out.startswith("exit code 0") and (tmp_path / "a.txt").exists()
    err = a.call("submit_plan", {"files": [], "steps": ["do x"]})
    assert err == "error: the plan needs files: the files you will change or create."


def test_approach_gate_and_mismatch_flow(tmp_path: Path, monkeypatch):
    import io
    import json

    monkeypatch.setenv("MENTAT_APPROACH", "1")
    buf = io.StringIO()
    ui = agent.JsonUI(out=buf, allow=["ls", "touch"])
    ui.auto_edit = True
    a = agent.Agent(tmp_path, "gemma4:12b", ui, enable_mcp=False)
    a.ws.ensure_branch = lambda: (True, "")

    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": {"command": "ls"}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": {"command": "touch a.txt"}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "submit_plan", "arguments": {"files": [], "steps": ["cross-build from source"]}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "submit_plan", "arguments": {"files": [], "steps": ["cross-build from source"]}}}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": {"command": "touch a.txt"}}}]},
        {"role": "assistant", "content": "done"},
    ])
    a.chat = lambda: next(replies)
    assert a.run("fetch MINIX 3.3.0 official iso") == "done"
    tools = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert tools[0].startswith("exit code 0")
    assert tools[1].startswith("NOT RUN: state your approach in one line first:")
    assert tools[2].startswith("NOT ACCEPTED: The request says official iso; your plan says cross-build.")
    assert tools[3] == "approach accepted. Go ahead."
    assert tools[4].startswith("exit code 0") and (tmp_path / "a.txt").exists()
    assert a.work_plan is None and a.approach == "cross-build from source"
    events = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    plan_ev = [e for e in events if e.get("type") == "plan"]
    assert plan_ev == [{"type": "plan", "files": [], "symbols": [], "steps": ["cross-build from source"], "done": 0, "big": False}]

    # Non-read-only command gets NOT RUN only once if the worker skips submit_plan.
    a2 = _agent(tmp_path)
    assert a2.call("run_command", {"command": "touch b.txt"}).startswith("NOT RUN:")
    assert a2.call("run_command", {"command": "touch b.txt"}).startswith("exit code 0")
