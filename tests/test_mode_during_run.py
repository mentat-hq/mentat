"""A change of mode during a run reaches the conductor's worker (#1217): Ask at once, the other way after the run."""
import io
import json
import threading
import time

import pytest

from mentat import agent, modes
from mentat import plan as plan_mod
from mentat.orchestrator import Orchestrator
from test_stop_orchestrator import _dispatch, _pipe, _send


def _until(ok):
    end = time.monotonic() + 10
    while not ok():
        assert time.monotonic() < end, "waited 10 s"
        time.sleep(0.01)


@pytest.fixture
def chat(tmp_path):
    """start(mode) runs a job in that mode, whose worker calls the model once for each `step()`."""
    inp, feed = _pipe()
    out, go, workers, front = io.StringIO(), threading.Semaphore(0), [], [_dispatch]
    main = agent.Agent(tmp_path, "m", agent.JsonUI(inp=inp, out=out, auto_edit=True))
    main.ui.check_diagnostics = lambda path: []   # no editor answers here

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], plan=kw["plan"])
        w.seen = []

        def reply():
            w.seen.append({t["function"]["name"] for t in w.tools()})
            go.acquire()
            if w.cancel.is_set():
                raise agent.Cancelled()
            return {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "write_file", "arguments": {"path": f"f{len(w.seen)}.txt", "content": "x\n"}}}]}

        w.chat = reply
        workers.append(w)
        return w

    orch = Orchestrator(tmp_path, "m", ui=main.ui, worker_factory=factory, chat_fn=lambda *a: front[0](*a))
    th = threading.Thread(target=agent.json_repl, args=(main,), kwargs={"inp": inp, "orchestrator": orch}, daemon=True)
    th.start()

    class Chat:
        def mode(self, name):
            _send(feed, {"type": "set_mode", "mode": name})
            _until(lambda: modes.current(main) == name)

        def start(self, name):
            self.mode(name)
            _send(feed, {"type": "task", "text": "write the files"})
            _until(lambda: workers and workers[-1].seen)
            return workers[-1]

        def step(self, w):
            n = len(w.seen)
            go.release()
            _until(lambda: len(w.seen) > n)

        def send(self, text):
            _send(feed, {"type": "task", "text": text})

        def click_ask(self):
            _send(feed, {"type": "set_mode", "mode": "ask"})

        def cancel(self):
            _send(feed, {"type": "cancel"})
            _until(lambda: orch.cancel.is_set() or not orch.busy)   # before the model answers, or it takes one more step

        def stop(self):
            self.cancel()
            go.release()
            _until(lambda: not orch.busy)
            while go.acquire(blocking=False):
                pass

        def notes(self):
            return [e["text"] for ln in out.getvalue().splitlines() if (e := json.loads(ln)).get("type") == "mode_note"]

    it = Chat()
    it.main, it.orch, it.front, it.workers = main, orch, front, workers
    yield it
    it.cancel()
    go.release(50)
    _until(lambda: not orch.busy)
    _send(feed, {"type": "quit"})
    th.join(5)


def test_ask_mode_takes_the_write_tools_at_once_and_edit_gives_them_back(chat, tmp_path):
    w = chat.start("edit")
    assert "write_file" in w.seen[0]
    chat.mode("ask")
    _until(lambda: w.plan)
    chat.step(w)   # it had asked for the write before: that doesn't happen either
    assert not (tmp_path / "f1.txt").exists() and "in Ask mode, which only reads" in str(w.messages[-1]["content"])
    assert not {"write_file", "run_command"} & w.seen[1] and "PLAN MODE" in w.messages[0]["content"]
    assert chat.orch._spawn_worker().plan   # a restart, or the next step of a plan
    chat.mode("auto")
    _until(lambda: not w.plan)
    chat.step(w)
    assert (tmp_path / "f2.txt").exists() and "write_file" in w.seen[2] and "PLAN MODE" not in w.messages[0]["content"]
    assert chat.notes() == ["The running work can only read, from its next step on.", "The running work can change files again."]


def test_a_run_asked_in_ask_mode_stays_read_only(chat, tmp_path):
    w = chat.start("ask")
    chat.mode("auto")
    chat.step(w)
    assert w.plan and "write_file" not in w.seen[1] and chat.orch.plan_only and not (tmp_path / "f1.txt").exists()
    assert chat.notes() == ["The running work stays read-only. The new mode starts when it is done."]


def test_ask_mode_does_not_wait_for_an_answer_that_is_being_written(chat, tmp_path):
    """A message sent during the run keeps the session busy until the front model has answered it."""
    w, asked, answer = chat.start("edit"), threading.Event(), threading.Event()

    def slow(*a):
        asked.set()
        answer.wait(10)
        return {"message": {"role": "assistant", "content": "It writes files."}}

    chat.front[0] = slow
    chat.send("how is it going?")
    assert asked.wait(10)
    chat.click_ask()
    _until(lambda: w.plan)
    chat.step(w)
    assert not (tmp_path / "f1.txt").exists()
    answer.set()
    _until(lambda: modes.current(chat.main) == "ask")
    assert len(chat.notes()) == 1


def test_a_message_to_a_run_asked_in_ask_mode_gives_it_no_write_tools(chat):
    w = chat.start("ask")
    chat.mode("edit")
    n = len(chat.orch.messages)
    chat.front[0] = lambda *a: {"message": {"role": "assistant", "content": "It reads files."}}
    chat.send("how is it going?")
    _until(lambda: len(chat.orch.messages) >= n + 2)
    assert w.plan and chat.orch.plan_only and chat.orch._spawn_worker().plan   # as a restart makes it


def test_a_held_run_says_nothing_about_the_next_one(chat):
    w = chat.start("edit")
    chat.mode("ask")
    chat.stop()
    n = len(chat.workers)
    chat.send("what is in here?")
    _until(lambda: len(chat.workers) > n and chat.workers[-1].seen)
    chat.mode("edit")
    assert chat.workers[-1] is not w and chat.workers[-1].plan and chat.orch.plan_only
    _until(lambda: chat.notes()[-1] == "The running work stays read-only. The new mode starts when it is done.")   # told after the change


def test_a_worker_made_before_the_change_is_held_when_it_starts(tmp_path):
    orch = Orchestrator(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), chat_fn=_dispatch)
    w = orch._spawn_worker()
    w.push.on = True
    orch.starting = True   # the front model still decides
    assert orch.set_plan(True)
    orch._spawn_worker = lambda: w
    w.run = lambda brief, images=None: f"read-only: {w.plan}, pushed to edit: {w.push.on}"
    assert orch._run_worker("write it")[0] == "read-only: True, pushed to edit: False"


def test_the_terminals_way_reaches_the_run_too(chat):
    w, said = chat.start("edit"), []
    chat.main.ui.info = said.append
    modes.Switch(chat.main).command("/mode ask")
    assert w.plan and said == ["(The running work can only read, from its next step on.)"]


def test_without_a_run_nothing_is_said_and_the_next_one_has_the_mode(chat):
    chat.mode("ask")
    chat.mode("edit")
    assert chat.notes() == [] and not chat.start("edit").plan


def test_a_plan_of_steps_ends_when_ask_mode_comes(tmp_path):
    orch = Orchestrator(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), chat_fn=_dispatch)
    plan = plan_mod.Plan(files=["a.py"], symbols=[], steps=["one", "two", "three"])
    orch.busy = True
    orch.set_plan(True)
    orch._run_restartable = lambda *a, **k: pytest.fail("a step ran in Ask mode")
    said = orch._run_steps("do it", plan, "half of one")
    assert said.startswith("**Not finished:** 0 of 3 steps done (Ask mode is on).")
