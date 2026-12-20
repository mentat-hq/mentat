"""Hardware tiers: model, reviewer and limits picked from VRAM (src/mentat/hardware.py)."""

from __future__ import annotations

from mentat import hardware, ollama


def test_tiers_by_vram():
    assert hardware.pick(16).name == "full" and hardware.pick(16).model == "gemma4:12b"
    assert hardware.pick(12).reviewer == "auto"
    small = hardware.pick(8)
    assert small.name == "small" and small.model == "qwen3.5:4b" and small.reviewer == "off"
    assert hardware.pick(11).model == "qwen3.5:9b"
    cpu = hardware.pick(None)
    assert cpu.name == "cpu" and cpu.mode == "edit" and cpu.max_turns < 200 and "slow" in cpu.warning
    assert hardware.pick(4).name == "cpu"
    assert cpu.context == 16384  # #517: 8k cannot hold the worker prompt (~7.3k tokens)
    assert hardware.pick(16, "cpu").name == "cpu"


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
    assert ollama.chat_options(32768) == {"num_ctx": 32768}
    hardware.apply_env(hardware.pick(None, "cpu"), simulated=True)
    assert ollama.chat_options(32768) == {"num_ctx": 16384, "num_gpu": 0}
    assert hardware.max_turns(200) == 40


def test_cpu_tier_stretches_ollama_waits(monkeypatch):
    for k in ("MENTAT_SLOW", "MENTAT_MAX_CTX", "MENTAT_MAX_TURNS", "MENTAT_NUM_GPU"):
        monkeypatch.setenv(k, "")
    hardware.apply_env(hardware.pick(12, "full"))
    assert hardware.wait(180) == 180
    hardware.apply_env(hardware.pick(0, "cpu"))
    assert hardware.wait(180) > 180 * 4  # a rented CPU run timed out at 180 s before any reply
