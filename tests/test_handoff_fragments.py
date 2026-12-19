"""handoff.d keeps per-PR status notes out of the shared HANDOFF.md (a new file never conflicts)."""
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "handoff.d"


def test_every_fragment_is_small_and_has_a_title():
    files = sorted(D.glob("*.md"))
    assert (D / "README.md").exists()
    for f in files:
        text = f.read_text()
        assert len(text.encode()) <= 2000, f"{f.name}: keep fragments under 2000 bytes"
        assert text.startswith("# "), f"{f.name}: start with '# <topic> (<date>, <agent>)'"
