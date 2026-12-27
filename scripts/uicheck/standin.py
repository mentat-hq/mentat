"""`mentat web` with answers for the page's newest messages, until webhost.py gives them itself (then this file goes).

    python3 scripts/uicheck/standin.py --no-open --dir FOLDER

The messages: /mnt/project-files/web-page/messages.md. Only for checks and pictures: it reads any file it is asked for.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat import webhost  # noqa: E402

THROUGH = {"list_rules", "revoke_rule", "open_rules", "reset_rules", "edit_presets", "set_profile", "trust_env", "add_read_folder",
           "hands_off_add", "delete_sessions", "clear_history", "open_worker_log"}
STATE = {"pinned": [], "hidden": []}


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False).stdout


class Host(webhost.Host):
    def on_message(self, m: dict) -> None:
        kind, root = m.get("type"), self.folders[0]
        base = {"type": kind, "id": m.get("id")}
        say = self.publish
        scene = json.loads(os.environ.get("MENTAT_STANDIN") or "{}")  # {"projects": [...], "ask": path}
        if kind == "projects":
            items = scene.get("projects") or [{"path": str(root), "name": root.name, "last": time.time()}]
            say({**base, "now": str(root), "items": items})
        elif kind == "project_open" and m.get("path") == scene.get("ask"):
            say({"type": "project_ask", "id": m.get("id"), "path": m["path"], "name": Path(m["path"]).name, "rules": True})
        elif kind in ("project_open", "project_trust"):
            path = Path(m["path"])
            if m.get("yes", True):
                self._kill()
                self.folders = [path]
                self.command = [*self.command[:self.command.index("--dir")], "--dir", str(path)]
                self.start()
                say({"type": "project", "id": m.get("id"), "path": str(path), "name": path.name})
        elif kind == "folders":
            at = Path(m.get("path") or Path.home())
            names = sorted((d.name for d in at.iterdir() if d.is_dir()), key=lambda n: (n.startswith("."), n.lower()))
            say({**base, "path": str(at), "up": None if at == at.parent else str(at.parent), "names": names})
        elif kind == "files":
            paths = git(root, "ls-files", "-co", "--exclude-standard").splitlines()
            say({**base, "paths": paths[:5000], "more": len(paths) > 5000})
        elif kind == "file":
            try:
                say({**base, "path": m["path"], "text": (root / m["path"]).read_text(), "more": False})
            except (OSError, ValueError):
                say({**base, "path": m["path"], "why": "That file can't be shown here."})
        elif kind == "changes":
            files = []
            for line in git(root, "status", "--porcelain", "-uall").splitlines():
                state = {"?": "new", "A": "new", "D": "deleted", "R": "renamed"}.get(line.strip()[0], "edited")
                nums = git(root, "diff", "HEAD", "--numstat", "--", line[3:]).split()
                size = len((root / line[3:]).read_text().splitlines()) if state == "new" else 0
                files.append({"path": line[3:], "state": state, "added": int(nums[0]) if nums else size, "removed": int(nums[1]) if nums else 0})
            say({**base, "files": files, "where": ""})
        elif kind == "change":
            text = git(root, "diff", "HEAD", "--", m["path"]) or git(root, "diff", "--no-index", "--", "/dev/null", m["path"])
            say({**base, "path": m["path"], "diff": text})
        elif kind == "engine_models":
            say({**base, "models": [{"name": "qwen3.8:27b-q3", "size": "13 GB"}, {"name": "gemma4:12b", "size": "8.1 GB"}]})
        elif kind in ("engine", "editor_open", "update"):
            say({"type": "notice", "notice": kind, "level": "info", "text": {"editor_open": "Opened in your editor.", "update": "mentat is up to date."}.get(kind, "Done.")})
        elif kind in ("starter_set", "starter_add", "get_starters", "hide_starter"):
            for key in ("pinned", "hidden"):
                if key in m:
                    STATE[key] = [s for s in STATE[key] if s != m["starter"]] + ([m["starter"]] if m[key] else [])
            say({"type": "starters", "items": [], **STATE})
        elif kind in THROUGH:
            self.send(m)
        else:
            super().on_message(m)


webhost.Host = Host
if __name__ == "__main__":
    from mentat.cli import main
    sys.argv = ["mentat", "web", *sys.argv[1:]]
    sys.exit(main())
