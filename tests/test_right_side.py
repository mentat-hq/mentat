"""mentat opens in the right side bar and shows itself once after an install (#791)."""

import json
import re
import subprocess
from pathlib import Path

from mentat import vscode

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
PKG = json.loads((EXT / "package.json").read_text())


def test_mentat_sits_in_the_right_side_bar():
    boxes = PKG["contributes"]["viewsContainers"]
    assert list(boxes) == ["secondarySidebar"] and boxes["secondarySidebar"][0]["id"] == "mentat"


def test_setup_asks_for_the_vs_code_the_extension_needs():
    oldest = tuple(map(int, re.fullmatch(r"\^(\d+)\.(\d+)\.(\d+)", PKG["engines"]["vscode"]).groups()))
    assert oldest >= (1, 106, 0)  # the first with viewsContainers.secondarySidebar
    assert vscode.MIN_VERSION == oldest


def test_it_shows_itself_once_and_keeps_the_keyboard_where_it_is():
    src = (EXT / "extension.js").read_text()
    fn = src[src.index("function showOnce("):]
    fn = fn[:fn.index("\n}\n") + 3]
    js = f"""
    const calls = [], kept = {{}};
    const vscode = {{ commands: {{ executeCommand: async (...a) => {{ calls.push(a); }} }} }};
    {fn}
    const context = {{ globalState: {{ get: (k, d) => k in kept ? kept[k] : d, update: (k, v) => {{ kept[k] = v; }} }} }};
    showOnce(context); showOnce(context);
    console.log(JSON.stringify(calls));
    """
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [["mentat.chatView.focus", {"preserveFocus": True}]]
