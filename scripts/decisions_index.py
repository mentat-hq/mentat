#!/usr/bin/env python3
"""Build docs/decisions/README.md (the index) from one-file-per-decision notes.

Each file is docs/decisions/YYYY-MM-DD-slug.md and starts with '# <title>'. Run `python3 scripts/decisions_index.py`
after adding one; tests/test_decisions.py fails if the index is stale. Add a new file per decision:
never edit the index by hand (it is generated, so it can't conflict in a way that matters: take either side and re-run).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "docs" / "decisions"


def _decision_files() -> list[Path]:
    return sorted(D.glob("[0-9]*-*.md"), reverse=True)


def build() -> str:
    rows = []
    for f in _decision_files():
        title = f.read_text().splitlines()[0].removeprefix("# ").strip()
        rows.append(f"- {f.name[:10]} [{title}]({f.name})")
    return ("# Decisions\n\nOne file per decision (date, decision, why, links), newest first. Add `YYYY-MM-DD-slug.md`, then run\n"
            "`python3 scripts/decisions_index.py`. Generated below; don't edit by hand.\n\n" + "\n".join(rows) + "\n")


if __name__ == "__main__":
    (D / "README.md").write_text(build())
