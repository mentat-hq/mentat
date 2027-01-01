"""The Workspace: the folder the worker may read and edit, its file and command tools, and the helpers only they use. Moved out of agent.py unchanged (issue 350)."""
from __future__ import annotations

import ast
import contextlib
import difflib
import errno
import functools
import getpass
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Collection
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING
from . import access as access_mod
from . import outline as outline_mod
from . import plan as plan_mod
from . import prtext as pr_mod
from . import worktree as worktree_mod, worktrees
from . import runsteps
from .cmdoutput import Output
from . import bigfile, envrc, outside, sietch, signin, sites, difftext, edittx, lineends, links, main_guard
from . import chartpage, private, secretscan
from . import themecheck
from .erg import tool as chart_tool
from .erg.duck import DataError
from .erg.keep import PHRASES
from .toolfmt import CALL_TAGS

if TYPE_CHECKING:
    from .agent import TerminalUI
from . import ssh as ssh_mod
from .cmdrules import GIT
from .approvals import (auto_zones, ReadOnly, _auto_allowed, _in_scratch, approved_argv, each_command, guard_log, in_hands_off, outside_path, read_guard_log,
                        runs_most, runs_unasked, sandbox_argv, scratch_for, scratch_note, scratch_path, sandbox_ready)


SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache",
             "dist", "build", ".next", ".cache", ".tox", ".idea", ".vscode"}

MAX_TOOL_OUTPUT = 8000  # characters of a tool result sent to the model
JSL = Path(__file__).with_name("jsl-python.md")  # where JMP's language and pandas give different numbers
COMMAND_NOTES = 2500    # room beside a command's output for its exit code, its notes and the end of a first try

MAX_COMMAND_SECONDS = 1800  # hard ceiling on any run_command timeout, whatever the model asks for

HEARTBEAT_SECONDS = 5  # how often a long tool run or a wait on the person tells the panel it's alive


def _expand_braces(pat: str, limit: int = 32) -> list[str]:
    """Expand simple {a,b} brace groups in a glob pattern."""
    m = re.search(r"\{([^{}]+)\}", pat)
    if not m or "," not in m.group(1):
        return [pat]
    out: list[str] = []
    pre, post = pat[:m.start()], pat[m.end():]
    for opt in m.group(1).split(","):
        for sub in _expand_braces(pre + opt + post, limit - len(out)):
            out.append(sub)
            if len(out) >= limit:
                return out
    return out


def _glob_to_regex(pat: str) -> re.Pattern[str]:
    """Translate a POSIX glob (supporting **, *, ?, [abc], [!abc]) into a compiled regex."""
    out: list[str] = ["^"]
    i, n = 0, len(pat)
    while i < n:
        if pat[i:i + 3] == "**/":
            out.append("(?:.*/)?")
            i += 3
        elif pat[i:i + 2] == "**":
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        elif pat[i] == "[":
            j = i + 1
            if j < n and pat[j] in ("!", "^"):
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                out.append(r"\[")
                i += 1
            else:
                body = pat[i + 1:j]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body.replace("\\", r"\\") + "]")
                i = j + 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def _compile_glob(glob: str):
    """Compile an rg-style -g glob for the non-rg search() fallback (paths, **, !negation, {a,b})."""
    neg = glob.startswith("!")
    raw = (glob[1:] if neg else glob).replace("\\", "/")
    if raw.startswith("./"):
        raw = raw[2:]
    raw = raw.lstrip("/")
    has_slash = "/" in raw
    rxs = [_glob_to_regex(p) for p in _expand_braces(raw)]

    def _match(name: str, rel_start: str, rel_root: str) -> bool:
        if has_slash:
            hit = any(rx.match(rel_start) or rx.match(rel_root) for rx in rxs)
        else:
            hit = any(rx.match(name) for rx in rxs)
        return (not hit) if neg else hit

    return _match

def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill a command and everything it started (it runs in its own session/process group). A program that detached itself
    for good, like a daemon, goes on."""
    others = _started_by(proc.pid) if proc.returncode is None else []   # first: what is orphaned can't be told apart any more
    try:
        if os.name != "nt":
            os.killpg(proc.pid, 9)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass
    for pid in others:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _started_by(pid: int) -> list[int]:
    """The programs below this one, also those with a session of their own (`setsid`). Linux only."""
    found, look = [], [pid]
    while look:
        at = look.pop()
        try:
            below = [int(p) for f in Path(f"/proc/{at}/task").glob("*/children") for p in f.read_text().split()]
        except (OSError, ValueError):
            continue
        found += below
        look += below
    return found

_WARNING_RX = re.compile(r"\bwarn(?:ing)?s?\b|\w+Warning\b", re.I)

def fit_result(tool: str, result: str) -> str:
    """A tool's answer as the model gets it. run_command cuts its own output and adds its exit code and its notes to that,
    so cutting at the same length again took the last lines, often the test result. A command's answer keeps both ends:
    the exit code is in the first lines, also after a second try."""
    if tool not in ("run_command", "remote_exec", "remote_job_status"):
        return result if len(result) <= MAX_TOOL_OUTPUT else result[:MAX_TOOL_OUTPUT] + "\n...(cut; read a smaller part)"
    if len(result) <= MAX_TOOL_OUTPUT + COMMAND_NOTES:
        return result
    head = result[:COMMAND_NOTES]
    return f"{head[:head.rfind(chr(10))] if chr(10) in head else head}\n...(output cut here)...\n{result[-MAX_TOOL_OUTPUT:]}"


def warning_note(output: str) -> str:
    """A reminder appended to command output that contains warnings, so small models don't skip them."""
    if not _WARNING_RX.search(output):
        return ""
    return ("\nNOTE: this output contains warnings. Warnings are never ignored: fix them, or name each one "
            "in your summary and say why it stays.")

def add_commit_trailer(command: str, who: str) -> str:
    """Add a Co-Authored-By trailer to the first `git commit` in a command (shown to the person before it runs)."""
    if f"Co-Authored-By: {who}" in command:   # a line the model made up doesn't stand in for the real one
        return command
    return re.sub(GIT + r"\s+commit\b", lambda m: m.group(0) + " --trailer " + shlex.quote(f"Co-Authored-By: {who}"),
                  command, count=1)

_CREDIT = r"Co-Authored-By: mentat(?: \([^()\"'\\\n]*\))? <[^<>\"'\\\n]*>"   # mentat's own, not a person of that name
_MADE_UP_CREDIT = re.compile(rf"""\s+(?:-m|--message|--trailer)[ =]?(["']){_CREDIT}\1(?=\s|$)|\n\s*{_CREDIT}(?=\s*(?:["'\n]|$))""", re.I)
_HAS_MESSAGE = re.compile(r"\s(?:-[a-zA-Z]*[mFC](?![a-zA-Z])|--(?:message|file|amend|reuse-message|no-edit)(?![a-zA-Z-]))")


def without_credit(command: str) -> str:
    """Credit lines are switched off: a commit without the one that the model wrote by itself. One with no other message stays."""
    if not (m := re.search(GIT + r"\s+commit\b", command)):
        return command
    if re.search(r">[^&\n]*<<|<<[^\n]*>", command[m.end():]):
        return command   # a file written after the commit may hold the line on purpose
    rest = _MADE_UP_CREDIT.sub("", command[m.end():])
    return command[:m.end()] + rest if _HAS_MESSAGE.search(rest) else command


_LINE_NO_RX = re.compile(r"^ *\d+(?: |$)")

_SHOWING_RX = re.compile(r"^\.\.\.\(showing lines \d+-\d+ of \d+")

def _lead_ws(line: str) -> str:
    return line[:len(line) - len(line.lstrip(" \t"))]


def _shift_line(line: str, old_lead: str, matched_lead: str) -> str:
    if not line.strip() or old_lead == matched_lead:
        return line
    if matched_lead.startswith(old_lead):
        return matched_lead[len(old_lead):] + line
    if old_lead.startswith(matched_lead):
        cut = old_lead[len(matched_lead):]
        if line.startswith(cut):
            return line[len(cut):]
        ws = _lead_ws(line)
        return line[min(len(ws), len(cut)):]
    if line.startswith(old_lead):
        return matched_lead + line[len(old_lead):]
    return line


def _reindent_replacement(matched_lines: list[str], old_lines: list[str], new: str) -> str:
    """Shift `new`'s indentation by the leading-whitespace delta between `matched_lines` and `old_lines`."""
    if not new:
        return new
    pairs = [(ml, ol) for ml, ol in zip(matched_lines, old_lines) if ol.strip()]
    if not pairs:
        return new
    m0, o0 = _lead_ws(pairs[0][0]), _lead_ws(pairs[0][1])
    if m0 == o0:
        return new
    new_lines = lineends.split(new, ends=True)
    first_new = next((i for i, ln in enumerate(new_lines) if ln.strip()), None)
    if first_new is None:
        return new
    n0 = _lead_ws(new_lines[first_new])
    if n0 == m0:
        return new
    rest_new = [ln for ln in new_lines[first_new + 1:] if ln.strip()]
    if (len(pairs) >= 2 and all(_lead_ws(ml) == _lead_ws(ol) for ml, ol in pairs[1:])
            and n0 == o0 and (not rest_new or _lead_ws(rest_new[0]) == _lead_ws(pairs[1][0]))):
        out = list(new_lines)
        out[first_new] = _shift_line(out[first_new], o0, m0)
        return "".join(out)
    if o0.startswith(m0) and not n0.startswith(o0[len(m0):]):
        if m0.startswith(n0):
            return "".join(_shift_line(ln, n0, m0) for ln in new_lines)
        return new
    if m0.startswith(o0) and not n0.startswith(o0):
        if m0.startswith(n0):
            return "".join(_shift_line(ln, n0, m0) for ln in new_lines)
        return new
    return "".join(_shift_line(ln, o0, m0) for ln in new_lines)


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

_NUMBER_NOTE = "\nnote: removed read_file line numbers from the new text. Never copy them into files."


def drop_line_numbers(new: str, text: str) -> tuple[str, str]:
    """Take read_file's number off each line of new that is a copy of a line of the file, as it was or changed a little
    (#738: one line of an edit was written as "    1 hi"). read_file shows line n as f"{n:5} {line}", so the number says
    which line was copied: one that belongs to the text has no such line behind it. Returns the text and a note."""
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    out = []
    for ln in new.split("\n"):
        m = re.match(r" *(\d+) ", ln)
        n = int(m.group(1)) if m else 0
        if m and 0 < n <= len(lines) and m.group(0) == f"{n:5} " and not lines[n - 1].startswith(m.group(0)):
            rest, was = ln[m.end():], lines[n - 1]
            if rest.rstrip("\r") == was or (was.strip() and difflib.SequenceMatcher(
                    None, rest.strip(), was.strip(), autojunk=False).ratio() >= 0.6):
                ln = rest
        out.append(ln)
    done = "\n".join(out)
    return done, _NUMBER_NOTE if done != new else ""


BIG_WRITE = 12000  # characters (~4k tokens, over a minute to generate here)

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
    call = ssh_call(command)
    return call and (call[0], call[2])

def ssh_call(command: str) -> tuple[str, int, str] | None:
    """The same with the port it names, 22 when it names none."""
    try:
        w = shlex.split(command)
    except ValueError:
        return None
    if not w or w[0].rsplit("/", 1)[-1] != "ssh":
        return None
    i, host, port, runs = 1, "", "", ""
    while i < len(w):
        a = w[i]
        if a == "--":
            i += 1
            break
        if a.startswith("-") and len(a) > 1:
            opt = next((k for k, c in enumerate(a) if c in _SSH_OPTS_WITH_VALUE), 0)   # -p 22, -p22, -Tp 22
            value = a[opt + 1:] or " ".join(w[i + 1:i + 2])
            if opt and (a[opt] == "p" or a[opt] == "o" and re.match(r"(?i)\s*port\b", value)):
                port = port or re.sub(r"\D", "", value)   # ssh keeps the first
            if opt and a[opt] == "o" and (m := re.match(r"(?i)\s*remotecommand[\s=]+(.+)", value)):
                runs = runs or m[1]
            i += 2 if opt == len(a) - 1 else 1
            continue
        if host:
            break
        host, i = a, i + 1   # options may follow the host too
    if not host and i < len(w):   # after --
        host, i = w[i], i + 1
    if not host:
        return None
    host = host.split("@")[-1].removeprefix("ssh://").rstrip("/")
    if host.count(":") == 1 or "]:" in host:
        host, _, at = host.rpartition(":")
        port = port or at
    return host.strip("[]"), int(port) if port.isdecimal() else 22, " ".join(w[i:]) or runs

def ssh_batch_mode(command: str) -> str:
    """ssh can't answer password prompts here; BatchMode makes it fail fast and clearly instead."""
    stripped = command.lstrip()
    if re.match(r"ssh\s", stripped) and "batchmode" not in command.lower():
        return command[: len(command) - len(stripped)] + "ssh -o BatchMode=yes " + stripped[4:].lstrip()
    return command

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

_CD_FIRST = re.compile(r"""cd[ \t]+(?:'(/[^'\n]*)'|"(/[^"$`\\\n]*)"|(/[\w/.@%+,=~-]*|\./?))[ \t]*(?:&&|;(?!;))[ \t\n]*(?=\S)""")

def drop_cd_here(command: str, root: Path) -> str:
    """`cd <root> && pytest` without the cd: commands start in root anyway, and `pytest` alone may need no approval.
    A cd to any other folder stays, and so does a path with `..`, which the shell may read differently."""
    m = _CD_FIRST.match(command)
    path = Path(next(filter(None, m.groups()))) if m else None
    try:
        if path is None or ".." in path.parts or not (root / path).samefile(root):
            return command
    except (OSError, ValueError):
        return command
    return command[m.end():]

def cd_by_name(command: str, root: Path) -> str:
    """`cd /home/me/etl && pytest` as `cd etl && pytest`, where root links to that project: the rules for `cd etl` hold."""
    m = _CD_FIRST.match(command)
    path = Path(next(filter(None, m.groups()))) if m else None
    if path is None or ".." in path.parts or not links.of(root) or root not in (named := links.back(root, path)).parents:
        return command
    return f"cd {shlex.quote(named.relative_to(root).as_posix())} && {command[m.end():]}"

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

NOT_STARTED = "STOPPED by the person before the command ran. Nothing happened."
NOT_ON_TARGET = "error: NOT RUN:"  # the task's own branch can't be opened
GHOST = "ghost chat"  # what git says instead of the request, which must not be saved


def diff_from_undo(root: Path, undo: list[tuple[Path, str | None]], max_chars: int = 12000) -> str:
    """A unified diff of everything this run changed: first saved version of each file vs now."""
    first: dict[Path, str | None] = {}
    for p, old in undo:
        first.setdefault(p, old)
    parts = []
    for p, old in first.items():
        try:
            new = lineends.shown(p) if p.exists() else ""
        except OSError:
            continue
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            rel = str(p)
        d = difftext.unified(old or "", new, rel, context=2)
        if d:
            parts.append(d)
    out = "\n".join(parts)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n...(diff cut)"
    return out


ALONE = " Run the test command alone, with nothing after it: `| tail` and the like hide whether it passed."


HIDDEN_MOVED = "error: nothing written. A hidden value can only stay in its own line as it is, not be moved or renamed."


@dataclass
class Workspace:
    root: Path
    ui: TerminalUI
    undo: list[tuple[Path, str | None]] = field(default_factory=list)
    # undo's index -> the text before and after that edit, as on disk (None: no file)
    undo_raw: dict[int, tuple[bytes | None, bytes | None]] = field(default_factory=dict)
    places: dict[Path, Path] = field(default_factory=dict)   # where each edited file really is
    branch_note: str = ""  # the news of a worktree or branch, until an edit's result has told the model
    unread: set[Path] = field(default_factory=set)  # changed under an edit: no write_file over it before a read of all of it
    known: dict[Path, str] = field(default_factory=dict)  # each file as the model last read or wrote it (_mark)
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
    asked: str = ""  # how far the person wants the work taken: "commit", "push" or "pr" (facts.asked)
    branch_hint: str = ""  # names the worktree's branch (the job title); else task_hint
    ghost: bool = False  # ghost chat: don't quote the request in git or save SSH users
    target_branch: str = ""  # existing branch to work on (e.g. a PR head branch)
    worktree: "worktree_mod.Worktree | worktrees.Trees | None" = None   # Trees: root is a folder of links (links.py)
    no_worktree: set = field(default_factory=set)  # projects there that can't have one: edited in the checkout, on a branch
    home: Path | None = None
    on_reroot: object = None  # called with no args after the root moves into the worktree
    on_worktree: object = None  # called with the new Worktree as soon as it exists (the chat remembers it at once)
    # Checks run in this task ({command: (passed, result line)}), for the PR's "How it was tested" (prtext).
    checks_seen: dict = field(default_factory=dict)
    stopped_sends: int = 0  # searches and posts that private.py refused
    checks_epoch: dict = field(default_factory=dict)  # {command: len(undo)} so PR body shows final-epoch checks only
    pushed: set = field(default_factory=set)  # HEAD at each `git push` that worked: a shallow clone has no other trace of it
    tests_ok_at: int | None = None  # len(undo) when a test run last passed: PR create/merge waits for one after edits
    issues_read: list = field(default_factory=list)  # messages and `gh issue ...` output: issue numbers a PR may name
    seen: private.Seen = field(default_factory=private.Seen)  # figures from read files, which no search may hold
    _data_home: "tempfile.TemporaryDirectory | None" = None
    drawn: dict | None = None  # the chart that the last answer about data is made of (chartpage.py)
    data_for: tuple = (None, False)  # a task, and whether there is a data file for it (erg/tool.py)
    prepush_failed_at: int | None = None  # len(undo) when scripts/prepush.sh failed: blocks PR create/merge until fixed
    pr_rejects: int = 0  # PR texts sent back as walls; after one, the harness cleans the next one up itself
    # Edit transactions (edittx): each edit is compiled/imported/tested on save and undone if it broke what worked.
    edit_check: "edittx.EditCheck | None" = None
    check_env: dict = field(default_factory=dict)  # {variable: dirs put in front} for mentat's own check (checks.run)
    ran_in: list | None = None       # the write sandbox (its folders) of the last command, None: it ran outside one
    check_zones: list | None = None  # the same for mentat's own pytest check
    tests_ok_in: dict = field(default_factory=dict)  # {project: its _last_edit when its tests last passed}, in a folder of projects
    edit_reverts: list = field(default_factory=list)  # [{path, why}] edits the harness undid in this task
    steps: runsteps.Steps | None = None     # the files before and after each step of this run
    before_change: Callable[[], None] | None = None     # called right before each step that may change files

    def final_checks(self, project: str = "") -> dict:
        """Only checks from the current edit epoch (plus any checks injected without an epoch). Of one project: its own
        checks since its last edit, by the names they have there."""
        if project:
            since = self._last_edit(project)
            return {self._checked(k)[1]: v for k, v in self.checks_seen.items()
                    if self._checked(k)[0] == project and self.checks_epoch.get(k, since) >= since}
        epoch = len(self.undo)
        return {k: v for k, v in self.checks_seen.items()
                if k not in self.checks_epoch or self.checks_epoch[k] == epoch}

    def _checked(self, label: str) -> tuple[str, str]:
        """(project, check) of a name in checks_seen: "pytest -q in etl". A check may have " in " of its own."""
        check, _, name = label.rpartition(" in ")
        return (name, check) if name in projects.inside(self.root) else ("", label)

    def _last_edit(self, project: str = "") -> int:
        """len(undo) right after the last edit, of this project in a folder of projects. 0 without one."""
        if not project:
            return len(self.undo)
        mine = [(folder / project).resolve() for folder in {self.root, self.home or self.root}]   # an edit from before a worktree too
        return next((i for i in range(len(self.undo), 0, -1) if any(self.undo[i - 1][0].resolve().is_relative_to(m) for m in mine)), 0)

    def tests_passed(self, project: str = "") -> bool:
        """Has a test run passed since the last edit? In a folder of projects: of this one."""
        if projects.inside(self.root):
            return self.tests_ok_in.get(project, -1) >= self._last_edit(project)
        return self.tests_ok_at == len(self.undo)

    def _shares(self, project: str) -> list[str]:
        """The projects a pull request from this one covers: itself, and other folders of the same repository."""
        top = worktree_mod.toplevel(self.root / project)
        return [n for n in projects.inside(self.root) if n == project or top and worktree_mod.toplevel(self.root / n) == top]

    def _checks_missing(self, project: str, then: str) -> str:
        """Why a pull request can't be opened or merged yet: checks since the last edit. Without a project: of every one edited."""
        names = projects.inside(self.root)
        covered = self._shares(project) if project else names
        failed = [n for n in covered if any("prepush.sh" in c and not ok for c, (ok, _) in self.final_checks(n).items())]
        if failed or not names and self.prepush_failed_at == len(self.undo):
            return ("error: [fix-arg] NOT RUN: scripts/prepush.sh failed since your last edit — "
                    "fix the failure and re-run scripts/prepush.sh until it exits 0 before opening/merging the PR." + ALONE)
        untested = [n for n in covered if self._last_edit(n) and not self.tests_passed(n)]
        if untested:
            return (f"error: [fix-arg] NOT RUN: run the tests of {' and '.join(untested)} first, each from its own folder "
                    f"(`cd {untested[0]} && <its test command>`): none has passed there since your last edit. Push any fix, then {then}.{ALONE}")
        if not names and self.undo and not self.tests_passed():
            return ("error: [fix-arg] NOT RUN: run the project's tests first (for example `uv run --group dev "
                    f"pytest -q -n auto`): no test run has passed since your last edit. Push any fix, then {then}.{ALONE}")
        return ""

    def _project_of(self, command: str) -> str:
        """The project of a folder of projects that all of a command runs in, `cd etl && ...`. "" for none, or when it moves on."""
        m = re.match(r"""cd\s+(['"]?)(?:\./)?([^/'"&;|]+?)(/[^'"&;|]*)?\1\s*(?:&&|;)""", command)
        if not m or m[2] not in projects.inside(self.root) or ".." in (m[3] or ""):
            return ""
        rest = re.sub(r"""'[^']*'|"(?:\\.|[^"\\])*\"""", "", command[m.end():])   # words in a text are no commands
        return "" if re.search(r"(?:^|[\s;&|(])(?:cd|pushd|popd)(?=\s|$)|\bgit\s+-C", rest) else m[2]

    def adopt_worktree(self, wt: "worktree_mod.Worktree") -> None:
        """Work in an existing worktree (an earlier worker's) from the start."""
        self.home = self.home or self.root
        self.worktree = wt
        was, self.root = self.root, wt.root
        if was != self.root:   # a folder of links comes here once for each project, and its names stay
            # What the person saved just before is in the copy too, by its new name. A save can come in meanwhile: list() first.
            self.unread.update([links.back(self.root, self._from_home(p)) for p in list(self.unread)])
            self.known |= {links.back(self.root, self._from_home(p)): m for p, m in self.known.items()}
        if getattr(wt, "asked", "") == self.target_branch:
            self.target_branch = ""   # there is no such branch: what the worker pushes is the new one
        if isinstance(wt, worktrees.Trees):
            self.no_worktree |= set(wt.plain)
            if self.access is not None:
                self.access.trees = [wt.root, *(t.path for t in wt.each().values())]
        if callable(self.on_reroot):
            self.on_reroot()

    def ensure_worktrees(self, names: list[str]) -> tuple[bool, str]:
        """ensure_worktree for these projects of a folder of links: before the first edit in one, or a command that may write."""
        home = self.home or self.root
        trees, moved, notes, refused = self.worktree or worktrees.Trees.start(home, self.target_branch), [], "", ""
        for name in names:
            if name in trees.trees or name in self.no_worktree:
                continue
            ok, why = trees.ensure(name, GHOST if self.ghost else self.branch_hint or self.task_hint)
            if ok:
                moved.append(name)
                continue
            if no := self._not_on_target(why, name):
                refused = no
                continue
            self.no_worktree.add(name)
            trees.plain.append(name)
            if why != "not a git repository":
                self.ui.info(f"(no worktree for {name}: {why}; working in the checkout)")
        if moved:
            self.adopt_worktree(trees)
            if callable(self.on_worktree):
                self.on_worktree(trees)
            on = ", ".join(f"{n} on branch {trees.trees[n].branch}" for n in moved)
            notes = (f"Working in a separate git worktree of {on}, so the person's checkout stays as it was. The paths stay the "
                     "same; mentat commits a checkpoint after each finished step.")
            self.ui.info("(" + notes + ")")
            emit = getattr(self.ui, "emit", None)
            if callable(emit):
                emit({"type": "worktree", **trees.to_dict(), "base": "start"})
            notes = "\nnote: " + notes
        if refused:
            return False, refused
        for name in names:
            if name in self.no_worktree:
                ok, note = self.ensure_branch(self.root / name)
                if not ok:
                    return False, note
                notes += note
        return True, notes

    def _to_move(self, command: str) -> list[str]:
        """The projects a command may change: those it names, else all. Without those that moved."""
        every = links.of(self.home or self.root)
        named = [n for n, real in every.items() if str(real) in command or re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", command)]
        return [n for n in named or every if n not in self.no_worktree and not (self.worktree and n in self.worktree.trees)]

    def _not_on_target(self, why: str, project: str = "") -> str:
        """The task is for a branch that can't be opened, and another one is checked out: nothing is changed on that one.
        "" when the work may go on in the checkout."""
        folder, of = self.root / project, f" of {project}" if project else ""
        if self.target_branch in ("", "main", "master") or why == "not a git repository" \
                or self._git("rev-parse", "--abbrev-ref", "HEAD", cwd=folder) == (0, self.target_branch):
            return ""
        self.ui.info(f"(no worktree for branch {self.target_branch}{of}: {why}; nothing was changed)")
        return (f"{NOT_ON_TARGET} the task is for branch {self.target_branch}{of}, and mentat couldn't open it in a worktree "
                f"({why}). Nothing was changed on another branch. Tell the person.")

    def ensure_worktree(self) -> tuple[bool, str]:
        """Before the first change: move the work into a new worktree. Not a git repo (or it can't be made):
        fall back to editing here, with the main-branch guard, but never when the task names a branch. (ok, note for
        the model)."""
        if not self.use_worktree or self.worktree is not None:
            return True, ""
        hint, missing = GHOST if self.ghost else self.branch_hint or self.task_hint, ""
        wt, why = worktree_mod.create(self.root, hint, branch=self.target_branch or None)
        if wt is None and self.target_branch and why.endswith("not found"):
            missing = f"There is no {why.removesuffix(' not found')} here, so this is a new one: push it with `git push -u origin HEAD`. "
            wt, why = worktree_mod.create(self.root, hint)
            if wt is not None:
                wt.asked = self.target_branch
            else:
                self.target_branch = ""
        if wt is None and (refused := self._not_on_target(why)):
            return False, refused
        if wt is None:
            self.use_worktree = False
            if why != "not a git repository":
                self.ui.info(f"(no worktree: {why}; working in the checkout)")
            return self.ensure_branch()
        self.adopt_worktree(wt)
        if callable(self.on_worktree):
            self.on_worktree(wt)
        if wt.detached:
            note = (f"Working in a detached git worktree, {wt.path}, at branch {wt.branch}'s tip "
                    f"(that branch is checked out in another worktree; don't check it out here or touch that "
                    f"checkout). Commit here and push with `git push origin HEAD:{wt.branch}`; mentat commits "
                    "a checkpoint after each finished step.")
        else:
            note = (f"{missing}Working in a separate git worktree, {wt.path}, on branch {wt.branch}, so the person's checkout "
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
        was = worktree_mod.heads(self.worktree)
        cp = worktree_mod.checkpoint(self.worktree, GHOST if self.ghost else label, self.attribution)
        if cp is None and (what := worktree_mod.unfinished(self.worktree)):
            self.ui.info(f"No undo point yet: a {what} is not finished. The next one comes after it.")
        elif cp is None and worktree_mod.dirty(self.worktree):
            self.ui.info("mentat couldn't save an undo point for the last changes: git didn't take them.")
        if cp:
            self._tell_secrets(was)
        if cp and callable(self.on_worktree) and isinstance(self.worktree, worktrees.Trees):
            self.on_worktree(self.worktree)   # the chat keeps its undo points
        if cp and self.ghost:
            cp["label"] = label  # the panel still names the step
        emit = getattr(self.ui, "emit", None)
        if cp and callable(emit):
            emit({"type": "checkpoint", "branch": self.worktree.branch, **cp})
        return cp

    def _tell_secrets(self, was: dict[Path, str]) -> None:
        """An undo point is a commit in the person's own repository, and no hook looks at it. Leaving a file out would end its undo."""
        found, now = [], worktree_mod.heads(self.worktree)
        for at, (name, sha) in now.items():
            try:
                found += [f"{name}/{f}" if len(now) > 1 else str(f) for f in secretscan.scan_commit(at)] if (name, sha) != was.get(at) else []
            except OSError as e:
                self.ui.info(f"mentat couldn't look for secrets in the last undo point: {str(e)[:120]}")
        if found:
            self.ui.info(f"The last undo point holds what looks like a secret: {', '.join(found[:5])}. It is a commit on this computer only. "
                         "Before you push or merge its branch yourself, take the secret out and squash the commits.")

    def _from_home(self, p: Path) -> Path:
        """An absolute path into the person's checkout (seen before the move) points into the worktree instead."""
        if self.home is None or self.worktree is None:
            return p
        if isinstance(self.worktree, worktrees.Trees):
            was = p if worktree_mod.inside_worktree_dir(p) else links.back(self.home, p)
            return self.root / was.relative_to(self.home) if was == self.home or self.home in was.parents else was
        if (p == self.home or self.home in p.parents) and not worktree_mod.inside_worktree_dir(p):
            return (self.root / p.relative_to(self.home)).resolve()
        return p

    def _git(self, *args: str, cwd: Path | None = None) -> tuple[int, str]:
        try:
            r = subprocess.run(sietch.git_words(args, cwd or self.root), cwd=cwd or self.root, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as e:
            return 1, str(e)
        return r.returncode, (r.stdout or r.stderr).strip()

    def ensure_branch(self, folder: Path | None = None) -> tuple[bool, str]:
        """Rule 1 enforced by the harness, not left to the model: never edit on main/master or the default
        branch. Moves the work (with any uncommitted changes) onto a new branch first.
        `folder` is a repository in mentat's folder, for a folder of projects. (ok, note)."""
        if not self.branch_guard:
            return True, ""
        code, branch = self._git("rev-parse", "--abbrev-ref", "HEAD", cwd=folder)
        if code != 0 or not branch or branch == "HEAD":
            return True, ""  # not a git repo, no commits yet, or detached: nothing to protect
        _, head = self._git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=folder)
        default = head.split("/", 1)[1] if head.startswith("origin/") else ""
        if branch not in ("main", "master") and branch != default:
            return True, ""
        where = f" of {folder.name}" if folder else ""
        if folder and self.target_branch not in ("", "main", "master", default) and self._git("switch", self.target_branch, cwd=folder)[0] == 0:
            return True, f"\nnote: Working on {folder.name}'s branch {self.target_branch}."
        hint = GHOST if self.ghost else re.sub(r"^\s*original request:\s*", "", plan_mod.request_of(self.task_hint), flags=re.I)
        words = re.findall(r"[a-z0-9]+", hint.lower())[:5] or ["task"]
        base = "mentat/" + "-".join(words)[:40].strip("-")
        name, n = base, 2
        while self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}", cwd=folder)[0] == 0:
            name, n = f"{base}-{n}", n + 1
        code, out = self._git("switch", "-c", name, cwd=folder)
        if code != 0:
            return False, (f"error: not editing on {branch}{where}: the rules say never to work on {branch}, and mentat "
                           f"couldn't create a branch ({out[:200]}). Tell the person and ask how to continue.")
        note = (f"Moved this work off {branch}{where} onto a new branch, {name} (rule: never work on {branch}). "
                "Uncommitted changes came along.")
        self.ui.info(note)
        return True, "\nnote: " + note

    def main_git_guard(self, command: str) -> str:
        """'' when the command is fine, else a NOT RUN message: no commits or merges on main/master or the default
        branch, and no push to it, in whichever repository its git runs. MENTAT_ALLOW_MAIN=1 turns it off."""
        if not self.branch_guard or "git" not in command:
            return ""
        return main_guard.Guard(self.root, self._git, self.home).check(self._in_worktree(command))

    def _in_worktree(self, command: str) -> str:
        """The command as it will run: a path into the person's checkout, seen before the move, is one in the worktree."""
        if self.worktree is None or self.home is None:
            return command
        there = {self.home: self.root}
        if isinstance(self.worktree, worktrees.Trees):
            there |= {real: self.root / name for name, real in links.of(self.home).items()}
        for was, now in there.items():
            command = re.sub(re.escape(str(was)) + r"(?!/\.mentat/worktrees)(?=[/\s'\"]|$)", lambda m, now=now: str(now), command)
        return command

    def raw_path(self, rel: str, new: bool = False) -> Path:
        name = Path(rel or ".").expanduser()
        linked = links.of(self.root)
        p = (Path(os.path.normpath(self.root / name)) if linked else self.root / name).resolve()   # etl/../frontend by its names
        if self.worktree is not None and self.home is not None and not name.is_absolute() and not linked:
            # `../frontend` leaves the worktree and lands beside it, in the project's .mentat: the person's folder beside
            # the project is meant, as it was before the move. Further up both readings can hold: the one that exists.
            top, before = self.worktree.path.resolve(), (self.home / name).resolve()
            if not p.is_relative_to(top) and (p.is_relative_to(top.parents[1])
                                              or not p.parent.exists() and before.parent.exists()):
                p = before
        return scratch_path(self.ui, links.back(self.root, self._from_home(p)), new)

    def path(self, rel: str, write: bool = False, new: bool = False) -> Path:
        if write and CALL_TAGS.search(rel or ""):
            raise PermissionError(f"{rel[:80]!r} is not a file name: it holds tool-call tags")
        p = self.raw_path(rel, new)
        if write and any(map(sietch.gits_own, (p, Path(os.path.normpath(self.root / Path(rel or ".").expanduser()))))):
            raise PermissionError(f"{rel} belongs to git itself, so no edit tool writes it. Use a git command, or tell the person what to change")
        inside = p == self.root or self.root in p.parents
        if self.access is None:
            if not inside:
                raise PermissionError(f"{rel} is outside the project folder")
            return p
        # The answer to an edit shows lines of the file, so it takes the same yes as reading it, once.
        self.access.check(p, self.ui, write=write and (not p.exists() or self.known.get(p) == _mark(p) != ""))
        return p

    def rel(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.root)) or "."
        except ValueError:
            return str(p)

    def walk(self, start: Path):
        for top in (start, *self._linked(start)):
            yield from self._walk(top)

    def _linked(self, start: Path) -> list[Path]:
        """The projects linked in start, which a walk through it has to be given: it follows no links."""
        return [start / name for name in links.of(start)] if start == self.root else []

    def _walk(self, start: Path):
        for dirpath, dirs, files in os.walk(start):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") or d == ".github")
            for f in sorted(files):
                yield Path(dirpath) / f

    def person_saved(self, path: str) -> None:
        """The person changed this file in mentat's page: it has to be read again before all of it may be written over."""
        if os.path.isabs(path):
            self.unread.add(links.back(self.root, Path(path)))

    def list_files(self, path: str = ".") -> str:
        start = self.path(path)
        if start.is_file():
            return self.rel(start)
        out, tops = [], [start, *self._linked(start)]
        for top in tops:
            found, most = [self.rel(p) for p in self._walk(top) if not self._closed_elsewhere(p, start)], 400 // max(1, len(tops) - 1)
            out += found[:most]
            if len(found) > most:
                out.append(f"... and {len(found) - most} more files" + (f" in {top.name}" if len(tops) > 1 else "") + " (list a subfolder)")
        return "\n".join(out) or "(no files)"

    def read_file(self, path: str, start: int | None = None, end: int | None = None) -> str:
        p = self.path(path)
        if jmp := p.resolve().suffix.lower() == ".jmp":   # its bytes say nothing, and may hold a password
            p = self._data_file(p, path)
        if bigfile.size(p) > bigfile.LIMIT and not jmp:
            shown, text = bigfile.read(p, path, max(1, int(start or 1)), None if end is None else int(end), self._stopped)
            private.read(self.seen, p, text)
            return shown
        mark = _mark(p)   # first: a save that comes now is one the model hasn't read
        try:
            lines = lineends.split(chart_tool.read(p, self._data_copies(), self._stopped, self.ui.info) if jmp else lineends.shown(p))
        except DataError as e:
            return f"error: [fix-arg] {e}"
        if not lines:
            self.unread.discard(p)
            self.known[p] = mark
            return "(empty file)"
        s = max(1, int(start or 1))
        default_end = min(len(lines), s + 299) if end is None else min(len(lines), int(end))
        if s == 1 and default_end == len(lines):
            self.unread.discard(p)
        elif self.known.get(p, mark) != mark:
            self.unread.add(p)   # somebody changed it, and this part may not show where
        self.known[p] = mark
        private.read(self.seen, p, "\n".join(lines[s - 1:default_end]))
        body = "\n".join(f"{i:5} {lines[i - 1]}" for i in range(s, default_end + 1))
        if end is None and default_end < len(lines):
            body += f"\n...(showing lines {s}-{default_end} of {len(lines)}; pass start/end for more)"
            if len(lines) > outline_mod.BIG_FILE:
                body += f"\nThis is a big file: call outline(path='{path}') to find the part you need instead of paging."
        if p.suffix.lower() == ".jsl" and s == 1 and (note := JSL.read_text(encoding="utf-8").strip()):   # a model gets JMP's quantiles and dates wrong in Python without it
            return f"{path}, after a note from mentat that isn't part of it:\n{note}\n\n{body}"   # first, since a long result loses its end
        return body

    def chart(self, path: str, what: str | dict | None = None, **flat) -> str:
        """An answer about a data file (erg/tool.py). A ghost chat's copy of the file goes with the chat. flat: the question's fields beside the path."""
        p = self._data_file(self.path(path), path)
        what, read, self.drawn = what or flat or None, chartpage.stamp(p), None
        text = chart_tool.reply(p, what, self._data_copies(), lambda: self.cancel is not None and self.cancel.is_set(), self.ui.info, getattr(self, "in_worker", False),
                                (lambda head, plot: self.ui.emit({"type": "chart_plot", "head": head, "plot": plot})) if getattr(self.ui, "draws", False) else None)
        private.read(self.seen, p, text)
        if chart_tool.lines(text) and (d := chart_tool.described(what)) and d.get("chart") in chartpage.DRAWS:
            self.drawn = {"path": self.rel(p) if p.is_relative_to(self.root) else str(p.relative_to(self.home)) if self.home and p.is_relative_to(self.home) else str(p), "what": d, "was": chartpage.mark(p, read)}
        return text

    def _data_file(self, p: Path, path: str) -> Path:
        if self.worktree is not None and self.home is not None and not p.exists() and p.is_relative_to(self.root):
            p = (self.home / p.relative_to(self.root)).resolve()   # data is rarely in git, so the worktree lacks it
            if self.access is not None:
                self.access.check(p, self.ui)
            elif not p.is_relative_to(self.home):
                raise PermissionError(f"{path} is outside the project folder")
        return p

    def _data_copies(self) -> Path | None:
        """Where the copies of data files go: a ghost chat's leave with it."""
        if self.ghost and self._data_home is None:
            for old in Path(tempfile.gettempdir()).glob("mentat-data-*"):   # of a ghost chat that was killed
                if old.stat().st_uid == os.getuid() and time.time() - old.stat().st_mtime > 86400:
                    shutil.rmtree(old, ignore_errors=True)
            self._data_home = tempfile.TemporaryDirectory(prefix="mentat-data-")
        return Path(self._data_home.name) if self._data_home else None

    def outline(self, path: str, start: int | None = None, end: int | None = None) -> str:
        p = self.path(path)
        if p.resolve().suffix.lower() == ".jmp":
            return self.read_file(path, start, end)
        if bigfile.size(p) > bigfile.LIMIT:
            return bigfile.outline(p, path)
        return outline_mod.outline(self.rel(p), lineends.shown(p), start, end)

    def _masked_env(self, start: Path, path: str) -> str | None:
        """The masked text read_file shows when `start` is a .env file (also through a link); None for any other file."""
        if self.access is None or self.access.env_trusted() or not start.is_file():
            return None
        given = Path(os.path.normpath(self.root / Path(path or ".").expanduser()))
        env = next((p for p in (start.resolve(), start, given) if access_mod.is_env_file(p)), None)
        if env is None:
            return None
        self.access.saw_env(env)
        try:
            return self.access.mask(lineends.shown(start), env)
        except OSError:
            return ""

    def search(self, pattern: str, path: str = ".", glob: str | None = None) -> str:
        start = self.path(path)
        masked = self._masked_env(start, path)
        rg = shutil.which("rg")
        if rg:
            # A line longer than the whole answer is cut by rg: one line can be a file of gigabytes.
            cmd = [rg, "--no-config", "--color", "never", "-n", *([] if start.is_file() else ["-H", "--null"]), "--no-heading", "--max-count", "50", "--max-columns", str(MAX_TOOL_OUTPUT), "--max-columns-preview", "-e", pattern, *(["-"] if masked is not None else map(str, (start, *self._linked(start))))]
            if glob:
                cmd[1:1] = ["-g", glob]
            try:
                out = subprocess.run(cmd, input=None if masked is None else masked.encode(), capture_output=True, timeout=60).stdout.decode(errors="replace").replace("\r\n", "\n")
            except subprocess.TimeoutExpired:
                return "error: [fix-arg] the search took over 60 seconds and was stopped. Search one file or a smaller folder."
            if not start.is_file():  # a file's name can have a colon in it, so rg ends it with a NUL
                name, *rest = out.split("\0")
                out, closed = "", functools.cache(lambda f: self._by_name_only(f, start))
                for text in rest:
                    line, _, after = text.partition("\n")
                    name = name.rstrip("\n").rpartition("\n")[2]  # rg's own words about a binary file stand before it
                    out += "" if closed(name) else f"{name}:{line}\n".replace(str(self.root) + os.sep, "")
                    if len(out) > MAX_TOOL_OUTPUT:
                        break
                    name = after
            return (out.replace(str(self.root) + os.sep, "")[:MAX_TOOL_OUTPUT] or "(no matches)") + self._not_searched(start, glob)
        rx, hits = re.compile(pattern), []
        glob_match = _compile_glob(glob) if glob else None
        files = [start] if start.is_file() else self.walk(start)
        for f in files:
            if f != start and self._by_name_only(f, start):
                continue
            if glob_match is not None:
                rel_root = self.rel(f).replace(os.sep, "/")
                if start.is_dir():
                    try:
                        rel_start = f.relative_to(start).as_posix()
                    except ValueError:
                        rel_start = rel_root
                else:
                    rel_start = f.name
                if not glob_match(f.name, rel_start, rel_root):
                    continue
            if f.resolve().suffix.lower() == ".jmp":  # rg shows no line of it either
                continue
            if masked is not None:
                for n, line in enumerate(lineends.split(masked), 1):
                    if self._stopped():
                        break
                    if rx.search(line):
                        hits.append(f"{self.rel(f)}:{n}: {line.strip()[:200]}")
                        if len(hits) >= 50:
                            break
                continue
            if self.access is not None and access_mod.is_env_file(f):
                self.access.saw_env(f.resolve())  # its values are masked in the answer
            try:
                with f.open("rb") as fh:   # line by line, and a very long line in parts: the file may be gigabytes
                    n, found, hit, before = 1, 0, False, b""
                    while found < 50 and (part := fh.readline(1 << 20)) and not self._stopped():
                        line = (before + part).decode(errors="ignore").rstrip("\r\n")
                        if not hit and rx.search(line, 1 if before else 0):   # from 1, ^ is not where a part begins
                            hits.append(f"{self.rel(f)}:{n}: {line.strip()[:200]}")
                            found, hit = found + 1, True   # a line counts once, as in rg
                        # Of a line that goes on, the end of this part comes along: a match can lie across the two.
                        ends = part.endswith(b"\n")
                        n, hit, before = n + ends, hit and not ends, b"" if ends else part[-4096:]
            except OSError:
                continue
            if len(hits) >= 200:
                break
        return ("\n".join(hits) or "(no matches)") + self._not_searched(start, glob)

    def _by_name_only(self, f: str | Path, start: Path) -> bool:
        """What read_file asks for, a search of the folder above leaves out: credentials and a .env, in the project too."""
        p = Path(f).resolve()
        return self.access is not None and (access_mod.is_env_file(Path(f)) or access_mod.is_env_file(p) or self.access.is_secret(p) and not self.access.is_secret(start)
                                            ) or self._closed_elsewhere(f, start)

    def _not_searched(self, start: Path, glob: str | None) -> str:
        """A line for a search whose glob is for such files alone, whatever is in them."""
        name = Path(glob or "").name.rstrip("*?")
        if self.access is None or start.is_file() or not glob or glob.startswith("!") or not (access_mod.is_env_file(Path(name)) or access_mod._SECRET_NAMES.match(name)):
            return ""
        return f"\nnote: {glob} can name files with passwords or keys. A search of a folder leaves those out. Search one by its own path: that asks the person."

    def _closed_elsewhere(self, f: str | Path, start: Path) -> bool:
        """Outside the project, a .env, a credentials file, or a private or unknown hidden place: searching or listing the
        folder above doesn't show it, only naming it, which asks."""
        p = Path(f).resolve()
        if self.access is None or self.access.where(p) == "project" or in_hands_off(self.ui, f):
            return False
        return access_mod.is_env_file(Path(f)) or (self.access.is_secret(p) or sietch.secret_name(p.name)) and not self.access.is_secret(start) or not sietch.opens(start, p, self.access.home) and sietch.asks(p, self.access.home)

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
                for i, ln in enumerate(lineends.split(content), 1):
                    if "\t" in ln.split("#", 1)[0]:
                        return f"\nwarning: YAML error on line {i}: tabs are not allowed for indentation"
            except Exception as e:
                return f"\nwarning: YAML error: {e}"
        elif p.name == "Caddyfile" and shutil.which("caddy") and sandbox_ready():
            try:
                # `caddy validate` also writes files, `adapt` only reads.
                r = edittx._start([shutil.which("caddy") or "caddy", "adapt", "--config", str(p)], p.parent, dict(os.environ), 10, ui=self.ui, top=self.root, writes=False)
                if r.returncode != 0:
                    err = (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "invalid Caddyfile"
                    where = re.search(r"(\S+):(\d+)", err)
                    if where and (p.parent / where[1]).resolve() != p.resolve():
                        err = f"in {where[0]}, which it imports"
                    return f"\nwarning: Caddyfile error: {err}"
            except (OSError, subprocess.TimeoutExpired):
                pass
        return ""

    def _tell_edit(self, p: Path, old: str | None, new: str, undone: bool = False) -> None:
        """Tell the panel about an edit that is on disk and checked (or was just undone), so it can show the change.
        `file` is where it really is, in the worktree if there is one; `line` is the first line that differs."""
        emit = getattr(self.ui, "emit", None)
        if not callable(emit) or old == new:
            return
        was, now = (x.removesuffix("\n").split("\n") if x else [] for x in (old, new))   # only \n ends a line, as in an editor
        diff = list(difflib.unified_diff(was, now, lineterm="", n=0))[2:]   # without the ---/+++ lines
        emit({"type": "edit", "path": self.rel(p), "file": str(p.resolve()), "old": old or "", "created": old is None, "undone": undone,
              "line": next((n for n, (a, b) in enumerate(zip(was, now), 1) if a != b), min(len(was), len(now)) + 1),
              "added": sum(x.startswith("+") for x in diff), "removed": sum(x.startswith("-") for x in diff)})

    @runsteps.step
    def _write(self, p: Path, new: str) -> str:
        started = self.root
        if p.suffix.lower() == ".jmp":
            return f"error: [fix-arg] nothing written. mentat reads JMP tables but can't write {self.rel(p)}. Write a .csv, which JMP opens too."
        data = p.read_bytes() if p.exists() else None
        raw, form = (None, lineends.UTF8) if data is None else lineends.decode(data)
        old = None if raw is None else lineends.plain(raw)
        if raw is not None:
            new = lineends.plain(new)   # an existing file keeps its own endings, whatever the model sends
        try:
            lineends.encode(new, form)   # before the card: nobody approves what can't be written
        except ValueError as e:
            return f"error: [fix-arg] nothing written. {self.rel(p)}: {e}. Use characters it has, or tell the person."
        linked = links.of(self.root)
        if linked and self.root in p.parents and (p.parent == self.root or p.relative_to(self.root).parts[0] not in linked):
            return (f"error: [fix-arg] nothing written. This folder only links the projects {', '.join(linked)}: "
                    "put the file in one of them.")
        diff = difftext.unified(old or "", new, self.rel(p))
        outside = not (p == self.root or self.root in p.parents)
        was = p.resolve()
        self.ui.edit_held = sietch.git_starts(p) or secretscan.is_config(p)
        self.ui.edit_outside = asks = outside or self.ui.edit_held or sietch.sets_up(p, [self.root], Path.home().resolve())  # always asks, even in Auto; not by changing the mode, which may change while it waits
        try:
            ok = self.ui.approve_edit(self.rel(p), diff or "(no change)", old=old, new=new)
        finally:
            self.ui.edit_outside = self.ui.edit_held = False
        if not ok:
            return "The person rejected this change. Ask what they want instead, or try another approach."
        if not outside:
            project = projects.of(self.root, p)   # not root: a repository in it, whose branch is the one that counts
            moved, branch_note = (self.ensure_worktrees([project.name]) if linked and self.use_worktree else
                                  self.ensure_branch(project) if project != self.root else
                                  self.ensure_worktree() if self.use_worktree else self.ensure_branch())
            if not moved:
                return branch_note
            if branch_note not in self.branch_note:
                self.branch_note += branch_note   # said once, so it waits for the first edit that stays
            if self.root != started and (p == started or started in p.parents):
                p = self.root / p.relative_to(started)  # the write lands in the new worktree
                p = p if linked else p.resolve()
        tx = self._edit_check(p)
        state = tx.before(p, old) if tx is not None else None
        if self._stopped():
            return "STOPPED by the person, nothing was written."
        if not outside:
            self._begins()      # as late as this: what the person saves while the checks run is theirs
        # Look again: the person may have saved the file while the card waited, and git may have checked it out into the
        # worktree with other line endings. An untracked file stays behind in the person's folder, so there it is missing.
        place, replaced = p.resolve(), f"error: nothing written. The folder of {self.rel(p)} was replaced meanwhile."
        lost = self.root not in place.parents and self.access is not None and self.access.where(place) == "outside"   # the root itself moves to a new worktree
        if sietch.gits_own(place) or place != was and (outside or self.root == started and not linked or lost
                                                            or not asks and (sietch.git_starts(place) or secretscan.is_config(place) or sietch.sets_up(place, [self.root], Path.home().resolve()))):
            self._no_step()
            return replaced
        data = p.read_bytes() if p.exists() else None
        now, form = (None, form) if data is None else lineends.decode(data)
        there = None if now is None else lineends.plain(now)
        if there != old and not (there is None and p.resolve() != was):
            self.unread.add(p)
            self._no_step()
            return (f"error: nothing written. {self.rel(p)} is not the text this edit was made on: it was changed meanwhile, or "
                    "this branch has another version of it. Read it again with read_file and make the edit on that text.")
        if old is not None:
            raw = raw if now is None else now
        written = lineends.encode(new if old is None else lineends.keep(raw, new), form)
        knows = old is None or self.known.get(p, _mark_of(old)) == _mark_of(old)   # else its next whole write still has to wait
        before = lineends.encode(raw, form) if data is None and old is not None else data
        p.parent.mkdir(parents=True, exist_ok=True)
        if not _put(place, written):
            return replaced
        self.undo.append((p, old))
        self.places[p] = place
        self.undo_raw[len(self.undo) - 1] = (before, _on_disk(p))
        if self.steps is not None:
            self.steps.end()    # before the checks, for the same reason
        if old is None:
            self.unread.discard(p)
        changed = ""
        if knows:
            self.known[p] = _mark_of(new)
        if tx is not None:
            broke = tx.after(p, new, state)
            if _on_disk(p) != written:
                self.unread.add(p)
                changed = (f"\nwarning: {self.rel(p)} was changed during the check of this edit and may not hold it any more. "
                           "Read it again with read_file." + (f" The edit was not undone, but {broke}" if broke else ""))
            elif broke:
                self.undo_last()   # the file is back as it was (a new file is removed)
                if old is not None:     # a new one can have left a new folder
                    self._no_step()
                if knows and old is not None:
                    self.known[p] = _mark_of(old)
                msg = tx.note(self.rel(p), broke)
                self.edit_reverts.append(tx.reverted[-1])
                self.ui.info(f"(edit check: undid the edit to {self.rel(p)}: {broke.splitlines()[0][:120]})")
                self._tell_edit(p, old, new, undone=True)
                return msg
        self._tell_edit(p, old, new)
        note = changed + self._syntax_note(p, new)
        if again := envrc.edited(place, self.root):
            self.ui.info(again)
            note += f"\nnote: {again}"
        if tx is not None and tx.last_warning:
            note += tx.last_warning
        if tx is not None and self._stopped():
            note += "\nThe person pressed Stop: the edit is in the file, but its check did not finish."
        note += themecheck.edit_note(self.root, p, old, new)   # a hard-coded colour in themed UI code: say so now
        from .agent import JsonUI  # agent imports this module, so import it here, not at the top
        if isinstance(self.ui, JsonUI) and not self._stopped():
            # An editor resolves the path against the person's folder, which holds the worktree too.
            home = self.home if self.worktree is not None and self.home is not None else self.root
            diag = self.ui.check_diagnostics(os.path.relpath(p, home))
            if diag:
                note += "\nThe editor's diagnostics:\n" + "\n".join(f"  - {d}" for d in diag[:10])
        diff_snippet = ""
        if old is not None and diff:
            dlines = [ln for ln in diff.split("\n") if ln.startswith(("@@", "+", "-")) and not ln.startswith(("+++", "---"))]
            if dlines:
                diff_snippet = "\nDiff:\n" + "\n".join(ln[:1] + self._masked(p, ln[1:]) for ln in dlines[:12])
        branch_note, self.branch_note = self.branch_note, ""
        return f"{'updated' if old is not None else 'created'} {self.rel(p)}" + diff_snippet + note + branch_note

    def _begins(self) -> None:
        """Right before a step changes files."""
        if self.before_change is not None:
            self.before_change()
        if self.steps is not None:
            self.steps.begin(self)

    def _no_step(self) -> None:
        """The edit isn't in the file, so there is nothing to take back."""
        if self.steps is not None:
            self.steps.drop()

    def _masked(self, p: Path, line: str) -> str:
        """A line of the file as read_file shows it."""
        return self.access.mask(line, p) if self.access is not None else line

    def replace_in_file(self, path: str, old: str, new: str) -> str:
        p = self.path(path, write=True)
        if why := bigfile.no_edit(p, path):
            return why
        old, _ = strip_line_numbers(old)
        new, _ = strip_line_numbers(new)
        text = lineends.text(p)
        if (shown := self._masked_env(p, path)) is not None:
            return self._replace_masked(p, path, text, shown, old, new)
        new, note = drop_line_numbers(new, text)
        n = text.count(old)
        if n == 1:
            return self._write(p, text.replace(old, new, 1)) + note
        if n == 0 and old.strip():
            # Whitespace-trimmed line fallback for local models that slip on indentation/trailing spaces
            src_lines = lineends.split(text, ends=True)
            old_lines = lineends.split(lineends.plain(old))
            old_norm = [ln.strip() for ln in old_lines]
            hits = [
                i for i in range(len(src_lines) - len(old_norm) + 1)
                if [src_lines[i + j].strip() for j in range(len(old_norm))] == old_norm
            ]
            if len(hits) == 1:
                i = hits[0]
                matched_lines = src_lines[i:i + len(old_norm)]
                matched = "".join(matched_lines)
                repl = _reindent_replacement(matched_lines, old_lines, new)
                if matched.endswith("\n") and repl and not repl.endswith("\n"):
                    repl += "\n"
                return self._write(p, "".join(src_lines[:i]) + repl + "".join(src_lines[i + len(old_norm):])) + note
        hint = ""
        if n == 0 and old.strip():
            first = lineends.plain(old).split("\n")[0].strip()
            lines = lineends.split(text)
            close = difflib.get_close_matches(first, [ln.strip() for ln in lines], n=2, cutoff=0.5)
            if close:
                nums = [i + 1 for i, ln in enumerate(lines) if ln.strip() in close][:3]
                hint = (f" Closest matching lines in {path}: {nums}."
                        f" Use replace_lines(path, start, end, first_line, new) around line(s) {nums},"
                        " or read_file that exact range first.")
            gone = outline_mod.missing_symbols(old, text)
            if gone:
                hint += (f" Note: {', '.join(gone)} does not exist anywhere in {path}, so this edit can never match. "
                         f"Call outline(path='{path}') to see the functions that do exist.")
        return f"error: the old text appears {n} times in {path}; it must appear exactly once. " \
               f"Read the file and copy the text exactly, with more surrounding lines.{hint}"

    def _replace_masked(self, p: Path, path: str, text: str, shown: str, old: str, new: str) -> str:
        """replace_in_file for a .env: only whole lines as read_file shows them match, so that no answer tells a hidden value."""
        lines, seen = lineends.split(text, ends=True), lineends.split(shown)
        want, put = ([ln.strip() for ln in lineends.split(lineends.plain(x))] for x in (old, new))
        hits = [i for i in range(len(seen) - len(want) + 1) if [ln.strip() for ln in seen[i:i + len(want)]] == want] if any(want) else []
        if len(hits) != 1 or len(lines) != len(seen):
            return (f"error: these lines appear {len(hits)} times in {path} as read_file shows it; they must appear exactly once. "
                    "Its values are hidden, so give whole lines, copied as shown.")
        i = hits[0]
        if (out := self._real_lines(want, lines[i:i + len(want)], put)) is None:
            return HIDDEN_MOVED
        out = [ln if ln.endswith("\n") else ln + "\n" for ln in out]
        if out and i + len(want) == len(lines) and not text.endswith("\n"):
            out[-1] = out[-1].removesuffix("\n")
        return self._write(p, "".join(lines[:i] + out + lines[i + len(want):]))

    @staticmethod
    def _real_lines(seen: list[str], real: list[str], put: list[str]) -> list[str] | None:
        """The new lines, with the file's own in the place of each hidden one that stays. None: one was made up or changed."""
        left, out = list(zip((ln.strip() for ln in seen), real)), []
        for ln in put:
            if access_mod.MASK in ln:
                at = next((n for n, (was, _) in enumerate(left) if was == ln.strip()), -1)
                if at < 0:
                    return None
                ln = left.pop(at)[1]
            out.append(ln)
        return out

    def replace_lines(self, path: str, start: int, end: int, first_line: str, new: str) -> str:
        p = self.path(path, write=True)
        if why := bigfile.no_edit(p, path):
            return why
        text = lineends.text(p)
        lines = lineends.split(text, ends=True)
        shown = self._masked_env(p, path)
        seen = lines if shown is None else lineends.split(shown)  # of a .env only what read_file shows is compared
        if len(seen) != len(lines):
            return f"error: {path} can't be edited by its line numbers. Its values are hidden."
        try:
            start, end = int(start), int(end)
        except (TypeError, ValueError):
            return "error: start and end must be line numbers."
        if not (1 <= start <= len(lines)) or end < start - 1 or end > len(lines):
            return f"error: {path} has {len(lines)} lines; start={start}, end={end} is out of range."
        want, _ = strip_line_numbers(str(first_line))
        want = lineends.plain(want).split("\n")[0].strip() if want.strip() else ""
        have = seen[start - 1].strip()
        if want != have and re.sub(r"^\d+ ", "", want).strip() == have:
            want = have  # copied with its read_file line number
        if want != have and re.fullmatch(r"\d+", want) and int(want) == start and not have:
            want = have  # a blank line copied as its bare read_file line number
        if want != have:
            where = [i + 1 for i, ln in enumerate(seen) if ln.strip() == want][:5] if want else []
            moved = (f" That text is now at line(s) {where}; re-read around there and retry." if where else
                     " Re-read the range with read_file and retry with the current text.")
            return (f"error: nothing written. Line {start} of {path} is {self._masked(p, have)[:120]!r}, not {want[:120]!r}, so your "
                    f"line numbers are stale.{moved}")
        first_raw = lineends.plain(str(first_line)).split("\n")[0]
        if first_raw.strip() != have and re.sub(r"^ *\d+(?: |$)", "", first_raw).strip() == have:
            first_raw = re.sub(r"^ *\d+(?: |$)", "", first_raw, count=1)
        new, _ = strip_line_numbers(str(new))
        new = _strip_short_numbers(new, start)
        new, dropped = drop_line_numbers(new, text if shown is None else shown)
        if shown is not None:
            put = self._real_lines(seen[start - 1:end], lines[start - 1:end], lineends.split(lineends.plain(new)))
            if put is None:
                return HIDDEN_MOVED
            new = "\n".join(ln.rstrip("\r\n") for ln in put)
        repl = _reindent_replacement([lines[start - 1]], [first_raw], new) if (have and end >= start) else new
        if repl and not repl.endswith("\n") and (end < len(lines) or text.endswith("\n")):
            repl += "\n"
        result = self._write(p, "".join(lines[:start - 1]) + repl + "".join(lines[end:]))
        if not result.startswith(("created", "updated")):
            return result
        added = len(lineends.split(lineends.plain(repl)))
        shift = added - (end - start + 1)
        note = dropped + f"\nreplaced lines {start}-{end} with {added} line(s)"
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

    EXISTING_WRITE_MAX_LINES = 50       # refuse whole-file write_file overwrites on existing files larger than this (edittx off)
    EXISTING_WRITE_MAX_LINES_TX = 200   # higher threshold when edittx.enabled() guards against broken rewrites

    def write_file(self, path: str, content: str | None = None) -> str:
        p = self.path(path, write=True, new=True)
        if why := bigfile.no_edit(p, path):
            self.stash = None
            return why
        if p.is_file() and (p in self.unread or p in self.known and self.known[p] != _mark(p)):
            self.unread.add(p)
            n = 0 if bigfile.size(p) > bigfile.LIMIT else len(lineends.split(lineends.shown(p)))
            return (f"error: nothing written. {self.rel(p)} has changed since you read it. Read it with read_file first"
                    + (f", all of it: start=1, end={n}." if n > 300 else "."))
        created_here = any(up == p and old is None for up, old in self.undo)
        if p.is_file() and not created_here:
            try:
                existing_lines = len(lineends.split(lineends.shown(p)))
            except OSError:
                existing_lines = 0
            limit = self.EXISTING_WRITE_MAX_LINES_TX if edittx.enabled() else self.EXISTING_WRITE_MAX_LINES
            if existing_lines > limit:
                self.stash = None
                return (f"NOT WRITTEN: {self.rel(p)} already exists ({existing_lines} lines). "
                        "Use replace_in_file or replace_lines to edit it (or append_file to add tests at the end).")
        content, note = self._content(content)
        if p.is_file():
            content, dropped = drop_line_numbers(content, lineends.shown(p))
            note += dropped
        return self._write(p, content) + note

    def append_file(self, path: str, content: str | None = None) -> str:
        p = self.path(path, write=True)
        if why := bigfile.no_edit(p, path):
            self.stash = None
            return why
        content, note = self._content(content)
        old = lineends.text(p) if p.exists() else ""
        sep = "" if not old or old.endswith("\n") else "\n"
        return self._write(p, old + sep + content) + note

    @runsteps.step
    def run_command(self, command: str, timeout: int | None = None, _ask: str = "", _reach: tuple[str, ...] = ()) -> str:
        """Run a shell command after approval. `_ask`, the reason, forces the approval card (after a command that ran
        without one, in the write-sandbox, tried to write outside the allowed folders). `_reach`: it still runs in the
        sandbox, with these sites open."""
        orig, command = command, command.strip()
        # First, so every check below sees the command itself. home, the person's checkout, means the worktree too.
        for folder in dict.fromkeys((self.root, self.home or self.root)):
            command = drop_cd_here(command, folder)
        command = cd_by_name(self._in_worktree(command), self.root) if links.of(self.root) else command
        parts = each_command(command)
        for part, piped in parts:
            tgt = ssh_target(part)
            if tgt is None:
                continue
            rest = "" if len(parts) == 1 else " Run the other steps with run_command: none of them ran."
            if local_identity().is_self(tgt[0]):
                me = local_identity()
                return (f"NOT RUN: {tgt[0]} is this machine ({me.hostname}), so ssh isn't needed. Run the command "
                        f"directly here instead" + (f": {tgt[1]}" if tgt[1] else ".") + rest)
            if (tgt[1] or piped) and (h := ssh_mod.SSHManager().host_at(tgt[0], ssh_call(part)[1])):
                # A configured host has rules (read-only, ask, always-ask for credentials) that a plain ssh would skip.
                return (f"error: [fix-arg] NOT RUN: {tgt[0]} is a host in ~/.ssh/config. Use remote_exec(host="
                        f"{json.dumps(h.alias)}, command={json.dumps(tgt[1] or '...')}) so its rules and approvals apply." + rest)
        bare = self._bare_file(command)
        if bare is not None:
            # Small models sometimes "run" a file path to look at it. That only fails (or, unlisted, waits for
            # an approval nobody expects), so read it instead and say why.
            return (f"error: [fix-arg] NOT RUN: {bare} is a file, not a command. Use read_file to read a file and "
                    f"the edit tools to change it. Here it is via read_file:\n" + fit_result("read_file", self.read_file(bare)))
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
        leaks = self._secrets_in(command)
        if leaks:
            return leaks
        if runs_most(self.ui) and (why := private.stops(self.seen, self.access, command, self.stopped_sends, self.root)):
            self.stopped_sends += 1
            self.ui.info("Not run: " + why.partition("NOT RUN: ")[2].partition(". ")[0] + ".")
            return why
        if self.use_worktree:
            why = worktree_mod.branch_switch_blocked(command)
            # a plain folder of projects has no worktree
            if why and (self.worktree or links.of(self.root) or self._git("rev-parse", "--git-dir")[0] == 0):
                return why
        is_create = pr_mod.is_pr_create(command)
        project = self._project_of(command)   # its own tests, commits and pull request
        at = self.root / project
        pr_body_file = ""
        if is_create:
            if not project and (names := projects.inside(self.root)):
                name = next((n for n in names if self._last_edit(n)), names[0])
                return ("error: [fix-arg] NOT RUN: each project here gets a pull request of its own. Start the command with "
                        f"the project's folder and stay in it: `cd {name} && gh pr create ...`.")
            if missing := self._checks_missing(project, "open the PR"):
                return missing
            st_code, st_out = self._git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=dirty", cwd=at)
            if st_code == 0 and st_out:
                return ("error: [fix-arg] NOT RUN: working tree has uncommitted changes. Commit and push your "
                        "changes before opening a PR.")
            # A pull request shows what the remote has: #311's worker opened one for a commit it never pushed.
            pushes = self._PUSH_RX.search(command[:pr_mod.gh_create_at(command)])
            code, remotes = self._git("remote", cwd=at)
            if not pushes and code == 0 and remotes and self._git("rev-parse", "HEAD", cwd=at)[1] not in self.pushed:
                code, left = self._git("rev-list", "--count", "HEAD", "--not", "--remotes", cwd=at)
                if code == 0 and left.isdigit() and left != "0":
                    to = "origin" if "origin" in remotes.split() else remotes.split()[0]
                    return (f"error: [fix-arg] NOT RUN: {left} commit{'s are' if left != '1' else ' is'} not pushed yet. "
                            f"Run `git push -u {to} HEAD` first, then open the PR.")
            bad_debug = pr_mod.debug_artifacts(at, pr_mod.create_base(command))
            if bad_debug:
                return (f"error: [fix-arg] NOT RUN: diff adds debug statements ({', '.join(bad_debug[:4])}). "
                        "Remove them, commit, re-run tests, and try again.")
            # The harness writes the PR text: the model's summary and bullets in a fixed template, plus the
            # diff stat, the checks seen in this task and the issues it closes. Walls of text go back once.
            m = re.match(r"mentat \((.+)\) <", self.attribution or "")
            checks_ran = self.final_checks(project) if not project else {
                c if n == project else projects.label_in(n, c): ok for n in self._shares(project) for c, ok in self.final_checks(n).items()}
            command, _, err = pr_mod.rewrite_gh_create(
                command, at, checks_ran, self.task_hint,
                f"Generated with mentat · {m.group(1)} · offline" if m else "", lenient=self.pr_rejects > 0,
                require_issue=True, looked_up="\n".join(self.issues_read), opens=self._body_file)
            if err:
                self.pr_rejects += 1
                return "error: [fix-arg] " + err + ("\nNothing in this command ran: the `git push` did not run either." if pushes else "")
            try:
                toks = shlex.split(command)
                for i, tok in enumerate(toks[:-1]):
                    if tok == "--body-file" and toks[i + 1] in pr_mod.OWN_BODY_FILES:
                        pr_body_file = toks[i + 1]
                        break
            except ValueError:
                pass
        if re.search(r"\bgh\s+pr\s+merge\b", command):
            # #208: on PR 207 mentat armed auto-merge, then ran the tests for the first time; they failed and its
            # fix never got pushed. Merging (or arming it) waits for a passing test run after the last edit.
            if missing := self._checks_missing(project, "merge"):
                return missing
        try:
            check = pr_mod.check_label(command)
            worktree_note = ""
            calc = not _ask and runs_unasked(self.ui, command) == "calc"  # reads only: no worktree needed
            self.ui.sandbox = None  # approve_command decides it again, for the command as it will run
            left = self._to_move(command)
            if self.use_worktree and (self.worktree is None or left) and not calc and not _auto_allowed(self.ui, command):
                # a command may change files: move off the checkout first
                _, worktree_note = self.ensure_worktrees(left) if left else self.ensure_worktree()
                if worktree_note.startswith(NOT_ON_TARGET):
                    return worktree_note
            command = self._in_worktree(command)
            command = ssh_batch_mode(command)
            uv_cmd = command if calc else uv_python(command, self.root)  # a calculation needs no packages
            uv_note = ("\n(mentat ran python as `uv run python`: this is a uv project, so its code and packages "
                       "import without PYTHONPATH.)") if uv_cmd != command else ""
            command = uv_cmd
            command = add_commit_trailer(command, self.attribution) if self.attribution else without_credit(command)
            self.ui.force_card = _ask
            if self.access:
                self.access.runs_in = self.root
            try:
                approved = self.ui.approve_command(command)
            finally:
                self.ui.force_card = False
            if self._stopped():
                return NOT_STARTED
            if not approved:
                return "NOT RUN: the person declined this command. Nothing happened."
            if not isinstance(self.ui.sandbox, ReadOnly):     # that one can't write
                self._begins()
            try:
                limit = max(1, min(int(timeout or 120), MAX_COMMAND_SECONDS))
            except (TypeError, ValueError):
                limit = 120
            chunks: list[str] = []
            try:
                direnv = self.access.direnv_env() if self.access else None
                env = command_env(direnv)
                env.update(worktree_mod.submodule_env(self.worktree, env))
                if direnv:
                    for k, v in direnv.items():
                        if k.startswith("MENTAT_") and k != "MENTAT_RUNS_THIS" and os.environ.get(k) != v:
                            env[k] = v
                for k, dirs in self.check_env.items():
                    env[k] = os.pathsep.join(x for x in (dirs, env.get(k)) if x)
                if self.access:
                    self.access.saw_envs(command)
                if _reach and sietch.ROOM.left():
                    sietch.ROOM.end()
                zones = auto_zones(self.ui) if _reach else None if _ask else getattr(self.ui, "sandbox", None)
                if not zones and not _ask and runs_unasked(self.ui, command) and not self.ui.sandbox:  # by a rule, not by a yes
                    for k in ("PATH", "PYTHONPATH", "NODE_PATH", "LD_LIBRARY_PATH"):
                        if k in env and (kept := outside_path(self.ui, env.pop(k))):
                            env[k] = kept
                if self.access and zones:
                    sietch.ROOM.sites[str(self.access.root)] = lambda access=self.access: sites.trusted(access)
                scratch = scratch_for(self.ui, command)
                box = {"scratch": scratch, "keep": sietch.opened(self.ui, command, self.root, bool(_reach)), "own": self.access.own_vars() if self.access else frozenset()} if zones else {}
                signin.LAST.why = ""
                had = sietch.repositories(zones) if zones and not isinstance(zones, ReadOnly) else None  # first: it can end the room
                argv = (None if not zones else (None if isinstance(zones, ReadOnly) else signin.beside(command, zones, self.root, self.access, env, **box))
                        or sandbox_argv(command, zones, self.root, env=env, **box))
                if zones and argv is None and sietch.ROOM.alone:
                    return self.run_command(orig, timeout, _ask=outside.with_network())
                if zones and argv is None and not isinstance(zones, ReadOnly):
                    if sietch.stopped_working():
                        return self.run_command(orig, timeout, _ask=sietch.stopped_why())
                    from .skipped import unboxed
                    unboxed(self.ui)
                had = had if argv else None
                stopped = guard_log() if argv else ""
                if stopped:
                    env["MENTAT_GUARD_LOG"] = stopped
                self.ran_in = zones if argv else None
                boxed = argv is not None
                if argv is None and scratch:
                    argv = approved_argv(command, self.root)
                if self.retry is not None:
                    self.retry.clear()   # asked for before this command started, so it was not about this command
                mine = self._as_mentat_left()
                known, unread = [p for p, mark in self.known.items() if _own_change(command, p) and _mark(p) == mark], set(self.unread)
                if self._stopped():   # getting the sandbox ready can take seconds
                    if had is not None:
                        sietch.settle(zones, had)
                    return NOT_STARTED
                sietch.ROOM.let(_reach)
                if had is not None:
                    sietch.tell(zones, had)
                proc = subprocess.Popen(
                    argv or command, shell=argv is None, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, errors="replace", stdin=subprocess.DEVNULL, bufsize=1, env=env, start_new_session=(os.name != "nt"),
                )
            except OSError as e:
                if had is not None:
                    sietch.settle(zones, had)
                return f"error: [retry] could not start the command: {e}"
            assert proc.stdout
            printed = Output(proc)
            start = time.monotonic()
            next_beat = start + HEARTBEAT_SECONDS
            beat = getattr(self.ui, "heartbeat", None)
            # A command inside its own timeout isn't a stall, however quiet (#315): the conductor's watchdog reads this.
            self.ui.command_deadline = start + limit
            why, left = "", None
            try:
                while True:
                    line = printed.next()
                    if line is None:
                        break
                    if printed.left_open():
                        chunks.append(line)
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
            except BaseException as e:   # Ctrl+C: the command has its own session and would go on
                why, left = "stopped", e
            self.ui.command_deadline = None
            chunks.append(printed.leave())
            if why:
                _kill_tree(proc)
            try:
                rc = proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                rc = -9
            sietch.ROOM.let(())
            missed = sietch.kept_from(self.ui, bool(why) or rc != 0) if boxed and not isinstance(zones, ReadOnly) else []
            if had is not None and (turned_off := sietch.settle(zones, had)):
                self.ui.info(turned_off)
                chunks.append(f"\n{turned_off}\n")
            if printed.left_open() and printed.still_open():
                chunks.append("\nnote: the command has ended, and a program that it started still runs in the background. What it prints from now on "
                              "isn't shown: to read it later, start it with `> FILE 2>&1 &`.\n")
            saved = self.unread - unread   # by the person, while it ran
            for i, p in mine.items():   # a formatter's changes are mentat's own, so they don't stop an undo
                if i in self.undo_raw and p not in saved and _own_change(command, p):
                    self.undo_raw[i] = (self.undo_raw[i][0], _on_disk(p))
            for p in known:
                if p not in saved:
                    self.known[p] = _mark(p)
            if left is not None:
                raise left
            if why == "retry":
                tail = "".join(chunks).strip()[-1500:]
                return (f"INTERRUPTED after {int(time.monotonic() - start)} seconds: the step was retried because it "
                        f"made no progress, and mentat killed the command. Don't run it the same way again; try "
                        f"another approach." + (f"\nLast output:\n{tail}" if tail else "\nIt printed nothing."))
            if why == "timeout":
                tail = "".join(chunks).strip()[-2000:]
                # #635: name the likely cause and one alternative, so the model doesn't retry the same way.
                disk = re.search(r"\b(fallocate|truncate|dd|mkfs\S*|cp|rsync)\b", command)
                why_hint = ("Likely causes: a slow or FAT/USB disk (large writes and preallocation crawl there), "
                            "or the command is waiting for input. Try writing the file to a local disk "
                            "(e.g. /tmp) and copying it after, or pass a larger timeout." if disk else
                            "Likely causes: it is waiting for input (add -y or pipe input), it is a server or "
                            "watcher (don't run it in the foreground), or it is just slow (pass a larger timeout).")
                if boxed:
                    why_hint += " It ran in a sandbox that writes only to this project, which can also make it wait."
                return (f"TIMED OUT after {limit} seconds: mentat killed the command and every process it started. "
                        f"It may not have finished. {why_hint} Don't rerun it unchanged."
                        + (f"\nLast output:\n{tail}" if tail else "\nIt printed nothing."))
            out = "".join(chunks).strip()
            private.printed(self.seen, command, out[-9000:])  # the model sees the last 8000
            if held := read_guard_log(stopped):  # guard/git or guard/gh: a push or delete the words didn't show
                self.ui.info(f"mentat stopped part of this command: {held}. Asking before running it again.")
                again = self.run_command(orig, timeout, _ask=held[:1].upper() + held[1:])
                return (f"mentat stopped part of it, since {held}, which needs the person's yes, and asked them "
                        f"before running the whole command again.\nFirst run's output:\n{out[-1500:]}\n\nAfter asking: {again}")
            if missed and not _ask and (rc != 0 or not out or "mentat: " in out) and (asked := outside.reach(self.ui, missed, out, lambda **k: self.run_command(orig, timeout, **k))):
                return asked
            if boxed and rc != 0 and not _reach and "read-only file system" in out.lower():
                # Outside the allowed folders always asks, even when the words of the command looked inside.
                self.ui.info("This command tried to write where it may not without asking. Asking before running it again.")
                again = self.run_command(orig, timeout, _ask="It writes in your home folder or outside it" if self.root == Path.home().resolve() else "It tried to write outside your folders")
                return (f"The command tried to write where it may not without asking, so the sandbox stopped that write "
                        f"(exit code {rc}) and mentat asked the person before running it again.\n"
                        f"First run's output:\n{out[-1500:]}\n\nAfter asking: {again}")
            if boxed and rc != 0 and not _reach and not isinstance(zones, ReadOnly) and (tool := sietch.misses_account(command, out)):
                self.ui.info(f"{tool} has no sign-in in the sandbox. Asking before running it again with yours.")
                again = self.run_command(orig, timeout, _ask=f"It needs your sign-in for {tool}")
                return (f"{tool} has no sign-in in the sandbox (exit code {rc}), so mentat asked the person before running it again with theirs.\n"
                        f"First run's output:\n{out[-1500:]}\n\nAfter asking: {again}")
            if len(out) > MAX_TOOL_OUTPUT:  # keep the end: that's where test failures and errors are
                out = "...(earlier output cut)...\n" + out[-MAX_TOOL_OUTPUT:]
            if self.cancel is not None and self.cancel.is_set():
                return f"STOPPED by the person (exit code {rc}). It may not have finished.\n{out}"
            if rc == 0 and self._PUSH_RX.search(command):
                code, head = self._git("rev-parse", "HEAD", cwd=at)
                self.pushed |= {head} if code == 0 else set()
            if check:
                # `pytest | tail` ends with tail's exit code (#1593). None: nobody can know, and that is no pass either.
                green, line = pr_mod.check_proven(command, f"exit code {rc}\n{out}" if rc == 0 else f"FAILED\n{out}")
                tests = pr_mod.test_labels(command)   # of `ruff check . && pytest` too
                prepush = any("prepush.sh" in t for t in tests)
                check = projects.label_in(project, check) if project else check
                if green is not None:
                    self.checks_seen[check] = (green, line)
                    self.checks_epoch[check] = self._last_edit(project)
                if project and tests:
                    self.tests_ok_in[project] = self._last_edit(project) if green else -1
                elif tests:
                    self.tests_ok_at = len(self.undo) if green else None
                if project and green and prepush:   # it may have failed under another spelling
                    self.checks_seen = {k: v for k, v in self.checks_seen.items()
                                        if v[0] or "prepush.sh" not in k or self._checked(k)[0] != project}
                if not project and prepush and green is not None:
                    self.prepush_failed_at = None if green else len(self.undo)
            out += warning_note(out)
            out += worktree_note + uv_note
            if boxed and rc == 0 and "could not write config file" in out:  # `git checkout -b x origin/main` goes on without it
                out += sietch.note(out, project=self.root)
            net_note = sietch.network(self.ui, out, rc != 0) if boxed and not isinstance(zones, ReadOnly) else ""
            if rc == -9 and boxed and sietch.ROOM.alone:
                out += "\nnote: mentat ended every running command when this chat read text from outside. Run it again if you still need it."
            if rc != 0:
                if boxed and isinstance(zones, ReadOnly):
                    out += ("\nnote: it ran in a read-only sandbox: only this project's files (no .env) and the "
                            "system's programs, no network and no environment variables.")
                if "is already checked out at" in out or "is already used by worktree" in out:
                    m = re.search(r"'([^']+)' is already (?:checked out at|used by worktree)", out)
                    br = (m.group(1) if m else self.target_branch
                          or (self.worktree.branch if self.worktree is not None else "") or "<branch>")
                    out += (f"\nnote: branch {br} is checked out in another worktree; don't retry checkout/switch. "
                            f"Commit here and push with `git push origin HEAD:{br}`.")
                return f"FAILED (exit code {rc})\n{out}{scratch_note(self.ui, command)}{(net_note or sietch.note(out, project=self.root)) if boxed else ''}"
            if is_create:
                br_code, br = self._git("rev-parse", "--abbrev-ref", "HEAD")
                if br_code == 0 and br.startswith("mentat/"):
                    m_pr = re.search(r"/pull/(\d+)\b", out)
                    pr_label = f"PR #{m_pr.group(1)}" if m_pr else "PR"
                    boundary = f"{pr_label} opened on {br} — start a New chat before picking up another issue."
                    self.ui.info(boundary)
                    out = (out + "\n" + boundary).strip()
            if re.search(r"\bgh\s+(?:issue\b|api\s.*\bissues\b)", command):
                self.issues_read.append(out[:8000])
            if not self.ghost and (uh := ssh_mod.extract_ssh_user_host(command)):  # a ghost chat leaves no host on disk
                ssh_mod.remember_ssh_user(uh[1], uh[0])
            return f"exit code 0\n{out}"
        finally:
            if pr_body_file:
                pr_mod.cleanup_body_file(pr_body_file)

    def _body_file(self, p: Path) -> str | None:
        """The text that a pull request may get from this file: the project's or the scratch folder's, none that the sandbox hides.
        mentat reads it itself, outside the sandbox, so what counts is where the opened file is: a program can swap the name."""
        try:
            fd = os.open(scratch_path(self.ui, Path(os.path.normpath(p))).resolve(), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                os.close(fd)
                return None
            with open(fd, encoding="utf-8", errors="replace") as f:
                p = Path(os.path.realpath(f"/proc/self/fd/{fd}") if os.path.exists("/proc/self/fd") else p.resolve())
                ok = not sietch.secret_name(p.name) and (
                    self.access.where(p) == "project" and not self.access.is_secret(p) or _in_scratch(self.ui, p) if self.access else p.is_relative_to(self.root.resolve()))
                text = f.read(1_000_000) if ok else ""
        except (OSError, RuntimeError, ValueError):
            return None
        return text if ok and not secretscan.PRIVATE_KEY.search(text) else None

    _COMMIT_RX = re.compile(r"(?:^|&&|\|\||;)\s*" + GIT + r"\s+commit\b")
    _PUSH_RX = re.compile(r"(?:^|&&|\|\||;|\n)\s*" + GIT + r"\s+push\b")
    _MARKER_RX = re.compile(r"^(?:<{7}|>{7})(?: |$)", re.M)

    def _conflict_marked(self, command: str) -> list[str]:
        """Files changed since HEAD that still hold conflict markers, when `command` makes a git commit."""
        if not self._COMMIT_RX.search(command):
            return []
        code, out = self._git("diff", "--ignore-submodules=dirty", "HEAD", "--name-only", "--diff-filter=ACMRU")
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

    def _secrets_in(self, command: str) -> str:
        """'' or a NOT RUN message: `command` would commit or push a secret (#373). The value is never repeated."""
        try:
            found = secretscan.scan_command(command, self.root, self.home, projects.inside(self.root))
        except secretscan.PushApart:
            return ("error: [fix-arg] NOT RUN: this commits and pushes in one command, so the commit can't be checked "
                    "for secrets first. Nothing happened. Run the push as its own command.")
        except (OSError, StopIteration, ValueError) as e:
            what = "for a part of" if isinstance(e, secretscan.PartlyScanned) else "before"
            self.ui.info(f"(no secret scan {what} this command: {str(e)[:120]})")
            return ""
        if not found:
            return ""
        more = max(0, len(found) - 5)
        where = ", ".join(map(str, found[:5])) + (f" and {more} more" if more else "")
        self.ui.secret_found([asdict(f) for f in found[:5]], more, where)
        if any(f.commit for f in found):
            return (f"error: [fix-arg] NOT RUN: this looks like a secret: {where}. Nothing happened. It is in a commit "
                    "that the remote isn't known to have, so changing the file now does not take it out. If the remote has newer "
                    "commits, run `git fetch` and try once more. Else stop and tell the person: they decide "
                    "whether to rewrite that commit or, if the value is made up, to list the file in .gitleaks.toml.")
        return (f"error: [fix-arg] NOT RUN: this looks like a secret: {where}. Nothing happened. Read it from an "
                "environment variable or a file git ignores, then try again. If the value is made up, ask the person: "
                f"they can end the line with a `{secretscan.ALLOW}` comment.")

    def _inplace_files(self, command: str) -> list[str]:
        """Project files that `sed -i` or `perl -i` in `command` would rewrite in place."""
        found, project = [], projects.command_of(command)[0]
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
                    p = self.path(os.path.join(project, a))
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

    def _stopped(self) -> bool:
        return self.cancel is not None and self.cancel.is_set()

    def _edit_check(self, p: Path) -> "edittx.EditCheck | None":
        """The edit transaction for a file in the project (None when off or the file is outside it)."""
        if not edittx.enabled() or not (self.root in p.parents):
            return None
        root = projects.of(self.root, p)
        if self.edit_check is None or self.edit_check.root != root:
            self.edit_check = edittx.EditCheck(root, info=self.ui.info, top=self.root, ui=self.ui)
        self.edit_check.cancel = self.cancel
        return self.edit_check

    def rules_for(self, rules: str) -> str:
        return worktree_mod.strip_git_rules(rules, self.asked, self.target_branch) if self.use_worktree else rules

    def _undo_one(self, skip: Collection[str] = ()) -> tuple[str, bool | None]:
        """Take the last edit back: its file, and False when that was left alone, since someone changed it after the edit.
        None: it is in `skip`, the edit is only forgotten."""
        p, old = self.undo[-1]
        before, after = self.undo_raw.get(len(self.undo) - 1, (None if old is None else old.encode(), ...))
        same = None if self.rel(p) in skip else after is ... or _on_disk(p) == after
        done = same and _put(self.places.get(p, p.resolve()), before)   # first: on a full disk this raises, and the edit can still be undone
        self.undo.pop()
        self.undo_raw.pop(len(self.undo), None)
        self._forget_checks_of_undone_code()
        if not same:   # the edit is still in the file
            self.forget_passes()
        return self.rel(p), done

    def undo_last(self) -> str | None:
        return self._undo_one()[0] if self.undo else None

    def undo_all(self, n: int, skip: Collection[str] = ()) -> tuple[list[str], list[str], str]:
        """Take back every edit after the first n: the files put back, those left alone, and what stopped it."""
        failed, files = "", {}   # the earliest edit of a file says how it ended
        while len(self.undo) > n:
            try:
                rel, done = self._undo_one(skip)
            except OSError as e:
                failed = f"could not undo the edit of {self.rel(self.undo[-1][0])}: {e.strerror or e}. Try again when that is solved"
                break
            files[rel] = done
        return [f for f, done in files.items() if done], [f for f, done in files.items() if done is False], failed

    def undo_to(self, n: int) -> tuple[list[str], str]:
        """undo_all, with a note on what is not back."""
        done, left, failed = self.undo_all(n)
        return (done, "; ".join(x for x in (f"kept {', '.join(left)}, changed after mentat's edit" if left else "", failed) if x))

    def forget_edits(self) -> None:
        self.undo.clear()
        self.undo_raw.clear()
        self._forget_checks_of_undone_code()

    def forget_passes(self) -> None:
        """The files changed without an edit, as when a run is undone: no check that passed before says anything about them. One that failed still counts."""
        self.tests_ok_at = None
        self.tests_ok_in.clear()
        self.checks_seen = {k: v for k, v in self.checks_seen.items() if not v[0]}
        self.checks_epoch = {k: at for k, at in self.checks_epoch.items() if k in self.checks_seen}

    def take_undo(self, other: "Workspace") -> None:
        """The edits of a worker that is done can be taken back here."""
        n = len(self.undo)
        self.undo += other.undo
        self.undo_raw |= {n + i: raw for i, raw in other.undo_raw.items()}

    def undo_step(self) -> str:
        """/undo, and what to say about it."""
        if not self.undo:
            return "nothing to undo"
        done, note = self.undo_to(len(self.undo) - 1)
        return note or f"reverted {done[0]}"

    def _as_mentat_left(self) -> dict[int, Path]:
        """The last edit of each file that nobody changed since: its index in undo."""
        last = {p: i for i, (p, _) in enumerate(self.undo) if i in self.undo_raw}
        return {i: p for p, i in last.items() if _on_disk(p) == self.undo_raw[i][1]}

    def _forget_checks_of_undone_code(self) -> None:
        """A check of an edit that is now undone says nothing about the next edit, which gets the same len(undo)."""
        now = len(self.undo)
        if self.tests_ok_at is not None and self.tests_ok_at > now:
            self.tests_ok_at = None
        if self.prepush_failed_at is not None and self.prepush_failed_at > now:
            self.prepush_failed_at = None
        self.tests_ok_in = {n: at for n, at in self.tests_ok_in.items() if at <= self._last_edit(n)}
        for name in [n for n, at in self.checks_epoch.items() if at > self._last_edit(self._checked(n)[0])]:
            del self.checks_epoch[name]
            self.checks_seen.pop(name, None)

def _put(place: Path, data: bytes | None) -> bool:
    """Write the file, or remove it (None), in the very folder that was checked. False when another one is in its place by now:
    a program can put a link there at any moment."""
    if not os.path.isdir("/proc/self/fd"):  # not Linux
        place.unlink(missing_ok=True) if data is None else place.write_bytes(data)
        return True
    if data is None and not place.parent.is_dir():
        return True
    folder = os.open(place.parent, os.O_PATH | os.O_DIRECTORY)
    try:
        if os.readlink(f"/proc/self/fd/{folder}") != str(place.parent):
            return False
        if data is None:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(place.name, dir_fd=folder)
        elif os.path.islink(f"/proc/self/fd/{folder}/{place.name}"):
            return False
        else:
            _replace(place.name, data, folder)
        return True
    finally:
        os.close(folder)


def _labels(path: str) -> list[str]:
    try:
        return [x for x in os.listxattr(path, follow_symlinks=False) if x != "security.selinux"]   # each file there has that one
    except OSError:
        return []   # this disk has none


def _replace(name: str, data: bytes, folder: int) -> None:
    """Write the file in full or leave it as it is: on a full disk, writing over it would leave it empty."""
    try:
        was = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        was = None
    new = f".mentat-{os.getpid()}-{time.monotonic_ns()}"
    try:
        if was is not None and not os.access(name, os.W_OK, dir_fd=folder):
            raise PermissionError   # read-only: a new file in its place would go around that
        fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666 if was is None else 0o600, dir_fd=folder)
        with open(fd, "wb") as f:
            f.write(data)
            f.flush()
            if was is not None:
                os.fchmod(fd, was.st_mode & 0o7777)
            os.fsync(fd)
            mine = os.fstat(fd)
        # Another name, owner or label of the file would be lost with a new one in its place.
        if was is None or (was.st_nlink == 1 and (was.st_uid, was.st_gid) == (mine.st_uid, mine.st_gid) and stat.S_ISREG(was.st_mode)
                           and not _labels(f"/proc/self/fd/{folder}/{name}")):
            os.replace(new, name, src_dir_fd=folder, dst_dir_fd=folder)
            return
    except OSError as e:
        if e.errno in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG, errno.EIO):
            raise
        # else a folder that takes no new files, a file that is mounted by itself, a disk without modes
    finally:
        with contextlib.suppress(OSError):
            os.unlink(new, dir_fd=folder)
    old = Path(f"/proc/self/fd/{folder}/{name}").read_bytes() if was is not None else None
    try:
        _write_over(name, data, folder)
    except OSError:
        if old is not None:
            with contextlib.suppress(OSError):
                _write_over(name, old, folder)
        raise


def _write_over(name: str, data: bytes, folder: int) -> None:
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o666, dir_fd=folder)
    try:
        left = memoryview(data)
        while left:
            left = left[os.write(fd, left):]
        os.ftruncate(fd, len(data))   # last: until then the rest of the old text keeps its room
    finally:
        os.close(fd)


def _mark_of(text: str) -> str:
    return hashlib.sha256(lineends.plain(text).encode("utf-8", "surrogatepass")).hexdigest()


def _mark(p: Path) -> str:
    """What the file says, whatever its line ends are: a worktree can have other ones."""
    try:
        return _mark_of(lineends.text(p)) if p.is_file() and p.stat().st_size <= bigfile.LIMIT else ""   # a bigger one isn't edited
    except (OSError, ValueError):
        return ""


# Commands that write the files of a project without naming each, and commands that only read what they name.
_WRITES = re.compile(r"(?:^|[\s:;&|/])(?:format|fmt|rustfmt|black|isort|autopep8|yapf|clang-format|pre-commit)\b(?!=)|\b(?:lint|run|make)[ :_-]fix\b"
                     r"|--(?:fix|write|in-place)\b|\b(?:gofmt|prettier)\b[^|;&]*\s-l?w\b|\b(?:sed|perl)\b[^|;&]*\s-[a-zA-Z]*i")
_READS = re.compile(r"\b(?:pytest|unittest|cat|head|tail|less|wc|grep|rg|diff|git\s+(?:log|show|status|blame)|(?:ruff|mypy)\s+check)\b")


def _own_change(command: str, p: Path) -> bool:
    """Whether a change of this file while the command ran is the command's. The person may save a file while the tests run,
    and that is no edit of mentat's."""
    name = re.escape(p.name)
    return bool(_WRITES.search(command) or re.search(rf">\s*['\"]?[^\s|;&]*{name}", command) or p.name in command and not _READS.search(command))


def _on_disk(p: Path) -> bytes | None:
    try:
        return p.read_bytes()
    except OSError:
        return None


_OWN_SRC = Path(__file__).resolve().parent.parent  # the src/ folder this mentat runs from

_GIT_LOCAL_VARS = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX", "GIT_QUARANTINE_PATH"}


def command_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a command mentat runs, minus mentat's own src/ in PYTHONPATH, MENTAT_* runtime vars,
    and git hook/worktree pointer vars (GIT_DIR etc.) that would redirect subprocess git calls to the wrong repo.

    A source tree and the benchmark start mentat with PYTHONPATH=<checkout>/src and MENTAT_* switch/tier
    vars. Commands inherit those, so `pytest` in a worker's worktree or a benchmark clone imported the harness's
    mentat or ran with the parent's switches (e.g. MENTAT_SLIM_TOOLS=0 changing what a tested agent is told)."""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not k.startswith("MENTAT_") and k not in _GIT_LOCAL_VARS and k not in ("OLDPWD", "CDPATH")}  # where mentat was once; another `cd etl`
    for k in PHRASES:  # what opens the person's key file. One that the project itself sets stays
        if k in env and env[k] == os.environ.get(k):
            del env[k]
    env["MENTAT_RUNS_THIS"] = "1"  # settings.py: a script it runs can't change your settings either
    parts = [x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x]
    keep = [x for x in parts if Path(x).resolve() != _OWN_SRC]
    if len(keep) != len(parts):
        if keep:
            env["PYTHONPATH"] = os.pathsep.join(keep)
        else:
            env.pop("PYTHONPATH", None)
    if "PYTEST_XDIST_AUTO_NUM_WORKERS" not in env:
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    avail_gb = int(line.split()[1]) / (1024 * 1024)
                    cap = max(1, min(os.cpu_count() or 1, int(avail_gb * 0.5 / 0.75)))
                    env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = str(cap)
                    break
        except (OSError, ValueError, IndexError):
            pass
    return env


from . import projects  # noqa: E402 - last: it imports this module
