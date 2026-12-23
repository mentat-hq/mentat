"""Model tiers and picking the one that fits the machine."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Tier:
    name: str
    model: str
    download_gb: float
    min_vram_gb: float  # GPU memory needed to keep the whole model on the GPU
    context: int  # context window Ollama is set to for this tier
    summary: str  # where each model downloads from: model_sources.json (sources.py)


TIERS: dict[str, Tier] = {
    # Same model and context as hardware.py's cpu tier, so setup downloads what the agent will actually run (#493).
    # 16k: at 8k a worker cannot start (#517).
    "cpu": Tier(
        "cpu", "qwen3.5:4b", 3.4, 0, 16384,
        "No GPU, or one under 6 GB. Slow without a GPU (minutes per step); short edits and questions.",
    ),
    "small": Tier(
        "small", "qwen3:8b", 5.2, 6, 16384,
        "6-12 GB GPUs. Quick edits and questions; weak at long multi-step tasks.",
    ),
    "medium": Tier(
        "medium", "gemma4:12b", 9.6, 12, 32768,
        "12-15 GB GPUs. Quicker and weaker than the 16 GB model; reads screenshots.",
    ),
    "large": Tier(
        # 14.6 GB at its peak on a 16 GB card with a desktop on it (odin, Dec 23), so 15.5: such a card reports 16.0.
        "large", "qwen3.8:27b-q3", 14.1, 15.5, 32768,
        "16 GB+ GPUs. Strongest at code, slower to write; reads screenshots.",
    ),
}

ORDER = ["cpu", "small", "medium", "large"]

# Models that can also read images (screenshots, diagrams) and call tools, per tier.
VISION: dict[str, tuple[str, float]] = {
    "cpu": ("qwen3.5:4b", 3.4),  # already reads images
    "small": ("qwen3.5:9b", 6.6),
    "medium": ("gemma4:12b", 9.6),
    "large": ("qwen3.8:27b-q3", 14.1),  # already reads images
}


def pick_tier(vram_gb: float | None) -> Tier:
    """Largest tier whose model fits entirely in GPU memory; cpu without a GPU or under 6 GB (as hardware.pick)."""
    best = TIERS["cpu"]
    if vram_gb is None:
        return best
    for name in ORDER:
        if vram_gb >= TIERS[name].min_vram_gb:
            best = TIERS[name]
    return best


def get_tier(name: str | None, vram_gb: float | None, vision: bool = False) -> Tier:
    if name in (None, "", "auto"):
        tier = pick_tier(vram_gb)
    elif name not in TIERS:
        raise ValueError(f"unknown tier {name!r}; choose from {', '.join(ORDER)} or auto")
    else:
        tier = TIERS[name]
    if vision:
        model, gb = VISION[tier.name]
        tier = replace(tier, model=model, download_gb=gb, summary="Reads images as well as code.")
    return tier
