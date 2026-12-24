"""What mentat does about a stuck worker is said in the chat (#681): a short note, rewritten in place, saved with the
chat and never shown to a model."""
import io
import json
import re
import time
from pathlib import Path

import pytest

from mentat import agent, llamacpp, orchestrator
from mentat.orchestrator import Orchestrator

DISPATCH = {"message": {"content": "", "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {}}}]}}


@pytest.fixture
def run(tmp_path: Path, monkeypatch):
    """run(kinds) sends one task through json_repl; worker i is 'stuck' (waits for a restart) or 'ok'."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(orchestrator, "STALL_SECONDS", 50)  # short only while a worker is stuck: a slow machine is no stall

    def go(kinds, more=()):
        events: list[dict] = []
        ui = agent.JsonUI()
        real = ui.emit
        ui._out = io.StringIO()
        ui.emit = lambda e: (events.append(e), real(e))[1]  # type: ignore[method-assign]
        a, spawned, sent = agent.Agent(tmp_path, "m", ui, enable_mcp=False), [], []

        def factory(root, model, **kw):
            w = agent.Agent(root, model, kw["ui"], enable_mcp=False)
            kind = kinds[min(len(spawned), len(kinds) - 1)]
            spawned.append(w)

            def work(brief, images=None):
                sent.append(brief)
                monkeypatch.setattr(orchestrator, "STALL_SECONDS", 0.2 if kind == "stuck" else 50)
                while kind == "stuck" and not w.cancel.is_set():
                    time.sleep(0.01)
                monkeypatch.setattr(orchestrator, "STALL_SECONDS", 50)
                w.was_cancelled = kind == "stuck"
                return orchestrator.PERSON_STOP if kind == "stuck" else "Fixed the dots."

            w.run = work  # type: ignore[method-assign]
            return w

        orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, worker_factory=factory,
                            chat_fn=lambda m, msgs, t: (sent.append([dict(x) for x in msgs]), DISPATCH)[1])

        def lines():
            for i, text in enumerate(["fix the dots", *more]):
                yield json.dumps({"type": "task", "text": text, "mid": f"m{i}"}) + "\n"
                limit = time.monotonic() + 20
                while sum(e["type"] in ("done", "cancelled") for e in events) <= i and time.monotonic() < limit:
                    time.sleep(0.01)

        agent.json_repl(a, lines(), orchestrator=orch)
        return a, orch, [e for e in events if e["type"] == "note"], sent, events

    return go


def test_a_retry_and_a_restart_share_one_note(run, tmp_path: Path):
    a, orch, notes, _, events = run(["stuck", "ok"])
    assert [n["text"] for n in notes] == [
        "No progress for 0 minutes, so I'm trying that step again.",
        "No progress for 0 minutes, so I'm starting over with a fresh worker. It has happened 2 times now."]
    assert len({n["id"] for n in notes}) == 1
    seen = a._visible_messages()
    assert [m["content"] for m in seen] == ["fix the dots", notes[-1]["text"], "Fixed the dots."]  # after a reload too
    assert seen[1]["note"] == notes[0]["id"]
    a.session_file = tmp_path / "chat" / "session.json"
    a.save_session()
    a.messages = a.messages[:1]
    assert a.load_session() == 2 and a._visible_messages() == seen
    assert any("conductor: no progress" in e.get("text", "") for e in events)  # the worker's transcript keeps its line


def test_no_model_ever_reads_a_note(run, monkeypatch):
    a, orch, notes, sent, _ = run(["stuck", "ok"], more=["and the rail"])
    assert not any("trying that step" in str(m) or "minutes, so" in str(m) for m in llamacpp._messages(a.messages))
    assert notes and "trying that step again" not in json.dumps(sent)
    assert not any("trying that step" in str(m.get("content")) or "fresh worker" in str(m.get("content")) for m in a.messages[1:])
    orch.load_history(a._visible_messages())  # what a reload does
    assert [m["content"] for m in orch.messages[1:]] == ["fix the dots", "Fixed the dots.", "and the rail", "Fixed the dots."]
    # The same run with nobody to tell: every request to a model is the same, but for the seconds in a restart's reason.
    monkeypatch.setattr(Orchestrator, "_tell", lambda *args: None)
    _, _, none, without, _ = run(["stuck", "ok"], more=["and the rail"])
    assert not none and len(sent) == 5 and [re.sub(r"\d+", "0", str(x)) for x in without] == [re.sub(r"\d+", "0", str(x)) for x in sent]


def test_giving_up_is_a_message_of_its_own_and_is_saved_once(run, monkeypatch):
    monkeypatch.setattr(orchestrator, "MAX_RESTARTS", 0)
    a, orch, notes, _, events = run(["stuck"])
    assert any("I'm starting once more from your original request" in n["text"] for n in notes)
    assert notes[-1]["id"] != notes[-2]["id"]
    assert ", so I stopped. It has happened" in notes[-1]["text"] and notes[-1]["text"].endswith('Say "start fresh" to try again.')
    last = [m["content"] for m in a._visible_messages()][-2:]
    assert last[0] == notes[-2]["text"] and last[1].startswith("(Stopped by mentat's conductor:")


def _tell(calls, gap=0.0):
    orch, out, told = Orchestrator.__new__(Orchestrator), [], {}
    orch.on_note = lambda nid, text, keep: out.append((nid, text))
    for kind in calls:
        orch._tell(told, kind, kind, "Restarting the worker")
        if gap:
            told["at"] -= gap
    return out


def test_at_most_one_new_note_in_five_minutes():
    ids = [nid for nid, _ in _tell(["stall", "stuck", "stall"])]
    assert len(set(ids)) == 1  # other trouble right after rewrites the note
    ids = [nid for nid, _ in _tell(["stall", "stuck", "stall"], gap=orchestrator.NOTE_SECONDS)]
    assert ids[0] != ids[1] and ids[2] == ids[0]  # later it gets its own, and the first trouble keeps its note


def test_an_action_that_did_nothing_is_not_told():
    orch, out = Orchestrator.__new__(Orchestrator), []
    orch.on_note = lambda *a: out.append(a)
    orch._tell({}, "stall", "No progress", "Nothing is running to restart.")
    assert not out
