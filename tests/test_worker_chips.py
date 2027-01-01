"""Worker line + split view (#worker-chips): the conductor emits job_start (title + one-line ack) when it
starts a worker, and the worker's checklist tool emits its step list for the panel."""
import threading
from pathlib import Path

from mentat import agent
from mentat.orchestrator import Orchestrator, ack_line, job_title_for
from test_agent import FakeUI


class EmitUI(FakeUI):
    def __init__(self):
        super().__init__()
        self.events: list[dict] = []

    def emit(self, event: dict) -> None:
        self.events.append(event)


def test_job_title_and_ack_fallbacks():
    assert job_title_for("  fix the dots rail colour. ", "x") == "Fix the dots rail colour"
    assert job_title_for("", "\n\nmake the rail amber\nand more") == "Make the rail amber"
    long = job_title_for(None, "word " * 40)
    assert len(long) <= 61 and long.endswith("…")
    assert ack_line("") == "On it."
    assert ack_line("Looking at the rail now. Then I will plan it all out in detail.") == "Looking at the rail now."
    # Dec 17 gemma run: the "ack" was a four-line answer that the worker's report then repeated.
    assert ack_line("`calc.py` contains the core arithmetic logic, `test_calc.py` provides a suite of unit tests to "
                    "verify that logic, and the README provides documentation on how to use and run it.") == "On it."
    assert ack_line("The three files work together as a standard Python project structure:\n- `calc.py`: the core.") == "On it."


def test_submit_emits_job_start_before_the_worker_runs(tmp_path: Path):
    ui = EmitUI()
    started = threading.Event()

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"])
        w.run = lambda brief, images=None: (started.set(), "done")[1]  # type: ignore[method-assign]
        return w

    def front(model, messages, tools):
        return {"message": {"role": "assistant", "content": "Looking at it now.",
                            "tool_calls": [{"function": {"name": "dispatch_worker",
                                                         "arguments": {"notes": "n", "title": "fix the rail"}}}]}}

    orch = Orchestrator(tmp_path, "m", ui=ui, worker_factory=factory, chat_fn=front)
    done = threading.Event()
    reply, running = orch.submit("please fix the rail", on_done=lambda *a: done.set())
    assert reply is None and running
    assert done.wait(3) and started.is_set()
    kinds = [e["type"] for e in ui.events]
    assert kinds.index("job_start") < kinds.index("run_start")
    js = next(e for e in ui.events if e["type"] == "job_start")
    assert js == {"type": "job_start", "job": 1, "title": "Fix the rail", "ack": "Looking at it now.", "notes": "n"}


def test_checklist_tool_emits_steps_and_progress(tmp_path: Path):
    ui = EmitUI()
    a = agent.Agent(tmp_path, "m", ui)
    assert "checklist" in {t["function"]["name"] for t in a.tools()}
    assert "give steps" in a.call("checklist", {"done": 1})
    out = a.call("checklist", {"steps": "1. Read the code\n- [ ] Change it\n\nRun checks"})
    assert out.startswith("ok (0/3 done)") and "Next: Read the code" in out
    assert ui.events[-1] == {"type": "checklist", "steps": ["Read the code", "Change it", "Run checks"], "done": 0}
    assert "All steps done" in a.call("checklist", {"done": 9})
    assert ui.events[-1]["done"] == 3
    assert not any(p.is_file() for p in tmp_path.iterdir())  # changes nothing in the project
