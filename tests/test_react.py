"""The conductor's react tool: an emoji on the person's message instead of a reply (short acks, mid-run notes)."""
import io
import json
import threading
from pathlib import Path

import pytest

from mentat import agent
from mentat.orchestrator import (ORCHESTRATOR_SYSTEM, ORCHESTRATOR_TOOLS, REACTIONS, Orchestrator, reaction_emoji,
                                 take_reaction)
from mentat.trace import classify_error
from test_worker_chips import EmitUI


def _react(emoji, content=""):
    return {"message": {"role": "assistant", "content": content,
                        "tool_calls": [{"function": {"name": "react", "arguments": {"emoji": emoji}}}]}}


def test_react_is_a_conductor_tool_with_a_short_rule():
    assert "react" in {t["function"]["name"] for t in ORCHESTRATOR_TOOLS}
    assert "react(emoji)" in ORCHESTRATOR_SYSTEM and "Never react instead of answering" in ORCHESTRATOR_SYSTEM


def test_only_four_reactions_each_with_a_short_meaning():
    assert list(REACTIONS) == ["👀", "👍", "✅", "✋"]
    assert all(len(m.split()) <= 6 for m in REACTIONS.values())
    react = next(t for t in ORCHESTRATOR_TOOLS if t["function"]["name"] == "react")["function"]
    assert react["parameters"]["properties"]["emoji"]["enum"] == list(REACTIONS)
    assert "❤" not in react["description"] + ORCHESTRATOR_SYSTEM


def test_reaction_emoji_takes_names_and_rejects_the_rest():
    assert reaction_emoji("👀") == "👀"
    assert reaction_emoji(":thumbsup:") == "👍"
    assert reaction_emoji("done") == "✅"
    assert reaction_emoji("✋\ufe0f") == "✋" and reaction_emoji("raised_hand") == "✋"
    for junk in ("❤️", "heart", "🎉", "sure ✅", "a long sentence", "", None):
        assert reaction_emoji(junk) is None
    emoji, rest, rejected = take_reaction([{"function": {"name": "react", "arguments": {"emoji": "eyes"}}},
                                           {"function": {"name": "steer_worker", "arguments": {"instruction": "x"}}}])
    assert emoji == "👀" and rejected is None and [c["function"]["name"] for c in rest] == ["steer_worker"]
    assert take_reaction([{"function": {"name": "react", "arguments": {"emoji": "❤️"}}}]) == (None, [], "❤️")


def test_a_rejected_reaction_is_sent_back_once(tmp_path: Path):
    seen = []

    def chat(m, msgs, t):
        seen.append(msgs)
        return _react("❤️") if len(seen) == 1 else _react("👍")

    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=chat)
    assert orch.submit("thanks") == ("", False) and orch.reaction == "👍"
    assert len(seen) == 2 and seen[1][-1]["role"] == "tool" and "👀 👍 ✅ ✋" in seen[1][-1]["content"]
    assert orch.messages[-1] == {"role": "user", "content": "thanks"}  # the retry stays out of memory


def test_a_reaction_rejected_twice_still_acknowledges(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: _react("🎉"))
    assert orch.submit("thanks") == ("", False) and orch.reaction == "👍"


def test_a_rejected_reaction_with_words_keeps_the_words(tmp_path: Path):
    calls = []
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False,
                        chat_fn=lambda m, msgs, t: (calls.append(1), _react("❤️", "You're welcome."))[1])
    assert orch.submit("thanks") == ("You're welcome.", False) and orch.reaction is None and len(calls) == 1


def test_stop_gets_a_raised_hand(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: {"message": {
        "content": "", "tool_calls": [{"function": {"name": "stop_worker", "arguments": {}}}]}})
    orch.stop_worker = lambda why="": "Stopped."  # type: ignore[method-assign]

    class W:
        def add_steer(self, item):
            pass

    orch.busy, orch.active_worker = True, W()
    orch.submit("stop")
    assert orch.reaction == "✋"


def test_ack_gets_a_reaction_and_no_reply(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: _react("👍", "Got it!"))
    reply, running = orch.submit("ok thanks")
    assert (reply, running) == ("", False) and orch.reaction == "👍"
    assert orch.messages[-1] == {"role": "user", "content": "ok thanks"}  # nothing for gemma to copy as text


def test_react_never_replaces_work_the_person_asked_for(tmp_path: Path):
    ran = threading.Event()

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], enable_mcp=False)
        w.run = lambda brief, images=None: (ran.set(), "done")[1]  # type: ignore[method-assign]
        return w

    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, worker_factory=factory,
                        chat_fn=lambda m, msgs, t: _react("👍"))
    done = threading.Event()
    reply, running = orch.submit("fix the rail colour", on_done=lambda *a: done.set())
    assert reply is None and running and done.wait(3) and ran.is_set()


def test_mid_run_steer_gets_a_thumbs_up_instead_of_a_reply(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False, chat_fn=lambda m, msgs, t: {"message": {
        "content": "", "tool_calls": [{"function": {"name": "steer_worker", "arguments": {"instruction": "use amber"}}}]}})
    got = []

    class W:
        def add_steer(self, item):
            got.append(item)

    orch.busy, orch.active_worker = True, W()
    reply, running = orch.submit("make it amber instead")
    assert (reply, running) == ("", True) and orch.reaction == "👍" and got[0]["text"] == "use amber"


def test_json_repl_emits_and_saves_the_reaction(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    events = []
    ui = agent.JsonUI()
    ui.emit = events.append  # type: ignore[method-assign]
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, chat_fn=lambda m, msgs, t: _react("✅"))
    agent.json_repl(a, io.StringIO(json.dumps({"type": "task", "text": "thanks!"}) + "\n"), orchestrator=orch)
    assert {"type": "reaction", "emoji": "✅"} in events
    done = [e for e in events if e["type"] == "done"]
    assert done and done[-1]["text"] == "" and done[-1].get("reacted")
    user = [m for m in a.messages if m.get("role") == "user"][-1]
    assert user["reaction"] == "✅"
    assert any(m.get("reaction") == "✅" for m in a._visible_messages())
    assert not [m for m in a.messages[1:] if m.get("role") == "assistant"]


def test_a_reaction_written_as_text_becomes_a_reaction(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=EmitUI(), enable_mcp=False,
                        chat_fn=lambda m, msgs, t: {"message": {"content": "(reacted 👀)"}})
    assert orch.submit("thanks") == ("", False) and orch.reaction == "👀"


PR210 = ("Two problems seen when mentat updated its own PR 207: it ran `gh pr merge 207 --auto --squash` before its "
         "tests passed on the final edit, and its summary said `The changes have been pushed`.")  # no leading verb


def _idle(tmp_path, *replies):
    """An orchestrator whose front model gives these replies in turn, and the briefs its worker got."""
    seen, briefs, left = [], [], list(replies)

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], enable_mcp=False)
        w.run = lambda brief, images=None: (briefs.append(brief), "done")[1]  # type: ignore[method-assign]
        return w

    def chat(m, msgs, t):
        seen.append(list(msgs))
        r = left.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    ui = EmitUI()
    return Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, worker_factory=factory, chat_fn=chat), seen, briefs


def _submit(orch, text):
    done = threading.Event()
    reply, running = orch.submit(text, on_done=lambda *a: done.set())
    assert not running or done.wait(3)
    return reply, running


DISPATCH = {"message": {"content": "", "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {}}}]}}


def test_a_lone_emoji_on_a_task_is_asked_about_once(tmp_path: Path):
    orch, seen, briefs = _idle(tmp_path, _react("👍"), DISPATCH)
    assert _submit(orch, PR210) == (None, True) and len(briefs) == 1 and orch.reaction == "👍"
    assert len(seen) == 2 and seen[1][-1]["role"] == "tool" and "nothing will happen" in seen[1][-1]["content"]
    assert not [m for m in orch.messages if "nothing will happen" in str(m.get("content"))]  # stays out of memory


def test_eyes_twice_on_a_long_message_start_a_worker(tmp_path: Path):
    orch, seen, briefs = _idle(tmp_path, _react("👀"), _react("👀"))
    assert _submit(orch, PR210) == (None, True) and len(seen) == 2 and PR210 in briefs[0]
    orch, seen, briefs = _idle(tmp_path, _react("👀"), _react("👀"))
    assert orch.run(PR210) and PR210 in briefs[0]  # the blocking entry point too


def test_a_question_that_got_an_emoji_gets_its_answer(tmp_path: Path):
    orch, seen, briefs = _idle(tmp_path, _react("👀"), {"message": {"content": "It is in rail.css."}})
    assert _submit(orch, "where is the rail colour set?") == ("It is in rail.css.", False)
    assert not briefs and orch.reaction is None


def test_a_long_thank_you_stays_a_reaction(tmp_path: Path):
    orch, seen, briefs = _idle(tmp_path, _react("👍"), _react("👍"))
    assert _submit(orch, "thanks, that is lovely work, " * 4) == ("", False) and not briefs and orch.reaction == "👍"


@pytest.mark.parametrize("second", [{"message": {"content": ""}}, RuntimeError("model not found")])
def test_a_useless_second_answer_keeps_the_first(tmp_path: Path, second):
    orch, _, briefs = _idle(tmp_path, _react("👀"), second)
    assert _submit(orch, "thanks") == ("", False) and orch.reaction == "👀" and not briefs
    orch, _, briefs = _idle(tmp_path, _react("👀"), second)
    assert _submit(orch, PR210) == (None, True) and len(briefs) == 1


def test_an_emoji_mid_run_is_not_asked_about(tmp_path: Path):
    orch, seen, briefs = _idle(tmp_path, _react("👀"))
    orch.busy = True
    assert orch.submit(PR210) == ("", True) and len(seen) == 1


@pytest.mark.parametrize("err", ["XML syntax error on line 7: element <function> closed by </parameter>", "EOF",
                                 "Ollama returned HTTP 500: b'{\"error\":\"EOF\"}'",
                                 "llama-server returned HTTP 500: Failed to parse input at pos 212: <tool_call>"])
def test_a_front_tool_call_the_engine_cannot_read_is_asked_again(tmp_path: Path, err):
    orch, seen, briefs = _idle(tmp_path, RuntimeError(err), DISPATCH)
    assert _submit(orch, "fix the rail colour") == (None, True) and len(briefs) == 1
    assert "could not be read" in seen[1][-1]["content"]
    assert not [m for m in orch.messages if "could not be read" in str(m.get("content"))]


def test_a_worker_asks_again_after_an_unreadable_call(tmp_path: Path):
    left = [RuntimeError("EOF"), RuntimeError("XML syntax error on line 1: unexpected EOF")]

    def chat():
        if left:
            raise left.pop(0)
        return {"role": "assistant", "content": "All done."}

    a = agent.Agent(tmp_path, "m", EmitUI(), enable_mcp=False)
    a.chat = chat  # type: ignore[method-assign]
    a._wait_for_ollama = lambda e: pytest.fail("taken for an outage")  # type: ignore[method-assign]
    assert a.run("do it") == "All done." and not left
    assert classify_error(RuntimeError("EOF")) == "bad_tool_call"


def test_a_task_that_quotes_call_tags_goes_to_a_worker_as_written(tmp_path: Path):
    task = "Read calls written as text, such as `<function=search>\\n<parameter=query>\\nx\\n</parameter></function>`. " * 2
    broken = RuntimeError("XML syntax error on line 15: element <function> closed by </parameter>")
    orch, seen, briefs = _idle(tmp_path, *[broken] * 3)
    assert _submit(orch, task) == (None, True) and len(seen) == 3 and task.strip() in briefs[0]
    assert orch.reaction is None
    orch, _, briefs = _idle(tmp_path, *[broken] * 3)
    assert orch.run(task) and task.strip() in briefs[0]
    orch, _, briefs = _idle(tmp_path, _react("👍"), *[broken] * 3)
    assert _submit(orch, task) == (None, True) and len(briefs) == 1 and orch.reaction == "👍"
    orch, _, briefs = _idle(tmp_path, *[broken] * 3)
    with pytest.raises(RuntimeError, match="XML"):
        orch.submit("thanks, that is lovely work, " * 4)
    assert not briefs
    orch, _, briefs = _idle(tmp_path, *[broken] * 3)
    orch.busy = True
    assert orch.submit(task)[1] and not briefs  # a worker is running: no second one
    orch, _, briefs = _idle(tmp_path, *[RuntimeError("model not found")])
    with pytest.raises(RuntimeError, match="not found"):
        orch.submit(task)
    assert not briefs


def test_the_trace_counts_the_front_models_broken_calls(tmp_path: Path, monkeypatch):
    saved = []
    monkeypatch.setattr("mentat.trace.save", lambda rec, *a: saved.append(rec))
    orch, _, _ = _idle(tmp_path, *[RuntimeError("EOF")] * 3)
    _submit(orch, "read `<function=search>` calls")
    rec = next(r for r in saved if r["role"] == "conductor")
    assert rec["error_class"] == "bad_tool_call" and rec["guards"] == {"bad_call": 2}


def test_a_front_tool_call_that_stays_broken_or_another_error_ends(tmp_path: Path):
    orch, seen, _ = _idle(tmp_path, *[RuntimeError("EOF")] * 4)
    with pytest.raises(RuntimeError, match="EOF"):
        orch.submit("fix the rail colour")
    assert len(seen) == 3 and not [m for m in orch.messages if m["role"] == "user"]
    orch, seen, _ = _idle(tmp_path, RuntimeError("model not found"))
    with pytest.raises(RuntimeError, match="not found"):
        orch.submit("fix the rail colour")
    assert len(seen) == 1
