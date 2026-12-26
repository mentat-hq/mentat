"""bench/ladder/addon.py: its rule, and that only the add-on side's worker calls turn the add-on on."""
import runpy
from pathlib import Path

from mentat import engine, hardware, llamacpp, llm, toolfmt

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/addon.py"))
TASKS = [t for ts in P["CARDS"].values() for t in ts]


def rows(**right):
    """Per side: one letter a task. + right in 600 s, f right in 300 s, - wrong."""
    return [{"arm": a, "task": t, "seed": 42, "pass": x != "-", "wall_s": 300 if x == "f" else 600} for a, s in right.items() for t, x in zip(TASKS, s)]


def test_the_verdict():
    judge = P["judge"]
    today = "+++++-+---"  # 6 of 10
    assert judge(rows(today=today, off=today, addon=today)).startswith("delete both: right on disk of 10: today 6")
    assert judge(rows(today=today, off=today, addon="+++++++++-")).startswith("keep addon")  # 3 more
    assert judge(rows(today=today, off="+++++++++-", addon="++++++++++")).startswith("keep off")  # the add-on needs 2 more
    assert judge(rows(today=today, off="fffff-ff--", addon=today)).startswith("keep off")  # 1 more, better in 7
    assert judge(rows(today=today, off="fffff-f---", addon=today)).startswith("delete both")  # better in 6 only
    assert "ended early: off" in judge(rows(today=today, off="++--", addon=today))
    assert judge(rows(today=today, off=today, addon="---+++-+++")).startswith("delete both")  # 1 of 4 easy ones: out
    assert judge(rows(today="+++++++---", off="+++++++---", addon="++++++--++")).startswith("keep addon")  # both bugs, no fewer
    assert judge(rows(today=today, off="fffff-ff--", addon="++++++++++")).startswith("keep addon")  # 3 more than off
    assert judge(rows(today=today, off=today, addon="+++")).startswith("incomplete, no result for addon pr326")
    assert "ended early: addon" in judge(rows(today=today, off=today), missed=["addon"])
    assert judge(rows(today="++++++++", off="ffffff++", addon="++++++++")).startswith("keep off")  # 6 of 8 pairs are 70%


def test_a_card_runs_its_two_tasks_on_every_side_that_is_left():
    order, sides = P["order"], P["sides"]
    assert order(["a", "b"], ["x", "y", "z"]) == [(s, t, 42) for t, turn in (("a", "xyz"), ("b", "yzx")) for s in turn]
    assert sides("gh-addon-easy-a") == ["today", "off", "addon"] and sides("gh-addon-no-addon-hard-b") == ["today", "off"]


def test_only_the_add_on_side_turns_it_on(monkeypatch, tmp_path):
    def sent():
        return llamacpp.request(llm.body(P["MODEL"], [], 8192, **toolfmt.worker_extra("medium")[1]))
    for name, value in P["ARMS"]["addon"].items():
        monkeypatch.setenv(name, value)
    assert sent()["lora"] == [{"id": 0, "scale": 1.0}] and sent()["chat_template_kwargs"] == {"enable_thinking": False}
    monkeypatch.delenv("MENTAT_WORKER_ADAPTER")
    assert "lora" not in sent() and sent()["chat_template_kwargs"] == {"enable_thinking": False}
    monkeypatch.delenv("MENTAT_WORKER_THINK")
    assert "lora" not in sent() and sent()["chat_template_kwargs"] == {"reasoning_effort": "medium"}
    monkeypatch.setattr(engine, "MODELS", tmp_path)
    folder = tmp_path / "qwen3.8-27b-q3"
    folder.mkdir()
    (folder / "weights.gguf").touch()
    assert "lora" not in engine.preset([P["MODEL"]], hardware.pick(16))
    (folder / llamacpp.ADAPTER).touch()
    assert f"lora-scaled = {folder / llamacpp.ADAPTER}:0\n" in engine.preset([P["MODEL"]], hardware.pick(16))
    assert set(engine.files(P["MODEL"])) == {"model"}
