"""A tiny shop with reported bugs, for trying the agent right after setup (#731)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from . import hardware
from .demo_files import PROMPT, SHOP, TRY_MD

DEFAULT_PATH = Path.home() / "mentat-demo"
SOURCE = "git+https://github.com/mentat-hq/mentat"

# The calculator demo that came before the shop: replaced in place while untouched, removed by --reset.
OLD_DEMO = {"calc.py": "c78fcab7a37d97cbcf0ff42addc06872ea2980a9a26fb470754614367e9f2e67",
            "test_calc.py": "8e1368741416f48ec05aa78f51932413897c468d14b23e52915e0677c3ef86f0"}

SCORE = ("On mentat's own code, real changes are much harder: it finished 11 of 67 tries (Dec 2026).")
_GPU_WATCH = "Everything runs on your own computer: watch the GPU with `nvidia-smi` while it works."
_CPU_WATCH = ("Everything runs on your own computer in CPU mode, where this demo has not been measured: expect fewer "
              "fixes and long waits. Watch it with `htop` or Task Manager while it works.")


def self_cmd() -> str:
    """How to call this tool again: the installed command, or uvx from GitHub."""
    return "mentat" if shutil.which("mentat") else f"uvx --from {SOURCE} mentat"


def try_md(tier: hardware.HwTier | None = None) -> str:
    """Return TRY.md tailored to the active hardware tier."""
    active = tier or hardware.detect()
    return TRY_MD.format(prompt=PROMPT, score=SCORE, watch=_CPU_WATCH if active.name == "cpu" else _GPU_WATCH)


def is_old_demo(path: Path) -> bool:
    """The calculator demo exactly as it was written, so nobody's work is lost by replacing it."""
    try:
        return {f.name for f in path.iterdir()} - {"__pycache__"} == {*OLD_DEMO, "TRY.md"} and all(
            hashlib.sha256((path / n).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == h
            for n, h in OLD_DEMO.items())
    except OSError:
        return False


def create(path: Path = DEFAULT_PATH, reset: bool = False, tier: hardware.HwTier | None = None) -> bool:
    """Write the demo files. Leaves an existing folder alone unless reset. Returns True if written."""
    old = path.is_dir() and is_old_demo(path)
    if path.exists() and any(path.iterdir()) and not (reset or old):
        return False
    write(path, tier)
    return True


def write(path: Path, tier: hardware.HwTier | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for name in OLD_DEMO:
        (path / name).unlink(missing_ok=True)
    for name, text in {**SHOP, "TRY.md": try_md(tier)}.items():
        (path / name).write_text(text, encoding="utf-8")
