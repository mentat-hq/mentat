import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import decisions_index as di  # noqa: E402


def test_index_is_current_and_every_decision_has_the_parts():
    assert (di.D / "README.md").read_text() == di.build(), "run: python3 scripts/decisions_index.py"
    for f in di.D.glob("[0-9]*-*.md"):
        t = f.read_text()
        assert t.startswith("# ") and "**Decision:**" in t and "**Why:**" in t, f.name


def test_readme_decisions_block_is_current():
    readme_text = di.README.read_text()
    assert di.DECISIONS_START in readme_text and di.DECISIONS_END in readme_text
    assert readme_text == di.update_readme(readme_text), "run: python3 scripts/decisions_index.py"


def test_references_doc_exists_is_concise_and_links_resolve():
    refs = di.ROOT / "docs" / "references.md"
    assert refs.exists()
    text = refs.read_text()
    assert len(text.splitlines()) <= 120
    for target in re.findall(r"\]\(([^)]+\.md)\)", text):
        assert (refs.parent / target).resolve().exists(), f"broken link in docs/references.md: {target}"
