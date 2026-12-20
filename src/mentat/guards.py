"""Harness guards for habits small models don't learn (#382). Code, not prompts.

Each guard has a mode, set with MENTAT_<NAME>=off|shadow|on:
  off     does nothing
  shadow  only records in the run's trace when it would have spoken (guard name + "_shadow"), the run is unchanged
  on      acts

  EMPTY_DONE      (default shadow) the reply says it changed something, but nothing was changed in this task:
                  no saved edit, no command that writes. Once per task it is asked to make the edit or say plainly
                  that nothing needed changing. Not for questions; any tool or command that may write
                  (whatever its exit code) counts as a change.
  TRIMMED_REREAD  (default shadow) a read of lines whose output was later removed to save space, file unchanged,
                  gets the saved note of what they held. Asking for the same lines again right away gets the text
                  (churn.RereadGuard, which already does this after the 2nd read; this makes it the 1st).
  AUTO_NOTES      (default off) code writes a one-line fact per tool result (memory.WorkingMemory's distiller);
                  removed output keeps its fact, and after a compaction the latest facts come back as one note.
                  Does nothing while MENTAT_WORKING_MEMORY is on (that switch already uses the same facts).

Defaults are shadow until the guards-on vs off runs (docs/trace-schema.md has the trip names) show they help.
"""

from __future__ import annotations

import os
import re
import shlex
from typing import Callable

from . import churn

NAMES = ("EMPTY_DONE", "TRIMMED_REREAD", "AUTO_NOTES")
DEFAULTS = {"EMPTY_DONE": "shadow", "TRIMMED_REREAD": "shadow", "AUTO_NOTES": "off"}
AUTO_NOTES_MAX = 20     # facts in the note after a compaction (the newest)


def mode(name: str) -> str:
    v = os.environ.get(f"MENTAT_{name}", "").strip().lower()
    if v in ("1", "on", "true", "yes"):
        return "on"
    if v in ("0", "off", "false", "no"):
        return "off"
    return "shadow" if v == "shadow" else DEFAULTS[name]


def trace_switches(read_ledger: bool = False) -> dict[str, bool]:
    """For the trace's switches field (bools): NAME = acts, NAME_SHADOW = only records. TRIMMED_REREAD lives in
    churn.RereadGuard, which READ_LEDGER replaces, so with READ_LEDGER on it is reported off."""
    out: dict[str, bool] = {}
    for n in NAMES:
        m = "off" if (n == "TRIMMED_REREAD" and read_ledger) else mode(n)
        out[n] = m == "on"
        if n != "AUTO_NOTES":
            out[f"{n}_SHADOW"] = m == "shadow"
    return out


# ---------------------------------------------------------------- EMPTY_DONE

# A request that only asks something (no change wanted). Anything else counts as asking for a change.
_QUESTION = re.compile(r"^\W*(what|why|how|where|when|which|who|whose|did|does|do|is|are|was|were|has|have|explain|"
                       r"describe|tell me|show me|summari[sz]e|list|review|check whether|can you explain)\b", re.I)
_VERBS = (r"(?:updated|fixed|added|changed|edited|modified|implemented|created|removed|renamed|refactored|wrote|"
          r"written|replaced|moved|deleted|applied|made the changes?|made the edits?)")
_CLAIM = re.compile(r"\b(?:I|we)(?:'ve| have)?\s+(?:now\s+|also\s+|just\s+|successfully\s+)?" + _VERBS + r"\b"
                    r"|\b(?:has|have) (?:now )?been (?:updated|fixed|added|changed|edited|modified|implemented|"
                    r"created|removed|renamed|replaced)\b|\bhere(?:'s| is) the (?:updated|fixed|new|modified) (?:code|file|"
                    r"version|function)\b", re.I)
# Tools that change no file. Any other tool that ran (ssh writes, specialists, MCP...) may have changed something.
_READ_TOOLS = {"read_file", "search", "find_symbol", "outline", "list_files", "read_saved", "ask_user", "note",
               "save_item", "checklist", "submit_plan", "remote_read", "remote_job_status", "run_command",
               "replace_in_file", "replace_lines", "write_file", "append_file"}   # commands and edits: judged below
# First words of commands that only read. Anything else may have changed a file, whether it exited 0 or not.
_READS = {"grep", "egrep", "fgrep", "rg", "ag", "find", "fd", "ls", "cat", "bat", "head", "tail", "wc", "pwd", "echo",
          "printf", "which", "file", "stat", "tree", "diff", "cmp", "sort", "uniq", "cut", "nl", "less", "more", "true",
          "type", "du", "df", "env", "printenv", "date", "jq", "pytest", "ruff", "mypy", "pyright", "flake8", "pylint",
          "eslint", "tsc", "shellcheck", "realpath", "dirname", "basename", "test", "["}
_PREFIXES = {"cd", "timeout", "nice", "time", "command", "xargs", "env"}   # look at the command after these
_GIT_READS = {"status", "diff", "log", "show", "grep", "blame", "branch", "rev-parse", "ls-files", "remote", "describe"}
_UV_VALUE_OPTS = {"--group", "--with", "--python", "-p", "--extra", "--package", "--directory", "--project",
                  "--env-file", "--only-group", "--index"}
_RUNNER_READS = {("npm", "test"), ("npm", "run"), ("cargo", "test"), ("cargo", "check"), ("go", "test"), ("go", "vet"),
                 ("make", "test"), ("make", "check"), ("node", "--check"), ("python", "-c"), ("python3", "-c")}
EMPTY_DONE_NOTE = ("(Automatic note from mentat, not the person.) Your reply says you changed something, but no "
                   "file changed in this task: no saved edit and no command that writes. If the change is still "
                   "needed, make it now with an edit tool. If nothing needed changing, say that plainly instead.")


def _segments(cmd: str) -> list[list[str]]:
    """Shell words per simple command, split on | && || ; outside quotes. Redirections to files are kept as '>'."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return [cmd.split()]
    out, cur, i = [], [], 0
    while i < len(toks):
        t = toks[i]
        if t in ("|", "||", "&&", ";", "&", "|&"):
            out.append(cur)
            cur = []
        elif t in (">", ">>", "&>", ">&", ">|"):
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            prev_fd = cur[-1] if cur and cur[-1].isdigit() else ""
            if prev_fd:
                cur.pop()
            if nxt in ("/dev/null", "&1", "1", "2", "&2") or (t == ">&" and nxt.isdigit()):
                i += 1   # 2>/dev/null, 2>&1: no file written
            else:
                cur.append(">")
                i += 1
        else:
            cur.append(t)
        i += 1
    out.append(cur)
    return [c for c in out if c]


def _writes(cmd: str) -> bool:
    for words in _segments(cmd):
        if ">" in words or (words and words[0] == "tee"):
            return True
        while words and ("=" in words[0] and not words[0].startswith("-") or words[0] in _PREFIXES):
            if words[0] == "cd":
                words = words[2:]
            elif words[0] == "timeout":
                words = words[2:] if len(words) > 1 and not words[1].startswith("-") else words[1:]
            else:
                words = words[1:]   # VAR=x cmd, nice cmd, env cmd
        if words[:2] == ["uv", "run"]:
            rest, words = words[2:], []
            while rest and rest[0].startswith("-"):   # uv's options, and the value of those that take one
                rest = rest[2:] if rest[0] in _UV_VALUE_OPTS else rest[1:]
            words = rest
        if words[:2] in (["python", "-m"], ["python3", "-m"]):
            words = words[2:]
        if not words:
            continue
        w0 = words[0]
        if w0 == "sed" and not any(w.startswith(("-i", "--in-place")) for w in words[1:]):
            continue
        if w0 in ("awk", "gawk") and "inplace" not in " ".join(words):
            continue
        if w0 == "git":
            sub = [w for w in words[1:] if not w.startswith("-")]
            if sub and sub[0] in _GIT_READS:
                continue
            return True
        if (w0, words[1] if len(words) > 1 else "") in _RUNNER_READS:
            continue
        if w0 not in _READS:
            return True
    return False


class EmptyDone:
    """Once per task: a "done" that claims a change when nothing changed. Primary signal: no edit was saved this
    task (the workspace undo list didn't grow); then no other tool or command that may write ran (any status)."""

    def __init__(self, task: str, undo_len: int, plan: bool = False) -> None:
        self.mode = mode("EMPTY_DONE")
        self.start = undo_len
        self.spoke = self.mode == "off" or plan or bool(_QUESTION.search(str(task or "")))

    def check(self, reply: str, actions: list[dict], undo_len: int, tools_ran, trip: Callable[[str], None]) -> str:
        """The note to send back, or "" (also "" in shadow mode, which only records the trip).
        tools_ran: names of the tools that really ran this task (the trace's tools counter)."""
        if self.spoke or undo_len != self.start or not _CLAIM.search(str(reply or "")):
            return ""
        if any(t not in _READ_TOOLS for t in tools_ran):
            return ""
        for a in actions:
            if (a.get("kind") == "edit" and a.get("status") == "ok") or a.get("kind") == "mcp" \
                    or (a.get("kind") == "command" and _writes(str(a.get("what") or ""))):
                return ""
        self.spoke = True
        trip("empty_done" if self.mode == "on" else "empty_done_shadow")
        return EMPTY_DONE_NOTE if self.mode == "on" else ""


# ---------------------------------------------------------------- AUTO_NOTES

COMPACT_HEAD = ("\n\n(Context was compacted. Summary of your work on this task so far; "
                "it may be stale, verify git/files for the current state:)\n")
AUTO_NOTES_HEAD = ("\n\n(Notes mentat wrote from your tool results before the compaction. "
                   "Use them to avoid searching or reading again; check a file before editing it.)\n")


def compacted_task(content: str, summary: str) -> str:
    """Attach the latest compaction summary to the protected task message, replacing any prior compaction/notes."""
    orig = content.split(COMPACT_HEAD, 1)[0].split(AUTO_NOTES_HEAD, 1)[0]
    return f"{orig}{COMPACT_HEAD}{summary or '(no summary)'}\n\nContinue the task."


def auto_note(wm) -> str:
    """The newest facts the code wrote, as one paragraph for after a compaction ("" when there are none)."""
    facts = list(getattr(wm, "facts", {}).values())[-AUTO_NOTES_MAX:]
    if not facts:
        return ""
    return AUTO_NOTES_HEAD.lstrip("\n") + "\n".join(f"- {f}" for f in facts)


def after_compaction(agent) -> None:
    """An in-run compaction dropped every message: forget per-message bookkeeping, and with AUTO_NOTES on add the
    notes to the task message (it is the last message right after a mid-run compaction)."""
    rr = getattr(agent, "rereads", None)
    if rr is not None:
        rr.forget_messages()
    rd = getattr(agent, "reads", None)
    if rd is not None:
        rd.forget_messages()
    wm = getattr(agent, "wm", None)
    if wm is None:
        return
    wm.by_msg.clear()
    note = "" if getattr(agent, "working_memory", False) else auto_note(wm)
    last = agent.messages[-1] if agent.messages else {}
    if note and last.get("role") == "user":
        base = (last.get("content") or "").split(AUTO_NOTES_HEAD, 1)[0]
        last["content"] = f"{base}\n\n{note}"
        trip = agent.trace.guard if getattr(agent, "trace", None) is not None else (lambda _n: None)
        trip("auto_notes")


def reread_guard(trip: Callable[[str], None]) -> churn.RereadGuard:
    return churn.RereadGuard(trimmed=mode("TRIMMED_REREAD"), trip=trip)
