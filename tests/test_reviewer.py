"""Cross-family reviewer (#76)."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, ollama, reviewer
from test_agent import FakeUI


def test_pick_prefers_other_family():
    inst = ["gemma4:12b", "qwen3.5:9b", "qwen3.5:4b", "nomic-embed-text:latest"]
    assert reviewer.pick("gemma4:12b", inst) == "qwen3.5:9b"
    assert reviewer.pick("qwen3.5:9b", inst) == "gemma4:12b"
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
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    asked = []

    def fake_ask(api, model, request, plan_text, diff, timeout=300, num_ctx=None):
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
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: "PASS")
    a = _agent(tmp_path)
    replies = iter([_edit("x = 1", "x = 2"), {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)
    assert a.run("set x") == "Done."
    assert {"kind": "command", "what": "review: qwen3.5:9b", "status": "ok", "detail": "PASS"} in a.actions
    monkeypatch.setattr(ollama, "local_models", lambda: ["gemma4:12b"])
    b = _agent(tmp_path)
    replies = iter([_edit("x = 2", "x = 4"), {"role": "assistant", "content": "Done."}])
    b.chat = lambda: next(replies)
    assert b.run("set x") == "Done."
    assert any(x["what"] == "review" and x["status"] == "declined" for x in b.actions)


def test_same_model_review_keeps_model_loaded(monkeypatch):
    """#123: a gemma review of gemma's diff must not reload gemma at REVIEW_CTX and unload it (keep_alive 0)."""
    import io
    import json as _json
    from mentat import ollama, reviewer
    sent = []

    def fake_urlopen(req, timeout=0):
        sent.append(_json.loads(req.data))
        return io.BytesIO(_json.dumps({"message": {"content": "PASS"}}).encode())

    monkeypatch.setattr(reviewer.urllib.request, "urlopen", fake_urlopen)
    reviewer.ask("http://127.0.0.1:11434", "gemma4:12b", "r", "", "d", num_ctx=ollama.DEFAULT_NUM_CTX)
    reviewer.ask("http://127.0.0.1:11434", "qwen3.5:9b", "r", "", "d")
    same, other = sent
    assert "keep_alive" not in same and same["options"]["num_ctx"] == ollama.DEFAULT_NUM_CTX
    assert other["keep_alive"] == 0 and other["options"]["num_ctx"] == reviewer.REVIEW_CTX
