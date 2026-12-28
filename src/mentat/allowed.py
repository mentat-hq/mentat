"""Commands that the person allowed from a card: the list of them, and taking one back.

The page asks for the list with `list_rules`, the terminal chat with /allowed. "Always" on an SSH command isn't in it: that is
kept with its host (ssh.py) and shown with the hosts.
"""

from __future__ import annotations

import re

WHERE = {"chat": "this chat", "project": "this project", "global": "all projects (older)"}


def rows(ui, access) -> list[dict]:
    """{"scope", "kind", "rule"} of each, with "host" when it was allowed on another machine."""
    return ([{"scope": "chat", **r} for r in getattr(ui, "chat_rules", None) or []]
            + [{"scope": "chat", **r} for r in getattr(ui, "ssh_rules", None) or []]
            + [{"scope": "project", **r} for r in access.command_rules()]
            + [{"scope": "global", "kind": "prefix", "rule": r} for r in access.allowed_commands])


def remove(ui, access, row: dict) -> None:
    """Take back one row of the list. The chat's own lists change in place: workers and the SSH part share them."""
    scope, kind, rule, host = row.get("scope"), str(row.get("kind")), str(row.get("rule") or ""), row.get("host")
    if scope == "chat":
        kept = getattr(ui, "ssh_rules" if host else "chat_rules", None) or []
        kept[:] = [r for r in kept if (r["kind"], r["rule"], r.get("host")) != (kind, rule, host or None)]
    elif scope == "project":
        access.remove_command_rule(kind, rule)
    elif scope == "global":
        access.remove_global_command(rule)
        if rule in ui.allow:
            ui.allow.remove(rule)


def _shown(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _line(row: dict) -> str:
    rule = _shown(row["rule"])
    rule = rule if len(rule) <= 200 else rule[:200] + " [cut]"
    return " · ".join([rule + (" ..." if row["kind"] == "prefix" else ""), *([f"on {_shown(row['host'])}"] if row.get("host") else []),
                       WHERE[row["scope"]]])


def typed(ui, access, text: str) -> str:
    """/allowed: the list with numbers. `remove 2` takes back what had that number when the list was last shown."""
    now = rows(ui, access)
    if not text:
        ui.allowed_shown = now
        return "\n".join([*(f"{n}. {_line(r)}" for n, r in enumerate(now, 1)), "Take one back: /allowed remove 1"]) if now \
            else "no command was allowed from a card yet"
    asked, shown = re.fullmatch(r"remove\s+(\d{1,9})", text.lower()), getattr(ui, "allowed_shown", [])
    if not asked:
        return "/allowed lists them, /allowed remove 1 takes the first one back"
    if not 0 < int(asked[1]) <= len(shown):
        return "no such line, /allowed shows them" if shown else "/allowed first: it gives each command its number"
    row = shown[int(asked[1]) - 1]
    if row not in now:
        return f"already taken back: {_line(row)}"
    remove(ui, access, row)
    return f"taken back, it asks again: {_line(row)}"
