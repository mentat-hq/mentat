"""The changed areas picture (scripts/mockups/sidebyside.mjs): the actual screen, outlined, never two texts mixed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "uicheck"))
sys.path.insert(0, str(ROOT / "tests"))
from pngdiff import read_png  # noqa: E402
from test_png_mjs import node, png  # noqa: E402

EMBER, W, H = (212, 107, 46), 120, 90


def _screen(path, *marks):
    px = {(x, y): (230, 230, 230) for left, top, right, bottom in marks for x in range(left, right) for y in range(top, bottom)}
    rows = [[px.get((x, y), (24, 24, 24)) for x in range(W)] for y in range(H)]
    path.write_bytes(png(rows))
    return rows


def _areas(*marks):
    return json.loads(node("""
      const { changedAreas } = await import(process.argv[1] + "/scripts/mockups/sidebyside.mjs"), marks = JSON.parse(process.argv[2]);
      console.log(JSON.stringify(changedAreas(60, 60, (x, y) => marks.some(([l, t, r, b]) => x >= l && x < r && y >= t && y < b))));
    """, json.dumps(marks)))


def test_moved_text_is_outlined_and_the_screen_keeps_its_own_pixels(tmp_path):
    m, r, o = (tmp_path / n for n in ("m.png", "r.png", "o.png"))
    mock = _screen(m, (20, 30, 60, 36), (80, 70, 100, 76))
    real = _screen(r, (20, 20, 60, 26), (80, 70, 100, 76))  # the first moved up, the second stayed
    node("(await import(process.argv[1] + '/scripts/mockups/sidebyside.mjs')).sideBySide(...process.argv.slice(2));", m, r, o)
    w, h, px = read_png(o)
    assert (w, h) == (3 * W + 2 * 16, H + 22)

    def panel(i):
        at = lambda x, y: ((y + 22) * w + i * (W + 16) + x) * 3
        return [[tuple(px[at(x, y):at(x, y) + 3]) for x in range(W)] for y in range(H)]
    assert (panel(0), panel(1)) == (mock, real)
    changed = {(x, y): c for y, row in enumerate(panel(2)) for x, c in enumerate(row) if c != real[y][x]}
    assert changed and set(changed.values()) == {EMBER}
    # One outline around both places of the moved text, touching neither.
    assert (min(x for x, _ in changed), min(y for _, y in changed), max(x for x, _ in changed), max(y for _, y in changed)) == (14, 14, 65, 41)
    label = bytes((220, 200, 160))
    assert all(any(label in px[y * w * 3:][(i * (W + 16)) * 3:][:W * 3] for y in range(22)) for i in range(3))


def test_same_screens_have_no_outline():
    assert _areas() == []


def test_a_speck_gets_no_outline():
    assert _areas((20, 20, 23, 22)) == []
    assert _areas((20, 20, 25, 22)) == [[20, 20, 25, 22]]
