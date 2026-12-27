"""An old line and its new self as one line (ui/src/shared/linediff.ts), without a page."""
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
const code = 'export * from "./src/shared/linediff"; export * from "./src/app/filediff";';
const r = await build({ stdin: { contents: code, resolveDir: ".", loader: "ts" }, bundle: true, write: false, format: "esm" });
const m = await import("data:text/javascript;base64," + Buffer.from(r.outputFiles[0].text).toString("base64"));
const given = JSON.parse(process.argv[1]);
"""


def node(code, given):
    r = subprocess.run(["node", "--input-type=module", "-e", RUN + f"console.log(JSON.stringify({code}));", json.dumps(given)],
                       cwd=UI, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_which_edits_are_one_line():
    got = node("given.map((c) => m.pairs([c.old], [c.now])[0]?.bits?.map((b) => [b.as, b.text]) ?? null)", CASES)
    for case, bits in zip(CASES, got, strict=True):
        assert bits == case["bits"], case["why"]
        if bits:
            assert "".join(t for a, t in bits if a != "now") == case["old"], case["why"]
            assert "".join(t for a, t in bits if a in ("same", "now")) == case["now"], case["why"]


def test_lines_left_between_two_pairs_are_each_others_new_selves():
    def became(gone, come):
        return node("m.pairs(...given).map((p) => [p.gone, p.come, p.bits !== null])", [gone, come])
    assert became(["    keep = 1", "limit = 100", "stop(now)"], ["keep = 1", "max_rows = 250", "stop(later)"]) == [[0, 0, True], [1, 1, True], [2, 2, True]]
    assert became(['    "ann",', '    "10.0.0.1",'], ['    "bob",', '    "10.0.0.2",']) == [[0, 0, True], [1, 1, True]]
    assert became(["limit = 100", "import os"], ["max_rows = 250", "pause = 9"]) == []  # all of them or none
    assert became(["gone for good", "of_lots(limit=1)"], ["of_lots(limit=2)", "new"]) == [[1, 0, True]]


def test_a_huge_change_opens_at_once():
    ms = node("(() => { const o = [], n = []; for (let i = 0; i < 20000; i++) { const w = Array.from({ length: 30 }, (_, k) => 'w' + (i * 7 + k * k) % 97);"
              " o.push('-' + w.join(' ')); n.push('+' + w.reverse().join(' ')); }"
              " const d = []; for (let i = 0; i < 20000; i += 50) d.push('@@ -1,50 +1,50 @@', ...o.slice(i, i + 50), ...n.slice(i, i + 50));"
              " const t = performance.now(); m.parseDiff(d.join('\\n')); return performance.now() - t; })()", 0)
    assert ms < 5000  # about 0.3 s; without its limit about 4 times that
