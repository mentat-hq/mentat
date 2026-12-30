"""/wafer typed on mentat's page: code answers it, not the model, and it is a turn of the chat like any other."""
import json
import re
import threading
import time

import pytest

from mentat import agent as agent_mod, commands, orchestrator
from mentat.erg import data, duck, wafer

ROWS = "die_x,die_y,leak_na,hold_na\n" + "".join(f"{x},{y},{x + y},{x}\n" for x in range(5) for y in range(5))


class Page:
    """An agent as the page starts it. No model is there: asking one fails the test."""

    def __init__(self, root, conductor: bool):
        self.events, self.ui = [], agent_mod.JsonUI()
        self.ui.emit = self._emit
        self.agent = agent_mod.Agent(root, "m", self.ui)
        self.agent.session_file = root / "chat" / "session.json"
        self.agent._run = self._no_model
        self.conductor = orchestrator.Orchestrator(root, "m", ui=self.ui, chat_fn=self._no_model) if conductor else None
        self.asked = []

    def _emit(self, event):
        self.ui.run_log.add(event)
        self.events.append(event)

    def _no_model(self, *args, **kw):
        self.asked.append(args)
        raise RuntimeError("asked the model")

    def ends(self):
        return [e for e in self.events if e["type"] in ("done", "orch_reply", "cancelled", "error")]

    def send(self, *messages, during=None):
        def lines():
            for i, m in enumerate(messages):
                yield json.dumps({"type": "task", "mid": f"m{i}", **m}) + "\n"
                if during:
                    yield from during()
                limit = time.monotonic() + 30
                while len(self.ends()) <= i and time.monotonic() < limit:
                    time.sleep(0.01)
        agent_mod.json_repl(self.agent, lines(), orchestrator=self.conductor)
        return self.ends()


@pytest.fixture(params=[True, False], ids=["conductor", "no conductor"])
def page(request, tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    (tmp_path / "w.csv").write_text(ROWS)
    return Page(tmp_path, request.param)


def test_it_answers_without_the_model_and_the_chat_keeps_it(page, tmp_path):
    [first, second] = page.send({"text": "/wafer w.csv leak_na"}, {"text": "/Wafer w.csv"})
    counts = wafer.typed("w.csv leak_na", tmp_path)
    assert first["type"] == "done" and first["text"] == f"{counts.text()}\n\n{commands.ON_PAGE}" and "| edge, outer 15% |" in first["text"]
    assert second["text"] == "Which column: leak_na, hold_na? For example: `/wafer w.csv leak_na`"
    assert not page.asked and not page.agent.busy and not page.agent.runs_pending
    kept = [(m["role"], m["content"], m.get("mid")) for m in page.agent._visible_messages()]
    assert kept == [("user", "/wafer w.csv leak_na", "m0"), ("assistant", first["text"], None), ("user", "/Wafer w.csv", "m1"), ("assistant", second["text"], None)]
    page.agent.messages = page.agent.messages[:1]
    assert page.agent.load_session() == 4
    if page.conductor:  # "why is the edge high?" can be asked next
        assert [m["content"] for m in page.conductor.messages[1:]] == [k[1] for k in kept]


def test_what_is_wrong_is_the_answer_and_other_words_go_to_the_model(page):
    ends = page.send({"text": "/wafer"}, {"text": "/wafer nope.csv"}, {"text": "/wafers w.csv"}, {"text": "/wafer a\0b.csv"})
    assert [e["text"] for e in ends[:2]] == [wafer.USAGE, "there is no file nope.csv"] and [e["type"] for e in ends[2:]] == ["error", "done"] and len(page.asked) == 1


def test_stop_ends_it(page, monkeypatch):
    reads = threading.Event()

    def slow(*args, stopped, **kw):
        reads.set()
        limit = time.monotonic() + 30
        while not stopped() and time.monotonic() < limit:
            time.sleep(0.01)
        raise duck.DataError("stopped")

    def stop():
        assert reads.wait(30)
        yield '{"type": "cancel"}\n'

    monkeypatch.setattr(commands, "wafer_map", slow)
    [end] = page.send({"text": "/wafer w.csv"}, during=stop)
    assert end["type"] == "cancelled" and not end.get("idle")
    assert re.search("[Ss]topped", page.agent.messages[-1]["content"]) and "data" not in page.agent.messages[-1]["content"]


def test_during_a_run_it_answers_and_the_run_goes_on(page):
    if not page.conductor:
        pytest.skip("without a conductor the page keeps it until the run ends")
    page.conductor.busy = True
    [end] = page.send({"text": "/wafer w.csv leak_na"})
    assert end["type"] == "orch_reply" and end["text"].endswith(commands.ON_PAGE) and page.conductor.busy and not page.asked
