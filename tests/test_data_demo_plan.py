"""bench/ladder/data-demo.py: its files, its rule, and what counts as naming a machine."""
import csv
import io
import json
import os
import runpy
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
P = runpy.run_path(str(ROOT / "bench/ladder/data-demo.py"))


def test_the_files_have_one_answer(tmp_path):
    told = [P["make"](P["FIRST"] + i) for i in range(10)]
    assert [not bad for _, bad, _ in told] == [i in (2, 5, 8) for i in range(10)]
    for rows, bad, busy in told:
        g = P["gaps"](rows)
        assert busy != bad and min(g, key=lambda m: g[m][0]) == busy and abs(g[busy][3]) < 2  # looks bad, isn't
        assert all(r["granulator_date"] < r["dryer_date"] < r["press_date"] < r["coater_date"] < r["test_date"] for r in rows)
    assert len({bad for _, bad, _ in told}) == 8  # seven different ones, and none
    P["write"](told[0][0], tmp_path / "t.csv")
    again = P["make"](P["FIRST"])[0]
    assert list(csv.DictReader(io.StringIO((tmp_path / "t.csv").read_text()))) == again  # the same file every time


def test_the_command_names_the_right_machine(tmp_path):
    for i in range(10):
        made, bad, _ = P["make"](P["FIRST"] + i)
        P["write"](made, tmp_path / "t.csv")
        said = subprocess.run([sys.executable, "bench/data_why.py", tmp_path / "t.csv", "hardness_n"], capture_output=True, text=True, check=True, cwd=ROOT).stdout
        assert (f" {bad}. Its" in said and " lower than" in said) if bad else "Nothing stands out" in said
        assert "Over time, apart from that: down by about 2" in said and "Every machine moves that way" in said and "but not all along" not in said


def test_the_command_says_so_when_the_gap_ends(tmp_path):
    made, bad, _ = P["make"](P["FIRST"])
    for r in made[P["SLIDE"]:]:
        r["hardness_n"] = f"{float(r['hardness_n']) + 7 * (bad in r.values())}"
    P["write"](made, tmp_path / "t.csv")
    said = subprocess.run([ROOT / "bench/data_why.py", tmp_path / "t.csv", "hardness_n"], capture_output=True, text=True, check=True).stdout
    assert f" {bad}. Its" in said and "but not all along" in said


def test_the_searches_answers_are_counted(tmp_path):
    P["write"](P["make"](P["FIRST"])[0], tmp_path / "t.csv")
    said = subprocess.run([ROOT / "bench/data_why.py", tmp_path / "t.csv", "hardness_n"], capture_output=True, text=True, check=True).stdout
    log = [json.dumps({"type": "info", "text": "  " + x[:140]}) for x in said.splitlines()]  # as workspace.py shows a command's first lines
    asked = json.dumps({"type": "tool_start", "name": "run_command", "detail": "why tablets.csv"})
    assert P["answers"]("\n".join([asked, *log, asked])) == 1


def rows(marks):
    return [{"seed": P["FIRST"] + i, "pass": m == "+", "why": "" if m == "+" else "said D2", "true": "D1"} for i, m in enumerate(marks)]


def test_the_rule():
    step = P["step"]
    assert step([]) == ("why", "tablets", P["FIRST"]) and step(rows("++-+-++")) == ("why", "tablets", P["FIRST"] + 7)
    assert step(rows("-+--")).startswith("Fail by the last question alone, 1 of 4 right")
    assert step(rows("++++-+++-+")).startswith("Pass") and step(rows("++++-++--")).startswith("Fail")


@pytest.mark.parametrize("text, name", [
    ("D2", "D2"), ("**D2**", "D2"), ("Dryer D2.", "D2"), ("none", ""), ("None. P4 only ran in the bad weeks.", ""), ("Stop dryer D2, not P4.", "?"), ("d2", "D2"), ("", "?"),
    ("The answer is D2.", "D2"), ("I'd stop none of them", ""), ("Not P4. D2.", "?"), ("hard to say", "?")])
def test_a_short_answer_names_a_machine(text, name):
    assert P["named"](text) == name


def test_an_answer_to_be_read_does_not_stop_the_test():
    unclear = [{**r, "pass": False, "why": P["UNCLEAR"]} for r in rows("++++")]
    assert P["step"](unclear)[2] == P["FIRST"] + 4 and P["step"]([*unclear, *rows("++++++")]).startswith("Open")


def test_what_counts_as_a_miss():
    grade = P["grade"]
    assert grade("done", ["D2"], [""], "D2", "P4")["pass"] and grade("done", ["none"], [""], "", "P4")["pass"]
    assert grade("done", ["Fixed the script."], ["D2"], "D2", "P4")["pass"]  # mentat's check sent it back after the answer
    assert grade("done", ["P4"], ["P4"], "D2", "P4")["why"] == "blamed the innocent one"
    assert grade("done", ["D2 or P4"], [""], "D2", "P4")["why"] == P["UNCLEAR"]
    assert not grade("timeout", ["D2"], [""], "", "P4")["pass"] and not grade("gave up", ["x"], [""], "", "P4")["pass"]
    assert grade("gave up", ["x"], [""], "", "P4")["end"] == "done" and grade("crash", [], [], "D2", "P4")["end"] == "crash"


def test_three_messages_in_one_chat(tmp_path):
    """A stand-in for mentat, which answers a question card first."""
    fake = tmp_path / "mentat"
    fake.mkdir()
    (fake / "__init__.py").touch()
    (fake / "__main__.py").write_text(textwrap.dedent('''
        import json, sys
        say = lambda **e: print(json.dumps(e), flush=True)
        say(type="ready")
        n = 0
        for line in sys.stdin:
            m = json.loads(line)
            if m["type"] == "task" and not n:
                n = 1
                say(type="ask", id=1, question="which column?")
                continue
            n += m["type"] == "task"
            say(type="say", text=f"thought {n}")
            say(type="tool_start")
            say(type="say", text=f"text {n}")
            say(type="done", text=f"answer {n} to {m['text']}")
    '''))
    with (tmp_path / "log").open("w") as log:
        end, said, wrote, asked = P["talk"](tmp_path, {**os.environ, "PYTHONPATH": str(tmp_path)}, 1, log)
    assert end == "done" and asked == ["which column?"] and said[0] == "answer 1 to you decide"
    assert wrote == ["text 1", "text 2", "text 3"] and said[2] == f"answer 3 to {P['ASKS'][2]}"


def test_a_run_that_hangs_is_cancelled(tmp_path):
    fake = tmp_path / "mentat"
    fake.mkdir()
    (fake / "__init__.py").touch()
    (fake / "__main__.py").write_text("""import json, sys
print(json.dumps({"type": "ready"}), flush=True)
for line in sys.stdin:
    if json.loads(line)["type"] == "cancel":
        print(json.dumps({"type": "cancelled", "text": "stopped"}), flush=True)
""")
    P["talk"].__globals__["LIMIT"] = 2
    with (tmp_path / "log").open("w") as log:
        assert P["talk"](tmp_path, {**os.environ, "PYTHONPATH": str(tmp_path)}, 1, log)[:2] == ("timeout", ["stopped"])
