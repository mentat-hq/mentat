"""bench/ladder/glimmer-repeat.py: when each part's rule stops."""
import runpy
from pathlib import Path
from types import SimpleNamespace

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/glimmer-repeat.py")))


def play(part, *passed):
    """The runs a part asks for until it has a verdict, when only these pass."""
    rows = []
    while not isinstance(step := PLAN.step(rows, part), str):
        arm, task, seed = step
        assert arm == part.split("-")[0]
        ok = f"{task}-{seed}" in passed
        rows.append({"task": task, "seed": seed, "pass": ok, "category": "pass" if ok else "timeout", "wall_s": 1800})
    assert len(step) <= 400  # public_result.py cuts there
    return [f"{r['task']}-{r['seed']}" for r in rows], step.split(" in ")[0], step.split(". ")[0].partition(": ")[2]


def test_a_win_needs_two_new_passes():
    assert play("glimmer-a", "pr143-43", "pr143-44", "pr210-43", "pr210-45", "pr326-42") == (
        ["pr143-43", "pr143-44", "pr210-43", "pr210-44", "pr210-45", "pr326-42"], "No loss", "")
    assert play("glimmer-a", "pr143-43", "pr210-43", "pr210-44", "pr326-42")[1:] == ("One loss", "pr143")
    tasks, said, lost = play("glimmer-a", "pr326-42")
    assert tasks == ["pr143-43", "pr143-44", "pr210-43", "pr210-44"] and said.startswith("Drop") and lost == "pr143 pr210"


def test_it_is_no_win_when_qwen_passes_twice():
    assert play("qwen-143") == (["pr143-42", "pr143-43"], "No loss", "")
    assert play("qwen-143", "pr143-42")[:2] == (["pr143-42", "pr143-43", "pr143-44"], "No loss")
    assert play("qwen-210", "pr210-42", "pr210-43") == (["pr210-42", "pr210-43"], "One loss", "pr210")


def test_easy_tasks_need_one_pass_first_or_two_later():
    first = ["pr201-42", "pr206-42", "pr264-42", "pr261-42"]
    assert play("glimmer-b", *first) == (first, "No loss", "")
    late = [f"{t}-{s}" for t in PLAN.PARTS["glimmer-b"] for s in (43, 44)]
    assert len(play("glimmer-b", *late)[0]) == 12 and play("glimmer-b", *late)[1] == "No loss"
    assert play("glimmer-b", "pr201-42", "pr264-42", "pr261-42")[1:] == ("One loss", "pr206")
    assert play("glimmer-b", "pr201-42")[0][-1] == "pr264-43"


def test_the_run_name_picks_the_part_and_its_script_is_whole(monkeypatch):
    for part in PLAN.PARTS:
        monkeypatch.setattr("sys.argv", ["ladder.py", "plan.py", "--out", f"/root/results/gh-repeat-{part}"])
        assert runpy.run_path(PLAN.check.__code__.co_filename)["PART"] == part
    compile(PLAN.ASKS, "asks", "exec")
