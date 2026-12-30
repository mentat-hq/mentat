"""bench/ladder/early-push-solves.py: when it stops, what it asks for next, and its bar. bench/ladder/goes-on: the saved chat comes back as it was."""
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).parent.parent
P = runpy.run_path(str(ROOT / "bench/ladder/early-push-solves.py"))
judge, MOMENTS = P["judge"], P["MOMENTS"]


def rows(arm, seed, solved, pace=10):
    return [{"arm": arm, "seed": seed, "task": f"m{i}", "pass": i in solved, "pace": pace} for i in P["USED"]]


def test_the_cheapest_way_out_comes_first():
    assert len(P["USED"]) == 15 and judge([]) == "start push42"
    assert judge(rows("push", 42, ())).startswith("drop, after push42")
    one = rows("push", 42, {3})
    assert judge(one) == "start push43"
    assert judge([*one, *rows("push", 43, {3})]).startswith("drop, after push43")
    three = [*one, *rows("push", 43, {3, 5})]
    assert judge(three) == "start today42"
    assert judge([*three, *rows("today", 42, {18})]).startswith("drop, after today42")
    assert judge(one[:-1]) == "no verdict: push42 lacks m18"
    assert judge([*one, one[0]]) == "no verdict: a run is there twice"
    assert judge([*one, *({**r, "commit": "abc"} for r in rows("push", 43, {3}))]) == "no verdict: not all on one commit and engine"


def test_the_bar_needs_two_tries_the_last_try_and_a_fair_card():
    def all_four(push, today=(), pace=10):
        return judge([r for s in (42, 43) for r in [*rows("push", s, set(push), pace), *rows("today", s, set(today))]])
    assert all_four({3, 5}).startswith("keep")
    assert all_four({3, 5}, pace=12).startswith("drop: push solved 4, today 0")     # only on faster cards
    assert all_four({0, 1, 2}).startswith("drop: push solved 6")                    # one try only
    assert all_four({0, 1, 5, 6}, {16}).startswith("drop: push solved 8, today 2")  # behind on the last try


def test_the_worker_goes_on_from_the_chat_that_was_sent(monkeypatch):
    """The request is the saved one, and the brief is the task: a compaction keeps it."""
    from types import SimpleNamespace

    from mentat import agent, editpush, llamacpp, orchestrator
    monkeypatch.delenv("GOES_ON", raising=False)
    goes_on = runpy.run_path(str(ROOT / "bench/ladder/goes-on/sitecustomize.py"))
    seen = []

    def begins(self, task, images=None):
        self.messages.append({"role": "user", "content": task})
        self._task_idx = len(self.messages) - 1
        self.push = editpush.EditPush(True, self.ws)
        seen.append(self)
    for i, m in enumerate(MOMENTS):
        with monkeypatch.context() as now:
            now.setattr(editpush, "EditPush", editpush.EditPush)
            now.setattr(orchestrator.Orchestrator, "_ask_front", None)
            now.setattr(agent.Agent, "_run", begins)
            home = m["messages"][0]["content"].split("working in the project folder ")[1].split()[0].rstrip(".")
            goes_on["patch"]({"messages": m["messages"], "thought": 7, "early": i % 2 == 0})
            worker = SimpleNamespace(ws=SimpleNamespace(in_worker=True, root=Path(home), undo=[]))
            agent.Agent._run(worker, "another brief")
        assert worker.messages[worker._task_idx]["content"] == m["messages"][1]["content"]
        assert json.dumps(llamacpp._messages(worker.messages), sort_keys=True) == json.dumps(m["messages"], sort_keys=True)
        assert worker.push.thought == (7 if i % 2 else editpush.THOUGHT + 1)
    assert len(seen) == len(MOMENTS)
