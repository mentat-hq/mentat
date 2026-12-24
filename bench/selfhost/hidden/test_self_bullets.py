"""Hidden test for `self-bullets`: a list right under a heading has all its bullets."""
import json
import subprocess
from pathlib import Path

import pytest

MARKDOWN = Path(__file__).resolve().parents[1] / "vscode-extension/media/markdown.js"
JS = "global.window = {}; require(process.argv[1]); console.log(window.mentatMd.renderMarkdown(JSON.parse(process.argv[2])))"


def html(text):
    return subprocess.run(["node", "-e", JS, str(MARKDOWN), json.dumps(text)], capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.parametrize("text, marks", [
    ("## Plan\n- a\n- b", ["\u2022", "\u2022"]),
    ("## Plan\n\n- a\n- b", ["\u2022", "\u2022"]),
    ("# Plan\n1. a\n2. b", ["1.", "2."]),
    ("### Plan\n* a", ["\u2022"]),
    ("Hi\n\n## One\n- a\n\n## Two\n  - b\n- c", ["\u2022"] * 3),
])
def test_every_item_under_a_heading_has_its_mark(text, marks):
    got = html(text)
    assert [x.split("</span>")[0] for x in got.split('<span class="li-mk">')[1:]] == marks
    assert "- " not in got and "* " not in got


def test_no_empty_line_comes_back_under_a_heading():
    assert '</h2><div class="li"' in html("## Plan\n\n- a")
    assert "<h2>Plan</h2>Text" in html("## Plan\n\nText")
