"""No-progress guards (src/mentat/churn.py): repeated searches (#159) and re-reads of masked output (#160)."""
import json
import sys
from pathlib import Path

import pytest

from mentat import agent, churn, trace
from test_agent import FakeUI
from test_switches import _call, _run, _tool_results


def test_shell_searches_are_parsed():
    assert churn.shell_search('grep -n "_MULTIWORD" src/mentat/agent.py') == ("_MULTIWORD", "src/mentat/agent.py")
    assert churn.shell_search('grep -r "Always" .') == ("Always", ".")
    assert churn.shell_search("rg -n -g '*.py' remember src") == ("remember", "src")
    assert churn.shell_search("git grep -e foo") == ("foo", ".")
    assert churn.shell_search("find . -name '*.svg'") == ("*.svg", ".")
    assert churn.shell_search("git status") is None
    assert churn.shell_search("ls src") is None


def test_one_search_whatever_the_tool():
    k = churn.search_key
    same = {k("run_command", {"command": 'grep -n "_MULTIWORD" src/mentat/agent.py'}),
            k("run_command", {"command": "grep -rn _MULTIWORD ./src/mentat/agent.py"}),
            k("search", {"pattern": r"_MULTIWORD\s*=\s*\[", "path": "src/mentat/agent.py"})}
    assert len(same) == 1
    assert k("run_command", {"command": 'grep -r "Always" .'}) == k("search", {"pattern": "always"})
    assert k("run_command", {"command": "grep Always a.js"}) != k("run_command", {"command": "grep Always b.js"})
    assert k("read_file", {"path": "x"}) == "" and k("search", {"path": "src/mentat/agent.py"}) == "?"


def test_third_same_search_gets_the_first_result_back():
    g = churn.SearchGuard()
    args = {"command": 'grep -n "_MULTIWORD" src/mentat/agent.py'}
    for step in (1, 2):
        assert g.check("run_command", args, 0) == ""
        g.record("run_command", args, "812:_MULTIWORD = [", 0, step)
    note = g.check("search", {"pattern": "_MULTIWORD", "path": "src/mentat/agent.py"}, 0)
    assert "twice" in note and "812:_MULTIWORD = [" in note and "step 1" in note
    assert g.check("run_command", args, 0) == note   # stable text, so the loop guard can see the repeat
    assert g.check("run_command", args, 1) == ""     # an edit starts the count again


def test_search_budget_nudges_then_stops():
    g = churn.SearchGuard()
    verdicts = []
    for i in range(2 * g.BUDGET):
        g.record("search", {"pattern": f"name{i}"}, "(no matches)", 0, i)
        verdicts.append(g.verdict())
    assert verdicts.index("nudge") == g.BUDGET - 1 and verdicts[-1] == "stop" and verdicts.count("nudge") == 1
    g.record("search", {"pattern": "after edit"}, "", 1, 99)
    assert g.verdict() == "" and g.count == 1


def test_shell_grep_tip_after_a_few():
    g = churn.SearchGuard()
    tips = [g.record("run_command", {"command": f"grep -n w{i} a.py"}, "", 0, i) for i in range(4)]
    assert tips[:2] == ["", ""] and "search(pattern, path)" in tips[3]


def test_skeleton_keeps_lines_and_definitions():
    out = "  2860     def handle(self):\n  2861         x = 1\n  2862 class TerminalUI:\n  2879     pass"
    sk = churn.skeleton(out)
    assert sk.startswith("lines 2860-2879") and "2862: class TerminalUI:" in sk and "2860: def handle" in sk
    assert churn.skeleton("error: no such file") == ""


def _numbered(a, b):
    return "\n".join(f"{n:6} line {n}" for n in range(a, b + 1))


def test_third_read_of_same_lines_gets_a_note_then_goes_through(tmp_path):
    f = tmp_path / "agent.py"
    f.write_text("v1")
    r = churn.RereadGuard()
    for a, b in ((2870, 2890), (2880, 2885)):
        args = {"path": "agent.py", "start": a, "end": b}
        assert r.check(args, f) == ""
        r.record(args, f, _numbered(a, b))
    args = {"path": "agent.py", "start": 2880, "end": 2882}
    note = r.check(args, f)
    assert note.startswith("NOT READ") and "lines 2880-2882" in note and "lines 2870-2890" in note
    assert r.check(args, f) == ""                                         # asked again right away: allowed
    assert r.check({"path": "agent.py", "start": 100, "end": 140}, f) == ""   # new lines: fine
    f.write_text("v2")                                                    # an edit: everything is new again
    assert r.check({"path": "agent.py", "start": 2880, "end": 2885}, f) == ""


def test_open_ended_reads_are_left_to_the_read_budget(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x")
    r = churn.RereadGuard()
    for _ in range(4):
        r.record({"path": "a.py"}, f, _numbered(1, 50))
    assert r.check({"path": "a.py"}, f) == ""


def test_agent_stops_a_search_storm(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI())
    calls = [_call("search", pattern=f"thing{i}") for i in range(2 * churn.SearchGuard.BUDGET + 5)]
    out, _ = _run(a, calls + [{"role": "assistant", "content": "never reached"}])
    assert out.startswith("Stopped: mentat ran 40 searches since its last edit")
    assert any("Stop searching" in str(m.get("content")) for m in a.messages if m.get("role") == "user")


def test_agent_answers_a_repeated_search_without_running_it(tmp_path):
    (tmp_path / "a.py").write_text("ALLOW = []\n")
    a = agent.Agent(tmp_path, "m", FakeUI())
    _run(a, [_call("search", pattern="ALLOW", path="a.py"), _call("search", pattern=r"ALLOW\s*=", path="a.py"),
             _call("search", pattern="ALLOW", path="a.py"), {"role": "assistant", "content": "done"}])
    res = _tool_results(a)
    assert "a.py:1" in res[0] or "1:" in res[0]
    assert "already searched for allow in a.py twice" in res[2]


def test_agent_masks_a_read_with_its_skeleton(tmp_path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.context = 2048
    big = "\n".join(f"{n:6}     def f{n}(self):" for n in range(1, 400))
    a.messages = [{"role": "system", "content": "s"}, {"role": "tool", "tool_name": "read_file", "content": big}] + \
        [{"role": "user", "content": "x"}] * 6
    a.trim()
    assert "it showed: lines 1-399 with 1: def f1(self):" in a.messages[1]["content"]


def test_search_without_pattern_points_to_outline(tmp_path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    assert "outline(path)" in a.call("search", {"path": "a.py"})


def test_grep_after_a_few_searches_runs_and_reads_as_passed(tmp_path):
    """#316: the 3rd shell search ran, but its tip came first, so it read (and was logged) as a failed command."""
    (tmp_path / "a.py").write_text("attribution = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI())
    calls = [_call("run_command", command=f"grep -rn w{i} .") for i in range(2)]
    calls += [_call("run_command", command="grep -rn attribution a.py"), {"role": "assistant", "content": "done"}]
    _run(a, calls)
    res = _tool_results(a)[2]
    assert res.startswith("exit code 0"), res
    assert "attribution = 1" in res and res.rstrip().endswith("search(pattern, path))")


def test_with_tip_goes_after():
    assert agent.with_tip("exit code 0\nx\n", "(tip: y)\n") == "exit code 0\nx\n(tip: y)"
    assert agent.with_tip("exit code 0\nx\n", "") == "exit code 0\nx\n"


def test_scope_guard_notes_edits_outside_the_named_files():
    g = churn.ScopeGuard("Fix #269: the prompt in bench/selfhost/tasks.py asks for the wrong colour.")
    assert g.check("bench/selfhost/tasks.py") == "" and g.check("./bench/selfhost/tasks.py") == ""
    note = g.check("src/mentat/plan.py")
    assert "names bench/selfhost/tasks.py" in note and "src/mentat/plan.py" in note
    assert g.check("src/mentat/plan.py") == ""  # once per file
    assert churn.ScopeGuard("make the dots amber").check("src/x.py") == ""  # no files named: no note


def test_agent_adds_the_scope_note_to_an_edit_result(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "b.py").write_text("y = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI())
    _run(a, [_call("write_file", path="a.py", content="x = 2\n"), {"role": "assistant", "content": "done"}],
         task="change pkg/b.py so y is 2")
    res = _tool_results(a)[0]
    assert "doesn't name" in res and "a.py" in res


def test_scope_guard_is_silent_on_a_file_that_the_request_names_without_its_folder():
    g = churn.ScopeGuard("Read data/lots.csv, write analyze.py with tests in test_analyze.py, and put the answer in report.md.")
    assert not any(g.check(p) for p in ("analyze.py", "out/report.md", "./test_analyze.py"))
    assert "extra.py" in g.check("extra.py")


def _entry(cmd, out):
    return agent.action_entry("run_command", {"command": cmd}, out)


def _edit(path, how="updated"):
    return agent.action_entry("write_file", {"path": path}, f"{how} {path}")


RED = _entry("python3 -m unittest 2>&1 | tail -5", "exit code 0\nFAILED (failures=7, errors=4)")


def _still(*entries, path=lambda name: Path("/nowhere") / name):
    g = churn.StillGuard("Write report.md", path)
    for e in entries:
        g.record(e)
    def replies(n):
        out = []
        for _ in range(n):
            g.here = True
            out.append(g.verdict())
        return out
    return g, replies


def test_red_tests_and_no_edit_stop_the_run():
    # Dec 28: 7 failures and 4 errors, then 93 minutes of reading and scratch files.
    g, replies = _still(_edit("analyze.py", "created"), _edit("test_analyze.py", "created"), RED)
    said = replies(20)
    g.record(_edit("_gt.py", "created"))       # a scratch file is no progress, nor is the same red again
    g.record(_edit("_gt.py"))
    g.record(_entry("python3 -m unittest test_analyze.T.test_one", "exit code 0\n1 passed in 0.1s"))
    g.record(RED)
    said += replies(20)
    assert said.index("nudge") == g.NOTE - 1 and said.index("stop") == g.STOP - 1
    assert "failures=7" in g.text(churn.STILL_STOP) and "{" not in g.text(churn.STILL_NOTE)


@pytest.mark.parametrize("progress", [
    _edit("test_analyze.py"), _edit("./analyze.py"), _edit("report.md", "created"), _entry("python3 -m unittest | tail", "exit code 0\nFAILED (failures=6, errors=4)"),
    _entry("python3 -m unittest", "exit code 0\nRan 11 tests in 0.1s\n\nOK")])
def test_progress_starts_the_count_again(progress):
    g, replies = _still(_edit("analyze.py", "created"), _edit("test_analyze.py", "created"), RED)
    replies(30)
    g.record(progress)
    assert set(replies(20)) == {""}


def test_reading_without_red_tests_or_before_the_first_edit_is_not_stopped():
    assert set(_still(_edit("a.py"))[1](60)) == {""}
    assert set(_still(RED)[1](60)) == {""}
    lint = _entry("ruff check .", "FAILED (exit code 1)\nFound 3 errors.")
    assert set(_still(_edit("a.py"), lint)[1](60)) == {""}


def test_a_file_that_a_command_changes_is_progress_and_remote_work_is_not_counted(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x = 1")
    g, replies = _still(_edit("a.py"), RED, path=tmp_path.joinpath)
    replies(30)
    f.write_text("x = 1 + 1")    # sed, a script, git
    assert set(replies(20)) == {""}
    for _ in range(60):
        g.record(None, "remote_exec")
        assert g.verdict() == ""


def test_a_run_with_red_tests_and_no_edit_is_asked_once_then_stopped(tmp_path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.ws.run_command = lambda command, *_a, **_k: "exit code 0\nFAILED (failures=7, errors=4)" if "unittest" in command else f"exit code 0\n{command}"
    looks = [_call("run_command", command=f"sed -n {i}p a.py") for i in range(60)]
    out, seen = _run(a, [_call("write_file", path="a.py", content="x = 1\n"), _call("run_command", command="python3 -m unittest | tail -3"), *looks])
    assert out.startswith("Stopped: the tests kept failing") and trace.end_of(out) == a.trace.record["end"] == "still_stop"
    assert len(seen) == 2 + churn.StillGuard.STOP - 1     # the reply that ran the tests counts as the first
    assert sum("have failed for" in str(m.get("content")) for m in a.messages) == 1


def test_the_replay_of_saved_runs_finds_the_stop(tmp_path, capsys):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "selfhost"))
    import still_replay
    red = {"kind": "command", "what": "python3 -m unittest | tail -5", "status": "ok", "check": "python3 -m unittest", "result": "FAILED (failures=7, errors=4)"}
    steps = [("write_file", _edit("a.py", "created")), ("run_command", red)] + [("read_file", None)] * 60
    log = {"brief": "do it", "summary": "Done.", "actions": [a for _, a in steps if a], "timeline": [{"tool": t} for t, _ in steps]}
    (tmp_path / "s.workers").mkdir()
    (tmp_path / "s.workers" / "1.json").write_text(json.dumps(log))
    assert still_replay.replay(log)["stop"] == 41
    still_replay.main([str(tmp_path)])
    assert "1 runs, 1 finished ones stopped" in capsys.readouterr().out
