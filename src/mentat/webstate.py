"""What mentat's page remembers from one start to the next: your projects with their mode, and how you set the starters.

The page itself can't keep it: its address is new at each start, and what a browser stores goes by address. Nothing here
grants a right. Hands-off is never saved: a start comes back in the last safe mode. The settings are in settings.py."""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import access

SAFE = ("ask", "edit", "auto")


class State:
    def __init__(self, folder: Path | None = None):
        self.file = (folder or Path.home() / ".local" / "share" / "mentat") / "page.json"

    def read(self) -> dict:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _change(self, change) -> None:
        with access.one_writer(self.file.with_suffix(".lock")):
            data = self.read()
            change(data)
            access.write_json(self.file, data)

    # ---------- lists of names, such as the pinned starters ----------

    def names(self, key: str) -> list[str]:
        got = self.read().get(key)
        return [n for n in got if isinstance(n, str)] if isinstance(got, list) else []

    def mark(self, key: str, name: str, on: bool) -> None:
        def change(data: dict) -> None:
            had = data.get(key) if isinstance(data.get(key), list) else []
            data[key] = [n for n in had if n != name] + ([name] if on else [])
        self._change(change)

    def take(self, key: str, names: list[str]) -> None:
        """What VS Code had, once and in one step: what you change here later wins."""
        def change(data: dict) -> None:
            moved = data.get("fromVSCode") if isinstance(data.get("fromVSCode"), list) else []
            if key not in moved:
                had = data.get(key) if isinstance(data.get(key), list) else []
                data[key], data["fromVSCode"] = list(dict.fromkeys([*had, *names])), [*moved, key]
        self._change(change)

    # ---------- projects ----------

    def projects(self) -> dict[str, dict]:
        """{folder: {last, mode, preset, gone}}, the last one used first."""
        got = self.read().get("projects")
        rows = {p: r for p, r in got.items() if isinstance(r, dict)} if isinstance(got, dict) else {}
        return dict(sorted(rows.items(), key=lambda kv: -_number(kv[1].get("last"))))

    def project(self, path: Path, **values) -> dict:
        """What is saved for this project, after saving `values`."""
        if values:
            def change(data: dict) -> None:
                rows = data["projects"] = data.get("projects") if isinstance(data.get("projects"), dict) else {}
                rows[str(path)] = {**(rows.get(str(path)) or {}), **values}
            self._change(change)
        return self.projects().get(str(path), {})

    def opened(self, path: Path) -> None:
        self.project(path, last=int(time.time()), gone=False)

    def mode(self, path: Path) -> tuple[str, str]:
        """(mode, Auto preset) to start this project in."""
        row = self.project(path)
        return (row["mode"] if row.get("mode") in SAFE else "edit",
                row["preset"] if isinstance(row.get("preset"), str) and row["preset"] else "default")


def _number(value) -> float:
    return value if isinstance(value, (int, float)) else 0
