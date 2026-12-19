import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import decisions_index as di  # noqa: E402


def test_index_is_current_and_every_decision_has_the_parts():
    assert (di.D / "README.md").read_text() == di.build(), "run: python3 scripts/decisions_index.py"
    for f in di.D.glob("[0-9]*-*.md"):
        t = f.read_text()
        assert t.startswith("# ") and "**Decision:**" in t and "**Why:**" in t, f.name
