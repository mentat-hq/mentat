"""The switch EDIT_PUSH (src/mentat/editpush.py) and the plan of its test (bench/ladder/edit-push.py)."""
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, editpush
from test_agent import FakeUI

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/edit-push.py")))
READ = ("read_file", {"path": "a.py"})
EDIT = ("replace_in_file", {"path": "a.py", "old": "x = 1", "new": "x = 2"})


def worked(tmp_path, monkeypatch, calls, on="1", worker=True, thought=editpush.THOUGHT + 1):
    """A run whose first reply thinks at length. Per reply: is thinking off, and the tools it may use."""
    monkeypatch.setenv("MENTAT_EDIT_PUSH", on)
    (tmp_path / "a.py").write_text("x = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI(), auto_checks=False)
    a.role_note, a.ws.in_worker = agent.WORKER_ROLE, worker
    seen, bodies = [], []
    monkeypatch.setattr(agent.llm, "open_stream", lambda _t: (SimpleNamespace(close=lambda: None), ""))
    monkeypatch.setattr(agent.llm, "wire", lambda body: bodies.append(body) or body)

    def stream(_conn, _path, body, _socks):
        n = len(seen)
        seen.append((body.get("think") is False, {t["function"]["name"] for t in body["tools"]}))
        if n == 0:
            yield {"message": {"thinking": "p" * thought}}
        if n < len(calls):
            yield {"message": {"tool_calls": [{"function": {"name": calls[n][0], "arguments": calls[n][1]}}]}}
        else:
            yield {"message": {"content": "All done."}}
        yield {"done": True, "done_reason": "stop"}

    monkeypatch.setattr(agent.llm, "stream", stream)
    a.run("fix a.py")
    return a, seen


def test_it_holds_the_worker_to_editing_until_the_first_edit(tmp_path, monkeypatch):
    a, seen = worked(tmp_path, monkeypatch, [READ, EDIT])
    assert [off for off, _ in seen] == [False, True, False]
    assert seen[1][1] == set(editpush.TOOLS) and "run_command" in seen[0][1] & seen[2][1]
    assert [m for m in a.messages if m["role"] == "tool"][0]["content"].endswith(editpush.NOTE)
    assert sum(m["role"] == "user" for m in a.messages) == 1 and a.messages[2]["thinking"]  # the design stays in the prompt
    assert {k: v for k, v in a.trace.guards.items() if k.startswith("edit_push")} == {"edit_push": 1, "edit_push_edited": 1}


def test_it_gives_up_after_five_replies_and_pushes_once(tmp_path, monkeypatch):
    reads = [("read_file", {"path": "a.py", "start": n, "end": n + 1}) for n in range(1, 9)]
    a, seen = worked(tmp_path, monkeypatch, reads)
    assert [off for off, _ in seen[:8]] == [False, *[True] * editpush.REPLIES, False, False]
    assert a.trace.guards["edit_push"] == a.trace.guards["edit_push_ignored"] == 1


@pytest.mark.parametrize("odd", [{"on": "0"}, {"worker": False}, {"thought": 10_000}, {"calls": [EDIT, READ]}])
def test_nothing_changes_otherwise(tmp_path, monkeypatch, odd):
    a, seen = worked(tmp_path, monkeypatch, **{"calls": [READ, EDIT], **odd})
    assert not any(off for off, _ in seen) and not a.trace.guards["edit_push"]


def test_without_a_tool_result_it_asks_in_a_message():
    push, chat = editpush.EditPush(True, []), [{"role": "user", "content": "(empty reply)"}]
    push.think("p" * editpush.THOUGHT + "the design")
    push.before_reply(chat, FakeUI(), lambda _name: None)
    assert push.active and chat[-1]["role"] == "user" and chat[-1]["content"].startswith(editpush.NOTE)
    assert chat[-1]["content"].endswith("the design") and len(chat[-1]["content"]) < 2000
    del chat[1:]  # a compaction
    push.before_reply(chat, FakeUI(), lambda _name: None)
    push.before_reply(chat, FakeUI(), lambda _name: None)
    assert len(chat) == 2


def ran(ok=False, pushed=True, edited=True, right=False):
    return {"pass": ok, "pushed": pushed, "edited": edited if pushed else None, "right": right or ok}


@pytest.mark.parametrize("part, odd, runs, says", [
    ("r1a", {}, 4, "Add up the two cards. r1a: P 4, E 4, R 0,"),
    ("r1b", {1: ran(edited=False), 2: ran(pushed=False), 3: ran(right=True)}, 4, "Add up the two cards. r1b: P 3, E 2, R 1,"),
    ("r1a", {n: ran(edited=False) for n in range(3)}, 3, "Delete: 3 pushed"),
    ("r2a", {0: ran(ok=True), 1: ran()}, 4, "Add up the two cards. r2a: P 2, E 2, R 0, pr201 pushed 2 and failed 1."),
    ("r2b", {0: ran(), 1: ran(edited=False)}, 2, "Delete: pr201 failed twice"),
    ("r2b", {0: ran(pushed=False), 1: ran(pushed=False)}, 4, "Add up the two cards. r2b: P 2, E 2, R 0, pr201 pushed 0"),
])
def test_the_rule(part, odd, runs, says):
    step = PLAN.step
    step.__globals__["PART"] = part
    rows = []
    while not isinstance(nxt := step(rows), str):
        rows.append({"task": nxt[1], "seed": nxt[2], **odd.get(len(rows), ran())})
    assert (len(rows), nxt[:len(says)]) == (runs, says)


def test_every_run_is_asked_for_once():
    every = [r for part in PLAN.PARTS.values() for r in part]
    assert len(set(every)) == len(every) == 16


def test_an_edit_counts_only_soon_after_the_push(tmp_path):
    f = tmp_path / "e.jsonl"

    def look(*events, cut=False):
        f.write_text("".join(json.dumps(e) + "\n" for e in events))
        return PLAN.look(f, cut)
    push = {"t": 100, "type": "info", "text": "(no edit after 40001 characters of thinking; asking for the first one)"}
    edit = {"type": "tool_end", "name": "replace_in_file", "status": "ok"}
    end = {"t": 900, "type": "done"}
    assert look(push, {"t": 200, **edit}, end) == {"pushed": True, "edited": True}
    assert look(push, {"t": 200, **edit, "status": "failed"}, {"t": 500, **edit}, end)["edited"] is False
    assert look(push, {"t": 300, "type": "x"}, cut=True)["edited"] is None
    assert look(push, {"t": 300, "type": "done"})["edited"] is False  # ended by itself without an edit
    assert look({"t": 50, **edit}, end) == {"pushed": False, "edited": None}
