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


def test_the_key_counts_as_each_keyboard_has_it():
    """key, code and keyCode as Chromium on Linux gave them for real key presses under setxkbmap."""
    pressed = {
        "colemak": [("ctrl+shift", "E", "KeyK", 69, "files"), ("ctrl+shift", "F", "KeyE", 70, ""), ("ctrl+shift", "G", "KeyT", 71, "changes"),
                    ("ctrl+shift", "D", "KeyG", 68, ""), ("ctrl", ";", "KeyP", 186, ""), ("ctrl+alt", "u", "KeyI", 85, "")],
        "french": [("alt", "&", "Digit1", 49, "tab-1"), ("alt", "é", "Digit2", 50, "tab-2"), ("ctrl", ";", "Comma", 190, "mode"),
                   ("ctrl+alt", ";", "Comma", 190, "models"), ("ctrl", ",", "KeyM", 188, "settings"), ("ctrl", ":", "Period", 191, "")],
        "russian": [("ctrl", "з", "KeyP", 80, "find"), ("ctrl", "д", "KeyL", 76, "new"), ("ctrl", "ю", "Period", 190, "mode"),
                    ("ctrl", "б", "Comma", 188, "settings"), ("ctrl+shift", "У", "KeyE", 69, "files"), ("ctrl+alt", "ш", "KeyI", 73, "box")],
        "turkish": [("ctrl+alt", "ı", "KeyI", 186, "box"), ("ctrl", ".", "Slash", 191, "mode")],
        "american": [("alt+shift", "!", "Digit1", 49, ""), ("ctrl+shift", ">", "Period", 190, ""), ("ctrl", "Escape", "Escape", 27, "stop"),
                     ("ctrl+alt", "ArrowUp", "ArrowUp", 38, "last"), ("", "p", "KeyP", 80, "")],
    }
    for name, keys in pressed.items():
        got = _run(f"{json.dumps([[f'{held}+{key}', {'key': key, 'code': code, 'keyCode': n}] for held, key, code, n, _ in keys])}.map(([k, more]) => t.actOf(press(k, more), true, false))")
        assert got == [act for *_, act in keys], name


def test_a_mac_with_option_types_signs():
    held = "metaKey: true"  # not tried on a real Mac: with a keyCode and without one
    assert _run("[t.actOf(press('alt+¡', { code: 'Digit1', keyCode: 49 }), true, true), t.actOf(press('alt+¡', { code: 'Digit1', keyCode: 0 }), true, true),"
                f" t.actOf(press('alt+Dead', {{ code: 'KeyI', keyCode: 229, {held} }}), true, true), t.actOf(press('alt+≥', {{ code: 'Period', keyCode: 190, {held} }}), true, true)]"
                ) == ["tab-1", "tab-1", "box", "models"]


def test_a_letter_with_ctrl_is_found_on_any_keyboard():
    assert _run("[['а', 'KeyF', 70], ['f', 'KeyF', 70], ['t', 'KeyF', 84], ['f', 'KeyE', 70]].map(([key, code, keyCode]) => t.isKey({ key, code, keyCode }, 'f'))"
                ) == [True, True, False, True]


def test_a_mac_has_cmd_where_others_have_ctrl():
    assert _run("[t.actOf(press('p', { metaKey: true }), true, true), t.actOf(press('ctrl+p'), true, true)]") == ["find", ""]
    assert _run("[t.withKey('All files', 'files', true), t.withKey('All files', 'files', false)]") == ["All files (⌘⇧E)", "All files (Ctrl+Shift+E)"]


def test_the_terminals_key_is_the_one_left_of_the_1_and_ctrl_on_a_mac_too():
    german, french = "press('ctrl+Dead', { code: 'Backquote', keyCode: 220 })", "press('ctrl+²', { code: 'Backquote', keyCode: 222 })"
    assert _run(f"[t.actOf({german}, true, false), t.actOf({french}, false, false), t.actOf({german}, true, true), t.withKey('Terminal', 'terminal', true)]"
                ) == ["terminal", "terminal", "terminal", "Terminal (⌃`)"]
    assert _run("t.actOf(press('`', { code: 'Backquote', metaKey: true }), true, true)") == ""
