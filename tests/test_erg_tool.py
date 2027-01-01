"""The chart tool (src/mentat/erg/tool.py): when the model gets it, and the way of its lines to the person."""
import json
import platform
import random
import sys
import time

import pytest
from test_agent import FakeUI

from mentat import agent, facts, orchestrator, replytext
from mentat.erg import duck, spec, tool

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
WHY = {"path": "t.csv", "what": '{"chart": "why", "y": "hardness"}'}


@pytest.fixture
def place(tmp_path, monkeypatch, duckdb):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    r, root = random.Random(2), tmp_path / "p"
    root.mkdir()
    rows = [(f"B{i:04}", p, r.choice(["C1", "C2"]), f"{100 + r.gauss(0, 1) - 2 * (p == 'P3'):.3f}") for i in range(240) for p in [r.choice(["P1", "P2", "P3", "P4"])]]
    (root / "t.csv").write_text("\n".join(map(",".join, [("batch", "press", "coater", "hardness"), *rows])) + "\n")
    return root


def worker(root, *replies, **more):
    """A worker whose model gives these replies: a dict is a call of chart, a text is its last word."""
    a = agent.Agent(root, "m", FakeUI(), **more)
    a.ws.in_worker, left = True, iter(replies)

    def chat():
        x = next(left)
        return {"role": "assistant", "content": x} if isinstance(x, str) else {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "chart", "arguments": x}}]}
    a.chat = chat
    return a


def report(a, said):
    return replytext.tidy(facts.report(said, facts.gather(a.ws.root, a.actions)))


def test_the_lines_reach_the_person_as_they_are(place):
    a = worker(place, {"path": "t.csv"}, WHY, "Press P3 makes the soft ones (p = 0.01), so look there. The p-value is 0.01. Look at its settings first. All tests pass.")
    said = report(a, a.run("why is this going bad?"))
    listed, answer = (m["content"] for m in a.messages if m.get("role") == "tool")
    assert "coater: " in listed and listed.endswith(tool.LAST) and spec.PAGE in listed and answer.endswith(tool.SHOWN)
    lines = [ln for ln in answer.removesuffix(tool.SHOWN).split("\n") if ln]
    assert len(lines) > 5 and "press P3" in lines[0] and said.startswith(lines[0])
    assert all(ln in said.replace("\n- ", "\n").split("\n") for ln in lines)
    assert said.split("\n- ")[-1] == facts.LEFT_OUT and said.split("\n- ")[-2].strip() == lines[-1]
    assert not any(x in said for x in ("Look at its settings", "makes the soft ones", "All tests", "Removed claim"))


SCRIPT = {"kind": "command", "what": "python t.py", "status": "ok", "detail": "exit code 0"}
FALSE = "Coater C2 is behind it too, chi-square says so.\n\n- It wore out in March."


def answered(place, call=WHY, *more):
    a = worker(place, call, "")
    a.run("why?")
    a.actions += more
    return a


def test_what_the_model_adds_with_a_script_beside_the_search_goes_and_mentat_says_so(place):
    a = answered(place, WHY, SCRIPT)
    said = report(a, FALSE)
    assert "C2 is behind" not in said and "March" not in said and said.endswith(f"- {facts.LEFT_OUT}")
    assert facts.LEFT_OUT not in report(a, "Done.") and "Done" not in report(a, "Done.")


def test_the_text_stays_where_only_it_can_tell(place):
    compare = {"path": "t.csv", "what": {"chart": "compare", "y": "hardness", "group": "coater"}}
    assert "It wore out" not in report(answered(place, compare), FALSE)
    assert "It wore out" in report(answered(place, compare, SCRIPT), FALSE)   # no search: its script may hold the only answer
    a = answered(place, WHY, SCRIPT)
    (place / "soft.png").write_text("x")
    said = report(a, f"{FALSE} I saved soft.png. See t.csv and no.png, ~nobody/x.png.")
    assert "I saved soft.png." in said and "wore out" not in said and "See t.csv" not in said and facts.LEFT_OUT in said
    said = report(a, f"{FALSE}\n\n```sql\nSELECT 1\n```")
    assert "```sql\nSELECT 1\n```" in said and "wore out" not in said
    said = report(a, "```sql\nSELECT 1\n```\n\n```csv\nC2,second culprit\n```\n\nShall I run it?")
    assert said.index("SELECT 1") < said.index("Shall I run it?") and "culprit" not in said and facts.LEFT_OUT in said
    f = facts.gather(place, a.actions)
    assert "wore out" not in facts.report(f"{FALSE} See soft.png.", f | {"since": time.time() + 9})   # it was there before
    assert "wore out" not in facts.report(FALSE, f | {"plan": True}) and "2. Clean it" in facts.report("1. Stop P3\n2. Clean it", f | {"plan": True})
    old = place / "notes.txt"
    old.write_text("new\n")
    assert "It wore out" in replytext.tidy(facts.report(FALSE, facts.gather(place, a.actions, [(old, None)])))


def test_a_question_at_the_end_and_mentats_own_line_stay(place):
    a = answered(place)
    said = report(a, f"{FALSE}\n\nP3 is worn. Shall I look at one coater alone?\n\nRemoved scratch files the worker left: x.py.")
    assert "Shall I look at one coater alone?" in said and "Removed scratch files the worker left: x.py." in said and "worn" not in said and "March" not in said


def test_a_reply_of_a_word_stands_above_and_a_copy_is_left_out(place):
    a = worker(place, WHY, "P3")
    said = a.run("which one?")
    assert report(a, said).startswith("P3\n\nhardness runs ")
    whole = a.actions[-1]["lines"]
    assert report(a, f"{whole}\n\nCheck P3.").count("| press | P3 |") == 1


def test_a_script_of_its_own_may_have_its_own_p(place):
    a = answered(place, {"path": "t.csv", "what": {"chart": "compare", "y": "hardness", "group": "coater"}}, SCRIPT)
    assert "p = 0.03" in report(a, "Welch's test gives p = 0.03 for the coaters.")


def test_who_gets_it(place, monkeypatch, tmp_path):
    names = lambda a: {t["function"]["name"] for t in a.tools()}
    assert "chart" in names(worker(place))
    empty = tmp_path / "none"
    (empty / "node_modules/x").mkdir(parents=True), (empty / "node_modules/x/a.csv").write_text("a\n1\n")
    assert "chart" not in names(worker(empty))
    assert tool.wanted(empty, "look at ~/Downloads/lots.CSV please") and not tool.wanted(empty, "write a csv reader")
    monkeypatch.setattr(duck, "possible", lambda: False)
    assert "chart" not in names(worker(place))


def test_only_where_duckdb_runs_or_can_be_fetched(monkeypatch, tmp_path):
    monkeypatch.setattr(duck, "_again", 0.0)  # a failed fetch in another test
    monkeypatch.setattr(duck, "installed", lambda: False)
    monkeypatch.setattr(duck.offline, "is_on", lambda: False)
    monkeypatch.setattr(duck, "BUILDS", {f"{sys.platform}-{platform.machine()}": ()})
    assert duck.possible()
    monkeypatch.setattr(duck, "_again", time.monotonic() + 9)  # a fetch has just failed
    assert not duck.possible()
    monkeypatch.setattr(duck, "_again", 0.0)
    monkeypatch.setattr(duck.offline, "is_on", lambda: True)
    assert not duck.possible()
    monkeypatch.setattr(duck, "installed", lambda: True)
    assert duck.possible()
    monkeypatch.setattr(duck, "installed", lambda: False), monkeypatch.setattr(duck.offline, "is_on", lambda: False), monkeypatch.setattr(duck, "BUILDS", {})
    assert not duck.possible()


def test_who_reads_the_file_is_sent_to_the_tool(place, monkeypatch):
    (place / "notes.md").write_text("hello\n")
    a = worker(place, "ok")
    a.run("why is this going bad?")
    said = tool.hint("read_file", {"path": "t.csv"}, a.ws, "batch,press")
    assert said.startswith("batch,press\n") and 'chart(path="t.csv") before any script' in said
    assert tool.hint("read_file", {"path": "notes.md"}, a.ws, "hello") == "hello" and tool.hint("search", {"path": "t.csv"}, a.ws, "x") == "x"
    monkeypatch.setattr(duck, "possible", lambda: False)
    b = worker(place, "ok")
    b.run("why is this going bad?")
    assert tool.hint("read_file", {"path": "t.csv"}, b.ws, "x") == "x"


def test_errors_and_questions_say_how_to_go_on(place):
    a = worker(place)
    assert a.call("chart", {"path": "t.csv", "what": '{"chart": "why", "y": "hardnes"}'}).startswith("error: [fix-arg] ")
    assert a.call("chart", {"path": "no.csv"}) == "error: [fix-arg] there is no file no.csv"
    asks = a.call("chart", {"path": "t.csv", "what": {"ask": "Which one?"}})
    assert asks == "Ask the user: Which one?" and agent.action_entry("chart", {}, asks) is None


def test_a_ghost_chat_leaves_no_copy(place, tmp_path):
    a = worker(place, incognito=True)
    assert "press P3" in a.call("chart", WHY)
    assert not list((tmp_path / "share").rglob("*.parquet"))


def test_a_wide_file_fits(place):
    (place / "wide.csv").write_text(",".join(f"measured_value_{i:04}" for i in range(900)) + "\n" + "\n".join(",".join(str(r * i % 17) for i in range(900)) for r in range(1, 30)) + "\n")
    said = worker(place).call("chart", {"path": "wide.csv"})
    assert len(said) < agent.MAX_TOOL_OUTPUT and "more\n" in said and said.endswith(tool.LAST)
    head = ",".join(f"{'q' * 700}{i}" for i in range(10))
    (place / "long.csv").write_text(head + "\n" + "\n".join(",".join(["n/a" if r == 3 else str(r)] * 10) for r in range(30)) + "\n")
    said = worker(place).call("chart", {"path": "long.csv"})
    assert len(said) < agent.MAX_TOOL_OUTPUT and said.endswith(tool.LAST)
    assert spec.listed({}, 1) == ""


def test_the_searchs_answer_stays_first(place):
    compare, points = {"path": "t.csv", "what": {"chart": "compare", "y": "hardness", "group": "coater"}}, {"path": "t.csv", "chart": "histogram", "y": "hardness"}
    a = worker(place, WHY, compare, points, "It is press P3.")
    said = report(a, a.run("why?"))
    assert said.startswith("hardness runs ") and "press P3" in said.split("\n")[0] and len(facts.heads(a.actions)) == 3


def test_a_stopped_run_says_so_first(place):
    a = worker(place, WHY, "")
    a.run("why?")
    for text in ("Stopped after 60 steps. Say 'continue' to keep going.", "Stopped: chart kept giving the same result. Say what to try next, or 'continue'."):
        assert report(a, text).startswith(text)


def test_data_outside_git_is_read_from_the_folder(place):
    tree = place / ".mentat/worktrees/x"
    tree.mkdir(parents=True)
    a = worker(place)
    a.ws.root, a.ws.home, a.ws.worktree = tree, place, type("W", (), {"path": tree, "root": tree})()
    assert "chart" in {t["function"]["name"] for t in a.tools()} and "press P3" in a.call("chart", WHY)


@pytest.mark.parametrize("text, left", [("p is 0.5 bar too low on P3.", True), ("Step P < 0.5 mm.", True), ("p ≈ 0.003 for the press.", False), ("Its p = 0,01 is small.", False), ("Pump pressure p > 3 bar on P3 is the cause.", True),
                                        ("Its p-value says nothing here; the dryer D2 drifts since March 3.", True), ("The p-value of 0.02 is small.", False)])
def test_which_sentences_hold_a_p_value(text, left):
    assert (text in facts.why(text, {"charts": ["x"]} | {"files": [], "checks": {}, "git": {}})[0]) == left


@pytest.mark.parametrize("text", ["Coater C2 is behind it, p = 0.003.", "Coater C2 is behind it (p < 0.01*).", "Coater C2 is behind it with a p-value of 0.003.", "Coater C2 is behind it — p = **0.003**."])
def test_a_p_beside_a_sentence_leaves_the_sentence(text):
    kept, removed = facts.why(text, {"charts": ["x"]} | {"files": [], "checks": {}, "git": {}})
    assert kept == "Coater C2 is behind it." and not removed


def test_the_next_worker_knows_what_was_found_and_a_second_look_replaces_the_first(tmp_path):
    found, briefs = iter([["weight runs 3 lower with coater C2."], ["y runs 2 lower with press P3."], ["y of 240 rows."]]), []

    class Worker:
        def __init__(self, *args, **more):
            self.actions, self.ws = [{"kind": "chart", "what": "t.csv", "status": "ok", "lines": x, "why": "runs" in x} for x in next(found)], None

        def run(self, brief, images=None):
            briefs.append(brief)
            return "Done."
    o = orchestrator.Orchestrator(tmp_path, FakeUI(), worker_factory=Worker)
    o._run_worker("one")
    o._run_worker("two", kind="retry")
    assert "- weight runs 3 lower" in briefs[1] and "Already found" not in briefs[0] and facts.heads(o.actions) == ["y runs 2 lower with press P3."]
    o._run_worker("three", kind="retry")
    assert "- y runs 2 lower" in briefs[2] and "weight" not in briefs[2] and facts.heads(o.actions) == ["y runs 2 lower with press P3.", "y of 240 rows."]  # a histogram replaces no search


def test_a_look_at_a_part_does_not_replace_the_answer(place):
    part = {"path": "t.csv", "what": {"chart": "why", "y": "hardness", "where": [["press", "!=", "P4"]]}}
    a = worker(place, WHY, part, "See above.")
    said = report(a, a.run("why?"))
    assert "press P3" in said.split("\n")[0] and "\n\nThis covers only the rows with press != P4. hardness runs " in said and "See above." not in said


def test_an_answer_about_a_part_says_which(place):
    """Below "runs lower with P3" a compare of some rows said "can't be told apart", and nothing told the person that it was about some rows."""
    part = {"path": "t.csv", "what": {"chart": "compare", "y": "hardness", "group": "press", "where": [["press", "in", ["P1", "P2"]], ["hardness", "<", 100]]}}
    a = worker(place, WHY, part, "It is press P3.")
    said, covers = report(a, a.run("why?")), "This covers only the rows with press = P1 or P2 and hardness < 100. "
    assert said.startswith("hardness runs ") and f"\n\n{covers}The groups of press can't be told apart" in said
    assert facts.heads(a.actions)[1].startswith(covers)  # the next worker reads it too
    alone = facts.heads(a.actions)[1].removeprefix(covers)
    assert report(a, f"- {alone}\n\nIt is press P3.").count("can't be told apart in hardness") == 1  # the model's copy without that sentence goes


def test_a_link_to_itself_ends_nothing(tmp_path):
    (tmp_path / "loop").symlink_to("loop"), (tmp_path / "loop.csv").symlink_to("loop.csv")
    assert not tool.wanted(tmp_path, "")


def test_a_control_chart_stays_in_the_reply():
    """Dec 31: Qwen answered "is this process in control?" with one, then looked at a histogram, the search, a comparison and a line, and the reply showed only those."""
    def made(n, chart, **more):
        return tool.entry({"path": "t.csv", "what": json.dumps({"chart": chart, "y": "nm"} | more)}, f"{chart} {n}\n\n{tool.SHOWN}")
    first = [made(1, "control"), made(2, "histogram"), made(3, "why"), made(4, "compare")]
    assert facts.answers(first) == (["control 1", "why 3"], True)
    assert facts.answers([made(1, "why"), made(2, "control"), made(3, "line")]) == (["why 1", "control 2"], True)
    assert facts.answers([made(1, "control"), made(2, "control"), made(3, "line")]) == (["control 2", "control 1"], False)
    assert facts.answers([made(1, "compare"), made(2, "why"), made(3, "line"), made(4, "bar")]) == (["why 2", "bar 4"], True)
