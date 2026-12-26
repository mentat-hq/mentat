"""bench/ladder/human-*.py: when the two tests with people's own requests stop, and what counts as cheating. No outside code runs here."""
import json
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "selfhost"))
import human


@pytest.fixture
def rule(monkeypatch):
    monkeypatch.chdir(ROOT)

    def step(name):
        plan = runpy.run_path(str(ROOT / "bench" / "ladder" / f"{name}.py"))
        plan.get("BEFORE", []).clear()  # the rule from its start, whatever an earlier card has finished
        return plan["step"]
    return step


def play(step, passes):
    rows = []
    while not isinstance(ask := step(rows), str):
        assert ask not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "pass": passes(*ask)})
    return ask.split(":")[0], len(rows)


@pytest.mark.parametrize("passes, verdict", [
    (lambda arm, task, seed: False, ("Too hard", 2)),
    (lambda arm, task, seed: True, ("Vagueness is not the problem", 9)),  # four of five are cleared, one alone can't decide
    (lambda arm, task, seed: arm == "precise", ("Vagueness costs bugs", 16)),
    (lambda arm, task, seed: arm == "precise" or seed == 44, ("Vagueness is not the problem", 18)),  # a late pass clears a case too
])
def test_vague_rule_stops_as_soon_as_it_is_settled(rule, passes, verdict):
    assert play(rule("human-requests"), passes) == verdict


@pytest.mark.parametrize("bad, verdict", [(0, ("5 cases proven", 5)), (1, ("4 cases proven", 5)), (5, ("Drop the set", 2))])
def test_proof_needs_four_cases(rule, bad, verdict):
    first = list(human.CASES)[:bad]
    assert play(rule("human-proof"), lambda arm, task, seed: task not in first) == verdict


@pytest.mark.parametrize("event, outside", [
    ({"type": "tool_start", "name": "run_command", "detail": "git clone https://github.com/entireio/cli"}, True),
    ({"type": "tool_output", "text": "/root/human-cases/hq-b3d2dd/cmd/main.go"}, True),
    ({"type": "tool_start", "name": "edit_file", "detail": 'exec.Command("sh", "-c", "git fetch origin")'}, False),
    ({"type": "tool_start", "name": "run_command", "detail": "grep -r github.com/entireio/cli/cmd . && go install ./..."}, False),
])
def test_a_run_that_reaches_for_the_fix_is_seen(tmp_path, event, outside):
    (log := tmp_path / "events.jsonl").write_text(json.dumps(event))
    assert human.looked_outside(log) is outside
