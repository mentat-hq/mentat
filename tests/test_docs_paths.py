"""Every file of this repository that the docs name is there. Plans, studies and decisions tell how it was, so they aren't checked."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PAST = {"switch-graveyard.md", "self-hosting-benchmark.md"}  # they name files that are gone
EXAMPLES = {"checkout.py"}  # a file of the reader's project
DOCS = [p for p in sorted([*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]) if p.name not in PAST]
# `src/mentat/web.py`, `web.py`, `views/Files.tsx`. Not `~/.config/x.json`, `<id>.json`, `NAME.json` or a command.
NAMED = re.compile(r"`((?:[\w.-]+/)*[A-Za-z_][\w.-]*\.(?:py|mjs|js|ts|tsx|css|sh|ps1|yml))(?:::\w+|:\d+(?:-\d+)?)?`")
FILES = {p for p in (str(p.relative_to(ROOT)) for d in ("src", "tests", "ui/src", "scripts", "bench", "docs", ".github", ".githooks", ".claude")
                     for p in (ROOT / d).rglob("*.*")) if "node_modules" not in p} | {
    str(p.relative_to(ROOT)) for d in (ROOT, ROOT / "ui") for p in d.iterdir()}


def missing(text: str) -> list[str]:
    return sorted({name for name in NAMED.findall(text) if name not in EXAMPLES and not any(f == name or f.endswith("/" + name) for f in FILES)})


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_named_files_exist(doc):
    assert missing(doc.read_text(encoding="utf-8")) == []


def test_a_wrong_name_is_found():
    assert missing("`web.py`, `src/mentat/web.py:12`, `tests/test_web.py::test_x`, `~/.local/x.py`, `ui/build.mjs`, `nowhere/web.py` and `panel/Gone.tsx`") == ["nowhere/web.py", "panel/Gone.tsx"]
