"""Unit tests for the single-model orchestrator + disposable worker coordinator."""

from __future__ import annotations

from pathlib import Path

from mentat.orchestrator import Orchestrator


class _FakeWorker:
    instances: list["_FakeWorker"] = []

    def __init__(self, root: Path, model: str, **kwargs):
        self.root = root
        self.model = model
        self.kwargs = kwargs
        self.received_brief = ""
        self.steered: list[str] = []
        _FakeWorker.instances.append(self)

    def run(self, brief: str, images=None) -> str:
        self.received_brief = brief
        return f"worker done ({self.model})"

    def steer(self, instruction: str) -> None:
        self.steered.append(instruction)


def test_direct_reply_does_not_spawn_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "HTTP 404 means Not Found."}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    out = orch.run("What is HTTP 404?")
    assert out == "HTTP 404 means Not Found."
    assert orch.worker_runs == 0
    assert len(_FakeWorker.instances) == 0


def test_dispatch_worker_preserves_verbatim_request_and_disposes_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": "Check shop/users.py"}}}],
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    req = "Rename get_usr to get_user and keep get_usr as a deprecated alias."
    out1 = orch.run(req)
    out2 = orch.run("Add multiply(a, b) to calc.py.")

    assert out1 == "worker done (gemma4:12b)"
    assert out2 == "worker done (gemma4:12b)"
    assert orch.worker_runs == 2
    assert len(_FakeWorker.instances) == 2
    assert _FakeWorker.instances[0] is not _FakeWorker.instances[1]  # fresh disposable worker each time
    assert orch.active_worker is None
    # Verbatim user request is guaranteed in the worker brief
    assert req in _FakeWorker.instances[0].received_brief
    assert "Check shop/users.py" in _FakeWorker.instances[0].received_brief


def test_steer_active_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "steer_worker", "arguments": {"instruction": "Use JSON instead"}}}],
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    w = _FakeWorker(tmp_path, "gemma4:12b")
    orch.active_worker = w
    out = orch.run("Actually use JSON instead of SQLite.")
    assert "Steered active worker" in out
    assert w.steered == ["Use JSON instead"]


def test_spawn_real_agent_worker(tmp_path):
    """Ensure Orchestrator._spawn_worker() passes valid kwargs to real Agent.__init__."""
    orch = Orchestrator(tmp_path, "gemma4:12b", plan_only=True, enable_mcp=False, attribution=False)
    w = orch._spawn_worker()
    assert w.plan is True
    assert w.model == "gemma4:12b"
