"""Hands-off doesn't start another AI agent (claude, codex, ...): the step is rejected at once and listed at the end.

Such an agent reads the project by itself, sends what it picks to its maker and uses up the person's plan, and none of
that can be undone (the person, Dec 25 2026). The setting mentat.otherAgents (terminal: --other-agents) can make it ask
or allow instead. This finds the program a command starts, not a word in it, because
`uv run pytest tests/gemini` is ordinary work. A name hidden in a variable or a script isn't seen.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from .approvals import (
    _ASSIGN,
    _BLIND,
    _ONLY_READS,
    _SHELL_KEYWORDS,
    _SHELL_PROGS,
    _UV_RUN_VALUE_OPTS,
    _tokenize,
    each_command,
    hands_off_why,
    in_hands_off,
)

CHOICES = ("reject", "ask", "allow")
AGENTS = {"claude", "agy", "kiro-cli", "codex", "gemini", "copilot", "cursor-agent", "opencode", "aider", "qwen",
          "amp", "crush", "droid", "cline"}
_PACKAGES = {"claude-code": "claude", "gemini-cli": "gemini", "opencode-ai": "opencode", "aider-chat": "aider", "qwen-code": "qwen"}
_ONLY_ASKS = {"--version", "-V", "--help", "-h"}  # starts nothing (aider's -v is "verbose")
# Options that switch an agent's own rules off or load others from a file
_UNCHECKED = re.compile(r"\s-\S*(dangerous|bypass|yolo|full-auto|mcp-config|settings|allow-all|trust-all|yes-always)", re.I)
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


def started(command: str, _depth: int = 0) -> str:
    """The AI agent that this command starts, or ""."""
    if _depth > 4:
        return ""
    for text, _ in each_command(command):
        try:
            words = [w for w, op in _tokenize(text) if not op]
        except ValueError:
            words = text.split()
        if name := _program(words, _depth):
            return name
    return ""


def _program(words: list[str], depth: int) -> str:
    while words and (_ASSIGN.match(words[0]) or words[0] in _SHELL_KEYWORDS):
        words = words[1:]
    if not words or depth > 4:
        return ""
    prog, rest = Path(words[0]).name, words[1:]
    if prog in AGENTS:
        said = [w for w in rest if w not in ("1", "2", "/dev/null")]  # `--version 2>&1`
        return "" if len(said) == 1 and said[0] in _ONLY_ASKS else prog
    if prog == "gh" and rest[:1] == ["copilot"]:
        return "copilot"
    if prog.startswith("python") and rest[:2] == ["-m", "aider"]:
        return "aider"
    if prog == "eval":
        return started(" ".join(rest), depth + 1)
    if prog in _SHELL_PROGS:
        at = next((i for i, w in enumerate(rest) if re.fullmatch(r"-[a-z]*c[a-z]*", w)), None)
        return started(" ".join(rest[at + 1:at + 2]), depth + 1) if at is not None else ""
    if prog == "find":
        runs = [i for i, w in enumerate(rest) if w in ("-exec", "-execdir", "-ok", "-okdir")]
        return next((name for i in runs if (name := _program(rest[i + 1:], depth + 1))), "")
    if prog in _RUNNERS:
        if (sub := _RUNNERS[prog]) and rest[:1] and rest[0] not in sub:
            return ""
        rest = _after_options(prog, rest[1:] if sub else rest)
        if prog == "uv" and rest[:1] == ["run"]:  # uv tool run
            rest = _after_options("uvx", rest[1:])
        if rest:  # `@openai/codex@latest`
            name = re.sub(r"(?<=.)@.*", "", Path(rest[0]).name)
            rest = [_PACKAGES.get(name, name) if "/" not in rest[0] or rest[0][0] == "@" else rest[0], *rest[1:]]
        return _program(rest, depth + 1)
    if prog in _WRAPPERS:
        if prog == "command" and rest[:1] and rest[0] in ("-v", "-V"):
            return ""
        rest = _after_options(prog, rest)[_BEFORE.get(prog, 0):]
        if rest and " " in rest[0]:  # watch 'claude -p x'
            return started(rest[0], depth + 1)
        return _program(rest, depth + 1)
    return ""


def _after_options(prog: str, words: list[str]) -> list[str]:
    takes = _TAKES.get(prog, "-p --package --from --with").split()
    while words and words[0].startswith("-"):
        words = words[2 if words[0] in takes else 1:]
    return words


def choice(ui) -> str:
    """What Hands-off does with another AI agent: reject, ask or allow. Only the person's own settings say so."""
    told = getattr(ui, "other_agents", None)
    return told if told in CHOICES else CHOICES[0]


def allowed(ui, command: str) -> bool:
    """Runs without a card and outside the write sandbox, because an agent keeps its sign-in and chats in the home folder.
    So nothing else may ride along: only the installed agent by its bare name, with its own rules on, and commands that
    just read. For the check of files and redirects the agent counts as an echo. The rest goes the usual way."""
    if choice(ui) != "allow" or not getattr(ui, "hands_off", None) or _UNCHECKED.search(command):
        return False
    agents = 0
    for text, _ in each_command(command):
        if not (words := text.split()):
            continue
        if words[0] in AGENTS and _installed(ui, words[0]):
            agents, text = agents + 1, text.replace(words[0], "echo", 1)
        elif words[0] not in _ONLY_READS:
            return False
        if hands_off_why(ui, text):
            return False
    return agents > 0


def _installed(ui, name: str) -> bool:
    """The program is the person's own, not one that lies in the project."""
    path = shutil.which(name)
    return bool(path) and not in_hands_off(ui, path) and not in_hands_off(ui, str(Path(path).resolve()))
