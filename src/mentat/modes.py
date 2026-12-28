"""Chat modes: ask, edit, auto and hands-off, shared by the panel's set_mode, the CLI flags and the terminal's /mode."""
import shlex
from pathlib import Path

from . import access as access_mod
from . import links, presets, sites
from .approvals import auto_preset


def _refusal(folder: str) -> str:
    """Why Hands-off doesn't take this folder. One that only links the open projects holds none of their files."""
    of = links.of(Path(folder).expanduser().resolve())
    return f"it only links your projects, so name them: {', '.join(of)}" if of else access_mod.hands_off_folder_refusal(folder)


def apply_mode(agent, mode, folders=None, preset=None) -> tuple[str, list[Path], list[str], dict | None]:
    """Switch to ask, edit, auto or hands-off (the panel's set_mode and the --hands-off/--auto-preset flags).
    Refused Hands-off folders come back with their reason; with none left, or no such preset, the mode falls back to edit."""
    m = str(mode or "edit").strip().lower()
    zones, refused = [], []
    was = agent.plan, agent.ws.ui.hands_off
    if m == "hands-off":
        for f in folders or []:
            why = _refusal(str(f))
            if why:
                refused.append(f"{f} ({why})")
            elif Path(str(f)).expanduser().resolve() not in zones:
                zones.append(Path(str(f)).expanduser().resolve())
        if not zones:
            m = "edit"
    p = presets.find(preset or "default") if m == "auto" else None
    if m == "auto" and not p:  # deleted or misspelled since: Default could run what this one asked for
        m, refused = "edit", [f"no Auto preset named {preset or 'Default'}"]
    agent.ws.ui.auto_edit = m in ("auto", "hands-off")
    agent.ws.ui.hands_off = zones
    if zones and getattr(agent, "access", None) is not None:
        if new := sites.record(agent.access):
            text = f"git and gh may use {', '.join(new[:3])}{f' and {len(new) - 3} more' if len(new) > 3 else ''} without asking. Settings, Security lists them."
            agent.remotes_note = text
    if was != (m == "ask", zones):  # else a run under way would read its whole chat again for nothing
        agent.set_plan(m == "ask")  # rebuilds the system prompt, which now names the unlocked folders
    agent.ws.ui.auto_preset = p
    return m, zones, refused, p


def remotes_note(agent) -> str:
    """Once, right after the project's remotes were taken over: which ones."""
    text, agent.remotes_note = getattr(agent, "remotes_note", ""), ""
    return text


def _tell_run(agent, was_ask: bool) -> str:
    """With a conductor the work runs in its worker, which has the mode it started in. Returns what the chat says."""
    conductor = getattr(agent, "conductor", None)
    return conductor.set_plan(agent.plan) if conductor is not None and agent.plan != was_ask else ""


def current(agent) -> str:
    """The mode the agent is in now, by the name apply_mode takes."""
    ui = agent.ws.ui
    return "ask" if agent.plan else "hands-off" if ui.hands_off else "auto" if ui.auto_edit else "edit"


def short(folder: str | Path) -> str:
    """~/name for a folder at home; as many last parts of a long path as fit."""
    folder, home = Path(folder), Path.home()
    text = f"~/{folder.relative_to(home)}" if folder.is_relative_to(home) else str(folder)
    while len(text) > 24 and text.count("/") > 1:
        text = "…/" + text.split("/", 2)[2]
    return text if len(text) <= 24 else f"{text[:23]}…"


NAMES = {"ask": "ask mode: read-only", "edit": "edit mode: asks before changes"}
USAGE = "/mode ask · /mode edit · /mode auto [preset] · /mode hands-off FOLDER..."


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
        """What the Hands-off menu lists; while it is on, exactly its folders are ticked."""
        access = self.agent.access
        return access_mod.hands_off_folders(access.root, [str(z) for z in self.agent.ws.ui.hands_off] or access.hands_off_picked())

    def pick(self, mode: str, preset=None, folders=None) -> str:
        """A choice made in the menu. Its folders are remembered for this project, but not from a ghost chat."""
        if folders and not self.agent.incognito:
            self.agent.access.hands_off_picked(folders)
        return self(mode, preset, folders)

    def label(self) -> str:
        """What the status line says."""
        zones = [short(z) for z in self.agent.ws.ui.hands_off]
        where = ", ".join(zones) if len(zones) < 3 else f"{len(zones)} folders"
        return NAMES.get(self.mode) or (f"Auto · {self.preset['label']}" if self.mode == "auto" else
                                        f"Hands-off in {where}")

    def __call__(self, mode: str, preset=None, folders=None) -> str:
        """Change it; returns the new label."""
        was_ask = self.agent.plan
        self.preset = apply_mode(self.agent, mode, folders, preset or self.preset["name"])[3] or \
            presets.find(self.preset["name"]) or auto_preset("default")
        if said := _tell_run(self.agent, was_ask):
            self.agent.ui.info(f"({said})")
        if note := remotes_note(self.agent):
            self.agent.ui.info(f"({note})")
        return self.label()

    def command(self, text: str, piped: bool = False) -> str:
        """`/mode NAME [preset or FOLDER...]`. A mistake changes nothing; Hands-off never guesses a folder. Piped text
        may only ask for more approvals, never fewer: nobody is there to see it."""
        try:
            words = shlex.split(text)[1:]
        except ValueError:
            return f"a quote is not closed · {USAGE}"
        name, rest = (words[0].lower(), words[1:]) if words else ("", [])
        if name in ("ask", "edit") and not rest:
            return self(name)
        if piped and name in ("auto", "hands-off"):
            return "mode not changed. Without a terminal, start mentat with --auto-preset or --hands-off FOLDER"
        if name == "auto":
            want = " ".join(rest).lower()
            found = [p for p in self.presets() if want in (p["name"].lower(), p["label"].lower())]
            if want and not found:
                every, wrong = presets.load()
                return f"no preset {want!r}; there is: {', '.join(p['label'] for p in every.values())}" + (f" · {wrong}" if wrong else "")
            return self(name, found[0]["name"] if want else None)
        if name == "hands-off" and rest:
            root = self.agent.access.root  # "." is the project, wherever mentat was started
            rest = [f if f.startswith("~") else str(root / f) for f in rest]
            refused = [f"{f} ({why})" for f in rest if (why := _refusal(f))]
            return f"mode not changed. Hands-off won't take: {'; '.join(refused)}" if refused else self("hands-off", folders=rest)
        return f"{self.label()} · {USAGE}"


def heard(ui, conductor, msg: dict) -> None:
    """On the reader's thread: the session may be busy answering a message, and Ask mode must not wait for that."""
    if msg.get("type") == "set_mode" and msg.get("mode") == "ask" and conductor is not None and (said := conductor.set_plan(True)):
        ui.emit({"type": "mode_note", "mode": "ask", "text": said})


def set_mode_message(ui, agent, msg: dict) -> None:
    """The panel's set_mode: change the mode, tell the panel, and remember the Hands-off folders as the terminal does."""
    was_on, was_ask = bool(agent.ws.ui.hands_off), agent.plan
    m, zones, refused, preset = apply_mode(agent, msg.get("mode"), msg.get("folders"), msg.get("preset"))
    folders = [str(z) for z in zones]
    ui.emit({"type": "mode", "plan": agent.plan, "mode": m, "folders": folders,
             "preset": {k: preset.get(k, "") for k in ("name", "label", "about", "short")} if preset else None})
    if refused:
        why = "" if msg.get("mode") == "auto" else "Hands-off won't take: "
        ui.emit({"type": "error", "text": why + "; ".join(refused)})
    if said := _tell_run(agent, was_ask):
        ui.emit({"type": "mode_note", "mode": m, "text": said})
    # quiet: the panel re-applying its mode to a restarted agent, which isn't news or a new pick.
    note = remotes_note(agent)
    if msg.get("quiet"):
        if note:
            ui.emit({"type": "mode_note", "mode": m, "text": note})
        return
    # A mode line in the chat, not a reply: the model learns the folders from its system prompt.
    if zones:
        if not agent.incognito:
            agent.access.hands_off_picked(folders)
        ui.emit({"type": "mode_note", "mode": m, "folders": folders,
                 "text": f"Hands-off in {len(zones)} folder{'s' if len(zones) != 1 else ''}" + (f". {note}" if note else "")})
    elif was_on:
        ui.emit({"type": "mode_note", "mode": m, "text": "Hands-off is off. Approvals as usual."})


POPOVERS = ("hands_off_menu", "hands_off_add", "auto_menu", "edit_presets")


def popover_message(ui, agent, msg: dict) -> None:
    folders_message(ui, agent, msg) if str(msg.get("type")).startswith("hands_off") else presets.message(ui, msg)


def folders_message(ui, agent, msg: dict) -> None:
    """The panel's Hands-off popover: the same folders and ticks as the terminal's menu, and folders to add to it."""
    if msg.get("type") == "hands_off_add":
        items, refused = [], []
        for f in msg.get("folders") or []:
            why = _refusal(str(f))
            if why:
                refused.append(f"{f}: {why}")
            else:
                items.append({"path": str(Path(str(f)).expanduser().resolve()), "kind": "folder", "why": "Added", "on": True})
        ui.emit({"type": "hands_off_added", "items": items, "refused": refused})
        return
    ui.emit({"type": "hands_off_menu", "items": Switch(agent).folders(), "home": str(Path.home().resolve())})
