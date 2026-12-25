"""The full score's plans: every task once, and what a run's line says."""
import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "selfhost"))
import full_score

CARDS = [ROOT / "bench" / "ladder" / f"full-score-{x}.py" for x in "abc"]


def play(step):
    rows = []
    while not isinstance(ask := step(rows), str):
        rows.append({"arm": ask[0], "task": ask[1], "seed": ask[2], "pass": False, "group": "slow", "wall_s": 1800,
                     "marks": {"T": 32, "C": 3, "S": 8, "N": 12, "E": 14, "R": 23}})
    return rows, ask


def test_the_three_cards_run_every_dev_task_once_on_seed_42():
    rows = [r for c in CARDS for r in play(runpy.run_path(str(c))["step"])[0]]
    dev = [t["id"] for t in json.loads((ROOT / "bench/selfhost/pr_tasks.json").read_text()) if not t.get("heldout")]
    assert sorted(r["task"] for r in rows) == sorted(dev) and len(dev) == 21
    assert {(r["arm"], r["seed"]) for r in rows} == {("today", 42)}


def test_the_longest_verdict_fits_the_public_line():
    sys.path.insert(0, str(ROOT / "bench" / "remote"))
    import public_result
    for card in CARDS:
        said = play(runpy.run_path(str(card))["step"])[1]
        assert public_result.clean(said, 400) == said


def test_a_card_out_of_time_still_says_what_it_has(monkeypatch):
    step = runpy.run_path(str(CARDS[0]))["step"]
    monkeypatch.setattr(full_score.time, "time", lambda: 1e12)
    assert step([]).startswith("0 of 0") and step([]).count("not run") == 7


def test_groups():
    def g(end, ok, disk, changed):
        return full_score.group({"pass": ok, "end": end, "pass_on_disk": disk, "changed": changed})
    assert [g("done", True, True, ["a"]), g("timeout", False, True, ["a"]), g("timeout", False, False, ["a"]), g("timeout", False, False, []),
            g("done", False, False, ["a"]), g("done", False, False, [])] == ["pass", "late", "slow", "stuck", "wrong", "empty"]
    halted = {"pass": False, "end": "done", "changed": ["a"], "traces": [{"role": "worker", "end": "loop_stop"}]}
    assert full_score.group(halted) == "halt"


def test_marks():
    edit = {"type": "tool_end", "name": "replace_in_file", "status": "failed"}
    events = [{"type": "think", "text": "x" * 20_000}, {"type": "progress"}, {"type": "think", "text": "x" * 12_500},
              {"type": "info", "text": "(stopped a reply that only thought for a long time)"}, {"type": "think", "text": "x" * 500},
              {**edit, "detail": "error: text not found"}, {**edit, "detail": "NOT WRITTEN: a.py is a big file. First call outline(path)"},
              {"type": "plan", "big": True, "files": ["a.py", "t.py"], "steps": ["1", "2", "3"]},
              {"type": "plan", "big": True, "files": ["a", "b", "c", "d"], "steps": ["1"] * 5}]  # split for its many files, not for a huge one
    assert full_score.marks(events, [{"guards": {"reread": 1, "same_read": 1, "search_repeat": 5}}], 3, 6) == {"T": 32, "C": 1, "S": 3, "N": 1, "E": 1, "R": 2}
