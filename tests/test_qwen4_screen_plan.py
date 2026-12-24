"""bench/ladder/qwen4-screen.py: when each part's rule stops, and the copy of mentat it runs."""
import json
import runpy
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parent.parent
RAW = runpy.run_path(str(ROOT / "bench/ladder/qwen4-screen.py"))
PLAN = SimpleNamespace(**RAW)


def play(part, *passed, bad="timeout"):
    """The runs a part asks for until it has a verdict, when only these pass."""
    rows = []
    while not isinstance(step := PLAN.step(rows, part), str):
        arm, task, seed = step
        ok = f"{task}-{seed}" in passed
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": ok, "category": "pass" if ok else bad, "wall_s": 1800})
    assert len(step) <= 400  # public_result.py cuts there
    return [f"{r['task']}-{r['seed']}" for r in rows], step.split(". ")[0]


def test_new_tasks_run_once_each():
    assert play("new-a", "pr143-42", "pr248-42") == (["pr143-42", "pr146-42", "pr210-42", "pr248-42"], "2 new in new-a: pr143 pr248")
    assert play("new-b", bad="steer_ends_run") == (["pr250-42", "pr332-42", "pr342-42"], "0 new in new-b")


def test_a_solid_task_breaks_on_two_fails_and_two_of_those_end_it():
    first = [f"{t}-42" for t in PLAN.PARTS["solid"]]
    assert play("solid", *first) == (first, "0 broken in solid")
    runs, said = play("solid", *first[1:], "pr204-43")
    assert runs[:4] == ["pr204-42", "pr204-43", "pr204-44", "pr201-42"] and said == "1 broken in solid: pr204"
    assert play("solid", *first[1:], "pr204-43", "pr204-44")[1] == "0 broken in solid"
    assert play("solid") == (["pr204-42", "pr204-43", "pr201-42", "pr201-43"], "Drop Qwen4 35B, two broken: pr204 pr201")


def test_the_longest_solid_verdict_fits_the_public_summary():
    late = [f"{t}-{s}" for t in PLAN.PARTS["solid"] for s in (43, 44)]
    assert len(play("solid", *late, bad="steer_ends_run")[0]) == 18  # play() checks the length


def test_round_two_gives_a_task_up_once_it_cannot_be_won(monkeypatch):
    monkeypatch.setitem(PLAN.again.__globals__, "PARTS", {"again-qwen4": ("a", "b"), "again-qwen38": ("a", "b")})
    monkeypatch.setitem(PLAN.again.__globals__, "LATER", 0)
    every = [f"{t}-{s}" for s in range(42, 46) for t in "ab"]
    assert play("again-qwen4", *every) == (every[2:], "qwen4 passed a 3 of 3, b 3 of 3")
    assert play("again-qwen38") == (every[:6], "qwen3.8 passed a 0 of 3, b 0 of 3")
    assert play("again-qwen4", "b-43") == (["a-43", "b-43", "a-44"], "Drop Qwen4 35B, too few wins left after again-qwen4: lost a")
    assert play("again-qwen38", "a-42", "a-43")[1] == "Drop Qwen4 35B, too few wins left after again-qwen38: lost a"
    monkeypatch.setitem(PLAN.again.__globals__, "LATER", 1)
    assert play("again-qwen4", "b-43", "b-44") == (["a-43", "b-43", "a-44", "b-44", "b-45"], "qwen4 passed a 0 of 2, b 2 of 3")


@pytest.mark.parametrize("part", PLAN.PARTS)
def test_the_run_name_picks_the_part(monkeypatch, part):
    monkeypatch.setattr("sys.argv", ["ladder.py", "plan.py", "--out", f"/root/results/gh-q4-{part}"])
    assert runpy.run_path(PLAN.check.__code__.co_filename)["PART"] == part


def test_the_copy_lists_the_model_and_its_table(monkeypatch, tmp_path):
    (tmp_path / "src").mkdir()
    shutil.copytree(ROOT / "src/mentat", tmp_path / "src/mentat", ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setitem(PLAN.add_model.__globals__, "TRIAL", tmp_path)
    monkeypatch.setitem(PLAN.mentat.__globals__, "TRIAL", tmp_path)
    PLAN.add_model()
    models = tmp_path / "models"
    (models / "qwen4-35b-q3").mkdir(parents=True)
    (models / "qwen4-35b-q3/weights.gguf").touch()
    said = json.loads(PLAN.mentat("-c", f"""
import json, pathlib
from mentat import engine, hardware, llamacpp, llm, sources
engine.MODELS = pathlib.Path({str(models)!r})
print(json.dumps([engine.preset([{PLAN.NAME!r}], hardware.detect()), sources.worker_effort({PLAN.NAME!r}),
                  llamacpp.request(llm.body({PLAN.NAME!r}, [dict(role="user", content="hi")], 32768, effort="high"))]))"""))
    assert f"ple = {PLAN.TABLE}\n" in said[0] + "\n" and "weights.gguf" in said[0] and "spec-type" not in said[0]
    assert said[1] == "high" and said[2]["chat_template_kwargs"]["reasoning_effort"] == "high"
    assert all(said[2][k] == v for k, v in PLAN.SAMPLING.items())
    compile(PLAN.ASKS, "asks", "exec")
