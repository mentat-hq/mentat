"""Auto's presets: the two built-in ones and the person's own, kept in one file that the terminal and VS Code both read."""
import json
from pathlib import Path

from .approvals import AUTO_PRESETS, auto_preset

EXAMPLE = [{"name": "Builds", "about": "Runs make, asks before git push", "base": "default",
            "allow": ["make"], "ask": ["git push"]}]


def path() -> Path:
    """A list of {name, base (default or aggressive), allow, ask, about}; allow and ask are command prefixes."""
    return Path.home() / ".config" / "mentat" / "auto-presets.json"


def load() -> tuple[dict[str, dict], str]:
    """Every preset by its name in lower case, built-in ones first, and what is wrong with the file ('' if nothing).
    An own preset named like a built-in one adds its rules to that one."""
    found, wrong = {name: dict(p) for name, p in AUTO_PRESETS.items()}, ""
    try:
        own = json.loads(path().read_text())
        if not isinstance(own, list):
            wrong = "it must be a list: [{\"name\": \"Builds\", \"allow\": [\"make\"]}]"
    except FileNotFoundError:
        own = []
    except (OSError, ValueError) as e:
        own, wrong = [], str(e)
    for p in own if isinstance(own, list) else []:
        if not (isinstance(p, dict) and str(p.get("name") or "").strip()):
            wrong = "every preset needs a name"
        elif not all(isinstance(p.get(k, []), list) for k in ("allow", "ask")):
            wrong = f"{p['name']}: allow and ask must be lists"  # left out: half its rules could run too much
        else:
            spec = {**p, "name": str(p["name"]).strip()}
            found[spec["name"].lower()[:40]] = auto_preset(spec)
    return found, f"{path().name}: {wrong}" if wrong else ""


def find(name: str) -> dict | None:
    return load()[0].get(name.strip().lower()[:40])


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
    ui.emit({"type": "auto_menu", "current": (ui.auto_preset or {}).get("name", "default"), "items": [
        {"id": p["name"], "label": p["label"], "detail": _tip(p), "own": key not in AUTO_PRESETS,
         "hot": key == "aggressive"} for key, p in every.items()]})
    if wrong:
        ui.emit({"type": "error", "text": f"{wrong}. Fix it with the pencil in Auto's menu."})


def _tip(p: dict) -> str:
    """Six words at most, as every tooltip."""
    words = p.get("tip", p["about"]).split()
    return " ".join(words[:6]) + ("…" if len(words) > 6 else "")
