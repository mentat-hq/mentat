"""src/mentat/events.json is the contract between the agent and the panel (issue 351).

It lists every message `type` that crosses between the agent (python), extension.js and the webview scripts, and
which side uses each. This test fails when code uses a type the file does not list, when the file lists a side that
does not use it, or when it lists a type nobody uses. Add the type to events.json first, then use it.
Only the type names are checked, not the payloads.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS = json.loads((ROOT / "src" / "mentat" / "events.json").read_text())["events"]
# "type" literals in python that are not events (tool schemas, a private queue marker)
NOT_EVENTS = {"image_url", "json_object", "text",  # message parts sent to llama-server
              "object", "string", "function", "integer", "array", "boolean", "number", "_wake"}
PY = re.compile(r'"type": ?"([a-z_]+)"')
JS = re.compile(r'(?:\btype|\.type) ?(?:===|==|!==|!=) ?"([a-z_]+)"|\btype: ?"([a-z_]+)"|\bcase "([a-z_]+)"')


def _py() -> set[str]:
    found: set[str] = set()
    for f in (ROOT / "src" / "mentat").glob("*.py"):
        found |= set(PY.findall(f.read_text()))
    return found - NOT_EVENTS


def _js(paths) -> set[str]:
    found: set[str] = set()
    for f in paths:
        code = re.sub(r'typeof [\w.]+ ?={2,3} ?"\w+"', "", f.read_text())  # typeof x.type === "string" names no event
        for m in JS.findall(code):
            found |= {x for x in m if x}
    return found


def uses() -> dict[str, set[str]]:
    ext = ROOT / "vscode-extension"
    return {
        "agent": _py(),
        "extension": _js([ext / "extension.js", ext / "tab.js", ext / "settings/panel.js"]),
        "panel": _js(sorted((ext / "media").rglob("*.js")) + [ext / "webview.js"]),
    }


def test_every_type_in_the_code_is_listed():
    for side, found in uses().items():
        missing = sorted(found - set(EVENTS))
        assert not missing, f"{side} uses event types missing from src/mentat/events.json: {missing}"


def test_every_listed_side_really_uses_the_type():
    u = uses()
    for name, sides in EVENTS.items():
        for side in sides:
            assert name in u[side], f"events.json says {side} uses '{name}' but it does not (renamed or removed?)"


def test_no_listed_type_is_unused():
    u = uses()
    for name, sides in EVENTS.items():
        assert sides and set(sides) <= set(u), f"'{name}': list its sides, from {sorted(u)}"
