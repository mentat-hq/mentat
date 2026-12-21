"""A tiny project with known bugs, for trying the agent right after setup."""

from __future__ import annotations

import shutil
from pathlib import Path

from . import hardware

DEFAULT_PATH = Path.home() / "mentat-demo"
SOURCE = "git+https://github.com/mentat-hq/mentat"

FILES = {
    "calc.py": '''def add(a, b):
    return a - b


def average(numbers):
    return sum(numbers) / len(numbers)


def is_even(n):
    return n % 2 == 1
''',
    "test_calc.py": '''import unittest

from calc import add, average, is_even


class TestCalc(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_average(self):
        self.assertEqual(average([1, 2, 3, 4]), 2.5)

    def test_average_empty_is_zero(self):
        self.assertEqual(average([]), 0)

    def test_is_even(self):
        self.assertTrue(is_even(4))
        self.assertFalse(is_even(7))


if __name__ == "__main__":
    unittest.main()
''',
    "TRY.md": '''# Try the local AI agent

This folder has a small Python file with bugs and tests that show them.
Click the Mentat icon in VS Code's left bar and paste these one at a time.

1. **Find and fix**
   > Run the tests with `python3 -m unittest`, then fix the bugs in calc.py until they pass.

   Mentat asks before running commands and before each edit: click Accept.

2. **Explain**
   > Explain what each function in calc.py does, in one line each.

3. **Add a feature**
   > Add a median function to calc.py with tests, then run the tests.

Everything runs on your own computer: watch the GPU with `nvidia-smi` while it works.

Start over any time with `mentat demo --reset`.
''',
}


def self_cmd() -> str:
    """How to call this tool again: the installed command, or uvx from GitHub."""
    return "mentat" if shutil.which("mentat") else f"uvx --from {SOURCE} mentat"


_GPU_WATCH = "Everything runs on your own computer: watch the GPU with `nvidia-smi` while it works."
_CPU_WATCH = (
    "Everything runs on your own computer in CPU mode (expect slower replies — Ask and Edit work best). "
    "Watch it with `htop` or Task Manager while it works."
)


def try_md(tier: hardware.HwTier | None = None) -> str:
    """Return TRY.md tailored to the active hardware tier."""
    active = tier or hardware.detect()
    text = FILES["TRY.md"]
    if active.name == "cpu":
        return text.replace(_GPU_WATCH, _CPU_WATCH)
    return text


def create(path: Path = DEFAULT_PATH, reset: bool = False, tier: hardware.HwTier | None = None) -> bool:
    """Write the demo files. Leaves an existing folder alone unless reset. Returns True if written."""
    if path.exists() and any(path.iterdir()) and not reset:
        return False
    path.mkdir(parents=True, exist_ok=True)
    for name, text in FILES.items():
        content = try_md(tier) if name == "TRY.md" else text
        (path / name).write_text(content)
    return True
