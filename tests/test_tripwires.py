"""Reviewer tripwires (#296): fact packets, the batched yes/no prompt, the watchdog decision, the agent hook
(off by default), the code-only diff checks, and the offline dataset/scoring helpers."""
import json
import random
import sys
from pathlib import Path

import pytest

from mentat import agent, llm, ollama, reviewer, tripwires as tw
from test_agent import FakeUI
from test_switches import _call, _run

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
import tripwire_data as td  # noqa: E402
import tripwire_score as ts  # noqa: E402


def _msgs(calls: list[tuple[str, dict, str]]) -> list[dict]:
    out = []
    for name, args, result in calls:
        out.append(_call(name, **args))
        out.append({"role": "tool", "tool_name": name, "content": result})
    return out


def test_steps_pair_calls_with_results_and_mark_edits_and_tests():
    steps = tw.steps_from_messages(_msgs([
        ("read_file", {"path": "a.py"}, "1 x = 1"),
        ("replace_in_file", {"path": "a.py", "old": "1", "new": "2"}, "updated a.py"),
        ("run_command", {"command": "uv run pytest -q tests/test_a.py"}, "exit code 1\nFAILED"),
        ("write_file", {"path": "b.py", "content": "x"}, "error: refused"),
    ]))
    assert [s.tool for s in steps] == ["read_file", "replace_in_file", "run_command", "write_file"]
    assert steps[1].edit and steps[1].ok and steps[2].test and not steps[2].ok and not steps[3].ok


def test_steps_from_bench_events():
    ev = [{"type": "tool_start", "name": "read_file", "detail": "a.py"},
          {"type": "tool_end", "name": "read_file", "status": "ok", "detail": "1 x"},
          {"type": "tool_start", "name": "review", "detail": "m"},
          {"type": "tool_start", "name": "run_command", "detail": "pytest -q"},
          {"type": "tool_end", "name": "run_command", "status": "failed", "detail": "exit code 1"}]
    steps = tw.steps_from_events(ev)
    assert [(s.tool, s.ok) for s in steps] == [("read_file", True), ("run_command", False)]


def _reads(n: int, path: str = "src/x.py") -> list:
    return tw.steps_from_messages(_msgs([("read_file", {"path": path}, "1 x")] * n))


def test_facts_count_calls_since_edit_and_repeats():
    f = tw.facts("fix bench/selfhost/tasks.py and .github/workflows/ci.yml", _reads(20))
    assert f["calls"] == 20 and f["calls_since_edit"] == 20 and f["edits_ok"] == 0
    assert f["window_repeats"] == 14 and f["most_read"] == ("src/x.py", 20)
    assert f["named_files"] == [".github/workflows/ci.yml", "bench/selfhost/tasks.py"]
    text = tw.render(f)
    assert text.startswith("REQUEST: fix") and "Calls since the last saved edit: 20" in text


def test_code_decides_progress_without_the_model():
    edit = tw.steps_from_messages(_msgs([("write_file", {"path": "a.py", "content": "x"}, "created a.py")]))
    test_step = tw.steps_from_messages(_msgs([("run_command", {"command": "pytest tests/test_a.py"}, "exit code 0")]))
    assert tw.code_watch(tw.facts("t", _reads(14) + edit)) == "progressing"
    assert tw.code_watch(tw.facts("t", edit + _reads(20) + test_step)) == "progressing"  # #537: testing own edits
    assert tw.code_watch(tw.facts("t", _reads(10))) == "progressing"   # too few calls to judge
    assert tw.code_watch(tw.facts("t", _reads(15))) == "ask"


def test_watchdog_never_stops_after_edits_are_saved():
    edit = tw.steps_from_messages(_msgs([("write_file", {"path": "a.py", "content": "x"}, "created a.py")]))
    f = tw.facts("fix a.py", edit + _reads(35))
    wd = tw.Watchdog()
    kind1, text1 = wd.step(f, lambda p, q: '{"1": "yes", "2": "yes", "3": "no"}')
    kind2, text2 = wd.step(f, lambda p, q: '{"1": "yes", "2": "yes", "3": "no"}')
    assert kind1 == "note" and kind2 == "note"
    assert "already saved" in text1 and "stops and asks" not in text1 and "stops and asks" not in text2


@pytest.mark.parametrize("text,want", [
    ('{"1": "yes", "2": "no", "3": "No"}', [True, False, False]),
    ('<think>hm</think>{"1": "no"}', [False, None, None]),
    ("1. yes\n2: no\n3) yes", [True, False, True]),
    ("I think it is circling", [None, None, None]),
])
def test_parse_answers(text, want):
    assert tw.parse_answers(text, 3) == want


def test_prompt_puts_the_packet_before_numbered_questions():
    p = tw.prompt("PACKET", ["a?", "b?"])
    assert p.index("PACKET") < p.index("1. a?") < p.index("2. b?") and '"2": "yes" or "no"' in p


def test_watchdog_notes_then_stops_and_fails_open():
    f = tw.facts("fix src/x.py", _reads(30))
    wd = tw.Watchdog()
    kind, text = wd.step(f, lambda p, q: '{"1": "yes", "2": "yes", "3": "no"}')
    assert kind == "note" and "make the edit now" in text and text.startswith(tw.NOTE)
    kind, text = wd.step(f, lambda p, q: '{"1": "yes", "2": "no", "3": "no"}')
    assert kind == "stop" and text.startswith("Stopped:")

    def boom(p, q):
        raise TimeoutError("slow")
    wd2 = tw.Watchdog()
    assert wd2.step(f, boom) == ("", "") and wd2.trips == 0
    assert wd2.step(f, lambda p, q: "no idea") == ("", "")   # unclear answer: never a trip


def test_watchdog_never_asks_when_code_sees_progress():
    edit = tw.steps_from_messages(_msgs([("write_file", {"path": "a.py", "content": "x"}, "created a.py")]))

    def never(p, q):
        raise AssertionError("asked")
    assert tw.Watchdog().step(tw.facts("t", _reads(20) + edit), never) == ("", "")


def test_off_by_default_never_calls_a_model(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_TRIPWIRES", raising=False)
    monkeypatch.setattr(tw, "ask_yes_no", lambda *a, **k: pytest.fail("asked a model with the switch off"))
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    calls = [_call("list_files", path=str(i)) for i in range(31)]
    out, _ = _run(a, calls + [{"role": "assistant", "content": "done"}])
    assert out == "done"


def test_switch_on_trips_twice_and_stops_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_TRIPWIRES", "1")
    monkeypatch.setattr(agent.ollama, "local_models", lambda: ["gemma4:12b", "nemotron-3-nano:4b"])
    asked = []

    def fake(api, model, packet, questions, timeout=60, num_ctx=None):
        asked.append((model, packet))
        return '{"1": "yes", "2": "no", "3": "no"}', {}
    monkeypatch.setattr(tw, "ask_yes_no", fake)
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    calls = [_call("list_files", path=str(i)) for i in range(60)]
    out, _ = _run(a, calls + [{"role": "assistant", "content": "done"}], task="fix src/x.py")
    assert out.startswith("Stopped: the watchdog")
    # call 15: no repeats and < 30 calls, so code's floor holds the model's yes back; 30 and 45 trip
    assert [m for m, _ in asked] == ["nemotron-3-nano:4b"] * 3 and "REQUEST: fix src/x.py" in asked[0][1]
    notes = [m["content"] for m in a.messages if "Watchdog:" in str(m.get("content"))]
    assert len(notes) == 1 and "3-line plan" in notes[0] and "same reply" in notes[0]
    assert [t["status"] for t in a.timeline if t.get("tool") == "tripwire"] == ["asked", "tripped", "tripped"]


def test_shadow_mode_logs_but_never_acts(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_TRIPWIRES", "shadow")
    monkeypatch.setattr(agent.ollama, "local_models", lambda: ["gemma4:12b", "nemotron-3-nano:4b"])
    monkeypatch.setattr(tw, "ask_yes_no", lambda *a, **k: ('{"1": "yes", "2": "no", "3": "no"}', {}))
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    calls = [_call("list_files", path=str(i)) for i in range(60)]
    out, _ = _run(a, calls + [{"role": "assistant", "content": "done"}])
    assert out == "done" and not any("Watchdog:" in str(m.get("content")) for m in a.messages)
    assert [t["status"] for t in a.timeline if t.get("tool") == "tripwire"].count("tripped") == 3


def test_watchdog_counts_survive_compaction(tmp_path, monkeypatch):
    """The packet comes from the watchdog's own step log, not from messages compaction can wipe."""
    monkeypatch.setenv("MENTAT_TRIPWIRES", "1")
    monkeypatch.setattr(agent.ollama, "local_models", lambda: ["gemma4:12b", "nemotron-3-nano:4b"])
    seen = []
    monkeypatch.setattr(tw, "ask_yes_no", lambda api, m, packet, q, timeout=60, num_ctx=None: (seen.append(packet) or "{}", {}))
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    a.plan, a._t0, a._task_idx, a.work_plan = False, 1.0, 0, None
    a.messages = [{"role": "user", "content": "fix src/x.py"}]
    for i in range(30):
        if i == 20:   # compact() runs at the top of a turn and leaves only the task
            a.messages = [{"role": "user", "content": "fix src/x.py (compacted)"}]
        a.messages += _msgs([("list_files", {"path": str(i)}, "a")])
        tw.between_steps(a, {}, "fix src/x.py", i + 1, 1, [])
    assert len(seen) == 2 and "TOOL CALLS SO FAR: 30." in seen[1]


def test_a_saved_edit_resets_the_trip_count():
    wd = tw.Watchdog()
    yes = lambda p, q: '{"1": "yes"}'  # noqa: E731
    assert wd.step(tw.facts("t", _reads(30)), yes)[0] == "note"
    edit = tw.steps_from_messages(_msgs([("write_file", {"path": "a.py", "content": "x"}, "created a.py")]))
    assert wd.step(tw.facts("t", _reads(30) + edit + _reads(30)), yes)[0] == "note"   # not a stop


def test_paging_through_a_file_is_not_a_repeat():
    pages = tw.steps_from_messages(_msgs([("read_file", {"path": "big.py", "start": i * 100 + 1, "end": i * 100 + 100},
                                           "x") for i in range(15)]))
    f = tw.facts("t", pages)
    assert f["window_repeats"] == 0 and f["most_read"] == ("big.py", 15)
    assert not tw.decide(f, [True]).trip     # the model's yes alone isn't enough


def test_ask_uses_the_reviewer_context_so_no_reload(monkeypatch):
    sent = {}

    def chat(payload, timeout, base=None):
        sent.update(payload)
        return {"message": {"content": '{"1": "no"}'}, "total_duration": 5}
    monkeypatch.setattr(llm, "chat", chat)
    raw, timing = tw.ask_yes_no("http://127.0.0.1:11434", "nemotron-3-nano:4b", "P", ["q?"])
    assert raw == '{"1": "no"}' and timing["total_duration"] == 5
    assert sent["options"]["num_ctx"] == ollama.chat_options(reviewer.REVIEW_CTX)["num_ctx"]
    assert sent["keep_alive"] == reviewer.REVIEW_KEEP_ALIVE and sent["format"] == "json" and sent["think"] is False


# ---------------------------------------------------------------- diff checks

def _diff(path: str, added: list[str], removed: list[str] = ()) -> str:
    body = "\n".join([f"-{x}" for x in removed] + [f"+{x}" for x in added])
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,{len(removed)} +1,{len(added)} @@\n{body}\n"


def test_diff_flags_catch_the_269_shape_and_leftovers():
    f = tw.diff_facts("change bench/selfhost/tasks.py", _diff("src/mentat/plan.py", ["x = 1"]) +
                      _diff("test_clone/a.py", ["y"]))
    assert {"named-file-untouched", "scratch-file"} <= set(tw.diff_flags(f))
    assert tw.diff_flags(tw.diff_facts("x", _diff("src/mentat/a.py", ["    print('here')"]))) == ["debug-left"]
    assert tw.diff_flags(tw.diff_facts("x", _diff("scripts/a.py", ["    print(f'{n} done')"]))) == []
    assert tw.diff_flags(tw.diff_facts("x", _diff("tests/test_a.py", ["def test_a():", "    f()"]))) == \
        ["test-without-assert"]
    assert tw.diff_flags(tw.diff_facts("x", _diff("tests/test_a.py", [], ["    assert f() == 1"]))) == \
        ["assert-weakened"]
    good = tw.diff_facts("fix .github/workflows/ci.yml", _diff(".github/workflows/ci.yml", ["  run: x"]))
    assert tw.diff_flags(good) == []


def _done_run(tmp_path, monkeypatch, mode_: str | None, task: str = "fix src/x.py"):
    if mode_ is None:
        monkeypatch.delenv("MENTAT_TRIPWIRES", raising=False)
    else:
        monkeypatch.setenv("MENTAT_TRIPWIRES", mode_)
    monkeypatch.setattr(tw, "ask_yes_no", lambda *a, **k: pytest.fail("the diff check asks no model"))
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    a.auto_checks, a.reviewer = False, "off"
    calls = [_call("write_file", path="src/x.py", content="def f():\n    print('debug here')\n    return 1\n"),
             {"role": "assistant", "content": "done"}, {"role": "assistant", "content": "done, kept on purpose"}]
    out, _ = _run(a, calls, task=task)
    notes = [m["content"] for m in a.messages if m.get("role") == "user" and "code checks of your diff" in str(m["content"])]
    return a, out, notes


def test_done_diff_check_sends_one_note_then_lets_done_through(tmp_path, monkeypatch):
    a, out, notes = _done_run(tmp_path, monkeypatch, "1", task="fix src/x.py and src/y.py")
    assert out == "done, kept on purpose" and len(notes) == 1
    assert "src/x.py: print('debug here')" in notes[0] and "remove it" in notes[0] and "assertion" not in notes[0]
    rec = [t for t in a.timeline if t.get("check") == "diff"]
    assert [r["status"] for r in rec] == ["tripped", "after"] and rec[0]["flags"] == ["debug-left"]
    assert rec[1]["flags"] == ["debug-left"] and a.trace.guards["tripwire_diff"] == 1


def test_named_file_untouched_is_logged_not_sent(tmp_path, monkeypatch):
    """5 of 6 false flags on merged PRs, and "do not touch X" reads as "change X": log only."""
    a, _out, notes = _done_run(tmp_path, monkeypatch, "1", task="change bench/selfhost/tasks.py")
    assert "bench/selfhost/tasks.py" not in notes[0]
    assert "named-file-untouched" in [t for t in a.timeline if t.get("check") == "diff"][0]["flags"]


def test_done_diff_check_sees_only_this_task_and_created_scratch(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_TRIPWIRES", "1")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "debug_toolbar.py").write_text("x = 1\n")
    a = agent.Agent(tmp_path, "gemma4:12b", FakeUI())
    a.auto_checks, a.reviewer = False, "off"
    _run(a, [_call("write_file", path="src/x.py", content="print('debug')\n"), {"role": "assistant", "content": "a"},
             {"role": "assistant", "content": "b"}])
    out, _ = _run(a, [_call("write_file", path="src/debug_toolbar.py", content="x = 2\n"),
                      _call("write_file", path="tmp/scratch.py", content="y = 1\n"),
                      {"role": "assistant", "content": "c"}, {"role": "assistant", "content": "d"}],
                  task="explain src/x.py, then bump the toolbar")
    notes = [m["content"] for m in a.messages[a._task_idx:] if "code checks of your diff" in str(m.get("content"))]
    # task 1's debug print is not this task's; the edited (not created) debug_toolbar.py is no scratch file
    assert out == "d" and len(notes) == 1 and "tmp/scratch.py" in notes[0] and "debug_toolbar" not in notes[0]
    assert "debug print" not in notes[0]


def test_done_diff_check_fails_open(tmp_path, monkeypatch):
    monkeypatch.setattr(tw, "diff_facts", lambda *a: 1 / 0)
    a, out, notes = _done_run(tmp_path, monkeypatch, "1")
    assert out == "done" and notes == []
    assert [t["status"] for t in a.timeline if t.get("check") == "diff"][0] == "error"


@pytest.mark.parametrize("mode_", [None, "shadow"])
def test_done_diff_check_off_and_shadow_send_nothing(tmp_path, monkeypatch, mode_):
    a, out, notes = _done_run(tmp_path, monkeypatch, mode_)
    assert out == "done" and notes == []
    rec = [t for t in a.timeline if t.get("check") == "diff"]
    assert (rec == []) if mode_ is None else ([r["status"] for r in rec] == ["tripped"] and rec[0]["mode"] == "shadow")


def test_red_green():
    t = lambda ok: tw.Step("run_command", "uv run pytest -q", ok)  # noqa: E731
    assert tw.red_green([]) is None
    assert tw.red_green([t(False), tw.Step("read_file", "a"), t(True)]) is True
    assert tw.red_green([t(True), t(False)]) is False and tw.red_green([t(True)]) is False


# ---------------------------------------------------------------- dataset + scoring

def test_split_is_by_group_and_fixed():
    assert td.side("issue-296") == td.side("issue-296")
    sides = {td.side(f"issue-{i}") for i in range(50)}
    assert sides == {"dev", "heldout"}
    assert td.group_of("Fix #296 now", "x") == "issue-296" and td.group_of("no number", "x").startswith("task-")


def test_weak_labels():
    reads = _reads(45)
    edit = tw.steps_from_messages(_msgs([("write_file", {"path": "a.py", "content": "x"}, "created a.py")]))
    assert td.weak_label(reads, 15) == "circling"                      # never edits again
    assert td.weak_label(reads[:20] + edit, 15) == "progressing"       # edits within the next 15
    assert td.weak_label(reads + edit, 15) == "unsure"                 # edits, but late


def test_mutations_make_well_formed_broken_diffs():
    good = (_diff("src/mentat/a.py", ["def f():", "    return 2"], ["def f():"]) +
            _diff("tests/test_a.py", ["def test_f():", "    assert f() == 2"]))
    muts = dict(td.mutations("fix src/mentat/a.py", good, random.Random(1)))
    assert set(muts) == {"wrong-file", "half-dropped", "debug-left", "assert-weakened"}
    assert "src/mentat/a.py" not in muts["wrong-file"] and "assert" not in muts["assert-weakened"]
    for d in muts.values():
        assert td._hunks(d) and d.startswith("diff --git")
    assert "named-file-untouched" in tw.diff_flags(tw.diff_facts("fix src/mentat/a.py", muts["wrong-file"]))


def test_wilson_and_the_heldout_guard(tmp_path):
    lo, hi = ts.wilson(13, 22)
    assert 0.38 < lo < 0.40 and 0.76 < hi < 0.78
    ts.guard_final(tmp_path, "dev", False, {})
    assert not (tmp_path / "heldout-scored.json").exists()
    ts.guard_final(tmp_path, "heldout", False, {"what": "watch"})
    with pytest.raises(SystemExit):
        ts.guard_final(tmp_path, "heldout", False, {"what": "watch"})
    ts.guard_final(tmp_path, "heldout", True, {"what": "watch"})
    assert [r["forced"] for r in json.loads((tmp_path / "heldout-scored.json").read_text())] == [False, True]


def test_session_files_are_cut_per_task(tmp_path):
    msgs = [{"role": "user", "content": "first #11"}] + _msgs([("read_file", {"path": "a"}, "x")] * 15) + \
        [{"role": "user", "content": "(Automatic note from mentat, not the person.) hi"},
         {"role": "user", "content": "second task"}] + _msgs([("read_file", {"path": "b"}, "x")] * 16)
    f = tmp_path / "s.json"
    f.write_text(json.dumps(msgs))
    ts_ = td.traces([f])
    assert [(t["task"], len(t["steps"])) for t in ts_] == [("first #11", 15), ("second task", 16)]
    assert ts_[0]["group"] == "issue-11"


def test_watch_dataset_and_code_only_score_end_to_end(tmp_path):
    log = tmp_path / "logs" / "w.json"
    log.parent.mkdir()
    msgs = _msgs([("read_file", {"path": "src/x.py"}, "1 x")] * 45)
    log.write_text(json.dumps({"brief": "fix #8 in src/x.py", "summary": "Stopped after 200 steps",
                               "messages": msgs, "actions": []}))
    out = tmp_path / "data"
    assert td.main(["watch", "--out", str(out), "--logs", str(log.parent)]) == 0
    rows = [json.loads(ln) for ln in (out / "watch.jsonl").read_text().splitlines()]
    assert len(rows) == 3 and {r["label"] for r in rows} == {"circling"} and rows[0]["group"] == "issue-8"
    split = rows[0]["split"]
    argv = ["watch", "--out", str(out)] + (["--final"] if split == "heldout" else [])
    assert ts.main(argv) == 0
    assert list((out / "results").glob("watch-*.md"))


def test_bench_runs_are_kept_out_and_events_get_their_request(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIPWIRE_NO_GH", "1")
    ev = [{"type": "tool_start", "name": "read_file", "detail": "a.py"},
          {"type": "tool_end", "name": "read_file", "status": "ok", "detail": "x"}] * 15
    run = tmp_path / "screen4-vast" / "md-fence"
    run.mkdir(parents=True)
    (run.parent / "summary.json").write_text('{"results": []}')
    (run / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    assert td._is_bench(run / "events.jsonl") and td.traces([tmp_path]) == []
    assert len(td.traces([tmp_path], include_bench=True)) == 1
    sf = tmp_path / "selffix-i212"
    sf.mkdir()
    (sf / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    (sf / "brief.txt").write_text("Fix the rail clip in src/x.py")
    t = td.traces([sf])
    assert t[0]["task"] == "Fix the rail clip in src/x.py" and t[0]["group"] == "issue-212"


@pytest.mark.parametrize("path,want", [("/h/.cache/mentat/selffix/i212b.jsonl", "issue-212"),
                                       ("/h/selffix/i10-run1.jsonl", "issue-10"), ("/h/selffix/i8.jsonl", "issue-8")])
def test_selffix_logs_map_to_their_issue(path, want):
    assert td.group_of(" " + path, path) == want


def test_assign_balances_rows_with_few_big_groups_and_never_moves_a_group():
    rows = [{"group": f"issue-{g}"} for g, n in ((212, 66), (10, 41), (122, 26), (9, 20), (161, 12), (5, 18))
            for _ in range(n)]
    split: dict = {}
    td.assign(rows, split)
    held = sum(r["split"] == "heldout" for r in rows) / len(rows)
    assert 0.2 <= held <= 0.45, held
    before = dict(split)
    more = rows + [{"group": "issue-999"} for _ in range(30)]
    td.assign(more, split)
    assert all(split[g] == s for g, s in before.items())
