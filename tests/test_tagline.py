"""mentat's line is the same in the terminal, on the panel's new chat and in the README."""
import os
from pathlib import Path

import pytest

from mentat import banner

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("file", ["ui/src/panel/quotes.ts", "README.md", "docs/header/draw.py"])
def test_same_line_everywhere(file):
    said = (ROOT / file).read_text(encoding="utf-8")
    assert all(half in said for half in banner.TAGLINE.split(". "))


@pytest.mark.parametrize("columns, shown", [(80, True), (40, False)])
def test_the_line_needs_room(monkeypatch, columns, shown):
    monkeypatch.setattr(banner.shutil, "get_terminal_size", lambda *a: os.terminal_size((columns, 24)))
    assert (banner.TAGLINE in banner._name("0.2.736", False)) is shown
