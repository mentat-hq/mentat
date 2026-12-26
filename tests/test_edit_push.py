"""The push to a first edit (src/mentat/editpush.py)."""
from types import SimpleNamespace

import pytest

from mentat import agent, editpush
from test_agent import FakeUI

READ = ("read_file", {"path": "a.py"})
EDIT = ("replace_in_file", {"path": "a.py", "old": "x = 1", "new": "x = 2"})


def worked(tmp_path, monkeypatch, calls, worker=True, thought=editpush.THOUGHT + 1, hosts="", steer=-1):
    """A run whose first reply thinks at length. Per reply: is thinking off, and the tools it may use."""
    (tmp_path / "a.py").write_text("x = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI(), auto_checks=False)
    a.role_note, a.ws.in_worker = agent.WORKER_ROLE, worker
    seen, bodies = [], []
    monkeypatch.setattr(a, "ssh_task_note", lambda _task: hosts)
    monkeypatch.setattr(agent.llm, "open_stream", lambda _t: (SimpleNamespace(close=lambda: None), ""))
    monkeypatch.setattr(agent.llm, "wire", lambda body: bodies.append(body) or body)

    def stream(_conn, _path, body, _socks):
        n = len(seen)
        seen.append((body.get("think") is False, {t["function"]["name"] for t in body["tools"]}))
        if n == 0:
            yield {"message": {"thinking": "p" * thought}}
        if n == steer:
            a.steer.append({"id": "1", "text": "run the tests first"})
        if n < len(calls) and calls[n]:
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


@pytest.mark.parametrize("odd", [{"worker": False}, {"hosts": "\nThis task names the host box."}, {"thought": 10_000}, {"calls": [EDIT, READ]}])
def test_nothing_changes_otherwise(tmp_path, monkeypatch, odd):
    a, seen = worked(tmp_path, monkeypatch, **{"calls": [READ, EDIT], **odd})
    assert not any(off for off, _ in seen) and not a.trace.guards["edit_push"]


def test_an_answer_without_an_edit_gets_the_tools_back(tmp_path, monkeypatch):
    a, seen = worked(tmp_path, monkeypatch, [READ, None])
    assert [off for off, _ in seen] == [False, True, False] and "run_command" in seen[2][1]
    assert any(m["content"] == editpush.BACK for m in a.messages) and a.trace.guards["edit_push_answered"] == 1


def test_a_message_from_the_person_ends_it(tmp_path, monkeypatch):
    _, seen = worked(tmp_path, monkeypatch, [READ, READ, READ], steer=1)
    assert [off for off, _ in seen[:3]] == [False, True, False] and "run_command" in seen[2][1]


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
