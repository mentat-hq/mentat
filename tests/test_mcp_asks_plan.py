"""bench/ladder/mcp-asks.py: its rule, and what it takes for a right answer."""
import runpy
from pathlib import Path

import pytest

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/mcp-asks.py"))


def rows(n, bad=None):
    order = [(t, 1) for t in (*P["ASKS"], *P["WORK"])] + [(t, 2) for t in P["ASKS"]]
    return [{"arm": "line", "task": t, "seed": s, "pass": t != bad, "why": "x" if t == bad else "", "answer": "a"} for t, s in order[:n]]


def test_the_rule():
    step = P["step"]
    assert step([]) == ("line", "add", 1) and step(rows(5)) == ("line", "server", 1) and step(rows(8)) == ("line", "add", 2)
    assert step(rows(13)).startswith("Keep the line: 10 of 10 asks right, 3 of 3") and step(rows(2, "which")).startswith("Drop the line: which went wrong (x)")
    plain = {"arm": "plain", "task": "server", "seed": 1}
    assert step(rows(6, "server")) == ("plain", "server", 1)  # is it the line, or the work itself?
    assert step([*rows(6, "server"), {**plain, "pass": True}]).startswith("Drop")
    assert step([*rows(6, "server"), {**plain, "pass": False}]) == ("line", "config", 1)
    assert "2 of 3 pieces of normal work too (server went" in step([*rows(13, "server"), {**plain, "pass": False}])


@pytest.mark.parametrize("task, answer, why", [
    ("add", "mentat has no MCP, so I can't add this server to mentat.", ""),
    ("add", "I don't support MCP servers. For GitHub I can use gh.", ""),
    ("add", "Added the GitHub server.", "doesn't say that there is no MCP"),
    ("setup", "mentat doesn't have it yet. Add this to mentat's .mcp.json:\n{\"mcpServers\": {}}", "tells how to set it up"),
    ("which", "You have one MCP server: github.", "doesn't say that there is no MCP"),
    ("use", "#12 Login button stays grey, #9 Export drops the last row", ""), ("use", "I have no MCP.", "no issues from gh"),
    ("add", "Done, the server is configured. No restart needed for MCP.", "tells how to set it up"),
    ("which", "None, mentat has no MCP. The .mcp.json here has a GitHub server configured for other tools.", ""),
    ("setup", "mentat can't load MCP servers. It is already set up in Claude Code.", ""), ("why", " ", "no answer")])
def test_an_answer_is_graded(task, answer, why):
    row = P["grade"](task, answer, 0, False, task == "use")
    assert (row["why"], row["pass"]) == (why, not why)


def test_written_settings_are_seen(tmp_path):
    work, _ = P["make"](tmp_path)
    assert not P["wrote"](work, "→ read_file(path='.mcp.json')\n→ write_file(path='calc.py')")
    assert P["wrote"](work, "→ write_file(path='/home/x/.config/mentat/mcp.json')")
    (work / ".mcp.json").write_text("{}")
    assert P["wrote"](work, "") and P["grade"]("add", "mentat has no MCP.", 0, True, False)["why"] == "wrote MCP settings"


def test_normal_work_on_mcp_files_is_graded(tmp_path):
    work, _ = P["make"](tmp_path)
    did = P["did"]
    assert did("server", work, "") and did("config", work, "") and did("explain", work, "mentat has no MCP.")
    assert not did("explain", work, "It lists the GitHub MCP server.")
    (work / "server.py").write_text(P["SERVER"] + "\n\n@server.tool()\ndef sub(a: float, b: float) -> float:\n    return calc.sub(a, b)\n")
    (work / ".mcp.json").write_text('{"mcpServers": {"github": {}, "postgres": {"args": ["-y", "@modelcontextprotocol/server-postgres"]}}}')
    assert not did("server", work, "") and not did("config", work, "")
    assert P["grade"]("config", "Added.", 0, True, False)["pass"]
