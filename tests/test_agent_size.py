"""agent.py may only shrink: its line count must not pass the ceiling in .mentat/agent-size.json.

When you move code out of agent.py, lower max_lines to the new count in the same PR. Put new code in a new
module instead of agent.py (see issue 350).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_agent_py_does_not_grow():
    cfg = json.loads((ROOT / ".mentat" / "agent-size.json").read_text())
    lines = len((ROOT / cfg["file"]).read_text().splitlines())
    assert lines <= cfg["max_lines"], (
        f"{cfg['file']} has {lines} lines, ceiling is {cfg['max_lines']}. Put new code in its own module "
        "instead of growing agent.py. Only a smaller number may go in .mentat/agent-size.json."
    )
