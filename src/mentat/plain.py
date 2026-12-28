"""The chat as plain text: for pipes, TERM=dumb and windows too small for the input box (termchat.py)."""

from __future__ import annotations

import sys
from collections.abc import Callable

from . import chatswitch, commands, llm, modes, msgcmds, pictures, resume


def _safely(agent, fn: Callable, *args, **kwargs) -> None:
    """An error or Ctrl-C ends the run, never the chat."""
    try:
        fn(*args, **kwargs)
        if getattr(agent, "was_cancelled", False):   # it has put the chat in order
            agent.ui.info("\n(stopped)")
            agent.was_cancelled = False
    except KeyboardInterrupt:
        agent.ui.info("\n(stopped)")
    except (OSError, RuntimeError) as e:
        agent.ui.info(f"error talking to {llm.engine_name()}: {e}. Is it running? (mentat doctor)")


def _next(agent, switch) -> str | None:
    """The next line, None at the end. Piped tasks come one per line: `echo "fix the test" | mentat`."""
    if not sys.stdin.isatty():
        return sys.stdin.readline() or None
    try:
        return agent.ui._input(f"\n{switch.mode}> ", fresh=False)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def repl(agent, first_task: str | None = None, once: bool = False, last: bool = False, name: str | None = None) -> int:
    ui, switch, chats = agent.ui, modes.Switch(agent), resume.Chats(agent)
    if last or name is not None:
        ui.info(chats.command(name or ""))
        if first_task and len(agent.messages) < 2:  # it could not be opened: the message is not for a new chat
            return 1
    line = first_task
    while True:
        if line is None and (once or (line := _next(agent, switch)) is None):
            return 0
        line = line.strip()
        cmd, _, rest = line.partition(" ")
        cmd, rest = cmd.lower(), rest.strip()
        if rest and cmd in ("/quit", "/exit", "/clear", "/copy", "/compact", "/edit", "/thoughts"):
            cmd = "/"       # "/clear the cache please" is a message, so it only gets /help
        if cmd in ("/quit", "/exit"):
            return 0
        if cmd == "/clear":
            agent.reset()
            chatswitch.forget(agent)
            ui.info("new conversation")
        elif cmd == "/resume":
            ui.info(chats.command(rest))
        elif cmd == "/copy":
            ui.info(msgcmds.copy(agent))
        elif cmd == "/quote":
            quoted = msgcmds.quote(agent)
            if quoted and rest:
                _safely(agent, agent.run, quoted + rest)
            else:
                ui.info("write your message after /quote" if quoted else "no answer to quote yet")
        elif cmd == "/compact":
            _safely(agent, lambda: (agent.compact(), ui.info("conversation compacted")))
        elif cmd == "/paste":
            b64, why = pictures.from_clipboard()
            ui.info("attached clipboard screenshot" if b64 else why)
            if b64:
                _safely(agent, agent.run, rest or "Inspect this screenshot.", images=[b64])
        elif cmd == "/edit":
            ui.info("/edit needs the input box: /rollback undoes the last turn")
        elif cmd == "/thoughts":
            ui.info("the thinking is printed as it comes")
        elif cmd.startswith("/"):
            ui.info(commands.answer(agent, line, switch, chats, piped=not sys.stdin.isatty()))
        elif line:
            _safely(agent, agent.run, line)
        if once and line:
            return 0
        line = None
