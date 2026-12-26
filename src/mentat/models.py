"""Model tiers and picking the one that fits the machine: the one table setup and the chat both use (#949)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tier:
    name: str
    model: str
    download_gb: float
    min_vram_gb: float  # GPU memory needed to keep the whole model on the GPU
    context: int  # context window Ollama is set to for this tier
    summary: str  # where each model downloads from: model_sources.json (sources.py)


TIERS: dict[str, Tier] = {
    # hardware.pick reads its model and context from here, so setup downloads what the chat runs (#493, #949).
    # Every model here reads pictures. 16k: at 8k a worker cannot start (#517).
    "cpu": Tier(
        "cpu", "qwen3.5:4b", 3.4, 0, 16384,
        "No GPU, or one under 6 GB. Slow without a GPU (minutes per step); short edits and questions.",
    ),
    "small": Tier(
        "small", "qwen3.5:4b", 3.4, 6, 16384,
        "6-9 GB GPUs. Quick edits and questions; weak at long multi-step tasks.",
    ),
    "small+": Tier(  # 8.5 GB at 16k context
        "small+", "qwen3.5:9b", 6.6, 10, 16384,
        "10-11 GB GPUs. Short tasks; clearly better than the 4b model.",
    ),
    "medium": Tier(
        "medium", "gemma4:12b", 9.6, 12, 32768,
        "12-15 GB GPUs. Quicker and weaker than the 16 GB model; reads screenshots.",
    ),
    "large": Tier(
        # 14.6 GB at its peak on a 16 GB card with a desktop on it (measured Dec 23), so 15.5: such a card reports 16.0.
        "large", "qwen3.8:27b-q3", 14.1, 15.5, 32768,
        "16 GB+ GPUs. Strongest at code, slower to write; reads screenshots.",
    ),
}

ORDER = ["cpu", "small", "small+", "medium", "large"]


def pick_tier(vram_gb: float | None) -> Tier:
    """Largest tier whose model fits entirely in GPU memory; cpu without a GPU or under 6 GB."""
    best = TIERS["cpu"]
    if vram_gb is None:
        return best
    for name in ORDER:
        if vram_gb >= TIERS[name].min_vram_gb:
            best = TIERS[name]
    return best


def get_tier(name: str | None, vram_gb: float | None) -> Tier:
    if name in (None, "", "auto"):
        return pick_tier(vram_gb)
    if name not in TIERS:
        raise ValueError(f"unknown tier {name!r}; choose from {', '.join(ORDER)} or auto")
    return TIERS[name]
