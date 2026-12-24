"""bench/ladder/picture-size.py: its rule on made-up rows, and that it reads the model's answer (#859)."""
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

PLAN = SimpleNamespace(**runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/picture-size.py")))


def row(arm, task, right=0, read_s=6.0, free=1700, panel=500):
    return {"arm": arm, "task": task, "right": right, "read_s": read_s, "free_mb": free, "panel": panel, "tokens": int(arm), "cut": 0,
            "cpu": "Test CPU, 12 threads"}


def arm(name, rights=(), four=None, **more):
    rows = [row(name, "probe", **more)] + [row(name, PLAN.RUNS[i][0], n, **more) for i, n in enumerate(rights)]
    return rows + ([row(name, "four", four, **more)] if four is not None else [])


@pytest.mark.parametrize("rows, says", [
    ([], ("512", "probe", 1)),
    (arm("512"), ("1024", "probe", 1)),
    (arm("512") + arm("1024"), ("512", "1080p", 1)),
    (arm("512") + arm("1024", read_s=11.1), "Keep 512: 1024 is out, 5.1 s slower"),
    (arm("512") + arm("1024", read_s=11.0), ("512", "1080p", 1)),
    (arm("512") + arm("1024", free=900), "Keep 512: 1024 is out, only 900 MB free"),
    (arm("512", free=950) + arm("1024", free=900), ("512", "1080p", 1)),  # short of memory with or without it
    (arm("512") + arm("1024", panel=900), "Keep 512: 1024 is out, small pictures"),
    (arm("512", [18, 17, 17, 17, 17, 17]) + arm("1024"), "Keep 512: it reads too much"),
    (arm("512", [17] * 6) + arm("1024"), ("1024", "1080p", 1)),
    (arm("512", [10, 0, 0, 0, 0, 0]) + arm("1024", [10, 10, 8, 0, 0, 0]), ("1024", "four", 1)),  # exactly 18 more
    (arm("512", [10, 0, 0, 0, 0, 0]) + arm("1024", [10, 10, 7, 0, 0, 0]), ("1408", "probe", 1)),
    (arm("512", [10] * 6) + arm("1024", [15] * 6, four=48), "Take 1024"),
    (arm("512", [10] * 6) + arm("1024", [15] * 6, four=47), ("1408", "probe", 1)),
    (arm("512", [10] * 6) + arm("1024", [2, 2, 2]), ("1408", "probe", 1)),  # it can't get there any more
    (arm("512", [10] * 6) + arm("1024", [2, 2, 2]) + arm("1408", read_s=20), "Keep 512: 1024 gains too little, 1408 is out"),
    (arm("512", [10] * 6) + arm("1024", [2, 2, 2]) + arm("1408", [16] * 6, four=70), "Take 1408"),
    (arm("512", [10] * 6) + arm("1024", [2, 2, 2]) + arm("1408", [2, 2, 2]), "Keep 512: 1024 gains too little, 1408 gains"),
])
def test_the_rule(rows, says):
    got = PLAN.step(rows)
    assert got == says or isinstance(got, str) and isinstance(says, str) and got.startswith(says) and len(got) <= 400


@pytest.mark.parametrize("text", ['```json\n{"Main port": "$1.20", "Lock file":  "a-b"}\n```', '{"Left": {"Main port": "$1.20"}, "Right": {"Lock file": "a-b"',])
def test_it_reads_an_answer(text):
    assert PLAN.right(text, {"Main port": "$1.20", "Lock file": "a-b", "Log level": "x"}) == 2
