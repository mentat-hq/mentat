"""How the replay of made-up commands (scripts/dev/netgate_replay.py) decides about NETGATE."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("netgate_replay", ROOT / "scripts/dev/netgate_replay.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
SHAPES = {"plain": [f"p{i}" for i in range(20)], "install": [f"i{i}" for i in range(10)], "closed": ["c"]}


def results(on=(), ms=10.0, off=()):
    base = {s: (0, "x", 5.0, 0) for g in SHAPES.values() for s in g}
    good = {**{s: (r[0], r[1], r[2] + ms, 0) for s, r in base.items()}, "c": (1, "", 9.0, 0)}
    return [base, {**base, **dict(off)}], [good, {**good, **dict(on)}]


def keep(**kw):
    return replay.verdict(SHAPES, *results(**kw))["keep"]


def test_the_result_that_ends_it():
    bad = (1, "", 9.0, 0)
    assert keep() and keep(on={"p0": bad}) and keep(on={"i0": bad}) and keep(ms=50.0)
    assert not keep(on={"p0": bad, "p1": bad}) and not keep(on={"i0": bad, "i1": bad}) and not keep(ms=51.0)
    assert not keep(on={"p0": (0, "x", 9.0, 1)}) and not keep(on={"c": (0, "x", 9.0, 0)})
    assert keep(off={"p0": bad}) is None and keep(off={"i0": (0, "y", 9.0, 0)}) is None  # it failed without the switch too
    assert not replay.verdict(SHAPES, *results(on={"i0": bad}), real=True)["keep"] and replay.verdict(SHAPES, *results(ms=90.0), any_speed=True)["keep"]


def test_every_group_is_there():
    shapes = json.loads((ROOT / "tests/fixtures/net_shapes.json").read_text())
    every = [s for g in ("plain", "install", "closed") for s in shapes[g]]
    assert len(every) == len(set(every)) >= 60 and len(shapes["install"]) >= 15 and len(shapes["closed"]) == 2
