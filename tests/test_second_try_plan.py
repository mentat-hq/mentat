"""bench/ladder/second-try.py: its order, its note and its rule."""
import json
import runpy
import sys

import pytest

BUGS = ("way-back", "uv-path", "saved-file")


@pytest.fixture
def plan(monkeypatch):
    def load(name="gh-second-try-uv-path"):
        monkeypatch.setattr(sys, "argv", ["ladder", "--out", f"/x/{name}"])
        return runpy.run_path("bench/ladder/second-try.py")
    return load


def row(arm, seed, right):
    return {"arm": arm, "task": "self-uv-path", "seed": seed, "pass": right, "wall_s": 9.0, "category": "x", "commands": [7, 1]}


def test_a_name_says_which_bug(plan):
    assert [plan(f"gh-second-try-{b}")["BUG"] for b in BUGS] == list(BUGS)
    with pytest.raises(ValueError, match="way-back"):
        plan("gh-second-try")["check"]()


def test_both_second_tries_follow_a_failed_first_one(plan):
    p = plan()
    step, rows = p["step"], []
    for arm, seed in (("today", 1), ("addon", 2), ("today", 2)):
        assert step(rows) == (arm, "self-uv-path", seed)
        rows.append(row(arm, seed, False))
    assert step(rows).startswith("uv-path; try 1 today no 9s")
    assert step([row("today", 1, True)]) == "uv-path; try 1 today right 9s x, commands 7 ran, 1 not; "
    p["FOUND"]["missed"] = "speed"
    assert step(rows[:1]) == ("today", "self-uv-path", 2)


def test_both_second_tries_hear_of_the_one_first_try(plan, tmp_path):
    p, asked = plan(), []
    told = p["RULE"]["run"].__globals__
    p["judge"].__globals__["_note"] = lambda *a: asked.append(a) or "how it ended"
    assert [told["note"](tmp_path, arm, "self-uv-path", 2) for arm in ("addon", "today")] == ["how it ended"] * 2
    assert asked == [(tmp_path, "today", "self-uv-path", 2)] * 2 and told["BUG"] == "uv-path"


def test_a_try_counts_its_commands_and_keeps_its_speed_out_of_the_pair_rule(plan, tmp_path):
    p, log = plan(), tmp_path / "self-uv-path" / "events.jsonl"
    log.parent.mkdir()
    log.write_text("".join(json.dumps({"type": "tool_end", "name": n, "status": s}) + "\n" for n, s in (
        ("run_command", "ok"), ("run_command", "failed"), ("run_command", "declined"), ("read_file", "ok"))))
    p["RULE"]["run"] = lambda *a: {"pass": True, "end": "done", "tok_s": 50.0}
    assert p["run"]("addon", "self-uv-path", 2, {}, tmp_path) == {"pass": True, "end": "done", "speed": 50.0, "commands": [2, 1]}


def test_a_card_first_shows_that_commands_run(plan, monkeypatch):
    p = plan()
    assert p["command_says"]().strip() == "exit code 0\n42"
    monkeypatch.setitem(p["check"].__globals__, "command_says", lambda: "NOT RUN: no sandbox")
    with pytest.raises(ValueError, match="no sandbox"):
        p["check"]()


def test_the_add_on_stays_only_when_it_fixes_two_more(plan):
    judge = plan()["judge"]

    def after(*bugs):  # (try 1, the add-on's second try, today's)
        return judge({b: {("today", 1): a, ("addon", 2): x, ("today", 2): y} for b, (a, x, y) in zip(BUGS, bugs, strict=False)})
    no = (False, False, False)
    assert after((False, True, False), (False, True, False), no).startswith("keep")
    assert after((False, True, False), (False, True, False), (False, True, True)).startswith("keep")
    assert after((False, True, False), (False, True, False), (False, False, True)).startswith("delete")
    assert after((False, True, False), (False, True, True), no).startswith("delete")
    assert judge({"way-back": {("today", 1): True}, "uv-path": {("today", 1): True}, "saved-file": {("today", 1): False, ("addon", 2): True, ("today", 2): False}}
                 ) == "delete the add-on: of 3 bugs try 1 fixed 2, a second try with the add-on 1, as today 0"


def test_the_bugs_and_the_prompts(plan):
    sys.path.insert(0, "bench/selfhost")
    from tasks import ALL_TASKS
    ours = {t["id"]: t for t in ALL_TASKS if t["id"].removeprefix("self-") in BUGS}
    assert len(ours) == 3
    for t in ours.values():
        assert "test_self_" in t["check"][0] and "/pull/" not in t["prompt"] and t["reference_commit"][:7] not in t["prompt"]
