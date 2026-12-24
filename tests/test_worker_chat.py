"""Worker chat (Dec 18): the worker knows it is fedaykin, every steer says who wrote it, a message typed in the
worker's own chat is copied to the conductor, and slow probes never hold up progress events."""
import time
from pathlib import Path

from mentat import agent
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI


def test_orchestrator_worker_knows_its_name_and_roles(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), enable_mcp=False)
    w = orch._spawn_worker()
    sys_prompt = w.messages[0]["content"]
    assert sys_prompt.startswith("You are fedaykin, a worker. mentat, the conductor")
    assert "You are a coding agent" in sys_prompt
    assert "Your workers are called fedaykin" in orch.messages[0]["content"]
    # A plain (single-agent) run has no role note.
    assert agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False).messages[0]["content"].startswith("You are a coding agent")


def test_steers_say_who_wrote_them(tmp_path: Path):
    w = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    w.role_note = agent.WORKER_ROLE
    w.add_steer({"id": 1, "text": "wrong file, it's agent.py"})
    w.add_steer({"id": 2, "text": "also add a test", "from": "conductor"})
    assert w._take_steer()
    assert w.messages[-2]["content"] == "(From the person, typed while you work:) wrong file, it's agent.py"
    assert w.messages[-1]["content"] == "(From mentat, your conductor:) also add a test"
    plain = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    plain.add_steer({"id": 3, "text": "use tabs"})
    assert plain._take_steer() and plain.messages[-1]["content"] == "use tabs"


def test_worker_box_message_is_copied_to_the_conductor(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), enable_mcp=False)
    got = []

    class W:
        def add_steer(self, item):
            got.append(item)
    orch.busy = True
    orch.active_worker = W()
    assert orch.add_steer({"id": "w1", "text": "skip the docs", "via": "worker"})
    assert got and got[0]["text"] == "skip the docs"
    assert orch.messages[-1] == {"role": "user", "content": "(The person wrote to fedaykin, the running worker:) skip the docs"}
    n = len(orch.messages)
    assert orch.add_steer({"id": "c1", "text": "from the chat box", "via": "chat"})
    assert len(orch.messages) == n  # a chat-box message already went through the conductor


def test_progress_probes_do_not_block(tmp_path: Path, monkeypatch):
    def slow():
        time.sleep(1.5)
        return 77
    monkeypatch.setattr(agent, "_gpu_util", slow)
    a = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    p = agent.Progress(a, 100)
    p.first = p.last = time.monotonic() - 20  # silent for 20 s: a GPU probe is due
    t0 = time.monotonic()
    p.tick()
    assert time.monotonic() - t0 < 0.3
    for _ in range(40):
        if p.gpu == 77:
            break
        time.sleep(0.05)
    assert p.gpu == 77


def test_a_new_worker_knows_the_issue_numbers_named_in_the_chat(tmp_path: Path):
    """A pull request may only name an issue that someone named (#311); a retry worker starts with an empty workspace."""
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), enable_mcp=False)
    orch.messages.append({"role": "user", "content": "Look at issue 500"})
    first = orch._spawn_worker()
    first.ws.issues_read.append("501\tOPEN\tDots")   # it ran `gh issue list`
    again = orch._spawn_worker()
    assert "Look at issue 500" in again.ws.issues_read and "501\tOPEN\tDots" in again.ws.issues_read


def test_a_stopped_run_names_the_pull_request_it_opened(tmp_path: Path):
    orch = Orchestrator(tmp_path, "m", ui=FakeUI(), enable_mcp=False)
    orch.actions = [{"kind": "command", "what": "gh pr create", "status": "ok", "url": "https://github.com/o/r/pull/1"}] * 2
    assert orch._with_ends("Done.") == "Done."   # the report of a finished run has it already
    orch.was_cancelled = True
    assert orch._with_ends("(Stopped.)") == "(Stopped.)\n\nOpened before the stop: https://github.com/o/r/pull/1"
