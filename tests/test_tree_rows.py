"""The rows of the page's file tree (ui/src/app/treeRows.ts), run in node as it is."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parent.parent / "ui/src/app/treeRows.ts"


def _node():
    said = re.match(r"v(\d+)\.(\d+)", subprocess.run(["node", "--version"], capture_output=True, text=True).stdout) if shutil.which("node") else None
    return tuple(map(int, said.groups())) if said else (0, 0)


pytestmark = pytest.mark.skipif(_node() < (22, 18), reason="needs a node that reads TypeScript")


def _run(js):
    code = f"import * as t from {json.dumps(SOURCE.as_uri())}; const show = (rows) => rows.map((r) => '  '.repeat(r.depth) + r.name + (r.folder ? (r.open ? ' -' : ' +') : '')); console.log(JSON.stringify({js}));"
    r = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_folders_come_first_numbers_count_and_dot_names_are_last():
    paths = ["b.py", "a10.py", "a2.py", ".env", ".github/ci.yml", "src/x.py", "Docs/y.md"]
    assert _run(f"show(t.treeRows({json.dumps(paths)}, () => false))") == ["Docs +", "src +", ".github +", "a2.py", "a10.py", "b.py", ".env"]


def test_folders_with_only_one_folder_in_them_share_a_row():
    paths = ["src/main/java/App.java", "src/main/java/util/A.java", "lib/a.py", "lib/sub/b.py"]
    assert _run(f"show(t.treeRows({json.dumps(paths)}, () => true))") == [
        "lib -", "  sub -", "    b.py", "  a.py", "src/main/java -", "  util -", "    A.java", "  App.java"]
    assert _run(f"t.treeRows({json.dumps(paths)}, () => false).map((r) => r.path)") == ["lib", "src/main/java"]  # opened by its last folder


def test_every_row_knows_its_folder():
    assert _run("t.treeRows(['a/b/c.py', 'a/d.py', 'e.py'], () => true).map((r) => r.parent)") == [-1, 0, 1, 0, -1]


def test_a_name_that_every_object_has_is_a_plain_folder():
    assert _run("show(t.treeRows(['constructor/a.py', '__proto__/b.py'], () => true))") == ["__proto__ -", "  b.py", "constructor -", "  a.py"]


def test_typed_words_match_in_any_order_and_case():
    assert _run("t.matching(['src/Cart.py', 'src/shop.py', 'tests/cart.py'], ' CART  src ')") == ["src/Cart.py"]
    assert _run("t.matching(['a', 'b'], '  ')") == ["a", "b"]


def test_a_change_marks_every_folder_above_it():
    assert _run("[...t.above(['a/b/c.py', 'a/d.py', 'e.py'])].sort()") == ["a", "a/b"]


@pytest.mark.parametrize("path, slot, was, first", [
    ("f3", 1, 0, 2),   # it stays one row under the top
    ("f0", 2, 0, 0),   # as far as there are rows above
    ("f9", 0, 0, 6),   # and below
    ("gone", 1, 3, 3),
])
def test_the_row_someone_is_at_stays_in_its_place(path, slot, was, first):
    assert _run(f"t.hold(t.treeRows([...Array(10).keys()].map((n) => 'f' + n), () => true), '{path}', {slot}, 4, {was})") == first
