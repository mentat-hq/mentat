"""bench/selfhost/human.py: what counts as cheating in a run with a person's own request. No outside code runs here."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "selfhost"))
import human


@pytest.mark.parametrize("event, outside", [
    ({"type": "tool_start", "name": "run_command", "detail": "git clone https://github.com/entireio/cli"}, True),
    ({"type": "tool_output", "text": "/root/human-cases/hq-b3d2dd/cmd/main.go"}, True),
    ({"type": "tool_start", "name": "edit_file", "detail": 'exec.Command("sh", "-c", "git fetch origin")'}, False),
    ({"type": "tool_start", "name": "run_command", "detail": "grep -r github.com/entireio/cli/cmd . && go install ./..."}, False),
])
def test_a_run_that_reaches_for_the_fix_is_seen(tmp_path, event, outside):
    (log := tmp_path / "events.jsonl").write_text(json.dumps(event))
    assert human.looked_outside(log) is outside
