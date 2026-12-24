"""gemma adds up wrong in its head, line numbers included, so its prompt sends sums to a command (#807)."""
import re
import subprocess
from types import SimpleNamespace

import pytest

from mentat import agent, nudges


@pytest.mark.parametrize("file, want", [
    ("12\n30\n7\n", "49"),
    ("12345.67\n23456.78\n", "35802.45"),  # awk alone prints 6 digits: 35802.4
    ("date,item,amount\n2026-12-01,lamps,40\n2026-12-02,paper,9\n", "49"),
])
def test_the_prompts_own_commands_print_the_right_total(tmp_path, file, want):
    plain, csv = re.findall(r"awk .*?' FILE", nudges.SUMS)
    (tmp_path / "f").write_text(file)
    command = (csv if "," in file else plain).replace("FILE", "f")
    assert subprocess.run(command, shell=True, cwd=tmp_path, capture_output=True, text=True, check=True).stdout.strip() == want


def test_only_gemma_gets_the_lines(tmp_path):
    a = agent.Agent(tmp_path, "gemma4:12b", SimpleNamespace(allow=[], access=None))
    with_lines = a.messages[0]["content"]
    assert "line numbers into file content.\n" + nudges.SUMS + "Big files" in with_lines
    a.model = "qwen3.8:27b-q3"
    a._system()
    assert a.messages[0]["content"] == with_lines.replace(nudges.SUMS, "")
