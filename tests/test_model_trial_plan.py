"""bench/ladder/model-trial.py: its rule on saved runs of three models that were dropped by hand, and on made-up better ones."""
import json
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parent.parent
PLAN = SimpleNamespace(**runpy.run_path(str(ROOT / "bench/ladder/model-trial.py")))
EASY, HARD = PLAN.EASY, PLAN.HARD[PLAN.QWEN][1]


def wins(text):
    """"pr204 7, pr206 -11": minutes, minus for a fail. A task's seeds follow each other from 42 on."""
    out = {}
    for part in text.split(", "):
        task, *tries = part.split()
        out |= {(task, 42 + i): not t.startswith("-") for i, t in enumerate(tries)}
    return out


# From the public logs of the evals runs named here. Qwen's easy tasks: the full score of Dec 25 (runs 51718947138, 51718949611, 51718952029).
QWEN_EASY = wins("pr204 5, pr201 13, pr206 11, pr261 20, pr264 9, pr326 10")
GLIMMER = (18.4, 39.0, wins("pr204 7, pr143 12 -1 15, pr146 -10, pr210 23 -2 -2"))  # 51582278963, 51596168766, 51612527084
QWEN4 = (68.9, 31.0, wins("pr204 8, pr201 2, pr206 -11 17 3, pr261 7, pr264 -10 13 8, pr326 11, "  # 51630984845, 51656675721
                          "pr143 -12, pr146 -30, pr210 -10, pr248 -18, pr250 5 -12 -9, pr332 -16, pr342 9 20"))  # 51663519053, 51668816806, 51677572064
# 52682915236, 52687263241. pr146, pr410 and pr248 copied the merged fix, which counts as a fail since PR 1614. Speed of Qwen: 51630984845
FLINT = (72.1, 31.0, wins("pr204 7, pr210 -30, pr146 -18, pr410 -16, pr248 -20, pr332 -5, pr150 -24"))
NEW_ON_DEC_24 = ("pr143", "pr146", "pr210", "pr248", "pr250", "pr332", "pr342")  # Qwen's hard tasks back then


def play(new, part="easy", against=QWEN_EASY, speed=40.0, bar=31.0, hard=None, cut=0, key="gpt-oss-20b"):
    """The rule on these results. A run that isn't there is a KeyError."""
    rows = []
    while not isinstance(step := PLAN.step(rows, part, key, hard), str):
        arm, task, seed = step
        assert step not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        row = {"speed": speed if arm == "new" else bar} if task == "box" else {"pass": (new if arm == "new" else against)[task, seed], "category": "wrong_fix", "cut": cut}
        rows.append({"arm": arm, "task": task, "seed": seed, **row})
    assert len(step) <= 400  # public_result.py cuts there
    return [(r["arm"], r["task"], r["seed"]) for r in rows], step


def every(tasks, seeds=(42, 43, 44), but=()):
    return {(t, s): (t, s) not in but for t in tasks for s in seeds}


def test_the_three_models_dropped_by_hand_are_dropped():
    speed, bar, new = GLIMMER
    assert play(new, speed=speed, bar=bar)[1].startswith("Drop gpt-oss-20b: too slow")
    speed, bar, new = QWEN4
    assert play(new, speed=speed, bar=bar)[1].startswith("Drop gpt-oss-20b: worse at easy tasks")
    ran, said = play(new, "hard", hard=NEW_ON_DEC_24)  # as by hand: pr250 fell on repeat, so pr342 alone would be too few
    assert said.startswith("Drop gpt-oss-20b: under 2 hard tasks. held 0;") and ("new", "pr250", 44) in ran
    speed, bar, new = FLINT
    assert play(new, "hard")[1].startswith("Drop gpt-oss-20b: under 2 hard tasks. held 0;")


def test_a_better_model_gets_through():
    ran, said = play(every(EASY))
    assert said.startswith("Go on with gpt-oss-20b: start gpt-oss-20b-hard.") and len(ran) == 8  # with 6 of 6 nobody has to run against it
    ran, said = play(every(HARD), "hard")
    assert "candidate: held 2 pr146 pr210" in said and len(ran) == 5
    assert "candidate" in play(every(HARD, but=[("pr146", 43)]), "hard")[1]


def test_easy_tasks_count_against_the_other_model():
    lost = every(EASY, but=[("pr201", 42)])
    assert play(lost)[1].startswith("Drop")
    ran, said = play(lost, against=QWEN_EASY | {("pr204", 42): False})
    assert said.startswith("Go on") and sum(arm == "against" for arm, *_ in ran) == 2


def test_the_first_task_gets_a_second_try_only_after_a_cut_reply():
    bad = every(EASY, but=[("pr204", 42)])
    assert len(play(bad)[0]) == 3 and play(bad)[1].startswith("Drop gpt-oss-20b: it failed pr204")
    assert ("new", "pr204", 43) in play(bad, cut=1)[0] and "it failed" not in play(bad, cut=1)[1]


def test_a_hard_run_stops_once_two_are_out_of_reach():
    ran, said = play(every(HARD, but=[(t, 42) for t in HARD]), "hard")
    assert len(ran) == 6 and said.startswith("Drop")
    longest = every(HARD, but=[(t, s) for t in HARD for s in (43, 44)])
    assert len(play(longest, "hard", cut=1)[1]) <= 400


def test_the_box_blames_the_model_only_for_what_it_did():
    reply = {"timings": {"predicted_per_second": 64, "prompt_n": 18000, "prompt_per_second": 1500}}
    call = {"choices": [{"message": {"tool_calls": [{}]}}]}
    good = PLAN.judge("new", [reply, call], "", "", 15.2)
    assert good["speed"] == 64 and "why" not in good
    for void in (PLAN.judge("new", [reply], "ValueError: x", "", 15.2), PLAN.judge("new", [{"why": "refused"}], "", "", 15.2),
                 PLAN.judge("new", [reply, {"choices": [{"message": {}}]}], "", "", 15.2),
                 PLAN.judge("against", [{"why": "x"}], "", "error loading model: x", 0.3)):
        assert void["end"] != "done" and "why" not in void
    lost = PLAN.judge("new", [{"why": "x"}], "", "error loading model: unknown architecture", 0.3)
    assert lost["end"] == "done" and PLAN.step([{"arm": "new", "task": "box", "seed": 42, **lost}], "hard", "gpt-oss-20b").startswith("Drop")
    compile(PLAN.ASK, "ask", "exec")


@pytest.mark.parametrize(("folder", "part"), [("gh-flint-1-1-q4", "easy"), ("gh-flint-1-1-q4-hard", "hard")])
def test_the_run_name_picks_the_model_and_the_part(monkeypatch, folder, part):
    monkeypatch.setattr("sys.argv", ["ladder.py", "plan.py", "--out", f"/root/results/{folder}"])
    got = runpy.run_path(str(ROOT / "bench/ladder/model-trial.py"))
    assert (got["KEY"], got["PART"]) == ("flint-1-1-q4", part) and got["name"]("new") == "trial:flint-1-1-q4"


def test_the_copy_knows_the_model_and_lets_a_big_one_spill(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.argv", ["ladder.py", "plan.py", "--out", "gh-gpt-oss-20b"])
    monkeypatch.chdir(ROOT)
    got = runpy.run_path(str(ROOT / "bench/ladder/model-trial.py"))
    top = tmp_path / "copy"
    (top / "src").mkdir(parents=True)
    subprocess.run(["cp", "-r", str(ROOT / "src/mentat"), str(top / "src/mentat")], check=True)
    monkeypatch.setattr(got["subprocess"], "run", lambda *_, **__: None)  # no worktree
    got["copy_with"](got["MODELS"]["gpt-oss-20b"], top)
    monkeypatch.undo()
    got["spill"](top)
    ask = ("import json; from pathlib import Path; from mentat import engine, hardware, llamacpp; engine.files = lambda n: {'model': Path('w.gguf')};"
           "names = ['trial:gpt-oss-20b', 'qwen3.8:27b-q3'];"
           "print(json.dumps([engine.preset(names, hardware.detect()), llamacpp._model_sampling(names[0])]))")
    out = subprocess.run(["python3", "-c", ask], cwd=top, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONPATH": "src", "MENTAT_VRAM_GB": "16"},
                         capture_output=True, text=True, check=True).stdout
    preset, sampling = json.loads(out)
    ours, theirs = preset.split("[trial-gpt-oss-20b]")[1].split("[qwen3.8-27b-q3]")
    assert "fit = on\nn-gpu-layers = auto" in ours and "fit" not in theirs and "ctx-size = 32768" in ours
    assert sampling == got["MODELS"]["gpt-oss-20b"]["sampling"]
