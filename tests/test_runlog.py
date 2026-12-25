"""A view that opens during a run gets the chat and the run as they stand (src/mentat/runlog.py)."""
import io
import json
import os
import threading
import time
import types

from mentat import agent, runlog


def _ui():
    out = io.StringIO()
    ui = agent.JsonUI(inp=io.StringIO(""), out=out)
    chat = types.SimpleNamespace(_visible_messages=lambda: [{"role": "user", "content": "all of it"}],
                                 chat_record=types.SimpleNamespace(view=lambda: {"jobs": [{"n": 1}]}))

    def attach():
        assert ui.run_log.heard({"type": "attach"}, ui, chat)
        got = json.loads(out.getvalue().splitlines()[-1])
        assert got["type"] == "restored" and got["chat"] == {"jobs": [{"n": 1}]}  # the Overview's finished work
        return got["messages"], [{k: v for k, v in e.items() if k != "at"} for e in got["run"]]
    return ui, attach


ASKED = {"type": "asked", "text": "fix it", "images": [], "mid": "m1"}


def test_a_run_is_told_again_in_order_and_short():
    ui, attach = _ui()
    ui.run_log.begin([{"role": "user", "content": "before"}])
    ui.run_log.asked({"text": "fix it", "mid": "m1"})
    ui.think("a"); ui.think("b")
    ui.progress({"phase": "thinking"}); ui.progress({"phase": "writing"})
    ui.tool_start("run_command", "ls")
    ui.tool_output("1\n"); ui.tool_output("2\n")
    ui.emit({"type": "sessions", "sessions": []})  # not a part of the run
    messages, run = attach()
    assert messages == [{"role": "user", "content": "before"}]
    assert run == [ASKED, {"type": "think", "text": "ab"}, {"type": "tool_start", "name": "run_command", "detail": "ls"},
                   {"type": "tool_output", "text": "1\n2\n"}]
    assert sum('"tool_output"' in line for line in ui._out.getvalue().splitlines()[:-1]) == 2  # the open view got both


def test_a_long_run_stays_short(monkeypatch):
    ui, attach = _ui()
    ui.run_log.begin([])
    ui.run_log.asked({"text": "fix it", "mid": "m1"})
    for i in range(5):
        ui.say(str(i)); ui.progress({"n": i})  # a progress note comes twice a second while text streams
    assert attach()[1] == [ASKED, {"type": "say", "text": "01234"}, {"type": "progress", "n": 4}]
    monkeypatch.setattr(runlog, "MAX_EVENTS", 10)
    for i in range(30):
        ui.tool_start("read_file", str(i))
    run = attach()[1]
    assert len(run) == 10 and run[0] == ASKED and run[-1]["detail"] == "29"


def test_a_run_that_failed_says_why():
    ui, attach = _ui()
    ui.run_log.begin([])
    ui.say("half")
    failed = {"type": "error", "text": "the model is gone"}
    ui.emit(failed)
    assert attach() == ([{"role": "user", "content": "all of it"}], [failed])


def test_a_message_sent_during_the_run_shows_once_it_is_taken():
    ui, attach = _ui()
    ui.run_log.begin([])
    for msg in ({"type": "steer", "id": 1, "text": "also this"}, {"type": "steer", "id": 2, "text": "taken back"},
                {"type": "unsteer", "id": 2}, {"type": "steer", "id": 3, "text": "to the worker", "via": "worker"}):
        assert not ui.run_log.heard(msg, ui, None)
    assert attach()[1] == []
    ui.steered([1, 2, 3])
    assert attach()[1] == [{**ASKED, "text": "also this", "mid": "", "steered": True}]


def test_no_run_no_events():
    ui, attach = _ui()
    ui.info("hello")
    assert attach() == ([{"role": "user", "content": "all of it"}], [])
    ui.run_log.begin([])
    ui.say("x")
    ui.emit({"type": "cancelled", "idle": True})  # Stop with nothing to stop
    assert attach()[1]
    ui.emit({"type": "done", "text": "x"})
    ui.run_log.started({"text": "stop", "_stopped": True}, ui, None)  # typed: its run has ended already
    assert attach() == ([{"role": "user", "content": "all of it"}], [])


def test_a_card_is_asked_again_until_it_is_answered(tmp_path):
    out, (rfd, wfd) = io.StringIO(), os.pipe()
    pipe = os.fdopen(wfd, "w", buffering=1)
    ui = agent.JsonUI(inp=os.fdopen(rfd), out=out)
    a = agent.Agent(tmp_path, "m", ui=ui, session_file=tmp_path / "s.json", enable_mcp=False)
    ui.start_reader(a)
    ui.run_log.begin([])
    got = {}
    t = threading.Thread(target=lambda: got.update(ok=ui.approve_command("rm x")), daemon=True)
    t.start()

    def lines(kind, n):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            found = [e for e in map(json.loads, out.getvalue().split("\n")[:-1]) if e["type"] == kind]
            if len(found) >= n:
                return found
            time.sleep(0.01)
        raise AssertionError(f"no {kind} came")

    def runs(n):
        return [e for e in lines("restored", n)[-1]["run"] if e["type"] == "approve_command"]
    lines("approve_command", 1)
    ui.emit({"type": "error", "text": "a check failed"})  # ends the log, but the card still waits
    print(json.dumps({"type": "attach"}), file=pipe)
    card = runs(1)
    assert len(card) == 1
    print(json.dumps({"type": "approval", "id": card[0]["id"], "approved": True}), file=pipe)
    print(json.dumps({"type": "attach"}), file=pipe)
    assert runs(2) == []
    t.join(5)
    pipe.close()
    assert got == {"ok": True}


def test_the_end_says_how_long_the_run_waited_for_the_person(monkeypatch):
    now = [1000]
    monkeypatch.setattr("mentat.runlog._now", lambda: now[0])
    log = runlog.RunLog()

    def at(ms, do):
        now[0] = ms
        do()

    log.begin([])
    at(2000, lambda: log.add({"type": "approve_edit", "id": 1}))
    at(3000, lambda: log.add({"type": "ask", "id": 2}))  # both open: counted once
    at(5000, lambda: log.answered(1))
    at(6000, lambda: log.answered(2))
    at(6500, lambda: log.answered(2))  # the agent says it again after the panel
    at(8000, lambda: log.add({"type": "approve_command", "id": 3}))  # still open when Stop ends the run
    stop = {"type": "cancelled"}
    at(9000, lambda: log.add(stop))
    assert stop["waited"] == 5000
    log.answered(3)
    log.begin([])
    done = {"type": "done"}
    at(20000, lambda: log.add(done))
    assert "waited" not in done  # the next run starts from nothing
