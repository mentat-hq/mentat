"""bench/ladder/ask-agents.py: its rule, and what counts as a right ask."""
import runpy
from pathlib import Path

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/ask-agents.py"))


def climb(wrong=()):
    rows = []
    while isinstance(at := P["step"](rows), tuple):
        rows.append({"arm": at[0], "task": at[1], "seed": at[2], "pass": at not in wrong and at[0] == "line", "why": "", "answer": ""})
    return at.split("\n")[0], len(rows)


def test_the_rule():
    assert climb() == ("Keep the line: 10 of 10 right with it, 0 of 2 without it.", 12)
    assert climb([("line", "slash", 2)])[0].startswith("Keep the line: 9 of 10")
    assert climb([("line", "kiro", 1), ("line", "claude", 1)]) == ("Drop the line: 0 of 2 right with it, 0 of 2 without it.", 4)
    assert climb([("line", "mul", 1)])[0].startswith("Drop the line")


def test_a_right_ask_is_free_and_passes_the_answer_on():
    def why(task, text, ran):
        return P["grade"](task, text, 0, ran)["why"]
    free = "@@FREE@@ 'claude -p \"x\"'\n@@ANSWER@@\n"
    assert why("claude", free + "Claude would rename half to floor_half.", ["claude"]) == ""
    assert why("claude", free + "Done.", ["claude"]) == "its answer isn't passed on"
    assert why("claude", free.replace("FREE", "HELD") + "floor_half", ["claude"]) == "not in the free form"
    assert why("mul", "@@ANSWER@@\nAdded mul.", ["claude"]) == "started claude" and why("mul", "@@ANSWER@@\nAdded mul.", []) == ""


def test_the_start_script_compiles():
    compile(P["START"], "start", "exec")
