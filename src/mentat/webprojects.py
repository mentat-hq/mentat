"""The projects in mentat's page: the list, opening another one, and the question that comes before a new one.

Nothing in a folder is read or run before the person trusts it: no rules, no settings, no git. The list of trusted folders
is the terminal's (tui.py), so one yes counts in both."""

from __future__ import annotations

import contextlib
import queue
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from . import tui

if TYPE_CHECKING:
    from .webhost import Host

RULES = (".mentat", "AGENTS.md", "CLAUDE.md", ".claude", ".github/copilot-instructions.md")
HOME = "That is your home folder, with everything you have in it. Open a folder inside it."
GONE = "That folder can't be found. If it was moved or renamed, open it from its new place."
ASKS = "mentat's page asks you first: something you typed there isn't saved."
SILENT = "mentat's page didn't answer. Your project opens once it does, or in a new window."
PATIENCE = 4  # seconds for the page's answer: it waits 2 for a save, and the terminal 10 for ours


class Projects:
    KINDS = frozenset({"projects", "project_open", "project_trust", "project_forget", "project_leave"})

    def __init__(self, host: Host):
        self.host = host
        self.asked: Path | None = None  # the folder that the last question was about
        self.wanted: list[Path] = []  # what a terminal asked for, until the page lets go of what is typed there
        self.said: queue.SimpleQueue[object] = queue.SimpleQueue()  # the page's answers to that

    @staticmethod
    def saves(m: dict) -> bool:
        """One after the other: a yes answers the question before it."""
        return True

    def handle(self, m: dict) -> None:
        kind, answer = m["type"], {"id": m.get("id")}
        if kind == "projects":
            self.list(answer)
            return
        if kind == "project_leave":
            self._leave(m.get("say"))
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

    def want(self, folders: Sequence[Path]) -> str:
        """`mentat web --dir` in a terminal wants these, which the person trusts. An open page saves what is typed there first,
        and asks the person about what it can't save. "": open, or a run is on. Else ASKS or SILENT, and nothing has changed yet."""
        host, folders = self.host, [*folders]
        if host.busy() or folders == host.folders and not host.empty:
            return ""
        if host.shown():
            self.said, self.wanted = queue.SimpleQueue(), folders
            host.publish({"type": "project_leave"})
            for _ in range(int(PATIENCE / 0.2)):
                with contextlib.suppress(queue.Empty):
                    return "" if self.said.get(timeout=0.2) == "yes" else ASKS
                host.publish({"type": "project_leave", "again": True})  # to a window that was just closed only a second line fails
                if not host.shown():
                    break  # nobody is left to ask
            else:
                if self.wanted:
                    return SILENT
                with contextlib.suppress(queue.Empty):
                    self.said.get(timeout=PATIENCE)  # the yes is here, and they are just opening
                return ""
        self.wanted = []
        host.draft = ""  # left in a window that is closed: not for this project, which may bring a message of its own
        host.open(folders)
        return ""

    def _leave(self, say) -> None:
        """The page's answer: yes, no, or that it asks the person."""
        folders, said = self.wanted, self.said  # opening takes a moment, and the next one to ask has its own queue
        if say in ("yes", "no"):
            self.wanted = []
        if say == "yes" and folders:
            why = "" if all(f.is_dir() for f in folders) else GONE
            if why := why or self.host.open(folders, lambda: self.host.publish({"type": "project", "path": str(folders[0]), "name": folders[0].name})):
                self.host.notice("project_leave", "warn", why)
        said.put(say)

    def list(self, answer: dict) -> None:
        rows = self.host.state.projects()
        known = [*rows, *(f for f in tui.trusted_folders() if f not in rows)]
        self.host.publish({"type": "projects", **answer, "now": "" if self.host.empty else str(self.host.folders[0]), "items": [
            {"path": f, "name": Path(f).name, "at": near(Path(f).parent), "last": rows.get(f, {}).get("last") or 0}
            for f in known if not rows.get(f, {}).get("gone") and Path(f).is_dir()]})


def near(folder: Path) -> str:
    """Where a project lies: ~/Documents/analysis. From four folders on its start and the last two, as in
    /mnt/c/…/Documents/lab, which is on a Windows drive seen from WSL."""
    with contextlib.suppress(ValueError):
        folder = Path("~") / folder.relative_to(Path.home().resolve())
    parts = folder.parts
    top = 3 if parts[1:2] == ("mnt",) else 1
    return str(folder) if len(parts) <= top + 3 else str(Path(*parts[:top], "…", *parts[-2:]))


def why_not(path: Path) -> str:
    if path == Path() or not path.is_dir():
        return GONE
    return HOME if Path.home().resolve().is_relative_to(path) else ""
