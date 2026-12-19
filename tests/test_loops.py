import os
import time

import pytest

from mentat import loops


def test_deadline_and_why_are_mandatory(tmp_path):
    with pytest.raises(ValueError):
        loops.open_loop(tmp_path, "gpu", "run", deadline=0)
    with pytest.raises(ValueError):
        loops.open_loop(tmp_path, "gpu", " ", deadline=time.time() + 60)
    with pytest.raises(ValueError):
        loops.open_loop(tmp_path, "bogus", "x", deadline=time.time() + 60)


def test_file_probe_done_and_result_copied(tmp_path):
    src, dst = tmp_path / "out.exit", tmp_path / "keep" / "out.txt"
    lid = loops.open_loop(tmp_path, "tmux", "bench", time.time() + 600, {"probe": "file", "path": str(src)},
                          on_done="read results", result_path=str(dst))
    assert loops.poll(tmp_path) == []
    src.write_text("0\n")
    assert [r["state"] for r in loops.poll(tmp_path)] == ["done"]
    assert dst.read_text() == "0\n"
    assert lid in loops.block(tmp_path) and "DONE" in loops.block(tmp_path)  # done is not collected
    assert loops.poll(tmp_path) == []  # not reported twice


def test_nonzero_exit_is_failed(tmp_path):
    f = tmp_path / "x.exit"
    f.write_text("3")
    loops.open_loop(tmp_path, "ssh", "job", time.time() + 60, {"probe": "file", "path": str(f)})
    assert loops.poll(tmp_path)[0]["state"] == "failed"


def test_pid_and_cmd_probes(tmp_path):
    loops.open_loop(tmp_path, "worker", "me", time.time() + 60, {"probe": "pid", "pid": os.getpid()})
    loops.open_loop(tmp_path, "ci", "ok", time.time() + 60, {"probe": "cmd", "cmd": "exit 0"})
    loops.open_loop(tmp_path, "ci", "wait", time.time() + 60, {"probe": "cmd", "cmd": "exit 1"})
    loops.open_loop(tmp_path, "ci", "bad", time.time() + 60, {"probe": "cmd", "cmd": "exit 7"})
    got = {r["why"]: r["state"] for r in loops.poll(tmp_path)}
    assert got == {"ok": "done", "bad": "failed"}


def test_deadline_makes_stale_and_unprobeable_promise_surfaces(tmp_path):
    now = time.time()
    loops.open_loop(tmp_path, "promise", "check twin results", now + 60)
    assert loops.poll(tmp_path, now=now) == []
    assert loops.poll(tmp_path, now=now + 120)[0]["state"] == "stale"
    assert "STALE" in loops.block(tmp_path)


def test_dead_probe_is_stale_not_dropped(tmp_path):
    loops.open_loop(tmp_path, "gpu", "x", time.time() + 60, {"probe": "nope"})
    assert loops.poll(tmp_path)[0]["state"] == "stale"


def test_collect_and_dismiss(tmp_path):
    f = tmp_path / "e"
    f.write_text("0")
    a = loops.open_loop(tmp_path, "tmux", "a", time.time() + 60, {"probe": "file", "path": str(f)})
    b = loops.open_loop(tmp_path, "promise", "b", time.time() + 60)
    assert not loops.collect(tmp_path, a)  # still open until polled
    loops.poll(tmp_path)
    assert loops.collect(tmp_path, a)
    assert loops.dismiss(tmp_path, b)
    assert not loops.dismiss(tmp_path, "nope")
    assert loops.block(tmp_path) == ""


def test_replay_survives_restart_and_bad_lines(tmp_path):
    lid = loops.open_loop(tmp_path, "gpu", "keep me", time.time() + 600)
    with open(loops.path_for(tmp_path), "a") as fh:
        fh.write("not json\n")
    assert loops.load(tmp_path)[lid]["state"] == "open"
    assert "keep me" in loops.block(tmp_path)


def test_block_is_capped(tmp_path):
    for i in range(25):
        loops.open_loop(tmp_path, "promise", f"p{i}", time.time() + 600)
    lines = loops.block(tmp_path).splitlines()
    assert len(lines) <= loops.BLOCK_LINES + 1
    assert "more" in lines[-1]
