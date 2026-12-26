"""Your saved settings: one file for the terminal and VS Code, ~/.config/mentat/settings.json.

TABLE names each setting once, by the name VS Code has for it (without "mentat."). A chat option such as --model beats the
file for that chat. Allowed commands are kept with the other approvals, in access.json. The first read takes over what VS
Code has; after that this file is what counts. Not here: mentat.command, which VS Code needs before there is a mentat to ask.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

from . import access, other_agents, vscode
from .system import detect_os

SEEDED = "_fromVSCode"  # in the file: whether VS Code's values could be read when it was made
ALLOW = "allowCommands"


class Setting(NamedTuple):
    key: str
    default: object
    about: str
    arg: str = ""       # the chat option that beats it for one chat, as argparse names it
    choices: tuple = ()


TABLE = {s.key: s for s in (
    Setting("model", "", "model to use, empty picks one for your graphics card", "model"),
    Setting("orchestrator", True, "a conductor answers you while workers do the work", "orchestrator"),
    Setting("workerWorktrees", True, "each worker on its own branch", "worktrees"),
    Setting("autoEdit", False, "apply edits without asking", "auto_edit"),
    Setting("autoChecks", True, "run tests after edits, fix failures", "checks"),
    Setting("attribution", True, "add mentat as co-author", "attribution"),
    Setting("notify", True, "desktop notification when mentat needs you or finishes", "notify"),
    Setting("otherAgents", other_agents.CHOICES[0], "when Hands-off wants to start another AI agent", "other_agents", tuple(other_agents.CHOICES)),
    Setting("historyKeep", "forever", "delete older chats", "history_days", ("forever", "90 days", "30 days", "7 days")),
    Setting("railStyle", "line", "the turn rail in VS Code's panel", "", ("line", "dots", "stars", "resonance", "stitch")),
    Setting(ALLOW, [], "commands that run without asking"),
)}


def folder() -> Path:
    return Path.home() / ".config" / "mentat"


def path() -> Path:
    return folder() / "settings.json"


def vscode_file() -> Path | None:
    return vscode.user_settings_path(detect_os())


def _read(file: Path) -> dict:
    """{} when it isn't there. ValueError when it can't be read: writing would then lose what is in it."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError(f"can't read {file}: {e}") from None
    if not isinstance(data, dict):
        raise ValueError(f"can't read {file}: it must be {{...}}")
    return data


def _valid(s: Setting, value) -> bool:
    if isinstance(s.default, list):
        return isinstance(value, list) and all(isinstance(x, str) for x in value)
    return type(value) is type(s.default) and (not s.choices or value in s.choices)


def load() -> dict:
    """Every setting. A value that makes no sense counts as not set. MENTAT_SETTINGS=off (benches): the defaults."""
    data: dict = {}
    if os.environ.get("MENTAT_SETTINGS") != "off":
        for read in (lambda: _read(path()) if path().exists() else _seed(),
                     lambda: {ALLOW: _read(folder() / "access.json").get("allowed_commands")}):
            try:
                data = {**data, **read()}
            except (OSError, ValueError) as e:
                print(f"mentat: {e}", file=sys.stderr)
    return {k: data[k] if k in data and _valid(s, data[k]) else s.default for k, s in TABLE.items()}


def save(changes: dict) -> None:
    """Write these settings; None takes one back to its default. The rest of the files stays."""
    if ALLOW in changes:
        file = folder() / "access.json"
        access.write_json(file, {**_read(file), "allowed_commands": changes[ALLOW] or []})
    if rest := {k: v for k, v in changes.items() if k != ALLOW}:
        data = {**_read(path()), **rest}
        access.write_json(path(), {k: v for k, v in data.items() if v is not None})


def _seed() -> dict:
    """The first time: what VS Code has in its user settings. It keeps its own copy."""
    found = None
    try:
        file = vscode_file()
        raw = file.read_text(encoding="utf-8") if file else ""
        found = json.loads(vscode.strip_jsonc(raw) or "{}") if file else None
    except (OSError, ValueError, KeyError):  # KeyError: Windows without APPDATA
        pass
    seen = found if isinstance(found, dict) else {}
    # Not the allowed commands: until VS Code writes them here too, one removed there would stay allowed.
    data = {SEEDED: isinstance(found, dict)} | {k: v for k, s in TABLE.items() if k != ALLOW and _valid(s, v := seen.get("mentat." + k))}
    access.write_json(path(), data)
    return data


def fill(args, saved: dict | None) -> None:
    """Give each chat option that wasn't typed its saved value (None: nothing is read). --orchestrator and --worktrees stay
    None unless they are turned off here: what is on by itself depends on the kind of chat."""
    for key, s in TABLE.items():
        if not s.arg or getattr(args, s.arg, None) is not None:
            continue
        value = saved[key] if saved else s.default
        if key == "historyKeep":
            value = int(m.group()) if (m := re.match(r"\d+", value)) else 0
        if key in ("orchestrator", "workerWorktrees") and value or key == "model" and not value:
            value = None
        setattr(args, s.arg, value)


def _text(value) -> str:
    return ", ".join(value) or "none" if isinstance(value, list) else {True: "on", False: "off", "": "automatic"}.get(value, str(value))


def _parse(s: Setting, text: str):
    if isinstance(s.default, bool):
        value = {"on": True, "true": True, "yes": True, "off": False, "false": False, "no": False}.get(text.lower())
        if value is None:
            raise ValueError(f"{s.key} is on or off")
        return value
    if s.choices and text not in s.choices:
        raise ValueError(f"{s.key} is one of: {', '.join(s.choices)}")
    return text


def command(words: list[str]) -> tuple[bool, str]:
    """`mentat config ...`: [KEY [VALUE | --remove VALUE | --reset]]. Whether it worked, and what to say.
    For the allowed commands a VALUE is one more, and --remove takes one away."""
    now = load()
    if not words:
        return True, "\n".join(f"{k:<16} {_text(now[k]) if k != ALLOW else str(len(now[k])) + ' of your own':<22} {s.about}"
                               for k, s in TABLE.items()) + f"\n\nSaved in {path()}, for the terminal and VS Code."
    key, rest = next((k for k in TABLE if k.lower() == words[0].lower()), ""), words[1:]
    if not key:
        return False, f"no setting {words[0]!r}; there is: {', '.join(TABLE)}"
    s, value = TABLE[key], " ".join(rest[1:] if rest[:1] == ["--remove"] else rest).strip()
    if not rest:
        return True, "\n".join(now[key]) or "none" if key == ALLOW else f"{key}: {_text(now[key])}" + (f" ({' | '.join(s.choices)})" if s.choices else "")
    try:
        if rest == ["--reset"]:
            save({key: None})
        elif key == ALLOW:
            gone = rest[0] == "--remove"
            if not value or gone and value not in now[key]:
                return False, f"{value or 'nothing'} isn't one of your allowed commands"
            save({key: [c for c in now[key] if c != value] + ([] if gone else [value])})
        elif rest[0] == "--remove":
            return False, f"--remove is for {ALLOW}; --reset takes {key} back to its default"
        else:
            save({key: _parse(s, value)})
    except (OSError, ValueError) as e:
        return False, str(e)
    return True, f"{len(load()[key])} allowed commands of your own" if key == ALLOW else f"{key}: {_text(load()[key])}. It counts from your next chat."
