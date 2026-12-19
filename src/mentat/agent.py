"""A coding agent that runs entirely on this machine.

It talks to one server only, Ollama on 127.0.0.1, and to nothing on the internet. The model asks for
tools (list, read, search, edit, write, run a command); the agent runs them inside the project folder,
asking you before any edit or command, and sends the results back until the task is done.
"""

from __future__ import annotations

import ast
import base64
import difflib
import fnmatch
import getpass
import hashlib
import http.client
import json
import os
import queue
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import outline as outline_mod
from . import plan as plan_mod
from . import checks as checks_mod
from . import churn
from . import prtext as pr_mod
from . import hardware
from . import reviewer as reviewer_mod
from . import switches
from . import version as version_mod
from . import worktree as worktree_mod
from . import memory as memory_mod
from . import context as context_mod
from . import rewind as rewind_mod
from . import codemap as codemap_mod
from . import gpuqueue
from . import edittx
from . import themecheck
from . import access as access_mod, ctxguard, mcp, ollama, ssh as ssh_mod

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache",
             "dist", "build", ".next", ".cache", ".tox", ".idea", ".vscode"}
MAX_TOOL_OUTPUT = 8000  # characters of a tool result sent to the model
MAX_COMMAND_SECONDS = 1800  # hard ceiling on any run_command timeout, whatever the model asks for
HEARTBEAT_SECONDS = 5  # how often a long tool run or a wait on the person tells the panel it's alive
REPLY_TYPES = ("approval", "answer", "diagnostics")
OLLAMA_WAIT_SECONDS = 180  # how long a run waits for Ollama to come back after it drops, before giving up
MAX_OLLAMA_OUTAGES = 3     # outages one run will ride out


MAX_BAD_CALLS = 3  # tool calls Ollama couldn't parse that one run re-asks for
_BAD_CALL_RX = re.compile(r"invalid arguments in call to tool|repair failed to produce valid JSON|"
                          r"error parsing tool call|expected '\{' in tool call", re.I)
BAD_CALL_NOTE = ("Your last tool call could not be read: its arguments were not valid JSON ({err}). Nothing ran. "
                 "Make the call again with valid JSON arguments; for a big change, use smaller edits.")


_REPEAT_RX = re.compile(r"token repeat limit", re.I)
REPEAT_NOTE = ("Your last reply got stuck repeating the same text, so Ollama stopped it ({err}). Nothing ran. "
               "Go on with your next tool call, and keep replies short.")


def _bad_tool_call(e: BaseException) -> bool:
    """Ollama couldn't parse the model's tool-call arguments. A fresh sample usually fixes it, so the turn is
    asked again instead of ending the run (Dec 18, mentat on #10: one malformed replace_in_file ended the worker
    with 'error: invalid arguments in call to tool ...')."""
    return bool(_BAD_CALL_RX.search(str(e)))


def _ollama_transient(e: BaseException) -> bool:
    """Ollama went away (crash, restart, model evicted mid-stream), as opposed to a request it rejected."""
    if isinstance(e, OSError):  # refused, reset, timed out, RemoteDisconnected
        return True
    text = str(e)
    return bool(re.search(r"HTTP 5\d\d|connection|EOF|reset|unexpected end", text, re.I))  # panel replies to a question a run is waiting on


def _is_activity(event: dict) -> bool:
    """Does this panel event show the run moving? Streamed tokens, tools, output, a live command or a wait
    on the person count. A model request that has gone silent with an idle GPU does not."""
    kind = event.get("type")
    if kind == "progress":
        if event.get("phase") in ("thinking", "writing", "compacting"):
            return True
        if event.get("phase") == "drafting":
            gpu = event.get("gpu")
            return gpu is None or gpu >= 10  # no GPU reading yet, or still generating
        return False  # reading / loading: counted by the watchdog's own limit
    if kind == "info" and str(event.get("text") or "").startswith(("(conductor", "(retrying this step")):
        return False  # the watchdog's own actions aren't progress
    return kind not in ("usage", "stats", "sessions")


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill a command and everything it started (it runs in its own session/process group)."""
    try:
        if os.name != "nt":
            os.killpg(proc.pid, 9)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


MAX_TURNS = 200

DEFAULT_RULES = """\
# mentat rules
# The agent follows these in every chat. Edit freely: one short rule per line.
# Delete this file (or use "Reset to defaults") to get the built-in list back.

Git
1. Never work directly on main (or the default branch). Each task gets its own new branch.
2. Starting a new task: git fetch, then create the branch from the latest origin/main. Don't build on a stale or unrelated branch.
3. Never create git worktrees unless the person says "worktree". For side-by-side work, use a branch or a copy of the file, or ask.
4. Run git status before editing. Never overwrite, discard or stash changes you didn't make; ask first.
5. Never commit or push unless asked. Never commit, merge or push on main (mentat refuses it). git add only the files this task changed. Before pushing or opening a pull request, fetch and check the branch is up to date with main; if it isn't, tell the person.
6. Small commits, one change each, with a clear message. Never skip hooks (--no-verify).
7. No destructive git without asking: force push, reset --hard, clean -f, checkout --/restore, branch -D, rebase, amending pushed commits, stash drop.

Warnings and errors
8. Warnings are never ignored. Read every warning in the output, then fix it or report it in your summary with the reason it stays.
9. Never hide errors to make things pass: no empty except/pass, no noqa, type: ignore or eslint-disable unless asked.

Tests and checking
10. Never delete, skip or weaken a failing test to make it pass. Fix the code or report the failure.
11. After a change, run the tests, linter or build that cover it. Report exactly what you ran and the result, and say what you didn't run.

Scope
12. Read the file before changing it. Don't guess APIs, names or contents.
13. Change only what the task needs. No unrelated refactors, renames or reformatting.
14. Don't add dependencies or new tools unless asked. Use what the project already has, in its style.
15. Never write secrets into code, commits or logs.
16. If the same fix fails twice, stop and explain instead of trying again.
17. If the task can be read two ways and the result would differ, ask. Otherwise pick the likely reading and say which one you chose.
"""


_WARNING_RX = re.compile(r"\bwarn(?:ing)?s?\b|\w+Warning\b", re.I)


def warning_note(output: str) -> str:
    """A reminder appended to command output that contains warnings, so small models don't skip them."""
    if not _WARNING_RX.search(output):
        return ""
    return ("\nNOTE: this output contains warnings. Warnings are never ignored: fix them, or name each one "
            "in your summary and say why it stays.")


def add_commit_trailer(command: str, who: str) -> str:
    """Add a Co-Authored-By trailer to the first `git commit` in a command (shown to the person before it runs)."""
    if "Co-Authored-By: mentat" in command:
        return command
    return re.sub(r"\bgit\s+commit\b", lambda m: m.group(0) + " --trailer " + shlex.quote(f"Co-Authored-By: {who}"),
                  command, count=1)


def user_rules_path() -> Path:
    """The person's editable rules file. It replaces DEFAULT_RULES when present and not empty."""
    return Path.home() / ".config" / "mentat" / "rules.md"


def ensure_user_rules(reset: bool = False) -> Path:
    """Create the rules file from the defaults (or overwrite it when reset) and return its path."""
    path = user_rules_path()
    if reset or not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_RULES)
    return path


def engineering_rules() -> str:
    """The rules for the system prompt: the person's file if it has content, else the built-in list.
    Comment lines (# ...) are left out so the model sees only the rules."""
    text = ""
    try:
        text = user_rules_path().read_text(errors="replace")
    except OSError:
        pass
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    if not "\n".join(lines).strip():
        lines = [ln for ln in DEFAULT_RULES.splitlines() if not ln.lstrip().startswith("#")]
    return "\n".join(lines).strip()[:4000]


# A worker started by the orchestrator gets this above its system prompt, so it knows who it is and who is talking.
WORKER_ROLE = ("You are fedaykin, a worker. mentat, the conductor, started you for one request: the first message is "
               "mentat's brief with the person's request. Later messages say who wrote them: \"(From the person ...)\" "
               "is the person's own words and wins over the brief; \"(From mentat, your conductor ...)\" is mentat. "
               "Your final summary goes to mentat, which reports to the person.")
STEER_FROM = {"person": "(From the person, typed while you work:) ", "conductor": "(From mentat, your conductor:) "}

SYSTEM = """You are a coding agent working in the project folder {root}.
Use the tools to look at the code, change it and run commands (tests, linters, builds).
Work in small steps: read the relevant files before changing them, change only what the task needs,
then run the tests or the program to check your work. Prefer replace_in_file for edits; use
write_file only for new files or complete rewrites. Paths are relative to the project folder.
When the task is done, reply with no tool call, written to the person like a reply in a conversation:
the first sentence is the answer or the outcome ("Fixed: ...", "No, ...", "It is in ..."), then at most
five short bullets if there are several things to list. No headings, no empty fields. Only claim actions that appear in
your tool results in this chat: if a command failed, was declined or timed out, say so plainly. Do not paste full file contents
or long scripts into chat — write or edit them with tools and name the file paths in your summary.
If you need a decision from the person, use ask_user.
Keep every tool call small: this computer writes about 50 tokens a second, so a 300-line write_file
takes minutes with nothing visible. Change existing files with replace_in_file. For a new file over
about 150 lines, write_file the first part, then append_file the rest in parts. Never copy read_file's
line numbers into file content.
Big files (over 500 lines): never page through them. Call outline(path) to see their functions with line
numbers, read_file only the range you need, then edit with replace_lines (guarded by first_line) or
replace_in_file. Only change functions that exist in the code map or outline; never guess a name.
Before editing a big file or changing several files, call submit_plan(files, symbols, steps): the names
you list are checked against the code, and big-file edits are refused until a plan is accepted.
For a task with 3 or more steps, first call checklist(steps) so the person sees your plan, and call
checklist(done=N) as steps finish. Don't call it for a quick question or a one-step change.
Act, don't narrate: when you decide to do something, make the tool call in that same reply. A reply
without a tool call ends your turn, so never end with "I'll now...", "Let's start..." or "Next I will...".
Environment: you run directly on the person's own computer ({host}, {os_name}), not in a sandbox.
This machine is {identity}. When a task targets this machine, run commands here directly; never ssh to it.
{version_note}
Never present something as verified unless a tool result in this chat shows it. Otherwise say it is not
verified and offer to check. For questions about versions, branches, PRs, or what shipped, check `git log`,
`git show --stat`, or the actual files first — never rely on a compacted summary alone.
Before proposing or applying a fix for a live service error, capture the failing HTTP status/body or
service/container logs first. In multi-node repos, editing a file on this host does not update a service
running on another node until deployed or restarted there.
run_command runs a real shell there with their network access, SSH keys and tools, after their approval.
For a host in ~/.ssh/config use remote_exec / remote_read / remote_write (its rules apply). For other hosts, try the current user first (`ssh -o BatchMode=yes <host> ...`); only ask for a username if key auth fails.
Commands can't answer interactive prompts (passwords, confirmations), so use non-interactive flags.
You may read files outside the project (absolute paths or ~/...) when the task needs it; the person
approves that. Secret values from .env files and direnv appear as •••• — never try to reveal them.
RULES (always follow these; the person's instructions in this chat come first):
{rules}{attribution}{mode}
{context}"""

PLAN_MODE = """
PLAN MODE: you can only read and search. Investigate, then reply with a numbered plan of the changes
you would make (files, what changes, how to test). Don't try to edit anything."""

WORM_MODE = """
SHAI-HULUD MODE: the user unlocked these folders: {folders}. Commands, edits and reads whose paths all
stay inside them run without asking (in a sandbox: if one writes outside them anyway, the user is asked
before it runs again). Anything that touches another path asks first. Commits on main are still refused. Stay inside these folders unless the user asks otherwise."""

SYSOPS_MODE = """
SYSOPS MODE: you are assisting with Linux server administration and diagnostics. Prefer read-only
inspection commands first (systemctl status, journalctl, df, free, ss, nginx -t). Explain risks before
proposing any service restart, firewall change, or config edit."""

PROFILES: dict[str, str] = {
    "coder": "",
    "sysops": SYSOPS_MODE,
    "ux": """
UX/UI REVIEWER PROFILE: focus on developer-centric usability, visual hierarchy, contrast, spacing,
narrow-viewport responsiveness, keyboard ergonomics, and reducing visual noise. When inspecting a UI
or screenshot, list concrete, prioritized fixes with exact CSS/HTML/component changes.""",
    "stats": """
STATISTICAL & MANUFACTURING ENGINEERING PROFILE: apply rigorous statistical reasoning for
manufacturing and process engineering (SPC/control charts, Cp/Cpk/Pp/Ppk capability, ANOVA, DOE,
Gage R&R, hypothesis testing, root-cause analysis). State assumptions (normality, independence, sample
size), distinguish statistical vs. practical significance, and provide reproducible Python/SQL checks.""",
}


def _tool(name: str, description: str, **params: str) -> dict:
    required = [k for k in params if not k.endswith("_")]
    props = {k.rstrip("_"): {"type": "integer" if v.startswith("int:") else "string",
                             "description": v.removeprefix("int:")} for k, v in params.items()}
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": props,
                                                            "required": [k.rstrip("_") for k in required]}}}


READ_TOOLS = [
    _tool("list_files", "List files and folders (recursively, skipping .git, node_modules, venvs).",
          path_="folder to list, default the project folder"),
    _tool("read_file", "Read a text file. Lines are numbered. Use start/end for big files.",
          path="file path", start_="int:first line (1-based)", end_="int:last line"),
    _tool("outline", "Show the structure of a file: classes, functions and methods with their start-end lines, "
          "and big template regions (an HTML page inside a JS string). Call it first for any file over 500 "
          "lines, then read_file only the range you need.",
          path="file path", start_="int:only list symbols from this line", end_="int:only list symbols up to this line"),
    _tool("search", "Search file contents with a regular expression. Returns file:line: text.",
          pattern="regular expression", path_="folder or file to search, default the project folder",
          glob_="only files matching this, e.g. *.py"),
]
WRITE_TOOLS = [
    _tool("replace_in_file", "Replace an exact piece of text in a file. old must appear exactly once; "
          "include enough surrounding lines to make it unique.",
          path="file path", old="exact text to replace", new="replacement text"),
    _tool("replace_lines", "Replace lines start..end (inclusive) of a file with new text. first_line must be the "
          "current text of line start (copy it from read_file without the line number); if the file changed "
          "and it doesn't match, nothing is written. Best for big files and text inside template strings, "
          "where exact-match replace_in_file is hard. Line numbers after the edit shift; the result says how.",
          path="file path", start="int:first line to replace (1-based)", end="int:last line to replace",
          first_line="current text of line start", new="replacement text (may be more or fewer lines; empty deletes)"),
    _tool("write_file", "Create a file, or replace all of its content.", path="file path", content="full file content"),
    _tool("append_file", "Add text to the end of a file (creates it if missing). Use it to write a long file "
          "in parts: write_file the first part, then append_file the rest.", path="file path", content="text to add"),
    _tool("run_command", "Run a shell command in the project folder and return its output (stdout and "
          "stderr). Use for tests, linters, builds, git status. Not for long-running servers.",
          command="the command", timeout_="int:seconds before it is stopped, default 120"),
]
PLAN_TOOL = _tool(
    "submit_plan",
    "Before editing a file over 500 lines (or any multi-file change), submit a short plan. The existing "
    "functions/methods you list are checked against the code, so wrong names are caught before any edit. "
    "Edits to big files are refused until a plan is accepted.",
    files="files you will change or create, comma-separated",
    symbols_="existing functions/methods you will change, e.g. extension.js:_onWebviewMessage (not new ones)",
    steps="short numbered steps, one change each, one per line",
)
CHECKLIST_TOOL = _tool(
    "checklist",
    "Show the person your step list for this task (3-6 short steps, verb first, one per line), and later "
    "how many are done. Call it once at the start of a task with 3 or more steps, then with done=N as you "
    "finish steps. It changes nothing in the project.",
    steps_="short steps, one per line (leave out to only update done)",
    done_="int:how many steps are finished so far",
)
CODEMAP_TOOL = _tool(
    "find_symbol",
    "Where is a function, class or method defined, and where is it used? One call returns its file:line range "
    "and up to a dozen call sites. Use it for any code name before search, grep or paging through files.",
    symbol="one code name, e.g. remember_options or Agent.trim",
)
CODEMAP_HINT = ("\nCode names: call find_symbol(name) to learn where a function/class is defined and used, "
                "then read_file just that range. Don't grep or page through files to find code.")
NOTE_TOOL = _tool(
    "note",
    "Save a one-line note for this folder that you will see in every later chat (Context pane), e.g. a "
    "command that works or a rule the person gave. Only lasting facts, not progress.",
    text="the note, one short sentence",
)
SAVE_TOOL = _tool(
    "save_item",
    "Save a report, plan or diff to the folder's Context pane so the person can reopen it later. Later chats "
    "see it by name only.",
    file="short file name, e.g. bench-dec17.md", content="the full text", kind_="report, plan or diff",
)
READ_SAVED_TOOL = _tool("read_saved", "Open a saved item listed under 'Saved items' in your context.",
                        file="its name")
GPU_TOOL = _tool(
    "gpu_status",
    "Show the GPU queue: the job holding the GPU lock, jobs waiting for it, the model Ollama has loaded, "
    "VRAM use. Check it before starting a benchmark or any long GPU job.",
)
ASK_TOOL = _tool("ask_user", "Ask the person a question and wait for the answer.", question="the question")
SPECIALIST_TOOL = _tool(
    "ask_specialist",
    "Consult a specialist profile ('ux', 'stats', or 'sysops') for a focused review or analysis.",
    profile="specialist profile: ux, stats, or sysops",
    prompt="what to review or analyze, including relevant code or data",
)
PREVIEW_TOOL = _tool(
    "open_preview",
    "Open a local URL (127.0.0.1 / localhost only) in VS Code's Simple Browser so the person can view the app live.",
    url="local URL, e.g. http://127.0.0.1:3000",
)
SSH_READ_TOOLS = [
    _tool("remote_read", "Read a file on a remote SSH host from ~/.ssh/config.",
          host="SSH host alias from ~/.ssh/config", path="remote file path",
          start_="int:first line (1-based)", end_="int:last line"),
    _tool("remote_exec", "Run a shell command on a remote SSH host from ~/.ssh/config (persistent connection). "
          "Commands that only look (status, logs, ls, df) run at once; others follow the host's rules and may "
          "ask the person or be refused on a read-only host.",
          host="SSH host alias from ~/.ssh/config", command="shell command to run remotely",
          timeout_="int:timeout seconds, default 60"),
]
SSH_READ_TOOLS.append(
    _tool("remote_job_status", "State (running / done + exit code / gone) and the last output lines of a job "
          "started with remote_job_start.", host="SSH host alias", job="job id from remote_job_start",
          lines_="int:how many output lines, default 40"))
SSH_WRITE_TOOLS = [
    _tool("remote_write", "Write a file on a remote SSH host (asks for approval).",
          host="SSH host alias from ~/.ssh/config", path="remote file path", content="full file content"),
    _tool("remote_job_start", "Start a long command (builds, upgrades, backups: more than a minute) on a remote "
          "host in tmux, so it keeps running if the connection drops. Returns a job id; check it with "
          "remote_job_status. sudo inside a job must not need a password.",
          host="SSH host alias from ~/.ssh/config", command="shell command to run remotely"),
]


def _os_name() -> str:
    if sys.platform.startswith("linux"):
        try:
            if "microsoft" in Path("/proc/version").read_text().lower():
                return "Linux on WSL"
        except OSError:
            pass
        return "Linux"
    return {"darwin": "macOS", "win32": "Windows"}.get(sys.platform, sys.platform)


# A reply that announces an action but makes no tool call ("I'll begin by writing the script.")
# would otherwise end the turn. Matched against the end of the reply only.
_ANNOUNCE_RX = re.compile(
    r"\b(i'll|i will|i'm going to|i am going to|let me|let's|let us|now i'll|next,? i'll|next,? i will)\s+"
    r"(now\s+|first\s+|go ahead and\s+|start\s+|begin\s+|proceed\s+)?"
    r"(by\s+)?(\w+ing\b|write|create|read|run|check|update|edit|fix|add|implement|look|open|start|begin|proceed|apply|make|rewrite|search|inspect|test)",
    re.IGNORECASE)
MAX_NUDGES = 2
CONTINUE_CUT = "(Automatic note from mentat, not the person.) Your reply was cut off. Continue exactly where you stopped."
NUDGE = ("(Automatic note from mentat, not the person.) You said what you'd do next but made no tool call, so nothing happened. Do it now with the "
         "right tool call. If you need information from the person first, call ask_user. If the task "
         "is actually finished, reply with a short summary.")


UNFINISHED_NUDGE = ("(Automatic note from mentat, not the person.) Your edit to {paths} failed and you haven't "
                    "made it succeed since, so the task is not done. Read the file again and retry the edit with "
                    "replace_in_file, copying the old text exactly, or with replace_lines. If you can't make it work, say plainly at the "
                    "start of your reply that the task is NOT finished and what is left.")


PLAN_NUDGE = ("(Automatic note from mentat, not the person.) Your plan lists {files}, but you haven't changed "
              "it. The plan:\n{plan}\nFinish the missing steps now. If a step isn't needed or you can't do it, "
              "say so plainly at the start of your reply.")


# gemma4 sometimes leaks its thinking-channel marker ("<channel|>") into the reply text.
_CHANNEL_RX = re.compile(r"<\|?channel\|?>")


class ReadBudget:
    """Stops the page-through-the-whole-file loop: a 12B model reads a 3,000-line file 300 lines at a time,
    the pages fill the context, compaction forgets them, and it starts again from line 1, forever.
    Small explicit ranges are always allowed; open-ended paging stops after PAGE_LIMIT lines per file."""

    PAGE_LIMIT = 900
    SMALL = 150

    def __init__(self) -> None:
        self.seen: dict[str, int] = {}

    def check(self, args: dict) -> str:
        path = str(args.get("path") or "")
        try:
            start = int(args.get("start") or 1)
            end = int(args["end"]) if args.get("end") is not None else None
        except (TypeError, ValueError):
            return ""
        if end is not None and end - start <= self.SMALL:
            return ""
        if self.seen.get(path, 0) < self.PAGE_LIMIT:
            return ""
        return (f"NOT READ: you've already paged through {self.seen[path]} lines of {path} in this task. The whole "
                "file won't fit in your memory, so reading on just makes you forget the start. Use "
                f"outline(path='{path}') to see its functions with line numbers, or search(pattern, path='{path}') to find the exact function or text you need, then read_file with "
                f"start and end at most {self.SMALL} lines apart, and make the edit.")

    def record(self, args: dict, result: str) -> None:
        path = str(args.get("path") or "")
        n = sum(1 for ln in (result or "").splitlines() if re.match(r"^\s*\d+ ", ln))
        self.seen[path] = self.seen.get(path, 0) + n

    def edited(self, path) -> None:
        self.seen.pop(str(path or ""), None)


STEER_CONTINUE = ("(Automatic note from mentat, not the person.) That answers the person's message; they have "
                  "seen it. The task is not finished: continue it now with your next tool call, and only stop "
                  "when the original request is done.")


STEER_ENDS = re.compile(r"\b(?:stop|never ?mind|cancel|abort|that'?s (?:all|enough)|forget it|don'?t (?:do|bother)|"
                        r"no need|leave it|skip it|halt)\b", re.I)


def _interim_answer(reply: dict) -> bool:
    """A short text reply right after a steer: a status answer, not the end of the task (#121)."""
    text = str(reply.get("content") or "").strip()
    return bool(text) and len(text) <= 400 and text.count("\n") <= 3


def unfinished_edits(actions: list[dict], root: Path | None = None) -> list[str]:
    """Files whose last edit attempt failed (a later successful edit to the same file clears it).

    With root: a failed edit to a file that doesn't exist (a mistyped path like src/mentant/cli.py) changed
    nothing, so it isn't half-done work. Counting it stopped a 7-step plan after step 3 (Dec 18, issue #10)."""
    last: dict[str, str] = {}
    for a in actions or []:
        if a.get("kind") == "edit":
            last[str(a.get("what") or "")] = str(a.get("status"))
    # A call with no path at all (a bad tool call) failed no file: it isn't an unfinished edit.
    out = [p for p, st in last.items() if st == "failed" and p.strip() and p != "None"]
    if root is not None:
        out = [p for p in out if (Path(root) / p).exists()]
    return out


def _edit_root(agent) -> Path | None:
    """Where an agent's or orchestrator's edits land (the worker worktree in orchestrator mode)."""
    work = getattr(agent, "_work_root", None)
    if callable(work):
        return work()
    return getattr(getattr(agent, "ws", None), "root", None)


def announces_action(text: str) -> bool:
    """True when a reply ends by promising an action instead of asking or summarizing."""
    tail = (text or "").strip()[-300:]
    if not tail or tail.rstrip("*_ \n").endswith("?"):
        return False
    last = re.split(r"(?<=[.!])\s+|\n+", tail.strip())
    last = [s for s in last if s.strip()][-2:]
    return any(_ANNOUNCE_RX.search(s) for s in last)


_LINE_NO_RX = re.compile(r"^ *\d+(?: |$)")
_SHOWING_RX = re.compile(r"^\.\.\.\(showing lines \d+-\d+ of \d+")


def strip_line_numbers(text: str) -> tuple[str, bool]:
    """Undo read_file's "{n:5} " prefixes when a model pastes them back into file content.
    Only when nearly every line has one and the numbers count up by one."""
    lines = text.split("\n")
    body = [ln for ln in lines if ln and not _SHOWING_RX.match(ln)]
    if len(body) < 3:
        return text, False
    nums = []
    for ln in body:
        m = _LINE_NO_RX.match(ln)
        if m:
            nums.append(int(ln.split(None, 1)[0]))
    if len(nums) < 0.9 * len(body) or any(b != a + 1 for a, b in zip(nums, nums[1:])):
        return text, False
    out = []
    for ln in lines:
        if _SHOWING_RX.match(ln):
            continue
        out.append(re.sub(r"^ *\d+ ?", "", ln, count=1) if _LINE_NO_RX.match(ln) else ln)
    return "\n".join(out), True


def _strip_short_numbers(text: str, start: int) -> str:
    """strip_line_numbers needs 3+ lines. For replace_lines we know where the text goes: when every line
    starts with read_file's number and they count up from about `start`, they are numbers, not content.
    Dec 18: '   55 \\n   56 READ_TOOLS = [' was written as-is into agent.py."""
    lines = text.split("\n")
    body = [ln for ln in lines if ln.strip()]
    if not body or len(body) > 2:
        return text
    nums = [int(m.group(1)) for ln in body if (m := re.match(r"^ *(\d+)(?: |$)", ln))]
    if len(nums) != len(body) or abs(nums[0] - start) > 1 or any(b != a + 1 for a, b in zip(nums, nums[1:])):
        return text
    return "\n".join(re.sub(r"^ *\d+ ?", "", ln, count=1) if ln.strip() else ln for ln in lines)


BIG_WRITE = 12000  # characters (~4k tokens, over a minute to generate here)


class Cancelled(Exception):
    """The person pressed Stop."""


class RetryStep(Exception):
    """The person asked to retry the current model request."""


def _gpu_util() -> int | None:
    """GPU utilization in percent (busiest GPU), or None when nvidia-smi isn't there."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=2).stdout
        vals = [int(x) for x in re.findall(r"\d+", out)]
        return max(vals) if vals else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def _model_loaded(model: str) -> bool | None:
    try:
        out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return any(line.split()[:1] == [model] for line in out.splitlines()[1:])


class Progress:
    """Live state of one model request, sent to the panel about twice a second.
    Ollama streams thinking and reply text but not tool-call arguments, so a long silence after output
    means the model is drafting a tool call; its size is estimated from the recent token rate."""

    def __init__(self, agent: "Agent", prompt_est: int):
        self.a = agent
        self.t0 = self.last = time.monotonic()
        self.first: float | None = None
        self.tokens = 0
        self.phase = "reading"
        self.prompt_est = prompt_est
        self.rate = float(agent.stats.get("last_tok_s") or 0.0)
        self.emit_at = 0.0
        self.gpu: int | None = None
        self.gpu_at = 0.0
        self.loaded: bool | None = None
        self._probing: set[str] = set()

    def _probe(self, attr: str, fn) -> None:
        """Run a slow check (`ollama ps`, `nvidia-smi`, up to 2 s each) on its own thread. Run inline, it held up
        the progress events behind it, so the panel's live line froze while the model was silent."""
        if attr in self._probing:
            return
        self._probing.add(attr)

        def run() -> None:
            try:
                setattr(self, attr, fn())
            finally:
                self._probing.discard(attr)
        threading.Thread(target=run, daemon=True).start()

    def chunk(self, phase: str) -> None:
        now = time.monotonic()
        if self.first is None:
            self.first = now
        self.tokens += 1
        self.last = now
        self.phase = phase
        self.tick(now)

    def tick(self, now: float | None = None) -> None:
        now = now or time.monotonic()
        silent = now - self.last
        phase = self.phase
        if self.first is None:
            if self.loaded is None and now - self.t0 > 3:
                self._probe("loaded", lambda: _model_loaded(self.a.model) is not False)
            phase = "loading" if self.loaded is False else "reading"
        elif silent > 2.0:
            phase = "drafting"
        if silent > 10 and now - self.gpu_at > 5:
            self.gpu_at = now
            self._probe("gpu", _gpu_util)
        elif silent <= 10:
            self.gpu = None
        if now - self.emit_at < 0.5:
            return
        self.emit_at = now
        gen = (self.last - self.first) if self.first else 0.0
        if gen > 1 and self.tokens > 20:
            self.rate = self.tokens / gen
        fn = getattr(self.a.ui, "progress", None)
        if fn:
            fn({"phase": phase, "tokens": self.tokens, "tok_s": round(self.rate, 1),
                "silent": round(silent, 1), "elapsed": round(now - self.t0, 1),
                "draft_est": int(silent * self.rate) if phase == "drafting" else 0,
                "prompt_est": self.prompt_est, "gpu": self.gpu})


LOOP_NUDGE = ("(Automatic note from mentat, not the person.) You have called {what} several times with the "
              "same arguments and got the same result, and nothing changed in between. Repeating it won't help. "
              "Try a different approach, or call ask_user if you're stuck.")


class LoopGuard:
    """Spots a stuck model: the same tool call with the same arguments AND the same result, 3 times,
    with no file edit in between (so re-running tests after a fix or re-reading after an edit is fine).
    Also catches A,B,A,B,A,B cycles. First a nudge; if it keeps repeating after that, stop the turn."""

    WINDOW = 12
    LIMIT = 3

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []   # (key, edits counter when it ran)
        self.nudged = False
        self._nudged_key = ""
        self.what = ""
        self._names: dict[str, str] = {}

    def record(self, name: str, args: dict, result: str, edits: int) -> None:
        key = hashlib.sha256(json.dumps([name, args, result], sort_keys=True, default=str).encode()).hexdigest()
        self._names[key] = name
        self.calls.append((key, edits))
        del self.calls[:-self.WINDOW]

    def check(self) -> str:
        """'' when fine, 'nudge' the first time it looks stuck, 'stop' if it is still stuck after a nudge."""
        if not self.calls:
            return ""
        edits_now = self.calls[-1][1]
        recent = [k for k, e in self.calls if e == edits_now]  # only calls since the last file edit
        counts: dict[str, int] = {}
        for k in recent:
            counts[k] = counts.get(k, 0) + 1
        if self.nudged and counts.get(self._nudged_key, 0) >= 2:
            return "stop"  # still doing the exact same thing after being told it doesn't help
        worst = max(counts, key=lambda k: counts[k])
        if counts[worst] < self.LIMIT:
            return ""
        self.what = f"`{self._names.get(worst, 'a tool')}`"
        if self.nudged:
            return "stop"
        self.nudged = True
        self._nudged_key = worst
        self.calls = []  # start counting afresh after the nudge
        return "nudge"


def local_only(url: str) -> str:
    """Every request the agent makes goes through here: refuse anything that isn't this machine."""
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in LOCAL_HOSTS:
        raise PermissionError(f"refusing to connect to {host!r}: mentat agent only talks to this machine")
    return url


# ---------- the person's side: approvals and output ----------

def _has_shell_chain(command: str) -> bool:
    """Detect unquoted shell chaining/redirects, plus command substitution inside double quotes."""
    if "\n" in command:
        return True
    in_sq = in_dq = esc = False
    unquoted: list[str] = []
    for i, ch in enumerate(command):
        if esc:
            esc = False
            continue
        if ch == "\\" and not in_sq:
            esc = True
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq
            continue
        if in_dq and (ch == "`" or (ch == "$" and i + 1 < len(command) and command[i + 1] == "(")):
            return True
        if not in_sq and not in_dq:
            unquoted.append(ch)
    s = "".join(unquoted)
    return any(tok in s for tok in ("&&", "||", ";", "|", "`", "$(", ">", "<"))


def _auto_allowed(ui, command: str, prefixes: list[str] | None = None) -> bool:
    """Allowlisted prefix, no chaining, no destructive flags, and no paths outside the project,
    to credentials or to .env files. Anything else goes to the person."""
    command = command.strip()
    if _has_shell_chain(command):
        return False
    allow = ui.allow if prefixes is None else prefixes
    if not any(command == a.strip() or command.startswith(a.strip() + " ") for a in allow):
        return False
    if not access_mod.auto_run_ok(command):
        return False
    acc = getattr(ui, "access", None)
    return acc is None or acc.command_paths_ok(command)


# Commands that ask every time, even with a remembered approval. (pattern, why)
_ALWAYS_ASK = [
    (re.compile(r"\brm\s+(?:-\S+\s+)*-\w*[rRf]"), "deletes files"),
    (re.compile(r"\bfind\b.*\s-(?:delete|exec|execdir|ok|okdir|fprint\w*)\b"), "find that deletes or runs commands"),
    (re.compile(r"\bgit\s+push\b.*(?:\s--force(?:-with-lease)?\b|\s-\w*f\b|\s\+\S)"), "force-pushes"),
    (re.compile(r"\bgit\s+branch\b.*\s-(?:D|d|-delete)\b"), "deletes a branch"),
    (re.compile(r"\bgit\s+worktree\s+add\b"), "creates a git worktree"),
    (re.compile(r"\bgit\b.*\s--no-verify\b"), "skips git hooks"),
    (re.compile(r"\bgit\s+rebase\b"), "rewrites history"),
    (re.compile(r"\bgit\s+commit\b.*\s--amend\b"), "rewrites the last commit"),
    (re.compile(r"\bgit\s+stash\s+(?:drop|clear)\b"), "deletes stashed changes"),
    (re.compile(r"\bgit\s+(?:reset\s+--hard|clean\s+-\w*[fdx]|checkout\s+--\s|restore\s)"), "discards changes"),
    (re.compile(r"\b(?:mkfs\S*|wipefs|shred)\b|\bdd\s+\S*of="), "can wipe disks"),
    (re.compile(r"(?:^|[\s;&|(])sudo\b"), "runs as root"),
    (re.compile(r"\b(?:chmod|chown)\s+-\w*R"), "changes permissions recursively"),
]
_MULTIWORD = {"git", "npm", "pnpm", "yarn", "cargo", "go", "docker", "kubectl", "make", "pip", "uv", "poetry",
              "systemctl", "brew", "apt", "dotnet", "mvn", "gradle", "terraform", "helm", "ollama", "gh"}


@dataclass
class Identity:
    hostname: str
    user: str
    names: set[str]
    addrs: set[str]

    def describe(self) -> str:
        other = sorted(n for n in self.names if n != self.hostname.lower())[:4]
        def rank(a: str) -> tuple:
            lan = a.startswith(("192.168.", "10.")) or bool(re.match(r"172\.(1[6-9]|2\d|3[01])\.", a)) and not a.startswith(("172.17.", "172.18.", "172.19."))
            return (0 if lan else 1 if ":" not in a and not a.startswith("172.") else 2, a)
        ips = sorted((a for a in self.addrs if not a.startswith(("127.", "fe80")) and a != "::1"), key=rank)[:5]
        out = f"hostname {self.hostname}, user {self.user}"
        if other:
            out += f", also called {', '.join(other)}"
        if ips:
            out += f", addresses {', '.join(ips)}"
        return out

    def is_self(self, host: str) -> bool:
        h = host.strip("[]").lower()
        return h in self.names or h in self.addrs or h.startswith("127.") or h in ("localhost", "::1")


_IDENTITY: Identity | None = None


def _ssh_config_aliases(addrs: set[str], names: set[str]) -> set[str]:
    """Host aliases in ~/.ssh/config whose HostName points at this machine (only alias names are kept)."""
    cfg = Path.home() / ".ssh" / "config"
    out: set[str] = set()
    try:
        text = cfg.read_text(errors="ignore")
    except OSError:
        return out
    hosts: list[str] = []
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        key, val = parts[0].lower(), parts[1].strip()
        if key == "host":
            hosts = [h for h in val.split() if not any(c in h for c in "*?!")]
        elif key == "hostname" and hosts:
            v = val.lower()
            if v in addrs or v in names or v.startswith("127.") or v == "localhost":
                out.update(h.lower() for h in hosts)
    return out


def local_identity(refresh: bool = False) -> Identity:
    """Who and where mentat runs, detected at runtime (no network traffic): hostnames, local IPs, user."""
    global _IDENTITY
    if _IDENTITY is not None and not refresh:
        return _IDENTITY
    host = socket.gethostname() or "localhost"
    names = {host.lower(), host.split(".")[0].lower(), "localhost"}
    try:
        names.add(socket.getfqdn().lower())
    except OSError:
        pass
    addrs = {"127.0.0.1", "::1"}
    try:
        for info in socket.getaddrinfo(host, None):
            addrs.add(str(info[4][0]).split("%")[0])
    except OSError:
        pass
    try:  # UDP "connect" picks the outgoing interface without sending a packet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("192.0.2.1", 9))
            addrs.add(sk.getsockname()[0])
    except OSError:
        pass
    for cmd in (["hostname", "-I"], ["ip", "-o", "addr", "show"]):
        if shutil.which(cmd[0]) and os.name != "nt":
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
                found = re.findall(r"inet\s+(\d{1,3}(?:\.\d{1,3}){3})", out) if cmd[0] == "ip" else out.split()
                addrs.update(x for x in found if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", x))
                addrs.update(m.split("%")[0] for m in re.findall(r"inet6\s+([0-9a-f:]+)", out))
            except (OSError, subprocess.TimeoutExpired):
                pass
    addrs.discard("0.0.0.0")
    names |= _ssh_config_aliases(addrs, names)
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001
        user = os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"
    _IDENTITY = Identity(host, user, names, addrs)
    return _IDENTITY


_SSH_OPTS_WITH_VALUE = set("BbcDEeFIiJLlmOoPpQRSWw")


def ssh_target(command: str) -> tuple[str, str] | None:
    """(host, remote command) of a plain `ssh ... [user@]host [cmd]` command, else None."""
    try:
        w = shlex.split(command)
    except ValueError:
        return None
    if not w or w[0] != "ssh":
        return None
    i = 1
    while i < len(w):
        a = w[i]
        if a == "--":
            i += 1
            break
        if a.startswith("-") and len(a) > 1:
            if a[-1] in _SSH_OPTS_WITH_VALUE and len(a) == 2:
                i += 2
            else:
                i += 1
            continue
        break
    if i >= len(w):
        return None
    host = w[i].split("@")[-1]
    if host.startswith("ssh://"):
        host = host[6:]
    host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return host, " ".join(w[i + 1:])


def ssh_batch_mode(command: str) -> str:
    """ssh can't answer password prompts here; BatchMode makes it fail fast and clearly instead."""
    stripped = command.lstrip()
    if re.match(r"ssh\s", stripped) and "batchmode" not in command.lower():
        return command[: len(command) - len(stripped)] + "ssh -o BatchMode=yes " + stripped[4:].lstrip()
    return command


def action_entry(name: str, args: dict, result: str) -> dict | None:
    """One line of the per-reply action log, built from the real tool results."""
    first = (result or "").split("\n", 1)[0]
    if name == "run_command":
        cmd = str(args.get("command", "")).split("\n", 1)[0][:100]
        ok = first.startswith("exit code 0")
        status = "ok" if ok else ("declined" if first.startswith("NOT RUN") else
                                  "timed out" if first.startswith("TIMED OUT") else
                                  "stopped" if first.startswith("STOPPED") else "failed")
        entry = {"kind": "command", "what": cmd, "status": status, "detail": first[:80]}
        if pr_mod.check_label(cmd):
            entry["result"] = pr_mod.check_result(result)[1]  # "12 passed in 3s": the report states it as a fact
        if ok and pr_mod.is_pr_create(cmd):
            from .facts import pr_url
            entry["url"] = pr_url(result)  # the report links the PR gh really opened
        return entry
    if name in ("write_file", "append_file", "replace_in_file", "replace_lines"):
        ok = first.startswith(("created", "updated"))
        status = "ok" if ok else ("declined" if "rejected" in first else "failed")
        return {"kind": "edit", "what": str(args.get("path", "")), "status": status, "detail": first[:80]}
    if name.startswith("mcp__"):
        status = "declined" if first.startswith("NOT RUN") else ("failed" if first.startswith("error") else "ok")
        return {"kind": "mcp", "what": name, "status": status, "detail": first[:80]}
    return None


def always_ask_reason(command: str, access=None) -> str:
    """Why a command must be approved every time ("" when it can be remembered)."""
    for rx, why in _ALWAYS_ASK:
        if rx.search(command):
            return why
    if access is not None and access.command_touches_secrets(command):
        return "reads credentials or secrets"
    return ""


def command_prefix(command: str) -> str:
    """The rule an "Always allow" saves for a simple command: npm test, git status, pytest, ssh."""
    try:
        w = shlex.split(command)
    except ValueError:
        return ""
    if not w or "=" in w[0]:
        return ""
    if len(w) > 2 and w[0] in ("uv", "npx", "pnpm", "poetry") and w[1] in ("run", "exec") and not w[2].startswith("-"):
        return " ".join(w[:3])
    if len(w) > 1 and w[0] in _MULTIWORD and not w[1].startswith("-"):
        return " ".join(w[:2])
    return w[0]


_HARMLESS_REDIRECT = re.compile(r"[12]?>\s*/dev/null\b|[12]?>&[12]\b")


def split_chain(command: str) -> list[str] | None:
    """The simple commands of a pipe or &&/||/; chain, or None when the shell text does more than chain
    simple commands (writes to a file, command substitution, background jobs, a newline). Redirects to
    /dev/null and 2>&1 are dropped as harmless."""
    if "\n" in command:
        return None
    parts: list[str] = []
    cur: list[str] = []
    in_sq = in_dq = esc = False
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\" and not in_sq:
            cur.append(ch)
            esc = True
        elif ch == "'" and not in_dq:
            cur.append(ch)
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            cur.append(ch)
            in_dq = not in_dq
        elif in_sq or (in_dq and ch != "`" and command[i:i + 2] != "$("):
            cur.append(ch)
        elif in_dq or ch == "`" or command[i:i + 2] == "$(" or ch == "<":
            return None
        elif ch in "12>" and (m := _HARMLESS_REDIRECT.match(command, i)) and (ch == ">" or not cur or cur[-1] in " \t"):
            i = m.end()
            continue
        elif ch == ">":
            return None
        elif command[i:i + 2] in ("&&", "||"):
            parts.append("".join(cur))
            cur = []
            i += 2
            continue
        elif ch in "|;":
            parts.append("".join(cur))
            cur = []
        elif ch == "&":
            return None  # background job
        else:
            cur.append(ch)
        i += 1
    if in_sq or in_dq:
        return None
    parts.append("".join(cur))
    parts = [p.strip() for p in parts]
    return parts if all(parts) else None


def _chain_prefixes(ui, command: str) -> list[str] | None:
    """For a pipe/&& chain: the prefix rules that would cover each part the allowlist doesn't already cover,
    or None when some part can't be covered by a prefix (then only the exact text can be remembered)."""
    parts = split_chain(command)
    if not parts or len(parts) < 2:
        return None
    need: list[str] = []
    for p in parts:
        if _auto_allowed(ui, p):
            continue
        prefix = command_prefix(p)
        if not prefix or not _auto_allowed(ui, p, [prefix]):
            return None
        if prefix not in need:
            need.append(prefix)
    return need


def remember_options(ui, command: str) -> dict:
    """What the approval card may offer for this command, so it never offers a rule it won't honor."""
    cmd = command.strip()
    acc = getattr(ui, "access", None)
    why = always_ask_reason(cmd, acc)
    if why:
        return {"why": f"Asks every time: {why}"}
    prefix = command_prefix(cmd)
    if prefix and _auto_allowed(ui, cmd, [prefix]):
        return {"chat": True, "project": {"kind": "prefix", "rule": prefix}}
    need = _chain_prefixes(ui, cmd)
    if need:  # `ps aux | grep x`: remember `ps`, so the next ps pipe doesn't ask again (grep is already allowed)
        return {"chat": True, "project": {"kind": "prefix", "rule": ", ".join(need), "parts": need}}
    return {"chat": True, "project": {"kind": "exact", "rule": cmd}}


_WORM_BLIND = {"cd", "pushd", "popd", "eval", "exec", "source", ".", "sudo", "su", "doas", "xargs", "parallel",
               "env", "nohup", "timeout", "nice", "watch", "ssh", "scp", "rsync", "sftp", "docker", "kubectl",
               "chroot", "command", "builtin", "trap", "alias", "setsid", "stdbuf", "ionice", "chrt", "taskset",
               "flock", "unbuffer", "script", "strace", "ltrace", "gdb", "busybox", "fakeroot", "unshare",
               "nsenter", "systemd-run", "at", "batch", "crontab", "bwrap", "firejail", "runuser", "pkexec"}
_WORM_INLINE = {"bash", "sh", "zsh", "dash", "fish", "ksh", "python", "python3", "node", "perl", "ruby", "php",
                "deno", "bun", "pwsh", "powershell"}
# Shell words after which a new command starts (`if cd; then ...`, `! cd`, `{ cd; }`).
_SHELL_KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "time", "coproc", "{", "}", "fi",
                   "done", "esac"}
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
_SYSTEM_BIN = ("/usr/", "/bin/", "/sbin/")


def in_worm(ui, path: str | Path, zones: list[Path] | None = None) -> bool:
    """True when Shai-Hulud mode is on and the path (relative paths from the project) is inside one of
    the folders the person picked for it (or inside `zones` when given)."""
    zones = (getattr(ui, "worm", None) or []) if zones is None else zones
    if not zones:
        return False
    acc = getattr(ui, "access", None)
    root = acc.root if acc is not None else Path.cwd()
    try:
        p = (root / Path(str(path)).expanduser()).resolve()
    except (OSError, RuntimeError):
        return False
    return any(p == z or z in p.parents for z in zones)


def _worm_text_ok(ui, text: str, zones: list[Path], depth: int) -> bool:
    """A quoted string with spaces may be code something else runs (`trap '...'`, `find -exec sh -c '...'`,
    `echo '...' | sh`, git aliases, awk system()): it must pass the same check as a command."""
    if depth > 2:
        return False
    if worm_command_ok(ui, text, zones, _depth=depth + 1):
        return True
    for w in re.findall(r"[^\s'\"(){};|&<>,]+", text):  # not shell-like (a commit message): check path-like words
        if w.startswith("~") or "/" in w or w.startswith(".."):
            if not in_worm(ui, w, zones):
                return False
    return not re.search(r"(^|[\s;&|({!])(cd|pushd|popd|eval|exec|source|sudo)(\s|;|$)", text)


# The few expansions Shai-Hulud can see through (#302). `$(pwd)`, `$PWD` and `` `pwd` `` are the folder the
# command runs in. `NAME=$NAME:...` (also with export) only extends a search path the agent already has, so
# that self-reference is dropped before the check; every other `$` still goes to the card.
_WORM_PWD = re.compile(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`|\$\{PWD\}|\$PWD(?![A-Za-z0-9_])")
_WORM_SELF_REF = re.compile(r"(?P<pre>(?:^|[;&|(])\s*(?:export\s+)?)(?P<name>[A-Za-z_][A-Za-z0-9_]*)="
                            r"(?P<q>\"?)(?P<val>[^\s;&|()<>'\"`]*)(?P=q)(?=[\s;&|)]|$)")
# `uv run` options that take a value. --directory and --project move where it runs: checked as paths.
_UV_RUN_VALUE_OPTS = {"--with", "--with-editable", "--with-requirements", "--python", "-p", "--package",
                      "--extra", "--group", "--only-group", "--env-file", "--index", "--default-index",
                      "--directory", "--project", "--script", "-w"}


def worm_expand(ui, command: str) -> str:
    """The command with the expansions Shai-Hulud understands written out (see _WORM_PWD, _WORM_SELF_REF)."""
    acc = getattr(ui, "access", None)
    root = str(acc.root if acc is not None else Path.cwd())
    out = _WORM_PWD.sub(lambda m: shlex.quote(root), command)

    def drop_self(m: re.Match) -> str:
        name, val = m.group("name"), m.group("val")
        parts = val.split(":")
        keep = [x for x in parts if x not in (f"${name}", f"${{{name}}}")]
        if len(keep) == len(parts):
            return m.group(0)
        rest = ":".join(x for x in keep if x)
        return f"{m.group('pre')}{name}={m.group('q')}{rest}{m.group('q')}"
    return _WORM_SELF_REF.sub(drop_self, out)


def worm_command_ok(ui, command: str, zones: list[Path] | None = None, _depth: int = 0) -> bool:
    """Shai-Hulud runs a command without asking only when every argument that could be a path stays in the
    picked folders (or `zones`). Anything it can't see through ($VARS, `...`, cd, heredocs, {a,b} braces,
    a shell reading code from a pipe) goes back to the normal card."""
    return not worm_why(ui, command, zones, _depth)


def _assign_why(ui, val: str, zones: list[Path]) -> str:
    """Why an assignment's value (X=val, export X=val) reaches outside: each part of a a:b:c path list counts."""
    if "://" in val:
        return ""
    for part in val.split(":"):
        if part and ("/" in part or part.startswith(("~", "."))) and not in_worm(ui, part, zones):
            return f"{part} is outside Shai-Hulud's folders"
    return ""


def worm_card_why(ui, command: str) -> str:
    """The line on a Shai-Hulud approval card that says why this command still asks (#302)."""
    return "Shai-Hulud asks: " + worm_why(ui, command)


def worm_why(ui, command: str, zones: list[Path] | None = None, _depth: int = 0) -> str:
    """Why Shai-Hulud can't run this command without a card, in a few plain words ('' when it can)."""
    zones = (getattr(ui, "worm", None) or []) if zones is None else zones
    if not zones:
        return "Shai-Hulud is off"
    if "\n" in command:
        return "it spans several lines, which can't be checked"
    command = worm_expand(ui, command)
    if "$" in command or "`" in command:
        return "it uses $VARS or $(...), which can't be checked"
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return "its quoting can't be read"
    first = True
    prog = ""
    inline_file = True  # an interpreter that was given no script reads code from stdin: can't check it
    uv_run = ""  # "run" right after `uv run`, "opt" when the next word is a uv option's value
    stdin_code = "it runs code from stdin or inline, which can't be checked"

    def end_of_command() -> bool:
        return not (prog in _WORM_INLINE and not inline_file)

    redir = ""
    for w in words:
        if set(w) <= set("&|;<>()0123456789") and not w.isdigit():
            if "(" in w or not set(w) & set("<>"):
                if not end_of_command():
                    return stdin_code
                first, uv_run = True, ""  # after a separator the next word starts a new command
            else:
                redir = w  # after a redirect it's a path
            continue
        if redir:  # the word after a redirect: a file, or here-string text (which an interpreter would run)
            here, redir = "<<<" in redir, ""
            if here:
                if not first and prog in _WORM_INLINE:
                    return stdin_code
                continue
            if not in_worm(ui, re.split(r"[*?\[]", w, maxsplit=1)[0] or ".", zones):
                return f"it writes or reads {w}, outside Shai-Hulud's folders"
            continue
        if "{" in w and ("," in w or ".." in w):
            return "it uses {a,b} braces, which can't be checked"  # {..,x} or {/tmp,.} expand to unseen paths
        if any(c.isspace() for c in w) and not _worm_text_ok(ui, w, zones, _depth):
            return "it has quoted text that may run as code"
        if uv_run:  # `uv run [options] prog ...`: the program after the options is what runs
            if uv_run == "opt":
                uv_run = "run"
                if ("/" in w or w.startswith(("~", "."))) and not in_worm(ui, w, zones):
                    return f"{w} is outside Shai-Hulud's folders"
                continue
            if w.startswith("-"):
                if w.split("=", 1)[0] in ("--directory", "--project") and "=" in w:
                    v = w.split("=", 1)[1]
                    if not in_worm(ui, v, zones):
                        return f"{v} is outside Shai-Hulud's folders"
                elif w in _UV_RUN_VALUE_OPTS:
                    uv_run = "opt"
                continue
            uv_run, first = "", True  # fall through: this word is the program
        if first:
            if w in _SHELL_KEYWORDS:
                continue
            if _ASSIGN.match(w):  # X=val cmd: the value may be a path, and the command comes next
                why = _assign_why(ui, w.split("=", 1)[1], zones)
                if why:
                    return why
                continue
            first = False
            prog = Path(w).name
            inline_file = prog not in _WORM_INLINE
            if prog in _WORM_BLIND:
                return f"it uses {prog}, which changes where or how it runs"
            if "/" in w and not w.startswith(_SYSTEM_BIN) and not in_worm(ui, w, zones):
                return f"it runs {w}, a program outside Shai-Hulud's folders"
            continue
        if prog == "uv" and w == "run" and not uv_run:
            uv_run = "run"
            continue
        if prog == "export" and _ASSIGN.match(w):  # export X=a:b: a search path, each part checked
            why = _assign_why(ui, w.split("=", 1)[1], zones)
            if why:
                return why
            continue
        if "://" in w:
            continue
        if ":" in w:
            return "it names host:path, another machine"  # scp, rsync
        if w in ("-c", "-e", "--eval", "--command") and prog in _WORM_INLINE:
            return stdin_code
        if w.startswith("-") and "=" not in w:
            if w == "-" and prog in _WORM_INLINE:
                return stdin_code  # python3 - : code from stdin
            # an option with its value attached: -C/tmp, -t/tmp, -C..
            val = w[2:] if not w.startswith("--") else ("" if not ("/" in w or "~" in w) else w)
            if val and ("/" in val or val.startswith(("~", "."))) and not in_worm(ui, val, zones):
                return f"{val} is outside Shai-Hulud's folders"
            continue
        val = w.split("=", 1)[1] if w.startswith("-") and "=" in w else w
        if val.startswith("-") or not val:
            continue
        if prog in _WORM_INLINE:
            inline_file = True
        base = re.split(r"[*?\[]", val, maxsplit=1)[0] or "."
        if not in_worm(ui, base, zones):
            return f"{val} is outside Shai-Hulud's folders"
    return "" if end_of_command() else stdin_code


_PY_AT_START = re.compile(r"(?:^|&&|\|\||[;|(])\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(python3?)(?=\s|$)")


def uv_python(command: str, root: Path) -> str:
    """In a uv project (uv.lock next to pyproject.toml), bare `python`/`python3` becomes `uv run python`, so the
    project imports without PYTHONPATH tricks (#302: 20 such commands, most waiting on a card, in one evening).
    Only where a command starts, never inside quotes, and not for `-m pip` / `-m venv`."""
    if not ((root / "uv.lock").is_file() and (root / "pyproject.toml").is_file()) or "python" not in command:
        return command
    quoted, q = [], ""
    for c in command:  # quoted[i]: inside '...' or "..." at character i
        if q:
            q = "" if c == q else q
        elif c in "'\"":
            q = c
        quoted.append(bool(q))
    out, last = [], 0
    for m in _PY_AT_START.finditer(command):
        start = m.start(1)
        if quoted[start] or re.match(r"\s+-m\s+(pip|venv|ensurepip)\b", command[m.end(1):]):
            continue
        out += [command[last:start], "uv run python"]
        last = m.end(1)
    return "".join(out) + command[last:] if out else command


def with_tip(result: str, tip: str) -> str:
    """A tool result with a one-line tip after it (never before: callers read the first line for the outcome)."""
    tip = (tip or "").strip()
    return f"{result.rstrip()}\n{tip}" if tip else result


_NESTED_RUN = re.compile(r"(?:^|[\s;&|(/])bench/selfhost/run\.py\b|(?:^|&&|\|\||[;|(])\s*(?:uv run\s+)?mentat"
                         r"(?=\s|$)(?!\s+(?:--version|-V|--help|-h|update|gpu)\b)")


def nested_run_reason(command: str) -> str:
    """Why a worker may not run this: the self-host bench or another mentat, which needs the same model and GPU
    the worker is using (#315: 4 bench runs took 24 of a worker's 55 minutes, then timed out). '' when fine."""
    if not _NESTED_RUN.search(command):
        return ""
    return ("the bench and a nested mentat need the GPU and model you are using, so they can't run inside a "
            "worker. Check the task file and its hidden test instead (bench/selfhost/tasks.py), and say in your "
            "report that the person should run the bench.")


def sandbox_argv(command: str, zones: list[Path], cwd: Path, home: Path | None = None) -> list[str] | None:
    """Run a command that nobody approved inside bubblewrap: the whole disk read-only except the picked
    folders, a private TMPDIR and the home caches (npm, uv, pip). Catches what a word check can't see, like a
    script the model just wrote. None when bwrap isn't installed or can't make namespaces here."""
    exe = shutil.which("bwrap")
    if not exe or os.name == "nt" or not _bwrap_works(exe):
        return None
    home = (home or Path.home())
    argv = [exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    tmp = _sandbox_tmp()  # TMPDIR is writable; /tmp itself is read-only like the rest, so a write there asks
    if tmp:
        argv += ["--bind", tmp, tmp, "--setenv", "TMPDIR", tmp]
    extra = [home / c for c in (".cache", ".npm")]
    for z in zones:  # a git worktree keeps its index and refs in the main checkout's .git: commits need it
        dotgit = Path(z) / ".git"
        if dotgit.is_file():
            m = re.match(r"gitdir:\s*(.+)", dotgit.read_text(errors="replace").strip())
            if m:
                gd = (Path(z) / m.group(1)).resolve()
                extra.append(gd.parent.parent if gd.parent.name == "worktrees" else gd)
    for z in [*zones, *extra]:
        if Path(z).is_dir():
            argv += ["--bind", str(z), str(z)]
    return argv + ["--die-with-parent", "--chdir", str(cwd), "--", "/bin/sh", "-c", command]


_BWRAP_OK: dict[str, bool] = {}
_SANDBOX_TMP: list[str] = []


def _sandbox_tmp() -> str:
    if not _SANDBOX_TMP:
        try:
            import tempfile
            _SANDBOX_TMP.append(tempfile.mkdtemp(prefix="mentat-sandbox-"))
        except OSError:
            return ""
    return _SANDBOX_TMP[0]


def _bwrap_works(exe: str) -> bool:
    if exe not in _BWRAP_OK:
        try:
            _BWRAP_OK[exe] = subprocess.run([exe, "--ro-bind", "/", "/", "--dev", "/dev", "--", "/bin/true"],
                                            capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _BWRAP_OK[exe] = False
    return _BWRAP_OK[exe]


AUTO_PRESETS = {
    "default": {"name": "default", "label": "Default",
                "about": "Applies edits in the project and runs the safe allowlist; asks before other commands.",
                "short": "edits and safe commands run; asks for the rest"},
    "aggressive": {"name": "aggressive", "label": "Aggressive", "aggressive": True,
                   "about": "Also runs any command that stays inside the project, without asking. Still asks for: "
                            "deleting files (rm -r/-f), force-push, history rewrites, discarding changes, sudo, "
                            "secrets, paths outside the project, $VARS, cd, xargs, ssh, and inline code (bash -c).",
                   "short": "any command inside the project runs; asks for risky ones"},
}


def auto_preset(spec) -> dict:
    """A preset from the panel: a built-in name, or a person's own {name, base, allow, ask}."""
    if isinstance(spec, str):
        return dict(AUTO_PRESETS.get(spec.strip().lower(), AUTO_PRESETS["default"]))
    if not isinstance(spec, dict):
        return dict(AUTO_PRESETS["default"])
    base = auto_preset(str(spec.get("base") or "default")) if str(spec.get("name", "")).lower() not in AUTO_PRESETS \
        else dict(AUTO_PRESETS[str(spec["name"]).lower()])
    clean = lambda xs: [" ".join(str(x).split()) for x in (xs or []) if str(x).strip()]  # noqa: E731
    out = dict(base)
    if str(spec.get("name", "")).lower() not in AUTO_PRESETS:
        out.update({"name": str(spec.get("name") or "custom")[:40], "label": str(spec.get("name") or "custom")[:40],
                    "about": str(spec.get("about") or f"Your preset, based on {base['label']}."),
                    "short": str(spec.get("about") or f"your preset, based on {base['label']}")[:70]})
    out["allow"] = clean(spec.get("allow"))
    out["ask"] = clean(spec.get("ask"))
    return out


def preset_asks(ui, command: str) -> bool:
    """Auto mode's preset says this command always asks (its `ask` list), even if the safe allowlist would run it."""
    p = getattr(ui, "auto_preset", None)
    if not p or not getattr(ui, "auto_edit", False) or not p.get("ask"):
        return False
    cmd = command.strip()
    parts = [x.strip() for x in (split_chain(cmd) or [cmd])] + [cmd]
    return any(x == a or x.startswith(a + " ") for a in p["ask"] for x in parts)


def preset_runs(ui, command: str) -> bool:
    """Auto mode's preset lets this command run without a card."""
    p = getattr(ui, "auto_preset", None)
    if not p or not getattr(ui, "auto_edit", False):
        return False
    cmd = command.strip()
    parts = split_chain(cmd) or [cmd]
    if preset_asks(ui, cmd):
        return False
    acc = getattr(ui, "access", None)
    if always_ask_reason(cmd, acc):
        return False
    if p.get("allow") and all(_auto_allowed(ui, x) or _auto_allowed(ui, x, p["allow"]) for x in parts):
        return True
    if p.get("aggressive") and acc is not None:
        return worm_command_ok(ui, cmd, [acc.root])
    return False


def auto_zones(ui) -> list[Path]:
    """Where a command that ran without a card may write: the Shai-Hulud folders, else the project."""
    zones = list(getattr(ui, "worm", None) or [])
    acc = getattr(ui, "access", None)
    return zones or ([acc.root] if acc is not None else [])


def remembered(ui, command: str) -> bool:
    """Approved before in this chat or project (exact text, or a prefix rule that still passes the checks)."""
    cmd = command.strip()
    acc = getattr(ui, "access", None)
    if always_ask_reason(cmd, acc):
        return False
    rules = list(getattr(ui, "chat_rules", [])) + (acc.command_rules() if acc is not None else [])
    for r in rules:
        if r["kind"] == "exact" and r["rule"].strip() == cmd:
            return True
        if r["kind"] == "prefix" and _auto_allowed(ui, cmd, [r["rule"]]):
            return True
    parts = split_chain(cmd)
    if parts and len(parts) > 1:  # a chain: every part is allowlisted or covered by a remembered prefix
        prefixes = [r["rule"] for r in rules if r["kind"] == "prefix"]
        return all(_auto_allowed(ui, p) or (prefixes and _auto_allowed(ui, p, prefixes)) for p in parts)
    return False


def remember(ui, choice: str, rule: dict | None) -> str:
    """Store an approval the person chose on the card; returns a short confirmation."""
    if not rule or choice not in ("chat", "project"):
        return ""
    parts = rule.get("parts") if rule["kind"] == "prefix" else None
    rules = [{"kind": "prefix", "rule": str(p)} for p in parts] if parts else [{"kind": rule["kind"], "rule": rule["rule"]}]
    shown = ", ".join(r["rule"] + (" ..." if r["kind"] == "prefix" else "") for r in rules)
    if choice == "chat":
        for r in rules:
            if r not in ui.chat_rules:
                ui.chat_rules.append(r)
        return f"Allowed for this chat: {shown}"
    if ui.access is not None:
        for r in rules:
            ui.access.add_command_rule(r["kind"], r["rule"])
    return f"Always allowed in this project: {shown}"


ACCESS_QUESTIONS = {
    "outside": "Read {path}? It's outside the project.",
    "env": "Read {path}? It may hold secrets. Values are masked unless you trust this project.",
    "credentials": "Read {path}? This looks like credentials (asked every time).",
}


class TerminalUI:
    """Approvals and output in a terminal. A VS Code panel can provide the same methods."""

    def __init__(self, allow: list[str] | None = None, auto_edit: bool = False, color: bool | None = None):
        self.chat_rules: list[dict] = []  # approvals remembered until the chat is cleared
        self.allow = allow or []
        self.auto_edit = auto_edit
        self.worm: list[Path] = []  # Shai-Hulud mode: folders where nothing asks (empty = mode off)
        self.auto_preset: dict | None = None  # Auto mode's preset (AUTO_PRESETS or the person's own)
        self.color = (sys.stdout.isatty() and not os.environ.get("NO_COLOR")) if color is None else color

    def _c(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def say(self, text: str) -> None:
        print(text, end="", flush=True)

    def think(self, text: str) -> None:
        print(self._c("2", text), end="", flush=True)

    def info(self, text: str) -> None:
        print(self._c("36", text), flush=True)

    def progress(self, state: dict) -> None:
        pass

    def steered(self, ids: list) -> None:
        pass

    def _yes(self, question: str) -> bool:
        if not sys.stdin.isatty():
            self.info("  (not a terminal: refused; use --allow or --auto-edit)")
            return False
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")

    def approve_edit(self, path: str, diff: str, old: str | None = None, new: str | None = None) -> bool:
        for line in diff.splitlines():
            code = "32" if line.startswith("+") and not line.startswith("+++") else \
                   "31" if line.startswith("-") and not line.startswith("---") else "0"
            print(self._c(code, line))
        return self.auto_edit or in_worm(self, path) or self._yes(f"Apply this change to {path}?")

    def approve_command(self, command: str) -> bool:
        print(self._c("33", f"$ {command}"))
        self.sandbox = None
        forced = getattr(self, "force_card", False)
        if not forced and (_auto_allowed(self, command) or remembered(self, command)):
            return True
        if not forced and (worm_command_ok(self, command) or preset_runs(self, command)):
            self.sandbox = auto_zones(self)
            return True
        if getattr(self, "worm", None) and not forced:
            print(self._c("2", worm_card_why(self, command)))
        if not self._yes("Allow this command?"):
            return False
        opts = remember_options(self, command)
        rule = opts.get("project")
        if rule and self._yes(f"Always allow {rule['rule']}{' ...' if rule['kind'] == 'prefix' else ''} in this project?"):
            self.info(remember(self, "project", rule))
        return True

    def ssh_prompt(self, kind: str, host: str, info: dict):
        """ssh asks something: trust a host key (True/False) or a password / sudo password (text or None)."""
        if kind == "hostkey":
            print(self._c("33", f"{host} ({info.get('address', '')}) is not known yet. Its keys:"))
            for f in info.get("fingerprints") or []:
                print("  " + f)
            return self._yes(f"Trust {host}?")
        if not sys.stdin.isatty():
            self.info("  (not a terminal: no password)")
            return None
        label = "sudo password" if kind == "sudo" else "password"
        return getpass.getpass(f"{label} for {info.get('user') or ''}@{host}: ") or None

    def approve_remote(self, host: str, text: str, remember: dict) -> tuple[bool, str | None]:
        """A card for a command or file on another host: (approved, None | "chat" | "project")."""
        print(self._c("33", f"{host}$ {text}"))
        if remember.get("why"):
            self.info(f"  {remember['why']}")
        if not self._yes(f"Allow on {host}?"):
            return False, None
        rule = remember.get("project")
        if rule and self._yes(f"Always allow {rule['rule']}{' ...' if rule['kind'] == 'prefix' else ''} on {host}?"):
            return True, "project"
        return True, None

    def approve_access(self, path: str, kind: str, choices: list[str]) -> str:
        """'once', 'always' or 'no'."""
        if kind != "credentials" and in_worm(self, path):
            return "once"
        print(self._c("33", ACCESS_QUESTIONS.get(kind, "Read {path}?").format(path=path)))
        if not sys.stdin.isatty():
            self.info("  (not a terminal: refused)")
            return "no"
        opts = "[o]nce" + (" / [a]lways" if "always" in choices else "") + " / [N]o"
        ans = input(f"{opts} ").strip().lower()
        if ans in ("a", "always") and "always" in choices:
            return "always"
        return "once" if ans in ("o", "once", "y", "yes") else "no"

    def ask(self, question: str) -> str:
        print(self._c("35", f"? {question}"))
        return input("> ") if sys.stdin.isatty() else "(no answer: not a terminal)"


# ---------- tools ----------

@dataclass
class Workspace:
    root: Path
    ui: TerminalUI
    undo: list[tuple[Path, str | None]] = field(default_factory=list)
    access: "access_mod.Access | None" = None
    stash: str | None = None  # content from a write_file call that failed for a missing path
    cancel: "threading.Event | None" = None
    retry: "threading.Event | None" = None  # Retry step: kill the running command and let the model decide again
    attribution: str = ""  # commit trailer value, e.g. "mentat (gemma4:12b) <mentat@local>"; "" = off
    task_hint: str = ""     # the person's request, used to name a branch when moving work off main
    branch_guard: bool = field(default_factory=lambda: os.environ.get("MENTAT_ALLOW_MAIN", "") != "1")
    # Per-worker worktree (#worktrees): the first change moves the work into its own worktree and branch, so the
    # person's checkout is never switched or half-edited. home = the person's project folder once moved.
    use_worktree: bool = False
    branch_hint: str = ""  # names the worktree's branch (the job title); else task_hint
    worktree: "worktree_mod.Worktree | None" = None
    home: Path | None = None
    on_reroot: object = None  # called with no args after the root moves into the worktree
    on_worktree: object = None  # called with the new Worktree as soon as it exists (the chat remembers it at once)
    # Checks run in this task ({command: (passed, result line)}), for the PR's "How it was tested" (prtext).
    checks_seen: dict = field(default_factory=dict)
    tests_ok_at: int | None = None  # len(undo) when a test run last passed: auto-merge waits for one after the last edit
    pr_rejects: int = 0  # PR texts sent back as walls; after one, the harness cleans the next one up itself
    # Edit transactions (edittx): each edit is compiled/imported/tested on save and undone if it broke what worked.
    edit_check: "edittx.EditCheck | None" = None
    edit_reverts: list = field(default_factory=list)  # [{path, why}] edits the harness undid in this task

    def adopt_worktree(self, wt: "worktree_mod.Worktree") -> None:
        """Work in an existing worktree (an earlier worker's) from the start."""
        self.home = self.home or self.root
        self.worktree = wt
        self.root = wt.root
        if callable(self.on_reroot):
            self.on_reroot()

    def ensure_worktree(self) -> tuple[bool, str]:
        """Before the first change: move the work into a new worktree. Not a git repo (or it can't be made):
        fall back to editing here, with the main-branch guard. (ok, note for the model)."""
        if not self.use_worktree or self.worktree is not None:
            return True, ""
        wt, why = worktree_mod.create(self.root, self.branch_hint or self.task_hint)
        if wt is None:
            self.use_worktree = False
            if why != "not a git repository":
                self.ui.info(f"(no worktree: {why}; working in the checkout)")
            return self.ensure_branch()
        self.adopt_worktree(wt)
        if callable(self.on_worktree):
            self.on_worktree(wt)
        note = (f"Working in a separate git worktree, {wt.path}, on branch {wt.branch}, so the person's checkout "
                "stays as it was. Paths relative to the project work the same; mentat commits a checkpoint after "
                "each finished step.")
        self.ui.info("(" + note + ")")
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            emit({"type": "worktree", **wt.to_dict()})
        return True, "\nnote: " + note

    def checkpoint(self, label: str) -> dict | None:
        """Commit the worktree's changes as one undo point and tell the panel. None when there is nothing new."""
        if self.worktree is None:
            return None
        cp = worktree_mod.checkpoint(self.worktree, label, self.attribution)
        emit = getattr(self.ui, "emit", None)
        if cp and callable(emit):
            emit({"type": "checkpoint", "branch": self.worktree.branch, **cp})
        return cp

    def _from_home(self, p: Path) -> Path:
        """An absolute path into the person's checkout (seen before the move) points into the worktree instead."""
        if self.home is None or self.worktree is None:
            return p
        if (p == self.home or self.home in p.parents) and not worktree_mod.inside_worktree_dir(p):
            return (self.root / p.relative_to(self.home)).resolve()
        return p

    def _git(self, *args: str) -> tuple[int, str]:
        try:
            r = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as e:
            return 1, str(e)
        return r.returncode, (r.stdout or r.stderr).strip()

    def ensure_branch(self) -> tuple[bool, str]:
        """Rule 1 enforced by the harness, not left to the model: never edit on main/master or the default
        branch. Moves the work (with any uncommitted changes) onto a new branch first. (ok, note)."""
        if not self.branch_guard:
            return True, ""
        code, branch = self._git("rev-parse", "--abbrev-ref", "HEAD")
        if code != 0 or not branch or branch == "HEAD":
            return True, ""  # not a git repo, no commits yet, or detached: nothing to protect
        _, head = self._git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        default = head.split("/", 1)[1] if head.startswith("origin/") else ""
        if branch not in ("main", "master") and branch != default:
            return True, ""
        hint = re.sub(r"^\s*original request:\s*", "", self.task_hint, flags=re.I)
        words = re.findall(r"[a-z0-9]+", hint.lower())[:5] or ["task"]
        base = "mentat/" + "-".join(words)[:40].strip("-")
        name, n = base, 2
        while self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}")[0] == 0:
            name, n = f"{base}-{n}", n + 1
        code, out = self._git("switch", "-c", name)
        if code != 0:
            return False, (f"error: not editing on {branch}: the rules say never to work on {branch}, and mentat "
                           f"couldn't create a branch ({out[:200]}). Tell the person and ask how to continue.")
        note = (f"Moved this work off {branch} onto a new branch, {name} (rule: never work on {branch}). "
                "Uncommitted changes came along.")
        self.ui.info(note)
        return True, "\nnote: " + note

    # #137: git subcommands that write history on the current branch. On main they make local main diverge
    # from origin (main is PR-only), so the harness refuses them instead of trusting the model.
    _MAIN_WRITE_GIT = ("commit", "merge", "cherry-pick", "revert", "am")

    def main_git_guard(self, command: str) -> str:
        """'' when the command is fine, else a NOT RUN message: no commits or merges on main/master or the default
        branch, and no push to it (also via `git switch main && git merge x`). MENTAT_ALLOW_MAIN=1 turns it off."""
        if not self.branch_guard or "git" not in command:
            return ""
        code, branch = self._git("rev-parse", "--abbrev-ref", "HEAD")
        if code != 0:
            return ""
        _, head = self._git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        protected = {"main", "master"} | ({head.split("/", 1)[1]} if head.startswith("origin/") else set())
        why = ("main only changes through a pull request: commit on a branch (git switch -c mentat/<topic>), "
               "push the branch, open a PR, then `gh pr merge <n> --auto --squash`")
        for seg in re.split(r"&&|\|\||;|\||\n", command):
            try:
                words = shlex.split(seg)
            except ValueError:
                words = seg.split()
            if len(words) < 2 or words[0] != "git":
                continue
            args = [w for w in words[1:] if not w.startswith("-")]
            sub = args[0] if args else ""
            if sub in ("checkout", "switch") and len(args) >= 2:
                branch = args[-1]
            elif sub in self._MAIN_WRITE_GIT and branch in protected:
                return f"NOT RUN: `git {sub}` on {branch}. Nothing happened. {why}."
            elif sub == "pull" and branch in protected and "--no-ff" in words:
                return f"NOT RUN: `git pull --no-ff` on {branch} makes a merge commit. Use `git pull --ff-only`."
            elif sub == "push":
                refs = args[2:] if len(args) >= 3 else []
                targets = {r.lstrip("+").split(":")[-1] for r in refs}
                if (not refs and branch in protected) or targets & protected or {f"refs/heads/{b}" for b in protected} & targets \
                        or ("HEAD" in targets and branch in protected):
                    return f"NOT RUN: pushing to main is not allowed (it is protected). Nothing happened. {why}."
        return ""

    def raw_path(self, rel: str) -> Path:
        return self._from_home((self.root / Path(rel or ".").expanduser()).resolve())

    def path(self, rel: str, write: bool = False) -> Path:
        p = self.raw_path(rel)
        inside = p == self.root or self.root in p.parents
        if self.access is None:
            if not inside:
                raise PermissionError(f"{rel} is outside the project folder")
            return p
        self.access.check(p, self.ui, write=write)
        return p

    def rel(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.root)) or "."
        except ValueError:
            return str(p)

    def walk(self, start: Path):
        for dirpath, dirs, files in os.walk(start):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") or d == ".github")
            for f in sorted(files):
                yield Path(dirpath) / f

    def list_files(self, path: str = ".") -> str:
        start = self.path(path)
        if start.is_file():
            return self.rel(start)
        out = [self.rel(p) for p in self.walk(start)]
        if len(out) > 400:
            out = out[:400] + [f"... and {len(out) - 400} more files (list a subfolder)"]
        return "\n".join(out) or "(no files)"

    def read_file(self, path: str, start: int | None = None, end: int | None = None) -> str:
        lines = self.path(path).read_text(errors="replace").splitlines()
        if not lines:
            return "(empty file)"
        s = max(1, int(start or 1))
        default_end = min(len(lines), s + 299) if end is None else min(len(lines), int(end))
        body = "\n".join(f"{i:5} {lines[i - 1]}" for i in range(s, default_end + 1))
        if end is None and default_end < len(lines):
            body += f"\n...(showing lines {s}-{default_end} of {len(lines)}; pass start/end for more)"
            if len(lines) > outline_mod.BIG_FILE:
                body += f"\nThis is a big file: call outline(path='{path}') to find the part you need instead of paging."
        return body

    def outline(self, path: str, start: int | None = None, end: int | None = None) -> str:
        p = self.path(path)
        return outline_mod.outline(self.rel(p), p.read_text(errors="replace"), start, end)

    def search(self, pattern: str, path: str = ".", glob: str | None = None) -> str:
        start = self.path(path)
        rg = shutil.which("rg")
        if rg:
            cmd = [rg, "-n", "--no-heading", "--max-count", "50", "-e", pattern, str(start)]
            if glob:
                cmd[1:1] = ["-g", glob]
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
            return out.replace(str(self.root) + os.sep, "")[:MAX_TOOL_OUTPUT] or "(no matches)"
        rx, hits = re.compile(pattern), []
        files = [start] if start.is_file() else self.walk(start)
        for f in files:
            if glob and not fnmatch.fnmatch(f.name, glob):
                continue
            try:
                for n, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{self.rel(f)}:{n}: {line.strip()[:200]}")
            except OSError:
                continue
            if len(hits) >= 200:
                break
        return "\n".join(hits) or "(no matches)"

    def _syntax_note(self, p: Path, content: str) -> str:
        """Instant stdlib syntax check after edits so local models fix typos immediately."""
        suf = p.suffix.lower()
        if suf == ".py":
            try:
                ast.parse(content, filename=str(p))
            except SyntaxError as e:
                return f"\nwarning: Python SyntaxError on line {e.lineno}: {e.msg}"
        elif suf == ".json":
            try:
                json.loads(content)
            except json.JSONDecodeError as e:
                return f"\nwarning: JSON error on line {e.lineno}: {e.msg}"
        elif suf in (".yml", ".yaml"):
            try:
                import yaml  # type: ignore[import-not-found]
                yaml.safe_load(content)
            except ImportError:
                for i, ln in enumerate(content.splitlines(), 1):
                    if "\t" in ln.split("#", 1)[0]:
                        return f"\nwarning: YAML error on line {i}: tabs are not allowed for indentation"
            except Exception as e:
                return f"\nwarning: YAML error: {e}"
        elif p.name == "Caddyfile" and shutil.which("caddy"):
            try:
                r = subprocess.run(["caddy", "validate", "--config", str(p)], capture_output=True, text=True, timeout=10)
                if r.returncode != 0:
                    err = (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "invalid Caddyfile"
                    return f"\nwarning: Caddyfile error: {err}"
            except (OSError, subprocess.TimeoutExpired):
                pass
        return ""

    def _write(self, p: Path, new: str) -> str:
        old = p.read_text() if p.exists() else None
        if switches.on("POKA_YOKE"):
            bad = switches.breaks_syntax(p, old, new, self._syntax_note)
            if bad:
                return bad
        diff = "".join(difflib.unified_diff((old or "").splitlines(True), new.splitlines(True),
                                            f"a/{self.rel(p)}", f"b/{self.rel(p)}"))
        outside = not (p == self.root or self.root in p.parents)
        saved_auto = getattr(self.ui, "auto_edit", False)
        if outside:
            self.ui.auto_edit = False  # edits outside the project always ask, even in Auto mode
        try:
            ok = self.ui.approve_edit(self.rel(p), diff or "(no change)", old=old, new=new)
        finally:
            if outside:
                self.ui.auto_edit = saved_auto
        if not ok:
            return "The person rejected this change. Ask what they want instead, or try another approach."
        branch_note = ""
        if not outside:
            before = self.root
            moved, branch_note = self.ensure_worktree() if self.use_worktree else self.ensure_branch()
            if not moved:
                return branch_note
            if self.root != before and (p == before or before in p.parents):
                p = (self.root / p.relative_to(before)).resolve()  # the write lands in the new worktree
        p.parent.mkdir(parents=True, exist_ok=True)
        tx = self._edit_check(p)
        state = tx.before(p, old) if tx is not None else None
        self.undo.append((p, old))
        p.write_text(new)
        if tx is not None:
            broke = tx.after(p, new, state)
            if broke:
                self.undo_last()   # the file is back as it was (a new file is removed)
                msg = tx.note(self.rel(p), broke)
                self.edit_reverts.append(tx.reverted[-1])
                self.ui.info(f"(edit check: undid the edit to {self.rel(p)}: {broke.splitlines()[0][:120]})")
                return msg
        note = self._syntax_note(p, new)
        note += themecheck.edit_note(self.root, p, old, new)   # a hard-coded colour in themed UI code: say so now
        if isinstance(self.ui, JsonUI):
            # VS Code resolves the path against the person's folder, which holds the worktree too.
            home = self.home if self.worktree is not None and self.home is not None else self.root
            diag = self.ui.check_diagnostics(os.path.relpath(p, home))
            if diag:
                note += "\nVS Code diagnostics:\n" + "\n".join(f"  - {d}" for d in diag[:10])
        diff_snippet = ""
        if old is not None and diff:
            dlines = [ln for ln in diff.splitlines() if ln.startswith(("@@", "+", "-")) and not ln.startswith(("+++", "---"))]
            if dlines:
                diff_snippet = "\nDiff:\n" + "\n".join(dlines[:12])
        return f"{'updated' if old is not None else 'created'} {self.rel(p)}" + diff_snippet + note + branch_note

    def replace_in_file(self, path: str, old: str, new: str) -> str:
        p = self.path(path, write=True)
        old, _ = strip_line_numbers(old)
        new, _ = strip_line_numbers(new)
        text = p.read_text()
        n = text.count(old)
        if n == 1:
            return self._write(p, text.replace(old, new, 1))
        if n == 0 and old.strip():
            # Whitespace-trimmed line fallback for local models that slip on indentation/trailing spaces
            src_lines = text.splitlines(keepends=True)
            old_norm = [ln.strip() for ln in old.splitlines()]
            hits = [
                i for i in range(len(src_lines) - len(old_norm) + 1)
                if [src_lines[i + j].strip() for j in range(len(old_norm))] == old_norm
            ]
            if len(hits) == 1:
                i = hits[0]
                matched = "".join(src_lines[i:i + len(old_norm)])
                repl = new + ("\n" if matched.endswith("\n") and not new.endswith("\n") else "")
                return self._write(p, "".join(src_lines[:i]) + repl + "".join(src_lines[i + len(old_norm):]))
        hint = ""
        if n == 0 and old.strip():
            first = old.splitlines()[0].strip()
            lines = text.splitlines()
            close = difflib.get_close_matches(first, [ln.strip() for ln in lines], n=2, cutoff=0.5)
            if close:
                nums = [i + 1 for i, ln in enumerate(lines) if ln.strip() in close][:3]
                hint = f" Closest matching lines in {path}: {nums}."
            gone = outline_mod.missing_symbols(old, text)
            if gone:
                hint += (f" Note: {', '.join(gone)} does not exist anywhere in {path}, so this edit can never match. "
                         f"Call outline(path='{path}') to see the functions that do exist.")
        return f"error: the old text appears {n} times in {path}; it must appear exactly once. " \
               f"Read the file and copy the text exactly, with more surrounding lines.{hint}"

    def replace_lines(self, path: str, start: int, end: int, first_line: str, new: str) -> str:
        p = self.path(path, write=True)
        text = p.read_text()
        lines = text.splitlines(keepends=True)
        try:
            start, end = int(start), int(end)
        except (TypeError, ValueError):
            return "error: start and end must be line numbers."
        if not (1 <= start <= len(lines)) or end < start - 1 or end > len(lines):
            return f"error: {path} has {len(lines)} lines; start={start}, end={end} is out of range."
        want, _ = strip_line_numbers(str(first_line))
        want = want.splitlines()[0].strip() if want.strip() else ""
        have = lines[start - 1].strip()
        if want != have and re.sub(r"^\d+ ", "", want).strip() == have:
            want = have  # copied with its read_file line number
        if want != have and re.fullmatch(r"\d+", want) and int(want) == start and not have:
            want = have  # a blank line copied as its bare read_file line number
        if want != have:
            where = [i + 1 for i, ln in enumerate(lines) if ln.strip() == want][:5] if want else []
            moved = (f" That text is now at line(s) {where}; re-read around there and retry." if where else
                     " Re-read the range with read_file and retry with the current text.")
            return (f"error: nothing written. Line {start} of {path} is {have[:120]!r}, not {want[:120]!r}, so your "
                    f"line numbers are stale.{moved}")
        new, _ = strip_line_numbers(str(new))
        new = _strip_short_numbers(new, start)
        repl = new
        if repl and not repl.endswith("\n") and (end < len(lines) or text.endswith("\n")):
            repl += "\n"
        result = self._write(p, "".join(lines[:start - 1]) + repl + "".join(lines[end:]))
        if not result.startswith(("created", "updated")):
            return result
        added = len(repl.splitlines())
        shift = added - (end - start + 1)
        note = f"\nreplaced lines {start}-{end} with {added} line(s)"
        if added:
            note += f" (now lines {start}-{start + added - 1})"
        if shift and end < len(lines):
            note += f"; lines after {end} moved by {shift:+d}"
        return result + note + "."

    def _content(self, content: str | None) -> tuple[str, str]:
        note = ""
        if content is None:
            if self.stash is None:
                raise TypeError("missing 1 required argument: 'content'")
            content, note = self.stash, "\n(wrote the content kept from your earlier call)"
        self.stash = None
        content, stripped = strip_line_numbers(str(content))
        if stripped:
            note += "\nnote: removed read_file line numbers from the content. Never copy them into files."
        if len(content) > BIG_WRITE:
            note += ("\nnote: that was a very large tool call and took minutes to generate. Next time use "
                     "replace_in_file for changes, or write_file the first ~150 lines and append_file the rest.")
        return content, note

    def write_file(self, path: str, content: str | None = None) -> str:
        p = self.path(path, write=True)
        content, note = self._content(content)
        return self._write(p, content) + note

    def append_file(self, path: str, content: str | None = None) -> str:
        p = self.path(path, write=True)
        content, note = self._content(content)
        old = p.read_text() if p.exists() else ""
        sep = "" if not old or old.endswith("\n") else "\n"
        return self._write(p, old + sep + content) + note

    def run_command(self, command: str, timeout: int | None = None, _ask: bool = False) -> str:
        """Run a shell command after approval. `_ask` forces the approval card (used after a command that ran
        without one, in the write-sandbox, tried to write outside the allowed folders)."""
        orig = command
        tgt = ssh_target(command.strip())
        if tgt and local_identity().is_self(tgt[0]):
            me = local_identity()
            return (f"NOT RUN: {tgt[0]} is this machine ({me.hostname}), so ssh isn't needed. Run the command "
                    f"directly here instead" + (f": {tgt[1]}" if tgt[1] else "."))
        if tgt and tgt[1] and any(h.alias.lower() == tgt[0].lower() for h in ssh_mod.parse_ssh_config()):
            # A configured host has rules (read-only, ask, always-ask for credentials) that a plain ssh would skip.
            return (f"error: [fix-arg] NOT RUN: {tgt[0]} is a host in ~/.ssh/config. Use remote_exec(host="
                    f"{json.dumps(tgt[0])}, command={json.dumps(tgt[1])}) so its rules and approvals apply.")
        command = command.strip()
        bare = self._bare_file(command)
        if bare is not None:
            # Small models sometimes "run" a file path to look at it. That only fails (or, unlisted, waits for
            # an approval nobody expects), so read it instead and say why.
            return (f"error: [fix-arg] NOT RUN: {bare} is a file, not a command. Use read_file to read a file and "
                    f"the edit tools to change it. Here it is via read_file:\n" + self.read_file(bare))
        nested = nested_run_reason(command) if getattr(self, "in_worker", False) else ""
        if nested:
            return "error: [fix-arg] NOT RUN: " + nested
        blocked = self.main_git_guard(command)
        if blocked:
            return "error: [fix-arg] " + blocked
        rewritten = self._inplace_files(command)
        if rewritten:
            # Dec 18, PR 215 review: `sed -i '1,200d' src/mentat/agent.py` deleted the file's first 200 lines
            # with no diff shown and nothing to undo; the run spent its last 25 minutes on the damage.
            return (f"error: [fix-arg] NOT RUN: this rewrites {', '.join(rewritten)} in place, with no diff shown "
                    "and nothing to undo. Use replace_lines or replace_in_file to change project files.")
        marked = self._conflict_marked(command)
        if marked:
            # Dec 18, #212: mentat committed a merge with <<<<<<< / >>>>>>> still in src/mentat/agent.py.
            return (f"error: [fix-arg] NOT RUN: {', '.join(marked)} still has merge conflict markers (lines starting "
                    "<<<<<<< or >>>>>>>). Resolve each conflict, keep both sides' code where both are needed, "
                    "then commit.")
        if pr_mod.is_pr_create(command):
            # The harness writes the PR text: the model's summary and bullets in a fixed template, plus the
            # diff stat, the checks seen in this task and the issues it closes. Walls of text go back once.
            m = re.match(r"mentat \((.+)\) <", self.attribution or "")
            command, _, err = pr_mod.rewrite_gh_create(
                command, self.root, self.checks_seen, self.task_hint,
                f"Generated with mentat · {m.group(1)} · offline" if m else "", lenient=self.pr_rejects > 0)
            if err:
                self.pr_rejects += 1
                return "error: [fix-arg] " + err
        if re.search(r"\bgh\s+pr\s+merge\b", command) and self.undo and self.tests_ok_at != len(self.undo):
            # #208: on PR 207 mentat armed auto-merge, then ran the tests for the first time; they failed and its
            # fix never got pushed. Merging (or arming it) waits for a passing test run after the last edit.
            return ("error: [fix-arg] NOT RUN: run the project's tests first (for example `uv run --group dev "
                    "pytest -q`): no test run has passed since your last edit. Push any fix, then merge.")
        check = pr_mod.check_label(command)
        worktree_note = ""
        if self.use_worktree and self.worktree is None and not _auto_allowed(self.ui, command):
            _, worktree_note = self.ensure_worktree()  # a command may change files: move off the checkout first
        if self.worktree is not None and self.home is not None:
            # A path into the person's checkout, seen before the move, runs in the worktree instead.
            command = re.sub(re.escape(str(self.home)) + r"(?!/\.mentat/worktrees)(?=[/\s'\"]|$)",
                             lambda m: str(self.root), command)
        command = ssh_batch_mode(command)
        uv_cmd = uv_python(command, self.root)
        uv_note = ("\n(mentat ran python as `uv run python`: this is a uv project, so its code and packages "
                   "import without PYTHONPATH.)") if uv_cmd != command else ""
        command = uv_cmd
        if self.attribution:
            command = add_commit_trailer(command, self.attribution)
        self.ui.force_card = _ask
        try:
            approved = self.ui.approve_command(command)
        finally:
            self.ui.force_card = False
        if not approved:
            if self.cancel is not None and self.cancel.is_set():
                return "STOPPED by the person before the command ran. Nothing happened."
            return "NOT RUN: the person declined this command. Nothing happened."
        try:
            limit = max(1, min(int(timeout or 120), MAX_COMMAND_SECONDS))
        except (TypeError, ValueError):
            limit = 120
        chunks: list[str] = []
        try:
            env = command_env(self.access.direnv_env() if self.access else None)
            zones = None if _ask else getattr(self.ui, "sandbox", None)
            argv = sandbox_argv(command, zones, self.root) if zones else None
            proc = subprocess.Popen(
                argv or command, shell=argv is None, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, stdin=subprocess.DEVNULL, bufsize=1, env=env, start_new_session=(os.name != "nt"),
            )
        except OSError as e:
            return f"error: [retry] could not start the command: {e}"
        assert proc.stdout
        lines: queue.Queue = queue.Queue()

        def pump() -> None:  # read on a thread so the deadline holds even when the command prints nothing
            try:
                for ln in proc.stdout:
                    lines.put(ln)
            except (OSError, ValueError):
                pass
            lines.put(None)

        threading.Thread(target=pump, daemon=True).start()
        start = time.monotonic()
        next_beat = start + HEARTBEAT_SECONDS
        beat = getattr(self.ui, "heartbeat", None)
        # A command inside its own timeout isn't a stall, however quiet (#315): the conductor's watchdog reads this.
        self.ui.command_deadline = start + limit
        why = ""
        while True:
            try:
                line = lines.get(timeout=0.25)
            except queue.Empty:
                line = ""
            if line is None:
                break
            if line:
                chunks.append(line)
                stripped = line.rstrip()
                if stripped and len(chunks) <= 40:
                    shown = self.access.mask(stripped) if self.access else stripped
                    self.ui.info("  " + shown[:140])
                elif stripped and len(chunks) <= 5000 and hasattr(self.ui, "tool_output"):
                    self.ui.tool_output((self.access.mask(stripped) if self.access else stripped)[:300])
            now = time.monotonic()
            if self.cancel is not None and self.cancel.is_set():
                why = "stopped"
                break
            if self.retry is not None and self.retry.is_set():
                self.retry.clear()
                why = "retry"
                break
            if now - start > limit:
                why = "timeout"
                break
            if beat and now >= next_beat:
                next_beat = now + HEARTBEAT_SECONDS
                beat({"what": "command", "elapsed": int(now - start), "limit": limit, "lines": len(chunks)})
        self.ui.command_deadline = None
        if why:
            _kill_tree(proc)
        try:
            rc = proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            rc = -9
        if why == "retry":
            tail = "".join(chunks).strip()[-1500:]
            return (f"INTERRUPTED after {int(time.monotonic() - start)} seconds: the step was retried because it "
                    f"made no progress, and mentat killed the command. Don't run it the same way again; try "
                    f"another approach." + (f"\nLast output:\n{tail}" if tail else "\nIt printed nothing."))
        if why == "timeout":
            tail = "".join(chunks).strip()[-2000:]
            return (f"TIMED OUT after {limit} seconds: mentat killed the command and every process it started. "
                    f"It may not have finished. If it is a server or watcher, don't run it in the foreground; "
                    f"if it is just slow, pass a larger timeout." + (f"\nLast output:\n{tail}" if tail else
                                                                     "\nIt printed nothing."))
        out = "".join(chunks).strip()
        if argv and rc != 0 and "Read-only file system" in out:
            # Outside the allowed folders always asks, even when the words of the command looked inside.
            self.ui.info("This command tried to write outside the allowed folders. Asking before running it again.")
            again = self.run_command(orig, timeout, _ask=True)
            return (f"The command tried to write outside the allowed folders, so the sandbox stopped that write "
                    f"(exit code {rc}) and mentat asked the person before running it again.\n"
                    f"First run's output:\n{out[-1500:]}\n\nAfter asking: {again}")
        if len(out) > MAX_TOOL_OUTPUT:  # keep the end: that's where test failures and errors are
            out = "...(earlier output cut)...\n" + out[-MAX_TOOL_OUTPUT:]
        if self.cancel is not None and self.cancel.is_set():
            return f"STOPPED by the person (exit code {rc}). It may not have finished.\n{out}"
        if check:
            self.checks_seen[check] = pr_mod.check_result(f"exit code {rc}\n{out}" if rc == 0 else f"FAILED\n{out}")
            if re.search(r"test", check, re.I):
                self.tests_ok_at = len(self.undo) if rc == 0 else None
        out += warning_note(out)
        out += worktree_note + uv_note
        if rc != 0:
            return f"FAILED (exit code {rc})\n{out}"
        uh = ssh_mod.extract_ssh_user_host(command)
        if uh:
            ssh_mod.remember_ssh_user(uh[1], uh[0])
        return f"exit code 0\n{out}"

    _COMMIT_RX = re.compile(r"(?:^|&&|\|\||;)\s*git\s+(?:-\S+\s+)*commit\b")
    _MARKER_RX = re.compile(r"^(?:<{7}|>{7})(?: |$)", re.M)

    def _conflict_marked(self, command: str) -> list[str]:
        """Files changed since HEAD that still hold conflict markers, when `command` makes a git commit."""
        if not self._COMMIT_RX.search(command):
            return []
        code, out = self._git("diff", "HEAD", "--name-only", "--diff-filter=ACMRU")
        if code != 0:
            return []
        found = []
        for rel in out.splitlines():
            p = self.root / rel
            try:
                if p.is_file() and p.stat().st_size < 2_000_000 and self._MARKER_RX.search(p.read_text(errors="replace")):
                    found.append(rel)
            except OSError:
                continue
        return found

    def _inplace_files(self, command: str) -> list[str]:
        """Project files that `sed -i` or `perl -i` in `command` would rewrite in place."""
        found = []
        for part in re.split(r"&&|\|\||;|\|", command):
            try:
                args = shlex.split(part)
            except ValueError:
                continue
            if not args or os.path.basename(args[0]) not in ("sed", "perl"):
                continue
            if not any(re.fullmatch(r"-[a-zA-Z]*i\S*|--in-place\S*", a) for a in args[1:]):
                continue
            for a in args[1:]:
                if a.startswith("-"):
                    continue
                try:
                    p = self.path(a)
                except (ValueError, PermissionError, OSError):
                    continue
                if p.is_file() and a not in found:
                    found.append(a)
        return found

    def _bare_file(self, command: str) -> str | None:
        """The path when `command` is only a project file that isn't executable, bare or as `bash -c "file"`."""
        m = re.fullmatch(r"(?:(?:/usr)?/bin/)?(?:ba)?sh\s+-c\s+(['\"]?)(.+?)\1", command)
        cand = (m.group(2) if m else command).strip().strip("'\"")
        if not cand or any(ch.isspace() for ch in cand) or any(ch in cand for ch in "|;&<>$`*?"):
            return None
        try:
            p = self.path(cand)
        except (ValueError, PermissionError, OSError):
            return None
        try:
            if p.is_file() and not os.access(p, os.X_OK):
                return cand
        except OSError:
            return None
        return None

    def ask_user(self, question: str) -> str:
        return self.ui.ask(question)

    def _edit_check(self, p: Path) -> "edittx.EditCheck | None":
        """The edit transaction for a file in the project (None when off or the file is outside it)."""
        if not edittx.enabled() or not (self.root in p.parents):
            return None
        if self.edit_check is None or self.edit_check.root != self.root:
            self.edit_check = edittx.EditCheck(self.root, info=self.ui.info)
        return self.edit_check

    def undo_last(self) -> str | None:
        if not self.undo:
            return None
        p, old = self.undo.pop()
        if old is None:
            p.unlink(missing_ok=True)
        else:
            p.write_text(old)
        return self.rel(p)


# ---------- the agent loop ----------

_MAP_LATER = {"tests", "test", "bench", "benchmarks", "scripts", "examples", "docs", "fixtures"}


def repo_map(root: Path, max_files: int = 40, max_chars: int = 3000, max_scan: int = 5000) -> str:
    """Code map with line numbers: per source file its length and its classes/functions (start line),
    methods of classes, and big template regions. Main source first, biggest files first, so the files
    a small model is most likely to get lost in are always on the map. Tests, bench and scripts come last.
    The walk stops after `max_scan` files: started in a home folder it used to read all of it (6 s on odin)."""
    found: list[tuple[int, int, Path]] = []
    scanned = 0
    for dirpath, dirs, files in os.walk(root):
        scanned += len(files)
        if scanned > max_scan:
            break
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        rel_dir = Path(dirpath).relative_to(root).parts
        later = 1 if any(part in _MAP_LATER for part in rel_dir) else 0
        for fname in files:
            p = Path(dirpath) / fname
            if p.suffix.lower() not in (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".go", ".rs"):
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size > 2_000_000:
                continue
            found.append((later, -size, p))
    found.sort()
    entries, total = [], 0
    for later, _, p in found[:max_files]:
        try:
            src = p.read_text(errors="ignore")
            syms, regions = outline_mod.symbols(p.name, src)
        except (OSError, ValueError, RecursionError):
            continue
        n_lines = src.count("\n") + 1
        big = n_lines > outline_mod.BIG_FILE
        parts: list[str] = []
        for s in sorted(syms + regions, key=lambda s: s.start):
            if s.kind == "region":
                parts.append(f"{s.name} {s.start}-{s.end}")
            elif s.depth == 0 and not s.note:
                kids = [k for k in syms if k.depth == 1 and s.end and s.start < k.start <= s.end and not k.note]
                label = f"{'class ' if s.kind == 'class' else ''}{s.name}:{s.start}"
                if kids and (big or len(kids) <= 8):
                    shown = ", ".join(f"{k.name}:{k.start}" for k in kids[:24])
                    more = f", +{len(kids) - 24}" if len(kids) > 24 else ""
                    label += f" [{shown}{more}]"
                parts.append(label)
        rel = p.relative_to(root).as_posix()
        row = f"  {rel} ({n_lines} lines{', BIG' if big else ''}): {', '.join(parts[:30]) or '-'}"
        if total + len(row) > max_chars:
            row = row[:max(0, max_chars - total - 4)] + " ..."
            if len(row) < 60:
                break
        entries.append(row)
        total += len(row) + 1
        if total >= max_chars:
            break
    if not entries:
        return ""
    return ("\nCode map (name:start line). For a BIG file, call outline(path) before reading it, then "
            "read only the range you need. Only edit functions that are on the map or in outline output:\n"
            + "\n".join(entries))


_OWN_SRC = Path(__file__).resolve().parent.parent  # the src/ folder this mentat runs from


def command_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a command mentat runs, minus mentat's own src/ in PYTHONPATH.

    The dev window (F5) and the benchmark start mentat with PYTHONPATH=<checkout>/src. Commands inherit that,
    so `pytest` in a worker's worktree or a benchmark clone imported the harness's mentat instead of the code
    being edited, and mentat chased failures that weren't in its change (Dec 18, issue #10 run)."""
    env = dict(os.environ if base is None else base)
    parts = [x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x]
    keep = [x for x in parts if Path(x).resolve() != _OWN_SRC]
    if len(keep) != len(parts):
        if keep:
            env["PYTHONPATH"] = os.pathsep.join(keep)
        else:
            env.pop("PYTHONPATH", None)
    return env


def project_context(root: Path) -> str:
    """What the model sees about the project up front: its own notes, top files, symbols, and git status."""
    parts = []
    mrules = root / ".mentat" / "rules.md"
    if mrules.is_file():
        parts.append(f"\n.mentat/rules.md:\n{mrules.read_text(errors='replace')[:3000]}")
    for name in ("AGENTS.md", "CLAUDE.md", "README.md"):
        f = root / name
        if f.is_file():
            parts.append(f"\n{name}:\n{f.read_text(errors='replace')[:3000]}")
            break
    for extra_dir in (root / ".kiro" / "steering", root / ".agent" / "rules"):
        if extra_dir.is_dir():
            rel_base = extra_dir.relative_to(root).as_posix()
            for kf in sorted(extra_dir.glob("*.md"))[:3]:
                parts.append(f"\n{rel_base}/{kf.name}:\n{kf.read_text(errors='replace')[:1500]}")
    top = sorted(p.name + ("/" if p.is_dir() else "") for p in root.iterdir()
                 if p.name not in SKIP_DIRS and not p.name.startswith("."))[:60]
    parts.append("\nTop of the project folder: " + ", ".join(top))
    smap = repo_map(root)
    if smap:
        parts.append(smap)
    block = context_mod.model_block(root)
    if block:
        parts.append(block)
    return "\n".join(parts)


def _rules_info(path: Path, label: str, sub: str) -> dict | None:
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return None
    if not text.strip():
        return None
    n = sum(1 for ln in text.splitlines() if re.match(r"\s*(?:[-*]|\d+[.)])\s+\S", ln))
    return {"label": label, "sub": sub, "path": str(path), "rules": n, "tokens": context_mod.tokens(text[:3000])}


def context_reply(agent: "Agent", msg: dict) -> dict:
    """The panel's Context page: apply one change (op) and return the whole pane (src/mentat/context.py)."""
    store = context_mod.Store(agent.ws.root)
    op, err = str(msg.get("op") or "get"), ""
    try:
        if op == "pin":
            store.pin(str(msg.get("path") or ""), msg.get("start"), msg.get("end"))
        elif op == "unpin":
            store.unpin(int(msg.get("index", -1)))
        elif op == "note":
            store.add_note(str(msg.get("text") or ""), by="you")
        elif op == "unnote":
            store.remove_note(int(msg.get("index", -1)))
        elif op == "unsave":
            store.remove_saved(str(msg.get("name") or ""))
        elif op == "save":
            src = Path(str(msg.get("path") or "")).expanduser()
            store.save_item(str(msg.get("name") or src.name), src.read_bytes(), kind=str(msg.get("kind") or ""), by="you")
    except (OSError, ValueError, TypeError) as e:
        err = str(e)
    if op != "get" and not err:
        agent._system()
    rules = [r for r in (_rules_info(agent.ws.root / ".mentat" / "rules.md", ".mentat/rules.md", "This folder"),
                         _rules_info(user_rules_path(), "Your rules", "Every folder")) if r]
    if not any(r["label"] == "Your rules" for r in rules):
        n = sum(1 for ln in DEFAULT_RULES.splitlines() if ln.lstrip().startswith("- "))
        rules.append({"label": "Your rules", "sub": "Built-in", "path": "", "rules": n,
                      "tokens": context_mod.tokens(DEFAULT_RULES)})
    data = store.summary()
    data["rules"] = rules
    data["tokens"] += sum(r["tokens"] for r in rules)
    data["window"] = int(getattr(agent, "context", 0) or 32768)
    return {"type": "context", "op": op, "error": err, "context": data}


def git_status_note(root: Path) -> str:
    """Volatile git status kept out of the system prompt (#83) so the cached prefix stays byte-identical."""
    if not (root / ".git").exists():
        return ""
    try:
        st = subprocess.run(["git", "status", "--short"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        return ("\n\n(Current git status:\n" + st[:1000] + ")") if st else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _is_whitespace_only_diff(root: Path) -> bool:
    """True when a git repo has unstaged edits that vanish under `git diff -w` (#63)."""
    if not (root / ".git").exists():
        return False
    try:
        raw = subprocess.run(["git", "diff"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        if not raw:
            return False
        nowsp = subprocess.run(["git", "diff", "-w"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        return not nowsp
    except (OSError, subprocess.TimeoutExpired):
        return False


def stats_path() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "stats.json"


def _record_historic(model: str, turns: int = 0, tool_calls: int = 0, eval_tokens: int = 0, tok_s: float = 0.0) -> None:
    if os.environ.get("PYTEST_CURRENT_TEST") or str(model).startswith("fake:"):
        return
    p = stats_path()
    try:
        data = json.loads(p.read_text()) if p.is_file() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data["turns"] = int(data.get("turns", 0)) + turns
    data["tool_calls"] = int(data.get("tool_calls", 0)) + tool_calls
    data["total_eval_tokens"] = int(data.get("total_eval_tokens", 0)) + eval_tokens
    data["peak_tok_s"] = max(float(data.get("peak_tok_s", 0.0)), tok_s)
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    if model and (turns or eval_tokens):
        m = models.get(model) if isinstance(models.get(model), dict) else {}
        m["turns"] = int(m.get("turns", 0)) + turns
        m["eval_tokens"] = int(m.get("eval_tokens", 0)) + eval_tokens
        m["peak_tok_s"] = max(float(m.get("peak_tok_s", 0.0)), tok_s)
        models[model] = m
    data["models"] = models
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2))
    except OSError:
        pass


WORKER_LOGS_KEEP = 20


def worker_log_dir(session_file: Path | None) -> Path | None:
    """Where orchestrator-mode worker transcripts go: next to the chat's session file (#69)."""
    return session_file.parent / f"{session_file.stem}.workers" if session_file else None


def latest_worker_log(log_dir: Path | None) -> Path | None:
    if not log_dir or not log_dir.is_dir():
        return None
    logs = sorted(log_dir.glob("*.json"))
    return logs[-1] if logs else None


def save_worker_log(log_dir: Path | None, worker, brief: str, summary: str, keep: int = WORKER_LOGS_KEEP) -> Path | None:
    """Write one worker run (messages, tool calls and results, trimmed) so a failed run can be traced.
    Keeps the newest `keep` files. Never raises: a log that can't be written must not break the run."""
    if not log_dir:
        return None
    try:
        msgs = []
        for m in list(getattr(worker, "messages", []) or []):
            entry = {k: v for k, v in m.items() if k not in ("images",)}
            if m.get("images"):
                entry["images"] = f"[{len(m['images'])} image(s) not saved]"
            if isinstance(entry.get("content"), str) and len(entry["content"]) > 6000:
                entry["content"] = entry["content"][:6000] + f"\n...(cut, {len(m['content'])} chars)"
            msgs.append(entry)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        data = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "model": getattr(worker, "model", ""),
                "brief": brief, "summary": summary, "cancelled": bool(getattr(worker, "was_cancelled", False)),
                "actions": list(getattr(worker, "actions", []) or []),
                "timeline": list(getattr(worker, "timeline", []) or []), "messages": msgs}
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / f"{stamp}.json"
        n = 1
        while path.exists():
            n += 1
            path = log_dir / f"{stamp}-{n}.json"
        path.write_text(json.dumps(data, indent=1, default=str))
        for old in sorted(log_dir.glob("*.json"))[:-keep]:
            old.unlink(missing_ok=True)
        return path
    except (OSError, TypeError, ValueError):
        return None


def session_path(root: Path) -> Path:
    key = hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:16]
    return Path.home() / ".local" / "share" / "mentat" / "sessions" / f"{key}.json"



class _ContextExceeded(RuntimeError):
    """Ollama refused the request as longer than num_ctx (we send truncate=false, so it can't drop silently)."""


# Ollama: "the input length exceeds the context length"; llama-server: "the request exceeds the available context size"
_CTX_ERR_RX = re.compile(r"exceeds? (the )?[\w ]{0,20}context|context (length|size|window)", re.I)


def _context_exceeded(err: object) -> bool:
    return bool(_CTX_ERR_RX.search(str(err)))


def _log_overflow(line: str) -> None:
    """Keep a record of every suspected overflow: it should never happen, so each one is a bug to look at."""
    try:
        p = Path.home() / ".local" / "share" / "mentat" / "context-overflow.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + line + "\n")
    except OSError:
        pass


def compact_at() -> float:
    """Share of the context window that triggers auto-compaction: MENTAT_COMPACT_AT (0.3-0.95), default 0.85.
    A bench knob (bench/selfhost/run.py --compact-at): small models may do better compacting earlier."""
    try:
        v = float(os.environ.get("MENTAT_COMPACT_AT", "") or 0.85)
    except ValueError:
        return 0.85
    return min(max(v, 0.3), 0.95)

class Agent:
    def __init__(self, root: Path, model: str, ui: TerminalUI, context: int = 32768,
                   plan: bool = False, sysops: bool = False, profile: str = "coder",
                   session_file: Path | None = None, enable_mcp: bool = True,
                   read_dirs: list[str] | None = None, incognito: bool = False, attribution: bool = True,
                   auto_checks: bool = True, reviewer: str = "auto"):
        self.ws = Workspace(root.resolve(), ui)
        self.ws.on_reroot = lambda: self._system() if getattr(self, "messages", None) else None
        self.attribution = attribution
        if attribution:
            self.ws.attribution = f"mentat ({model}) <mentat@local>"
        self.access = access_mod.Access(self.ws.root, extra_read=read_dirs)
        self.ws.access = self.access
        ui.access = self.access
        # Sync ui.allow with ui.access.allowed_commands
        for cmd in ui.access.allowed_commands:
            if cmd not in ui.allow:
                ui.allow.append(cmd)
        self.model, self.ui, self.context, self.plan = model, ui, hardware.max_ctx(context), plan
        self.profile = "sysops" if sysops else (profile if profile in PROFILES else "coder")
        self.sysops = self.profile == "sysops"
        self.session_file = session_file
        self.mcp = mcp.MCPHub(self.ws.root, approve=self._approve_mcp) if enable_mcp else None
        ident = local_identity()
        self.ssh = ssh_mod.SSHManager(local_hosts=ident.names | ident.addrs)
        if callable(getattr(ui, "emit", None)) and not getattr(ui, "_ssh_activity_on", False):
            # The Hosts view shows what runs over ssh right now, and a notice when a long job ends.
            ui._ssh_activity_on = True
            ssh_mod.ACTIVITY.listen(lambda active, seq, ui=ui: ui.emit({"type": "ssh_activity", "active": active, "seq": seq}))
            ssh_mod.ACTIVITY.on_job_end = lambda job, st, ui=ui: ui.emit(
                {"type": "ssh_job_end", "host": job["host"], "what": job["what"], "state": st["state"], "exit": st["exit"]})
        self._mcp_announced = False
        self.last_prompt_tokens = 0
        self.stats = {
            "turns": 0, "tool_calls": 0, "last_tok_s": 0.0,
            "last_prefill_s": 0.0, "last_eval_tokens": 0, "total_eval_tokens": 0,
            "tok_s_history": [],
        }
        self.messages: list[dict] = []
        self.checkpoints: list[tuple[int, int]] = []
        self.cancel = threading.Event()  # Stop: end the current run, keep the conversation
        self.retry = threading.Event()   # re-send the current model request
        self.ws.cancel = self.cancel
        self.ws.retry = self.retry
        self.busy = False
        self.quiet = False               # set during mid-run compaction: don't stream the summary as a reply
        self.owns_cancel = True          # False when an orchestrator shares its Stop event and clears it itself
        self.was_cancelled = False
        self.actions: list[dict] = []    # what the last run actually did (from tool results)
        self.timeline: list[dict] = []   # #138: when each tool call ended (s since run start) and how long it ran
        self._t0 = time.monotonic()
        self.steer: list[dict] = []      # messages typed while a run is going, delivered at the next step
        self.steer_lock = threading.Lock()
        self.steer_spill = None          # callable(item): where steer messages go when no run is going
        # Tasks queued for this agent that haven't started: a steer typed in that gap joins the coming run
        # instead of becoming a second one (#282). The JSON reader counts them up, run() counts one down.
        self.runs_pending = 0
        self.claims_pending = False      # the next run() is one of those counted tasks
        self.next_mid: str | None = None  # the panel's id for the next task's message (edit a sent message)
        self.incognito = incognito
        self.work_plan: plan_mod.Plan | None = None   # accepted plan for the current run (#68)
        self.check_steps: list[str] = []  # the worker's own step list (checklist tool), shown in the panel
        self.preset_plan: plan_mod.Plan | None = None # set by the orchestrator for step workers
        self.step: int | None = None                  # step number this worker does, in step-by-step mode
        self.stepwise = False                         # orchestrator workers: big plans run one step per worker
        self.auto_checks = auto_checks                # run the project's checks after edits, repair failures (#75)
        self.reviewer = reviewer                      # cross-family review of the diff, once per task (#76)
        self.history_days = 0                         # auto-delete history older than this many days (0 = keep)
        # Small-context switches, default off (MENTAT_WORKING_MEMORY=1 / MENTAT_CODE_MAP=1, or --working-memory /
        # --code-map): distil tool output into facts and rebuild instead of trimming; a find_symbol index.
        self.working_memory = memory_mod.enabled()
        self.code_map = codemap_mod.enabled()
        self.codemap = codemap_mod.CodeMap(self.ws.root) if self.code_map else None
        self.wm: memory_mod.WorkingMemory | None = None
        self.test_first: switches.TestFirst | None = None  # MENTAT_TEST_FIRST, set per task in _run
        self._task_idx = 0
        self.ctx_cal = ctxguard.Calibration()  # chars per token, learned from Ollama's prompt_eval_count
        self.reset(clear_saved=False)

    def _history_dir(self) -> Path | None:
        if not self.session_file:
            return None
        return self.session_file.parent / f"{self.session_file.stem}.history"

    def archive_session(self) -> str | None:
        if self.incognito:
            return None
        hdir = self._history_dir()
        if not hdir:
            return None
        users = [m.get("content", "") for m in self.messages[1:] if m.get("role") == "user" and m.get("content")]
        if not users:
            return None
        hdir.mkdir(parents=True, exist_ok=True)
        ts = time.time()
        ms = int(ts * 1000)
        while (hdir / f"{ms}.json").exists():  # two chats filed in the same millisecond
            ms += 1
        sid = str(ms)
        title = " ".join(str(users[0]).split())[:80] or "Untitled chat"
        payload = {"id": sid, "ts": int(ts), "title": title, "messages": self.messages[1:]}
        (hdir / f"{sid}.json").write_text(json.dumps(payload))
        files = sorted(hdir.glob("*.json"), reverse=True)
        for old in files[20:]:
            old.unlink(missing_ok=True)
        return sid

    def set_incognito(self, on: bool) -> bool:
        """Start or leave an incognito chat. Going in files the current chat in history (like New chat)
        and starts a blank one that is never saved. Leaving drops the incognito chat. Returns True if it changed."""
        on = bool(on)
        if on == self.incognito:
            return False
        if on:
            self.reset()            # archive the normal chat, delete its session file
            self.incognito = True
        else:
            self.reset()            # incognito: nothing archived, nothing on disk to delete
            self.incognito = False
        return True

    def _safe_sid(self, session_id: str) -> bool:
        return bool(session_id) and session_id.isdigit()

    def delete_sessions(self, session_ids: list[str]) -> int:
        """Delete chats from history by id. Returns how many were removed."""
        hdir = self._history_dir()
        if not hdir:
            return 0
        n = 0
        for sid in session_ids:
            sid = str(sid)
            if not self._safe_sid(sid):
                continue
            f = hdir / f"{sid}.json"
            if f.is_file():
                f.unlink(missing_ok=True)
                n += 1
        return n

    def prune_history(self, days: int | None = None) -> int:
        """Delete history chats older than `days` (default self.history_days; 0 keeps all)."""
        days = self.history_days if days is None else days
        hdir = self._history_dir()
        if not days or days <= 0 or not hdir or not hdir.is_dir():
            return 0
        cutoff_ms = (time.time() - days * 86400) * 1000
        n = 0
        for f in hdir.glob("*.json"):
            if f.stem.isdigit() and int(f.stem) < cutoff_ms:
                f.unlink(missing_ok=True)
                n += 1
        return n

    def list_sessions(self) -> list[dict]:
        hdir = self._history_dir()
        if not hdir or not hdir.is_dir():
            return []
        self.prune_history()
        out: list[dict] = []
        for f in sorted(hdir.glob("*.json"), reverse=True)[:20]:
            try:
                data = json.loads(f.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            msgs = data.get("messages") if isinstance(data, dict) else None
            if not isinstance(msgs, list) or not msgs:
                continue
            turns = sum(1 for m in msgs if isinstance(m, dict) and m.get("role") == "user")
            out.append({
                "id": str(data.get("id") or f.stem),
                "ts": int(data.get("ts") or 0),
                "title": str(data.get("title") or "Untitled chat"),
                "turns": turns,
            })
        return out

    def clear_history(self) -> None:
        """Delete every past chat of this workspace and its worker transcripts (the live chat stays)."""
        wdir = worker_log_dir(self.session_file)
        for hdir in (self._history_dir(), wdir):
            if not hdir or not hdir.is_dir():
                continue
            for f in hdir.glob("*"):
                try:
                    if f.is_file():
                        f.unlink(missing_ok=True)
                    elif f.is_dir():
                        import shutil
                        shutil.rmtree(f, missing_ok=True)
                except Exception:
                    pass

    def load_history_session(self, session_id: str) -> list[dict] | None:
        hdir = self._history_dir()
        if not hdir or not session_id or "/" in session_id or "\\" in session_id or ".." in session_id:
            return None
        path = hdir / f"{session_id}.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        msgs = data.get("messages") if isinstance(data, dict) else None
        if not isinstance(msgs, list) or not msgs:
            return None
        self.archive_session()
        raw_msgs = [m for m in msgs if isinstance(m, dict) and "role" in m]
        self.messages = [self.messages[0]] + self._rehydrate_messages(raw_msgs)
        self.checkpoints = []
        self.save_session()
        path.unlink(missing_ok=True)
        return self._visible_messages()

    def reset(self, clear_saved: bool = True) -> None:
        if clear_saved:
            self.archive_session()
        self.messages = [{"role": "system", "content": ""}]
        self.checkpoints = []
        if clear_saved and hasattr(self.ui, "chat_rules"):
            self.ui.chat_rules.clear()
        self._system()
        if clear_saved and self.session_file and self.session_file.exists():
            self.session_file.unlink(missing_ok=True)

    _IMAGE_CACHE_MAX_BYTES = 50 * 1024 * 1024

    def _images_dir(self) -> Path | None:
        return (self.session_file.parent / "images") if self.session_file else None

    def _prune_image_cache(self, img_dir: Path) -> None:
        try:
            files = sorted(
                (p for p in img_dir.iterdir() if p.is_file()),
                key=lambda p: p.stat().st_mtime,
            )
            total = sum(p.stat().st_size for p in files)
            while files and total > self._IMAGE_CACHE_MAX_BYTES:
                victim = files.pop(0)
                try:
                    total -= victim.stat().st_size
                    victim.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def _dehydrate_messages(self, msgs: list[dict]) -> list[dict]:
        img_dir = self._images_dir()
        if not img_dir:
            return msgs
        out: list[dict] = []
        wrote = False
        for m in msgs:
            imgs = m.get("images")
            if not isinstance(imgs, list) or not imgs:
                out.append(m)
                continue
            refs: list[str] = []
            img_dir.mkdir(parents=True, exist_ok=True)
            for b64 in imgs:
                if not isinstance(b64, str) or not b64:
                    continue
                if b64.startswith("file:"):
                    refs.append(b64)
                    continue
                try:
                    raw = base64.b64decode(b64)
                except Exception:
                    continue
                digest = hashlib.sha256(raw).hexdigest()[:16]
                target = img_dir / f"{digest}.img"
                if not target.is_file():
                    target.write_bytes(raw)
                    wrote = True
                refs.append(f"file:{digest}.img")
            copy = dict(m)
            if refs:
                copy["images"] = refs
            else:
                copy.pop("images", None)
            out.append(copy)
        if wrote:
            self._prune_image_cache(img_dir)
        return out

    def _rehydrate_messages(self, msgs: list[dict]) -> list[dict]:
        img_dir = self._images_dir()
        out: list[dict] = []
        for m in msgs:
            imgs = m.get("images")
            if not isinstance(imgs, list) or not imgs:
                out.append(m)
                continue
            loaded: list[str] = []
            for ref in imgs:
                if not isinstance(ref, str) or not ref:
                    continue
                if ref.startswith("file:"):
                    name = ref[5:]
                    if img_dir and "/" not in name and "\\" not in name and ".." not in name:
                        p = img_dir / name
                        if p.is_file():
                            try:
                                loaded.append(base64.b64encode(p.read_bytes()).decode("ascii"))
                            except OSError:
                                pass
                else:
                    loaded.append(ref)
            copy = dict(m)
            if loaded:
                copy["images"] = loaded
            else:
                copy.pop("images", None)
            out.append(copy)
        return out

    def _visible_messages(self) -> list[dict]:
        visible: list[dict] = []
        for m in self.messages[1:]:
            if m.get("role") in ("user", "assistant") and m.get("content") and not str(
                m.get("content", "")
            ).startswith("(Automatic note from mentat"):
                entry: dict = {"role": m["role"], "content": m["content"]}
                if m.get("images"):
                    entry["images"] = m["images"]
                if m.get("reaction"):
                    entry["reaction"] = m["reaction"]
                if m.get("mid"):
                    entry["mid"] = m["mid"]  # the panel's id for the bubble, so it can be edited later
                for k in ("re", "re_ask"):
                    if m.get(k):
                        entry[k] = m[k]
                visible.append(entry)
        return visible

    def _wait_for_ollama(self, err: BaseException) -> None:
        """Ollama dropped mid-run: wait for it (it restarts under systemd, or reloads an evicted model),
        then redo the same step. Edits so far stay on disk. Stop still works while waiting."""
        self.ui.info(f"(lost the connection to Ollama: {str(err)[:120]}. Waiting up to "
                     f"{OLLAMA_WAIT_SECONDS // 60} min for it to come back, then redoing this step)")
        start = time.monotonic()
        beat = getattr(self.ui, "heartbeat", None)
        next_beat = start
        while time.monotonic() - start < OLLAMA_WAIT_SECONDS:
            if self.cancel.is_set():
                raise Cancelled()
            if ollama.running():
                self.ui.info("(Ollama is back; redoing the step)")
                return
            if beat and time.monotonic() >= next_beat:
                next_beat = time.monotonic() + HEARTBEAT_SECONDS
                beat({"what": "ollama", "elapsed": int(time.monotonic() - start)})
            self.cancel.wait(min(2.0, OLLAMA_WAIT_SECONDS / 10))
        raise RuntimeError(f"Ollama did not come back within {OLLAMA_WAIT_SECONDS} s ({err}). "
                           "Edits made so far are kept; start Ollama and say 'continue'.")

    # ---- in-flight marker: lets a restarted mentat say which task was cut off (crash, kill, window reload)
    def _inflight_file(self) -> Path | None:
        if not self.session_file or self.incognito:
            return None
        return self.session_file.with_suffix(".inflight.json")

    def mark_inflight(self, task: str) -> None:
        f = self._inflight_file()
        if f is None:
            return
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"task": task[:2000], "started": time.time()}))
        except OSError:
            pass

    def clear_inflight(self) -> None:
        f = self._inflight_file()
        if f is not None:
            f.unlink(missing_ok=True)

    def recover_inflight(self) -> str | None:
        """After a restart: if the last task never finished, note it in the chat (so 'continue' has the
        context) and return the note. Edits stay on disk; git status shows what changed."""
        f = self._inflight_file()
        if f is None or not f.is_file():
            return None
        try:
            info = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            info = {}
        f.unlink(missing_ok=True)
        task = str(info.get("task") or "the last task").strip()
        when = time.strftime("%H:%M", time.localtime(float(info.get("started") or time.time())))
        try:
            st = subprocess.run(["git", "status", "--short"], cwd=self.ws.root, capture_output=True,
                                text=True, timeout=5).stdout.rstrip("\n")
        except (OSError, subprocess.SubprocessError):
            st = ""
        changed = ", ".join(line[3:] for line in st.splitlines()[:12] if line.strip()) or "none that git sees"
        note = (f"(mentat restarted while working on: \"{task[:200]}\" (started {when}), so that task did not "
                f"finish. Edits already made are kept on disk. Changed files: {changed}. "
                "Say \"continue\" to pick it up from here.)")
        if not self.messages or self.messages[-1].get("role") != "user" or \
                str(self.messages[-1].get("content") or "").strip() != task:
            self.messages.append({"role": "user", "content": task})
        self.messages.append({"role": "assistant", "content": note})
        self.save_session()
        return note

    def save_session(self) -> None:
        if not self.session_file or self.incognito:
            return
        self.session_file.parent.mkdir(parents=True, exist_ok=True)
        self.session_file.write_text(json.dumps(self._dehydrate_messages(self.messages[1:])))


    def load_session(self) -> int:
        if not self.session_file or not self.session_file.is_file():
            return 0
        try:
            saved = json.loads(self.session_file.read_text())
        except (OSError, json.JSONDecodeError):
            return 0
        if not isinstance(saved, list) or not saved:
            return 0
        raw_msgs = [m for m in saved if isinstance(m, dict) and "role" in m]
        self.messages = [self.messages[0]] + self._rehydrate_messages(raw_msgs)
        return len(self.messages) - 1

    def _system(self) -> None:
        if not hasattr(self, "role_note"):
            self.role_note = ""  # WORKER_ROLE for an orchestrator's worker
        mode = (PLAN_MODE if self.plan else "") + PROFILES.get(self.profile, "") + \
            (CODEMAP_HINT if getattr(self, "code_map", False) else "")
        worm = getattr(getattr(getattr(self, "ws", None), "ui", None), "worm", None)
        if worm:
            mode += WORM_MODE.format(folders=", ".join(str(z) for z in worm))
        self.messages[0]["content"] = SYSTEM.format(root=self.ws.root, mode=mode,
                                                    host=os.uname().nodename if hasattr(os, "uname") else "this PC",
                                                    os_name=_os_name(), identity=local_identity().describe() + ssh_mod.format_ssh_users(),
                                                    rules=engineering_rules(), version_note=version_mod.version_note(),
                                                    attribution=pr_mod.PR_HINT + (" Your git commits get a Co-Authored-By "
                                                                                  "trailer added automatically."
                                                                                  if self.attribution else ""),
                                                    context=project_context(self.ws.root))
        if self.role_note:
            self.messages[0]["content"] = self.role_note + "\n" + self.messages[0]["content"]

    def context_tool(self, name: str, args: dict) -> str:
        """The Context pane's model tools: note, save_item, read_saved (src/mentat/context.py)."""
        store = context_mod.Store(self.ws.root)
        if name == "read_saved":
            return store.read_saved(str(args.get("file") or args.get("name") or ""))
        if self.incognito:
            return "not saved: this is a ghost chat, nothing is kept"
        try:
            if name == "note":
                item = store.add_note(str(args.get("text") or ""), by="mentat")
                msg = f"noted: {item['text']}"
            else:
                item = store.save_item(str(args.get("file") or args.get("name") or "item"), str(args.get("content") or ""),
                                       kind=str(args.get("kind") or ""), by="mentat")
                msg = f"saved {item['name']} ({item['kind']}) to the Context pane"
        except (OSError, ValueError) as e:
            return f"error: {e}"
        if isinstance(self.ui, JsonUI):
            self.ui.emit({"type": "context_changed"})
        return msg

    def set_profile(self, profile: str) -> bool:
        if profile not in PROFILES:
            return False
        self.profile = profile
        self.sysops = profile == "sysops"
        self._system()
        return True

    def set_plan(self, plan: bool) -> None:
        self.plan = plan
        self._system()

    def _approve_mcp(self, name: str, description: str) -> bool:
        return self.ui.approve_command(f"start MCP server '{name}' (asked once): {description}")

    def _remote(self, name: str, args: dict) -> str:
        """remote_read / remote_write / remote_exec through the host's rules (Hosts view) and the person's cards:
        credentials and dangerous commands ask every time, read-only hosts refuse writes."""
        host = str(args.get("host") or "").strip()
        self.ssh.prompt = self.ui.ssh_prompt  # host-key, password and sudo prompts become cards
        if name == "remote_job_status":
            if self.ssh.host(host) is None:
                return f"NOT RUN: {host!r} isn't a host in ~/.ssh/config."
            try:
                st = self.ssh.job_status(host, str(args.get("job") or "").strip(), int(args.get("lines") or 40))
            except ValueError as e:
                return f"error: [fix-arg] {e}"
            except OSError as e:
                return f"error: [retry] {e}"
            head = {"running": "running", "gone": "gone (not running and no exit code: the host may have rebooted)",
                    "done": f"done, exit code {st['exit']}"}[st["state"]]
            return f"job {args.get('job')} on {host}: {head}\n{st['output'] or '(no output yet)'}"
        action = {"remote_read": "read", "remote_write": "write", "remote_exec": "exec", "remote_job_start": "exec"}[name]
        text = str(args.get("command") if action == "exec" else args.get("path") or "")
        if not host or not text.strip():
            return f"error: [fix-arg] {name} needs host and {'command' if action == 'exec' else 'path'}"
        d = self.ssh.decide(host, action, text)
        if d["action"] == "refuse":
            return f"NOT RUN: {d['why']}"
        if self.plan and action == "exec" and not ssh_mod.is_read_only(text):
            return ("NOT RUN: Ask mode only runs remote commands that look (status, logs, ls, cat). "
                    "Say what you would run and ask the person to switch to Edit mode.")
        if d["action"] == "ask":
            card = text if action == "exec" else f"{'read' if action == 'read' else 'write'} {text}"
            approved, scope = self.ui.approve_remote(host, card, d.get("remember") or {})
            if not approved:
                if self.cancel.is_set():
                    return "STOPPED by the person before it ran. Nothing happened."
                return f"NOT RUN: the person declined {name} on {host}. Nothing happened."
            note = self.ssh.remember_rule(host, scope, (d.get("remember") or {}).get("project")) if scope else ""
            if note:
                self.ui.info(note)
        try:
            if action == "read":
                return self.ssh.remote_read(host, text, int(args.get("start") or 1), int(args.get("end") or 200))
            if action == "write":
                return self.ssh.remote_write(host, text, str(args.get("content") or ""))
            self.ui.info(f"{host}$ {text}") if d["action"] == "run" else None
            if name == "remote_job_start":
                job = self.ssh.job_start(host, text)
                return f"started job {job} on {host} in tmux. Check it with remote_job_status(host, job=\"{job}\")."
            return self.ssh.remote_exec(host, text, int(args.get("timeout") or 60))
        except ValueError as e:
            return f"error: [fix-arg] {e}"
        except OSError as e:
            return f"error: [retry] {e}"

    def ssh_task_note(self, task: str) -> str:
        """A task that names an SSH host gets a line saying so; without it gemma ran local commands (Dec 18)."""
        try:
            return ssh_mod.hosts_task_note(ssh_mod.hosts_named_in(task, [h.alias for h in self.ssh.list_hosts()]))
        except Exception:
            return ""

    def tools(self) -> list[dict]:
        extra = self.mcp.load() if (self.mcp and not self.plan) else []
        if self.mcp and not self.plan and not self._mcp_announced:
            self._mcp_announced = True
            note = self.mcp.summary()
            if note:
                self.ui.info(note)
        ssh_tools = (SSH_READ_TOOLS + ([] if self.plan else SSH_WRITE_TOOLS)) if self.ssh.list_hosts() else []
        return READ_TOOLS + ([] if self.plan else WRITE_TOOLS + [PLAN_TOOL]) + ssh_tools + extra + [CHECKLIST_TOOL, SPECIALIST_TOOL, PREVIEW_TOOL, ASK_TOOL] + \
            ([] if (self.plan or self.incognito) else [NOTE_TOOL, SAVE_TOOL]) + [READ_SAVED_TOOL] + \
            ([CODEMAP_TOOL] if self.code_map else []) + ([GPU_TOOL] if gpuqueue.available() else []) + \
            ([switches.SET_CHECK_TOOL] if (self.test_first is not None and not self.plan) else [])

    def trim(self) -> None:
        """Chunked masking of old tool output (#85): only mask when over 75% budget, and drop to 55%
        in one chunk so the KV-cached prefix isn't invalidated on every single turn."""
        high = int(self.context * 0.75) * 3  # ~3 characters per token, conservatively
        size = sum(len(json.dumps(m)) for m in self.messages)
        if size <= high:
            return
        if self.working_memory and self.wm is not None and 0 < self._task_idx < len(self.messages) - 1:
            # Rebuild instead of trimming: prefix (system, history, task) untouched, then one working-memory note
            # with every fact learned so far, then the last few steps verbatim.
            steps = getattr(self, "check_steps", []) or []
            plan = self.work_plan.text() if self.work_plan is not None else ""
            if plan and self.step is not None:
                plan = f"you are doing step {self.step} of this plan\n{plan}"
            prog = ("your checklist: " + "; ".join(steps)) if steps else ""
            note = self.wm.note(str(self.messages[self._task_idx].get("content") or ""), plan, prog)
            before = len(self.messages)
            self.messages = memory_mod.rebuild(self.messages, self._task_idx, note)
            self.ui.info(f"(working memory: folded {before - len(self.messages) + 1} old messages into "
                         f"{len(self.wm.facts)} facts)")
            size = sum(len(json.dumps(m)) for m in self.messages)
            if size <= high:
                return
        target = int(self.context * 0.55) * 3
        for m in self.messages[1:-6]:
            if size <= target:
                break
            if m.get("role") == "tool" and len(m["content"]) > 200:
                first_line = m["content"].splitlines()[0][:80]
                fact = self.wm.by_msg.get(id(m), "") if self.wm is not None else ""
                if not fact and m.get("tool_name") == "read_file":
                    fact = churn.skeleton(m["content"])  # #160: remember which lines it was and what they held
                replacement = (f"{first_line}\n(old output removed to save space; it showed: {fact})" if fact
                               else f"{first_line}\n(old output removed to save space)")
                size -= len(m["content"]) - len(replacement)
                m["content"] = replacement

    def chat(self) -> dict:
        """One streamed reply from the model: text shown as it arrives, tool calls collected.
        While self.quiet is set the text isn't shown (compaction summaries are bookkeeping, not an answer)."""
        for attempt in range(3):
            try:
                return self._chat_once()
            except _ContextExceeded as e:
                # Our estimate was too low for this text: count more tokens per character and fit again.
                if attempt == 2:
                    raise ctxguard.ContextOverflow(str(e)) from None
                # llama-server says how many tokens it was: "request (87977 tokens) exceeds the available context
                # size". Calibrate on that exact count (measured on odin: number-dense text is ~1.9 chars/token).
                m = re.search(r"\((\d+) tokens\)", str(e))
                if m and getattr(self, "_sent_chars", 0):
                    self.ctx_cal.observe(self._sent_chars, int(m.group(1)))
                else:
                    self.ctx_cal.cpt = max(ctxguard.MIN_CHARS_PER_TOKEN, self.ctx_cal.cpt * 0.8)
                self.ui.info("(the request was too long for the context window; shortening it and asking again)")
        raise AssertionError("unreachable")

    def fit_context(self, tools: list | None = None) -> None:
        """The hard guard before every request (ctxguard): never let Ollama drop the system prompt or the task."""
        task = self.messages[self._task_idx] if 0 < self._task_idx < len(self.messages) else None
        done = ctxguard.fit(self.messages, self.context, tools, protect={self._task_idx} if task else set(),
                            cal=self.ctx_cal)
        if task is not None:  # old messages may have been removed: find the task again
            self._task_idx = next(i for i, m in enumerate(self.messages) if m is task)
        if done:
            self.ui.info("(fitting the context window: " + ", ".join(done) + ")")

    def _chat_once(self) -> dict:
        quiet = self.quiet
        note = ollama.check_gate()
        if note:
            self.ui.info(note)
        tools = self.tools()
        self.fit_context(tools)
        sent_chars = self._sent_chars = ctxguard.prompt_chars(self.messages, tools)
        sent_est = ctxguard.estimate(self.messages, tools, self.ctx_cal)
        body = json.dumps({"model": self.model, "messages": self.messages, "tools": tools,
                           "stream": True, "options": ollama.chat_options(self.context),
                           **ctxguard.NO_SILENT_LOSS}).encode()
        url = urllib.parse.urlparse(local_only(ollama.API + "/api/chat"))
        conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=hardware.wait(900))
        lines: queue.Queue = queue.Queue()
        socks: list = []

        def pump() -> None:
            try:
                conn.request("POST", url.path, body=body, headers={"Content-Type": "application/json"})
                socks.append(conn.sock)  # getresponse() may hand the socket to the response object
                resp = conn.getresponse()
                if resp.status != 200:
                    raise RuntimeError(f"Ollama returned HTTP {resp.status}: {resp.read()[:300]!r}")
                for raw in resp:
                    if raw.strip():
                        lines.put(("line", raw))
                lines.put(("end", None))
            except Exception as e:  # noqa: BLE001 - handed to the main thread
                lines.put(("err", e))

        def abort() -> None:
            for sk in socks or [conn.sock]:
                try:
                    if sk:
                        sk.shutdown(socket.SHUT_RDWR)  # Ollama stops generating when the client goes away
                except OSError:
                    pass
            conn.close()

        prog = Progress(self, self.last_prompt_tokens or sum(len(json.dumps(m)) for m in self.messages) // 3)
        threading.Thread(target=pump, daemon=True).start()
        content, thinking, calls, thought, done_reason = "", "", [], False, ""
        finished = False  # Ollama's last chunk says done; a stream that just stops means it went away
        while True:
            if self.cancel.is_set() or self.retry.is_set():
                abort()
                if self.cancel.is_set():
                    raise Cancelled()
                self.retry.clear()
                raise RetryStep()
            try:
                kind, val = lines.get(timeout=0.25)
            except queue.Empty:
                prog.tick()
                continue
            if kind == "err":
                if _context_exceeded(val):
                    raise _ContextExceeded(str(val))
                if isinstance(val, (OSError, RuntimeError)):
                    raise val
                raise RuntimeError(str(val))
            if kind == "end":
                if not finished:
                    raise ConnectionResetError("Ollama closed the stream before the reply finished")
                break
            chunk = json.loads(val)
            if chunk.get("error"):
                if _context_exceeded(chunk["error"]):
                    raise _ContextExceeded(str(chunk["error"]))
                raise RuntimeError(chunk["error"])
            if chunk.get("done"):
                finished = True
                done_reason = str(chunk.get("done_reason") or "")
                if chunk.get("prompt_eval_count"):
                    self.last_prompt_tokens = int(chunk["prompt_eval_count"])
                    self.ctx_cal.observe(sent_chars, self.last_prompt_tokens)
                    warn = ctxguard.check_counts(sent_est, self.last_prompt_tokens,
                                                 int(chunk.get("eval_count") or 0), self.context, done_reason)
                    if warn:
                        self.ui.info(warn)
                        _log_overflow(warn)
                    if isinstance(self.ui, JsonUI):
                        self.ui.emit({"type": "usage", "prompt_tokens": self.last_prompt_tokens,
                                      "context": self.context})
                ev_cnt = int(chunk.get("eval_count") or 0)
                ev_ns = int(chunk.get("eval_duration") or 0)
                pf_ns = int(chunk.get("prompt_eval_duration") or 0)
                tok_s = round(ev_cnt / (ev_ns / 1e9), 1) if (ev_cnt > 0 and ev_ns > 0) else 0.0
                if ev_cnt > 0 and ev_ns > 0:
                    self.stats["last_tok_s"] = tok_s
                    self.stats["last_eval_tokens"] = ev_cnt
                    self.stats["total_eval_tokens"] += ev_cnt
                    hist_arr = self.stats["tok_s_history"]
                    hist_arr.append(tok_s)
                    if len(hist_arr) > 12:
                        del hist_arr[:-12]
                    _record_historic(self.model, eval_tokens=ev_cnt, tok_s=tok_s)
                if pf_ns > 0:
                    self.stats["last_prefill_s"] = round(pf_ns / 1e9, 2)
            msg = chunk.get("message") or {}
            if msg.get("thinking"):
                thinking += msg["thinking"]
                if not quiet:
                    self.ui.think(msg["thinking"])
                thought = True
                prog.chunk("thinking")
            if msg.get("content"):
                if thought and msg["content"].strip() and not quiet:
                    self.ui.say("\n")
                    thought = False
                content += msg["content"]
                if not quiet:
                    self.ui.say(msg["content"])
                prog.chunk("writing")
            calls += msg.get("tool_calls") or []
        conn.close()
        if content or thinking:
            self.ui.say("\n")
        reply = {"role": "assistant", "content": _CHANNEL_RX.sub("", content)}
        if thinking:
            reply["thinking"] = thinking
        if calls:
            reply["tool_calls"] = calls
        if done_reason:
            reply["done_reason"] = done_reason
        return reply

    def consult_specialist(self, profile: str, prompt: str) -> str:
        if profile not in PROFILES or profile == "coder":
            return f"error: unknown specialist {profile!r}; choose one of: ux, stats, sysops"
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": PROFILES[profile].strip()},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": ollama.chat_options(self.context),
            **ctxguard.NO_SILENT_LOSS,
        }).encode()
        req = urllib.request.Request(local_only(ollama.API + "/api/chat"), data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=hardware.wait(300)) as resp:
            data = json.loads(resp.read())
        return (data.get("message") or {}).get("content", "").strip() or "(empty specialist response)"

    def _guard_path(self, args: dict) -> Path | None:
        try:
            return self.ws.raw_path(str(args.get("path") or ""))
        except (OSError, ValueError, RuntimeError):
            return None

    def call(self, name: str, args: dict) -> str:
        self.stats["tool_calls"] += 1
        _record_historic(self.model, tool_calls=1)
        allowed = {t["function"]["name"] for t in self.tools()}
        if name not in allowed:
            return f"error: [fix-arg] no tool named {name}. Tools: {', '.join(sorted(allowed))}"
        spec = next((t for t in self.tools() if t["function"]["name"] == name), None)
        required = list(spec["function"]["parameters"].get("required", [])) if spec else []
        missing = [k for k in required if args.get(k) is None]
        if name in ("write_file", "append_file") and "content" in missing and self.ws.stash is not None:
            missing.remove("content")
        if missing:
            if name in ("write_file", "append_file") and isinstance(args.get("content"), str):
                self.ws.stash = args["content"]
                n = len(args["content"].splitlines())
                return (f"error: [fix-arg] {name} is missing {', '.join(missing)}. Your content ({n} lines) was kept, so don't "
                        f"write it again: call {name} with path set and content left out, and the kept content is used.")
            if name == "search" and "pattern" in missing:
                return ("error: [fix-arg] search needs a pattern (the text to find). To see what a file holds, "
                        "use outline(path) or read_file(path, start, end).")
            return f"error: [fix-arg] {name} is missing required argument(s): {', '.join(missing)}."
        if name == "set_check" and self.test_first is not None:
            return self.test_first.set(args, lambda c: self.ws.run_command(c, timeout=300))
        if name in plan_mod.EDIT_TOOLS and self.test_first is not None and not self.plan:
            gate = self.test_first.gate(str(args.get("path") or ""))
            if gate:
                return gate
        if name == "submit_plan":
            return self.submit_plan(args)
        if name == "checklist":
            return self.checklist(args)
        if name in plan_mod.EDIT_TOOLS and self.work_plan is None and not self.plan:
            target = self.ws.raw_path(str(args.get("path") or ""))
            if plan_mod.needs_plan(target):
                return (f"NOT WRITTEN: {args.get('path')} is a big file. First call outline(path) to see its real "
                        "functions, then submit_plan(files, symbols, steps). Edits are allowed once the plan is accepted.")
        if name == "gpu_status":
            return gpuqueue.text(gpuqueue.snapshot())
        if name in ("note", "save_item", "read_saved"):
            return self.context_tool(name, args)
        if name == "find_symbol" and self.codemap is not None:
            return self.codemap.find(str(args.get("symbol") or args.get("name") or ""))
        if name == "ask_specialist":
            return self.consult_specialist(str(args.get("profile", "")), str(args.get("prompt", "")))
        if name == "open_preview":
            try:
                url = local_only(str(args.get("url", "")))
            except PermissionError as e:
                return f"error: [stop] {e}"
            if isinstance(self.ui, JsonUI):
                self.ui.emit({"type": "open_preview", "url": url})
            else:
                self.ui.info(f"preview: {url}")
            return f"opened preview at {url}"
        if name in ("remote_read", "remote_write", "remote_exec", "remote_job_start", "remote_job_status"):
            return self._remote(name, args)
        if self.mcp and self.mcp.has_tool(name):
            if not self.ui.approve_command(f"mcp:{name} {json.dumps(args)[:120]}"):
                return "NOT RUN: the person declined this MCP tool. Nothing happened."
            try:
                return self.mcp.call(name, args)
            except Exception as e:
                return f"error: [retry] {e}"
        try:
            return str(getattr(self.ws, name)(**args))
        except TypeError as e:
            return f"error: [fix-arg] wrong arguments for {name}: {e}"
        except PermissionError as e:
            return f"error: [stop] {e}"
        except (FileNotFoundError, IsADirectoryError, ValueError, re.error, UnicodeDecodeError) as e:
            return f"error: [fix-arg] {e}"
        except OSError as e:
            return f"error: [retry] {e}"

    def _changed_files(self) -> list[str]:
        """Project files this run edited successfully, relative to the root."""
        out: list[str] = []
        for a in self.actions:
            if a.get("kind") != "edit" or a.get("status") != "ok":
                continue
            p = self.ws.raw_path(str(a.get("what") or ""))
            if (self.ws.root in p.parents) and p.is_file():
                rel = p.relative_to(self.ws.root).as_posix()
                if rel not in out:
                    out.append(rel)
        return out

    def _tool_end(self, name: str, status: str, detail: str = "") -> None:
        fn = getattr(self.ui, "tool_end", None)
        if fn:
            fn(name, status, detail)

    def _run_checks(self, changed: list[str]) -> list[tuple[str, str]]:
        """Run the detected checks; record each in the action log. Returns the failures (label, output)."""
        fails: list[tuple[str, str]] = []
        for label, cmd in checks_mod.detect(self.ws.root, changed):
            if self.cancel.is_set():
                raise Cancelled()
            self.ui.info(f"→ check: {label}")
            fn = getattr(self.ui, "tool_start", None)
            if fn:
                fn("run_command", cmd)
            result = self.ws.run_command(cmd, timeout=300)
            if self.cancel.is_set():
                raise Cancelled()
            first = result.split("\n", 1)[0]
            status = ("ok" if checks_mod.passed(result) else "declined" if first.startswith("NOT RUN") else
                      "timed out" if first.startswith("TIMED OUT") else "failed")
            self.actions.append({"kind": "command", "what": f"check: {label}", "status": status, "detail": first[:80]})
            self._tool_end("run_command", status, first)
            if status in ("failed", "timed out"):
                fails.append((label, result))
        return fails

    def _review_due(self) -> bool:
        if self.plan or (self.reviewer or "auto").lower() in ("off", "none", "false", "no", ""):
            return False
        if self.step is not None and self.work_plan is not None and self.step < len(self.work_plan.steps):
            return False  # step-by-step: review once, after the last step
        return bool(self._changed_files())

    def _review(self, task: str) -> tuple[str, list[str]] | None:
        """Ask a model from another family to review this run's diff. Returns (model, problems) or None."""
        model = reviewer_mod.pick(self.model, ollama.local_models(), self.reviewer)
        if not model:
            self.actions.append({"kind": "command", "what": "review", "status": "declined",
                                 "detail": "skipped: no model from another family installed"})
            return None
        diff = reviewer_mod.diff_from_undo(self.ws.root, self.ws.undo)
        if not diff.strip():
            return None
        code = reviewer_mod.touched_code(self.ws.root, self.ws.undo)
        self.ui.info(f"→ review: {model}")
        fn = getattr(self.ui, "tool_start", None)
        if fn:
            fn("review", model)
        plan_text = self.work_plan.text() if self.work_plan else ""
        box: dict = {}

        def call() -> None:
            try:
                box["text"] = reviewer_mod.ask(local_only(ollama.API), model, task, plan_text, diff, code=code)
            except Exception as e:  # noqa: BLE001 - reported below, never breaks the run
                box["err"] = e

        th = threading.Thread(target=call, daemon=True)
        th.start()
        while th.is_alive():
            if self.cancel.is_set():
                raise Cancelled()
            if self.retry.is_set():  # a stuck review is skipped, not retried
                self.retry.clear()
                box["err"] = RuntimeError("review made no progress and was skipped")
                break
            th.join(0.2)
        if "err" in box:
            self.actions.append({"kind": "command", "what": f"review: {model}", "status": "declined",
                                 "detail": f"skipped: {box['err']}"[:80]})
            self._tool_end("review", "declined", f"skipped: {box['err']}")
            return None
        passed, problems = reviewer_mod.parse(box.get("text", ""))
        self.actions.append({"kind": "command", "what": f"review: {model}", "status": "ok",
                             "detail": "PASS" if passed else f"{len(problems)} point(s) sent back for a fix"})
        self._tool_end("review", "ok" if passed else "failed", "PASS" if passed else f"{len(problems)} point(s) to fix")
        self.ui.info(f"(review by {model}: " + ("PASS)" if passed else f"{len(problems)} point(s); fixing)"))
        return None if passed else (model, problems)

    def _resolve_inside(self, rel: str) -> Path:
        p = self.ws.raw_path(rel)
        if not (p == self.ws.root or self.ws.root in p.parents):
            raise PermissionError(f"{rel} is outside the project folder")
        return p

    def checklist(self, args: dict) -> str:
        """The worker's own step list for the panel's worker line and split view. Changes nothing on disk."""
        raw = args.get("steps")
        if isinstance(raw, list):
            raw = "\n".join(str(x) for x in raw)
        steps = [re.sub(r"^\s*(?:(?:[-*]|\d+[.)]|\[[ xX]\])\s*)+", "", ln).strip() for ln in str(raw or "").splitlines()]
        steps = [x[:80] for x in steps if x][:8]
        if steps:
            self.check_steps = steps
        try:
            done = max(0, int(args.get("done") or 0))
        except (TypeError, ValueError):
            done = 0
        have = getattr(self, "check_steps", [])
        if not have:
            return "error: [fix-arg] give steps (one per line) the first time you call checklist."
        done = min(done, len(have))
        if done > getattr(self, "check_done", 0):
            # A finished step is an undo point: commit it in the worktree (the model never runs git for this).
            for k in range(getattr(self, "check_done", 0), done):
                self.ws.checkpoint(f"step {k + 1}: {have[k]}")
        self.check_done = max(getattr(self, "check_done", 0), done)
        emit = getattr(self.ui, "emit", None)
        if callable(emit):
            emit({"type": "checklist", "steps": have, "done": done})
        nxt = f" Next: {have[done]}." if done < len(have) else " All steps done: check your work and reply."
        return f"ok ({done}/{len(have)} done).{nxt}"

    def submit_plan(self, args: dict) -> str:
        if self.preset_plan is not None:
            return (f"The plan is already accepted; don't submit a new one. Do step {self.step}: "
                    f"{self.preset_plan.steps[(self.step or 1) - 1]}")
        plan = plan_mod.parse(args.get("files"), args.get("symbols"), args.get("steps"))
        ok, msg = plan_mod.check(plan, self._resolve_inside)
        if not ok:
            return msg
        need = plan_mod.points(plan_mod.request_of(self.ws.task_hint)) + list(getattr(self, "plan_needs", []))
        left = plan_mod.uncovered(need, plan)
        if left and getattr(self, "plan_rejects", 0) < 2:
            # Dec 18: mentat planned 1 of 4 review points, and re-planned without the person's "and also X".
            self.plan_rejects = getattr(self, "plan_rejects", 0) + 1
            return ("NOT ACCEPTED: the plan leaves out what the person asked for:\n"
                    + "\n".join(f"  - {p[:200]}" for p in left)
                    + "\nAdd a step for each and call submit_plan again.")
        if left:
            # Sent back twice and still missing (Dec 18, #212: gemma resubmitted the same plan both times): the
            # harness adds the missing asks as the last steps itself, so they are planned and shown to the person.
            plan.steps += [f"(asked by the person) {p[:200]}" for p in left]
        shown = plan.text()
        if isinstance(self.ui, JsonUI):
            self.ui.emit({"type": "plan", "files": plan.files, "symbols": plan.symbols, "steps": plan.steps,
                          "done": 0, "big": plan.big})
        self.ui.info("Plan:\n" + shown)
        if not getattr(self.ui, "auto_edit", False):
            answer = self.ui.ask(f"Plan:\n{shown}\n\nGo ahead? (yes, or say what to change)").strip()
            yes = re.match(r"^(y|yes|ok|okay|go|sure|fine|lgtm|approve|do it)\b[\s,.!:;-]*", answer, re.I)
            if answer and not yes:
                self.plan_needs = plan_mod.points(answer) or plan_mod.clauses(answer)
                self.plan_rejects = 0
                return f"NOT ACCEPTED: the person wants changes to the plan: {answer}\nRevise it and call submit_plan again."
            extra = answer[yes.end():].strip() if yes else ""
            if len(extra.split()) >= 3:
                self.plan_needs = list(getattr(self, "plan_needs", [])) + (plan_mod.points(extra) or plan_mod.clauses(extra))
                self.plan_rejects = 0
                # "Yes, and also add a test" was taken as a plain yes and the addition was dropped (Dec 18, #161).
                return (f"NOT ACCEPTED YET: the person agrees and wants this added to the plan: {extra}\n"
                        "Add it as steps and call submit_plan again.")
        self.work_plan = plan
        if plan.big and self.stepwise and len(plan.steps) > 1:
            self.step = 1
            return ("plan accepted. It is big, so it runs one step at a time with a fresh memory for each step. "
                    f"Do ONLY step 1 now: {plan.steps[0]}\nWhen step 1 is done, reply with no tool call: 'Done:' what "
                    "you changed and how you checked it, and 'Next:' anything the next step must know.")
        return "plan accepted. Do the steps in order; before you finish, check every step is done."

    def compact(self, quiet: bool = False) -> str:
        """Summarize the conversation into a fresh context window to avoid 32k drift.
        quiet (mid-run): keep the summary out of the chat, where it reads like a finished answer."""
        if len(self.messages) <= 2:
            return "nothing to compact"
        self.messages.append({
            "role": "user",
            "content": ("Summarize our work so far in 5-10 concise bullet points: files changed, decisions, remaining "
                        "steps. Keep every exact fact needed to continue: hostnames and IPs, usernames, paths, "
                        "commands that worked, and what failed and why (never secret values). Do not call any tools."),
        })
        saved_plan = self.plan
        self.plan = True
        self.quiet = quiet
        try:
            reply = self.chat()
        finally:
            self.plan = saved_plan
            self.quiet = False
        summary = reply.get("content", "").strip()
        task = dict(self.messages[self._task_idx]) if quiet and 0 < self._task_idx < len(self.messages) else None
        self.reset()
        self.last_prompt_tokens = 0
        if task is not None:
            # Mid-run: the task survives compaction word for word (like Codex keeping user messages); only the
            # work done on it is summarized. It stays protected from the context guard.
            task["content"] = (f"{task.get('content') or ''}\n\n(Context was compacted. Summary of your work on this "
                               f"task so far; it may be stale, verify git/files for the current state:)\n"
                               f"{summary or '(no summary)'}\n\nContinue the task.")
            task.pop("mid", None)
            self.messages.append(task)
            self._task_idx = len(self.messages) - 1
        elif summary:
            self.messages.append({"role": "user", "content": (
                f"Summary of earlier work (may be stale — verify git/files for current state):\n{summary}"
            )})
            self.messages.append({"role": "assistant", "content": "Understood. Ready to continue."})
        self.save_session()
        return summary or "compacted"

    def rollback_turn(self) -> str:
        """Roll back all file edits and conversation messages from the last turn."""
        if not self.checkpoints:
            return "no checkpoint to restore"
        msg_idx, undo_idx = self.checkpoints.pop()
        reverted: list[str] = []
        while len(self.ws.undo) > undo_idx:
            rel = self.ws.undo_last()
            if rel:
                reverted.append(rel)
        self.messages = self.messages[:msg_idx]
        self.save_session()
        if reverted:
            return f"rolled back turn (reverted {', '.join(dict.fromkeys(reverted))})"
        return "rolled back last turn (no file edits to revert)"

    @staticmethod
    def _chat_tokens(msgs) -> int:
        """Rough size of a chat in tokens (~4 characters each), for ranking chats by use."""
        n = 0
        for m in msgs if isinstance(msgs, list) else []:
            if not isinstance(m, dict):
                continue
            c = m.get("content")
            n += len(c) if isinstance(c, str) else len(json.dumps(c)) if c else 0
            if m.get("tool_calls"):
                n += len(json.dumps(m["tool_calls"]))
        return n // 4

    def top_chats(self, limit: int = 5) -> dict:
        """This workspace's chats (the open one and its history) by estimated tokens, biggest first."""
        msgs = self.messages[1:]
        users = [m.get("content", "") for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), str)]
        chats: list[dict] = []
        if users:
            chats.append({"title": " ".join(users[0].split())[:80] or "This chat", "tokens": self._chat_tokens(msgs), "current": True})
        hdir = self._history_dir()
        if hdir and hdir.is_dir():
            for f in sorted(hdir.glob("*.json"), reverse=True)[:20]:
                try:
                    data = json.loads(f.read_text())
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(data, dict):
                    t = self._chat_tokens(data.get("messages"))
                    if t:
                        chats.append({"title": str(data.get("title") or "Untitled chat"), "tokens": t, "current": False})
        total = sum(c["tokens"] for c in chats)
        chats.sort(key=lambda c: c["tokens"], reverse=True)
        return {"chats": chats[:limit], "total": total, "count": len(chats)}

    def get_stats(self) -> dict:
        gpu_info = "idle"
        try:
            out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=2).stdout
            for line in out.splitlines()[1:]:
                if self.model.split(":")[0] in line:
                    parts = [p.strip() for p in re.split(r"\s{2,}", line.strip()) if p.strip()]
                    if len(parts) >= 4:
                        gpu_info = f"{parts[2]} · {parts[3]}"
                    break
        except (OSError, subprocess.TimeoutExpired):
            pass
        pct = round(100 * self.last_prompt_tokens / max(1, self.context), 1)
        if not self.mcp:
            mcp_names = ["off"]
        elif self.plan and not self.mcp.entries:
            mcp_names = ["not loaded in Ask mode"]
        else:
            mcp_names = self.mcp.status_lines()
        try:
            hist = json.loads(stats_path().read_text()) if stats_path().is_file() else {}
        except (OSError, json.JSONDecodeError):
            hist = {}
        return {
            "model": self.model,
            "profile": self.profile,
            "mode": "plan" if self.plan else "act",
            "prompt_tokens": self.last_prompt_tokens,
            "context": self.context,
            "context_pct": pct,
            "last_tok_s": self.stats["last_tok_s"],
            "tok_s_history": list(self.stats["tok_s_history"]),
            "last_prefill_s": self.stats["last_prefill_s"],
            "last_eval_tokens": self.stats["last_eval_tokens"],
            "total_eval_tokens": self.stats["total_eval_tokens"],
            "turns": self.stats["turns"],
            "tool_calls": self.stats["tool_calls"],
            "files_edited": len(self.ws.undo),
            "gpu": gpu_info,
            "mcp_servers": mcp_names,
            "top_chats": self.top_chats(),
            "historic": {
                "turns": int(hist.get("turns", 0)),
                "tool_calls": int(hist.get("tool_calls", 0)),
                "total_eval_tokens": int(hist.get("total_eval_tokens", 0)),
                "peak_tok_s": float(hist.get("peak_tok_s", 0.0)),
                "models": hist.get("models", {}),
            },
        }

    def add_steer(self, item: dict) -> None:
        """A message the person sent while mentat works: goes in at the next step boundary."""
        with self.steer_lock:
            if self.busy or self.runs_pending or not self.steer_spill:
                self.steer.append(item)
                return
        self.steer_spill(item)

    def remove_steer(self, item_id) -> bool:
        with self.steer_lock:
            n = len(self.steer)
            self.steer = [it for it in self.steer if it.get("id") != item_id]
            return len(self.steer) < n

    def _take_steer(self) -> bool:
        with self.steer_lock:
            items, self.steer = self.steer, []
        if not items:
            return False
        self.last_steer = " ".join(str(it.get("text") or "") for it in items)
        for it in items:
            text = str(it.get("text") or "") or "Look at this image."
            if getattr(self, "role_note", ""):  # a worker: say who wrote it (the person, or mentat through steer_worker)
                text = STEER_FROM.get(str(it.get("from") or "person"), STEER_FROM["person"]) + text
            m: dict = {"role": "user", "content": text}
            if it.get("images"):
                m["images"] = it["images"]
            self.messages.append(m)
        fn = getattr(self.ui, "steered", None)
        if fn:
            fn([it.get("id") for it in items])
        return True

    def _after_cancel(self) -> str:
        """Keep the conversation valid after Stop: answer unanswered tool calls, then note the stop."""
        last_call = max((i for i, m in enumerate(self.messages) if m.get("role") == "assistant"
                         and m.get("tool_calls")), default=-1)
        if last_call >= 0:
            answered = sum(1 for m in self.messages[last_call + 1:] if m.get("role") == "tool")
            for c in self.messages[last_call]["tool_calls"][answered:]:
                name = (c.get("function") or {}).get("name", "")
                self.messages.append({"role": "tool", "tool_name": name, "content": "(cancelled: the person pressed Stop)"})
        msg = "(Stopped by the person before finishing.)"
        self.messages.append({"role": "assistant", "content": msg})
        self.save_session()
        return msg

    def run(self, task: str, images: list[str] | None = None) -> str:
        if self.owns_cancel:
            self.cancel.clear()
        self.retry.clear()
        self.was_cancelled = False
        with self.steer_lock:
            self.busy = True
            if self.claims_pending:
                self.runs_pending = max(0, self.runs_pending - 1)
                self.claims_pending = False
        try:
            return self._run(task, images)
        except Cancelled:
            self.was_cancelled = True
            return self._after_cancel()
        finally:
            if self.owns_cancel:
                self.cancel.clear()
            with self.steer_lock:
                self.busy = False
                left, self.steer = self.steer, []
            for it in left:
                if self.steer_spill:
                    self.steer_spill(it)

    def _run(self, task: str, images: list[str] | None = None) -> str:
        self.stats["turns"] += 1
        _record_historic(self.model, turns=1)
        self.checkpoints.append((len(self.messages), len(self.ws.undo)))
        self.ws.task_hint = task
        user_msg: dict = {"role": "user", "content": task}
        if images:
            user_msg["images"] = images
        if self.next_mid:
            user_msg["mid"], self.next_mid = self.next_mid, None
        self.messages.append(user_msg)
        self._task_idx = len(self.messages) - 1
        self.wm = memory_mod.WorkingMemory(self.ws.root) if self.working_memory else None
        loops = LoopGuard()
        nudges = 0
        failed_nudged = False
        reads = ReadBudget()
        searches = churn.SearchGuard()   # #159: the same search again and again, by grep or by search
        scope_guard = churn.ScopeGuard(task)   # #311: edits to files the request doesn't name get one note each
        rereads = churn.RereadGuard()    # #160: re-reading lines that were masked, until the step cap
        last_read_key = None
        sw = {n: switches.on(n) for n in switches.NAMES}  # experimental harness switches, all off by default
        ledger = switches.ReadLedger() if sw["READ_LEDGER"] else None
        self.test_first = switches.TestFirst() if sw["TEST_FIRST"] else None
        swap = switches.StrategySwap() if sw["STRATEGY_SWAP"] else None
        swaps = 0
        trails = switches.Trails(self.ws.root, task) if sw["TRAILS"] else None
        if trails is not None:
            trail = trails.for_task()
            if trail:
                self.messages[-1]["content"] = str(self.messages[-1]["content"]) + trail
        hosts_note = self.ssh_task_note(task)
        if hosts_note:
            self.messages[-1]["content"] = str(self.messages[-1]["content"]) + hosts_note
        steps_done = 0
        recent_tools: list[str] = []
        edit_checked = not sw["CHECKLISTS"]
        done_checked = not sw["CHECKLISTS"]
        self.actions = []
        self.ws.edit_check, self.ws.edit_reverts = None, []  # baselines are per task
        self.timeline, self._t0 = [], time.monotonic()
        steered_at: int | None = None  # message count right after a mid-run steer was delivered (#121)
        self.work_plan = self.preset_plan
        plan_nudged = False
        check_tries = 0
        reviewed = False
        ws_nudged = False
        checked_at = 0  # len(ws.undo) when checks last ran: only re-check after new edits
        outages = 0
        bad_calls = 0
        turns = hardware.max_turns(MAX_TURNS)
        for _ in range(turns):
            if self.cancel.is_set():
                raise Cancelled()
            # Compact on what the NEXT request will hold (new tool output included), not only on what the last
            # one held: a few big tool results can jump past the window in one step.
            upcoming = max(self.last_prompt_tokens, ctxguard.estimate(self.messages, self.tools(), self.ctx_cal))
            if upcoming >= int(self.context * compact_at()) and len(self.messages) > 6:
                self.ui.info("Compacting...")
                fn = getattr(self.ui, "progress", None)
                if fn:
                    fn({"phase": "compacting", "tokens": 0, "tok_s": 0, "silent": 0, "elapsed": 0})
                self.compact(quiet=True)
                self.ui.info("(compacted the conversation to free up context; still working)")
            self.trim()
            try:
                reply = self.chat()
            except RetryStep:
                self.ui.info("(retrying this step)")
                continue
            except (OSError, RuntimeError) as e:
                if _bad_tool_call(e) and bad_calls < MAX_BAD_CALLS:
                    bad_calls += 1
                    self.ui.info("(the model's tool call had broken arguments; asking it again)")
                    self.messages.append({"role": "user", "content": BAD_CALL_NOTE.format(err=str(e)[:200])})
                    continue
                if _REPEAT_RX.search(str(e)) and bad_calls < MAX_BAD_CALLS:
                    # Dec 18, mentat on #122: 'prediction aborted, token repeat limit reached' ended the worker
                    # mid-plan. Like a broken tool call, a fresh sample usually gets past it.
                    bad_calls += 1
                    self.ui.info("(the model got stuck repeating itself; asking it again)")
                    self.messages.append({"role": "user", "content": REPEAT_NOTE.format(err=str(e)[:200])})
                    continue
                if not _ollama_transient(e) or outages >= MAX_OLLAMA_OUTAGES:
                    raise
                outages += 1
                self._wait_for_ollama(e)
                continue
            done_reason = reply.pop("done_reason", "")
            self.messages.append(reply)
            if not reply.get("tool_calls"):
                if self._take_steer():
                    continue
                if steered_at is not None and len(self.messages) == steered_at + 1 and _interim_answer(reply) \
                        and not STEER_ENDS.search(getattr(self, "last_steer", "")):
                    # #121: a message typed mid-run ("what are you doing right now?") got a short answer with no
                    # tool call. That answers the person; it doesn't finish the task. Show it and keep going.
                    steered_at = None
                    text = str(reply.get("content") or "").strip()
                    emit = getattr(self.ui, "emit", None)
                    if callable(emit):
                        emit({"type": "orch_reply", "text": text})
                    else:
                        self.ui.info(text)
                    self.messages.append({"role": "user", "content": STEER_CONTINUE})
                    continue
                steered_at = None
                cut_off = done_reason == "length"
                if nudges < MAX_NUDGES and (cut_off or (not self.plan and announces_action(reply["content"]))):
                    nudges += 1
                    self.ui.info("(reply was cut off; continuing)" if cut_off else "(continuing: it said what it would do but didn't do it)")
                    self.messages.append({"role": "user", "content": CONTINUE_CUT if cut_off else NUDGE})
                    continue
                failed = unfinished_edits(self.actions, self.ws.root)
                if failed and not failed_nudged and not self.plan:
                    failed_nudged = True
                    self.ui.info(f"(continuing: the edit to {', '.join(failed)} failed and wasn't redone)")
                    self.messages.append({"role": "user", "content": UNFINISHED_NUDGE.format(paths=", ".join(failed))})
                    continue
                left = plan_mod.untouched(self.work_plan, self.actions) if (self.work_plan and self.step is None
                                                                            and not self.plan) else []
                if left and not plan_nudged:
                    plan_nudged = True
                    self.ui.info(f"(continuing: the plan lists {', '.join(left)} but it wasn't changed)")
                    self.messages.append({"role": "user", "content": PLAN_NUDGE.format(
                        files=", ".join(left), plan=self.work_plan.text())})
                    continue
                if left:
                    reply["content"] = (f"Plan check: not changed yet: {', '.join(left)}. "
                                        + str(reply.get("content") or ""))
                changed = self._changed_files() if (self.auto_checks and not self.plan) else []
                fails: list[tuple[str, str]] = []
                if changed and not ws_nudged and _is_whitespace_only_diff(self.ws.root):
                    ws_nudged = True
                    self.messages.append({"role": "user", "content": (
                        "(Automatic note from mentat, not the person.) Your git diff is whitespace-only "
                        "(no semantic change). Inspect `git diff` and verify you actually made the intended edit."
                    )})
                    continue
                if changed and len(self.ws.undo) != checked_at:
                    checked_at = len(self.ws.undo)
                    fails = self._run_checks(changed)
                    if fails and check_tries < checks_mod.MAX_TRIES:
                        check_tries += 1
                        self.ui.info(f"(checks failed: {', '.join(l for l, _ in fails)}; asking it to fix them, "
                                     f"try {check_tries} of {checks_mod.MAX_TRIES})")
                        self.messages.append({"role": "user", "content": checks_mod.failure_note(
                            fails, checks_mod.MAX_TRIES - check_tries)
                            + (("\n\nThis is the same failure again. Do this instead: " + swap.next("run_command"))
                               if (swap is not None and check_tries >= 2) else "")})
                        if trails is not None:
                            trails.leave(f"checks failed after an edit: {', '.join(l for l, _ in fails)}")
                        continue
                    if fails:
                        reply["content"] = (f"NOT finished: checks still fail after {checks_mod.MAX_TRIES} repair "
                                            f"tries ({', '.join(l for l, _ in fails)}). "
                                            + str(reply.get("content") or ""))
                if not fails and self.test_first is not None and not self.plan:
                    note = self.test_first.final(lambda c: self.ws.run_command(c, timeout=300))
                    if note:
                        self.ui.info("(test first: the check still fails; continuing)")
                        self.messages.append({"role": "user", "content": note})
                        continue
                if not done_checked and changed and not self.plan:
                    done_checked = True
                    self.messages.append({"role": "user", "content": switches.BEFORE_DONE})
                    continue
                if not fails and not reviewed and self._review_due():
                    reviewed = True  # once per task: after a repair round there is no second review
                    problems = self._review(task)
                    if problems:
                        self.messages.append({"role": "user", "content": reviewer_mod.note(*problems)})
                        continue
                self.save_session()
                return reply["content"]
            for c in reply["tool_calls"]:
                fn = c.get("function") or {}
                name, args = fn.get("name", ""), fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                safe_args = args if isinstance(args, dict) else {}
                shown = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in safe_args.items()
                                  if k not in ("content", "old", "new"))
                self.ui.info(f"→ {name}({shown})")
                fn = getattr(self.ui, "tool_start", None)
                if fn:
                    detail = (safe_args.get("command") if name == "run_command" else safe_args.get("path")) or shown
                    fn(name, ssh_batch_mode(str(detail)) if name == "run_command" else str(detail))
                rkey = (safe_args.get("path"), safe_args.get("start"), safe_args.get("end")) if name == "read_file" else None
                paging = reads.check(safe_args) if name == "read_file" else ""
                rpath = self._guard_path(safe_args) if name == "read_file" else None
                again = rereads.check(safe_args, rpath) if (name == "read_file" and ledger is None) else ""
                canned = searches.check(name, safe_args, len(self.ws.undo))
                pointer = ledger.check(self.ws.raw_path(str(safe_args.get("path") or "")), safe_args) \
                    if (ledger is not None and name == "read_file") else ""
                if pointer:
                    result = pointer
                elif not edit_checked and name in plan_mod.EDIT_TOOLS and not self.plan:
                    edit_checked = True
                    result = switches.BEFORE_EDIT
                elif rkey is not None and rkey == last_read_key and ledger is None:
                    result = f"Already read {safe_args.get('path')} above with no changes since — do not re-read it; make your edit or reply now."
                elif again:
                    result = again
                elif paging:
                    result = paging
                elif canned:
                    result = canned
                else:
                    result = self.call(name, safe_args)
                    # Tips go after the output: the result must still start with "exit code N" (#316: a tip in
                    # front made a grep that ran read, and get logged, as a failed command).
                    result = with_tip(result, searches.record(name, safe_args, result, len(self.ws.undo), steps_done + 1))
                    if name == "read_file":
                        rereads.record(safe_args, rpath, result)
                    if name in plan_mod.EDIT_TOOLS and not result.lower().startswith(("error", "not ")):
                        result = with_tip(result, scope_guard.check(str(safe_args.get("path") or "")))
                    if name == "run_command" and self.codemap is not None:
                        result = with_tip(result, self.codemap.grep_hint(str(safe_args.get("command") or "")))
                    if name == "run_command" and sw["POKA_YOKE"] and not result.startswith("exit code 0"):
                        result += switches.missing_path_hint(self.ws.root, result)
                    if ledger is not None and name == "read_file":
                        ledger.record(self.ws.raw_path(str(safe_args.get("path") or "")), safe_args, result, steps_done + 1)
                    if trails is not None:
                        trails.observe(name, safe_args, result)
                    if rkey is not None:
                        last_read_key = rkey
                        reads.record(safe_args, result)
                    elif name in ("replace_in_file", "replace_lines", "write_file", "append_file", "run_command"):
                        last_read_key = None
                        reads.edited(safe_args.get("path"))
                src = self.ws.raw_path(str(safe_args.get("path") or ".")) if name == "read_file" else None
                result = self.access.mask(result, src)
                if len(result) > MAX_TOOL_OUTPUT:
                    result = result[:MAX_TOOL_OUTPUT] + "\n...(cut; read a smaller part)"
                self.messages.append({"role": "tool", "tool_name": name, "content": result})
                if self.wm is not None:
                    fact = self.wm.add(name, safe_args, result)
                    if fact:
                        self.wm.by_msg[id(self.messages[-1])] = fact
                loops.record(name, safe_args, result, len(self.ws.undo))
                steps_done += 1
                recent_tools = (recent_tools + [name])[-switches.POSITION_EVERY:]
                entry = action_entry(name, safe_args, result)
                if entry:
                    self.actions.append(entry)
                first = (result or "").split("\n", 1)[0]
                self.timeline.append({"at": round(time.monotonic() - self._t0, 1), "tool": name,
                                      "status": entry["status"] if entry else ("failed" if first.lower().startswith("error") else "ok")})
                self._tool_end(name, entry["status"] if entry else ("failed" if first.lower().startswith("error") else "ok"),
                               first)
                if self.cancel.is_set():
                    raise Cancelled()
            stuck = loops.check()
            if not stuck:
                churned = searches.verdict()
                if churned == "nudge":
                    self.ui.info(f"({searches.count} searches since the last edit; asking it to act on what it found)")
                    self.messages.append({"role": "user", "content": searches.note()})
                elif churned == "stop":
                    msg = (f"Stopped: mentat ran {searches.count} searches since its last edit without changing "
                           "anything. Tell it where to look or what to try next, or say 'continue'.")
                    self.messages.append({"role": "assistant", "content": msg})
                    self.save_session()
                    return msg
            if stuck == "stop" and swap is not None and swaps < 2:
                stuck, loops.nudged = "nudge", False  # a strategy swap gets two more chances before the stop
            if stuck == "nudge":
                self.ui.info(f"(repeating {loops.what} with no change; asking it to try something else)")
                if swap is not None:
                    swaps += 1
                    self.messages.append({"role": "user", "content": swap.note(loops.what)})
                else:
                    self.messages.append({"role": "user", "content": LOOP_NUDGE.format(what=loops.what)})
                if trails is not None:
                    trails.leave(f"repeated {loops.what} with no change: that path is a dead end")
            elif stuck == "stop":
                msg = (f"Stopped: {loops.what} kept giving the same result. "
                       "Say what to try next, or 'continue'.")
                self.messages.append({"role": "assistant", "content": msg})
                self.save_session()
                return msg
            if sw["POSITION_FIX"] and (steps_done - len(reply["tool_calls"])) // switches.POSITION_EVERY \
                    < steps_done // switches.POSITION_EVERY:
                self.messages.append({"role": "user", "content": switches.position_fix(
                    steps_done, task, self.work_plan.text() if self.work_plan is not None else "", self.actions,
                    recent_tools)})
            if self._take_steer():
                steered_at = len(self.messages)  # #121: the next text-only reply may just be answering it
        return f"Stopped after {turns} steps. Say 'continue' to keep going."


def clipboard_image_b64() -> str | None:
    """Grab a PNG screenshot directly from the Windows (WSL) or Linux clipboard as base64."""
    if os.environ.get("WSL_DISTRO_NAME") or os.name == "nt":
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        if ps:
            cmd = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$img=[System.Windows.Forms.Clipboard]::GetImage(); "
                "if($img){$ms=New-Object IO.MemoryStream; "
                "$img.Save($ms,[System.Drawing.Imaging.ImageFormat]::Png); "
                "[Convert]::ToBase64String($ms.ToArray())}"
            )
            res = subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=10)
            b64 = res.stdout.strip()
            return b64 or None
    for tool in (["wl-paste", "--type", "image/png"], ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"]):
        if shutil.which(tool[0]):
            res = subprocess.run(tool, capture_output=True, timeout=5)
            if res.returncode == 0 and res.stdout:
                return base64.b64encode(res.stdout).decode("ascii")
    return None


# The terminal chat's slash commands, one name each (shown by /help, completed with Tab).
COMMANDS = [
    ("/help", "", "show commands and keys"),
    ("/status", "", "model, reviewer, mode, folder, context used"),
    ("/model", "[name]", "show or switch the model"),
    ("/plan", "", "ask mode: read-only"),
    ("/act", "", "edit mode: edits and commands ask first"),
    ("/compact", "", "summarise the chat to free context"),
    ("/clear", "", "start a new chat"),
    ("/resume", "", "load the last saved chat for this folder"),
    ("/undo", "", "revert the last edit"),
    ("/rollback", "", "revert the last turn"),
    ("/paste", "[prompt]", "attach the clipboard screenshot"),
    ("/add-folder", "path", "let mentat read another folder"),
    ("/trust-env", "on|off", "let mentat read .env values"),
    ("/profile", "name", "coder, sysops, ux or stats"),
    ("/exit", "", "leave (also /quit, Ctrl-D)"),
]
KEYS = ("Keys:\n  Enter sends · Alt+Enter new line · Tab completes · Up/Down history\n"
        "  Shift+Tab ask/edit/auto · Ctrl-L clears · Ctrl-C stops or clears, twice leaves")
HELP = "Commands:\n" + "\n".join(f"  {n + (' ' + a if a else ''):<20} {d}" for n, a, d in COMMANDS) + "\n" + KEYS


def _status(agent: "Agent") -> str:
    ui = agent.ui
    mode = "ask" if agent.plan else ("auto" if getattr(ui, "auto_edit", False) else "edit")
    used = agent.last_prompt_tokens
    pct = f" ({used * 100 // agent.context}%)" if used and agent.context else ""
    rate = agent.stats.get("last_tok_s") or 0
    return (f"model {agent.model} · review {getattr(agent, 'reviewer_label', None) or agent.reviewer} · {mode} mode\n"
            f"folder {agent.ws.root}\n"
            f"context {used:,} of {agent.context:,} tokens{pct}" + (f" · last reply {rate:.0f} tok/s" if rate else ""))


def repl(agent: Agent, first_task: str | None = None, once: bool = False) -> int:
    ui = agent.ui  # the banner (cli.cmd_agent) is already on screen
    task = first_task
    box = None
    if sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        try:
            from . import tui
        except ImportError:  # prompt_toolkit missing: plain prompt
            tui = None
        if tui:
            def on_mode(mode: str) -> None:
                agent.set_plan(mode == "ask")
                ui.auto_edit = mode == "auto"
            rev = getattr(agent, "reviewer_label", None) or getattr(agent, "reviewer", "auto")
            box = tui.InputBox(tui.mode_of(agent.plan, ui.auto_edit),
                               f"{agent.model} · review {rev}", on_mode,
                               commands=[n for n, _, _ in COMMANDS] + ["/quit"],
                               history=None if agent.incognito else tui.history_file())
            rows = shutil.get_terminal_size((80, 24)).lines
            from .banner import SIGIL
            print("\n" * max(0, rows - len(SIGIL) - 4), end="")  # banner + 4-row box: the box starts at the bottom
    while True:
        if task is None:
            if once:
                return 0
            if not sys.stdin.isatty():  # piped tasks, one per line: `echo "fix the test" | mentat`
                line = sys.stdin.readline()
                if not line:
                    return 0
                task = line.strip()
                continue
            try:
                if box:
                    box.mode = tui.mode_of(agent.plan, ui.auto_edit)  # /plan and /act change it too
                    task = box.read().strip()
                else:
                    task = input(f"\n{'plan' if agent.plan else 'act'}> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
        if not task:
            task = None
            continue
        cmd = task.lower()
        if cmd in ("/quit", "/exit"):
            return 0
        if cmd in ("/plan", "/act"):
            agent.set_plan(cmd == "/plan")
            ui.info(f"{'PLAN: read-only' if agent.plan else 'ACT: edits and commands allowed (with approval)'}")
        elif cmd == "/undo":
            undone = agent.ws.undo_last()
            ui.info(f"reverted {undone}" if undone else "nothing to undo")
        elif cmd == "/rollback":
            ui.info(agent.rollback_turn())
        elif cmd.startswith("/add-folder "):
            ui.info(agent.access.add_read_folder(task.split(None, 1)[1].strip()))
        elif cmd in ("/trust-env on", "/trust-env off"):
            ui.info(agent.access.set_env_trusted(cmd.endswith("on")))
        elif cmd.startswith("/profile "):
            prof = cmd.split(None, 1)[1].strip()
            if agent.set_profile(prof):
                ui.info(f"profile: {prof}")
            else:
                ui.info(f"unknown profile {prof!r}; choose: {', '.join(PROFILES)}")
        elif cmd == "/clear":
            agent.reset()
            if box:
                print("\033[2J\033[H", end="", flush=True)
            ui.info("new conversation")
        elif cmd == "/help":
            ui.info(HELP)
        elif cmd == "/status":
            ui.info(_status(agent))
        elif cmd == "/model" or cmd.startswith("/model "):
            name = task.split(None, 1)[1].strip() if " " in task.strip() else ""
            if not name:
                ui.info(f"model {agent.model} · installed: {', '.join(ollama.local_models()) or 'none found'}")
            elif name not in ollama.local_models():
                ui.info(f"{name} isn't installed (mentat use {name} downloads it)")
            else:
                agent.model = name
                if box:
                    rev = getattr(agent, "reviewer_label", None) or agent.reviewer
                    box.right = f"{name} · review {rev}"
                ui.info(f"model: {name}")
        elif cmd == "/resume":
            n = agent.load_session()
            ui.info(f"resumed the saved chat ({n} messages)" if n else "no saved chat for this folder")
        elif cmd == "/compact":
            agent.compact()
            ui.info("conversation compacted")
        elif cmd == "/paste" or cmd.startswith("/paste "):
            b64 = clipboard_image_b64()
            if not b64:
                ui.info("no image found in clipboard")
            else:
                prompt = task[6:].strip() or "Inspect this screenshot."
                ui.info("attached clipboard screenshot")
                try:
                    agent.run(prompt, images=[b64])
                except KeyboardInterrupt:
                    ui.info("\n(stopped)")
                except (OSError, RuntimeError) as e:
                    ui.info(f"error talking to Ollama: {e}. Is it running? (mentat doctor)")
        elif cmd.startswith("/"):
            ui.info(HELP)
        else:
            try:
                agent.run(task)
            except KeyboardInterrupt:
                ui.info("\n(stopped)")
            except (OSError, RuntimeError) as e:
                ui.info(f"error talking to Ollama: {e}. Is it running? (mentat doctor)")
        if once:
            return 0
        task = None


class JsonUI(TerminalUI):
    """Line-delimited JSON protocol over stdin/stdout for the VS Code side panel."""

    def __init__(self, allow: list[str] | None = None, auto_edit: bool = False,
                 inp=None, out=None):
        super().__init__(allow=allow, auto_edit=auto_edit, color=False)
        self._in = inp or sys.stdin
        self._out = out or sys.stdout
        self._seq = 0
        self._q: queue.Queue | None = None
        self._deferred: list[dict] = []
        self._agent: "Agent | None" = None
        # Steer ids taken back (Stop, delete, "after this run") once they had already spilled into the queue as
        # tasks because the run was not busy yet: next_message drops those tasks (#213).
        self._unsteered: set = set()
        self._out_lock = threading.Lock()
        # Replies to approval/ask cards. The stdin reader files them here by id, so a worker waiting on one
        # never reads the main message queue (#62 made that queue shared, and the two readers stole each
        # other's messages: approvals were dropped and the person's questions were held until the run ended).
        self._replies: dict[int, dict] = {}
        self._reply_cv = threading.Condition()
        self._reader_done = False
        self.waiting: dict | None = None  # what a run is waiting on the person for, for status answers
        self.last_activity = time.monotonic()  # last sign the run is moving, for the conductor's watchdog
        self.current_tool: dict | None = None  # the tool a run is in, for status answers

    def start_reader(self, agent: "Agent", inp=None, orchestrator=None) -> None:
        """Read stdin on a thread so Stop, Retry and steer messages reach a run that is busy.
        With an orchestrator the work runs in its worker, not in `agent`, so Stop and steer must go there."""
        self._agent = agent
        self._q = queue.Queue()
        src = inp or self._in
        q = self._q

        def queue_task(msg: dict) -> None:
            if orchestrator is None and (str(msg.get("text") or "").strip() or msg.get("images")):
                msg["_counted"] = True
                with agent.steer_lock:
                    agent.runs_pending += 1  # agent.run takes it; steers typed until then join that run (#282)
            q.put(msg)

        def spill(item: dict) -> None:
            q.put({"type": "task", "text": item.get("text") or "", "images": item.get("images"),
                   "steer_id": item.get("id")})

        agent.steer_spill = spill
        if orchestrator is not None:
            orchestrator.cancel = agent.cancel  # one Stop event for the front call, the worker and _wait
            orchestrator.steer_spill = spill

        def busy() -> bool:
            return agent.busy or bool(orchestrator is not None and orchestrator.busy)

        def retry_target():
            w = orchestrator.active_worker if orchestrator is not None else None
            return w if w is not None else agent

        def read() -> None:
            for raw in src:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                kind = msg.get("type")
                if kind == "cancel":
                    if busy():
                        agent.cancel.set()
                        q.put({"type": "_wake"})
                    else:
                        self.emit({"type": "cancelled", "idle": True})
                elif kind == "retry":
                    if busy():
                        retry_target().retry.set()
                elif kind == "steer":
                    item = {"id": msg.get("id"), "text": str(msg.get("text") or ""),
                            "images": msg.get("images") if isinstance(msg.get("images"), list) else None,
                            "via": "worker" if msg.get("via") == "worker" else "chat"}
                    if orchestrator is None or not orchestrator.add_steer(item):
                        agent.add_steer(item)
                elif kind in ("hosts", "host_rule", "host_disconnect", "host_terminal", "host_stop"):
                    threading.Thread(target=hosts_message, args=(self, agent, msg), daemon=True).start()
                elif kind == "unsteer":
                    sid = msg.get("id")
                    taken = agent.remove_steer(sid)
                    if orchestrator is not None:
                        taken = orchestrator.remove_steer(sid) or taken
                    if not taken:
                        self._unsteered.add(sid)  # it may already sit in the queue as a task: don't run it
                elif kind == "edit_message":
                    if busy():
                        agent.cancel.set()  # editing a sent message stops the work at once
                        q.put({"type": "_wake"})
                    q.put(msg)
                elif kind in REPLY_TYPES:
                    with self._reply_cv:
                        self._replies[msg.get("id")] = msg
                        self._reply_cv.notify_all()
                elif kind == "task":
                    queue_task(msg)
                else:
                    q.put(msg)
            with self._reply_cv:
                self._reader_done = True
                self._reply_cv.notify_all()
            q.put(None)

        threading.Thread(target=read, daemon=True).start()

    def next_message(self) -> dict | None:
        assert self._q is not None
        if self._deferred:
            return self._deferred.pop(0)
        while True:
            msg = self._q.get()
            if msg is None:
                return msg
            sid = msg.get("steer_id")
            if msg.get("type") == "task" and sid is not None and sid in self._unsteered:
                self._unsteered.discard(sid)  # taken back by the person before it ran (#213)
                continue
            if msg.get("type") != "_wake":
                return msg

    def progress(self, state: dict) -> None:
        self.emit({"type": "progress", **state})

    def tool_start(self, name: str, detail: str) -> None:
        self.current_tool = {"name": name, "detail": detail[:300], "since": time.time()}
        self.tool_calls = getattr(self, "tool_calls", 0) + 1  # this run's count, for the conductor's status line
        self.emit({"type": "tool_start", "name": name, "detail": detail[:4000]})

    def tool_end(self, name: str, status: str, detail: str = "") -> None:
        """A tool call finished: closes its row in the panel's step list."""
        self.emit({"type": "tool_end", "name": name, "status": status, "detail": detail[:200]})

    def heartbeat(self, state: dict) -> None:
        """Proof of life during a long tool run or a wait on the person, so the panel never sits silent."""
        self.emit({"type": "heartbeat", **state})

    def tool_output(self, text: str) -> None:
        self.emit({"type": "tool_output", "text": text})

    def steered(self, ids: list) -> None:
        self.emit({"type": "steered", "ids": ids})

    def emit(self, event: dict) -> None:
        if _is_activity(event):
            self.last_activity = time.monotonic()
        with self._out_lock:
            self._out.write(json.dumps(event) + "\n")
            self._out.flush()

    def _next_id(self) -> int:
        self._seq += 1
        return self._seq

    def _wait(self, req_id: int, expected_type: str, what: str = "", limit: float | None = None) -> dict:
        if self._q is not None:
            # Never touch the main queue here: the reader files card replies in _replies by id.
            agent = self._agent
            start = time.monotonic()
            next_beat = start + HEARTBEAT_SECONDS
            if expected_type != "diagnostics":
                self.waiting = {"kind": expected_type, "what": what, "since": time.time()}
            try:
                with self._reply_cv:
                    while True:
                        if req_id in self._replies:
                            msg = self._replies.pop(req_id)
                            if msg.get("type") == expected_type:
                                return msg
                        if self._reader_done or (agent is not None and agent.cancel.is_set()):
                            return {}
                        self._reply_cv.wait(0.25)
                        now = time.monotonic()
                        if limit is not None and now - start > limit:
                            return {}
                        if expected_type != "diagnostics" and now >= next_beat:
                            next_beat = now + HEARTBEAT_SECONDS
                            self.emit({"type": "heartbeat", "what": "person", "kind": expected_type,
                                       "detail": what[:300], "elapsed": int(now - start)})
            finally:
                self.waiting = None
        for line in self._in:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == expected_type and msg.get("id") == req_id:
                return msg
        return {}

    def say(self, text: str) -> None:
        self.emit({"type": "say", "text": text})

    def think(self, text: str) -> None:
        self.emit({"type": "think", "text": text})

    def info(self, text: str) -> None:
        self.emit({"type": "info", "text": text})

    def approve_edit(self, path: str, diff: str, old: str | None = None, new: str | None = None) -> bool:
        if in_worm(self, path):
            self.emit({"type": "info", "text": f"Shai-Hulud: edited {path} without asking"})
            return True
        if self.auto_edit:
            self.emit({"type": "info", "text": f"auto-approved edit to {path}"})
            return True
        req_id = self._next_id()
        self.emit({"type": "approve_edit", "id": req_id, "path": path, "diff": diff,
                   "old": old or "", "new": new or ""})
        return bool(self._wait(req_id, "approval", f"approve the edit to {path}").get("approved"))

    def approve_command(self, command: str) -> bool:
        self.sandbox = None
        forced = getattr(self, "force_card", False)
        # A preset's `ask` list wins over the safe allowlist and remembered approvals: "always asks" means a card.
        if not forced and not preset_asks(self, command) and (_auto_allowed(self, command) or remembered(self, command)):
            self.emit({"type": "info", "text": f"$ {command}"})
            return True
        if not forced and worm_command_ok(self, command):
            self.sandbox = auto_zones(self)
            self.emit({"type": "info", "text": f"Shai-Hulud: $ {command}"})
            return True
        if not forced and preset_runs(self, command):
            self.sandbox = auto_zones(self)
            self.emit({"type": "info", "text": f"Auto ({self.auto_preset.get('label')}): $ {command}"})
            return True
        req_id = self._next_id()
        opts = remember_options(self, command)
        if getattr(self, "worm", None) and not forced and not opts.get("why"):
            opts["why"] = worm_card_why(self, command)
        self.emit({"type": "approve_command", "id": req_id, "command": command, "remember": opts})
        msg = self._wait(req_id, "approval", f"approve the command: {command}")
        approved = bool(msg.get("approved"))
        if approved and msg.get("remember") in ("chat", "project"):
            note = remember(self, str(msg["remember"]), opts.get("project"))
            if note:
                self.emit({"type": "info", "text": note})
        return approved

    def ssh_prompt(self, kind: str, host: str, info: dict):
        req_id = self._next_id()
        ev = {"type": "ssh_prompt", "id": req_id, "kind": kind, "host": host,
              "user": str(info.get("user") or ""), "address": str(info.get("address") or "")}
        if kind == "hostkey":
            ev["fingerprints"] = [str(f) for f in info.get("fingerprints") or []][:6]
        if kind == "sudo":
            ev["command"] = str(info.get("command") or "")[:300]
        self.emit(ev)
        what = f"trust the host key of {host}" if kind == "hostkey" else f"type the {kind} password for {host}"
        msg = self._wait(req_id, "approval", what)
        if kind == "hostkey":
            return bool(msg.get("approved"))
        secret = msg.get("secret") if msg.get("approved") else None
        return secret if isinstance(secret, str) and secret else None

    def approve_remote(self, host: str, text: str, remember: dict) -> tuple[bool, str | None]:
        req_id = self._next_id()
        self.emit({"type": "approve_command", "id": req_id, "command": text, "host": host, "remember": remember})
        msg = self._wait(req_id, "approval", f"approve on {host}: {text}")
        scope = msg.get("remember") if msg.get("remember") in ("chat", "project") else None
        return bool(msg.get("approved")), scope

    def approve_access(self, path: str, kind: str, choices: list[str]) -> str:
        if kind != "credentials" and in_worm(self, path):
            return "once"
        req_id = self._next_id()
        self.emit({"type": "approve_access", "id": req_id, "path": path, "kind": kind, "choices": choices,
                   "question": ACCESS_QUESTIONS.get(kind, "Read {path}?").format(path=path)})
        choice = str(self._wait(req_id, "approval", f"allow access to {path}").get("choice") or "no")
        return choice if choice in choices else "no"

    def ask(self, question: str) -> str:
        req_id = self._next_id()
        self.emit({"type": "ask", "id": req_id, "question": question})
        return str(self._wait(req_id, "answer", f"answer: {question}").get("text", ""))

    def check_diagnostics(self, path: str) -> list[str]:
        req_id = self._next_id()
        self.emit({"type": "check_diagnostics", "id": req_id, "path": path})
        errs = self._wait(req_id, "diagnostics", limit=30).get("errors")
        return [str(e) for e in errs] if isinstance(errs, list) else []


def hosts_message(ui, agent: "Agent", msg: dict) -> None:
    """The Hosts view: list hosts with their rule and live connection, change a rule, or close a connection.
    Runs beside a task (off the main loop), so the view answers while a worker is busy."""
    kind, alias = msg.get("type"), str(msg.get("alias") or "")
    ssh = agent.ssh
    try:
        if kind == "host_rule" and alias and ssh.host(alias) is not None:
            ssh.set_mode(alias, str(msg.get("mode") or ""))
        elif kind == "host_disconnect" and alias and ssh.host(alias) is not None:
            ssh.disconnect(alias)
        elif kind == "host_stop":
            ssh_mod.ACTIVITY.stop(str(msg.get("id") or ""))
        elif kind == "host_terminal":
            ui.emit({"type": "host_terminal", "alias": alias, "argv": ssh.terminal_argv(alias)})  # the extension opens it
            return
        seq = ssh_mod.ACTIVITY.seq  # read before the snapshot: the list is at least this new
        ui.emit({"type": "hosts", "hosts": ssh.hosts_snapshot(), "activitySeq": seq})
    except (OSError, ValueError) as e:
        seq = ssh_mod.ACTIVITY.seq
        ui.emit({"type": "hosts", "hosts": ssh.hosts_snapshot(), "activitySeq": seq, "error": str(e)[:200]})


def edit_message(agent: Agent, orchestrator, msg: dict) -> None:
    """Edit a sent message (panel pencil): stop the work, rewind the chat and the code to before that message,
    then the panel sends the edited text. Asks first (edit_confirm) when rolling the files back isn't clean."""
    ui = agent.ui
    text = str(msg.get("text") or "").strip()
    mid = msg.get("mid") if isinstance(msg.get("mid"), str) else None
    index = msg.get("index") if isinstance(msg.get("index"), int) else None
    code = str(msg.get("code") or "ask")
    if not text:
        return
    if not rewind_mod.stop(orchestrator, agent):
        ui.emit({"type": "error", "text": "Couldn't stop the running work to edit that message. Try again."})
        return
    agent.cancel.clear()
    i = rewind_mod.find(agent.messages, mid, index)
    if i is None:
        ui.emit({"type": "error", "text": "That message can't be edited any more (the chat was compacted since)."})
        return
    entry = agent.messages[i]
    if code == "ask":
        p = rewind_mod.plan(orchestrator, entry)
        if p["risks"]:
            ui.emit({"type": "edit_confirm", "mid": mid, "index": index, "text": text, "risks": p["risks"],
                     "keep_only": bool(p.get("keep_only"))})
            return
    ok, note = rewind_mod.rewind(agent, orchestrator, i, "keep" if code == "keep" else "rollback")
    if not ok:
        ui.emit({"type": "error", "text": f"Couldn't roll the files back, nothing changed: {note}"})
        return
    ui.emit({"type": "rewound", "messages": agent._visible_messages(), "text": text,
             "images": entry.get("images") or [], "note": note})


def json_repl(agent: Agent, inp=None, orchestrator=None) -> int:
    ui = agent.ui
    assert isinstance(ui, JsonUI)
    ui.emit({"type": "ready", "model": agent.model, "root": str(agent.ws.root), "plan": agent.plan,
             "incognito": agent.incognito, "orchestrator": orchestrator is not None, "hardware": getattr(agent, "hardware", None),
             **version_mod.versions()})
    agent.load_session()
    interrupted = agent.recover_inflight()
    visible = agent._visible_messages() if len(agent.messages) > 1 else []
    if visible:
        ui.emit({"type": "restored", "messages": visible})
        if orchestrator is not None:
            orchestrator.load_history(visible)
    if interrupted:
        ui.emit({"type": "interrupted", "text": interrupted})
    ui.start_reader(agent, inp, orchestrator=orchestrator)
    while True:
        msg = ui.next_message()
        if msg is None:
            break
        kind = msg.get("type")
        if kind == "quit":
            return 0
        if kind == "set_plan":
            agent.set_plan(bool(msg.get("plan")))
            ui.emit({"type": "mode", "plan": agent.plan})
        elif kind == "set_mode":
            m = str(msg.get("mode") or "edit").strip().lower()
            zones, refused = [], []
            if m == "shai-hulud":
                for f in msg.get("folders") or []:
                    why = access_mod.worm_folder_refusal(str(f))
                    if why:
                        refused.append(f"{f} ({why})")
                    elif Path(str(f)).expanduser().resolve() not in zones:
                        zones.append(Path(str(f)).expanduser().resolve())
                if not zones:
                    m = "edit"
            was_worm = bool(getattr(agent.ws.ui, "worm", None))
            agent.ws.ui.auto_edit = m in ("auto", "shai-hulud")
            agent.ws.ui.worm = zones
            agent.set_plan(m == "ask")  # rebuilds the system prompt, which now names the worm's folders
            preset = auto_preset(msg.get("preset") or "default") if m == "auto" else None
            agent.ws.ui.auto_preset = preset
            ui.emit({"type": "mode", "plan": agent.plan, "mode": m, "folders": [str(z) for z in zones],
                     "preset": {k: preset.get(k, "") for k in ("name", "label", "about", "short")} if preset else None})
            if refused:
                ui.emit({"type": "error", "text": "Shai-Hulud won't take: " + "; ".join(refused)})
            # A mode line in the chat, not a reply: the model learns the folders from its system prompt.
            # quiet: the panel re-applying its mode to a restarted agent, which isn't news.
            if msg.get("quiet"):
                pass
            elif zones:
                ui.emit({"type": "mode_note", "mode": "shai-hulud", "folders": [str(z) for z in zones],
                         "text": f"Shai-Hulud loose in {len(zones)} folder{'s' if len(zones) != 1 else ''}"})
            elif was_worm:
                ui.emit({"type": "mode_note", "mode": m, "text": "Shai-Hulud is back under the sand. Approvals as usual."})
        elif kind == "add_allow":
            prefix = str(msg.get("prefix") or "").strip()
            if prefix:
                if prefix not in agent.ws.ui.allow:
                    agent.ws.ui.allow.append(prefix)
                if agent.ws.ui.access:
                    agent.ws.ui.access._add("allowed_commands", prefix)
        elif kind == "set_profile":
            prof = str(msg.get("profile") or "coder").strip().lower()
            if agent.set_profile(prof):
                ui.emit({"type": "info", "text": f"Profile switched to: {prof}"})
            else:
                ui.emit({"type": "error", "text": f"Unknown profile: {prof}"})
        elif kind == "add_read_folder":
            ui.emit({"type": "info", "text": agent.access.add_read_folder(str(msg.get("path") or ""))})
        elif kind == "trust_env":
            ui.emit({"type": "info", "text": agent.access.set_env_trusted(bool(msg.get("on")))})
        elif kind == "access_status":
            folders = [str(f) for f in agent.access.read_folders()]
            ui.emit({"type": "access", "read_folders": folders, "env_trusted": agent.access.env_trusted(),
                     "env_read_allowed": agent.access.env_allowed()})
        elif kind == "undo":
            undone = agent.ws.undo_last()
            ui.emit({"type": "info", "text": f"reverted {undone}" if undone else "nothing to undo"})
        elif kind == "rollback":
            ui.emit({"type": "info", "text": agent.rollback_turn()})
        elif kind == "edit_message":
            edit_message(agent, orchestrator, msg)
        elif kind == "restore_checkpoint":
            if orchestrator is None or not hasattr(orchestrator, "restore_checkpoint"):
                ui.emit({"type": "error", "text": "Undo to a step needs the worker mode (mentat.orchestrator)."})
            else:
                ok, text = orchestrator.restore_checkpoint(str(msg.get("sha") or ""))
                ui.emit({"type": "info" if ok else "error", "text": f"Undo to step: {text}"})
        elif kind == "clear":
            # New chat is a normal chat; incognito is picked when a chat starts (New ghost chat).
            was_ghost = agent.incognito
            if was_ghost:
                agent.set_incognito(False)
                if orchestrator is not None:
                    orchestrator.transcript_dir = getattr(orchestrator, "saved_transcript_dir", None) \
                        or worker_log_dir(agent.session_file)
            else:
                agent.reset()
            agent.ssh.clear_session()
            if orchestrator is not None:
                orchestrator.clear()
            ui.emit({"type": "cleared"})
            if was_ghost:
                ui.emit({"type": "incognito", "on": False})
        elif kind in ("open_rules", "reset_rules"):
            path = ensure_user_rules(reset=kind == "reset_rules")
            agent._system()
            ui.emit({"type": "rules_file", "path": str(path), "reset": kind == "reset_rules"})
        elif kind == "open_worker_log":
            log = latest_worker_log(getattr(orchestrator, "transcript_dir", None))
            if log:
                ui.emit({"type": "open_path", "path": str(log)})
            else:
                ui.emit({"type": "info", "text": "No worker log yet. Logs are saved in orchestrator mode, "
                                                 "after a worker runs (not in incognito)."})
        elif kind == "reload_rules":
            agent._system()
        elif kind == "context":
            ui.emit(context_reply(agent, msg))
        elif kind == "list_rules":
            rules = [{"scope": "chat", **r} for r in getattr(ui, "chat_rules", [])]
            rules += [{"scope": "project", **r} for r in agent.access.command_rules()]
            rules += [{"scope": "global", "kind": "prefix", "rule": r} for r in agent.access.allowed_commands]
            ui.emit({"type": "rules", "rules": rules, "project": str(agent.ws.root)})
        elif kind == "revoke_rule":
            scope, rk, rule = str(msg.get("scope")), str(msg.get("kind")), str(msg.get("rule") or "")
            if scope == "chat":
                ui.chat_rules[:] = [r for r in ui.chat_rules if not (r["kind"] == rk and r["rule"] == rule)]
            elif scope == "project":
                agent.access.remove_command_rule(rk, rule)
            elif scope == "global":
                agent.access.remove_global_command(rule)
                if rule in ui.allow:
                    ui.allow.remove(rule)
            ui.emit({"type": "info", "text": f"Removed approval: {rule}"})
        elif kind == "clear_history":
            agent.clear_history()
            ui.emit({"type": "sessions", "sessions": [], "changed": True})
        elif kind == "delete_sessions":
            ids = msg.get("ids") if isinstance(msg.get("ids"), list) else [msg.get("id")]
            agent.delete_sessions([str(i) for i in ids if i is not None])
            ui.emit({"type": "sessions", "sessions": agent.list_sessions(), "changed": True})
        elif kind == "set_history_days":
            try:
                agent.history_days = max(0, int(msg.get("days") or 0))
            except (TypeError, ValueError):
                agent.history_days = 0
            agent.prune_history()
        elif kind == "set_incognito":
            on = bool(msg.get("on"))
            if on and agent.incognito:
                agent.reset()  # New ghost chat while in one: a fresh ghost chat
                if orchestrator is not None:
                    orchestrator.clear()
                ui.emit({"type": "cleared"})
            elif agent.set_incognito(on):
                if orchestrator is not None:
                    orchestrator.clear()
                    if on:
                        orchestrator.saved_transcript_dir = orchestrator.transcript_dir
                        orchestrator.transcript_dir = None
                    else:
                        orchestrator.transcript_dir = getattr(orchestrator, "saved_transcript_dir", None) \
                            or worker_log_dir(agent.session_file)
                ui.emit({"type": "cleared"})
            ui.emit({"type": "incognito", "on": agent.incognito})
        elif kind == "list_sessions":
            ui.emit({"type": "sessions", "sessions": agent.list_sessions()})
        elif kind == "stats":
            ui.emit({"type": "stats", "stats": agent.get_stats()})
        elif kind == "load_session":
            sid = str(msg.get("id") or "").strip()
            if agent.incognito:
                # Opening a saved chat leaves incognito (the incognito chat is dropped, as on New chat).
                agent.set_incognito(False)
                if orchestrator is not None:
                    orchestrator.transcript_dir = getattr(orchestrator, "saved_transcript_dir", None) \
                        or worker_log_dir(agent.session_file)
                ui.emit({"type": "incognito", "on": False})
            visible = agent.load_history_session(sid)
            if visible is not None:
                ui.emit({"type": "cleared"})
                ui.emit({"type": "restored", "messages": visible})
            else:
                ui.emit({"type": "error", "text": "Could not load selected session."})
        elif kind == "compact":
            try:
                summary = agent.compact()
                ui.emit({"type": "usage", "prompt_tokens": 0, "context": agent.context})
                ui.emit({"type": "info", "text": "Compacted conversation."})
                ui.emit({"type": "done", "text": summary})
            except (OSError, RuntimeError) as e:
                ui.emit({"type": "error", "text": f"error compacting: {e}"})
        elif kind == "task":
            text = str(msg.get("text") or "").strip()
            images = msg.get("images") if isinstance(msg.get("images"), list) else None
            if not text and not images:
                continue
            if msg.get("steer_id") is not None:
                ui.steered([msg.get("steer_id")])
            try:
                if orchestrator is not None:
                    orchestrator.plan_only = agent.plan
                    req_text = text or "Inspect this image."
                    user_entry: dict = {"role": "user", "content": req_text}
                    if images:
                        user_entry["images"] = images
                    if isinstance(msg.get("mid"), str) and msg["mid"]:
                        user_entry["mid"] = msg["mid"][:64]
                    cp = rewind_mod.code_mark(orchestrator)
                    if cp is not None:
                        user_entry["cp"] = cp  # the code as it was: editing this message rolls back to here
                    agent.messages.append(user_entry)
                    if not orchestrator.busy:
                        agent.save_session()  # the request survives a crash or window reload mid-task
                        agent.mark_inflight(req_text)

                    def _on_worker_done(summary: str, was_cancelled: bool, worker_actions: list[dict],
                                        ask: str = req_text) -> None:
                        # re/re_ask: what this report answers, so a reload still shows its "replying to" header
                        # when the person wrote again before it landed (panel.js addReHead).
                        entry = {"role": "assistant", "content": summary, "re_ask": ask[:200]}
                        title = getattr(orchestrator, "job_title", "")
                        if isinstance(title, str) and title:
                            entry["re"] = title
                        agent.messages.append(entry)
                        agent.save_session()
                        agent.clear_inflight()
                        if was_cancelled:
                            ui.emit({"type": "cancelled", "text": summary, "actions": worker_actions})
                        else:
                            ui.emit({"type": "done", "text": summary, "actions": worker_actions})

                    reply, worker_running = orchestrator.submit(req_text, images=images, on_done=_on_worker_done)
                    emoji = getattr(orchestrator, "reaction", None)
                    if isinstance(emoji, str) and emoji:
                        user_entry["reaction"] = emoji  # kept in the session JSON, shown under the bubble
                        ui.emit({"type": "reaction", "emoji": emoji})
                        agent.save_session()
                    if reply is not None and not worker_running:
                        agent.clear_inflight()  # answered directly, no work was started
                    if reply == "":  # the reaction was the whole answer
                        if not worker_running:
                            ui.emit({"type": "done", "text": "", "actions": [], "reacted": True})
                    elif reply is not None:
                        agent.messages.append({"role": "assistant", "content": reply})
                        agent.save_session()
                        if worker_running:
                            ui.emit({"type": "orch_reply", "text": reply})
                        else:
                            ui.emit({"type": "done", "text": reply, "actions": []})
                    continue
                else:
                    if isinstance(msg.get("mid"), str) and msg["mid"]:
                        agent.next_mid = msg["mid"][:64]
                    agent.claims_pending = bool(msg.get("_counted"))
                    agent.mark_inflight(text or "Inspect this image.")
                    try:
                        out = agent.run(text or "Inspect this image.", images=images)
                    finally:
                        agent.clear_inflight()
                    cancelled = agent.was_cancelled
                    actions = agent.actions
                if cancelled:
                    ui.emit({"type": "cancelled", "text": out, "actions": actions})
                else:
                    ui.emit({"type": "done", "text": out, "actions": actions,
                             "unfinished": unfinished_edits(actions, _edit_root(agent))})
            except (OSError, RuntimeError) as e:
                ui.emit({"type": "error", "text": f"error talking to Ollama: {e}"})
    return 0


def default_allow() -> list[str]:
    """Read-only inspection and test/lint commands safe to run without asking. Override with --allow."""
    return [
        # Test, typecheck & lint runners
        "pytest", "uv run pytest", "uv run --group dev pytest", "uv run ruff", "uv run mypy",
        "python -m pytest", "python3 -m pytest", "python -m unittest", "python3 -m unittest",
        "npm test", "npm run test", "npm run lint", "npm run typecheck", "npx tsc --noEmit",
        "pnpm test", "pnpm run test", "pnpm run lint", "pnpm run typecheck", "pnpm exec tsc --noEmit",
        "node --test", "node --check", "python3 -m py_compile", "python -m py_compile", "ruff check", "mypy", "flake8",
        "cargo test", "cargo check", "go test", "go vet",
        # Git read-only
        "git status", "git diff", "git log", "git show", "git branch",
        "git tag", "git rev-parse", "git ls-files", "git remote -v",
        # Read-only shell inspection (chain/redirect guard blocks ; && | >)
        "grep", "rg", "cat", "ls", "head", "tail", "wc", "find", "tree",
        "file", "stat", "pwd", "which", "diff", "jq", "uname", "whoami",
    ]


def sysops_allow() -> list[str]:
    """Read-only Linux diagnostic commands safe to run without prompting in --sysops mode."""
    return ["systemctl status", "journalctl -n", "df -h", "free -h", "ss -tulpn",
            "nginx -t", "docker ps", "uname -a", "uptime", "ip addr", "lsblk"]


def split_allow(text: str | None, sysops: bool = False) -> list[str]:
    if text is None:
        return sysops_allow() if sysops else default_allow()
    return [a.strip() for a in text.split(",") if a.strip()]


__all__ = ["Agent", "JsonUI", "PROFILES", "TerminalUI", "Workspace", "json_repl", "local_only", "repl", "session_path", "split_allow", "sysops_allow", "shlex"]
