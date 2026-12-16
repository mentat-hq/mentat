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
    summary: str
    hf: str = ""  # Hugging Face model (checked to call tools) for networks that block ollama.com
    docker: str = ""  # same model from Docker Hub's ai/ models: "ai/<name>:<tag>@<modelfile family>"


TIERS: dict[str, Tier] = {
    "small": Tier(
        "small", "qwen3:8b", 5.2, 6, 16384,
        "6-12 GB GPUs or CPU only. Quick edits and questions; weak at long multi-step tasks.",
        "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
        "ai/qwen3:8b-q4_K_M@qwen3",
    ),
    "medium": Tier(
        "medium", "gpt-oss:20b", 13, 14, 32768,
        "14-20 GB GPUs. Reliable tool calling; good everyday agent.",
        "hf.co/Qwen/Qwen3-14B-GGUF:Q4_K_M",  # gpt-oss from HF has no tool support in Ollama
        "ai/gpt-oss:20b@gpt-oss",
    ),
    "large": Tier(
        "large", "qwen3-coder:30b", 19, 22, 32768,
        "22 GB+ GPUs (or 16 GB GPU + 48 GB RAM, slower). Strongest at code.",
        "hf.co/Qwen/Qwen3-14B-GGUF:Q4_K_M",  # Qwen3-Coder from HF calls tools unreliably
        "ai/qwen3-coder:30b-a3b-q4_K_M@qwen3-coder",
    ),
}

ORDER = ["small", "medium", "large"]

# Ollama library name -> Hugging Face copy, for `mentat use` on blocked networks.
HF_MIRRORS = {t.model: t.hf for t in TIERS.values() if t.hf}
DOCKER_MIRRORS = {t.model: t.docker for t in TIERS.values() if t.docker}

# Models that can also read images (screenshots, diagrams) and call tools, per tier.
VISION: dict[str, tuple[str, float]] = {
    "small": ("qwen3-vl:4b", 3.3),
    "medium": ("qwen3-vl:8b", 6.2),
    "large": ("qwen3-vl:30b", 20),
}


def pick_tier(vram_gb: float | None) -> Tier:
    """Largest tier whose model fits entirely in GPU memory; small without a GPU."""
    best = TIERS["small"]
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
        tier = replace(tier, model=model, download_gb=gb, summary="Reads images as well as code.", hf="", docker="")
    return tier
