"""When a chat last changed: it keeps its place in the list of chats when it is only opened and left (issue 762)."""
from __future__ import annotations

import os
import time
from pathlib import Path


def last_active_ms(session_file: Path | None) -> int:
    """When the open chat last changed, now if it has no file."""
    try:
        return session_file.stat().st_mtime_ns // 1_000_000
    except (AttributeError, OSError):
        return int(time.time() * 1000)


def filing_ms(session_file: Path | None, history_days: int) -> int:
    """The date to file the open chat under. An old chat just looked at gets today's: with its own date it would be
    deleted right away."""
    ms = last_active_ms(session_file)
    if history_days and ms < (time.time() - history_days * 86400) * 1000:
        return int(time.time() * 1000)
    return ms


def keep(session_file: Path | None, ms: int) -> None:
    """Opening a filed chat is not a change to it: its file keeps the chat's date."""
    if session_file and ms:
        os.utime(session_file, ns=(ms * 1_000_000, ms * 1_000_000))


def current(agent) -> dict | None:
    """The open chat as a row for the list of chats, with its record, or None when it is empty or a ghost chat."""
    users = [m["content"] for m in agent.messages[1:] if m.get("role") == "user" and m.get("content")]
    if agent.incognito or not users:
        return None
    return {**agent.chat_record.view(), "ts": last_active_ms(agent.session_file) // 1000, "title": " ".join(str(users[0]).split())[:80] or "Untitled chat"}
