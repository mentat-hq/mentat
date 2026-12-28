"""Looks at a web page or web slides the way a visitor would and says what is wrong with it.

    python bench/page_look.py FOLDER KIND OUT     KIND: page, table, loan or deck. Needs the playwright package and its Chromium.

Prints one JSON line: {"file", "bad": [what a visitor would trip over], "notes": [what only the reader judges]}. Pictures go to OUT.
"""
import itertools
import json
import os
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import Error, sync_playwright

# Text that is partly cut off: by a box that hides what sticks out, or by a window that can't scroll there.
CUT = """() => {
  const out = [], root = document.scrollingElement, walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  const hides = (e, axis) => ['hidden', 'clip'].includes(getComputedStyle(e)['overflow' + axis])
  while (walk.nextNode()) {
    const text = walk.currentNode.data.trim(), box = walk.currentNode.parentElement
    if (text.length < 2 || !box.checkVisibility({opacityProperty: true, visibilityProperty: true}) || box.closest('script,style,noscript,option')) continue
    let dots = false
    for (let e = box; e; e = e.parentElement) { const s = getComputedStyle(e); dots ||= s.textOverflow === 'ellipsis' || s.webkitLineClamp !== 'none' }
    if (dots) continue
    const range = document.createRange(); range.selectNodeContents(walk.currentNode)
    const r = range.getBoundingClientRect()
    if (r.width < 3 || r.height < 3) continue
    for (let e = box; e; e = e.parentElement) {
      const page = e === document.body || e === document.documentElement, c = page ? {left: 0, top: 0, right: innerWidth, bottom: innerHeight} : e.getBoundingClientRect()
      if (!page && (c.right - c.left < 3 || c.bottom - c.top < 3)) break  // only for screen readers
      const inside = r.right > c.left && r.left < c.right && r.bottom > c.top && r.top < c.bottom
      const x = hides(e, 'X') && (r.right > c.right + 4 || r.left < c.left - 4), y = hides(e, 'Y') && (r.bottom > c.bottom + 4 || r.top < c.top - 4)
      if (inside && (x || y)) { out.push(text.slice(0, 40)); break }
      if (!inside && (hides(e, 'X') || hides(e, 'Y'))) break  // on another slide
    }
  }
  return out }"""
# Two pieces of text on top of each other.
OVER = """() => {
  const seen = [], out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (walk.nextNode()) {
    const text = walk.currentNode.data.trim(), box = walk.currentNode.parentElement
    if (text.length < 2 || !box.checkVisibility({opacityProperty: true, visibilityProperty: true}) || box.closest('script,style,noscript,option')) continue
    const range = document.createRange(); range.selectNodeContents(walk.currentNode)
    for (const r of range.getClientRects()) {
      if (r.width < 3 || r.right < 0 || r.left > innerWidth) continue
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
      if (r.top >= 0 && r.bottom <= innerHeight && hit && !hit.contains(box) && !box.contains(hit)) continue  // behind something else
      seen.push([r, text, walk.currentNode]) }
  }
  for (let i = 0; i < seen.length && i < 1500; i++) for (let j = i + 1; j < seen.length && j < 1500; j++) {
    const [a, s, m] = seen[i], [b, t, n] = seen[j]
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
    if (m !== n && w > 4 && h > 0.4 * Math.min(a.height, b.height)) out.push(s.slice(0, 25) + ' / ' + t.slice(0, 25)) }
  return out }"""
WIDER = "() => document.documentElement.scrollWidth - innerWidth"


def numbers(text):
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text) if re.fullmatch(r"\d+(\.\d+)?", x.replace(",", ""))]


def payment(amount, rate, years):
    r, n = rate / 1200, years * 12
    return amount / n if not r else amount * r / (1 - (1 + r) ** -n)


def loan(page):
    """Moves every slider: the text has to change, and the right monthly payment has to stand there."""
    sliders = page.locator("input[type=range]:visible")
    if sliders.count() < 3:
        return [f"{sliders.count()} sliders, not 3"]
    bad = []
    for i in range(sliders.count()):
        before = page.inner_text("body")
        sliders.nth(i).evaluate("""e => { const lo = +e.min || 0, hi = +(e.max || 100), was = +e.value, to = lo + (hi - lo) * (was > lo + (hi - lo) * 0.6 ? 0.3 : 0.8)
          e.value = to; for (const k of ['input', 'change']) e.dispatchEvent(new Event(k, {bubbles: true})) }""")
        page.wait_for_timeout(700)
        if page.inner_text("body") == before:
            bad.append(f"slider {i + 1} changes nothing")
    values, shown = [float(x) for x in sliders.evaluate_all("es => es.map(e => e.value)")][:3], numbers(page.inner_text("body"))
    want = [payment(a, r / k, y) for a, r, y in itertools.permutations(values) for k in (1, 10, 100) if a >= 500 and 0 <= r / k <= 40 and 1 <= y <= 60]
    if not any(abs(w - x) <= 1.01 for w in want for x in shown):
        bad.append("the right monthly payment isn't there")
    return bad


def table(page, folder):
    """Searches for one part: it stays, another one goes. Then the supplier filter does the same."""
    rows = [x.split(",") for x in (folder / "parts.csv").read_text().splitlines()[1:]]
    one, other = rows[7], next(x for x in rows if x[2] != rows[7][2])

    def shows(x):
        return x[0] in page.inner_text("body")
    box = page.locator("input[type=search]:visible, input[type=text]:visible, input:not([type]):visible")
    if not box.count():
        return ["no search box"]
    box.first.fill(one[0])
    page.wait_for_timeout(800)
    bad = [] if shows(one) and not shows(other) else ["the search doesn't narrow the table"]
    box.first.fill("")
    page.wait_for_timeout(800)
    lists = page.locator("select:visible")
    for i in range(lists.count()):
        labels = [x.strip() for x in lists.nth(i).locator("option").all_inner_texts()]
        if hit := [x for x in labels if one[2] in x]:
            lists.nth(i).select_option(label=hit[0])
            break
    else:
        button = page.get_by_text(one[2], exact=False).locator("visible=true")
        if not button.count():
            return [*bad, "no supplier filter"]
        button.first.click(timeout=3000)
    page.wait_for_timeout(800)
    first = {x[2] for x in rows if shows(x)}
    return bad if first == {one[2]} else [*bad, "the supplier filter doesn't narrow the table"]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


# The next slide of a deck that scrolls inside a box of its own.
DOWN = """() => { const e = [...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight * 1.5 && e.clientHeight > innerHeight / 2 && ['auto', 'scroll'].includes(getComputedStyle(e).overflowY))
  .sort((a, b) => b.scrollHeight - a.scrollHeight)[0]; if (e) e.scrollBy({top: e.clientHeight, behavior: 'instant'}) }"""


def look(folder, kind, out):
    files = sorted((p for p in folder.rglob("*.htm*") if not {".git", ".mentat", "node_modules"} & {*p.parts}), key=lambda p: (p.name != "index.html", -p.stat().st_size))
    if not files:
        return {"file": "", "bad": ["no web page"], "notes": []}
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/{quote(str(files[0].relative_to(folder)))}"
    bad, notes, away = [], [f"{len(files)} html files"] if len(files) > 1 else [], set()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)

        def opened(width, height):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_default_timeout(10000)
            page.on("pageerror", lambda e: bad.append(f"script error: {str(e)[:120]}"))
            page.on("requestfailed", lambda r: bad.append(f"didn't load: {r.url[:100]}"))
            page.on("response", lambda r: bad.append(f"didn't load: {r.url[:100]}") if r.status >= 400 and "favicon" not in r.url else None)
            page.on("request", lambda r: away.add(r.url.split("/")[2]) if r.url.startswith("http") and "127.0.0.1" not in r.url else None)
            page.goto(address)
            page.wait_for_timeout(1800)
            return page

        def check(page, where):
            if (wide := page.evaluate(WIDER)) > 2:
                bad.append(f"{where}: {wide} px too wide")
            if cut := page.evaluate(CUT):
                bad.append(f"{where}: text cut off: {cut[0]}")
            if over := page.evaluate(OVER):
                notes.append(f"{where}: maybe text on text: {over[0]}")
        page = opened(1366, 768)
        check(page, "wide")
        page.screenshot(path=out / "wide.png")
        if kind == "deck":
            tall = page.evaluate("document.documentElement.scrollHeight / innerHeight")
            shots, way = {page.screenshot()}, "scrolling" if tall > 1.5 else ""
            for i in range(2, 16):  # by key, as in PowerPoint; a page that only scrolls is shown window by window
                for how in [way] if way else ["ArrowRight", "PageDown", "ArrowDown", "Space", "scrolling a box"]:
                    if how == "scrolling":
                        page.evaluate(f"scrollTo({{top: innerHeight * {i - 1}, behavior: 'instant'}})")
                    elif how == "scrolling a box":
                        page.evaluate(DOWN)
                    else:
                        page.keyboard.press(how)
                    page.wait_for_timeout(1300)
                    if (shot := page.screenshot()) not in shots:
                        way = how
                        break
                else:
                    break
                shots.add(shot)
                (out / f"slide-{i:02}.png").write_bytes(shot)
                check(page, f"slide {i}")
            notes.append(f"{len(shots)} slides seen by {way or 'nothing'}")
            if len(shots) < 5:
                bad.append(f"only {len(shots)} slides can be reached")
        else:
            page.evaluate("async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo(0, y); await new Promise(r => setTimeout(r, 120)) } scrollTo(0, 0) }")
            page.wait_for_timeout(500)
            page.screenshot(path=out / "whole.png", full_page=True)
            narrow = opened(390, 844)
            check(narrow, "phone")
            narrow.screenshot(path=out / "phone.png", full_page=True)
            if kind in ("loan", "table"):
                try:
                    bad += loan(page) if kind == "loan" else table(page, folder)
                except Error as e:
                    bad.append(f"can't be used: {str(e).splitlines()[0][:120]}")
                page.screenshot(path=out / "used.png")
        plain = browser.new_page(viewport={"width": 1366, "height": 768})  # opened with a double click, as most people would
        plain.on("pageerror", lambda e: notes.append("breaks when opened with a double click"))
        plain.on("requestfailed", lambda r: notes.append("breaks when opened with a double click") if r.url.startswith("file:") else None)
        plain.goto(files[0].resolve().as_uri())
        plain.wait_for_timeout(1500)
        plain.screenshot(path=out / "double-click.png")
        browser.close()
    return {"file": str(files[0].relative_to(folder)), "bad": list(dict.fromkeys(bad)), "notes": list(dict.fromkeys(notes)) + [f"needs {x}" for x in sorted(away)]}


if __name__ == "__main__":
    where = Path(sys.argv[3])
    where.mkdir(parents=True, exist_ok=True)
    print(json.dumps(look(Path(sys.argv[1]), sys.argv[2], where)))
