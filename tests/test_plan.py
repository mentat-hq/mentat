"""Plan before editing (#68): symbol check, big-file gate, final gate, step-by-step workers."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from mentat import agent, guards, plan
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


def _call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _say(text):
    return {"role": "assistant", "content": text}


def _edit(path, new):
    return _call("replace_in_file", path=path, old="pass", new=new)


def _run_split(tmp_path: Path, files: str, *workers, checks=lambda changed: []):
    """A real worker per script of replies, under a real orchestrator with the panel's event stream."""
    (tmp_path / "huge.py").write_text("def f():\n    pass\n" + "".join(f"# {i}\n" for i in range(1600)))
    (tmp_path / "b.py").write_text("def g():\n    pass\n")
    plan_call = _call("submit_plan", files=files, symbols="", steps="1. change f\n2. change g\n3. run the tests")
    scripts, made, out = iter(workers), [], io.StringIO()

    def factory(root, model, **kw):
        a = agent.Agent(root, model, kw["ui"], enable_mcp=False)
        a.ws.ensure_branch = lambda: (True, "")
        replies = iter(([plan_call] if not made else []) + next(scripts))
        a.chat = lambda: next(replies)

        def run_checks(changed, scoped=True):
            fails = checks(changed)
            a.actions.append({"kind": "command", "what": "check: pytest", "status": "failed" if fails else "ok"})
            return fails

        a._run_checks = run_checks
        made.append(a)
        return a

    ui = agent.JsonUI(out=out, auto_edit=True)
    ui.check_diagnostics = lambda path: []  # else each edit waits for VS Code
    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, worker_factory=factory,
                        chat_fn=lambda *a: {"message": _call("dispatch_worker", notes="")})
    summary = orch.run("change f and g")
    events = [json.loads(ln) for ln in out.getvalue().splitlines()]
    return made, summary, [e for e in events if e["type"] == "plan"]


def test_a_worker_that_changed_every_planned_file_finishes_the_plan(tmp_path: Path):
    # Dec 24, the person's study: worker 1 did all 3 steps, then steps 2 and 3 each got a fresh worker (over 2 minutes)
    made, summary, shown = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "return 2"), _say("Done: step 1."), _say("Both functions changed.")])
    assert made[0].trace.guards.get("plan_rest") == 1
    assert len(made) == 1 and "Both functions changed." in summary
    asked = [str(m["content"]) for m in made[0].messages if "finish the whole plan yourself" in str(m.get("content"))]
    assert len(asked) == 1 and "[x] 1. change f" in asked[0] and "[ ] 3. run the tests" in asked[0]
    assert (shown[-1]["done"], len(shown[-1]["steps"])) == (3, 3)


def test_the_same_worker_does_a_step_that_was_still_missing(tmp_path: Path):
    made, _, _ = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "x = 1\n    pass"), _say("Done: step 1."),
        _call("submit_plan", files="b.py", symbols="", steps="1. again\n2. more"), _edit("b.py", "return 2"), _say("All done.")])
    assert len(made) == 1 and "return 2" in (tmp_path / "b.py").read_text()
    assert any("already accepted" in str(m.get("content")) for m in made[0].messages)


@pytest.mark.parametrize("files, first", [
    ("huge.py, b.py", [_edit("huge.py", "return 1")]),                              # a planned file is unchanged
    ("huge.py, b.py", [_edit("huge.py", "return 1"), _edit("b.py", "return 2"), _call(
        "replace_in_file", path="b.py", old="not there", new="x"), _say("Done.")]),  # its last edit failed
], ids=["file left", "failed edit"])
def test_a_plan_that_is_not_all_edited_stays_split(tmp_path: Path, files, first):
    made, _, _ = _run_split(tmp_path, files, first + [_say("Done: step 1.")], [_say("Done: step 2.")], [_say("Done: step 3.")])
    assert not any("finish the whole plan yourself" in str(m.get("content")) for a in made for m in a.messages)
    assert len(made) == (3 if len(first) == 1 else 1)


def test_a_one_file_plan_stays_split(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    a.step, a.work_plan = 1, plan.Plan(["a.py"], [], [f"s{i}" for i in range(6)], big=True)
    a.actions = [{"kind": "edit", "what": "a.py", "status": "ok"}]
    a.trace = type("T", (), {"compactions": []})()
    assert not plan.take_rest(a, 0.0, lambda name: None) and a.work_plan.big  # after step 1 of 6 "every file" is changed


def test_the_rest_starts_only_after_the_checks_pass(tmp_path: Path):
    # Before that, "do what is missing" could commit and open a pull request with failing code
    seen = []

    def checks(changed):
        seen.append(changed)
        return [("pytest", "1 failed")] if len(seen) == 1 else []

    made, _, _ = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "x = 1\n    pass"), _say("Done: step 1."),
        _edit("b.py", "return 2"), _say("Fixed."), _say("All done.")], checks=checks)
    notes = [str(m["content"]) for m in made[0].messages if m["role"] == "user"]
    failed = next(i for i, n in enumerate(notes) if "some FAILED" in n)
    assert len(made) == 1 and "finish the whole plan yourself" in notes[failed + 1]


def test_checks_that_fail_in_the_rest_get_one_retry_and_no_step_workers(tmp_path: Path):
    def checks(changed):
        return [("pytest", "1 failed")] if "BROKEN" in (tmp_path / "b.py").read_text() else []

    made, summary, shown = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "x = 1\n    pass"), _say("Done: step 1."),
        *[r for i in range(9) for r in (_edit("b.py", f"BROKEN = {i}\n    pass"), _say("Done."))]],
        [_say("Still broken.")], checks=checks)
    assert len(made) == 2 and made[1].step is None and "Still broken." in summary
    assert shown[-1]["done"] == 0  # not shown as finished


def test_a_worker_that_gives_up_on_failing_checks_does_not_take_the_rest(tmp_path: Path):
    made, _, _ = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "return 2"), _say("Done: step 1."), _say("I can't fix it.")],
        [_say("Done: step 2.")], [_say("Done: step 3.")], checks=lambda changed: [("pytest", "1 failed")])
    assert len(made) == 3


def test_a_failed_edit_in_the_rest_is_not_shown_as_finished(tmp_path: Path):
    bad = _call("replace_in_file", path="b.py", old="not there", new="x")
    _, _, shown = _run_split(tmp_path, "huge.py, b.py", [
        _edit("huge.py", "return 1"), _edit("b.py", "return 2"), _say("Done: step 1."), bad, _say("Done."), _say("Can't.")])
    assert shown[-1]["done"] == 0


@pytest.mark.parametrize("why", ["compacted", "late"])
def test_a_worker_with_no_room_left_hands_the_plan_on(tmp_path: Path, monkeypatch, why):
    monkeypatch.setattr(plan.checks, "deadline_low", lambda *a: why == "late")
    a = _agent(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\n")
    a.step, a.work_plan = 1, plan.Plan(["a.py", "b.py"], [], ["s1", "s2"], big=True)
    a.actions = [{"kind": "edit", "what": f, "status": "ok"} for f in ("a.py", "b.py")]
    a.trace = type("T", (), {"compactions": [3] if why == "compacted" else []})()
    assert not plan.take_rest(a, 0.0, lambda name: None) and a.work_plan.big and a.step == 1


def test_a_compaction_repeats_the_rest_of_the_plan(tmp_path: Path):
    a = _agent(tmp_path)
    a.preset_plan, a.step = plan.Plan(["a.py", "b.py"], [], ["s1", "s2"]), None
    a.messages = [{"role": "system", "content": ""}]
    guards.after_compaction(a)
    assert "[ ] 2. s2" in a.messages[-1]["content"]
    a.step, a.messages = 2, []  # a step worker's own request holds the plan
    guards.after_compaction(a)
    assert a.messages == []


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


def test_request_of_finds_the_request_in_a_real_brief():
    asked = "Fix the rail: 1) make the dots amber 2) keep the tooltip"
    brief = Orchestrator.build_worker_brief(asked, asked, "earlier turn")
    assert brief.count(asked) == 1 and "Orchestrator notes" not in brief
    assert plan.request_of(brief) == plan.request_of(Orchestrator.build_worker_brief(asked)) == asked
