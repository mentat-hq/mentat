"""Hands-off doesn't start another AI agent (claude, codex, ...): the step is rejected at once and listed at the end.

Such an agent reads the project by itself, sends what it picks to its maker and uses up the person's plan, and none of
that can be undone (the person, Dec 25 2026). The setting otherAgents (terminal: --other-agents) can make it ask or allow
instead, for each agent by itself: one that the person never chose, or that mentat learns later, stays rejected.
This finds the program a command starts, not a word in it, because `uv run pytest tests/gemini` is ordinary work. A name hidden in a variable or a script isn't seen.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
from pathlib import Path

from .approvals import (
    _ASSIGN,
    _BLIND,
    _SHELL_KEYWORDS,
    _SHELL_PROGS,
    _UV_RUN_VALUE_OPTS,
    _tokenize,
    each_command,
    hands_off_why,
    in_hands_off,
)

CHOICES = ("reject", "ask", "allow")
AGENTS = {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity (agy)", "kiro-cli": "Kiro", "gemini": "Gemini CLI", "copilot": "GitHub Copilot",
          "cursor-agent": "Cursor", "opencode": "OpenCode", "aider": "Aider", "qwen": "Qwen Code", "amp": "Amp", "crush": "Crush",
          "droid": "Droid", "cline": "Cline"}  # the program, and its name in Settings
# How each takes one question and prints its answer, with its own rules on. "kiro" alone opens an editor, and a small model
# tries just that. Not here: amp, cline, crush and opencode, which approve their own steps when they get their task as a
# command, and aider, whose whole job is to edit. Those ask first, also where the person allows them.
_ASKED = {"claude": "claude -p", "codex": "codex exec", "agy": "agy -p", "kiro-cli": "kiro-cli chat --no-interactive", "gemini": "gemini -p",
          "copilot": "copilot -p", "cursor-agent": "cursor-agent --mode ask -p", "qwen": "qwen -p", "droid": "droid exec"}
_PACKAGES = {"claude-code": "claude", "gemini-cli": "gemini", "opencode-ai": "opencode", "aider-chat": "aider", "qwen-code": "qwen"}
_ONLY_ASKS = {"--version", "-V", "--help", "-h"}  # starts nothing (aider's -v is "verbose")
_BESIDE = {"cat", "head", "tail", "grep", "wc", "cut", "ls", "echo"}  # may feed the question or shorten the answer; rg and jq can do more
# One pipe on its own, written out so that every shell reads it the same way. Nothing in it can start a second program,
# write a file or be read as an option of the agent.
_QUOTED = r"""(?:"(?:[^"\\$`]|\\["\\$`])*"|'[^']*')"""
_ASKS = re.compile(rf"""(?:timeout[ \t]+[0-9]+[smh]?[ \t]+)?(?P<prog>[\w./+-]+)(?P<form>(?:[ \t]+[\w-]+)*?)(?:[ \t]+(?P<question>(?!["']?-){_QUOTED}|\w+))?"""
                   r"(?:[ \t]+2>(?:&1|/dev/null))?")
_HELPS = re.compile(rf"""(?:{"|".join(sorted(_BESIDE))})(?:[ \t]+(?:{_QUOTED}|[\w./=,@%+-]+))*(?:[ \t]+2>(?:&1|/dev/null))?""")
# What the check of paths can't follow: every file of a folder, links too, a name like a web address, and a wait without end
_TOO_FAR = re.compile(r"(?!echo\b).*(?::|\s--\w)|grep.*\s-\w*[rRd]|tail.*\s-\w*[fF]", re.S)
_PART = re.compile(rf"""(?:{_QUOTED}|[^"'|\n])+""")
_PIPE = re.compile(rf"""{_PART.pattern}(?:\|{_PART.pattern})*""")
_WRAPPERS = _BLIND - {"cd", "pushd", "popd", "source", ".", "eval", "function", "alias", "trap",
                      # another computer, container or user: the next word is a host, a file or an image
                      "ssh", "slogin", "mosh", "sshfs", "ssh-copy-id", "scp", "rsync", "sftp", "docker", "docker-compose", "podman",
                      "kubectl", "su", "runuser", "rsh", "dbclient", "autossh", "sshpass", "pssh", "pdsh", "parallel-ssh"}
# The options of a wrapper that take the next word, and how many words come before the command it runs.
_TAKES = {"xargs": "-I -n -P -L -d -E -s -a", "env": "-u -C", "nice": "-n", "timeout": "-s -k", "stdbuf": "-i -o -e", "watch": "-n",
          "sudo": "-u -g", "ionice": "-c -n -p", "parallel": "-j -a", "time": "-o -f", "uv": " ".join(_UV_RUN_VALUE_OPTS)}
_BEFORE = {"timeout": 1, "flock": 1, "taskset": 1, "chrt": 1}
_RUNNERS = {"npx": (), "bunx": (), "uvx": (), "npm": ("exec", "x"), "pnpm": ("dlx", "exec"), "yarn": ("dlx", "exec"),
            "bun": ("x",), "uv": ("run", "tool"), "pipx": ("run",)}


def _outside(ui, question: str) -> str:
    """Why a file that the question names is not the agent's to read, or "". A lone slash (n // 2) names none."""
    named = [w.lstrip("@") for w in re.split(r"[\s\"'`()\[\]{}<>,;]+", question) if w.strip("/@") and ("/" in w or "~" in w)]
    return next((why for w in named if (why := hands_off_why(ui, f"echo {shlex.quote(w)}"))), "")


def _agent(prog: str, rest: list[str]) -> str:
    if prog in AGENTS:
        return "" if len(rest) == 1 and rest[0] in _ONLY_ASKS else prog
    if prog == "gh" and rest[:1] == ["copilot"]:
        return "copilot"
    if prog == "kiro" and rest[:1] == ["chat"]:  # without it, it opens the editor
        return "kiro-cli"
    return "aider" if prog.startswith("python") and rest[:2] == ["-m", "aider"] else ""


def started(command: str, _depth: int = 0, hit=_agent) -> str:
    """The AI agent that this command starts, or "". Another `hit` (program, its words) looks for something else."""
    if _depth > 4:
        return ""
    for text, _ in each_command(command):
        try:
            tokens = _tokenize(text)
            words = [w for i, (w, op) in enumerate(tokens) if not op and not (i and tokens[i - 1][1] and set(tokens[i - 1][0]) & set("<>"))
                     and not (w == "2" and tokens[i + 1:i + 2] and ">" in tokens[i + 1][0])]  # without redirects
        except ValueError:
            words = text.split()
        if name := _program(words, _depth, hit):
            return name
    return ""


def every_started(command: str) -> list[str]:
    """All AI agents that this command starts, each once."""
    found: dict[str, None] = {}

    def look(prog: str, rest: list[str]) -> str:
        if name := _agent(prog, rest):
            found[name] = None
        return ""  # so that it looks on

    started(command, hit=look)
    return list(found)


def _program(words: list[str], depth: int, hit) -> str:
    while words and (_ASSIGN.match(words[0]) or words[0] in _SHELL_KEYWORDS):
        words = words[1:]
    if not words or depth > 4:
        return ""
    prog, rest = Path(words[0]).name, words[1:]
    if name := hit(prog, rest):
        return name
    if prog == "eval":
        return started(" ".join(rest), depth + 1, hit)
    if prog in _SHELL_PROGS:
        at = next((i for i, w in enumerate(rest) if re.fullmatch(r"-[a-z]*c[a-z]*", w)), None)
        return started(" ".join(rest[at + 1:at + 2]), depth + 1, hit) if at is not None else ""
    if prog == "find":
        runs = [i for i, w in enumerate(rest) if w in ("-exec", "-execdir", "-ok", "-okdir")]
        return next((name for i in runs if (name := _program(rest[i + 1:], depth + 1, hit))), "")
    if prog in _RUNNERS:
        if (sub := _RUNNERS[prog]) and rest[:1] and rest[0] not in sub:
            return ""
        rest = _after_options(prog, rest[1:] if sub else rest)
        if prog == "uv" and rest[:1] == ["run"]:  # uv tool run
            rest = _after_options("uvx", rest[1:])
        if rest:  # `@openai/codex@latest`
            name = re.sub(r"(?<=.)@.*", "", Path(rest[0]).name)
            rest = [_PACKAGES.get(name, name) if "/" not in rest[0] or rest[0][0] == "@" else rest[0], *rest[1:]]
        return _program(rest, depth + 1, hit)
    if prog in _WRAPPERS:
        if prog == "command" and rest[:1] and rest[0] in ("-v", "-V"):
            return ""
        rest = _after_options(prog, rest)[_BEFORE.get(prog, 0):]
        if rest and " " in rest[0]:  # watch 'claude -p x'
            return started(rest[0], depth + 1, hit)
        return _program(rest, depth + 1, hit)
    return ""


def _after_options(prog: str, words: list[str]) -> list[str]:
    takes = _TAKES.get(prog, "-p --package --from --with").split()
    while words and words[0].startswith("-"):
        words = words[2 if words[0] in takes else 1:]
    return words


def valid(value) -> bool:
    return isinstance(value, dict) and all(isinstance(k, str) and v in CHOICES for k, v in value.items())


def parse(text: str) -> dict[str, str]:
    """`claude=allow,codex=ask` as the terminal takes it."""
    found = {}
    for part in filter(None, re.split(r"[\s,]+", text)):
        name, _, what = part.partition("=")
        if name not in AGENTS or what not in CHOICES:
            raise ValueError(f"{part!r} isn't AGENT=CHOICE, such as claude=ask. Agents: {', '.join(AGENTS)}. Choices: {', '.join(CHOICES)}")
        found[name] = what
    return found


def choice(ui, name: str) -> str:
    """What Hands-off does with this AI agent: reject, ask or allow. Only the person's own settings say so. One that
    approves its own steps (not in _ASKED) asks at most."""
    told = getattr(ui, "other_agents", None)
    what = told.get(name, CHOICES[0]) if valid(told) else CHOICES[0]
    return "ask" if what == "allow" and asks_first(name) else what


def asks_first(name: str) -> bool:
    return name not in _ASKED


def held(ui, command: str) -> tuple[str, str]:
    """The AI agent in this command that is held back the most, and its choice. ("", "allow") when none is."""
    return min(((n, c) for n in every_started(command) if (c := choice(ui, n)) != "allow"), key=lambda x: CHOICES.index(x[1]), default=("", "allow"))


def installed(name: str) -> bool:
    """For the list in Settings, looked up as the page starts mentat (webhost.py): ~/.local/bin counts too. Windows' folders
    in WSL are left out: looking there takes seconds."""
    path = [str(Path.home() / ".local" / "bin"), *(os.environ.get("PATH") or os.defpath).split(os.pathsep)]
    return bool(shutil.which(name, path=os.pathsep.join(p for p in path if not re.match(r"/mnt/[a-z](/|$)", p))))


def how_to_ask(ui) -> str:
    """For Hands-off's part of the prompt: the installed agents that the person's settings let it start, and the form of
    the command that allowed() takes. "" when there are none, so nobody else's prompt changes."""
    can = [f"{AGENTS[n]}: `{how} \"QUESTION\"`" for n, how in _ASKED.items() if choice(ui, n) != "reject" and installed(n) and _installed(ui, n)]
    free = [AGENTS[n] for n in _ASKED if choice(ui, n) == "allow" and installed(n) and _installed(ui, n)]
    runs = f"That command runs without a yes for {' and '.join(free)}, also after other commands were skipped. " if free else ""
    return ("\nOTHER AI AGENTS on this computer: " + "; ".join(can) + ". Only when the user asks for one by name, ask it with run_command: "
            "exactly that command, no other options. " + runs + "Write the question on one line in double quotes, without \" $ ` or \\ in it. "
            "The agent works in the project's folder and reads its files itself, so name them in the question. Then tell the user what it answered.") if can else ""


def allowed(ui, command: str) -> bool:
    """Runs without a card and outside the write sandbox, because an agent keeps its sign-in and chats in the home folder.
    So nothing else may ride along: only one plain question to the installed agent in the form of _ASKED, perhaps with a
    time limit, what feeds it and what shortens its answer (_BESIDE). Everything else goes the usual way."""
    command = command.strip(" \t\n")
    if not getattr(ui, "hands_off", None) or len(command) > 20_000 or "\0" in command or not _PIPE.fullmatch(command):
        return False
    agents = 0
    for part in (m[0].strip(" \t") for m in _PART.finditer(command)):
        if _HELPS.fullmatch(part):
            if _TOO_FAR.match(re.sub("[\"']", "", part)) or hands_off_why(ui, part):
                return False
            continue
        if not (m := _ASKS.fullmatch(part)):
            return False
        name = Path(m["prog"]).name
        if choice(ui, name) != "allow" or not _installed(ui, name) or m["prog"] not in (name, shutil.which(name)):
            return False
        if m["form"].split() != _ASKED[name].split()[1:] or _outside(ui, m["question"] or ""):
            return False
        agents += 1
    return agents == 1


def _installed(ui, name: str) -> bool:
    """The program is the person's own, not one that lies in the project."""
    path = shutil.which(name)
    return bool(path) and not in_hands_off(ui, path) and not in_hands_off(ui, str(Path(path).resolve()))
