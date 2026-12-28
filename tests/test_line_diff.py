"""An old line and its new self as one line (ui/src/shared/linediff.ts), and what the Changes view draws of it, without a page."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
CASES = json.loads((ROOT / "tests/fixtures/line_diff.json").read_text())
pytestmark = pytest.mark.skipif(not shutil.which("node") or not (UI / "node_modules").is_dir(), reason="needs npm ci --prefix ui")

RUN = """
import { build } from "esbuild";
const code = 'export * from "./src/shared/linediff"; export * from "./src/shared/filediff"; export * from "./src/app/filesheet"; export * from "./src/app/filewrap";';
const r = await build({ stdin: { contents: code, resolveDir: ".", loader: "ts" }, bundle: true, write: false, format: "esm" });
const m = await import("data:text/javascript;base64," + Buffer.from(r.outputFiles[0].text).toString("base64"));
const given = JSON.parse(process.argv[1]);
"""


def node(code, given):
    r = subprocess.run(["node", "--input-type=module", "-e", RUN + f"console.log(JSON.stringify({code}));", json.dumps(given)],
                       cwd=UI, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_which_edits_are_one_line():
    got = node("given.map((c) => m.pairs([c.old], c.now.split(/\\n/)).find((p) => p.come === 0)?.bits?.map((b) => [b.as, b.text]) ?? null)", CASES)
    for case, bits in zip(CASES, got, strict=True):
        assert bits == case["bits"], case["why"]
        if bits:
            assert "".join(t for a, t in bits if a != "now") == case["old"], case["why"]
            assert "".join(t for a, t in bits if a in ("same", "now")) == case["now"].split("\n")[0], case["why"]


def test_a_letter_that_nobody_sees_stays_two_lines():
    assert node("m.pairs(['()'], [given])[0].bits", "(\u1160)") is None  # the terminal measures its width instead


def sheet(*lines):
    """What is drawn of a change that starts at line 1: kind, old number, new number, text."""
    diff = "\n".join(["@@ -1,9 +1,9 @@", *lines]) + "\n"
    return node("(() => { const s = m.diffSheet(m.parseDiff(given), 'a.py'), l = s.texts.map((_, i) => s.line(i));"
                " return { rows: l.map((r) => [r.kind, r.old, r.now, r.text]), marks: l.map((r) => r.words), looks: l.map((r) => r.pieces), copy: s.copy(),"
                " found: (['max_rows = 250', 'limit = 100', 'mitmax', 'keep'].map((q) => s.find(new RegExp(q, 'giu'), 9))), at: [1, 2, 3, 4].map(s.row) }; })()", diff)


def test_a_small_edit_is_one_row_between_the_lines_around_it():
    got = sheet(" keep", "-gone for good", "-of_lots(limit = 100)", "+of_lots(max_rows = 250)", "+something else entirely", " keep")
    assert got["rows"] == [["same", 1, 1, "keep"], ["del", 2, 2, "gone for good"], ["edit", 3, 2, "of_lots(limitmax_rows = 100250)"],
                           ["add", 4, 3, "something else entirely"], ["same", 4, 4, "keep"]]
    assert got["copy"] == "keep\ngone for good\nof_lots(max_rows = 250)\nsomething else entirely\nkeep\n"  # the edited line as it is now
    assert got["at"] == [0, 1, 3, 4]
    new, old, neither, keep = got["found"]  # find sees the line as it is and as it was, not the two in a row
    assert (new, old, neither) == ([{"row": 2, "span": [13, 30]}], [{"row": 2, "span": [8, 27]}], [])
    assert [h["row"] for h in keep] == [0, 4]


def test_a_rewritten_line_stays_two_rows_that_stand_together():
    got = sheet("-first(alpha, beta, gamma, delta)", "-second = 1", "+first(one, beta, two, gamma, three, delta, four)", "+second = 2")
    assert [r[0] for r in got["rows"]] == ["del", "add", "edit"]
    assert got["marks"][0] and got["marks"][1]


def test_lines_left_between_two_pairs_are_each_others_new_selves():
    got = sheet("-    keep = 1", "-limit = 100", "-stop(now)", "+keep = 1", "+max_rows = 250", "+stop(later)")
    assert [r[0] for r in got["rows"]] == ["edit", "edit", "edit"]
    two = sheet('-    "ann",', '-    "10.0.0.1",', '+    "bob",', '+    "10.0.0.2",')
    assert [r[0] for r in two["rows"]] == ["edit", "edit"]
    all_or_none = sheet("-limit = 100", "-import os", "+max_rows = 250", "+pause = 9")
    assert [r[0] for r in all_or_none["rows"]] == ["del", "del", "add", "add"]


def test_each_side_of_an_edited_line_keeps_its_colours():
    got = sheet('-x = "a"  # why', "+x = 12  # why")
    assert got["looks"] == [[["x = ", ""], ['"a"', "s"], ["12", "s"], ["  ", ""], ["# why", "c"]]]


def test_a_huge_change_opens_at_once():
    ms = node("(() => { const o = [], n = []; for (let i = 0; i < 20000; i++) { const w = Array.from({ length: 30 }, (_, k) => 'w' + (i * 7 + k * k) % 97);"
              " o.push('-' + w.join(' ')); n.push('+' + w.reverse().join(' ')); }"
              " const d = []; for (let i = 0; i < 20000; i += 50) d.push('@@ -1,50 +1,50 @@', ...o.slice(i, i + 50), ...n.slice(i, i + 50));"
              " const rows = m.parseDiff(d.join('\\n')), t = performance.now(); m.drawn(rows); return performance.now() - t; })()", 0)
    assert ms < 5000  # about 0.3 s; without its limit about 4 times that


def wrapped(fit, *lines):
    """Which rows take more lines when `fit` letters have room: the pieces of each, where the rows begin, the row at line 2."""
    diff = "\n".join(["@@ -1,9 +1,9 @@", *lines]) + "\n"
    return node(f"(() => {{ const s = m.diffSheet(m.parseDiff(given), 'a.py'), f = m.flow(s, {fit});"
                " return { rows: [...f.breaks].map(([i, b]) => [i, [0, ...b].map((a, n) => s.texts[i].slice(a, b[n]))]), tops: f.tops, wide: f.wide, at2: m.rowAt(f, 2) }; })()", diff)


def test_only_a_line_with_an_edit_past_the_edge_wraps():
    call = "    total = add(first_number, second_number, third_number, "
    plain = " " + "a_long_line_that_nobody_changed " * 3
    got = wrapped(60, plain, f"-{call}limit=100)", f"+{call}max_rows=250)", "-size = 1  # " + "why " * 20, "+size = 2  # " + "why " * 20)
    row, lines = got["rows"][0]
    assert len(got["rows"]) == 1, "the unchanged line and the edit in view stay one line"
    assert "".join(lines).count("limit") == 1 and "limitmax_rows=100250)" in lines[1], "the edit isn't cut in two"
    assert got["tops"][row + 1] - got["tops"][row] == len(lines) == 2 and got["at2"] == row
    assert wrapped(200, plain, f"-{call}limit=100)", f"+{call}max_rows=250)")["rows"] == [], "with room for it nothing wraps"
    assert wrapped(0, f"-{call}limit=100)", f"+{call}max_rows=250)")["rows"] == [], "nor before the width is known"
    tail = wrapped(60, f"-{call}limit=100)  # {'why ' * 40}", f"+{call}max_rows=250)  # {'why ' * 40}")
    assert len(tail["rows"][0][1]) == 2 and tail["wide"] > 160, "what follows the last edit runs on"
    deep = wrapped(60, f"-{' ' * 20}limit=100, {call}limit=100)", f"+{' ' * 20}limit=100, {call}max_rows=250)")["rows"][0][1]
    assert deep[0].strip() and node("m.inset(given, 60)", " " * 20 + "x") == 22, "later lines never stand left of the first"
    rewritten = wrapped(60, f"-{call}one, two, three, four, five)", f"+{call}six(two), seven(one, 3), eight[4], nine.ten)")
    assert len(rewritten["rows"]) == 2, "two rows wrap too when a marked word is past the edge"
    far = "word " * 100
    assert wrapped(60, f"-{far}limit=100)", f"+{far}max_rows=250)")["rows"] == [], "nor over four lines"


def test_what_git_says_above_a_change_is_not_a_line_of_it():
    empty = "diff --git a/e b/e\ndeleted file mode 100644\nindex e69de29..0000000\n"
    moved = "diff --git a/x b/y\nsimilarity index 100%\nrename from x\nrename to y\n"
    binary = "diff --git a/p b/p\nindex 1..2 100644\nBinary files a/p and b/p differ\n"
    assert node("given.map((d) => m.parseDiff(d))", [empty, moved, binary]) == [[], [], []]
    assert [r["text"] for r in node("m.parseDiff(given)", "-old\n+new\n")] == ["old", "new"]  # a card has only the lines
