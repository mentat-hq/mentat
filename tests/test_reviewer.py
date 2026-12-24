"""Cross-family reviewer (#76)."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, llm, reviewer
from test_agent import FakeUI


def test_pick_prefers_other_family():
    inst = ["gemma4:12b", "qwen3.5:9b", "qwen3.5:4b", "qwen3:4b", "nomic-embed-text:latest"]
    assert reviewer.pick("gemma4:12b", inst) == "qwen3:4b"  # fits beside gemma, second choice
    assert reviewer.pick("gemma4:12b", [*inst, "nemotron-3-nano:4b"]) == "nemotron-3-nano:4b"  # the person's pick
    # ... and the swap they asked for goes through the same setting (--reviewer / mentat.reviewer), by name
    assert reviewer.pick("gemma4:12b", [*inst, "nemotron-3-nano:4b"], "qwen3.5:4b") == "qwen3.5:4b"
    assert reviewer.pick("gemma4:12b", ["gemma4:12b", "qwen3.5:9b"]) == "qwen3.5:9b"  # not preferred, still other family
    assert reviewer.pick("qwen3.8:27b-q3", inst) is None  # auto leaves Qwen out
    assert reviewer.pick("qwen3.8:27b-q3", inst, "gemma4:12b") == "gemma4:12b"  # by name it still runs
    assert reviewer.pick("gemma4:12b", ["gemma4:12b", "gemma3:4b"]) is None
    assert reviewer.pick("gemma4:12b", inst, "off") is None
    assert reviewer.pick("gemma4:12b", inst, "qwen3:14b") == "qwen3:14b"
    assert reviewer.family("gpt-oss:20b") == "gpt" and reviewer.family("qwen3.5:9b") == "qwen"


def test_parse_answers():
    assert reviewer.parse("PASS") == (True, [])
    assert reviewer.parse("<think>hmm</think>\nPASS") == (True, [])
    ok, probs = reviewer.parse("PROBLEMS:\n- a.py: x is never used in the new branch\n- b.js: missing escape")
    assert not ok and probs == ["a.py: x is never used in the new branch", "b.js: missing escape"]


def _agent(tmp_path: Path) -> agent.Agent:
    ui = FakeUI()
    ui.auto_edit = True
    a = agent.Agent(tmp_path, "gemma4:12b", ui, enable_mcp=False)
    a.ws.ensure_branch = lambda: (True, "")
    a.auto_checks = False
    return a


def _edit(old: str, new: str) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file", "arguments": {
        "path": "a.py", "old": old, "new": new}}}]}


def test_review_problems_get_exactly_one_repair_round(tmp_path: Path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    asked = []

    def fake_ask(model, request, plan_text, diff, timeout=300, code="", full=False, num_ctx=None):
        asked.append((model, diff))
        return "PROBLEMS:\n- a.py: should be 3"

    monkeypatch.setattr(reviewer, "ask", fake_ask)
    a = _agent(tmp_path)
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."},
                    _edit("x = 2", "x = 3"), {"role": "assistant", "content": "Fixed per review."}])
    a.chat = lambda: next(replies)
    out = a.run("set x")
    assert out == "Fixed per review."
    assert len(asked) == 1 and asked[0][0] == "qwen3.5:9b" and "+x = 2" in asked[0][1]
    assert any("should be 3" in str(m.get("content")) for m in a.messages if m.get("role") == "user")
    assert (tmp_path / "a.py").read_text() == "x = 3\n"


def test_review_pass_and_skip(tmp_path: Path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: "PASS")
    a = _agent(tmp_path)
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("set x") == "Done."
    assert {"kind": "command", "review": True, "what": "review: qwen3.5:9b", "status": "ok", "detail": "PASS"} in a.actions
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b"])
    b = _agent(tmp_path)
    replies = iter([_edit("x = 2", "x = 4"), {"role": "assistant", "content": "Done."}])
    b.chat = lambda: next(replies)
    assert b.run("set x") == "Done."
    assert any(x["what"] == "review" and x["status"] == "declined" for x in b.actions)


def test_reviewer_asks_with_a_small_context_and_json(monkeypatch):
    """#123: a small window, so the reviewer fits beside the worker (no swap), answering JSON."""
    sent = []
    reply = {"message": {"content": '{"verdict": "pass", "problems": []}'}}
    monkeypatch.setattr(llm, "chat", lambda payload, *a: sent.append(payload) or reply)
    out = reviewer.ask("qwen3:4b", "r", "", "d", code="--- a.py: f\n    1 x")
    (body,) = sent
    assert body["format"] == "json"
    assert body["options"]["num_ctx"] == reviewer.REVIEW_CTX == 16384
    assert "CODE AROUND THE CHANGES" in body["messages"][0]["content"]
    assert reviewer.parse(out) == (True, [])


def test_never_reviews_its_own_family():
    """Self-review shares the worker's blind spots: gemma never reviews gemma, even when named."""
    inst = ["gemma4:12b", "gemma4:e4b"]
    assert reviewer.pick("gemma4:12b", inst, "gemma4:12b") is None
    assert reviewer.pick("gemma4:12b", inst, "gemma4:e4b") is None
    assert reviewer.pick("gemma4:12b", inst) is None


def test_parse_json_verdict():
    assert reviewer.parse('{"verdict": "pass", "problems": []}') == (True, [])
    ok, probs = reviewer.parse('```json\n{"verdict": "problems", "problems": [{"file": "a.py", "check": "names", '
                               '"problem": "foo is not defined"}]}\n```')
    assert not ok and probs == ["a.py: [names] foo is not defined"]
    assert reviewer.parse('{"verdict": "problems", "problems": []}') == (True, [])


def test_touched_code_is_the_whole_changed_function(tmp_path: Path):
    f = tmp_path / "m.py"
    old = "def a():\n    return 1\n\n\ndef b():\n    x = 1\n    return x\n"
    f.write_text(old.replace("return x", "return x + 2"))
    code = reviewer.touched_code(tmp_path, [(f, old)])
    assert "m.py: b (lines 5-7" in code and "return x + 2" in code and "def a" not in code


def test_a_same_family_reviewer_runs_only_when_the_bench_asks(monkeypatch):
    monkeypatch.delenv("MENTAT_REVIEWER_SAME_FAMILY", raising=False)
    assert reviewer.pick("gemma4:12b", [], "gemma4:12b") is None
    monkeypatch.setenv("MENTAT_REVIEWER_SAME_FAMILY", "1")
    assert reviewer.pick("gemma4:12b", [], "gemma4:12b") == "gemma4:12b"
    assert reviewer.pick("gemma4:12b", [], "off") is None


def test_review_ctx_and_seed_follow_the_bench_env(monkeypatch):
    monkeypatch.delenv("MENTAT_REVIEW_CTX", raising=False)
    monkeypatch.delenv("MENTAT_SEED", raising=False)
    assert reviewer.review_ctx() == reviewer.REVIEW_CTX and "seed" not in llm.chat_options()
    monkeypatch.setenv("MENTAT_REVIEW_CTX", "32768")
    monkeypatch.setenv("MENTAT_SEED", "7")
    assert reviewer.review_ctx() == 32768 and llm.chat_options()["seed"] == 7


def test_verdict_never_turns_an_unreadable_reply_into_a_pass():
    """#296 fail-open: empty, cut-off or unreadable replies are "unparsed", not PASS."""
    assert reviewer.verdict("") == ("unparsed", [])
    assert reviewer.verdict("   <think>long</think>  ") == ("unparsed", [])
    assert reviewer.verdict('{"verdict": "pass", "problems": []}', done_reason="length") == ("unparsed", [])
    assert reviewer.verdict('{"verdict": "probl') == ("unparsed", [])
    assert reviewer.verdict("I looked at it and it seems fine overall") == ("unparsed", [])
    assert reviewer.verdict('{"verdict": "problems", "problems": []}') == ("unparsed", [])
    assert reviewer.verdict('{"other": 1}') == ("unparsed", [])
    assert reviewer.verdict('{"verdict": "pass", "problems": []}') == ("pass", [])
    assert reviewer.verdict("PASS") == ("pass", [])
    assert reviewer.verdict('{"verdict": "problems", "problems": [{"file": "a.py", "problem": "x"}]}') == (
        "flag", ["a.py: x"])
    assert reviewer.verdict("PROBLEMS:\n- a.py: x is unused") == ("flag", ["a.py: x is unused"])
    # Fable's edge cases: a string list, "none" items, near-miss verdict words, bare bullets
    assert reviewer.verdict('{"verdict": "problems", "problems": "a.py is wrong"}') == ("flag", ["a.py is wrong"])
    assert reviewer.verdict('{"verdict": "pass", "problems": ["none"]}') == ("pass", [])
    assert reviewer.verdict('{"verdict": "passable? no", "problems": []}') == ("unparsed", [])
    assert reviewer.verdict('{"verdict": "pass", "problems": ["a.py: x"]}') == ("unparsed", [])
    assert reviewer.verdict("- looks good") == ("unparsed", [])


def test_ask_caps_the_reply_and_the_plan(monkeypatch):
    sent = []
    reply = {"message": {"content": "{}"}, "done_reason": "stop", "eval_count": 3, "load_duration": 2_000_000_000}
    monkeypatch.setattr(llm, "chat", lambda payload, *a: sent.append(payload) or reply)
    got = reviewer.ask("m", "r", "p" * 9000, "d", full=True)
    (body,) = sent
    assert body["options"]["num_predict"] == reviewer.NUM_PREDICT == 800
    assert "...(plan cut)" in body["messages"][0]["content"] and "p" * (reviewer.MAX_PLAN + 1) not in body["messages"][0]["content"]
    assert got["eval_count"] == 3 and got["load_duration"] == 2_000_000_000 and got["done_reason"] == "stop"


def _traced(tmp_path: Path, monkeypatch, ask):
    from mentat import trace
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", ask)
    a = _agent(tmp_path)
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("set x") == "Done."      # no fix-up round: there is nothing to fix from
    assert isinstance(a.trace, trace.Trace)
    return a, a.trace.record["reviews"]


def test_an_empty_review_is_recorded_as_unparsed(tmp_path: Path, monkeypatch):
    a, reviews = _traced(tmp_path, monkeypatch, lambda *x, **k: {"text": "", "eval_count": 0, "load_duration": 5_000_000})
    rv = next(x for x in a.actions if x["what"] == "review: qwen3.5:9b")
    assert rv["status"] == "failed" and rv["detail"] == "UNPARSED: no usable answer"
    assert reviews == [{"model": "qwen3.5:9b", "outcome": "unparsed", "problems": 0, "raw": "", "error": "",
                        "done_reason": "", "prompt_tokens": 0, "eval_tokens": 0, "load_ms": 5, "total_ms": 0}]


def test_a_failed_review_call_is_recorded_as_an_error(tmp_path: Path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("context overflow")
    a, reviews = _traced(tmp_path, monkeypatch, boom)
    rv = next(x for x in a.actions if x["what"] == "review: qwen3.5:9b")
    assert rv["status"] == "failed" and "context overflow" in rv["detail"]
    assert reviews[0]["outcome"] == "error" and "context overflow" in reviews[0]["error"]


def test_a_review_fixup_that_breaks_checks_is_undone(tmp_path: Path, monkeypatch):
    """#296: snapshot before the reviewer-driven fix-up, checks after it, undo if they fail."""
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: "PROBLEMS:\n- a.py: should be 3")
    a = _agent(tmp_path)
    a.auto_checks = True
    a._changed_files = lambda: ["a.py"]
    runs = []

    def checks(changed):
        bad = (tmp_path / "a.py").read_text() == "x = 3\n"
        runs.append(bad)
        return [("pytest", "1 failed")] if bad else []

    a._run_checks = checks
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."},
                    _edit("x = 2", "x = 3"), {"role": "assistant", "content": "Fixed per review."}])
    a.chat = lambda: next(replies)
    out = a.run("set x")
    assert (tmp_path / "a.py").read_text() == "x = 2\n"
    assert out.startswith("Undid the review fix-up (a.py): checks failed after it (pytest).") and "pass again" in out
    assert "Reviewer points not applied" in out and "- a.py: should be 3" in out
    assert runs == [False, True, False]
    assert a.trace.record["guards"].get("review_fixup_undone") == 1


def test_a_fixup_left_unchecked_by_a_stop_is_checked_and_undone(tmp_path: Path, monkeypatch):
    """#296: the fix-up round ended by the step limit (no checked "done"): settle_fixup checks it at the end."""
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: "PROBLEMS:\n- a.py: should be 3")
    monkeypatch.setattr(agent.hardware, "max_turns", lambda n: 3)
    a = _agent(tmp_path)
    a.auto_checks = True
    a._changed_files = lambda: ["a.py"]
    a._run_checks = lambda changed: [("pytest", "1 failed")] if (tmp_path / "a.py").read_text() == "x = 3\n" else []
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."}, _edit("x = 2", "x = 3")])
    a.chat = lambda: next(replies)
    out = a.run("set x")
    assert (tmp_path / "a.py").read_text() == "x = 2\n" and out.startswith("Undid the review fix-up")
    assert "Stopped after 3 steps" in out


def test_a_timed_out_check_alone_does_not_undo_the_fixup(tmp_path: Path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: "PROBLEMS:\n- a.py: should be 3")
    a = _agent(tmp_path)
    a.auto_checks = True
    a._changed_files = lambda: ["a.py"]
    slow = iter([True])
    a._run_checks = lambda changed: ([("pytest", "TIMED OUT after 300 s")] if (tmp_path / "a.py").read_text() == "x = 3\n"
                                     and next(slow, False) else [])
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."},
                    _edit("x = 2", "x = 3"), {"role": "assistant", "content": "Fixed."},
                    {"role": "assistant", "content": "Fixed, checks pass now."}])
    a.chat = lambda: next(replies)
    a.run("set x")
    assert (tmp_path / "a.py").read_text() == "x = 3\n"   # the normal repair loop got it, nothing undone


def test_reviewer_shares_a_peers_num_ctx_so_ollama_does_not_reload(monkeypatch):
    # #366: Ollama reloads a loaded model asked for another num_ctx; nemotron as conductor (32k) and reviewer
    # (16k) would reload at every switch. Same model as the conductor or worker = its num_ctx.
    monkeypatch.delenv("MENTAT_REVIEW_CTX", raising=False)
    peers = {"nemotron-3-nano:4b": 32768, "gemma4:12b": 24576}
    assert reviewer.review_ctx("nemotron-3-nano:4b", peers) == 32768
    assert reviewer.review_ctx("gemma4:12b", peers) == 24576
    assert reviewer.review_ctx("qwen3:4b", peers) == reviewer.REVIEW_CTX
    assert reviewer.review_ctx("nemotron-3-nano:4b") == reviewer.REVIEW_CTX
    monkeypatch.setenv("MENTAT_REVIEW_CTX", "8192")
    assert reviewer.review_ctx("nemotron-3-nano:4b", peers) == 8192


def test_reviewer_overflow_ends_as_error_not_pass(monkeypatch):
    # #485: a reply whose prompt_eval_count shows context overflow must raise ContextOverflow (review ends as error).
    import pytest
    from mentat import ctxguard

    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": '{"verdict": "pass", "problems": []}'},
        "prompt_eval_count": 16380, "eval_count": 10, "done_reason": "stop",
    })
    with pytest.raises(ctxguard.ContextOverflow, match="CONTEXT OVERFLOW"):
        reviewer.ask("qwen3:4b", "fix it", "", "+x=1", num_ctx=16384, full=True)
    rv = reviewer.run_review("qwen3:4b", "fix it", "", "+x=1", "", lambda th: th.join(),
                             num_ctx=16384)
    assert rv.outcome == "error" and "ContextOverflow" in rv.error

    # Normal reply with counts well inside num_ctx still passes.
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {
        "message": {"content": '{"verdict": "pass", "problems": []}'},
        "prompt_eval_count": 400, "eval_count": 12, "done_reason": "stop",
    })
    got = reviewer.ask("qwen3:4b", "fix it", "", "+x=1", num_ctx=16384, full=True)
    assert reviewer.verdict(got["text"], got["done_reason"]) == ("pass", [])


def test_agent_review_passes_peer_ctx_to_avoid_ollama_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "local_models", lambda: ["gemma4:12b", "nemotron-3-nano:4b"])
    seen: list[int | None] = []

    def fake_run_review(model, task, plan_text, diff, code, wait, num_ctx=None):
        seen.append(num_ctx)
        rv = reviewer.Review(model)
        rv.finish({"text": '{"verdict": "pass", "problems": []}', "done_reason": "stop"}, None)
        return rv

    monkeypatch.setattr(reviewer, "run_review", fake_run_review)
    a = _agent(tmp_path)
    a.reviewer = "nemotron-3-nano:4b"
    a.peer_ctx = {"nemotron-3-nano:4b": 32768}
    a.ws.undo = [(tmp_path / "a.py", "x = 1\n")]
    (tmp_path / "a.py").write_text("x = 2\n")
    assert a._review("set x to 2") is None
    assert seen == [32768]


def test_a_review_that_was_not_done_is_not_shown_as_a_failed_step():
    """What the panel marks: sent-back points are a finished review, no usable answer or an error is one not done."""
    replies = {"ok": ['{"verdict": "pass", "problems": []}', '{"verdict": "problems", "problems": ["a.py: x"]}'], "declined": ["", "Looks fine"]}
    for mark, texts in replies.items():
        assert [reviewer.Review("m").finish(t).shown() for t in texts] == [mark] * 2
    assert reviewer.Review("m").finish(err=OSError("down")).shown() == "declined"


def test_no_review_is_due_after_qwen_unless_a_reviewer_is_named(tmp_path):
    a = _agent(tmp_path)
    a.actions.append({"kind": "edit", "status": "ok", "what": "a.py"})
    (tmp_path / "a.py").write_text("x = 2\n")
    for model, setting, due in (("gemma4:12b", "auto", True), ("qwen3.8:27b-q3", "auto", False), ("qwen3.8:27b-q3", "gemma4:12b", True)):
        a.model, a.reviewer = model, setting
        assert a._review_due() is due, (model, setting)
