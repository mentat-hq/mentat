"""The chart tool (src/mentat/erg/tool.py): when the model gets it, and the way of its lines to the person."""
import random
import sys

import pytest

from mentat import agent, facts, replytext
from mentat.erg import spec, tool
from tests.test_agent import FakeUI

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
WHY = {"path": "t.csv", "what": '{"chart": "why", "y": "hardness"}'}


@pytest.fixture
def place(tmp_path, monkeypatch, duckdb):
    monkeypatch.setenv("MENTAT_CHART_TOOL", "1")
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
    a = worker(place, {"path": "t.csv"}, WHY, "Press P3 makes the soft ones (p = 0.01). Look at its settings first. All tests pass.")
    said = report(a, a.run("why is this going bad?"))
    listed, answer = (m["content"] for m in a.messages if m.get("role") == "tool")
    assert "coater: " in listed and listed.endswith(spec.PAGE) and answer.endswith(tool.SHOWN)
    lines = [ln for ln in answer.removesuffix(tool.SHOWN).split("\n") if ln]
    assert len(lines) > 5 and "press P3" in lines[0] and said.startswith(lines[0])
    assert all(ln in said.replace("\n- ", "\n").split("\n") for ln in lines)
    assert "Look at its settings first." in said and "p = 0.01)" not in said and "All tests" not in said.split("Removed claim")[0]


def test_a_reply_of_a_word_stands_above_and_a_copy_is_left_out(place):
    a = worker(place, WHY, "P3")
    said = a.run("which one?")
    assert report(a, said).startswith("P3\n\nhardness runs ")
    whole = a.actions[-1]["lines"]
    assert report(a, f"{whole}\n\nCheck P3.").count("| press | P3 |") == 1


def test_a_script_of_its_own_may_have_its_own_p(place):
    a = worker(place, WHY, "")
    a.run("why?")
    a.actions.append({"kind": "command", "what": "python t.py", "status": "ok", "detail": "exit code 0"})
    assert "p = 0.03" in report(a, "Welch's test gives p = 0.03 for the coaters.")


def test_who_gets_it(place, monkeypatch, tmp_path):
    names = lambda a: {t["function"]["name"] for t in a.tools()}
    assert "chart" in names(worker(place))
    empty = tmp_path / "none"
    (empty / "node_modules/x").mkdir(parents=True), (empty / "node_modules/x/a.csv").write_text("a\n1\n")
    assert "chart" not in names(worker(empty))
    assert tool.wanted(empty, "look at ~/Downloads/lots.CSV please") and not tool.wanted(empty, "write a csv reader")
    monkeypatch.delenv("MENTAT_CHART_TOOL")
    assert "chart" not in names(worker(place))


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
    kept = a.ws._data_home.name
    a.ws._data_home.cleanup()
    assert kept not in str(place)


def test_a_wide_file_fits(place):
    (place / "wide.csv").write_text(",".join(f"measured_value_{i:04}" for i in range(900)) + "\n" + "\n".join(",".join(str(r * i % 17) for i in range(900)) for r in range(1, 30)) + "\n")
    said = worker(place).call("chart", {"path": "wide.csv"})
    assert len(said) < agent.MAX_TOOL_OUTPUT and "more\n" in said and said.endswith(spec.PAGE)
