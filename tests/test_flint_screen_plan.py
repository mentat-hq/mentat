"""bench/ladder/flint-screen.py: when its rule stops, and what counts as a template error."""
import runpy
from pathlib import Path
from types import SimpleNamespace

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/flint-screen.py")))
BOX = {"speed": 64.7, "each": [66.1, 63.0], "reads": 1500, "gb": 15.0, "layers": "49 of 49"}


def play(part, *passed, box=True, errors=0):
    rows = []
    while not isinstance(step := PLAN.step(rows, part), str):
        _, task, seed = step
        ok = box if task == "box" else task in passed or f"{task}-{seed}" in passed
        rows.append({"task": task, "seed": seed, "pass": ok, "category": "timeout", "wall_s": 1800, "cut": 4, "template_errors": errors if task != "box" else 0,
                     **(BOX if task == "box" else {})})
    assert len(step) <= 400  # public_result.py cuts there
    return [r["task"] for r in rows], step


def test_the_box_the_template_and_the_easy_task_can_end_it():
    assert play("a", box=False) == (["box"], play("a", box=False)[1]) and play("b", box=False)[1].startswith("No verdict")
    assert play("a", "pr204", errors=2)[0] == ["box", "pr204"]
    assert play("a", "pr210")[0] == ["box", "pr204", "pr204"]
    assert play("a", "pr204-43", errors=0)[0][:4] == ["box", "pr204", "pr204", "pr210"]
    assert play("b", errors=1)[1].startswith("0 new")
    assert PLAN.step([{"task": "box", "seed": 42, "pass": False, "gb": 15, "layers": "1 of 2", "why": "x"}], "a").startswith("Drop")


def test_each_card_runs_its_four_and_says_what_is_new():
    tasks, said = play("a", "pr204", "pr146")
    assert tasks == ["box", "pr204", *PLAN.PARTS["a"]] and said.startswith("1 new in a: pr146.")
    assert play("b")[0] == ["box", *PLAN.PARTS["b"]] and play("b")[1].startswith("0 new in b.")
    assert len({*PLAN.PARTS["a"], *PLAN.PARTS["b"]}) == 6


def test_only_a_chat_that_cannot_be_rendered_is_a_template_error():
    log = ("srv operator(): got exception: {\"message\":\"Jinja Exception: x\"}\nW Failed to parse input at pos 10: <tool_call>\n"
           "request (30000 tokens) exceeds the available context size\nsrv log_server_r: done request: POST 200")
    assert len(PLAN.errors(log)) == 1 and len(PLAN.UNREAD.findall(log)) == 1
    compile(PLAN.ASK, "ask", "exec")


def test_the_box_blames_the_model_only_for_what_it_did():
    ok = "load_tensors: offloaded 49/49 layers to GPU"
    reply = {"timings": {"predicted_n": 800, "predicted_ms": 12500, "predicted_per_second": 64, "prompt_n": 20000, "prompt_per_second": 1500}}
    call = {"choices": [{"message": {"tool_calls": [{}]}}]}
    said = [reply, reply, call, []]
    assert PLAN.judge(said, "", ok)["pass"] and PLAN.judge(said, "", ok)["speed"] == 64
    for void in (PLAN.judge(said, "", ""), PLAN.judge(said[:1], "OSError: x", ok), PLAN.judge([{"why": "refused"}], "", ok),
                 PLAN.judge([reply, reply, {"choices": [{"message": {}}]}, []], "", ok)):
        assert void["end"] not in ("done", "timeout")
    for out in (PLAN.judge([{"why": "x"}], "", "error loading model: unknown architecture"), PLAN.judge(said, "", "offloaded 40/49 layers to GPU")):
        assert out["end"] == "done" and not out["pass"] and out["why"]
