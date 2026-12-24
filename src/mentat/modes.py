"""Chat modes: ask, edit, auto and hands-off, shared by the panel's set_mode, the CLI flags and the terminal's /mode.

Hands-off was called Shai-Hulud: "shai-hulud" and "worm" stay its names in messages, saved data and code."""
import shlex
from pathlib import Path

from . import access as access_mod
from . import presets
from .approvals import auto_preset


def apply_mode(agent, mode, folders=None, preset=None) -> tuple[str, list[Path], list[str], dict | None]:
    """Switch to ask, edit, auto or shai-hulud (the panel's set_mode and the --hands-off/--auto-preset flags).
    Refused Shai-Hulud folders come back with their reason; with none left, or no such preset, the mode falls back to edit."""
    m = str(mode or "edit").strip().lower()
    zones, refused = [], []
    if m == "shai-hulud":
        for f in folders or []:
            why = access_mod.worm_folder_refusal(str(f))
            if why:
                refused.append(f"{f} ({why})")
            elif Path(str(f)).expanduser().resolve() not in zones:
                zones.append(Path(str(f)).expanduser().resolve())
        if not zones:
            m = "edit"
    p = presets.find(preset or "default") if m == "auto" else None
    if m == "auto" and not p:  # deleted or misspelled since: Default could run what this one asked for
        m, refused = "edit", [f"no Auto preset named {preset}"]
    agent.ws.ui.auto_edit = m in ("auto", "shai-hulud")
    agent.ws.ui.worm = zones
    agent.set_plan(m == "ask")  # rebuilds the system prompt, which now names the worm's folders
    agent.ws.ui.auto_preset = p
    return m, zones, refused, p


def current(agent) -> str:
    """The mode the agent is in now, by the name apply_mode takes."""
    ui = agent.ws.ui
    return "ask" if agent.plan else "shai-hulud" if ui.worm else "auto" if ui.auto_edit else "edit"


def short(folder: str | Path) -> str:
    """~/name for a folder at home; as many last parts of a long path as fit."""
    folder, home = Path(folder), Path.home()
    text = f"~/{folder.relative_to(home)}" if folder.is_relative_to(home) else str(folder)
    while len(text) > 24 and text.count("/") > 1:
        text = "…/" + text.split("/", 2)[2]
    return text if len(text) <= 24 else f"{text[:23]}…"


NAMES = {"ask": "ask mode: read-only", "edit": "edit mode: asks before changes"}
USAGE = "/mode ask · /mode edit · /mode auto [preset] · /mode hands-off FOLDER..."


def shown(mode: str) -> str:
    """A mode's name as people read and type it."""
    return "hands-off" if mode == "shai-hulud" else mode


class Switch:
    """The terminal's one way to change mode: Shift+Tab, the /mode menu and `/mode NAME`. Auto comes back with the
    preset used last in this chat."""

    def __init__(self, agent):
        self.agent = agent
        self.preset = agent.ws.ui.auto_preset or auto_preset("default")

    @property
    def root(self) -> Path:
        return self.agent.access.root

    @property
    def mode(self) -> str:
        return current(self.agent)

    def presets(self) -> list[dict]:
        return list(presets.load()[0].values())

    def folders(self) -> list[dict]:
        """What Shai-Hulud's menu lists; while it is on, exactly its folders are ticked."""
        access = self.agent.access
        return access_mod.worm_folders(access.root, [str(z) for z in self.agent.ws.ui.worm] or access.worm_picked())

    def pick(self, mode: str, preset=None, folders=None) -> str:
        """A choice made in the menu. Its folders are remembered for this project, but not from a ghost chat."""
        if folders and not self.agent.incognito:
            self.agent.access.worm_picked(folders)
        return self(mode, preset, folders)

    def label(self) -> str:
        """What the status line says."""
        zones = [short(z) for z in self.agent.ws.ui.worm]
        where = ", ".join(zones) if len(zones) < 3 else f"{len(zones)} folders"
        return NAMES.get(self.mode) or (f"Auto · {self.preset['label']}" if self.mode == "auto" else
                                        f"Hands-off in {where}")

    def __call__(self, mode: str, preset=None, folders=None) -> str:
        """Change it; returns the new label."""
        self.preset = apply_mode(self.agent, mode, folders, preset or self.preset["name"])[3] or \
            presets.find(self.preset["name"]) or auto_preset("default")
        return self.label()

    def command(self, text: str, piped: bool = False) -> str:
        """`/mode NAME [preset or FOLDER...]`. A mistake changes nothing; Hands-off never guesses a folder. Piped text
        may only ask for more approvals, never fewer: nobody is there to see it."""
        try:
            words = shlex.split(text)[1:]
        except ValueError:
            return f"a quote is not closed · {USAGE}"
        name, rest = (words[0].lower(), words[1:]) if words else ("", [])
        name = "shai-hulud" if name == "hands-off" else name  # both spellings work
        if name in ("ask", "edit") and not rest:
            return self(name)
        if piped and name in ("auto", "shai-hulud"):
            return "mode not changed. Without a terminal, start mentat with --auto-preset or --hands-off FOLDER"
        if name == "auto":
            want = " ".join(rest).lower()
            found = [p for p in self.presets() if want in (p["name"].lower(), p["label"].lower())]
            if want and not found:
                every, wrong = presets.load()
                return f"no preset {want!r}; there is: {', '.join(p['label'] for p in every.values())}" + (f" · {wrong}" if wrong else "")
            return self(name, found[0]["name"] if want else None)
        if name == "shai-hulud" and rest:
            root = self.agent.access.root  # "." is the project, wherever mentat was started
            rest = [f if f.startswith("~") else str(root / f) for f in rest]
            refused = [f"{f} ({why})" for f in rest if (why := access_mod.worm_folder_refusal(f))]
            return f"mode not changed. Hands-off won't take: {'; '.join(refused)}" if refused else self(name, folders=rest)
        return f"{self.label()} · {USAGE}"


def set_mode_message(ui, agent, msg: dict) -> None:
    """The panel's set_mode: change the mode, tell the panel, and remember Shai-Hulud's folders as the terminal does."""
    was_worm = bool(agent.ws.ui.worm)
    m, zones, refused, preset = apply_mode(agent, msg.get("mode"), msg.get("folders"), msg.get("preset"))
    folders = [str(z) for z in zones]
    ui.emit({"type": "mode", "plan": agent.plan, "mode": m, "folders": folders,
             "preset": {k: preset.get(k, "") for k in ("name", "label", "about", "short")} if preset else None})
    if refused:
        why = "" if msg.get("mode") == "auto" else "Hands-off won't take: "
        ui.emit({"type": "error", "text": why + "; ".join(refused)})
    # quiet: the panel re-applying its mode to a restarted agent, which isn't news or a new pick.
    if msg.get("quiet"):
        return
    # A mode line in the chat, not a reply: the model learns the folders from its system prompt.
    if zones:
        if not agent.incognito:
            agent.access.worm_picked(folders)
        ui.emit({"type": "mode_note", "mode": m, "folders": folders,
                 "text": f"Shai-Hulud loose in {len(zones)} folder{'s' if len(zones) != 1 else ''}"})
    elif was_worm:
        ui.emit({"type": "mode_note", "mode": m, "text": "Shai-Hulud is back under the sand. Approvals as usual."})


POPOVERS = ("worm_menu", "worm_add", "auto_menu", "edit_presets")


def popover_message(ui, agent, msg: dict) -> None:
    worm_message(ui, agent, msg) if str(msg.get("type")).startswith("worm") else presets.message(ui, msg)


def worm_message(ui, agent, msg: dict) -> None:
    """The panel's Shai-Hulud popover: the same folders and ticks as the terminal's menu, and folders to add to it."""
    if msg.get("type") == "worm_add":
        items, refused = [], []
        for f in msg.get("folders") or []:
            why = access_mod.worm_folder_refusal(str(f))
            if why:
                refused.append(f"{f}: {why}")
            else:
                items.append({"path": str(Path(str(f)).expanduser().resolve()), "kind": "folder", "why": "Added", "on": True})
        ui.emit({"type": "worm_added", "items": items, "refused": refused})
        return
    ui.emit({"type": "worm_menu", "items": Switch(agent).folders(), "home": str(Path.home().resolve())})
