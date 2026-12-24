"""bench/ladder/glimmer-speed.py: which 3-bit copy its rule takes, and when it stops."""
import io
import json
import runpy
import urllib.error
from pathlib import Path
from types import SimpleNamespace

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/glimmer-speed.py")))


def row(arm, speed, ok=True):
    return {"arm": arm, "speed": speed, "each": [speed, speed], "gb": 14.1, "word": ok, "tool": True, "pass": ok}


QWEN = row("qwen", 31)
OUT = {"arm": "ud-q3-k-xl", "why": "out of memory", "gb": 15.9, "pass": False}


def test_qwen_goes_first_and_a_slow_card_gives_no_verdict():
    assert PLAN.step([])[0] == "qwen"
    assert PLAN.step([QWEN])[0] == "ud-q3-k-xl"
    assert PLAN.step([row("qwen", 24)]).startswith("No verdict")


def test_the_first_copy_that_is_fast_enough_ends_it():
    assert PLAN.step([QWEN, row("ud-q3-k-xl", 18)]).startswith("Take ud-q3-k-xl")
    assert PLAN.step([QWEN, row("ud-q3-k-xl", 17.9)])[0] == "ud-iq3-xxs"
    assert PLAN.step([QWEN, OUT, row("ud-iq3-xxs", 40, ok=False)])[0] == "gsq-iq3-xxs"


def test_otherwise_the_fastest_over_the_floor_or_nothing():
    slow = [QWEN, row("ud-q3-k-xl", 15.5), row("ud-iq3-xxs", 16.5)]
    assert PLAN.step([*slow, row("gsq-iq3-xxs", 14)]).startswith("Take ud-iq3-xxs")
    assert PLAN.step([QWEN, OUT, row("ud-iq3-xxs", 14.9), row("gsq-iq3-xxs", 14)]).startswith("Drop")


def test_the_verdict_fits_the_public_summary():
    rows = [QWEN, row("ud-q3-k-xl", 14.5), row("ud-iq3-xxs", 14.6), row("gsq-iq3-xxs", 14.7)]
    assert len(PLAN.step(rows)) <= 400  # public_result.py cuts there


def test_a_lost_name_lookup_is_tried_again(monkeypatch):
    answers = [urllib.error.URLError("no name"), io.BytesIO(json.dumps({"sha": "abc", "siblings": [{"rfilename": "x", "lfs": {"sha256": "1"}}]}).encode())]

    def urlopen(*_args, **_kw):
        if isinstance(got := answers.pop(0), Exception):
            raise got
        return got
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    assert PLAN.listed("repo", "x") == ("abc", "1")
