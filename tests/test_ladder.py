"""bench/selfhost/ladder.py: a decision test runs, stops and gives its verdict without anyone watching."""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
import ladder

# Dec 23, "low" against "medium", tokens of the first reply. By hand the verdict was: low is out, on the last pair.
LOW = {"pr143": (917, 2875), "pr146": (327, 947), "pr201": (208, 477), "pr204": (154, 885), "pr206": (634, 521), "pr210": (597, 2446),
       "pr250": (1008, 751), "pr257": (286, 729), "pr261": (789, 2189), "pr264": (788, 778), "pr326": (580, 964), "pr342": (856, 633)}
HEAD = '"""\nQuestion: does it help?\nBar: 1 of 1\nBaseline: today\nCode: 9a297461\n"""\n'  # no plan starts without these
LOW_PLAN = f"""
ARMS = {{"low": {{"MENTAT_EFFORT": "low"}}, "medium": {{"MENTAT_EFFORT": "medium"}}}}
HOURS = 1
TASKS = {list(LOW)}
def step(rows):
    got = {{(r["arm"], r["task"]): r["tokens"] for r in rows}}
    longer = 0
    for t in TASKS:
        for arm in ARMS:
            if (arm, t) not in got: return arm, t, 42
        longer += got["low", t] >= got["medium", t]
        if longer == 4: return "low is out"
    return "low goes on"
"""
PAIR_PLAN = HEAD + """
ARMS = {"today": {}, "medium": {"MENTAT_EFFORT": "medium"}}
HOURS = 1
def check(): pass
def step(rows):
    for arm in ARMS:
        if not any(r["arm"] == arm for r in rows): return arm, "pr230", 42
    return "both ran"
"""


@pytest.fixture(autouse=True)
def _commit(monkeypatch):
    monkeypatch.setattr(ladder, "commit_now", lambda: "abc123")


def _saved(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "saved.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def _row(arm, task="pr230", tok_s=60.0, end="done", **more):
    return {"arm": arm, "task": task, "seed": 42, "end": end, "tok_s": tok_s, **more}


def _go(tmp_path: Path, plan: str, rows: list[dict]) -> dict:
    (tmp_path / "plan.py").write_text(plan)
    ladder.main([str(tmp_path / "plan.py"), "--out", str(tmp_path / "out"), "--replay", str(_saved(tmp_path, rows))])
    return json.loads((tmp_path / "out" / "verdict.json").read_text())


def test_replay_of_low_against_medium_gives_the_verdict_reached_by_hand(tmp_path):
    rows = [_row(arm, t, tokens=n) for t, pair in LOW.items() for arm, n in zip(("low", "medium"), pair, strict=True)]
    v = _go(tmp_path, LOW_PLAN, rows)
    assert (v["verdict"], v["decided"], v["runs"]) == ("low is out", True, 24)


def test_an_unfair_pair_runs_again_once_both_arms_then_there_is_no_verdict(tmp_path):
    slow, fast = _row("today", tok_s=50, end="timeout"), _row("medium", tok_s=60)
    [(tmp_path / d).mkdir() for d in "ab"]
    v = _go(tmp_path / "a", PAIR_PLAN, [slow, fast, _row("today", tok_s=58), fast])
    assert (v["verdict"], v["runs"]) == ("both ran", 2)
    assert "void, runs 1 and 2: 50 and 60 tokens/s" in (tmp_path / "a/out/verdict.md").read_text()
    v = _go(tmp_path / "b", PAIR_PLAN, [slow, fast, slow, fast])
    assert not v["decided"] and "twice" in v["verdict"]


@pytest.mark.parametrize(("rows", "decided", "text"), [
    ([_row("today", end="crash"), _row("today"), _row("medium")], True, "both ran"),
    ([_row("today", end="crash"), _row("today", end="hang")], False, "2 of 2 runs failed"),
    ([_row("today", env={}), _row("medium", env={})], False, "isn't applied"),
    ([_row("today", env={"MENTAT_EFFORT": "medium"})], False, "isn't applied"),
    ([_row("today", env={"MENTAT_EFFORT": "0"}), _row("medium", env={"MENTAT_EFFORT": "medium"})], True, "both ran"),
])
def test_failed_runs_never_count_and_a_missing_setting_ends_it(tmp_path, rows, decided, text):
    v = _go(tmp_path, PAIR_PLAN, rows)
    assert v["decided"] is decided and text in v["verdict"]


def test_a_lucky_draft_does_not_make_a_pair_unfair(tmp_path):
    [(tmp_path / d).mkdir() for d in "ab"]
    v = _go(tmp_path / "a", PAIR_PLAN, [_row("today", tok_s=43, pace=11.2), _row("medium", tok_s=88, pace=11.4)])
    assert (v["verdict"], v["runs"]) == ("both ran", 2)
    assert not _go(tmp_path / "b", PAIR_PLAN, [_row("today", pace=8), _row("medium", pace=11.4)] * 2)["decided"]


def test_it_goes_on_after_a_crash_and_refuses_a_changed_rule(tmp_path):
    out, plan = tmp_path / "out", tmp_path / "plan.py"
    plan.write_text(PAIR_PLAN + "\ndef run(arm, task, seed, env, folder):\n"
                    "    if arm == 'medium' and not (folder.parent / 'again').exists(): raise KeyboardInterrupt\n"
                    "    return {'end': 'done', 'env': env, 'tok_s': 60}\n")
    with pytest.raises(KeyboardInterrupt):
        ladder.main([str(plan), "--out", str(out)])
    with (out / "rows.jsonl").open("a") as f:
        f.write('{"n": 2, "arm": "med')  # cut off
    (out / "again").touch()
    assert ladder.main([str(plan), "--out", str(out)]) == 0
    assert [ladder.key(r) for r in ladder.read_rows(out / "rows.jsonl")] == [("today", "pr230", 42), ("medium", "pr230", 42)]
    (out / "verdict.json").unlink()
    plan.write_text(plan.read_text() + "# easier\n")
    with pytest.raises(SystemExit, match="plan_sha256 changed"):
        ladder.main([str(plan), "--out", str(out)])


def test_a_run_py_task_gets_only_its_arms_settings(tmp_path, monkeypatch):
    (tmp_path / "run.py").write_text(
        "import json, os, sys, pathlib\nenv = {k: v for k, v in os.environ.items() if k.startswith('MENTAT_')}\n"
        "r = {'id': 'pr230', 'end': 'done', 'pass': True, 'category': 'pass', 'wall_s': 5,\n"
        "     'traces': [{'eval_tokens': [100, None, 20], 'eval_ms': [1000, None, 1000]}]}\n"
        "pathlib.Path(sys.argv[-1], 'summary.json').write_text(json.dumps({'results': [r], 'env': env, 'harness': 'abc'}))\n")
    (tmp_path / "probe.py").write_text("import sys\nprint(f'{sys.argv[1]}: prompt eval rate 900.0 tokens/s, eval rate 60.5 tokens/s, drafted 4/5 accepted, pace 11.20 rounds/s')\n")
    monkeypatch.setattr(ladder, "HERE", tmp_path)
    monkeypatch.setattr(ladder, "PROBE", tmp_path / "probe.py")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MENTAT_REPO_MAP", "1")
    (tmp_path / "plan.py").write_text(PAIR_PLAN + "ARGS = ['--prs']\nMODEL = 'm:1b'\n")
    assert ladder.main([str(tmp_path / "plan.py"), "--out", str(tmp_path / "out")]) == 0
    today, medium = ladder.read_rows(tmp_path / "out/rows.jsonl")
    assert today["env"] == {"MENTAT_SEED": "42"} and medium["env"] == {"MENTAT_EFFORT": "medium", "MENTAT_SEED": "42"}
    assert (today["tokens"], today["tok_s"], today["pace"], today["pass"]) == (120, 60.5, 11.2, True)


@pytest.mark.parametrize(("body", "text"), [
    ("def step(rows): return None", "the plan failed"),
    ("def step(rows): return ['today', 'pr230', '42']", "asks again"),
    ("def check(): raise ValueError('same prompt')\ndef step(rows): return 'x'", "same prompt"),
    ("def step(rows): return 'x' if rows else ('today', 'pr230', 42)\ndef run(*a): return {'end': 'done', 'commit': 'def'}", "code changed"),
])
def test_a_wrong_plan_or_a_moved_checkout_gives_no_verdict(tmp_path, body, text):
    run = "def check(): pass\ndef run(*a): return {'end': 'done'}\n"
    (tmp_path / "plan.py").write_text(HEAD + f"ARMS = {{'today': {{}}}}\nHOURS = 1\n{run}{body}\n")
    assert ladder.main([str(tmp_path / "plan.py"), "--out", str(tmp_path / "out")]) == 1
    assert text in json.loads((tmp_path / "out/verdict.json").read_text())["verdict"]


def test_stopping_it_stops_the_run_too(tmp_path):
    (tmp_path / "run.py").write_text("import os, pathlib as p, sys, time\np.Path(sys.argv[-1], 'pid').write_text(f'{os.getpid()} ')\ntime.sleep(60)")
    (tmp_path / "plan.py").write_text(PAIR_PLAN + "ARGS = []\nMODEL = 'm:1b'\n")
    code = (f"import sys, pathlib; sys.path.insert(0, {str(Path(ladder.__file__).parent)!r}); import ladder; "
            f"ladder.HERE = pathlib.Path({str(tmp_path)!r}); ladder.commit_now = lambda: 'abc'; ladder.PROBE = '/dev/null'; "
            f"ladder.main([{str(tmp_path / 'plan.py')!r}, '--out', {str(tmp_path / 'out')!r}])")
    p = subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "HOME": str(tmp_path)})
    pid, end = tmp_path / "out/001-today-pr230-42/pid", time.time() + 20
    while not (pid.exists() and pid.read_text()) and time.time() < end:
        time.sleep(0.05)
    p.send_signal(signal.SIGTERM)
    assert p.wait(10) == 143 and not (tmp_path / "out/verdict.json").exists()
    with pytest.raises(ProcessLookupError):
        while time.time() < end:
            os.kill(int(pid.read_text()), 0)
            time.sleep(0.05)


@pytest.mark.parametrize(("old", "new", "gone"), [
    ("", "", ""), ("Question", "**Question", ""), ("does it help?", "", "Question"), ("1 of 1", "most of them", "Bar"), ("Baseline", "Compared", "Baseline"),
    ("9a297461", "main", "Code"), ('"""\n', "", "isn't Python"), ('"""\nQ', 'X = """\nQ', "Question, Bar, Baseline, Code")])
def test_a_plan_without_its_four_lines_does_not_start(tmp_path, old, new, gone):
    (plan := tmp_path / "plan.py").write_text((HEAD.replace(old, new, 1) if old else HEAD) + "HOURS = 1\n")
    if not gone:
        assert ladder.main([str(plan), "--lines"]) == 0
        return
    for more in (["--lines"], ["--out", str(tmp_path / "out")]):
        with pytest.raises(SystemExit) as e:
            ladder.main([str(plan), *more])
        assert gone in str(e.value)
    assert not (tmp_path / "out").exists()


def test_one_pair_per_card_adds_up_to_the_same_verdict(tmp_path):
    plan = tmp_path / "plan.py"
    plan.write_text(PAIR_PLAN.replace('"pr230", 42', '"pr230", 42 + (len(rows) > 1)').replace("arm for r in rows)", "arm for r in rows[2 * (len(rows) > 1):])")
                    + "\ndef run(arm, task, seed, env, folder):\n    return {'end': 'done', 'env': env, 'tok_s': 60, 'pass': arm == 'medium'}\n")
    for seed in ("42", "43"):
        assert ladder.main([str(plan), "--out", str(tmp_path / seed), "--pair", f"pr230-{seed}"]) == 0
        said = json.loads((tmp_path / seed / "verdict.json").read_text())
        assert (said["verdict"], said["runs"], said["pair"]) == ("Pair done: today fail, medium pass", 2, f"pr230-{seed}")
    assert {ladder.one_pair(argparse.Namespace(ARMS={"a": 1, "b": 2}), f"pr{n}-42")([])[0] for n in (201, 203, 205, 210)} == {"a", "b"}  # they take turns
    only = ladder.one_pair(argparse.Namespace(ARMS={"result-hidden": {}}), "t20-42")  # a sealed task says `solved`, since a run's `pass` is public
    assert only([{"arm": "result-hidden", "solved": True}]) == "Pair done: result-hidden pass"
    cards = [str(tmp_path / seed / "rows.jsonl") for seed in ("42", "43")]
    assert ladder.main([str(plan), "--out", str(tmp_path / "all"), "--replay", *cards]) == 0
    assert ladder.main([str(plan), "--out", str(tmp_path / "part"), "--replay", cards[0]]) == 1
    assert "no saved run left for today pr230 seed 43" in (tmp_path / "part/verdict.md").read_text()
    full = "abc1234" + "0" * 33
    for seed in ("42", "43"):  # as on a card: the start has the full commit, the rows a short one
        start = tmp_path / seed / "start.json"
        start.write_text(json.dumps({**json.loads(start.read_text()), "commit": full}))
        rows = [{**r, "commit": full[:8]} for r in ladder.read_rows(tmp_path / seed / "rows.jsonl")]
        (tmp_path / seed / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert ladder.main([str(plan), "--out", str(tmp_path / "short"), "--replay", *cards]) == 0
    with (tmp_path / "43/rows.jsonl").open("a") as f:
        f.write('{"n": 3, "commit": "def4567"}\n')
    with pytest.raises(SystemExit, match="their commit differs"):
        ladder.main([str(plan), "--out", str(tmp_path / "mixed"), "--replay", *cards])
    (tmp_path / "42/verdict.json").unlink()
    with pytest.raises(SystemExit, match="pair changed"):  # not another pair, nor the whole test, in the same folder
        ladder.main([str(plan), "--out", str(tmp_path / "42")])


def test_another_machine_is_checked_before_the_test_goes_on(tmp_path):
    plan, out = tmp_path / "plan.py", tmp_path / "out"
    plan.write_text(PAIR_PLAN.replace("def check(): pass", f"def check(): open({str(tmp_path / 'checks')!r}, 'a').write('x')")
                    + "\ndef run(arm, task, seed, env, folder):\n    if arm == 'medium' and not (folder.parent / 'again').exists(): raise KeyboardInterrupt\n"
                    "    return {'end': 'done', 'env': env, 'tok_s': 60}\n")
    with pytest.raises(KeyboardInterrupt):
        ladder.main([str(plan), "--out", str(out)])
    (out / "again").touch()
    assert ladder.main([str(plan), "--out", str(out)]) == 0
    assert (tmp_path / "checks").read_text() == "xx"  # once per start, not per run
