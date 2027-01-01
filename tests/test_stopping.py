"""Stop reaches mentat in every phase of a request, not only while a worker runs (stopping.py)."""
import io
import subprocess
import threading
import time
from pathlib import Path

import pytest

from mentat import agent, edittx, focused, orchestrator, ssh, stopping
from mentat.orchestrator import PERSON_STOP, Orchestrator
from test_hang_regressions import _events, _pipe, _send, _wait_for
from test_stop_orchestrator import _dispatch


class Chat:
    """json_repl with an orchestrator. `front` answers the front model's calls, a worker runs until it is stopped."""

    def __init__(self, root: Path, front, linger: float = 0.0):
        inp, self.feed = _pipe()
        self.out, self.workers = io.StringIO(), []
        self.main = agent.Agent(root, "m", agent.JsonUI(inp=inp, out=self.out, auto_edit=True))

        def worker(r, model, **kw):
            w = agent.Agent(r, model, kw["ui"])

            def chat():
                w.cancel.wait(20)
                time.sleep(linger)
                raise agent.Cancelled()

            w.chat = chat  # type: ignore[method-assign]
            self.workers.append(w)
            return w

        self.orch = Orchestrator(root, "m", ui=self.main.ui, worker_factory=worker, chat_fn=front)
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
    a = agent.Agent(tmp_path, "m", agent.JsonUI(inp=inp, out=out))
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


def _alone(root: Path, in_the_gap):
    """json_repl without an orchestrator. `in_the_gap` runs once, when a message's turn has come and its run hasn't begun."""
    inp, feed = _pipe()
    out, asked = io.StringIO(), []
    a = agent.Agent(root, "m", agent.JsonUI(inp=inp, out=out))
    mark, left = a.mark_inflight, [in_the_gap]

    def marked(*args, **kw):
        mark(*args, **kw)
        if left:
            left.pop()(a, feed)

    def chat():
        asked.append(a.messages[-1]["content"])
        return {"role": "assistant", "content": "Hello."}

    a.mark_inflight, a.chat = marked, chat  # type: ignore[method-assign]
    loop = threading.Thread(target=agent.json_repl, args=(a,), kwargs={"inp": inp}, daemon=True)
    loop.start()
    return a, feed, out, asked, loop


@pytest.mark.parametrize("first", ["long job", "/help"])
@pytest.mark.parametrize("stop", [{"type": "cancel"}, {"type": "edit_message", "index": 0, "text": "other job"},
                                  {"type": "task", "text": "stop"}, {"type": "steer", "id": "s1", "text": "stop"}])
def test_a_stop_just_before_the_run_begins_stops_it(tmp_path: Path, monkeypatch, stop, first):
    """#1710: it found no run yet and cancelled nothing, so an edit waited behind a run that nobody had stopped."""
    ran = []
    monkeypatch.setattr(agent, "no_model", lambda a, text, *_: {"code": lambda _: ran.append(text) or "Help."} if text == "/help" else {})

    def gap(a, feed):
        _send(feed, stop)
        assert _wait_for(lambda: getattr(a, "stops", 0) == 1)
        if stop["type"] == "cancel":  # pressed twice
            _send(feed, stop)
            assert _wait_for(lambda: a.stops == 2)

    a, feed, out, asked, loop = _alone(tmp_path, gap)
    _send(feed, {"type": "task", "text": first})
    ends = lambda: [e for e in _events(out) if e["type"] in ("cancelled", "done", "error")]  # noqa: E731
    assert _wait_for(ends)
    assert [(e["type"], e.get("idle")) for e in ends()] == [("cancelled", None)] and not asked and not ran
    if stop["type"] == "edit_message":
        assert _wait_for(lambda: any(e["type"] == "rewound" for e in _events(out)))
    _send(feed, {"type": "task", "text": "hi"})  # the Stop is over
    assert _wait_for(lambda: len(ends()) == 2)
    assert ends()[1]["type"] == "done" and len(asked) == 1 and not a.runs_pending and not a.starting
    assert [m["content"] for m in a.messages if m["role"] == "user"] == {
        "cancel": [first, "hi"], "edit_message": ["hi"]}.get(stop["type"], [first, "stop", "hi"])
    _send(feed, {"type": "quit"})
    loop.join(5)
    assert not loop.is_alive()


def test_a_message_that_fails_before_its_run_leaves_nothing_to_stop(tmp_path: Path):
    def gap(a, feed):
        _send(feed, {"type": "cancel"})
        assert _wait_for(a.cancel.is_set)
        raise OSError("disk full")

    a, feed, out, asked, loop = _alone(tmp_path, gap)
    _send(feed, {"type": "task", "text": "long job"})
    assert _wait_for(lambda: any(e["type"] == "error" for e in _events(out)))
    assert not a.cancel.is_set() and not a.runs_pending and not a.claims_pending
    _send(feed, {"type": "cancel"})
    assert _wait_for(lambda: any(e["type"] == "cancelled" and e.get("idle") for e in _events(out))) and not asked
    _send(feed, {"type": "quit"})
    loop.join(5)


def _stop_after(call, seconds=0.5):
    """Run `call(event)` with a Stop after `seconds`: what it gave or raised, and how long after the Stop."""
    stop = threading.Event()
    threading.Timer(seconds, stop.set).start()
    start = time.monotonic()
    try:
        out = call(stop)
    except Exception as e:  # noqa: BLE001 - the test looks at it
        out = e
    return out, time.monotonic() - start - seconds


def test_stop_ends_a_command_and_what_it_started(tmp_path: Path):
    out, late = _stop_after(lambda stop: stopping.run(
        ["bash", "-c", f"trap '' TERM INT; (sleep 4; touch {tmp_path}/late) & sleep 30"], timeout=60, cancel=stop))
    assert isinstance(out, stopping.Stopped) and late < 3
    time.sleep(4)
    assert not (tmp_path / "late").exists()


def test_a_stoppable_command_is_like_subprocess_run():
    big = "x" * 300_000  # more than a pipe holds
    r = stopping.run(["bash", "-c", "sleep 0.5; cat; echo oops >&2; exit 3"], timeout=20, input=big, cancel=threading.Event())
    assert (r.returncode, r.stdout, r.stderr) == (3, big, "oops\n")
    with pytest.raises(subprocess.TimeoutExpired):
        stopping.run(["sleep", "20"], timeout=0.4)


def test_stop_ends_the_done_checks_tests(tmp_path: Path):
    (tmp_path / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(60)\n")
    out, late = _stop_after(lambda stop: focused.pytest(tmp_path, ["test_slow.py"], cancel=stop), 1.5)
    assert out.ok is None and late < 3
    out, late = _stop_after(lambda stop: edittx.run_tests(tmp_path, tmp_path / "test_slow.py", stop), 1.5)
    assert out.ok is None and late < 3


def test_stop_ends_a_remote_command_here_and_on_the_host(tmp_path: Path, monkeypatch):
    m = ssh.SSHManager(config_path=tmp_path / "none")
    sent = []
    monkeypatch.setattr(m, "build_ssh_cmd", lambda host, cmd: sent.append(cmd) or ["bash", "-c", "true" if "kill" in cmd else "sleep 30"])

    def call(stop):
        m.cancel = stop
        return m.remote_exec("box", "make all")

    out, late = _stop_after(call)
    assert out.startswith("STOPPED by the person on box") and late < 3
    assert _wait_for(lambda: len(sent) == 2) and "kill -s TERM" in sent[1]
    assert sent[1].split("run-")[1].split(".pid")[0] == sent[0].split("run-")[1].split(".pid")[0]


@pytest.mark.parametrize("typed, how", [("", "sudo -n kill"), ("secret\n", "sudo kill")])
def test_stop_ends_the_root_part_of_a_remote_command(tmp_path: Path, monkeypatch, typed, how):
    m = ssh.SSHManager(config_path=tmp_path / "none")
    ran = []

    def run(host, cmd, timeout, stdin=None, cancel=None):
        ran.append((cmd, stdin))
        if "kill" in cmd:
            return subprocess.CompletedProcess([], 0, "", "")
        if typed and stdin is None:
            return subprocess.CompletedProcess([], 1, "", "sudo: a password is required")
        raise stopping.Stopped("stopped by the person")

    monkeypatch.setattr(m, "_run", run)
    m.prompt = lambda *_a: "secret"
    out = m.remote_exec("box", "sudo apt upgrade")
    assert "has not checked" in out and "secret" not in out
    assert _wait_for(lambda: "kill" in ran[-1][0])
    assert how in ran[-1][0] and (ran[-1][1] or "") == typed and "secret" not in ran[-1][0]


def test_a_remote_write_is_not_cut_in_the_middle(tmp_path: Path, monkeypatch):
    m = ssh.SSHManager(config_path=tmp_path / "none")
    m.cancel = threading.Event()
    given = []
    monkeypatch.setattr(m, "_run", lambda h, c, t, stdin=None, cancel=None: given.append(cancel) or subprocess.CompletedProcess([], 0, "", ""))
    m.remote_write("box", "a.txt", "hi")
    m.remote_read("box", "a.txt")
    assert given == [None, m.cancel]


@pytest.mark.parametrize("when", ["before", "after"])
def test_stop_during_an_edits_check(tmp_path: Path, monkeypatch, when):
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    a = agent.Agent(tmp_path, "m", agent.JsonUI(out=io.StringIO(), auto_edit=True))
    a.ws.cancel = threading.Event()

    class Check:
        last_warning, reverted = "", []

        def before(self, *_a):
            return when == "before" and a.ws.cancel.set()

        def after(self, *_a):
            a.ws.cancel.set()
            return ""

    monkeypatch.setattr(a.ws, "_edit_check", lambda _p: Check())
    out = a.ws._write(f, "x = 2\n")
    if when == "before":
        assert out.startswith("STOPPED") and f.read_text() == "x = 1\n" and not a.ws.undo
    else:
        assert "its check did not finish" in out and f.read_text() == "x = 2\n"


@pytest.mark.parametrize("when", ["approval", "sandbox"])
def test_no_command_starts_after_stop(tmp_path: Path, monkeypatch, when):
    a = agent.Agent(tmp_path, "m", agent.TerminalUI(allow=["touch"]))
    a.ws.use_worktree = False

    def then_stop(real):
        def run(*args, **kw):
            got = real(*args, **kw)
            a.cancel.set()
            return got
        return run

    if when == "approval":
        monkeypatch.setattr(a.ui, "approve_command", then_stop(lambda command: True))
    else:
        monkeypatch.setattr(a.ws, "_as_mentat_left", then_stop(a.ws._as_mentat_left))
        monkeypatch.setattr(a.ui, "approve_command", lambda command: True)
    out = a.call("run_command", {"command": f"touch {tmp_path / 'made'}"})
    assert out == "STOPPED by the person before the command ran. Nothing happened." and not (tmp_path / "made").exists()


def test_no_remote_command_starts_after_stop(tmp_path: Path, monkeypatch):
    a = agent.Agent(tmp_path, "m", agent.TerminalUI())
    ran = []
    monkeypatch.setattr(a, "ssh", type("S", (), {"host": lambda s, h: None, "decide": lambda s, *x: {"action": "ask"}, "remote_exec": lambda s, *x, **k: ran.append(x) or "ran"})())
    a.ui.approve_remote = lambda host, text, remember: (a.cancel.set() or True, None)
    assert a._remote("remote_exec", {"host": "box", "command": "reboot"}).startswith("STOPPED by the person before") and not ran


@pytest.mark.parametrize("start", [lambda m: m.remote_write("box", "/tmp/x", "made up"), lambda m: m.job_start("box", "make all"), lambda m: m.remote_exec("box", "make all")])
def test_stop_during_the_login_starts_nothing_on_the_host(tmp_path: Path, monkeypatch, start):
    m, ran = ssh.SSHManager(config_path=tmp_path / "none"), []
    m.cancel = threading.Event()
    m.prompt = lambda *a: "made-up"
    monkeypatch.setattr(m, "_run", lambda host, cmd, *a: ran.append(cmd) or subprocess.CompletedProcess(cmd, 255, "", "box: Permission denied (publickey,password)."))
    monkeypatch.setattr(m, "resolved", lambda host: {})
    monkeypatch.setattr(m, "open_with_password", lambda host, pw: m.cancel.set() or (True, ""))
    try:
        said = start(m)
    except OSError as e:
        said = str(e)
    assert said.startswith("STOPPED by the person before it ran on box") and len(ran) == 1


def test_stop_ends_a_program_with_a_session_of_its_own(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", agent.TerminalUI())
    a.ws.use_worktree, a.ui.approve_command = False, lambda command: True
    out, late = _stop_after(lambda stop: setattr(a.ws, "cancel", stop) or a.ws.run_command(f"setsid sh -c 'sleep 3; touch {tmp_path}/late' & sleep 30"))
    assert out.startswith("STOPPED by the person") and late < 3
    time.sleep(3)
    assert not (tmp_path / "late").exists()
