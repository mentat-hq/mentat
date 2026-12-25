"""/copy, /quote and /edit: the panel's message bar, for the terminal chat (#674)."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys

from . import guards, rewind

CONDENSED = "Understood. Ready to continue."  # what a condensed chat starts with (Agent.compact)
MAX_QUOTE = 600  # as in the panel (Composer.tsx)


def _answer(agent) -> str:
    """mentat's last answer, "" when there is none."""
    text = next((str(m["content"]) for m in reversed(agent.messages) if m.get("role") == "assistant" and m.get("content") and not m.get("undone")), "")
    return "" if text == CONDENSED else text


def to_clipboard(text: str, put=None) -> str:
    """Put text on the clipboard. Returns what to tell the person. `put` writes a code to the terminal."""
    data, tools = text.encode(errors="replace"), []
    if not (os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")):  # else these fill the other computer's
        tools = [["pbcopy"], ["clip.exe"]]
        if os.environ.get("WAYLAND_DISPLAY"):
            tools.append(["wl-copy"])
        if os.environ.get("DISPLAY"):
            tools.append(["xclip", "-selection", "clipboard"])
    for tool in tools:
        if not shutil.which(tool[0]):
            continue
        given = text.encode("utf-16", errors="replace") if tool[0] == "clip.exe" else data
        try:
            # xclip and wl-copy stay behind to serve the text, so nothing may wait for their output to close.
            if subprocess.run(tool, input=given, timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                return "copied the last answer"
        except (OSError, subprocess.SubprocessError):
            continue
    if not put and not sys.stdout.isatty():
        return "no clipboard here"
    code = f"\033]52;c;{base64.b64encode(data).decode()}\a"
    put(code) if put else print(code, end="", flush=True)
    return "sent the last answer to your terminal's clipboard. Nothing to paste? Install wl-clipboard or xclip"


def copy(agent, put=None) -> str:
    text = _answer(agent)
    return to_clipboard(text, put) if text else "no answer to copy yet"


def quote(agent) -> str:
    """The last answer as "> " lines. "" when there is none."""
    text = _answer(agent).strip()
    if len(text) > MAX_QUOTE:
        text = text[:MAX_QUOTE].rstrip() + "…"
    return "\n".join(f"> {ln}".rstrip() for ln in text.splitlines()) + "\n\n" if text else ""


def edit(agent, conductor=None) -> tuple[str, str]:
    """(the last message, a note): takes the last turn back, its file edits too, so the message can be sent again."""
    rewind.drop_failed(agent)
    at = agent.checkpoints[-1][0] if agent.checkpoints else 0
    asked = agent.messages[at] if 0 < at < len(agent.messages) else {}
    if asked.get("role") != "user":  # condensed, or from before this chat was opened again
        return "", "no message to edit: press Up to use an earlier one again"
    told = rewind.rollback(agent, conductor)
    return "" if told.startswith("nothing changed") else str(asked["content"]).split(guards.COMPACT_HEAD)[0].strip(), told
