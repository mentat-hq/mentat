"""The JMP script that someone wants in Python (switch JSLPY): when it shows, what it names, and which sentences go."""
import re
import runpy
from pathlib import Path

import pytest

from mentat import facts, orchestrator
from mentat.erg import jslpy

ROOT = Path(__file__).parent.parent
PASTED = 'dt = Open( "film.csv" );\ndt << New Column( "low", Formula( Col Quantile( :film_nm, 0.1, :tool ) ) );\n'
ASKED = (
    "convert limits.jsl to python", "turn `limits.jsl` into a pandas script", "can you rewrite this JMP script in python?", "translate the JSL to Python please",
    "port my jmp script over to pandas", "we're moving off JMP. turn limits.jsl into a python script limits.py that does the same", "migrate limits.jsl to a notebook, limits.ipynb",
    "I need a python version of limits.jsl", "please move this jsl into python so the others can run it", "Redo limits.jsl using pandas.", "make a python equivalent of the JMP script",
    "I want limits.jsl as a python script", "I need limits.jsl ported to python", "can't you convert limits.jsl to python?", "here is limits.jsl. rewrite it in python", "translate the following from JSL to Python", "I can't open JMP so please convert limits.jsl to python",
    f"convert this to python:\n\n{PASTED}",
)
NOT_ASKED = (
    "what does limits.jsl do?", "convert limits.py to JSL", "turn my python script into a JMP script", "rewrite it in python", "convert film.csv to parquet with python", "fix the quantile in limits.jsl",
    "make limits.jsl shorter but don't convert it to python", "does python have something like JMP's Col Quantile?", "turn limits.jsl into a mentat", "turn limits.jsl into an R script", "run limits.py again",
    "turn off the JMP export in export.py", "convert film.csv to parquet with python, the jmp export is too slow", "port the fix for JMP dates to utils.py", "I don't want you to convert limits.jsl to python, just explain it",
    "the port of limits.jsl to python is done, now write tests for limits.py", "convert limits.jsl to R, and film.csv to parquet with python", "there's no need to turn limits.jsl into python", "move limits.jsl into the folder python_old, then run it",
    "why is the python slower than JMP was?", "explain limits.jsl. I know python", "add a chart to the python script", "```\nconvert the jsl to python\n```\nwhat does this mean?", "write a python script that lists all .jsl files",
)


@pytest.mark.parametrize("text", ASKED)
def test_asked_for(text):
    assert jslpy.wanted(text)


@pytest.mark.parametrize("text", NOT_ASKED)
def test_not_asked_for(text):
    assert not jslpy.wanted(text)


def look(tmp_path, name="limits", text="turn {}.jsl into python"):
    (tmp_path / f"{name}.jsl").write_text((ROOT / f"bench/jsl/{name}.jsl").read_text())
    return jslpy.look(text.format(name), tmp_path)


@pytest.mark.parametrize("name,line", [
    ("limits", "JMP script: 2 of 4 steps need a check: line 4 (Col Quantile), line 5 (Col Quantile). Not compared with JMP."),
    ("runs", "JMP script: 2 of 7 steps need a check: line 4 (In Hours), line 7 (Date DMY). Not compared with JMP."),
    *((n, "JMP script: not compared with JMP.") for n in ("heavy", "labels", "machines", "sensors", "sites", "strength"))])
def test_the_line_of_each_script(tmp_path, name, line):
    assert jslpy.line(look(tmp_path, name)) == line


def test_only_three_lines_are_named():
    found = jslpy.Look(all=9, check=5, spots=[(f"line {i}", "Quantile") for i in range(1, 6)])
    assert jslpy.line(found) == "JMP script: 5 of 9 steps need a check: line 1 (Quantile), line 2 (Quantile), line 3 (Quantile) and 2 more. Not compared with JMP."
    assert "1 of 1 step needs a check" in jslpy.line(jslpy.Look(all=1, check=1, spots=[("line 1", "Today")]))


def test_the_script_is_found_or_there_is_no_line(tmp_path):
    assert jslpy.look("turn limits.jsl into python", tmp_path) is None  # no such file
    assert jslpy.look(f"rewrite this JMP script in python:\n```\n{PASTED}```", tmp_path).spots == [("line 2", "Col Quantile")]
    assert jslpy.look("turn ../limits.jsl into python", tmp_path) is None
    look(tmp_path)
    assert jslpy.look("convert my JMP script to python", tmp_path).check == 2  # the only one there
    look(tmp_path, "runs")
    assert jslpy.look("convert my JMP script to python", tmp_path) is None
    assert jslpy.look("convert limits.jsl and runs.jsl to python", tmp_path).spots[0] == ("limits.jsl line 4", "Col Quantile")


def test_the_rows_are_the_sheets(tmp_path):
    flat = lambda s: " ".join(s.split())
    page = flat((ROOT / "docs/jsl-to-python.md").read_text())
    assert all(f"- {flat(says)}" in page for says in [*(r.says for r in jslpy.ROWS), jslpy.NAMES])
    brief = jslpy.brief(look(tmp_path))
    assert 'method="weibull"' in brief and "1904" not in brief and "don't say that the result matches JMP" in brief
    assert jslpy.brief(look(tmp_path, "heavy")).startswith("Nobody ran")


GONE = (  # from answers that Qwen gave on Jan 1 and 2 2027, and from Fable's list of others
    "its output matches what JMP would produce (verified by hand computation)", "a table JMP saved from the same data would show these same rows", "it gives the same table the JSL would",
    "Numerically identical, so `allclose` against JMP output would pass.", "The result is what JMP gives.", "The numbers are identical to JMP's.", "values JMP's script produces.", "These are the same values as in JMP.",
    "The port reproduces JMP's numbers.", "This is exactly what JMP shows.", "The output is the same as JMP's.", "Same as JMP.", "JMP gives the same limits.", "This gives you JMP's numbers.", "Verified against JMP.",
    "There are no differences from JMP.", "All other values are the same as JMP's.", "The table agrees with JMP.", "All 24 rows are cell-for-cell JMP's.", "It matches the JMP output.", "The limits equal JMP's.",
    "You get the same results as in JMP.", "JMP would show these limits too.", "Everything matches JMP.", "The same numbers JMP would show.", "It should give the same numbers as JMP.",
    "its output matches what JMP would produce (by hand, since there was no JMP file to diff against)", "`allclose` against JMP output would pass.",
    "The results are consistent with JMP.", "Output is identical to the JSL version.", "The numbers line up with JMP.", "It gives the JMP values.", "The output matches the original JSL's output.", "Parity with JMP is confirmed.",
    "I confirmed the values are the same as JMP's Col Quantile.", "The CSV is byte-for-byte what JMP saves.", "JMP and this script agree on all rows.", "So JMP would report these exact limits.",
)
STAYS = (
    "Not compared with JMP.", "I have not verified these against JMP.", "I can't say that it matches JMP.", "The limits may differ from JMP's.", "I expect the same values as JMP.", "I used weibull to match JMP's `Col Quantile`.",
    "If you save the table in JMP, the numbers should match.", "`film_limits.csv` has the same columns, same order as JMP would write.", "JMP's `Save` would print integral hours as `3`, pandas writes `3.0`.",
    "`limits.py` follows the JSL's rules.", "Does it give what JMP gives? I can't tell.", 'On "does it give what JMP gives": nobody here can run JMP.', "two new columns appended, as JMP does.", "All 24 rows match the hand calculation.",
    "The same numbers as JMP are not guaranteed.", "I kept the column order exactly as the JMP script has it.", 'To get the same numbers as JMP, I used `method="weibull"`.', "It uses the same quantile rule as JMP.",
    "To check it, compare this table with one from JMP.", "JMP date-times count seconds from 1904.", "The JMP script has no window.", "It reads the same file as the JSL.", "It ran: 24 rows.",
    "pandas' default differs from JMP.", "The same filter as in the JSL is applied.", "I used JMP's rule for quantiles, in numpy it's called weibull.", "Whether that equals JMP's result is open.", "The date column counts from 1904, like in JMP.",
    "So I verified it by hand: the same 5 rows (this PC is on UTC, as JMP uses local time)", "Anyone who runs the same `film.csv` through JMP can confirm the numbers.", "JMP would use the same local TZ on the same machine.",
    "Row 506 is written as `5`, matching JMP's typical CSV output.", "`runs.py` reproduces the JSL data pipeline (JMP's Bivariate window omitted).",
)


@pytest.mark.parametrize("said", GONE)
def test_a_claimed_match_goes(said):
    assert jslpy.claims(said, jslpy.Look())


@pytest.mark.parametrize("said", STAYS)
def test_an_open_or_other_sentence_stays(said):
    assert jslpy.cut(said, jslpy.Look(asks=True), asked=True) == (said, "")


def test_a_yes_to_the_question_goes_and_a_compared_file_stays(tmp_path):
    for name in ("from_jmp.csv", "film.csv", "film_limits.csv"):
        (tmp_path / name).write_text("a\n1\n")
    found = look(tmp_path, text="turn {}.jsl into python. does it give what JMP gives?")
    assert found.asks and found.older == {"from_jmp.csv"}  # the others are read or saved by the script
    assert jslpy.cut("Yes, it ran: 24 rows.", found) == ("it ran: 24 rows.", "Yes")
    assert jslpy.cut('Answer to "does it give what JMP gives?": **Yes**', found)[0] == 'Answer to "does it give what JMP gives? Not compared with JMP.'
    assert not look(tmp_path, text="I'd like to convert this JMP script {}.jsl to python. can you run it too?").asks and not jslpy.asks("Want me to compare it with a table from JMP?")
    assert not jslpy.claims("All 24 rows match from_jmp.csv, which JMP saved.", found) and jslpy.claims("From film.csv it gives the same values as JMP.", found)
    assert jslpy.claims("`film_limits.csv` now holds the same values as JMP would write.", found)


def told(tmp_path, answer, files=("limits.py",), **more):
    f = facts.gather(tmp_path, [], [], []) | {"files": [{"path": p, "created": True, "deleted": False, "added": 9, "removed": 0} for p in files], "jsl": look(tmp_path)} | more
    return facts.report(answer, f)


def test_the_answer_as_the_person_reads_it(tmp_path):
    out = told(tmp_path, "`limits.py` writes film_limits.csv with 24 rows, and the numbers match JMP.")
    assert out.index("JMP script: 2 of 4") < out.index("`limits.py` writes film_limits.csv with 24 rows.")
    assert f"Removed claim \"the numbers match JMP.\": {jslpy.NO_MATCH}" in out
    out = told(tmp_path, "It was not compared with JMP (nobody can run it), but a table JMP saved would show these same rows and values.")
    assert "It was not compared with JMP (nobody can run it).\n" in out and out.count("a table JMP") == 1  # only where it says what was removed
    assert "JMP script" not in told(tmp_path, "limits.jsl saves two limits per tool.", files=())  # no Python came
    assert "JMP script" in told(tmp_path, "Here it is:\n```python\nprint(1)\n```", files=())
    assert "Does it give what JMP gives? Not compared with JMP." in told(tmp_path, "Does it give what JMP gives? Yes. It ran.")
    same = "The numbers match JMP."
    assert same in told(tmp_path, same, jsl=None) and "JMP script" not in told(tmp_path, same, jsl=None)


def test_every_worker_of_the_request_gets_the_rows_and_without_the_switch_none(tmp_path, monkeypatch):
    look(tmp_path)
    briefs = []

    class Worker:
        def __init__(self, *_, **__):
            pass

        def run(self, brief, images=None):
            briefs.append(brief)
            return "done"
    say = {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}
    o = orchestrator.Orchestrator(tmp_path, "m", worker_factory=Worker, chat_fn=lambda *_: say)
    ask = "I need a python version of limits.jsl"
    monkeypatch.delenv("MENTAT_JSLPY", raising=False)
    o.run(ask)
    assert o.jsl is None and "JMP" not in briefs[-1] and not orchestrator._needs_dispatch(ask, "Here you go")
    monkeypatch.setenv("MENTAT_JSLPY", "1")
    o.run(ask)
    assert o.jsl.check == 2 and "Where JSL and pandas give different numbers" in briefs[-1] and orchestrator._needs_dispatch(ask, "Here you go")
    o._run_worker("one step of a plan", kind="retry")
    assert briefs[-1].startswith("one step of a plan") and briefs[-1].count("Where JSL") == 1
    o.run("fix limits.jsl")
    assert o.jsl is None and "Where JSL" not in briefs[-1].split("Original request")[-1]


def test_the_paired_runs_requests_start_it_or_not(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    plan = runpy.run_path("bench/ladder/jsl-python.py")
    for task in (*plan["TRAPS"], *plan["OTHERS"]):
        assert look(tmp_path, task, plan["ASK"]).asks is False and look(tmp_path, task, plan["ASK"] + plan["SAME"]).asks
        text = (ROOT / f"bench/jsl/{task}.jsl").read_text()
        empty = tmp_path / "empty"
        empty.mkdir(exist_ok=True)
        assert jslpy.look(plan["PASTE"].format(task, text), empty).all == look(tmp_path, task).all
    (tmp_path / "parts.csv").write_text("part\n")
    assert not [k for k, ask in plan["WRONG"].items() if jslpy.wanted(ask)]


def test_odd_scripts_and_long_messages_dont_hang_or_crash(tmp_path):
    for text in ("convert this jsl to python: " + "a " * 200_000, "turn jmp " * 20_000, "convert jsl to python\n" + "(" * 5000, "convert jsl to python\n```\n" + "a << b;\n" * 20_000 + "```"):
        jslpy.look(text, tmp_path)
    assert not re.search("JMP", str(jslpy.claims("match " * 20_000 + "JMP would", jslpy.Look())))
