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
    (tmp_path / "small.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    refused = a.call("replace_in_file", {"path": "ext.js", "old": "return 1;", "new": "return 2;"})
    assert refused.startswith("NOT WRITTEN") and "submit_plan" in refused
    assert a.call("replace_in_file", {"path": "small.py", "old": "x = 1", "new": "x = 2"}).startswith("updated")
    a.call("submit_plan", {"files": "ext.js", "symbols": "_onWebviewMessage", "steps": "1. return 2"})
    assert a.call("replace_in_file", {"path": "ext.js", "old": "return 1;", "new": "return 2;"}).startswith("updated")


def test_person_can_reject_plan_in_edit_mode(tmp_path: Path):
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    a = _agent(tmp_path, auto=False)
    a.ui._answer = "no, also update the tests"
    out = a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"})
    assert out.startswith("NOT ACCEPTED") and "also update the tests" in out
    a.ui._answer = "yes"
    assert a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"}).startswith("plan accepted")


def test_yes_with_an_addition_is_not_a_plain_yes(tmp_path: Path):
    # Dec 18, mentat on #161: "Yes, and also ... Add a test for both." was accepted as "yes" and the rest lost
    (tmp_path / "a.py").write_text("def f():\n    pass\n")
    a = _agent(tmp_path, auto=False)
    a.ui._answer = "Yes, and also add a test for both."
    out = a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"})
    assert out.startswith("NOT ACCEPTED YET") and "add a test for both" in out
    a.ui._answer = "Yes, go."
    assert a.call("submit_plan", {"files": "a.py", "symbols": "f", "steps": "1. change f"}).startswith("plan accepted")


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

    def fake_ask(api, model, request, plan_text, diff, timeout=300, num_ctx=None):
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
