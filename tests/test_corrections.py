"""What the person sends while a worker runs stays with the task: when the window fills up and after a summary."""
import pytest

from mentat import agent, ctxguard, rewind
from test_agent import FakeUI

FIX = "don't remove `legacy_login`, the mobile app still calls it"


class _UI(FakeUI):
    def __init__(self):
        super().__init__()
        self.said = []

    def info(self, text):
        self.said.append(text)


def _run(tmp_path, monkeypatch, sent, steps=12, condense=False, ctx=8192):
    """A worker that reads long output `steps` times and gets `sent` after its first step. (what the model saw last, worker)"""
    a = agent.Agent(tmp_path, "m", _UI(), context=ctx)
    a.role_note = "worker"
    a.messages[0]["content"] = "system"
    seen = []

    def chat():
        if a.condensing:
            return {"role": "assistant", "content": "- read files"}
        a.fit_context(None)
        seen[:] = [dict(m) for m in a.messages]
        n = chat.n = getattr(chat, "n", 0) + 1
        if n == 1:
            for it in sent:
                a.add_steer(it)
        if n > steps:
            return {"role": "assistant", "content": "done"}
        return {"role": "assistant", "content": "I look at the next file. " * 90, "tool_calls": [{"function": {"name": "run_command", "arguments": {"command": f"cat {n}"}}}]}

    monkeypatch.setattr(a, "chat", chat)
    monkeypatch.setattr(a, "tools", lambda: [])
    monkeypatch.setattr(a.ws, "run_command", lambda *_a, **_k: "exit code 0\n" + "a line of output\n" * 300)
    if condense:
        monkeypatch.setattr(ctxguard, "needs_compact", lambda msgs, *_a: len(msgs) > 6)
    a.run("Clean up the login module")
    return seen, a


@pytest.mark.parametrize("condense", [False, True])
def test_a_correction_stays_word_for_word_with_its_picture(tmp_path, monkeypatch, condense):
    seen, a = _run(tmp_path, monkeypatch, [{"id": 1, "text": FIX, "images": ["aGk="]}], condense=condense)
    kept = [m for m in seen if FIX in str(m["content"])]
    assert len(kept) == 1 and kept[0]["images"] == ["aGk="] and kept[0]["content"].endswith(FIX)
    task = next(i for i, m in enumerate(seen) if str(m["content"]).startswith("Clean up the login module"))
    assert seen.index(kept[0]) > task and not any("no room to keep" in t for t in a.ui.said)
    if condense:  # the task is asked last, not the old message again
        assert any("Continue the task" in str(m["content"]) for m in seen[seen.index(kept[0]) + 1:] if m["role"] == "user")
        assert FIX not in str(a._visible_messages()[-1]["content"])


@pytest.mark.parametrize("condense", [False, True])
def test_with_too_many_the_oldest_go_first_and_mentat_says_so(tmp_path, monkeypatch, condense):
    sent = [{"id": n, "text": f"rule {n}: " + "keep this name as it is " * 60} for n in range(1, 13)]
    seen, a = _run(tmp_path, monkeypatch, sent, condense=condense)
    whole = [n for n in range(1, 13) if any(sent[n - 1]["text"] in str(m["content"]) for m in seen)]
    assert whole and whole == list(range(whole[0], 13)) and whole[0] > 1
    gone = [t for t in a.ui.said if "no room to keep" in t]
    assert len(gone) == whole[0] - 1 and "rule 1:" in gone[0]


def test_a_run_without_corrections_is_fitted_as_before(tmp_path):
    def chat():
        return [{"role": "system", "content": "s"}, {"role": "user", "content": "the task"},
                *({"role": r, "content": "x" * 3000} for _ in range(9) for r in ("assistant", "tool"))]
    a = agent.Agent(tmp_path, "m", _UI(), context=8192)
    a.messages, a._task_idx, plain = chat(), 1, chat()
    a.fit_context(None)
    ctxguard.fit(plain, 8192, None, protect={1})
    assert a.messages == plain


def test_one_huge_message_leaves_room_to_work(tmp_path, monkeypatch):
    huge = "the log says: " + "word " * 3400 + "so keep the old name"
    seen, a = _run(tmp_path, monkeypatch, [{"id": 1, "text": huge}], steps=14, ctx=16384)
    kept = [m for m in seen if "the log says" in str(m["content"])]
    assert len(kept) == 1 and kept[0]["content"].endswith("so keep the old name")
    assert ctxguard.estimate(kept) < ctxguard.budget(16384) // 3
    assert len([t for t in a.ui.said if "too long to keep whole" in t]) == 1 and '"the log says' in " ".join(a.ui.said)


# ---------- #1261: turns keep their place when messages are removed
def _turns(tmp_path):
    a = agent.Agent(tmp_path, "m", _UI(), context=8192)
    a.messages[0]["content"] = "system"
    for n in (1, 2):
        a.checkpoints.append((len(a.messages), len(a.ws.undo)))
        a._task_idx = len(a.messages)
        a.messages.append({"role": "user", "content": f"make {n}", "mid": f"m{n}"})
        a.ws.write_file(f"{n}.txt", "x\n")
        a.messages += [{"role": "assistant", "content": f"{n} " + "word " * 100} for _ in range(60)]
        a.fit_context(None)
    return a


def test_edit_and_rollback_after_messages_were_removed_take_back_only_the_last_request(tmp_path):
    a = _turns(tmp_path)
    at = rewind.find(a.messages, "m2", None)
    assert a.checkpoints == [(0, 0), (at, 1)]
    note = next(m for m in a.messages if "earlier messages were removed" in str(m["content"]))
    assert note["content"] not in [m["content"] for m in a._visible_messages()]
    assert rewind.find(a.messages, None, 0) == at   # the first bubble that is left
    rewind.rewind(a, None, at)
    assert (tmp_path / "1.txt").exists() and not (tmp_path / "2.txt").exists()


def test_rollback_after_messages_were_removed(tmp_path):
    a = _turns(tmp_path)
    rewind.drop_failed(a)
    assert "2.txt" in a.rollback_turn()
    assert (tmp_path / "1.txt").exists() and not (tmp_path / "2.txt").exists()
    assert not any("make 2" in str(m["content"]) for m in a.messages)


def test_turns_keep_their_place_when_the_rest_does_not_fit_either(tmp_path):
    a = _turns(tmp_path)
    a.messages.append({"role": "assistant", "content": "word " * 9000})
    with pytest.raises(ctxguard.ContextOverflow):
        a.fit_context(None)
    a.messages[-1]["content"] = "ok"
    at = rewind.find(a.messages, "m2", None)
    assert a.checkpoints == [(0, 0), (at, 1)] and a._task_idx == at


# ---------- #1263: the server's own count
@pytest.mark.parametrize("table, per_char", [("12.5,803,77.1,4\n" * 500, 0.62), ("工具坏了请看这里\n" * 700, 1.3)])
def test_a_refused_request_is_fitted_by_the_servers_count(tmp_path, monkeypatch, table, per_char):
    a = agent.Agent(tmp_path, "m", _UI(), context=16384)
    a.messages[0]["content"] = "system " * 1500
    a.messages += [{"role": "user", "content": "why is it low?"}]
    a._task_idx = 1
    for _ in range(6):
        a.messages += [{"role": "assistant", "content": "I look."}, {"role": "tool", "content": table}]
    a.ctx_cal.cpt = before = 3.8
    tries = []

    def once():
        a.fit_context(None)
        dense = sum(len(ctxguard._DENSE.findall(str(m["content"]))) for m in a.messages)
        tokens = int(ctxguard.prompt_chars(a.messages) / 4 + dense * per_char)
        tries.append(tokens)
        if tokens > 16384:
            raise agent._ContextExceeded(f"request ({tokens} tokens) exceeds the available context size")
        a.ctx_cal.observe(ctxguard.prompt_chars(a.messages), tokens)
        return {"role": "assistant", "content": "ok"}

    monkeypatch.setattr(a, "_chat_once", once)
    monkeypatch.setattr(a, "tools", lambda: [])
    assert a.chat()["content"] == "ok"
    assert len(tries) == 2 and tries[1] > 6000   # the second try fits, and wasn't emptied
    assert a.ctx_cal.dense == 0 and a.ctx_cal.cpt > before * 0.7


def test_a_table_in_the_task_does_not_make_it_too_long(tmp_path):
    a = agent.Agent(tmp_path, "m", _UI(), context=16384)
    a.messages = [{"role": "system", "content": "s" * 6000}, {"role": "user", "content": "12.5,803,77.1\n" * 300}]
    a.messages += [{"role": "tool", "content": "{}[];:=>" * 1000} for _ in range(5)] + [{"role": "assistant", "content": "ok"}]
    a._task_idx = 1
    a.ctx_cal.refused(a.messages, None, 30000)
    a.fit_context(None)
    assert a.messages[1]["content"].startswith("12.5,803")
