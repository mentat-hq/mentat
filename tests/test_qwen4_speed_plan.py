"""bench/ladder/qwen4-speed.py: when its rule keeps or drops the model, and how it counts RAM."""
import io
import json
import os
import runpy
import subprocess
import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/qwen4-speed.py")))


def row(arm, speed, ram=6.4, ok=True):
    return {"arm": arm, "speed": speed, "each": [speed, speed], "reads": 1367, "gb": 14.1, "ram": ram, "of_files": 2.1, "left": 0.1, "layers": "49/49",
            "word": ok, "tool": True, "pass": ok}


QWEN = row("qwen", 39.1)


def test_qwen_goes_first_and_a_slow_card_gives_no_verdict():
    assert PLAN.step([])[0] == "qwen"
    assert PLAN.step([QWEN])[0] == "qwen4"
    assert PLAN.step([row("qwen", 24)]).startswith("No verdict")


@pytest.mark.parametrize(("new", "verdict"), [
    (row("qwen4", 45, 8), "Qwen4 35B may"), (row("qwen4", 44.9), "Drop"), (row("qwen4", 60, 8.2), "Drop"), (row("qwen4", 60, ok=False), "Drop"),
    ({"arm": "qwen4", "why": "out of memory", "gb": 15.9, "pass": False}, "Drop")])
def test_speed_ram_and_a_right_answer_decide(new, verdict):
    assert PLAN.step([QWEN, new]).startswith(verdict)


def test_ram_that_only_loading_used_gives_no_verdict():
    assert PLAN.step([QWEN, {**row("qwen4", 60, 17), "left": 10}]).startswith("No verdict")


def test_the_verdict_fits_the_public_summary():
    long = {**row("qwen4", 60.1, 17.4), "left": 15.5, "tool": False}
    assert len(PLAN.step([QWEN, long])) <= 400  # public_result.py cuts there


def test_ram_counts_the_files_kept_and_the_group_s_own_memory(tmp_path):
    f = tmp_path / "x"
    with f.open("wb") as out:
        out.write(b"x" * (1 << 20))
        out.flush()
        os.fsync(out.fileno())
    assert PLAN.kept(f) == 1 << 20
    p = subprocess.Popen([sys.executable, "-c", "x = b'x' * 50_000_000; print(1, flush=True); input()"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, start_new_session=True)
    try:
        p.stdout.readline()
        assert 50e6 < PLAN.own(p.pid) < 150e6
    finally:
        p.communicate(b"\n")


def test_only_a_rented_box_gives_up_its_qwen():
    assert not PLAN.rented()


def test_a_lost_name_lookup_is_tried_again(monkeypatch):
    answers = [urllib.error.URLError("no name"), io.BytesIO(json.dumps({"sha": "abc", "siblings": [{"rfilename": "x", "lfs": {"sha256": "1"}}]}).encode())]

    def urlopen(*_args, **_kw):
        if isinstance(got := answers.pop(0), Exception):
            raise got
        return got
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    assert PLAN.listed("x") == ("abc", "1")
