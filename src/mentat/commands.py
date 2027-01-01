"""The terminal chat's slash commands: their names, /help, and those that only answer with a line.

The rest (/clear, /resume, /edit, /paste, ...) touch the screen or the input box, so each chat does them itself: termchat.py,
and plain.py for pipes.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from . import allowed, blocked, llm, modes, rewind, runundo, settings, sources, termnews

# One name each (shown by /help, completed with Tab).
COMMANDS = [
    ("/help", "", "show commands and keys"),
    ("/status", "", "model, mode, folder, context used"),
    ("/model", "[name]", "show or switch the model"),
    ("/mode", "[name]", "pick ask, edit, auto or hands-off"),
    ("/thoughts", "", "print the model's thinking of the last run"),
    ("/copy", "", "copy the last answer"),
    ("/quote", "[message]", "quote the last answer in your next message"),
    ("/edit", "", "undo the last turn and its edits, retype it"),
    ("/compact", "", "summarise the chat to free context"),
    ("/clear", "", "start a new chat"),
    ("/resume", "[words]", "pick an older chat of this folder"),
    ("/undo", "[run]", "revert the last edit, or files of a run"),
    ("/rollback", "", "revert the last turn"),
    ("/paste", "[prompt]", "attach the clipboard screenshot"),
    ("/add-folder", "path", "let mentat read another folder"),
    ("/trust", "[on|off|number|site]", "trust a site that was blocked"),
    ("/trust-env", "on|off", "let mentat read .env values"),
    ("/allowed", "[remove number]", "commands you allowed here from a card"),
    ("/config", "[name] [value]", "show or save a setting"),
    ("/profile", "name", "coder, sysops, ux or stats"),
    ("/wafer", "file [wafer] [column]", "draw a wafer map of a data file"),
    ("/news", "", "what's new in the terminal"),
    ("/exit", "", "leave (also /quit, Ctrl-D)"),
]
# The others change the chat that a run is working on, so they wait for its end. Taking back an approval only makes it ask more.
DURING_A_RUN = ("/help", "/status", "/mode", "/thoughts", "/allowed", "/news")
QUEUES = "While mentat works, Enter queues a message and Up takes it back"
ASKS = "While mentat works you can ask it things: it answers at once and works on"
KEYS = ("Keys:\n  Enter sends · Alt+Enter new line · Tab completes · Up/Down history\n"
        "  Shift+Tab ask/edit/auto · Ctrl-L clears · Ctrl-C stops or clears, twice leaves\n"
        f"  {QUEUES}\n"
        "  Ctrl+V attaches a copied picture (Alt+V in Windows Terminal) · so does pasting or dropping its file")
HELP = "Commands:\n" + "\n".join(f"  {n + (' ' + a if a else ''):<20} {d}" for n, a, d in COMMANDS) + "\n" + KEYS


def _status(agent, conductor) -> str:
    used = agent.last_prompt_tokens
    pct = f" ({used * 100 // agent.context}%)" if used and agent.context else ""
    rate = agent.stats.get("last_tok_s") or 0
    return (f"model {agent.model} · {modes.current(agent)} mode\n"
            f"folder {agent.ws.root}\n"
            f"context {used:,} of {agent.context:,} tokens{pct}" + (f" · last reply {rate:.0f} tok/s" if rate else "")
            + (f"\n{conductor.status_line()}" if conductor is not None and conductor.busy else ""))


def _model(agent, conductor, name: str) -> str:
    have = llm.local_models()
    if not name:
        return f"model {agent.model} · installed: {', '.join(have) or 'none found'}"
    if name not in have and name in sources.dropped():
        return f"mentat no longer has {name}"
    if name not in have:
        return f"{name} isn't installed (mentat use {name} downloads it)"
    if conductor is not None:
        conductor.front_model = name if conductor.front_model == agent.model else conductor.front_model
        conductor.worker_model = name
    agent.model = name
    agent._system()  # some lines are for one model only
    return f"model: {name}"


def _profile(agent, conductor, name: str) -> str:
    from .agent import PROFILES  # here: only this command needs it
    if not agent.set_profile(name):
        return f"unknown profile {name!r}; choose: {', '.join(PROFILES)}"
    if conductor is not None:
        conductor.profile = name
    return f"profile: {name}"


def wafer_map(agent, line: str, say=lambda text: None, stopped=lambda: False):
    """What /wafer answers, a chart.Answer with its picture. Raises DataError. A ghost chat leaves no copy of the file."""
    from .erg import wafer  # here and below: only this command needs it
    if not agent.ws.ghost:
        return wafer.typed(line, agent.ws.root, say=say, stopped=stopped)
    with tempfile.TemporaryDirectory(prefix="mentat-data-") as home:
        return wafer.typed(line, agent.ws.root, Path(home), say, stopped)


def _wafer(agent, line: str) -> str:
    from .erg import duck, wafer
    try:
        return wafer.said(wafer_map(agent, line))
    except (duck.DataError, OSError, RuntimeError) as e:  # RuntimeError: ~nobody/lots.csv
        return str(e)


ON_PAGE = "The map itself is drawn only in the terminal chat: type the same there."


def on_page(agent, text: str) -> Callable[[Callable[[], bool]], str] | None:
    """What answers this message of the page in place of the model, given a way to tell that Stop was pressed. None: the model does."""
    name, *rest = text.split(maxsplit=1)
    if name.lower() != "/wafer":
        return None

    def reply(stopped: Callable[[], bool]) -> str:
        from .erg import duck
        try:
            return f"{wafer_map(agent, ''.join(rest), stopped=stopped).text()}\n\n{ON_PAGE}"
        except (duck.DataError, OSError, RuntimeError, ValueError) as e:  # ValueError: a NUL in the name
            said, example, line = str(e).partition(" For example: /wafer ")
            return f"{said} For example: `/wafer {line}`" if example and "`" not in line else str(e)
    return reply


def answer(agent, line: str, switch, chats, piped: bool = False, conductor=None) -> str:
    """Do a command and return what it says. /help for one that isn't known, or that lacks what goes after it."""
    name, _, rest = line.strip().partition(" ")
    name, rest = name.lower(), rest.strip()
    if name == "/mode":
        return switch.command(line, piped=piped)
    if name == "/model":
        return _model(agent, conductor, rest)
    if name == "/profile" and rest:
        return _profile(agent, conductor, rest.lower())
    if name == "/add-folder" and rest:
        return agent.access.add_read_folder(rest)
    if name == "/trust-env" and rest.lower() in ("on", "off"):
        return agent.access.set_env_trusted(rest.lower() == "on")
    if name == "/trust":
        return blocked.typed(agent.ui, rest)
    if name == "/wafer":
        return _wafer(agent, rest)
    if name == "/news" and not rest:
        return termnews.said()
    if name == "/allowed":
        return allowed.typed(agent.ui, agent.access, rest)
    if name == "/config":
        return settings.typed(rest, piped)
    if name == "/undo" and rest.lower().split()[:1] == ["run"]:
        return runundo.typed(agent, conductor, rest.lower().split()[1:])
    if name == "/undo" and not rest:
        return rewind.undo(agent, conductor)
    if name == "/rollback" and not rest:
        return rewind.rollback(agent, conductor)
    if name == "/status" and not rest:
        return _status(agent, conductor) + chats.holds()
    return HELP if conductor is None else HELP.replace(QUEUES, ASKS)
