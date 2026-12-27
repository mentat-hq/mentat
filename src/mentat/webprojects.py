"""The projects in mentat's page: the list, opening another one, and the question that comes before a new one.

Nothing in a folder is read or run before the person trusts it: no rules, no settings, no git. The list of trusted folders
is the terminal's (tui.py), so one yes counts in both."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from . import tui

if TYPE_CHECKING:
    from .webhost import Host

RULES = (".mentat", "AGENTS.md", "CLAUDE.md", ".claude", ".github/copilot-instructions.md")
HOME = "That is your home folder, with everything you have in it. Open a folder inside it."


class Projects:
    KINDS = frozenset({"projects", "project_open", "project_trust", "project_forget"})

    def __init__(self, host: Host):
        self.host = host
        self.asked: Path | None = None  # the folder that the last question was about

    @staticmethod
    def saves(m: dict) -> bool:
        """One after the other: a yes answers the question before it."""
        return True

    def handle(self, m: dict) -> None:
        kind, answer = m["type"], {"id": m.get("id")}
        if kind == "projects":
            self.list(answer)
            return
        path = Path(str(m.get("path") or "")).expanduser()
        if kind == "project_forget":
            self.host.state.project(path, gone=True)
            self.list({**answer, "type": "projects"})
            return
        try:
            path = path.resolve(strict=True)
        except (OSError, RuntimeError):
            path = Path()
        if kind == "project_trust":
            asked, self.asked = self.asked, None
            if m.get("yes") is not True:
                return
            if path != asked:
                self.host.publish({"type": "project", **answer, "path": str(path), "name": path.name, "why": "The folder has changed meanwhile. Open it again."})
                return
            tui.remember_trust(path)
        why = why_not(path) or self.host.busy()
        if not why and not tui.is_trusted(path):
            self.asked = path
            self.host.publish({"type": "project_ask", **answer, "path": str(path), "name": path.name, "rules": any((path / r).exists() for r in RULES)})
            return
        said = {"type": "project", **answer, "path": str(path), "name": path.name}
        if not why:
            why = self.host.open([path], lambda: self.host.publish(said))
        if why:
            self.host.publish({**said, "why": why})

    def list(self, answer: dict) -> None:
        rows = self.host.state.projects()
        known = [*rows, *(f for f in tui.trusted_folders() if f not in rows)]
        self.host.publish({"type": "projects", **answer, "now": "" if self.host.empty else str(self.host.folders[0]), "items": [
            {"path": f, "name": Path(f).name, "last": rows.get(f, {}).get("last") or 0}
            for f in known if not rows.get(f, {}).get("gone") and Path(f).is_dir()]})


def why_not(path: Path) -> str:
    if path == Path() or not path.is_dir():
        return "That folder isn't there any more."
    return HOME if Path.home().resolve().is_relative_to(path) else ""
