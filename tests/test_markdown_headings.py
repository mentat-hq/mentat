"""media/markdown.js: a list right under a heading has all its bullets or numbers."""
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


LINK = '<a class="file-link" data-path="%s">%s</a>'


@pytest.mark.parametrize("text, want", [
    ("`out/a_b_c.png`", "<code>" + LINK % ("out/a_b_c.png", "out/a_b_c.png") + "</code>"),
    ("![Yield *now*](yield.PNG)", LINK % ("yield.PNG", "Yield *now*")),
    ("![](yield.png)", LINK % ("yield.png", "yield.png")),
    ("[see a.py:12](out/v1.js:2/yield.png)", LINK % ("out/v1.js:2/yield.png", "see a.py:12")),
    ("[`yield.png`](out/yield.png)", LINK % ("out/yield.png", "yield.png")),
])
def test_a_picture_is_a_link(text, want):
    assert html(text) == want


@pytest.mark.parametrize("text", ["`*.png`", "`plot.py a.png`", "`https://x.org/a.png`", "`.png`", "[a](https://x.org/a.png)", "[a](b.py)",
                                  '`a"onclick="b.png`', '[a](b"onclick="c.png)', "```\na.png\n```", "`a.png.py`", "`[a](b.png)`",
                                  "[a](//host/a.png)", "[a](/\\host/a.png)", "`\\\\host\\share\\a.png`"])
def test_what_is_no_single_picture_stays_text(text):
    assert "<a " not in html(text) and "\x00" not in html(text)
