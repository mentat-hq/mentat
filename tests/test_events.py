"""src/mentat/events.json is the contract between mentat and its page (issue 351).

It lists every message `type` that crosses between mentat (python: the agent, and webhost.py, which passes
them on) and its page (ui/src and the scripts in src/mentat/page), and which side uses each. This test fails when code uses a type the file does not list, when the file lists a side that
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
BUILT = "/* Built by ui/build.mjs"  # made from ui/src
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
        code = re.sub(r'typeof [\w.?]+ ?={2,3} ?"\w+"', "", f.read_text())  # typeof x.type === "string" names no event
        for m in JS.findall(code):
            found |= {x for x in m if x}
        for choice in re.findall(r"\btype: ([^,}\n]*\?[^,}\n]*)", code):  # type: undo ? "undo" : "clear"
            found |= set(re.findall(r'[?:] "([a-z_]+)"', choice))
    return found


def uses() -> dict[str, set[str]]:
    page = ROOT / "src" / "mentat" / "page"
    ours = [f for f in page.rglob("*.js") if not f.read_text().startswith(BUILT)]
    return {"mentat": _py(), "page": _js([*ours, *(ROOT / "ui" / "src").rglob("*.ts"), *(ROOT / "ui" / "src").rglob("*.tsx")])}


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
