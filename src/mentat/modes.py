"""Chat modes: ask, edit, auto and shai-hulud, shared by the panel's set_mode and the CLI flags."""
from pathlib import Path

from . import access as access_mod
from .approvals import auto_preset


def apply_mode(agent, mode, folders=None, preset=None) -> tuple[str, list[Path], list[str], dict | None]:
    """Switch to ask, edit, auto or shai-hulud (the panel's set_mode and the --shai-hulud/--auto-preset flags).
    Refused Shai-Hulud folders come back with their reason; with none left the mode falls back to edit."""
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
    agent.ws.ui.auto_edit = m in ("auto", "shai-hulud")
    agent.ws.ui.worm = zones
    agent.set_plan(m == "ask")  # rebuilds the system prompt, which now names the worm's folders
    p = auto_preset(preset or "default") if m == "auto" else None
    agent.ws.ui.auto_preset = p
    return m, zones, refused, p


def current(agent) -> str:
    """The mode the agent is in now, by the name apply_mode takes."""
    ui = agent.ws.ui
    return "ask" if agent.plan else "shai-hulud" if ui.worm else "auto" if ui.auto_edit else "edit"


def switcher(agent):
    """The terminal's mode switch (Shift+Tab, /plan, /act). Auto comes back with the preset the chat started with."""
    preset = agent.ws.ui.auto_preset
    return lambda mode: apply_mode(agent, mode, preset=preset)
