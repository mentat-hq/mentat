"""Auto's presets: the two built-in ones and the person's own, kept in one file that the terminal and the page both read."""
import json
import re
from pathlib import Path

from .approvals import AUTO_PRESETS, auto_preset

EXAMPLE = [{"name": "My preset", "about": "Runs make, asks before git push", "base": "default",
            "allow": ["make"], "ask": ["git push"]}]


def path() -> Path:
    """A list of {name, base (default or aggressive), allow, ask, about}; allow and ask are command prefixes."""
    return Path.home() / ".config" / "mentat" / "auto-presets.json"


def load() -> tuple[dict[str, dict], str]:
    """Every preset by its name in lower case, built-in ones first, and what is wrong with the file ('' if nothing).
    A preset with a mistake is left out: without half its rules it could run too much. One named like a built-in
    preset adds its rules to that one, so with a mistake that name is missing altogether."""
    found, wrong, text = {name: dict(p) for name, p in AUTO_PRESETS.items()}, "", None
    try:
        text = path().read_text()
        own = json.loads(text)
    except FileNotFoundError:
        own = []
    except (OSError, ValueError) as e:
        own, wrong = [], str(e)
    if not isinstance(own, list):
        own, wrong = [], 'it must be a list: [{"name": "Builds", "allow": ["make"]}]'
    if wrong:  # nothing in it counts: which built-in ones did it change?
        found = {} if text is None else _unnamed(found, text)
    names = [_key(p.get("name")) if isinstance(p, dict) else "" for p in own]
    for key, p in zip(names, own):
        if not key or not isinstance(p["name"], str):
            found = _unnamed(found, json.dumps(p))
        why = _mistake(p) or (f"two presets are named {p['name']}" if names.count(key) > 1 else "")
        if why:
            wrong = why
            found.pop(key, None)
        else:
            found[key] = auto_preset({**p, "name": p["name"].strip()})
    return found, f"{path().name}: {wrong}" if wrong else ""


def _unnamed(found: dict, text: str) -> dict:
    """Without the built-in presets that this text, which can't be read as a preset, could be about."""
    return {k: p for k, p in found.items() if k not in AUTO_PRESETS or k not in re.sub(r"base\W+\w+", "", text.lower()) and "\\u" not in text}


def _key(name) -> str:
    return str(name or "").strip().lower()[:40]


def _mistake(p) -> str:
    if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not p["name"].strip():
        return "every preset needs a name"
    if odd := set(p) - {"name", "base", "allow", "ask", "about"}:
        return f"{p['name']}: unknown {', '.join(sorted(odd))}"
    if not all(isinstance(x, list) and all(isinstance(c, str) for c in x) for x in (p.get("allow", []), p.get("ask", []))):
        return f"{p['name']}: allow and ask must be lists of commands"
    return "" if p.get("base", "default") in AUTO_PRESETS else f"{p['name']}: base must be default or aggressive"


def find(name: str) -> dict | None:
    return load()[0].get(_key(name))


def message(ui, msg: dict) -> None:
    """The panel's Auto popover (auto_menu), and its pencil (edit_presets), which opens the file in the editor."""
    if msg.get("type") == "edit_presets":
        file = path()
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(EXAMPLE, indent=2) + "\n")
        ui.emit({"type": "presets_file", "path": str(file)})
        return
    every, wrong = load()
    ui.emit({"type": "auto_menu", "current": msg.get("current") or "default", "items": [
        {"id": p["name"], "label": p["label"], "detail": _tip(p), "hot": key == "aggressive"}
        for key, p in every.items()]})
    if wrong:  # info, not error: an error would end the run on screen, and this can come during one
        ui.emit({"type": "info", "text": f"{wrong}. Fix it with the pencil in Auto's menu."})


def _tip(p: dict) -> str:
    """Six words at most, as every tooltip."""
    words = p.get("tip", p["about"]).split()
    return " ".join(words[:6]) + ("…" if len(words) > 6 else "")
