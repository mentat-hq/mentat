"""bench/ladder/early-push-solves.py: when it stops, what it asks for next, and its bar. bench/ladder/goes-on: the saved chat comes back as it was."""
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).parent.parent
P = runpy.run_path(str(ROOT / "bench/ladder/early-push-solves.py"))
judge, MOMENTS = P["judge"], P["MOMENTS"]


def rows(arm, seed, solved):
    return [{"arm": arm, "seed": seed, "task": f"m{i}", "pass": i in solved} for i in range(19)]


def test_the_cheapest_way_out_comes_first():
    assert judge([]) == "start push42"
    assert judge(rows("push", 42, {3})).startswith("drop, after push42")
    two = rows("push", 42, {3, 5})
    assert judge(two) == "start push43"
    assert judge([*two, *rows("push", 43, {3})]).startswith("drop, after push43")
    four = [*two, *rows("push", 43, {3, 5})]
    assert judge(four) == "start today42"
    assert judge([*four, *rows("today", 42, {18})]).startswith("drop, after today42")
    assert judge(two[:-1]) == "no verdict: push42 lacks m18"
    assert judge([*two, two[0]]) == "no verdict: a run is there twice"


def test_the_bar_needs_two_tries_and_m15_to_m18():
    def all_four(push, today=()):
        return judge([r for arm, solved in (("push", push), ("today", today)) for s in (42, 43) for r in rows(arm, s, set(solved))])
    assert all_four({3, 5}).startswith("keep")
    assert all_four({0, 1, 2}).startswith("drop: push solved 6")        # one try only
    assert all_four({0, 1, 5, 6}, {16}).startswith("drop: push solved 8, today 2")  # behind on the last try


def test_the_saved_chat_is_the_one_that_was_sent(monkeypatch):
    from mentat import llamacpp
    monkeypatch.delenv("GOES_ON", raising=False)
    goes_on = runpy.run_path(str(ROOT / "bench/ladder/goes-on/sitecustomize.py"))
    for m in MOMENTS:
        system, brief, *rest = goes_on["own"](m["messages"])
        chat = goes_on["Chat"](system, rest)
        chat.append(brief)
        assert json.dumps(llamacpp._messages(chat), sort_keys=True) == json.dumps(m["messages"], sort_keys=True)
