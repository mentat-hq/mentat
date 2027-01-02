"""The code score's plan: its cards, and what the public log gets to see."""
import json
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "selfhost"))
import full_score


def plan(name, monkeypatch, out):
    monkeypatch.setattr(sys, "argv", ["ladder.py", "--out", out])
    return runpy.run_path(str(ROOT / f"bench/ladder/{name}.py"))


def test_five_cards_run_each_sealed_task_once_and_tell_only_a_count(monkeypatch):
    seen = []
    for card in "abcde":
        p = plan("score-code", monkeypatch, f"results/gh-code-{card}-42")
        rows = []
        while isinstance(ask := p["step"](rows), tuple):
            rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "solved": len(rows) < 3, "wall_s": 60})
            seen.append(ask[1])
        assert ask == f"code, card {card}, seed 42: 3 of {len(rows)}"
    assert len(seen) == len(set(seen)) == 30 and {len(x) for x in seen} == {3}
    with pytest.raises(ValueError, match="end in a card"):
        full_score.sealed("m", 1, "gh-code")["check"]()


def test_a_sealed_row_says_nothing_of_its_result_to_the_public_log(monkeypatch):
    sys.path.insert(0, str(ROOT / "bench" / "remote"))
    import public_result
    told = []
    for solved in (True, False):
        monkeypatch.setattr(full_score, "plan", lambda *_, s=solved: {"check": None, "step": None, "run": lambda *a: {"end": "done" if s else "timeout", "pass": s, "category": "ok" if s else "fail", "group": "pass", "marks": {}, "wall_s": 9 if s else 1800}})
        share = full_score.sealed("m", 1, "gh-code-a-42")
        row = share["run"]("result-hidden", "t05", 42, {}, None)
        assert row["solved"] is solved
        told.append(public_result.told({**row, "arm": "result-hidden", "task": "t05", "seed": 42}))
    assert told[0] == told[1]


def test_a_lost_card_tells_its_count_and_only_its_missing_tasks_run_again(monkeypatch, tmp_path):
    sys.path.insert(0, str(ROOT / "bench" / "remote"))
    import public_result
    (lost := tmp_path / "gh-code-e-42-vast-4060ti").mkdir()
    (lost / "vast.json").write_text('{"end": "stopped: instance is offline (interrupted?)", "cost": 0.45}')

    def said(rows, **verdict):
        (lost / "rows.jsonl").write_text("".join(json.dumps({"n": n, "arm": "result-hidden", "seed": 42, "end": "done", **r}) + "\n" for n, r in enumerate(rows, 1)) + '{"n": 9, "ta')
        (lost / "verdict.json").write_text(json.dumps(verdict))
        return [x for x in public_result.public(lost).splitlines() if x.startswith(("Count", "Missing"))]
    first = [{"task": "t04", "solved": True}, {"task": "t09", "solved": False}, {"task": "t14", "void": "ended as error"}, {"task": "t14", "solved": True}]
    again = "Missing: t19 t24 t29, on a new card: run=code-t19-t24-t29-42"
    assert said(first) == said(first, verdict="No verdict: out of time", decided=False) == ["Count: 2 of 3 finished", again]
    assert said(first, verdict="code, card e, seed 42: 2 of 3, 3 not run", decided=True) == [again]
    alone = said(first[:1])  # one task's count would be its result
    assert alone == said([{"task": "t04", "solved": False}]) == ["Missing: t04 t09 t14 t19 t24 t29, on a new card: run=code-t04-t09-t14-t19-t24-t29-42"]
    five = [{"task": f"t{n:02}", "solved": n != 24} for n in (4, 9, 14, 19, 24)]  # one missing: the last finished one runs again with it
    assert said(five) == ["Count: 4 of 4 finished", "Missing: t24 t29, on a new card: run=code-t24-t29-42"]
    # the run it names asks for those slots only, and they hold the same tasks as on the lost card
    whole, seed = full_score.share("gh-code-e-42")
    rest = plan("score-code", monkeypatch, "results/gh-" + again.split("run=")[1])
    rows = []
    while isinstance(ask := rest["step"](rows), tuple):
        rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "solved": True})
    assert [r["task"] for r in rows] == ["t19", "t24", "t29"] and {r["seed"] for r in rows} == {seed}
    assert full_score.share("gh-code-t19-t24-t29-42")[0].items() <= whole.items()
    assert ask == "code, card t19-t24-t29, seed 42: 3 of 3"
    monkeypatch.setattr(full_score.time, "time", lambda: 9e12)  # no time for the second one
    assert [full_score.sealed("m", -1e10, "gh-code-t19-t24-42")["step"]([{"task": "t19", "solved": s}]) for s in (True, False)] == [
        "code, card t19-t24, seed 42: no count, one task's would be its result, 1 not run, 0 can't be graded here"] * 2


@pytest.mark.parametrize("name", ["gh-code-t04-42", "gh-code-t04-t04-42", "gh-code-t04-t31-42", "gh-code-t01-t02-t03-t04-t05-t06-t07-42", "gh-other-a-42"])
def test_a_name_that_is_no_share_runs_nothing(name):
    assert full_score.share(name) == ({}, 0)
