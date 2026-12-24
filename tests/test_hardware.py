"""Hardware tiers: model and limits picked from VRAM (src/mentat/hardware.py)."""

from __future__ import annotations

from mentat import hardware, llm


def test_tiers_by_vram():
    assert hardware.pick(16).name == "full" and hardware.pick(16).model == "qwen3.8:27b-q3"
    for vram in (12, 15):  # the 16 GB model doesn't fit there
        assert hardware.pick(vram).name == "full" and hardware.pick(vram).model == "gemma4:12b"
    assert hardware.pick(None, "full").model == "gemma4:12b" and hardware.pick(8, "full").context == 32768
    small = hardware.pick(8)
    assert small.name == "small" and small.model == "qwen3.5:4b"
    assert hardware.pick(11).model == "qwen3.5:9b"
    cpu = hardware.pick(None)
    assert cpu.name == "cpu" and cpu.mode == "edit" and cpu.max_turns < 200 and "slow" in cpu.warning
    assert hardware.pick(4).name == "cpu"
    assert cpu.context == 16384  # #517: 8k cannot hold the worker prompt (~7.3k tokens)
    assert hardware.pick(16, "cpu").name == "cpu"
    assert hardware.pick(24, "small").model == "qwen3.5:9b"  # forced: still one of the small tier's two models
    assert hardware.pick(None, "small").model == hardware.pick(4, "small").model == "qwen3.5:4b"


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("MENTAT_VRAM_GB", "8")
    monkeypatch.delenv("MENTAT_HW", raising=False)
    assert hardware.detect().name == "small"
    monkeypatch.setenv("MENTAT_HW", "cpu")
    assert hardware.detect().name == "cpu"


def test_caps_reach_every_request(monkeypatch):
    for k in ("MENTAT_MAX_CTX", "MENTAT_MAX_TURNS", "MENTAT_NUM_GPU"):
        monkeypatch.setenv(k, "")  # registers a restore, since apply_env writes os.environ
    monkeypatch.delenv("OLLAMA_CONTEXT_LENGTH", raising=False)
    assert llm.chat_options(32768) == {"num_ctx": 32768}
    hardware.apply_env(hardware.pick(None, "cpu"), simulated=True)
    assert llm.chat_options(32768) == {"num_ctx": 16384, "num_gpu": 0}
    assert hardware.max_turns(200) == 40


def test_cpu_tier_stretches_ollama_waits(monkeypatch):
    for k in ("MENTAT_SLOW", "MENTAT_MAX_CTX", "MENTAT_MAX_TURNS", "MENTAT_NUM_GPU"):
        monkeypatch.setenv(k, "")
    hardware.apply_env(hardware.pick(12, "full"))
    assert hardware.wait(180) == 180
    hardware.apply_env(hardware.pick(0, "cpu"))
    assert hardware.wait(180) > 180 * 4  # a rented CPU run timed out at 180 s before any reply
