"""The conductor handles a stuck worker by itself: retry the step, then restart with a note, then stop."""
import io
import os
import threading
import time
from pathlib import Path

import pytest

from mentat import agent, guards, orchestrator
from mentat.orchestrator import Orchestrator
from mentat.plan import Plan


def _dispatch(model, messages, tools):
    return {"message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def _until(pred, secs=5.0):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=[], auto_edit=True, color=False)

    def approve_command(self, command):
        return True

    def info(self, text):
        pass


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_retry_interrupts_a_running_command(tmp_path: Path):
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    ws.retry = threading.Event()
    threading.Timer(0.5, ws.retry.set).start()
    t0 = time.monotonic()
    res = ws.run_command("sleep 30")
    assert res.startswith("INTERRUPTED after"), res
    assert time.monotonic() - t0 < 5
    assert not ws.retry.is_set()


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_a_retry_from_before_the_command_does_not_kill_it(tmp_path: Path):
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    ws.retry = threading.Event()
    ws.retry.set()
    res = ws.run_command("sleep 0.5; echo ran")
    assert "ran" in res and "INTERRUPTED" not in res, res


def _orch(tmp_path, monkeypatch, behaviours, chat_fn=_dispatch):
    """behaviours[i] decides what worker i does: 'stuck' ignores retry and waits for Stop, 'ok' finishes, 'red' leaves
    failing checks, 'cut' is stopped mid-edit, 'plan' does step 1 of a big plan."""
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 0.3)
    out = io.StringIO()
    ui = agent.JsonUI(out=out)
    spawned = []

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        kind = behaviours[min(len(spawned), len(behaviours) - 1)]
        spawned.append((w, kind))

        def run(task, images=None):
            w.brief = task
            if kind == "ok":
                return "done fine"
            if kind == "red":
                return "NOT finished: checks still fail"
            if kind == "cut":
                w.ws.undo.append((tmp_path / "dots.py", None))
                return "Stopped after 5 steps."
            if kind == "plan":
                w.work_plan = Plan(["a.py"], [], ["Add a", "Add b", "Add c"], big=True)
                return "Done: a"
            while not w.cancel.is_set():  # stuck: no events at all, retry does nothing
                time.sleep(0.02)
            w.was_cancelled = True
            return "(Stopped by the person before finishing.)"

        w.run = run  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=factory, chat_fn=chat_fn)
    done: dict = {}
    orch.submit("fix the dots", on_done=lambda s, c, a: done.update(summary=s, cancelled=c))
    return orch, out, spawned, done


def test_conductor_retries_then_restarts_a_stuck_worker(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck", "ok"])
    assert _until(lambda: "summary" in done, 10), out.getvalue()
    assert done == {"summary": "done fine", "cancelled": False}
    assert len(spawned) == 2
    second = spawned[1][0]
    assert "stopped and restarted because: no progress" in second.brief and "fix the dots" in second.brief
    log = out.getvalue()
    assert "conductor: no progress" in log and "retrying the stuck step" in log
    assert "conductor: restarting the worker" in log
    assert "might be hung" not in log


def test_conductor_gives_up_after_max_restarts(tmp_path: Path, monkeypatch):
    """#314: past the cap, one fresh worker from the original request (own budget), then a stop by the conductor."""
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    assert _until(lambda: "summary" in done, 25), out.getvalue()
    assert len(spawned) == 2 * (1 + orchestrator.MAX_RESTARTS)
    fresh = spawned[1 + orchestrator.MAX_RESTARTS][0]
    assert "Start fresh" in fresh.brief and "fix the dots" in fresh.brief and "no progress" not in fresh.brief
    assert "starting one fresh worker from the original request" in out.getvalue()
    assert done["cancelled"] and done["summary"].startswith("(Stopped by mentat's conductor:")
    assert "start fresh" in done["summary"]
    assert "Stopped by the person" not in done["summary"]  # the conductor stopped it, not the person
    assert not orch.busy


@pytest.mark.parametrize("behaviours, kept", [
    (["red", "stuck", "ok"], "Previous worker left failing checks"),
    (["cut", "stuck", "ok"], "fix the dots"),
    (["plan", "stuck", "ok"], "Do ONLY step 2 now: Add b"),
], ids=["checks retry", "unfinished edits retry", "plan step"])
def test_a_later_worker_is_restarted_too(tmp_path: Path, monkeypatch, behaviours, kept):
    """#712: only the first worker of a request was; a restart of a later one ended the run as if the person stopped it."""
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, behaviours)
    assert _until(lambda: "summary" in done, 15), out.getvalue()
    assert not done["cancelled"] and "Stopped by" not in done["summary"], done
    assert len(spawned) == (4 if behaviours[0] == "plan" else 3)
    brief = spawned[2][0].brief
    assert "stopped and restarted because: no progress" in brief and kept in brief and "fix the dots" in brief
    assert orch.restarts == 1 and orch._restart_note is None
    if behaviours[0] == "plan":
        assert brief.count("1. Add a") == 1 and "[x] 1. Add a" in brief and "then finish the step." in brief
        assert done["summary"].startswith("Finished all 3 plan steps."), done


def test_later_workers_share_the_restart_budget(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["red", "stuck"])
    assert _until(lambda: "summary" in done, 25), out.getvalue()
    assert len(spawned) == 1 + 2 * (1 + orchestrator.MAX_RESTARTS)
    assert done["cancelled"] and done["summary"].startswith("(Stopped by mentat's conductor:")


@pytest.mark.parametrize("behaviours", [["red", "stuck"], ["plan", "stuck"]], ids=["checks retry", "plan step"])
def test_a_real_stop_still_stops_a_later_worker(tmp_path: Path, monkeypatch, behaviours):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, behaviours)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: len(spawned) == 2 and hasattr(spawned[1][0], "brief"))
    orch.cancel.set()  # what Stop does
    assert _until(lambda: "summary" in done)
    assert done["cancelled"] and "by mentat" not in done["summary"] and len(spawned) == 2
    assert "you stopped it" in done["summary"] or orchestrator.PERSON_STOP in done["summary"]


@pytest.mark.parametrize("behaviours", [["stuck"], ["red", "stuck"]], ids=["first worker", "checks retry"])
def test_stop_wins_over_a_restart_that_is_due(tmp_path: Path, monkeypatch, behaviours):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, behaviours)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    n = len(behaviours)
    assert _until(lambda: len(spawned) == n and hasattr(spawned[-1][0], "brief"))
    stop = threading.Event()  # holds the worker until both are pressed
    monkeypatch.setattr(orch, "cancel", type("Held", (), {"set": lambda s: None, "clear": lambda s: None,
                                                          "is_set": lambda s: stop.is_set()})())
    assert orch.restart_worker("stall").startswith("Restarting")
    orch.stop_pressed()
    stop.set()
    spawned[-1][0].cancel.set()
    assert _until(lambda: "summary" in done)
    assert done["cancelled"] and len(spawned) == n


@pytest.mark.parametrize("stop, by", [("stop_pressed", orchestrator.PERSON_STOP), ("stop_worker", "Stopped")])
def test_a_stop_pressed_as_the_fresh_worker_takes_over_holds(tmp_path: Path, monkeypatch, stop, by):
    """Between taking the restart's note and clearing `cancel`, a Stop was cleared away with it and the run went on."""
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: spawned and hasattr(spawned[0][0], "brief"))
    clear, pressed = orch.cancel.clear, []

    def press_first():  # the latest moment at which a Stop can come: right before `cancel` is cleared
        if not pressed:
            pressed.append(threading.Thread(target=getattr(orch, stop)))
            pressed[0].start()
            pressed[0].join(0.3)
        clear()

    monkeypatch.setattr(orch.cancel, "clear", press_first)
    assert orch.restart_worker("stall").startswith("Restarting")
    assert _until(lambda: "summary" in done), "the run went on"
    assert done["cancelled"] and by in done["summary"]


def test_a_restart_after_a_stop_does_not_undo_it(tmp_path: Path, monkeypatch):
    """The watchdog can decide on a restart just before the person presses Stop."""
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: spawned and hasattr(spawned[0][0], "brief"))
    held = threading.Event()   # keeps the run from ending in between
    monkeypatch.setattr(orch, "_factual", lambda s: held.wait(5) and s or s)
    orch.stop_pressed()
    said = orch.restart_worker("no progress")
    held.set()
    assert said == "The run is ending: it was stopped."
    assert _until(lambda: "summary" in done) and done["cancelled"] and len(spawned) == 1 and orch.restarts == 0


def test_a_stall_long_after_the_last_one_is_retried_first(tmp_path: Path, monkeypatch):
    """The count of stalls never went back, so a second one hours later restarted the worker at once."""
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    retries = lambda: out.getvalue().count("retrying the stuck step")  # noqa: E731
    assert _until(lambda: retries() == 1)
    end = time.monotonic() + 1.5   # it moves again, for longer than two stalls
    while time.monotonic() < end:
        orch.ui.last_activity = time.monotonic()
        time.sleep(0.01)
    assert _until(lambda: retries() == 2)
    assert len(spawned) == 1 and orch.restarts == 0
    orch.stop_pressed()
    assert _until(lambda: "summary" in done)


def test_tripwire_and_stall_restarts_have_their_own_budgets(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)  # only the calls below restart it
    assert _until(lambda: orch.active_worker is not None)
    for _ in range(orchestrator.MAX_RESTARTS):
        assert orch.restart_worker("tripwire", kind="stuck").startswith("Restarting")
        assert _until(lambda: orch._restart_note is None and orch.active_worker is not None and not orch.cancel.is_set())
    assert orch.restart_worker("stall", kind="stall").startswith("Restarting")  # one early tripwire doesn't use it up
    assert _until(lambda: orch._restart_note is None and not orch.cancel.is_set())
    orch.stop_worker("asked in chat")
    assert _until(lambda: "summary" in done)
    assert done["summary"].startswith("(Stopped, as you asked.)")


def test_waiting_on_the_person_is_not_a_stall(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    assert _until(lambda: orch.active_worker is not None)
    orch.ui.waiting = {"kind": "approval", "what": "approve the command: ls", "since": time.time()}
    time.sleep(1.2)
    assert len(spawned) == 1 and "(conductor:" not in out.getvalue()
    orch.ui.waiting = None
    orch.stop_worker("test over")
    assert _until(lambda: "summary" in done)


def test_typed_retry_goes_straight_to_the_worker(tmp_path: Path, monkeypatch):
    calls = []

    def chat(model, messages, tools):
        calls.append(1)
        return _dispatch(model, messages, tools)

    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"], chat_fn=chat)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    n = len(calls)
    reply, running = orch.submit("do last step again")
    assert running and reply.startswith("Retrying the worker's current step")
    assert len(calls) == n  # no model call needed
    assert orch.active_worker.retry.is_set()
    orch.stop_worker()
    assert _until(lambda: "summary" in done)


def test_front_model_can_restart_and_stop(tmp_path: Path, monkeypatch):
    plan = iter(["dispatch", "restart_worker", "stop_worker"])

    def chat(model, messages, tools):
        step = next(plan)
        if step == "dispatch":
            return _dispatch(model, messages, tools)
        args = {"note": "you looped on rail.css"} if step == "restart_worker" else {}
        return {"message": {"role": "assistant", "content": "",
                            "tool_calls": [{"function": {"name": step, "arguments": args}}]}}

    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"], chat_fn=chat)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    reply, _ = orch.submit("you are going in circles, start over")
    assert reply.startswith("Restarting the worker")
    assert _until(lambda: len(spawned) == 2 and orch.active_worker is spawned[1][0])
    assert "you looped on rail.css" in spawned[1][0].brief
    reply, _ = orch.submit("ok just stop")
    assert reply.startswith("Stopping the worker")
    assert _until(lambda: "summary" in done) and done["cancelled"]


def _control_chat(steps):
    plan = iter(steps)

    def chat(model, messages, tools):
        step = next(plan)
        if step == "dispatch":
            return _dispatch(model, messages, tools)
        args = {"note": "hanging on a file read (took >30s)"} if step == "restart_worker" else {}
        return {"message": {"role": "assistant", "content": "",
                            "tool_calls": [{"function": {"name": step, "arguments": args}}]}}
    return chat


def test_status_question_does_not_restart_a_busy_worker(tmp_path: Path, monkeypatch):
    # #138, Dec 17: "everything is 0.0 seconds, another bug" made the front model restart a worker that was
    # busy reading files; "do you know what is going on?" made it retry. Questions must not kill a working run.
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"],
                                     chat_fn=_control_chat(["dispatch", "restart_worker", "retry_step"]))
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    orch.ui.last_activity = time.monotonic()  # the worker just did something
    reply, running = orch.submit("everything is 0.0 seconds, another bug")
    assert running and reply.startswith("It is still working, so I left it running.")
    assert len(spawned) == 1 and orch.restarts == 0
    reply, _ = orch.submit("do you know what is going on?")
    assert reply.startswith("It is still working")
    assert not orch.active_worker.retry.is_set()
    orch.stop_worker()
    assert _until(lambda: "summary" in done)


def test_idle_worker_can_still_be_restarted_by_the_model(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck", "ok"],
                                     chat_fn=_control_chat(["dispatch", "restart_worker"]))
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    orch.ui.last_activity = time.monotonic() - 120  # quiet for two minutes
    reply, _ = orch.submit("what is taking this long?")
    assert reply.startswith("Restarting the worker")
    assert _until(lambda: "summary" in done)


def test_try_again_while_a_card_waits_retries_nothing(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    orch.ui.waiting = {"kind": "approval", "what": "approve the command `rm -rf build`", "since": time.time()}
    reply, _ = orch.submit("try again")
    assert reply == ("Nothing is stuck: the worker waits for you to approve the command `rm -rf build`. "
                     "Answer the card in the chat, or press Stop.")
    assert not orch.active_worker.retry.is_set()
    orch.ui.start_reader(orch.active_worker, inp=io.StringIO('{"type": "retry"}\n'), orchestrator=orch)   # the Retry button
    assert _until(lambda: orch.ui._reader_done) and not orch.active_worker.retry.is_set()
    orch.ui.waiting = None
    assert orch.submit("try again")[0].startswith("Retrying the worker's current step")
    orch.stop_worker()
    assert _until(lambda: "summary" in done)


def test_status_line_has_run_time_and_step_count(tmp_path: Path, monkeypatch):
    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"])
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    orch.run_started = time.time() - 185
    for _ in range(24):
        orch.ui.tool_start("read_file", "vscode-extension/media/panel.js")
    line = orch.status_line()
    assert "running 3m 5s" in line and "24 tool calls" in line and "read_file" in line
    orch.stop_worker()
    assert _until(lambda: "summary" in done)


def test_worker_log_has_a_timeline(tmp_path: Path):
    class W:
        model = "m"
        messages = []
        actions = []
        timeline = [{"at": 0.4, "tool": "read_file", "status": "ok"}, {"at": 41.2, "tool": "run_command", "status": "ok"}]
    p = agent.save_worker_log(tmp_path, W(), "brief", "summary")
    import json
    assert json.loads(p.read_text())["timeline"][1]["at"] == 41.2


def test_a_stopped_run_remembers_its_plan_and_changed_files(tmp_path: Path):
    # Dec 18: each resumed self-fix run spent 15-20 minutes re-reading what the stopped one already knew.
    import subprocess
    from mentat import plan as plan_mod

    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("x = 1\n")
    git("add", "a.py")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init")
    git("checkout", "-q", "-b", "work")
    (tmp_path / "a.py").write_text("x = 2\ny = 3\n")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "step 1")

    orch = Orchestrator(tmp_path, "m", ui=_UI(), chat_fn=_dispatch)
    orch.was_cancelled = True
    orch.actions = [{"kind": "edit", "what": "a.py", "status": "ok"}]
    p = plan_mod.Plan(files=["a.py"], symbols=[], steps=["set x to 2", "add y", "test it"])
    orch.last_plan = (p, 2)
    note = orch._memory_note("(Stopped by the person before finishing.)")
    assert "Where it stopped" in note and "[x] 2. add y" in note and "[ ] 3. test it" in note
    assert "Changed so far: a.py (+2 −1)" in note
    orch.messages += [{"role": "user", "content": "fix x"}, {"role": "assistant", "content": note + " pad" * 400},
                      {"role": "user", "content": "continue"}]
    assert "[ ] 3. test it" in orch.recent_history()  # the trim keeps the resume facts


def test_stuck_on_one_file_counts_edits_since_the_last_passing_check():
    edit = {"kind": "edit", "what": "src/a.py", "status": "ok"}
    fail = {"kind": "command", "what": "uv run --group dev pytest -q", "status": "failed", "detail": "exit code 1"}
    ok = dict(fail, status="ok", detail="exit code 0")
    many = [edit] * (orchestrator.STUCK_EDITS - 1)
    assert orchestrator.stuck_on_file(many) is None
    assert orchestrator.stuck_on_file(many + [fail, edit]) == ("src/a.py", orchestrator.STUCK_EDITS,
                                                                 "uv run --group dev pytest -q: exit code 1")
    assert orchestrator.stuck_on_file(many + [ok, edit]) is None  # a passing check starts the count again
    other = [dict(edit, what=f"f{i}.py") for i in range(orchestrator.STUCK_EDITS)]
    assert orchestrator.stuck_on_file(other) is None  # many files, one edit each, is just work


def test_stuck_on_file_resets_on_done_gate_check_and_ignores_failed_edits():
    ok_edit = {"kind": "edit", "what": "src/a.py", "status": "ok"}
    failed_edit = {"kind": "edit", "what": "src/a.py", "status": "failed"}
    declined_edit = {"kind": "edit", "what": "src/a.py", "status": "declined"}
    pytest_ok = {"kind": "command", "what": "check: pytest", "status": "ok", "detail": "exit code 0"}
    pytest_fail = {"kind": "command", "what": "check: pytest", "status": "failed", "detail": "exit code 1"}
    syntax_ok = {"kind": "command", "what": "check: python syntax", "status": "ok"}
    exports_ok = {"kind": "command", "what": "check: module exports", "status": "ok"}
    exports_fail = {"kind": "command", "what": "check: module exports", "status": "failed", "detail": "missing foo"}

    n = orchestrator.STUCK_EDITS
    # Done-gate check ("check: pytest" ok) resets counts and failure.
    assert orchestrator.stuck_on_file([ok_edit] * (n - 1) + [pytest_fail, pytest_ok] + [ok_edit] * (n - 1)) is None

    # Non-done-gate checks ("check: python syntax", "check: module exports") do NOT reset counts.
    assert orchestrator.stuck_on_file([ok_edit] * (n - 1) + [syntax_ok, ok_edit]) == ("src/a.py", n, "")
    assert orchestrator.stuck_on_file([ok_edit] * (n - 1) + [exports_ok, ok_edit]) == ("src/a.py", n, "")

    # Failed checks record failure in the returned tuple.
    assert orchestrator.stuck_on_file([ok_edit] * (n - 1) + [exports_fail, ok_edit]) == (
        "src/a.py", n, "check: module exports: missing foo"
    )
    assert orchestrator.stuck_on_file([ok_edit] * (n - 1) + [pytest_fail, ok_edit]) == (
        "src/a.py", n, "check: pytest: exit code 1"
    )

    # Failed / declined edits do NOT count toward STUCK_EDITS.
    non_counting = [ok_edit] * (n - 1) + [failed_edit] * 5 + [declined_edit] * 2
    assert orchestrator.stuck_on_file(non_counting) is None
    assert orchestrator.stuck_on_file(non_counting + [ok_edit]) == ("src/a.py", n, "")


def test_failed_tests_behind_a_pipe_dont_start_the_count_again():
    # Dec 28: `pytest | tail` with 3 failed tests counted as a pass, so a worker went round one test file until its 30 minutes ended.
    edit = {"kind": "edit", "what": "src/a.py", "status": "ok"}
    red, green, cut = (agent.action_entry("run_command", {"command": "pytest -q | tail -5"}, "exit code 0\n" + said)
                       for said in ("3 failed, 42 passed in 7.68s", "45 passed in 7.68s", "tests/test_a.py ......"))
    many = [edit] * (orchestrator.STUCK_EDITS - 1)
    assert orchestrator.stuck_on_file([*many, red, edit]) == ("src/a.py", orchestrator.STUCK_EDITS,
                                                                "pytest -q | tail -5: 3 failed, 42 passed in 7.68s")
    assert orchestrator.stuck_on_file([*many, cut, edit])[2] == ""
    assert orchestrator.stuck_on_file([*many, green, edit]) is None
    assert [guards.did(a) for a in (red, green, edit)] == [
        "command pytest -q | tail -5 (3 failed, 42 passed in 7.68s)", "command pytest -q | tail -5 (ok)", "edit src/a.py (ok)"]


def test_a_script_that_runs_clean_between_edits_is_progress():
    # Dec 28: a worker built analyze.py up in 10 edits with 4 clean runs in between, had no tests yet, and was restarted.
    edit = {"kind": "edit", "what": "src/analyze.py", "status": "ok"}
    run, broke, other = (agent.action_entry("run_command", {"command": cmd}, "exit code 0\n" + said) for cmd, said in (
        ("cd /tmp/x && python3 src/analyze.py lots.csv | head -40", "yield 91.2"),
        ("python3 src/analyze.py | head", "Traceback (most recent call last)\n  ...\nKeyError: 'lot'"),
        ("python3 _gt.py", "ok so far")))
    red = agent.action_entry("run_command", {"command": "python3 -m unittest"}, "FAILED (exit code 1)\nFAILED (failures=7, errors=4)")
    half = [edit] * (orchestrator.STUCK_EDITS // 2)
    assert orchestrator.stuck_on_file([*half, run, *half]) is None
    assert orchestrator.stuck_on_file([*half, broke, *half])
    assert orchestrator.stuck_on_file([*half, other, *half])          # a scratch file says nothing about it
    assert orchestrator.stuck_on_file([*half, red, run, *half])       # tests are red: a clean run doesn't make them green
    assert orchestrator.stuck_on_file([run, *half, *half])
    assert orchestrator.stuck_on_file([edit, edit, run] * 14) is None
    assert orchestrator.stuck_on_file([edit, edit, run] * 15)[1] == 3 * orchestrator.STUCK_EDITS   # not forever


@pytest.mark.parametrize("command, said", [
    ("python3 a.py 2>/dev/null | head", ""), ("python3 a.py || true", "usage: a.py [-h] lots\na.py: error: missing lots"), ("python3 a.py --help", "usage"),
    ("node a.mjs | head", "TypeError: x is not a function\n    at main (a.mjs:3:5)"), ("Rscript a.R 2>&1 | tail", "Error in f() : no\nExecution halted")])
def test_a_script_that_broke_off_or_said_nothing_is_no_clean_run(command, said):
    assert "ran" not in agent.action_entry("run_command", {"command": command}, "exit code 0\n" + said)


@pytest.mark.parametrize("command, names", [
    ("python3 a.py", ["a.py"]), ("uv run python -u src/a.py --lot 3 2>&1", ["a.py"]), ("cd x && ./build.sh; node b.mjs", ["build.sh", "b.mjs"]),
    ("Rscript 'plots/c.R'", ["c.R"]), ("python3 -c 'print(1)'", []), ("python3 -m json.tool a.json", []), ("cat a.py", []),
    ("python3 - <<'EOF'\nopen('a.py')\nEOF", []), ("python3 -m py_compile a.py", []), ("bash -n a.sh", [])])
def test_which_scripts_a_command_ran(command, names):
    assert (agent.action_entry("run_command", {"command": command}, "exit code 0\nfine").get("ran") or []) == names


def test_worker_going_round_in_circles_on_one_file_is_restarted(tmp_path: Path, monkeypatch):
    # Dec 18, PR 215 review: ~20 edits to agent.py, never a passing test, until the 45-minute limit.
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 600)  # it is busy, not stalled
    out = io.StringIO()
    ui = agent.JsonUI(out=out)
    spawned = []

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        first = not spawned
        spawned.append(w)

        def run(task, images=None):
            w.brief = task
            if not first:
                return "done fine"
            while not w.cancel.is_set():
                w.actions.append({"kind": "edit", "what": "src/agent.py", "status": "ok", "detail": "updated"})
                ui.last_activity = time.monotonic()
                time.sleep(0.05)
            w.was_cancelled = True
            return "(Stopped by the person before finishing.)"

        w.run = run  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=factory, chat_fn=_dispatch)
    done: dict = {}
    orch.submit("fix the dots", on_done=lambda s, c, a: done.update(summary=s, cancelled=c))
    assert _until(lambda: "summary" in done, 15), out.getvalue()
    assert done == {"summary": "done fine", "cancelled": False}
    assert len(spawned) == 2
    assert "edits to src/agent.py and no check passed" in spawned[1].brief
    assert "git diff src/agent.py" in spawned[1].brief


def test_merge_in_progress_is_not_going_round_in_circles(tmp_path: Path):
    # Dec 18, #212: resolving merge conflicts made 10 edits to agent.py; the restart started the merge over.
    import subprocess

    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path,
                              capture_output=True, text=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("x = 0\n")
    git("add", "a.py"); git("commit", "-qm", "base")
    git("checkout", "-qb", "side"); (tmp_path / "a.py").write_text("x = 1\n"); git("commit", "-qam", "side")
    git("checkout", "-q", "main"); (tmp_path / "a.py").write_text("x = 2\n"); git("commit", "-qam", "main")
    assert not orchestrator.merging(tmp_path)
    git("merge", "side")  # conflicts
    assert orchestrator.merging(tmp_path)
    assert not orchestrator.merging(tmp_path / "nope")


def test_mid_run_going_well_claim_is_replaced_by_facts(tmp_path: Path, monkeypatch):
    """#311: the conductor said "Everything is going well" while the worker kept failing. The reply is the facts."""
    def chat(model, messages, tools):
        if not any(m.get("role") == "assistant" for m in messages):
            return _dispatch(model, messages, tools)
        return {"message": {"role": "assistant", "content": "Everything is going well! The worker is running a benchmark."}}

    orch, out, spawned, done = _orch(tmp_path, monkeypatch, ["stuck"], chat_fn=chat)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 999)
    assert _until(lambda: orch.active_worker is not None)
    orch.active_worker.actions = [
        {"kind": "command", "what": "python3 bench/selfhost/run.py --only dots-amber", "status": "timed out"},
        {"kind": "edit", "what": "src/mentat/plan.py", "status": "ok"},
        {"kind": "command", "what": "uv run pytest -q", "status": "failed"}]
    orch.ui.tool_start("run_command", "uv run pytest -q")
    reply, running = orch.submit("how is it going?")
    assert running and "going well" not in reply and reply.startswith("Still working.")
    assert "2 of its last 3 steps failed or timed out (latest: uv run pytest -q, failed)" in reply
    orch.stop_worker()
    assert _until(lambda: "summary" in done)


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_quiet_command_inside_its_timeout_is_not_a_stall(tmp_path: Path, monkeypatch):
    """#315: a command that prints nothing (no heartbeats here either) but is inside its own timeout is left alone."""
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 0.3)
    monkeypatch.setattr(agent, "HEARTBEAT_SECONDS", 999)
    ui = agent.JsonUI(out=io.StringIO())
    ui.approve_command = lambda c: True
    res: dict = {}

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])

        def run(task, images=None):
            res["r"] = w.ws.run_command("sleep 2", timeout=30)
            return "done"
        w.run = run  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=factory, chat_fn=_dispatch)
    done: dict = {}
    orch.submit("x", on_done=lambda s, c, a: done.update(summary=s))
    assert _until(lambda: "summary" in done, 10)
    assert res["r"].startswith("exit code 0"), res["r"]
    assert ui.command_deadline is None


def test_worker_may_not_run_the_bench_or_a_nested_mentat(tmp_path: Path):
    ws = agent.Workspace(tmp_path.resolve(), _UI())
    ws.in_worker = True
    for cmd in ["python3 bench/selfhost/run.py --only plan-checkbox", "uv run python bench/selfhost/run.py",
                "cd x && mentat 'fix it'", "uv run mentat --json"]:
        out = ws.run_command(cmd)
        assert out.startswith("error: [fix-arg] NOT RUN: the bench") and "bench/selfhost/tasks.py" in out, cmd
    assert agent.nested_run_reason("mentat --version") == ""
    assert agent.nested_run_reason("grep -rn mentat src") == ""
    assert agent.nested_run_reason("ls src/mentat") == ""
    assert agent.nested_run_reason("uv run pytest -q tests/test_bench.py") == ""
    ws.in_worker = False  # the person's own chat without a conductor: not refused here
    assert not ws.run_command("echo bench/selfhost/run.py").startswith("error")


def _hang(w, monkeypatch) -> str:
    """Hang until the watchdog cancels. The short stall limit holds only while the worker hangs: the git work the
    conductor does between workers can take longer than that on a slow machine, and is not a stall (#663)."""
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 0.3)
    w.cancel.wait()
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 30)
    w.was_cancelled = True
    return "(Stopped by the person before finishing.)"


def _init_git_repo(root: Path):
    import subprocess
    root.mkdir(parents=True, exist_ok=True)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@t"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    (root / "a.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "a.py"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True, capture_output=True)


def test_watchdog_restart_keeps_edits_uncommitted_and_logs_conductor_line(tmp_path: Path, monkeypatch):
    """#575: restarted workers keep uncommitted edits, get `git diff <base>..HEAD`, and log conductor line."""
    import subprocess
    from mentat import worktree

    repo = tmp_path / "repo"
    _init_git_repo(repo)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 30)

    logged_summaries: list[str] = []
    orig_save = agent.save_worker_log

    def spy_save(log_dir, worker, brief, summary, **kw):
        logged_summaries.append(summary)
        return orig_save(log_dir, worker, brief, summary, **kw)

    monkeypatch.setattr(agent, "save_worker_log", spy_save)

    seen_on_restart: dict = {}
    spawned: list = []

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        first = not spawned
        spawned.append(w)

        def run(task, images=None):
            w.brief = task
            if first:
                w.ws.write_file("a.py", "x = 2\n")
                return _hang(w, monkeypatch)
            seen_on_restart["status"] = subprocess.run(
                ["git", "status", "--porcelain"], cwd=w.ws.root, check=True, capture_output=True, text=True
            ).stdout.strip()
            seen_on_restart["checkpoints"] = len(worktree.list_checkpoints(orch.worktree))
            return "done fine"

        w.run = run  # type: ignore[method-assign]
        return w

    ui = agent.JsonUI(out=io.StringIO())
    ui.approve_edit = lambda *a, **k: True
    ui.check_diagnostics = lambda *a, **k: []
    orch = Orchestrator(repo, "m", ui=ui, worker_factory=factory,
                        chat_fn=_dispatch, worktrees=True, transcript_dir=tmp_path / "logs")
    done: dict = {}
    orch.submit("fix a.py", on_done=lambda s, c, a: done.update(summary=s, cancelled=c))
    assert _until(lambda: "summary" in done, 10)
    assert done["summary"].startswith("done fine") and not done["cancelled"]
    assert len(spawned) == 2
    assert seen_on_restart["checkpoints"] == 0
    assert "M a.py" in seen_on_restart["status"]
    assert orch.worktree is not None and orch.worktree.base
    assert f"git diff {orch.worktree.base}..HEAD" in spawned[1].brief
    assert logged_summaries[0].startswith("(Restarted by mentat's conductor:")
    assert "(Stopped by the person before finishing.)" not in logged_summaries[0]


def test_watchdog_stop_and_errored_workers_skip_checkpoint_and_log_conductor_stop(tmp_path: Path, monkeypatch):
    """#575: errored workers don't checkpoint, and conductor-stopped workers log the conductor stop line."""
    import subprocess
    from mentat import worktree

    repo = tmp_path / "repo"
    _init_git_repo(repo)
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 30)

    logged_summaries: list[str] = []
    orig_save = agent.save_worker_log

    def spy_save(log_dir, worker, brief, summary, **kw):
        logged_summaries.append(summary)
        return orig_save(log_dir, worker, brief, summary, **kw)

    monkeypatch.setattr(agent, "save_worker_log", spy_save)

    # 1. Errored worker (returns "error: ...") skips checkpoint
    def err_factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        w.run = lambda task, images=None: (w.ws.write_file("a.py", "x = 9\n"), "error: boom")[1]  # type: ignore[method-assign]
        return w

    orch = Orchestrator(repo, "m", ui=_UI(),
                        worker_factory=err_factory, chat_fn=_dispatch, worktrees=True,
                        transcript_dir=tmp_path / "logs1")
    out = orch.run("fix a.py")
    assert out.startswith("error: boom")
    assert orch.worktree is not None
    assert worktree.list_checkpoints(orch.worktree) == []
    st = subprocess.run(["git", "status", "--porcelain"], cwd=orch.worktree.path,
                        check=True, capture_output=True, text=True).stdout.strip()
    assert "M a.py" in st

    # 2. Conductor-stopped worker (past MAX_RESTARTS) logs "(Stopped by mentat's conductor: ...)"
    logged_summaries.clear()
    monkeypatch.setattr(orchestrator, "MAX_RESTARTS", 1)

    def stuck_factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])

        def run(task, images=None):
            return _hang(w, monkeypatch)

        w.run = run  # type: ignore[method-assign]
        return w

    orch2 = Orchestrator(repo, "m", ui=agent.JsonUI(out=io.StringIO()),
                         worker_factory=stuck_factory, chat_fn=_dispatch, worktrees=True,
                         transcript_dir=tmp_path / "logs2")
    done: dict = {}
    orch2.submit("fix a.py", on_done=lambda s, c, a: done.update(summary=s, cancelled=c))
    assert _until(lambda: "summary" in done, 15)
    assert logged_summaries[-1].startswith("(Stopped by mentat's conductor:")
    assert "(Stopped by the person before finishing.)" not in logged_summaries[-1]
    assert all("\x00" not in s for s in logged_summaries)


def test_watchdog_restart_and_fresh_briefs_include_where_stopped(tmp_path: Path, monkeypatch):
    """#590: normal watchdog restart and FRESH_NOTE restart briefs include _where_stopped() plan and diff summary."""
    import subprocess
    from mentat import plan as plan_mod

    repo = tmp_path / "repo"
    _init_git_repo(repo)
    subprocess.run(["git", "checkout", "-q", "-b", "work"], cwd=repo, check=True, capture_output=True)
    (repo / "a.py").write_text("x = 2\ny = 3\n")
    subprocess.run(["git", "commit", "-qam", "step 1"], cwd=repo, check=True, capture_output=True)

    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 30)
    monkeypatch.setattr(orchestrator, "MAX_RESTARTS", 1)

    spawned: list = []

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        idx = len(spawned)
        spawned.append(w)

        def run(task, images=None):
            w.brief = task
            if idx == 0:
                w.ws.write_file("b.py", "def b():\n    return 2\n")
                w.work_plan = plan_mod.Plan(files=["a.py"], symbols=[], steps=["set x to 2", "add y", "test it"])
                w.check_done = 2
            if idx < 2:
                return _hang(w, monkeypatch)
            return "done fine"

        w.run = run  # type: ignore[method-assign]
        return w

    out = io.StringIO()
    ui = agent.JsonUI(out=out)
    ui.approve_edit = lambda *a, **k: True
    ui.check_diagnostics = lambda *a, **k: []
    orch = Orchestrator(repo, "m", ui=ui,
                        worker_factory=factory, chat_fn=_dispatch)
    done: dict = {}
    orch.submit("fix a.py", on_done=lambda s, c, a: done.update(summary=s, cancelled=c))
    assert _until(lambda: "summary" in done, 15), out.getvalue()
    assert done["summary"].startswith("done fine") and not done["cancelled"]
    assert len(spawned) == 3

    normal_brief = spawned[1].brief
    assert "stopped and restarted because: no progress" in normal_brief
    assert "Where it stopped (accepted plan, [x] done):" in normal_brief
    assert "[x] 2. add y" in normal_brief and "[ ] 3. test it" in normal_brief
    assert "Changed so far: a.py (+2 −1), b.py (+2 −0)" in normal_brief

    fresh_brief = spawned[2].brief
    assert "Start fresh:" in fresh_brief
    assert "Where it stopped (accepted plan, [x] done):" in fresh_brief
    assert "[x] 2. add y" in fresh_brief and "[ ] 3. test it" in fresh_brief
    assert "Changed so far: a.py (+2 −1), b.py (+2 −0)" in fresh_brief
