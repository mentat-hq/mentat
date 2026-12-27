"""mentat's table of shortcuts (ui/src/shared/keys.ts), run in node as it is."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parent.parent / "ui/src/shared/keys.ts"


def _node():
    said = re.match(r"v(\d+)\.(\d+)", subprocess.run(["node", "--version"], capture_output=True, text=True).stdout) if shutil.which("node") else None
    return tuple(map(int, said.groups())) if said else (0, 0)


pytestmark = pytest.mark.skipif(_node() < (22, 18), reason="needs a node that reads TypeScript")

PRESS = """const press = (keys, more = {}) => { const p = keys.split("+"), key = p.at(-1); return { key, code: "", ctrlKey: p.includes("ctrl"),
  altKey: p.includes("alt"), shiftKey: p.includes("shift"), metaKey: false, getModifierState: () => false, ...more }; };"""


def _run(js):
    code = f"import * as t from {json.dumps(SOURCE.as_uri())}; {PRESS} console.log(JSON.stringify({js}));"
    r = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_every_shortcut_is_one_of_a_kind_and_finds_its_action():
    keys = _run("t.KEYS")
    for field in ("act", "keys", "code"):
        assert len({k[field] for k in keys}) == len(keys), field
    assert _run("t.KEYS.map((k) => t.actOf(press(k.keys), true, false))") == [k["act"] for k in keys]


def test_a_shortcut_of_the_message_box_counts_only_there():
    assert _run("[t.actOf(press('ctrl+l'), true, false), t.actOf(press('ctrl+l'), false, false)]") == ["new", ""]


def test_letters_typed_with_altgr_and_other_layouts():
    altgr = "press('ctrl+alt+i', { getModifierState: (n) => n === 'AltGraph' })"
    assert _run(f"t.actOf({altgr}, true, false)") == ""
    assert _run("t.actOf(press('ctrl+alt+ı', { code: 'KeyI' }), true, false)") == "box"
    assert _run("[t.actOf(press('p'), true, false), t.actOf(press('ctrl+shift+p'), true, false)]") == ["", ""]


def test_a_mac_has_cmd_where_others_have_ctrl():
    assert _run("[t.actOf(press('p', { metaKey: true }), true, true), t.actOf(press('ctrl+p'), true, true)]") == ["find", ""]
    assert _run("[t.withKey('All files', 'files', true), t.withKey('All files', 'files', false)]") == ["All files (⌘⇧E)", "All files (Ctrl+Shift+E)"]
