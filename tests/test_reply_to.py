"""A worker's report remembers what it answers (re = job title, re_ask = the request), so the panel can show its
"replying to" header again after a reload (the "head" item in ui/src/panel/chat.ts, recipe reply-to)."""
import io
import json
from pathlib import Path

from mentat import agent


class FakeOrch:
    plan_only = False
    busy = False
    reaction = None
    job_title = "Fix the command hang"

    def typed_stop(self, msg):
        return False

    def wind_down(self, stops):
        pass

    def submit(self, text, images=None, on_done=None, on_start=None, on_note=None, stops=None):
        on_done("Fixed. A stuck command now times out.", False, [])
        return None, True


def test_report_keeps_what_it_answers(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    events = []
    ui = agent.JsonUI()
    ui.emit = events.append  # type: ignore[method-assign]
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    agent.json_repl(a, io.StringIO(json.dumps({"type": "task", "text": "fix the command hang"}) + "\n"),
                    orchestrator=FakeOrch())
    rep = [m for m in a.messages if m.get("role") == "assistant"][-1]
    assert rep["re"] == "Fix the command hang" and rep["re_ask"] == "fix the command hang"
    vis = [m for m in a._visible_messages() if m["role"] == "assistant"][-1]
    assert vis["re"] == "Fix the command hang" and vis["re_ask"] == "fix the command hang"
    assert any(e["type"] == "done" for e in events)


def test_summaries_lead_with_the_answer():
    assert "first sentence is the answer" in agent.SYSTEM
