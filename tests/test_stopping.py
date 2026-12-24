"""Stop reaches mentat in every phase of a request, not only while a worker runs (stopping.py)."""
import io
import threading
import time
from pathlib import Path

import pytest

from mentat import agent, orchestrator
from mentat.orchestrator import PERSON_STOP, Orchestrator
from test_hang_regressions import _events, _pipe, _send, _wait_for
from test_stop_orchestrator import _dispatch


class Chat:
    """json_repl with an orchestrator. `front` answers the front model's calls, a worker runs until it is stopped."""

    def __init__(self, root: Path, front, linger: float = 0.0):
        inp, self.feed = _pipe()
        self.out, self.workers = io.StringIO(), []
        self.main = agent.Agent(root, "m", agent.JsonUI(inp=inp, out=self.out, auto_edit=True), enable_mcp=False)

        def worker(r, model, **kw):
            w = agent.Agent(r, model, kw["ui"], enable_mcp=False)

            def chat():
                w.cancel.wait(20)
                time.sleep(linger)
                raise agent.Cancelled()

            w.chat = chat  # type: ignore[method-assign]
            self.workers.append(w)
            return w

        self.orch = Orchestrator(root, "m", ui=self.main.ui, enable_mcp=False, worker_factory=worker, chat_fn=front)
        self.loop = threading.Thread(target=agent.json_repl, args=(self.main,),
                                     kwargs={"inp": inp, "orchestrator": self.orch}, daemon=True)
        self.loop.start()

    def say(self, text, **more):
        _send(self.feed, {"type": "task", "text": text, **more})

    def ends(self):
        return [e["type"] for e in _events(self.out) if e["type"] in ("cancelled", "done", "error") and not e.get("idle")]

    def running(self):
        assert _wait_for(lambda: self.workers and self.workers[-1].busy)

    def close(self):
        """Still alive after all that: it takes the quit."""
        _send(self.feed, {"type": "quit"})
        self.loop.join(5)
        assert not self.loop.is_alive() and _events(self.out)


@pytest.mark.parametrize("stop", [{"type": "cancel"}, {"type": "task", "text": "stop, wrong repo"}])
def test_stop_while_the_front_model_decides_starts_no_worker(tmp_path: Path, stop):
    asked = threading.Event()

    def front(*a):
        asked.set()
        time.sleep(0.8)
        return _dispatch(*a)

    c = Chat(tmp_path, front)
    c.say("long job")
    assert asked.wait(5)
    _send(c.feed, stop)
    assert _wait_for(lambda: c.ends() == ["cancelled"], 0.7), _events(c.out)
    time.sleep(0.8)  # the front model's answer comes, too late
    assert not c.workers and not c.orch.live and not c.orch.cancel.is_set() and c.ends() == ["cancelled"]
    c.close()
    assert [m["content"] for m in c.orch.messages[1:]][-1] == PERSON_STOP
    assert ("stop, wrong repo" in [m["content"] for m in c.main.messages]) is (stop["type"] == "task")


def test_stop_while_a_question_is_answered_mid_run_keeps_mentat_alive(tmp_path: Path):
    """The Stop also ended the front call, and its Cancelled ended mentat's loop when the worker needed a moment."""
    asked = []

    def front(model, messages, tools):
        asked.append(messages[-1]["content"])
        if len(asked) == 1:
            return _dispatch(model, messages, tools)
        time.sleep(0 if messages[-1]["content"] == "and now?" else 0.6)
        return {"message": {"content": "Fine."}}

    c = Chat(tmp_path, front, linger=0.5)
    c.say("long job")
    c.running()
    c.say("how far are you?")
    assert _wait_for(lambda: len(asked) == 2)
    c.say("also rename the file")  # waits its turn when Stop comes, so it starts nothing
    time.sleep(0.1)
    _send(c.feed, {"type": "cancel"})
    assert _wait_for(lambda: c.ends() == ["cancelled"]), _events(c.out)
    c.say("and now?")
    assert _wait_for(lambda: c.ends() == ["cancelled", "done"]), _events(c.out)
    assert len(asked) == 3 and len(c.workers) == 1
    assert "also rename the file" in [m["content"] for m in c.orch.messages]
    c.close()


@pytest.mark.parametrize("via", ["chat", "worker"])
def test_a_stop_typed_as_a_steer_stops_the_run(tmp_path: Path, via):
    c = Chat(tmp_path, _dispatch)
    c.say("long job")
    c.running()
    _send(c.feed, {"type": "steer", "id": "w1", "text": "stop, wrong file", "via": via})
    assert _wait_for(lambda: c.ends() == ["cancelled"]), _events(c.out)
    kinds = [e["type"] for e in _events(c.out)]
    assert kinds.index("steered") < kinds.index("cancelled")
    c.close()
    assert ("stop, wrong file" in [m["content"] for m in c.main.messages]) is (via == "chat")
    copy = [m["content"] for m in c.orch.messages if "wrong file" in m["content"]]
    assert copy == [(orchestrator.TO_WORKER if via == "worker" else "") + "stop, wrong file"]


def test_a_message_right_after_a_stop_is_a_new_request(tmp_path: Path):
    """The stopped worker needed a moment to end, and the message was passed to it."""
    c = Chat(tmp_path, _dispatch, linger=0.6)
    c.say("long job")
    c.running()
    _send(c.feed, {"type": "cancel"})
    c.say("use b.py instead")
    assert _wait_for(lambda: len(c.workers) == 2 and c.workers[1].busy), _events(c.out)
    assert c.ends() == ["cancelled"] and "use b.py instead" in c.workers[1].messages[1]["content"]
    _send(c.feed, {"type": "cancel"})
    assert _wait_for(lambda: len(c.ends()) == 2)
    c.close()


def test_a_late_stop_or_try_again_leaves_nothing_set(tmp_path: Path):
    c = Chat(tmp_path, lambda *a: time.sleep(0.4) or {"message": {"content": "Hi."}})
    read = c.orch._read_front

    def last_word(*a):
        out = read(*a)
        c.orch.stop_pressed()  # after the last look at the counter
        return out

    c.orch._read_front = last_word  # type: ignore[method-assign]
    c.say("hello")
    assert _wait_for(lambda: c.orch.starting)
    _send(c.feed, {"type": "retry"})
    assert _wait_for(lambda: c.ends() == ["done"]), _events(c.out)
    assert not c.main.retry.is_set() and not c.orch.cancel.is_set() and not c.orch.live
    c.close()


def test_a_restart_of_the_worker_does_not_cancel_a_question(tmp_path: Path):
    """The watchdog's restart sets the same event as Stop."""
    asked = []

    def front(model, messages, tools):
        asked.append(1)
        if len(asked) == 1:
            return _dispatch(model, messages, tools)
        time.sleep(0.6)
        return {"message": {"content": "It is reading a.py."}}

    c = Chat(tmp_path, front, linger=0.5)
    c.say("long job")
    c.running()
    c.say("how far are you?")
    assert _wait_for(lambda: len(asked) == 2)
    c.orch.restart_worker("it hung")
    assert _wait_for(lambda: any(e["type"] == "orch_reply" and "a.py" in e["text"] for e in _events(c.out))), _events(c.out)
    _send(c.feed, {"type": "cancel"})
    assert _wait_for(lambda: c.ends() == ["cancelled"])
    c.close()


def test_a_typed_stop_and_waiting_messages_without_an_orchestrator(tmp_path: Path):
    inp, feed = _pipe()
    out = io.StringIO()
    a = agent.Agent(tmp_path, "m", agent.JsonUI(inp=inp, out=out), enable_mcp=False)
    asked = []

    def chat():
        asked.append(a.messages[-1]["content"])
        if len(asked) == 1:
            a.cancel.wait(20)
            raise agent.Cancelled()
        return {"role": "assistant", "content": "Hello."}

    a.chat = chat  # type: ignore[method-assign]
    loop = threading.Thread(target=agent.json_repl, args=(a,), kwargs={"inp": inp}, daemon=True)
    loop.start()
    _send(feed, {"type": "task", "text": "long job"})
    assert _wait_for(lambda: asked)
    _send(feed, {"type": "task", "text": "then this"})
    _send(feed, {"type": "task", "text": "STOP STOP"})
    assert _wait_for(lambda: any(e["type"] == "cancelled" for e in _events(out)))
    _send(feed, {"type": "task", "text": "hi"})
    assert _wait_for(lambda: any(e["type"] == "done" for e in _events(out)))
    assert len(asked) == 2 and not a.runs_pending
    assert [m["content"] for m in a.messages if m["role"] == "user"] == ["long job", "then this", "STOP STOP", "hi"]
    _send(feed, {"type": "quit"})
    loop.join(5)
