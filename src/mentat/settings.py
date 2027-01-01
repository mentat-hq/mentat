"""Your saved settings: one file for the terminal and the page, ~/.config/mentat/settings.json.

TABLE names each setting once, by the name that the page and `mentat config` use. A chat option such as --model beats the
file for that chat. Allowed commands are kept with the other approvals, in access.json.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import NamedTuple

from . import access, ollama, other_agents, sources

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
    Setting("otherAgents", {}, "AI agents that Hands-off may start: AGENT=reject, ask or allow", "other_agents"),
    Setting("historyKeep", "forever", "delete older chats", "history_days", ("forever", "90 days", "30 days", "7 days")),
    Setting("theme", "dark", "how the page looks, computer follows your desktop", "", ("dark", "light", "computer")),
    Setting("railStyle", "line", "the turn rail beside the chat", "", ("line", "dots", "stars", "resonance", "stitch")),
    Setting("chartBuilder", False, "change a chart on the page yourself, still being built"),
    Setting("suggest", True, "suggest what comes next while you type a command in the page's terminal"),
    Setting("webPort", 0, "the page's port, 0 takes 6767 or else 7676"),
    Setting("editor", "", "the program that opens your files from the page, empty picks one"),
    Setting("updateCheck", True, "ask GitHub every 6 hours if a new mentat is out"),
    Setting(ALLOW, [], "commands that run without asking"),
)}


def folder() -> Path:
    return Path.home() / ".config" / "mentat"


def path() -> Path:
    return folder() / "settings.json"


def _read(file: Path) -> dict:
    """{} when it isn't there. ValueError when it can't be read: writing would then lose what is in it."""
    step = "Repair the file or move it away. Until then mentat uses its defaults and saves no settings" if file == path() else "Repair the file"
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError(f"can't read {file}: {e}. {step}") from None
    if not isinstance(data, dict):
        raise ValueError(f"can't read {file}: all of it must be one {{...}}. {step}")
    return data


def _dropped(model) -> bool:
    """A model that mentat no longer has. A server that the person started (MENTAT_LLAMACPP_API) can still have it."""
    return bool(model) and model in sources.dropped() and not os.environ.get("MENTAT_LLAMACPP_API")


def _valid(s: Setting, value) -> bool:
    if s.key == "otherAgents":
        return other_agents.valid(value)
    if isinstance(s.default, list):
        return isinstance(value, list) and all(isinstance(x, str) for x in value)
    if s.key == "webPort" and type(value) is int and value and not 1024 <= value < 65536:
        return False
    if s.key == "model" and _dropped(value):
        return False  # mentat's own pick for this computer, then
    return type(value) is type(s.default) and (not s.choices or value in s.choices)


def load() -> dict:
    """Every setting. A value that makes no sense counts as not set. MENTAT_SETTINGS=off (benches): the defaults."""
    data: dict = {}
    if os.environ.get("MENTAT_SETTINGS") != "off":
        for read in (lambda: _read(path()),
                     lambda: {ALLOW: _read(folder() / "access.json").get("allowed_commands")}):
            try:
                data = {**data, **read()}
            except (OSError, ValueError) as e:
                print(f"mentat: {e}", file=sys.stderr)
        if was_offline():
            data["updateCheck"] = False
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


def was_offline() -> bool:
    """`mentat offline on`, a command that is gone, and left_offline() didn't run yet. Under Ollama a firewall rule was its
    only sign. That one needs sudo to go, so a file says that it no longer counts."""
    return (folder() / "offline").exists() or ollama.RULE_UNIT.exists() and not (folder() / "offline-left").exists()


def left_offline() -> str:
    """Once, for someone who had `mentat offline on`: save its part about updates as the setting, and the line that says so."""
    try:
        if os.environ.get("MENTAT_SETTINGS") == "off" or not was_offline():
            return ""
        save({"updateCheck": False})
        if ollama.RULE_UNIT.exists():
            (folder() / "offline-left").touch()
        (folder() / "offline").unlink(missing_ok=True)
    except (OSError, ValueError):
        return ""  # nothing could be written: load() keeps the check off all the same
    return ("The command mentat offline is gone, and you had it on. The check for updates stays off (Settings, App), "
            "but mentat can download again what it needs, such as a newer engine or its model.")


def left() -> str:
    """What changed about someone's saved settings because mentat no longer has a thing. Each is said once."""
    return " ".join(filter(None, (left_offline(), left_model())))


def left_model() -> str:
    """Once, for someone whose saved model mentat no longer has: take it out of the file, and the line that says so."""
    try:
        old = _read(path()).get("model") if os.environ.get("MENTAT_SETTINGS") != "off" else ""
        if not _dropped(old):
            return ""
    except (OSError, ValueError):
        return ""
    with contextlib.suppress(OSError, ValueError):  # a file that can't be written: load() leaves it out all the same
        save({"model": None})
    from . import engine, hardware
    size = next((f" To delete its files ({m['bytes'] / 1e9:.1f} GB), run: mentat engine remove {old}" for m in engine.unused() if m["name"] == old), "")
    return f"mentat no longer has {old}, so your model is now {hardware.detect().model}, its pick for this computer.{size}"


def _write(changes: dict) -> None:
    may_change()
    if ALLOW in changes:
        file = folder() / "access.json"
        access.write_json(file, {**_read(file), "allowed_commands": changes[ALLOW] or []})
    if rest := {k: v for k, v in changes.items() if k != ALLOW}:
        data = {**_read(path()), **rest}
        access.write_json(path(), {k: v for k, v in data.items() if v is not None})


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
    if isinstance(value, dict):
        return ", ".join(f"{k}={v}" for k, v in value.items()) or "none"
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
    if s.key == "model" and _dropped(text):
        raise ValueError(f"mentat no longer has {text}")
    return text


def command(words: list[str]) -> tuple[bool, str]:
    """`mentat config ...` and /config: [KEY [VALUE | --remove VALUE | --reset]]. Whether it worked, and what to say.
    For the allowed commands a VALUE is one more, and --remove takes one away."""
    now = load()
    if not words:
        return True, "\n".join(f"{k:<16} {_text(now[k]) if k != ALLOW else str(len(now[k])) + ' of your own':<22} {s.about}"
                               for k, s in TABLE.items()) + f"\n\nSaved in {path()}, for the terminal and the page."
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
        elif key == "otherAgents" and rest[0] != "--remove":
            save({key: {**now[key], **other_agents.parse(value)}})  # the others stay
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
