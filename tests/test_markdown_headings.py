"""media/markdown.js: a list right under a heading has all its bullets or numbers."""
import json
import subprocess
from pathlib import Path

import pytest

MARKDOWN = Path(__file__).resolve().parents[1] / "src/mentat/page/media/markdown.js"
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


LINK = '<a class="file-link" role="link" tabindex="0" data-path="%s">%s</a>'


@pytest.mark.parametrize("text, want", [
    ("`out/a_b_c.png`", "<code>" + LINK % ("out/a_b_c.png", "out/a_b_c.png") + "</code>"),
    ("![Yield *now*](yield.PNG)", LINK % ("yield.PNG", "Yield *now*")),
    ("![](yield.png)", LINK % ("yield.png", "yield.png")),
    ("[see a.py:12](out/v1.js:2/yield.png)", LINK % ("out/v1.js:2/yield.png", "see a.py:12")),
    ("[`yield.png`](out/yield.png)", LINK % ("out/yield.png", "yield.png")),
])
def test_a_picture_is_a_link(text, want):
    assert html(text) == want


@pytest.mark.parametrize("text", ["`*.png`", "`plot.py a.png`", "`https://x.org/a.png`", "`.png`", "[a](file:///a.png)", "[a](~/b.py)",
                                  '`a"onclick="b.png`', '[a](b"onclick="c.png)', "```\na.png\n```", "`a.png.py`", "`[a](b.png)`",
                                  "[a](//host/a.png)", "[a](/\\host/a.png)", "`\\\\host\\share\\a.png`"])
def test_what_is_no_single_picture_stays_text(text):
    assert "<a " not in html(text) and "\x00" not in html(text)


def file(path, line=0, shown=""):
    return f'<a class="file-link" role="link" tabindex="0" data-path="{path}"' + (f' data-line="{line}"' if line else "") + f">{shown or path}</a>"


def web(url, shown="", site=""):
    url = url.replace("&", "&amp;")
    return f'<a class="web-link" href="{url}">{shown or url}' + (f' <span class="link-site">{site}</span>' if site else "") + "</a>"


@pytest.mark.parametrize("text, want", [
    ("In src/a.py:42.", "In " + file("src/a.py", 42, "src/a.py:42") + "."),
    ("a.py:42-50, b.py:3:5", file("a.py", 42, "a.py:42-50") + ", " + file("b.py", 3, "b.py:3:5")),
    ("main.go:12 Dockerfile:3", file("main.go", 12, "main.go:12") + " " + file("Dockerfile", 3, "Dockerfile:3")),
    ("/home/me/x.py:3 ../y.py:4", file("/home/me/x.py", 3, "/home/me/x.py:3") + " " + file("../y.py", 4, "../y.py:4")),
    ("`src/a.py:42`", "<code>" + file("src/a.py", 42, "src/a.py:42") + "</code>"),
    ("`src/a.py`", "<code>" + file("src/a.py") + "</code>"),
    ("[the loop](src/a.py:42)", file("src/a.py", 42, "the loop")),
    ("[a.py:42](src/a.py:42)", file("src/a.py", 42, "a.py:42")),
    ("[a](b.py)", file("b.py", 0, "a")),
    ("[src/a.py:42](src/a.py#L42)", file("src/a.py", 42, "src/a.py:42")),
])
def test_a_file_is_a_link(text, want):
    assert html(text) == want


@pytest.mark.parametrize("text, want", [
    ("See https://x.org/a.", "See " + web("https://x.org/a") + "."),
    ("**https://x.org/a**", "<strong>" + web("https://x.org/a") + "</strong>"),
    ("<https://x.org/a>", web("https://x.org/a")),
    ("(https://x.org/a_(b)), ok", "(" + web("https://x.org/a_(b)") + "), ok"),
    ("https://x.org/?a=1&b=2", web("https://x.org/?a=1&b=2")),
    ("https://x.org/a.py:42", web("https://x.org/a.py:42")),
    ("http://localhost:8000/x", web("http://localhost:8000/x")),
    ("[docs](https://www.x.org/a)", web("https://www.x.org/a", "docs", "x.org")),
    ("[docs](https://x.org/a_(b))", web("https://x.org/a_(b)", "docs", "x.org")),
    ("[README.md](https://x.org/a)", web("https://x.org/a", "README.md", "x.org")),
    ("[x.org](https://x.org/a)", web("https://x.org/a", "x.org")),
    ("[a\u202eb](https://x.org/a)", web("https://x.org/a", "ab", "x.org")),
])
def test_a_web_address_is_a_link(text, want):
    assert html(text) == want


@pytest.mark.parametrize("url, words", [
    ("https://evil.org/", "google.com"), ("https://evil.org/", "https://google.com"), ("https://evil.org/", "goo\u200bgle.com"),
    ("https://x.org/?key=abc", "docs"), ("https://x.org/" + "a" * 100, "docs"), ("https://" + "a" * 40 + ".org/", "docs"),
    ("http://localhost:8000/", "docs"),
])
def test_words_that_could_mislead_stand_beside_the_whole_address(url, words):
    assert html(f"[{words}]({url})") == words.replace("\u200b", "") + " (" + web(url) + ")"


@pytest.mark.parametrize("url", [
    "https://me@evil.org/", "https://x.org@evil.org/", "https://xn--80ak6aa92e.com/", "https://\u0430pple.com/", "http://1.2.3.4/a",
    "http://2130706433/", "http://[::1]/a", "http://localhost/", "http://a.localhost:80/", "https://x.org/" + "a" * 2000,
    'https://x.org/a"onclick="b', "https://x.org\\@evil.org/", "ftp://x.org/a", "javascript:alert(1)", "data:text/html,a", "//x.org/a", "https://x.org/a<b",
])
def test_a_refused_address_stays_text(url):
    for text in (url, f"<{url}>", f"[docs]({url})"):
        assert "href" not in html(text) or html(text).split('href="')[1].split('"')[0] == "https://x.org/a"


@pytest.mark.parametrize("text", ["`a.py`", "src/a.py is big", "~/x.py:3", "C:\\x\\a.py:3", "api.example.com:8080", "at 10:30", "a.py:1234567",
                                  "`//host/a.py`", "`https://x.org/a`", "```\nsrc/a.py:3 https://x.org\n```", "PR #12", "24c8ee2"])
def test_what_is_no_link_stays_text(text):
    assert "<a " not in html(text)


def known(paths, text):
    js = """global.window = {}; require(process.argv[1]); const md = window.mentatMd, [paths, text] = JSON.parse(process.argv[2]);
    md.setFiles(["old/gone.py"]); md.setFiles(paths.slice(0, 1)); paths.forEach(md.addFile);
    console.log(md.renderMarkdown(text, false));"""
    return subprocess.run(["node", "-e", js, str(MARKDOWN), json.dumps([paths, text])], capture_output=True, text=True, check=True).stdout.strip()


def test_a_name_alone_leads_to_the_one_file_of_this_chat_that_has_it():
    link = '<a class="file-link" role="link" tabindex="0" data-path="src/a.py"%s data-tip="src/a.py">%s</a>'
    assert known(["src/a.py"], "`a.py`") == "<code>" + link % ("", "a.py") + "</code>"
    assert known(["src/a.py"], "a.py:4") == link % (' data-line="4"', "a.py:4")
    assert known(["a.py"], "`a.py`") == "<code>" + file("a.py") + "</code>"
    for paths in (["src/a.py", "a.py"], ["src/a.py", "lib/a.py", "b/a.py"], ["src/b.py"], []):  # none, or more than one
        assert known(paths, "`a.py`") == "<code>a.py</code>"
        assert known(paths, "a.py:4") == file("a.py", 4, "a.py:4")
    assert known(["src/a.py"], "a.py is `gone.py`") == "a.py is <code>gone.py</code>"
    assert 'data-path="x&quot; onclick=&quot;/&lt;b&gt;/a.py"' in known(['x" onclick="/<b>/a.py'], "`a.py`")


def test_a_mark_in_the_text_is_not_taken_for_a_kept_link():
    assert html("\0CODE0\0 `a`") == "CODE0 <code>a</code>"


def test_an_answer_that_grows_never_loses_words():
    js = """global.window = {}; require(process.argv[1]); const text = JSON.parse(process.argv[2]);
    const plain = (n) => window.mentatMd.renderMarkdown(text.slice(0, n), true).replace(/<[^>]*>/g, "");
    let was = "", bad = [];
    for (let n = 1; n <= text.length; n++) { const now = plain(n); if (!now.startsWith(was.trimEnd())) bad.push([was, now]); was = now; }
    console.log(JSON.stringify([bad, was]));"""
    text = "See [the docs](https://x.org/a_(b)) in [a.py:4](src/a.py:4), handlers[name](event) and x[0] or - [ ] done, [open words."
    out = subprocess.run(["node", "-e", js, str(MARKDOWN), json.dumps(text)], capture_output=True, text=True, check=True).stdout
    bad, last = json.loads(out)
    assert bad == [] and "the docs x.org in a.py:4, handlers[name](event) and x[0]" in last


def test_long_input_takes_no_long_time():
    n = 20_000
    for text in ("https://x.org/" + ")" * n, "https://x.org/" + ")." * n, "https://x.org/" + "*_" * n + "a", "(" * n + "https://x.org" + ")" * n,
                 "a/" * n, "a." * n, "a-" * n + ".py", "[a](" * n):
        js = "global.window = {}; require(process.argv[1]); const t = Date.now(); const text = require('fs').readFileSync(0, 'utf8'); for (const grows of [false, true]) window.mentatMd.renderMarkdown(text, grows); console.log(Date.now() - t)"
        took = subprocess.run(["node", "-e", js, str(MARKDOWN)], input=text, capture_output=True, text=True, check=True).stdout
        assert int(took) < 1500, text[:30]


def test_the_star_of_a_significant_number_makes_nothing_lean():
    got = html("- so this is significant*. If all\n- D3 is above D2 (p < 0.001*)\n- D1 is above D2 (p = 0.002*), and *this* leans")
    assert got.count("<em>") == 1 and "<em>this</em>" in got and got.count("*") == 3
