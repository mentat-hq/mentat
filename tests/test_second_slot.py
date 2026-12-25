"""MENTAT_SECOND_SLOT=1: the conductor's calls get a slot of their own while a worker runs."""
import os
import threading
import types

import pytest

from mentat import engine, gpuqueue, gputurn, hardware, llamacpp, llm, orchestrator


@pytest.fixture
def two(monkeypatch):
    for k in ("MENTAT_CONDUCTOR_CTX", "MENTAT_MAX_CTX", "MENTAT_MAX_TURNS", "MENTAT_SLOW"):
        monkeypatch.setenv(k, "")  # registers a restore, since apply_env writes os.environ
    monkeypatch.setenv("MENTAT_SECOND_SLOT", "1")
    hardware.apply_env(hardware.pick(16))


def test_only_a_16_gb_card_gets_it(two, monkeypatch):
    assert "parallel = 2\nkv-unified = true\nkv-unified-per-slot = 26624\ncache-idle-slots = false\n" in engine.preset([], hardware.pick(16))
    assert (os.environ["MENTAT_MAX_CTX"], hardware.conductor_ctx()) == ("26624", 6144)
    for vram in (12, 8, None):
        hardware.apply_env(hardware.pick(vram))
        assert "parallel = 1\n" in engine.preset([], hardware.pick(vram)) and not hardware.conductor_ctx()
        assert os.environ["MENTAT_MAX_CTX"] == str(hardware.pick(vram).context)
    monkeypatch.delenv("MENTAT_SECOND_SLOT")
    hardware.apply_env(hardware.pick(16))
    assert "parallel = 1\n" in engine.preset([], hardware.pick(16)) and os.environ["MENTAT_MAX_CTX"] == "32768"
    assert "id_slot" not in llamacpp.request(llm.body("m", [], 8192))


def test_the_conductor_moves_over_only_beside_a_worker(two, monkeypatch):
    sent = []

    def reply(payload, *a):
        sent.append(llamacpp.request(payload))
        return {"message": {"role": "assistant", "content": "ok"}, "prompt_eval_count": 5}
    monkeypatch.setattr(llm, "chat_streamed", reply)
    long = [{"role": "user", "content": "Fix it."}, *[{"role": "assistant", "content": "word " * 400}, {"role": "user", "content": "go on"}] * 15]
    boss = types.SimpleNamespace(_chat_fn=orchestrator._default_chat, front_model="m", active_worker=None,
                                 _wait_reading=lambda th, n: th.join(), _stop_seen=lambda: False)
    orchestrator.Orchestrator._front_call(boss, long)
    boss.active_worker = object()
    orchestrator.Orchestrator._front_call(boss, long)
    alone, beside = sent
    assert alone["id_slot"] == 0 and beside["id_slot"] == 1 and beside["max_tokens"] == 1536 and "max_tokens" not in alone
    size = [sum(len(m["content"]) for m in s["messages"]) for s in sent]
    assert size[1] < 6144 * 4 < size[0]  # its chat is cut down to its own small window
    assert llamacpp.request(llm.body("m", [], 8192))["id_slot"] == 0  # the worker's calls
    first = "A long bug report. " * 700  # it is never cut, so it can't fit into the small slot
    orchestrator.Orchestrator._front_call(boss, [{"role": "user", "content": first}, *long[1:]])
    assert sent[-1]["id_slot"] == 0 and sent[-1]["messages"][0]["content"] == first


@pytest.mark.parametrize("slots", [1, 2])
def test_both_calls_share_the_gpu_lock(two, tmp_path, monkeypatch, slots):
    fcntl = pytest.importorskip("fcntl")
    lock = tmp_path / "gpu.lock"
    lock.touch()
    monkeypatch.setattr(gpuqueue, "LOCK", str(lock))
    if slots == 1:
        monkeypatch.setenv("MENTAT_CONDUCTOR_CTX", "")

    def free():
        with open(lock, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            return True
    conn = types.SimpleNamespace(timeout=5, auto_open=1)
    worker = gputurn.turn(conn, iter([{"n": 1}, {"n": 2}]))
    asked = gputurn.turn(conn, iter([{"n": 3}, {"n": 4}]))
    assert next(worker) == {"n": 1} and not free()
    if slots == 1:
        assert next(asked) == {"progress": {}}  # it waits for its turn
        assert list(worker) == [{"n": 2}] and list(asked) == [{"n": 3}, {"n": 4}]
    else:
        assert next(asked) == {"n": 3} and list(worker) == [{"n": 2}]
        assert not free()  # the conductor's call still runs, so no other job may start
        asked.close()  # stopped halfway
    assert free() and not gputurn._mine


def test_many_calls_leave_the_lock_free(two, tmp_path, monkeypatch):
    pytest.importorskip("fcntl")
    lock = tmp_path / "gpu.lock"
    lock.touch()
    monkeypatch.setattr(gpuqueue, "LOCK", str(lock))
    conn, got = types.SimpleNamespace(timeout=5, auto_open=1), []

    def call():
        for _ in range(50):
            got.extend(gputurn.turn(conn, iter([{"n": 1}])))
    threads = [threading.Thread(target=call) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert got == [{"n": 1}] * 200 and not gputurn._mine
