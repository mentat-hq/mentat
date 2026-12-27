"""bench/ladder/addon-or-off.py and addon-fit.py: their names, their order and their rules."""
import runpy
import sys

import pytest


def plan(monkeypatch, name="t-s43-easy-a", file="addon-or-off"):
    monkeypatch.setattr(sys, "argv", ["ladder", "--out", f"/x/{name}"])
    return runpy.run_path(f"bench/ladder/{file}.py")


def rows(seed, *sides, tasks=10):
    return [{"arm": a, "task": f"t{i}", "seed": seed, "pass": i < n, "wall_s": w} for a, n, w in sides for i in range(tasks)]


@pytest.mark.parametrize(("name", "seed", "card", "sides"), [
    ("gh-round2-s44-hard-c", 44, "hard-c", ("off", "addon")), ("gh-round2-today-s43-easy-b", 43, "easy-b", ("today", "off")),
    ("gh-round2-alone-s43-hard-a", 43, "hard-a", ("addon",)), ("gh-round2-versus-s44-hard-a", 44, "hard-a", ("today", "addon")),
    ("gh-round2-easy-b", 0, "", ("off", "addon"))])
def test_a_name_says_what_runs(monkeypatch, name, seed, card, sides):
    p = plan(monkeypatch, name)
    assert (p["SEED"], p["CARD"], p["SIDES"]) == (seed, card, sides)


def test_sides_take_turns_and_every_run_happens_once(monkeypatch):
    p = plan(monkeypatch)
    runs = [r for s in (43, 44, 45) for c in p["CARDS"] for r in p["order"](c, s)]
    assert len(set(runs)) == len(runs) == 60
    assert sum(a == "addon" for a, _, _ in runs[::2]) == 15


def test_the_add_on_must_be_clearly_ahead(monkeypatch):
    judge = plan(monkeypatch)["judge"]

    def after(*seeds):
        return judge([r for s, (off, addon) in zip((43, 44, 45), seeds, strict=False) for r in rows(s, ("off", off, 1), ("addon", addon, 1))])
    assert after((6, 6)).startswith("the add-on is out")
    assert after((6, 7)).startswith("open")
    assert after((3, 8)).startswith("build in")
    assert after((6, 7), (6, 6)).startswith("the add-on is out")
    assert after((6, 7), (6, 7)).startswith("open")
    assert after((6, 7), (6, 7), (6, 8)).startswith("the add-on is out")
    assert after((6, 7), (6, 7), (6, 9)).startswith("build in")


def test_the_add_on_against_today_may_tie_once(monkeypatch):
    judge = plan(monkeypatch, "t-alone-s43-easy-a")["judge"]

    def after(*seeds):
        return judge([r for s, (was, now) in zip((43, 44), seeds, strict=False) for r in rows(s, ("today", was, 1), ("addon", now, 1))], "today")
    assert after((6, 5)).startswith("the add-on is out")
    assert after((6, 6)).startswith("open")
    assert after((3, 8)).startswith("build in")
    assert after((6, 6), (6, 7)).startswith("the add-on is out")


def test_a_seed_that_still_runs_is_not_judged(monkeypatch):
    with pytest.raises(ValueError, match="seed 44"):
        plan(monkeypatch)["judge"](rows(43, ("off", 6, 1), ("addon", 7, 1)) + rows(44, ("off", 6, 1), ("addon", 6, 1), tasks=7))


@pytest.mark.parametrize(("today", "off", "says"), [
    ((5, 900), (6, 300), "build in"), ((6, 900), (6, 300), "open"), ((6, 900), (4, 300), "delete"), ((5, 300), (6, 900), "open")])
def test_off_against_today_after_one_seed(monkeypatch, today, off, says):
    assert plan(monkeypatch)["judge_off"](rows(43, ("today", *today), ("off", *off))).startswith(says)


def test_off_against_today_always_ends_after_two(monkeypatch):
    judge = plan(monkeypatch)["judge_off"]
    assert judge(rows(43, ("today", 6, 9), ("off", 6, 3)) + rows(44, ("today", 6, 9), ("off", 6, 3))).startswith("build in")
    assert judge(rows(43, ("today", 6, 9), ("off", 6, 3)) + rows(44, ("today", 6, 9), ("off", 5, 3))).startswith("delete")


def test_a_miss_ends_the_card(monkeypatch):
    p = plan(monkeypatch)
    p["FOUND"].update(missed="it broke the engine", said="out of memory")
    assert p["step"]([]).startswith("the add-on is out")


def test_what_the_cards_must_show(monkeypatch):
    p = plan(monkeypatch, "fit-1", "addon-fit")
    assert p["misses"](6, False, False) == ""
    assert p["misses"](5, True, True) == "tool calls, it thinks, it changes nothing"
    good = {"free": [1000, 700], "speed": [100, 90]}
    assert p["over_all"]([good, good, {"free": [900, 400], "speed": [100, 60]}]) == ""  # one low card alone ends nothing
    assert p["over_all"]([{"free": [900, 500], "speed": [100, 79]}] * 3) == "only 500 MB free, speed"


class Card:
    """An engine that breaks: with the file `breaks` times, or from then on also without it."""
    def __init__(self, tmp, breaks, dies=False):
        self.file, self.left, self.dies, self.dead = tmp / "adapter.lora", breaks, dies, False

    def ask(self, _text, adapter, tools=None, most=160):
        if self.dead or (self.file.exists() and self.left):
            self.left, self.dead = max(self.left - 1, 0), self.dies
            raise RuntimeError("out of memory")
        message = {"content": f"answer {adapter}"}
        return {"prompt_eval_count": 25000, "eval_count": 100, "eval_duration": 1e9, "message": message}


@pytest.mark.parametrize(("breaks", "dies", "missed"), [(0, False, ""), (1, False, ""), (2, False, "it broke the engine twice"), (1, True, None)])
def test_only_a_card_that_works_without_it_can_end_the_add_on(monkeypatch, tmp_path, breaks, dies, missed):
    from mentat import engine
    p, card = plan(monkeypatch, "fit-1", "addon-fit"), Card(tmp_path, breaks, dies)
    inside = p["fit"].__globals__
    for name in ("start", "stop"):
        monkeypatch.setattr(engine, name, lambda: "")
    monkeypatch.setattr(engine, "_folder", lambda _m: tmp_path)
    monkeypatch.setitem(p["BASE"], "ask", card.ask)
    monkeypatch.setitem(p["BASE"], "clean_call", lambda _o, _f: True)
    monkeypatch.setitem(inside, "fetch", lambda f: f.write_text("x"))
    monkeypatch.setattr(p["Free"], "watch", lambda self: setattr(self, "least", 900))
    if missed is None:
        with pytest.raises(ValueError, match="without the add-on too"):
            p["fit"]()
        return
    assert p["fit"]()["missed"] == missed
    assert card.file.exists() == (not missed)
