"""Your saved settings: one file for the terminal and VS Code, ~/.config/mentat/settings.json.

TABLE names each setting once, by the name VS Code has for it (without "mentat."). A chat option such as --model beats the
file for that chat. Allowed commands are kept with the other approvals, in access.json. The first read takes over what VS
Code has; after that this file is what counts. Not here: mentat.command, which VS Code needs before there is a mentat to ask.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import NamedTuple

from . import access, other_agents, vscode
from .system import detect_os

SEEDED = "_fromVSCode"  # in the file: whether it took over VS Code's values
ALLOW_SEEDED = "_allowedFromVSCode"  # and the commands allowed there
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
    Setting("webPort", 0, "the page's port, 0 takes 6767 or else 7676"),
    Setting("editor", "", "the program that opens your files from the page, empty picks one"),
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
    if s.key == "webPort" and type(value) is int and value and not 1024 <= value < 65536:
        return False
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


def _lock():
    return access.one_writer(folder() / "settings.lock")


def may_change() -> None:
    if os.environ.get("MENTAT_RUNS_THIS"):  # workspace.command_env
        raise ValueError("a command that mentat runs can't change its settings: do it yourself, in a terminal or in Settings")


def save(changes: dict) -> None:
    """Write these settings; None takes one back to its default. The rest of the files stays."""
    with _lock():
        _write(changes)


def _write(changes: dict) -> None:
    may_change()
    if ALLOW in changes:
        file = folder() / "access.json"
        access.write_json(file, {**_read(file), "allowed_commands": changes[ALLOW] or []})
    if rest := {k: v for k, v in changes.items() if k != ALLOW}:
        data = {**_read(path()), **rest}
        access.write_json(path(), {k: v for k, v in data.items() if v is not None})


def take_over(seen: dict) -> None:
    """What VS Code has when it opens, {name: value}. It counts once, where this file has nothing; then the file does.
    A remote window (WSL, SSH) doesn't see the values of the computer it runs on: those come from VS Code's file."""
    if not path().exists() or not _read(path()).get(ALLOW_SEEDED):
        seen = {**(_vscode_has() or {}), **seen}
    with _lock():
        data = _read(path())
        new = {k: v for k, v in seen.items() if k in TABLE and k != ALLOW and k not in data and _valid(TABLE[k], v)} if not data.get(SEEDED) else {}
        if not data.get(ALLOW_SEEDED):
            now = _read(folder() / "access.json").get("allowed_commands") or []
            theirs = seen.get(ALLOW)
            if isinstance(theirs, str):  # how VS Code had them before 0.1.173
                theirs = [c.strip() for c in re.split(r"[\n,]", theirs) if c.strip()]
            theirs = theirs if _valid(TABLE[ALLOW], theirs) else []
            new[ALLOW] = list(dict.fromkeys([*now, *theirs]))
        if new or not data.get(SEEDED):
            _write({**new, SEEDED: True, ALLOW_SEEDED: True})


def exchange(words: list[str]) -> str:
    """For the extension: `take-over JSON` or `save JSON` ({} changes nothing), then every setting as JSON."""
    values = json.loads(" ".join(words[1:]) or "{}")
    if not isinstance(values, dict):
        raise ValueError("not a list of settings")
    if words[0] == "take-over":
        take_over(values)
    elif values:
        good = {k: v for k, v in values.items() if k in TABLE and (v is None or _valid(TABLE[k], v))}
        save(good)
        if bad := sorted(values.keys() - good):  # the rest is saved; VS Code shows this and gets the old value back
            print(f"{', '.join(bad)}: not a value mentat knows, so the last one stays", file=sys.stderr)
    _read(path())  # one that can't be read is an error here: VS Code must not take the defaults for it
    return json.dumps(load())


def _vscode_has() -> dict | None:
    """mentat's settings in VS Code's user settings, by name. None when they can't be read."""
    try:
        file = vscode_file()
        found = json.loads(vscode.strip_jsonc(file.read_text(encoding="utf-8")) or "{}") if file else None
    except (OSError, ValueError, KeyError):  # KeyError: Windows without APPDATA
        return None
    return {k.removeprefix("mentat."): v for k, v in found.items() if k.startswith("mentat.")} if isinstance(found, dict) else None


def _seed() -> dict:
    """The first time: what VS Code has in its user settings. It keeps its own copy."""
    found = _vscode_has()
    with _lock():
        if path().exists():  # VS Code was faster
            return _read(path())
        # Not the allowed commands: until VS Code writes them here too, one removed there would stay allowed.
        data = {SEEDED: found is not None} | {k: v for k, v in (found or {}).items() if k in TABLE and k != ALLOW and _valid(TABLE[k], v)}
        if not os.environ.get("MENTAT_RUNS_THIS"):  # such a command could name another file as VS Code's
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
    if isinstance(s.default, int):
        if text != "0" and not (text.isdigit() and 1024 <= int(text) < 65536):
            raise ValueError(f"{s.key} is a number from 1024 to 65535, or 0")
        return int(text)
    if s.choices and text not in s.choices:
        raise ValueError(f"{s.key} is one of: {', '.join(s.choices)}")
    return text


def command(words: list[str]) -> tuple[bool, str]:
    """`mentat config ...` and /config: [KEY [VALUE | --remove VALUE | --reset]]. Whether it worked, and what to say.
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


def typed(text: str, piped: bool = False) -> str:
    """What /config says. Piped text only shows: a saved setting may take approvals away for good."""
    try:
        words = shlex.split(text)
        return "piped text can't change a setting: use `mentat config`" if piped and len(words) > 1 else command(words)[1]
    except ValueError:
        return "a quote is not closed"
