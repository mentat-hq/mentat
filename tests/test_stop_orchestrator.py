"""Stop must reach the orchestrator's worker; failed edits aren't 'done'; edits never land on main."""
import io
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, stopping
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI


def _dispatch(model, messages, tools):
    return {"message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def _pipe():
    rfd, wfd = os.pipe()
    return os.fdopen(rfd, "r"), os.fdopen(wfd, "w")


def _send(feed, msg):
    feed.write(json.dumps(msg) + "\n")
    feed.flush()


def test_stop_reaches_orchestrator_worker(tmp_path: Path):
    """The bug: Stop checked only the idle main agent, answered 'stopped', and the worker kept going."""
    inp, feed = _pipe()
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out, auto_edit=True)
    main = agent.Agent(tmp_path, "m", ui)
    workers = []

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])

        def chat():
            while not w.cancel.is_set():
                time.sleep(0.05)
            raise agent.Cancelled()

        w.chat = chat  # type: ignore[method-assign]
        workers.append(w)
        return w

    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=factory, chat_fn=_dispatch)
    th = threading.Thread(target=agent.json_repl, args=(main,), kwargs={"inp": inp, "orchestrator": orch},
                          daemon=True)
    th.start()
    _send(feed, {"type": "task", "text": "long job"})
    time.sleep(0.4)
    assert workers and workers[0].busy
    _send(feed, {"type": "cancel"})
    time.sleep(0.4)
    _send(feed, {"type": "quit"})
    th.join(3)
    events = [json.loads(x) for x in out.getvalue().splitlines()]
    cancelled = [e for e in events if e["type"] == "cancelled"]
    assert cancelled and not cancelled[0].get("idle"), events
    assert not workers[0].busy and not orch.busy


def test_stop_while_front_model_thinks(tmp_path: Path):
    """Stop during the front model call must not go on to dispatch a worker."""
    started = threading.Event()

    def slow_chat(model, messages, tools):
        started.set()
        time.sleep(1.0)
        return _dispatch(model, messages, tools)

    spawned = []
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), chat_fn=slow_chat,
                        worker_factory=lambda *a, **k: spawned.append(1))
    threading.Thread(target=lambda: (started.wait(2), orch.cancel.set()), daemon=True).start()
    t0 = time.monotonic()
    out = orch.run("do it")
    assert time.monotonic() - t0 < 0.9
    assert orch.was_cancelled and out.startswith("(Stopped") and not spawned and not orch.busy


def test_worker_shares_stop_event(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), attribution=False)
    w = orch._spawn_worker()
    assert w.cancel is orch.cancel and w.ws.cancel is orch.cancel and w.owns_cancel is False


def test_unfinished_edits():
    acts = [{"kind": "edit", "what": "a.js", "status": "failed"},
            {"kind": "edit", "what": "b.js", "status": "failed"},
            {"kind": "edit", "what": "b.js", "status": "ok"},
            {"kind": "command", "what": "pytest", "status": "failed"}]
    assert agent.unfinished_edits(acts) == ["a.js"]


def test_failed_edit_to_a_missing_file_is_not_unfinished(tmp_path):
    # Dec 18, #10: one replace_in_file on the typo path src/mentant/cli.py stopped a 7-step plan after step 3
    (tmp_path / "a.js").write_text("x")
    acts = [{"kind": "edit", "what": "a.js", "status": "failed"},
            {"kind": "edit", "what": "src/mentant/cli.py", "status": "failed"}]
    assert agent.unfinished_edits(acts) == ["a.js", "src/mentant/cli.py"]
    assert agent.unfinished_edits(acts, tmp_path) == ["a.js"]


def test_failed_edit_gets_one_nudge_before_done(tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello\n")
    ui = FakeUI()
    ui.auto_edit = True
    a = agent.Agent(tmp_path, "m", ui)
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [{"function": {
            "name": "replace_in_file", "arguments": {"path": "a.txt", "old": "nope", "new": "x"}}}]},
        {"role": "assistant", "content": "All done."},
        {"role": "assistant", "content": "The task is NOT finished: the edit failed."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    out = a.run("change it")
    assert out.startswith("The task is NOT finished")
    assert any("failed and you haven't" in str(m.get("content")) for m in a.messages)


def test_mid_run_compaction_is_quiet(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.messages += [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]
    seen = []
    a.chat = lambda: seen.append(a.quiet) or {"content": "summary"}  # type: ignore[method-assign]
    a.compact(quiet=True)
    assert seen == [True]


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_edit_on_main_moves_to_branch(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "user.email", "t@t")
    (tmp_path / "a.txt").write_text("one\n")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "init")
    ui = FakeUI()
    ui.auto_edit = True
    ws = agent.Workspace(tmp_path, ui, task_hint="Redesign the Allowed commands settings UI")
    r = ws.replace_in_file("a.txt", "one", "two")
    assert r.startswith("updated a.txt") and "new branch" in r
    assert _git(tmp_path, "rev-parse", "--abbrev-ref", "HEAD") == "mentat/redesign-the-allowed-commands-settings"
    assert (tmp_path / "a.txt").read_text() == "two\n"
    ws.replace_in_file("a.txt", "two", "three")  # already off main: no second branch
    assert _git(tmp_path, "rev-parse", "--abbrev-ref", "HEAD") == "mentat/redesign-the-allowed-commands-settings"


def test_not_a_repo_is_left_alone(tmp_path: Path):
    ui = FakeUI()
    ui.auto_edit = True
    ws = agent.Workspace(tmp_path, ui)
    assert ws.write_file("a.txt", "x") == "created a.txt"


def test_read_budget_stops_paging_whole_file(tmp_path: Path):
    (tmp_path / "big.js").write_text("".join(f"line {i}\n" for i in range(3000)))
    ws = agent.Workspace(tmp_path, FakeUI())
    rb = agent.ReadBudget()
    start = 1
    for _ in range(3):
        args = {"path": "big.js", "start": start, "end": start + 299}
        assert rb.check(args) == ""
        rb.record(args, ws.read_file("big.js", start, start + 299))
        start += 300
    assert rb.check({"path": "big.js", "start": start}).startswith("NOT READ")
    assert rb.check({"path": "big.js", "start": 2000, "end": 2100}) == ""  # a targeted range is fine
    rb.edited("big.js")
    assert rb.check({"path": "big.js", "start": start}) == ""


def test_worker_brief_carries_recent_turns(tmp_path: Path):
    briefs = []

    class W:
        def __init__(self, *a, **k):
            pass

        def run(self, brief, images=None):
            briefs.append(brief)
            return "did it"

    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), worker_factory=W, chat_fn=_dispatch)
    orch.run("Redesign the allowed commands UI")
    orch.run("continue")
    assert "Earlier in this chat" in briefs[1] and "Redesign the allowed commands UI" in briefs[1]
    assert briefs[1].rstrip().endswith("continue")


def test_build_worker_brief_bare_continuation_header():
    history = "Person: fix make.h\nmentat: found symbol at line 443"
    carry = Orchestrator.build_worker_brief("next", history=history)
    assert carry.startswith(
        "Earlier in this chat (the request below means: carry on with the latest unfinished "
        "request here from where it stopped; reuse the files, paths and findings named here, "
        "do not start over):\n"
    )
    assert "do NOT redo" not in carry

    punct = Orchestrator.build_worker_brief("  Next! ", history=history)
    assert "carry on with the latest unfinished request here" in punct
    assert "do NOT redo" not in punct

    assert Orchestrator.build_worker_brief("next") == "next"

    normal = Orchestrator.build_worker_brief("fix something else", history=history)
    assert "do NOT redo or resume" in normal
    assert "carry on with the latest unfinished request" not in normal


def test_stopped_request_is_marked_and_its_actions_carried(tmp_path: Path):
    """After Stop, the next worker was handed the stopped request as plain history and redid it (Dec 17)."""
    briefs = []

    class W:
        def __init__(self, *a, **k):
            self.actions = []
            self.was_cancelled = False

        def run(self, brief, images=None):
            briefs.append(brief)
            if len(briefs) == 1:
                self.actions = [{"kind": "edit", "what": "rail.css", "status": "ok", "detail": "updated"}]
                raise agent.Cancelled()
            return "fixed the hang"

    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), worker_factory=W, chat_fn=_dispatch)
    orch.run("Fix the dots rail")
    orch.run("You got stuck. Fix the hang first.")
    b = briefs[1]
    assert "do NOT redo or resume" in b
    assert "STOPPED before finishing" in b
    assert "edit rail.css (ok)" in b  # what the stopped worker did, as fact
    assert b.rstrip().endswith("Fix the hang first.")


def test_each_worker_run_is_announced(tmp_path: Path, monkeypatch):
    class UI(FakeUI):
        def __init__(self):
            super().__init__()
            self.events = []

        def emit(self, ev):
            self.events.append(ev)

    class W:
        def __init__(self, *a, **k):
            pass

        def run(self, brief, images=None):
            return "ok"

    ui = UI()
    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=W, chat_fn=_dispatch)
    orch.run("First task\nwith detail")
    orch.run("Second task")
    runs = [e for e in ui.events if e.get("type") == "run_start"]
    assert [(r["run"], r["kind"], r["title"]) for r in runs] == [(1, "new", "First task"), (2, "new", "Second task")]
    assert not any("brief" in r for r in runs)
    monkeypatch.setenv("MENTAT_TRACE_SOURCE", "bench")   # the bench saves no worker log
    orch.run("Third task\nwith detail")
    assert "Third task\nwith detail" in [e for e in ui.events if e.get("type") == "run_start"][-1]["brief"]


def test_tool_end_closes_each_step(tmp_path: Path):
    out = io.StringIO()
    ui = agent.JsonUI(inp=io.StringIO(), out=out, auto_edit=True)
    ui.tool_start("run_command", "git status")
    ui.tool_end("run_command", "ok", "exit code 0")
    evs = [json.loads(l) for l in out.getvalue().splitlines()]
    assert evs[-1] == {"type": "tool_end", "name": "run_command", "status": "ok", "detail": "exit code 0"}


@pytest.mark.parametrize("conducted", [True, False])
def test_leaving_the_chat_ends_its_run_and_saves_the_stop(tmp_path: Path, conducted):
    """The chat's threads end with the program, and the run's command went on without it (#1216)."""
    (tmp_path / "p").mkdir()
    ui, pid, saved = agent.JsonUI(inp=io.StringIO(), out=io.StringIO(), auto_edit=True), tmp_path / "p" / "pid", tmp_path / "s.json"
    ui.approve_command = lambda *a, **k: True
    calls = [{"function": {"name": "run_command", "arguments": {"command": "sh -c 'echo $$ > pid; exec sleep 60'"}}}]

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], session_file=None if conducted else saved)
        w.chat = lambda: {"role": "assistant", "content": "", "tool_calls": calls}  # type: ignore[method-assign]
        return w

    main = agent.Agent(tmp_path / "p", "m", ui, session_file=saved) if conducted else factory(tmp_path / "p", "m", ui=ui)
    orch = Orchestrator(tmp_path / "p", "m", ui=ui, worker_factory=factory, chat_fn=_dispatch) if conducted else None
    lines: queue.Queue = queue.Queue()
    session = threading.Thread(target=agent.json_repl, args=(main, iter(lines.get, None)),
                               kwargs={"orchestrator": orch, "terminal": True}, daemon=True)
    session.start()
    lines.put('{"type": "task", "text": "wait a minute"}\n')
    end = time.monotonic() + 10
    while not (pid.exists() and pid.read_text().strip()):
        assert time.monotonic() < end, "the command never ran"
        time.sleep(0.02)
    began = time.monotonic()
    lines.put('{"type": "quit"}\n')
    stopping.leave(main, orch, session)
    assert not session.is_alive() and time.monotonic() - began < 5
    state = Path(f"/proc/{pid.read_text().strip()}/stat")
    assert not state.exists() or state.read_text().rsplit(")", 1)[1].split()[0] == "Z"
    assert "Stopped by the person" in json.loads(saved.read_text())[-1]["content"]


def test_leaving_never_waits_long_for_a_run_that_hangs():
    stuck = threading.Event()
    session = threading.Thread(target=stuck.wait, daemon=True)
    session.start()
    main = SimpleNamespace(busy=True, starting=False, stops=0, cancel=threading.Event(), steer_lock=threading.Lock())
    began = time.monotonic()
    stopping.leave(main, None, session, within=0.2)
    assert main.cancel.is_set() and time.monotonic() - began < 2
    main.busy = False
    stopping.leave(main, None, session)   # nothing runs: no wait at all
    assert time.monotonic() - began < 2
    stuck.set()


@pytest.mark.parametrize("where", ["front", "worker"])
def test_ctrl_c_ends_the_conductors_run_not_the_program(tmp_path: Path, where):
    """`mentat --orchestrator` without an input box runs all of it on the main thread."""
    def press(*a, **k):
        raise KeyboardInterrupt

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        w.chat = press  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), worker_factory=factory, chat_fn=_dispatch)
    if where == "front":
        orch._ask_front = press  # type: ignore[method-assign]
    assert "Stopped by the person" in orch.run("go") and orch.was_cancelled and not orch.busy
    assert not orch.cancel.is_set()
