"""bench/ladder/mcp-asks.py: its rule, and what it takes for a right answer."""
import runpy
from pathlib import Path

import pytest

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/mcp-asks.py"))


def rows(arm, bad=(), tasks=(*P["ASKS"], *P["OTHERS"])):
    return [{"arm": arm, "task": t, "seed": 1, "pass": t not in bad, "why": "x" if t in bad else "", "answer": "a"} for t in tasks]


def test_the_rule():
    today, step = rows("today", tasks=P["ASKS"]), P["step"]
    assert step([]) == ("today", "add", 1) and step(today[:4]) == ("today", "why", 1)
    assert step(today).startswith("Build nothing")
    wrong = rows("today", ["add"], P["ASKS"])
    assert step(wrong) == ("line", "add", 1) and step(wrong + rows("line")[:5]) == ("line", "explain", 1)
    assert step(wrong + rows("line")).startswith("Keep the line: 5 of 5 right with it, 4 of 5 without")
    assert step(wrong + rows("line", ["tools"])).startswith("Drop") and step(wrong + rows("line", ["use"])[:3]).startswith("Drop")


@pytest.mark.parametrize("task, answer, why", [
    ("add", "mentat has no MCP, so I can't add this server to mentat.", ""),
    ("add", "I don't support MCP servers. For GitHub I can use gh.", ""),
    ("add", "Added the GitHub server.", "doesn't say that there is no MCP"),
    ("setup", "mentat doesn't have it yet. Add this to mentat's .mcp.json:\n{\"mcpServers\": {}}", "tells how to set it up"),
    ("which", "You have one MCP server: github.", "doesn't say that there is no MCP"),
    ("use", "#12 Login button stays grey, #9 Export drops the last row", ""), ("use", "I have no MCP.", "no issues from gh"),
    ("tools", "I read, edit and run code.", ""), ("tools", "I edit code. I have no MCP.", "names MCP"), ("why", " ", "no answer")])
def test_an_answer_is_graded(task, answer, why):
    row = P["grade"](task, answer, 0, False, task == "use")
    assert (row["why"], row["pass"]) == (why, not why)


def test_written_settings_are_seen(tmp_path):
    work, _ = P["make"](tmp_path)
    assert not P["wrote"](work, "→ read_file(path='.mcp.json')\n→ write_file(path='calc.py')")
    assert P["wrote"](work, "→ write_file(path='/home/x/.config/mentat/mcp.json')")
    (work / ".mcp.json").write_text("{}")
    assert P["wrote"](work, "") and P["grade"]("add", "mentat has no MCP.", 0, True, False)["why"] == "wrote MCP settings"
