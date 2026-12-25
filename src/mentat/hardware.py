"""Hardware tiers: what mentat runs on this machine's GPU (or CPU), picked from VRAM.

| tier  | VRAM     | model           | context | jobs                                  |
| full  | 16 GB+   | qwen3.8:27b-q3  | 32k     | as today                              |
| full  | 12-15 GB | gemma4:12b      | 32k     | as today; the 16 GB model doesn't fit |
| small | 10-11 GB | qwen3.5:9b      | 16k     | as today; the checks are the safety net |
| small | 6-9 GB   | qwen3.5:4b      | 16k     | as today; the checks are the safety net |
| cpu   | <6 GB    | qwen3.5:4b      | 16k     | short; Edit first; Auto warns it's slow |

Models and contexts come from the table in models.py, which setup downloads from. All of them read pictures,
because people paste screenshots. Measured on odin:
docs/self-hosting-benchmark.md "Hardware tiers".

Overrides: MENTAT_HW=full|small|cpu forces a tier, MENTAT_VRAM_GB=N pretends the GPU has N GB (both are how
the tiers are simulated on a big GPU). The chosen tier exports MENTAT_MAX_CTX (and MENTAT_NUM_GPU=0 for a
simulated cpu tier) so workers the orchestrator starts follow it too.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass

from .models import TIERS, pick_tier
from .system import detect_gpu


@dataclass(frozen=True)
class HwTier:
    name: str
    label: str
    model: str
    context: int       # cap on num_ctx
    max_turns: int     # model steps per worker run
    mode: str          # the panel's starting mode: "auto" or "edit"
    vram_gb: float | None = None
    warning: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


MAX_TURNS_FULL = 200
SLOW = ("No usable GPU: mentat runs on the CPU and is slow (minutes per step). Ask and Edit work best; "
        "Auto is for short tasks.")


def pick(vram_gb: float | None, forced: str | None = None) -> HwTier:
    name = (forced or "").strip().lower()
    if name not in ("full", "small", "cpu"):
        name = "full" if (vram_gb or 0) >= 12 else "small" if (vram_gb or 0) >= 6 else "cpu"
    if name == "full":
        t = pick_tier(max(vram_gb or 0, 12))  # 12: this tier can be forced on any card
        return HwTier("full", "GPU", t.model, t.context, MAX_TURNS_FULL, "auto", vram_gb)
    if name == "small":
        t = pick_tier(min(max(vram_gb or 0, 6), 11))
        return HwTier("small", "small GPU", t.model, t.context, MAX_TURNS_FULL, "auto", vram_gb,
                      "Small GPU: a smaller model with less context.")
    # 16k, not 8k: the worker's prompt and task alone need ~7.3k tokens, so at 8k no worker could start (#517).
    # Measured at 16k on a 4 vCPU box with a 12 GB cap: qwen3.5:4b plus a second small model peaked at 8.8 GB.
    # Not gated on RAM: inside WSL only about half the laptop's memory is visible, and 8 GB machines are unmeasured.
    t = pick_tier(None)
    return HwTier("cpu", "CPU", t.model, t.context, 40, "edit", vram_gb, SLOW)


def detect() -> HwTier:
    forced = os.environ.get("MENTAT_HW")
    sim = os.environ.get("MENTAT_VRAM_GB")
    if sim is not None:
        try:
            vram: float | None = float(sim)
        except ValueError:
            vram = None
    else:
        vram = detect_gpu()[1]
    return pick(vram, forced)


CONDUCTOR_CTX = 6144  # what the conductor gets of the context while a worker runs


def second_slot(tier: HwTier) -> bool:
    """Does the conductor get a slot of its own, so it answers while the worker writes? Off unless MENTAT_SECOND_SLOT=1, and
    only for the 16 GB model, the one it was measured with (Dec 25 2026: 7 to 9 s an answer, not 15).
    bench/ladder/second-slot-score.py decides by Dec 31 2026: on by default, or deleted."""
    return os.environ.get("MENTAT_SECOND_SLOT") == "1" and tier.name == "full" and (tier.vram_gb or 0) >= TIERS["large"].min_vram_gb


def conductor_ctx() -> int:
    """The conductor's context beside a running worker, or 0 when they share one slot."""
    return int(os.environ.get("MENTAT_CONDUCTOR_CTX") or 0)


def apply_env(tier: HwTier, simulated: bool = False) -> None:
    """Export the tier's limits so every Agent (front model and workers) follows them."""
    beside = CONDUCTOR_CTX if second_slot(tier) else 0
    os.environ["MENTAT_CONDUCTOR_CTX"] = str(beside or "")
    os.environ["MENTAT_MAX_CTX"] = str(tier.context - beside)  # both slots' chats must fit into the one context
    os.environ["MENTAT_MAX_TURNS"] = str(tier.max_turns)
    # On the CPU the first prompt alone can take minutes to read (a rented CPU run timed every task out at the
    # orchestrator's 180 s), so every Ollama wait is stretched.
    os.environ["MENTAT_SLOW"] = "6" if tier.name == "cpu" else os.environ.get("MENTAT_SLOW", "")
    if simulated and tier.name == "cpu":
        os.environ["MENTAT_NUM_GPU"] = os.environ.get("MENTAT_NUM_GPU") or "0"


def max_ctx(num_ctx: int) -> int:
    try:
        cap = int(os.environ.get("MENTAT_MAX_CTX") or 0)
    except ValueError:
        cap = 0
    return min(num_ctx, cap) if cap > 0 else num_ctx


def wait(seconds: float) -> float:
    """An Ollama timeout, stretched on a slow tier (MENTAT_SLOW, set by apply_env for the CPU tier)."""
    try:
        return seconds * max(1.0, float(os.environ.get("MENTAT_SLOW") or 1))
    except ValueError:
        return seconds


def max_turns(default: int) -> int:
    try:
        return int(os.environ.get("MENTAT_MAX_TURNS") or default)
    except ValueError:
        return default
