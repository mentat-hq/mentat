"""The changed areas picture (scripts/mockups/sidebyside.py): the actual screen, outlined, never two texts mixed."""
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "mockups"))
import sidebyside


def _screen(path, *marks):
    im = Image.new("RGB", (120, 90), (24, 24, 24))
    for box in marks:
        im.paste((230, 230, 230), box)
    im.save(path)
    return im


def test_moved_text_is_outlined_and_the_screen_keeps_its_own_pixels(tmp_path):
    m, r, o = (tmp_path / n for n in ("m.png", "r.png", "o.png"))
    _screen(m, (20, 30, 60, 36), (80, 70, 100, 76))
    real = _screen(r, (20, 20, 60, 26), (80, 70, 100, 76))  # the first moved up, the second stayed
    sidebyside.main(str(m), str(r), str(o))
    panel = Image.open(o).crop((2 * (120 + 16), 22, 2 * (120 + 16) + 120, 22 + 90))
    changed = {(x, y) for x in range(120) for y in range(90) if panel.getpixel((x, y)) != real.getpixel((x, y))}
    assert changed and {panel.getpixel(p) for p in changed} == {sidebyside.EMBER}
    # One outline around both places of the moved text, touching neither.
    assert (min(x for x, _ in changed), min(y for _, y in changed), max(x for x, _ in changed), max(y for _, y in changed)) == (14, 14, 65, 41)


def test_same_screens_have_no_outline(tmp_path):
    p = tmp_path / "a.png"
    im = _screen(p, (20, 20, 60, 26))
    assert sidebyside.changed_areas(im.convert("L").point(lambda v: 0)) == []


def test_a_speck_gets_no_outline():
    mask = Image.new("L", (60, 60))
    mask.paste(255, (20, 20, 23, 22))
    assert sidebyside.changed_areas(mask) == []
