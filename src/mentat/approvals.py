"""Command approvals: prefix rules, Hands-off folder checks, auto presets and the sandbox. Moved out of agent.py unchanged (issue 350)."""
from __future__ import annotations

import contextlib
import ast
import atexit
import copy
import glob
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import warnings
from pathlib import Path
from . import access as access_mod, databases, links
from .cmdrules import GIT, command_prefix, covers, started
from .guard import ghwords
from .startopts import starts_program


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
    return any(tok in s for tok in ("&&", "||", ";", "|", "&", "`", "$(", ">", "<"))

def _expansion_at(command: str) -> int | None:
    """Where the shell would rewrite a word before running it: the first $VAR, `...` or {a,b}. None when it
    wouldn't. Quoting counts, so the `$` in grep 'x$' and the braces in grep -E 'x{2,3}' are plain text."""
    in_sq = in_dq = esc = False
    opened: list[int] = []  # unquoted { still open in this word
    for i, ch in enumerate(command):
        if esc:
            esc = False
        elif in_sq:
            in_sq = ch != "'"
        elif ch == "\\":
            esc = True
        elif ch == "`" or (ch == "$" and re.match(r"[\w{(\[@*#?$!-]" if in_dq else r"[^\s]", command[i + 1:i + 2])):
            return i
        elif ch == '"':
            in_dq = not in_dq
        elif in_dq:
            continue
        elif ch == "'":
            in_sq = True
        elif ch.isspace():
            opened.clear()
        elif ch == "{":
            opened.append(i)
        elif ch == "}":
            del opened[-1:]
        elif opened and (ch == "," or command[i:i + 2] == ".."):
            return opened[0]
    return None


_BRACE_LIST = re.compile(r"\{([\w*.-]*(?:,[\w*.-]*)+)\}")

# These run on another machine or in a container: the paths in their arguments aren't this computer's.
_ELSEWHERE = {"ssh", "docker", "podman", "kubectl"}
# What may follow them in a pipe without moving the whole pipe into the sandbox.
_FILTERS = {"grep", "rg", "head", "tail", "wc", "sort", "cat", "jq", "cut", "uniq"}

# In any code: a cd that goes home; without the sandbox also one that goes back or to a variable.
_CD_HOME, _CD_AWAY = (re.compile(r"(?:^|[\s;&|({!='\"]|^-\w*c)cd(?:['\"]|\s*(?:$|[;&|)}\n" + away + r"]|\d*[<>]" + var + "))")
                      for away, var in (("", ""), ("-", r"|['\"]?\$")))


def _inline_code(words: list[str]) -> bool:
    """True when an interpreter in the command is given code on the command line (bash -c, python3 -c, node -e)."""
    return any(_code_flag_follows(Path(w).name, words[i + 1:]) for i, w in enumerate(words) if _is_inline(Path(w).name))


def _code_flag_follows(prog: str, args: list[str]) -> bool:
    value = False
    for w in args:
        if value:
            value = False
        elif _is_inline_code_flag(prog, w):
            return True
        elif not w.startswith(("-", "+")) or (prog.startswith("python") and w.startswith("-m")):
            return False  # a script or a module: the rest are its own arguments
        else:
            value = _takes_inline_value(prog, w)
    return False


def _code_words_ok(ui, command: str, zones: list[Path]) -> bool:
    """Arguments that are code (bash -c '...', python3 -c, awk, git -c alias): the paths they name count too.
    With the sandbox, code that can't be read runs: a write outside is stopped there and asks. Without it, code
    must pass Hands-off's own check of the folders."""
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    progs = {Path(w).name for w in words}
    inline = any(_is_inline(x) for x in progs)
    git_c = "git" in progs and any(w.startswith("-c") for w in words[1:])
    if not (inline or git_c or progs & {"awk", "gawk", "mawk", "nawk"}):
        return True
    shell = git_c or bool(progs & set(_SHELL_PROGS))
    if sandbox_ready():
        return all(ui.access.code_paths_ok(_fill_text(ui, w), shell, zones, False)
                   and (w == "cd" or not _CD_HOME.search(w)) for w in words[1:])
    if (_inline_code(words) or git_c) and hands_off_why(ui, command, zones):
        return False
    return all(ui.access.code_paths_ok(w, shell, zones) and (w == "cd" or not _CD_AWAY.search(w)) for w in words[1:])


_ENV_NAME = re.compile(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")


# The shell or the sandbox sets these itself, so their value here isn't the one the command sees.
_SHELL_SET = re.compile(r"PWD|OLDPWD|IFS|_|PS\d|OPTIND|RANDOM|SECONDS|LINENO|SHLVL|PPID|E?UID|BASH\w*|LANGUAGE|LC_\w+")


def _env_value(ui, name: str, prog: str = "") -> str | None:
    """What $NAME will be when the command runs, or None when that can't be told or isn't one plain word."""
    if name == "TMPDIR" and sandbox_ready():
        # The sandbox's own folder, writable like the project. These programs can run outside the sandbox.
        return "." if _sandbox_tmp() and prog not in _ELSEWHERE | _FILTERS else None
    if _SHELL_SET.fullmatch(name):
        return None
    from .workspace import command_env  # imports this module
    val = command_env(ui.access.direnv_env()).get(name)
    return val if val and re.fullmatch(r"[\w/.:@%+,=-]+", val) else None


def _fill_text(ui, text: str) -> str:
    """`text` with each known $NAME written out (also \\$NAME: inside double quotes it reaches the inner shell)."""
    return re.sub(r"\\?" + _ENV_NAME.pattern, lambda m: _env_value(ui, m.group(1) or m.group(2)) or m.group(0), text)


# $PWD and $(pwd) are the project, so a word (or =value) that starts with it is read as `./...`. Not `$PWD-old`, a
# folder next to it. The colon form is only for docker's -v $PWD:/app.
_PWD_WORD, _PWD_VOLUME = (re.compile(r"((?:^|[\s=])[\"']?)(?:\$\(\s*pwd\s*\)|\$\{PWD\}|\$PWD)(?=[\"']?(?:[/" + c +
                                     r"\s]|$))") for c in ("", ":"))


def _in_project(ui, command: str) -> tuple | None:
    """(ui as it would be in that project, the command there) for `cd etl && ...`, where mentat's folder holds the
    repository etl. None for any other cd and for variables, which may differ there."""
    from . import projects  # late: it imports this module
    name, rest = projects.command_of(command)
    acc = getattr(ui, "access", None)
    if not name or acc is None or re.search(r"[$`]", rest) or name not in projects.inside(acc.root):
        return None
    ui = copy.copy(ui)
    ui.access = copy.copy(acc)
    ui.access.root = (acc.root / name).resolve()
    return ui, rest

def _auto_allowed(ui, command: str, prefixes: list[str] | None = None, _braces: int = 0) -> bool:
    """Allowlisted prefix, no chaining, no destructive flags, and no paths outside the project,
    to credentials or to .env files. Anything else goes to the person."""
    command = command.strip()
    if prefixes is None and (there := _in_project(ui, command)):  # `cd etl && pytest`: as `pytest` with etl alone open
        inner, rest = there
        return not always_ask_reason(rest, inner.access) and all(_auto_allowed(inner, p) for p in split_chain(rest) or [rest])
    prog = command.split(None, 1)[0] if command else ""
    elsewhere = prog in _ELSEWHERE
    seen = (_PWD_VOLUME if elsewhere else _PWD_WORD).sub(r"\1.", command)
    if _has_shell_chain(command if elsewhere else seen):
        return False
    acc = getattr(ui, "access", None)
    filled = 0
    while (at := _expansion_at(seen)) is not None:
        if m := _BRACE_LIST.match(seen, at):  # src/{a,b}.py: check the command once with each choice
            choices = m.group(1).split(",")
            return len(choices) <= 20 and _braces < 2 and all(
                _auto_allowed(ui, seen[:at] + c + seen[m.end():], prefixes, _braces + 1) for c in choices)
        m = _ENV_NAME.match(seen, at)  # $HOME/x: check the path it stands for; any other expansion asks
        filled += 1
        val = _env_value(ui, m.group(1) or m.group(2), prog) if m and acc is not None and filled <= 20 else None
        if val is None:
            return False
        seen = seen[:at] + val + seen[m.end():]
    allow = prefixes if prefixes is not None else [
        *ui.allow, *(acc.allowed_commands if acc is not None and getattr(ui, "saved_allow", True) else [])]
    if not any(command == a.strip() or command.startswith(a.strip() + " ") for a in allow):
        return False
    if not access_mod.auto_run_ok(command):
        return False
    if always_ask_reason(command, acc):
        return False
    if acc is None:
        return True
    zones = list_zones(ui)
    return acc.command_paths_ok(seen, not elsewhere, zones) and (elsewhere or _code_words_ok(ui, seen, zones))

# The rest of one simple command: a quoted ; or | doesn't end it, nor does the & of 2>&1. Git takes a long option cut
# short (`--del`) and short ones glued together (`-qf`), so the patterns below do too.
_REST = r"""(?:[<>]&|&>|[^\n;&|'"\\]|\\.|'[^']*'|"(?:\\.|[^"\\])*")*"""

# Pushes that overwrite or delete something on the remote, or send a tag (tagpush.py knows the ones that the words don't
# show). They ask in Hands-off too (push_overwrites).
_PUSH_OVERWRITES = [
    (re.compile(GIT + rf"\s+(?:push|send-pack)\b{_REST}\s(?:--for\w*|-\w*f|\+\S)"), "force-pushes"),
    (re.compile(GIT + rf"\s+(?:push|send-pack)\b{_REST}\s(?:--de\w*|--m\w*|--pru\w*|-\w*d|:\S)"), "deletes a branch on the remote"),
    (re.compile(GIT + rf"\s+(?:push|send-pack)\b{_REST}\s(?:--ta\w*|--fol\w*|\S*\brefs/tags/|(?:\S*:)?tags/|tag\s+[^\s;>])"),
     "pushes a tag, which can publish a release"),
]

# Deleting a repository, a release or a branch on GitHub asks in every mode too (the person, Dec 24 2026). Not
# `gh pr merge --delete-branch`: that is the clean-up after a merge.
_GH_GONE = r"/?repos/(?:[^/\s]+/[^/\s?]+|\$[^/\s]+)(?:/releases/\d+|/git/refs/heads/\S+)?/?(?=\s|$)"
_GH_OPT = r"(?:\s+(?:-[^\s;]*(?:\s+(?!_\s)[^-\s;][^\s;]*)?|_(?=\s)))*\s+"  # options may stand before each word: gh -R me/x repo delete, gh pr -d 5 close. A _ is an empty word, which gh passes over
_GITHUB_DELETES = [
    (re.compile(rf"\bgh{_GH_OPT}repo{_GH_OPT}delete(?=\s|$)"), "deletes a repository on GitHub"),
    (re.compile(rf"\bgh{_GH_OPT}release{_GH_OPT}delete(?=\s|$)"), "deletes a release on GitHub"),
    (re.compile(rf"\bgh(?=[^\n;]*\s(?:-X|--method)[\s=]*DELETE\b)(?=[^\n;]*\s(?:https:/{{2}}api\.github\.com)?{_GH_GONE}){_GH_OPT}api(?=\s|$)"
                rf"|\bcurl\b(?=[^\n;]*\s(?:-\w*X|--request)[\s=]*DELETE\b)[^\n;]*\shttps:/{{2}}api\.github\.com{_GH_GONE}"
                rf"|\bgh(?=[^\n;]*\bgraphql\b[^\n;]*delete(?:Ref|Repository)\b){_GH_OPT}api(?=\s|$)", re.I),
     "deletes a repository, release or branch on GitHub"),
    (re.compile(rf"\bgh{_GH_OPT}release{_GH_OPT}(?:create|new|edit|upload)(?=\s|$)"), "publishes or changes a release on GitHub"),
]

def _deletes_branch(text: str) -> str:
    """Why a `gh pr close` deletes the branch too, or ''. One line of push_overwrites' text at a time."""
    for part in re.split(r"[\n;]", text):
        words = part.split()
        for at in (i + 1 for i, w in enumerate(words) if w.rpartition("/")[2] == "gh"):
            names, options = ghwords.read(["" if w == "_" else w for w in words[at:]])
            if names[:2] == ["pr", "close"] and ghwords.on(options, "-d", "--delete-branch"):
                return "deletes a branch on GitHub"
    return ""

_API_WRITES = {"gh": re.compile(r"\s(?:-\w*[XfF]|--method|--(?:raw-)?field|--input)"),
               "curl": re.compile(r"\s(?:-\w*[XFdT]|--request|--data\S*|--json|--form\S*|--upload-file)")}
_API_RELEASE = re.compile(r"\s(?:https:/{2}(?:api|uploads)\.github\.com)?/?repos/[^/\s]+/[^/\s]+/(?:(releases(?!/generate-notes)|git/tags)|git/refs)", re.I)
_API_TAG = re.compile(r"refs/tags/|/tags/|\sref=[@$]|--input", re.I)
_API_MUTATION = re.compile(r"(?:create|update)(?:Release|Ref)\b")

def _changes_release(text: str) -> str:
    """Why a call of GitHub's interface makes or changes a release or tag, or ''. One line of push_overwrites' text at a time."""
    for part in re.split(r"[\n;]", text):
        words = {w.rpartition("/")[2] for w in part.split()}
        if "gh" in words and "graphql" in words and _API_MUTATION.search(part) or ((path := _API_RELEASE.search(part)) and (path[1] or _API_TAG.search(part))
                                                                               and any(p in words and rx.search(part) for p, rx in _API_WRITES.items())):
            return "publishes or changes a release or tag on GitHub"
    return ""

# Commands that ask every time, even with a remembered approval. (pattern, why)
_ALWAYS_ASK = [
    (re.compile(r"\brm\s+(?:-\S+\s+)*-\w*[rRf]"), "deletes files"),
    (re.compile(r"\bfind\b.*\s-(?:delete|exec|execdir|ok|okdir|fprint\w*)\b"), "find that deletes or runs commands"),
    *_PUSH_OVERWRITES,
    (re.compile(GIT + rf"\s+branch\b{_REST}\s(?:--d\w*|--forc\w*|-\w*[dDfMC])"), "deletes or overwrites a branch"),
    (re.compile(GIT + rf"\s+tag\b{_REST}\s(?:--d\w*|--forc\w*|-\w*[df])|{GIT}\s+update-ref\s"),
     "deletes or moves a tag or branch"),
    (re.compile(GIT + rf"\s+worktree\s+remove\b{_REST}\s-(?:-f\w*|f)"), "deletes a worktree with its changes"),
    (re.compile(GIT + r"\s+worktree\s+add\b"), "creates a git worktree"),
    (re.compile(rf"\bgit\b.*\s--no-verify\b|{GIT}\s+commit\b{_REST}\s(?:--no-v\w*|-[aqsve]*n)"), "skips git hooks"),
    (re.compile(GIT + r"\s+rebase\b"), "rewrites history"),
    (re.compile(GIT + rf"\s+commit\b{_REST}\s--am\w*"), "rewrites the last commit"),
    (re.compile(GIT + r"\s+stash\s+(?:drop|clear)\b"), "deletes stashed changes"),
    (re.compile(GIT + rf"\s+(?:reset\b{_REST}\s--(?:h|me)\w*|clean\b{_REST}\s(?:--f\w*|-\w*[fdxX])|restore\s|"
                rf"checkout\b{_REST}\s(?:--(?:f|ou|th|pa)\w*|--\s|-[a-zA-Z]*?[fBp]|\.(?:\s|/|$)|:/|\S*(?:/|\*|\.[a-zA-Z]\w*)(?=\s|$))|"
                rf"switch\b{_REST}\s(?:--for\w*|--di\w*|-[a-zA-Z]*?[fC])|"
                rf"submodule\s+(?:-\S+\s+)*(?:update|deinit)\b{_REST}\s(?:--f(?!i)\w*|-\w*f)|read-tree\b{_REST}\s--res\w*)"),
     "discards changes"),
    (re.compile(GIT + rf"\s+(?:reflog\s+(?:expire|delete|drop)|prune|filter-branch|filter-repo|gc\b{_REST}\s--pru\w*)(?=[\s=;&|)'\"]|$)"),
     "deletes old commits for good"),
    (re.compile(r"\b(?:mkfs\S*|wipefs|shred)\b|\bdd\s+\S*of="), "can wipe disks"),
    (re.compile(r"(?:^|[\s;&|(])sudo\b"), "runs as root"),
    (re.compile(r"(?:^|[\s;&|('\"`/\\])(?:wsl|wslg|bash|powershell|pwsh|cmd)\.exe\b", re.IGNORECASE),
     "runs a Windows or WSL interop command"),
    (re.compile(r"(?:^|[\s;&|('\"`/\\])wsl\b(?:[^\n;&|'\"`]|'[^']*'|\"(?:\\.|[^\"\\])*\")*\s"
                r"(?:-(?!-)[a-zA-Z]*u|--user(?:=|\s|$)|--system\b)",
                re.IGNORECASE),
     "runs as another WSL user"),
    (re.compile(r"\b(?:chmod|chown)\s+-\w*R"), "changes permissions recursively"),
    (re.compile(r"\bcode(?:-insiders)?\b(?:[^\n;&|'\"]|'[^']*'|\"(?:\\.|[^\"\\])*\")*\s--(?:un)?install-extension\b"),
     "installs or removes a VS Code extension"),
]

_GIT_TAKES_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source"}

def _checkout_puts_files_back(command: str, depth: int = 0) -> bool:
    """`git checkout HEAD Makefile` puts the old file back over the changes: two names are a commit and a file. Not
    with -b, -t or --orphan, where they are a new branch and its start."""
    for text, _ in each_command(command):
        try:
            tokens = _tokenize(re.sub(r"\$\([^()]*\)|`[^`]*`", "X", text))
        except ValueError:
            continue
        words = [w for i, (w, op) in enumerate(tokens) if not op and not (i and tokens[i - 1][1])]  # no redirects
        if depth < 2 and any(Path(w).name in _INLINE | {"eval", "foreach"} for w in words) and any(
                _checkout_puts_files_back(w, depth + 1) for w in words if "checkout" in w and " " in w):
            return True
        for at in (i + 1 for i, w in enumerate(words) if Path(w).name == "git"):
            while at < len(words) and words[at].startswith("-"):
                at += 2 if words[at] in _GIT_TAKES_VALUE else 1
            args = words[at + 1:]
            if words[at:at + 1] == ["checkout"] and sum(not w.startswith("-") for w in args) > 1 and not any(
                    re.match(r"-[a-zA-Z]*[bt]|--tr|--or", w) for w in args):
                return True
    return False

# mentat's saved settings hold for every later chat: only the person changes them (`mentat config NAME VALUE`).
_OWN_SETTINGS = [(re.compile(r"(?i)(?<![\w.-])mentat(?:\.exe|\.cli|\.__main__)?(?:\s+>\s+\S+)*\s+config(?:\s+>\s+\S+)*\s+[^\s;>]+(?:\s+>\s+\S+)*\s+[^\s;>]"), "changes mentat's own settings"),
                 (re.compile(r"(?i)(?<![\w.-])mentat(?:\.exe|\.cli|\.__main__)?(?:\s+>\s+\S+)*\s+sietch(?:\s+(?:>\s+\S+|-\S*))*\s+(?:trust|sites)(?:\s+>\s+\S+)*\s+(?!list\b|off\b)[^\s;>]"), "changes the sites you trust"),
                 (re.compile("(?i)MENTAT_RUNS_THIS"), "changes mentat's own settings")]

# Commands that print a password or key which a store keeps for the person: the output goes to the model.
_ON = r"[^\n;|&]*"
_FIRST = (r"(?:^|(?<=[;(`])|\s-exec\s)\s*(?:(?:[A-Za-z_]\w*=[^\s;]*|if|then|elif|else|do|while|until|!|\{|env|command|exec|time|timeout\s+\S+|nohup|uvx|uv\s+run|xargs|sudo|-[^\s;]+)\s+)*"
          r"(?:[^\s;=]*/)?")
_SHOWS_PASSWORD = [(re.compile(
    r"(?<![\w.-])(?:secret-tool\s+(?:lookup|search)\b"
    r"|kwallet-query\b(?=" + _ON + r"\s-(?:[a-zA-Z]*r|-read-password)\b)|kwalletcli\b(?=" + _ON + r"\s-\w*e\b)"
    r"|keyctl\s+(?:print|pipe|read)\b"
    r"|security\s+(?:find-(?:generic|internet)-password\b(?=" + _ON + r"\s-[a-zA-Z]*[wg][a-zA-Z]*\b)|dump-keychain\b(?=" + _ON + r"\s-[a-zA-Z]*d[a-zA-Z]*\b))"
    r"|gpg2?\b(?=" + _ON + r"\s--export-secret-(?:sub)?keys?\b)"
    r"|gh\s+auth\s+(?:token\b(?!\s+(?:-h|--help)\s*(?:$|;))|status\b(?=" + _ON + r"\s(?:-\w*t|--show-token)\b))"
    r"|git(?:\s+-[cC]\s+\S+)*\s+credential(?:-[\w-]+)?\s+(?:fill|get)\b|git-credential-[\w-]+\s(?=" + _ON + r"\bget\b))"
    r"|" + _FIRST + r"(?:(?:go)?pass\s+(?!(?:ls|list|insert|add|edit|generate|rm|remove|delete|mv|move|rename|cp|copy|git|init|help|version|find|search|-h|--help|--version)(?:\s|$)|[#;>|&]|"
    + _ON + r"(?<=\s)(?:-c|--clip)\b)|keyring\s(?=" + _ON + r"\bget\s)|op\s+(?:read\b|item\s+get\b(?=" + _ON + r"\s--reveal\b))|bw\s+(?:get\s+(?:password|totp|notes|item)|list\s+items|export)\b)"
    # inline Python, not a search for these words in files
    r"|\A(?=[\s\S]*?(?<![\w.-])python[\d.]*\s)(?=[\s\S]*?(?:keyring|secretstorage|\bSecret\b))(?=[\s\S]*?(?:get_(?:password|credential|secret)\b|-m\s+keyring\s[^\n;|&]*\bget\s|password_lookup))"),
    "prints a saved password into this chat")]

_INTEROP_EXES = frozenset({"wsl.exe", "wslg.exe", "bash.exe", "powershell.exe", "pwsh.exe", "cmd.exe"})

# How a Python script starts another program. In doubt it counts: then the script's texts are read as commands.
_PY_STARTS = re.compile(r"[pP]open|subprocess|\bpty\b|getoutput|\.system\b(?!\s*\(\))|\bfrom\s+os\s+import|getattr\(\s*os\b|(?<!\.)\beval\s*\("
                        r"|\b(?:exec(?:[lv]p?e?)?|spawn\w*|posix_spawnp?|fork(?:pty)?)\s*\(|\bos\.(?:exec|spawn|posix_spawn|fork)|shell\s*=|\b(?:ba)?sh\b"
                        r"|__import__|import_module|\b(?:runpy|ctypes|pexpect|plumbum|paramiko|fabric|invoke)\b")
# `(pass 5/9)`, `; pass {n}`: a word of a sentence, unless what follows is an option, a quote or what the password manager calls printing.
_PASS_WORD = re.compile(r"(?<![\w./-])pass(?=\s+(?!(?:show|otp|grep)\b)[\w{%(=<>:])")
_BESIDE_SCRIPT = {"cd", "cat", "head", "tail", "grep", "tee", "sort", "uniq", "wc", "echo", "printf", "ls", "mkdir", "rm", "cp", "mv", "export", "set", "true", "sleep"}

def _strings(code: str) -> set[str]:
    """The texts in a Python script, {...} in them as X. Raises SyntaxError or ValueError when it isn't one."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        nodes = list(ast.walk(ast.parse(code)))
    return {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)} | {
        "".join(v.value if isinstance(v, ast.Constant) else "X" for v in n.values) for n in nodes if isinstance(n, ast.JoinedStr)}

def _is_python(code: str) -> bool:
    with contextlib.suppress(SyntaxError, ValueError, RecursionError, MemoryError):
        _strings(code)
        return True
    return False

def _python_texts(command: str) -> set[str]:
    """The quoted texts that only stand in a Python script given as a heredoc, when nothing in the command could run them:
    the script starts no program, and beside it stand only python and commands that never run a text."""
    if "<<" not in command or "pass" not in command or _PY_STARTS.search(command):
        return set()
    try:
        rest, bodies = _heredocs(command)
        outer, starts, target = _tokenize(rest), True, False  # starts: a program's name comes next; target: a redirect's file does
        for w, op in outer:
            if op:
                starts = starts or bool(set(re.sub(r"&>|[<>]&", "", w)) & set(";&|()\n"))
                target = w.rstrip("&")[-1:] in ("<", ">")
            elif "$(" in w or "`" in w:
                return set()
            elif target or "\0" in w:  # the mark of a heredoc
                target = False
            elif starts and not (_ASSIGN.match(w) or w in _SHELL_KEYWORDS | {"timeout", "nohup", "env", "uv", "run"} or re.fullmatch(r"-\S*|\d[\d.]*[smhd]?", w)):
                if w not in _BESIDE_SCRIPT and not re.fullmatch(r"python[\d.]*", Path(w).name):
                    return set()
                starts = False
        found: set[str] = set()
        for body, fed in bodies:
            if fed and ("$(" in body or "`" in body):
                return set()
            found |= _strings(body)
            with contextlib.suppress(ValueError):
                found |= {w for w, op in _tokenize(body) if not op}
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return set()
    return found - {w for w, _ in outer}

def push_overwrites(command: str, depth: int = 0, prose: set[str] | None = None, shell: bool = True) -> str:
    """Why this push (or gh command) loses something on the remote, or a command changes mentat's settings or prints a password, or "". Reads the words as the shell does, so quotes,
    `X=1 git` and `if ...; then git` hide nothing. Not seen: a git alias, a $VAR or a script that does it. In the write
    sandbox guard/git and guard/gh see those. Inside, for a text in the command: `shell` when a shell may run it."""
    prose = _python_texts(command) if prose is None else prose  # texts that only stand in a script and are never run
    # As it stands, then without the texts of heredocs (an apostrophe there opens no quote) and with $'...' as bash reads it.
    readings = list(dict.fromkeys((command, stdin_code(command), stdin_code(command, ansi=True))))
    if why := next((why for r in readings if (why := _overwrites(r, depth, prose, r is readings[-1]))), ""):
        return why
    # "$(...)" and "`...`" run too, though they stand inside a word. In a Python script they are only text.
    if not re.search(r"\$\(|`", readings[-1]) or (not shell and _is_python(command)):
        return ""
    return next((why for part, _ in _commands(readings[-1]) if (why := _overwrites(part, depth, prose, False))), "")

_NESTED = 3  # so many texts inside each other are read
_STARTS = re.compile(_PY_STARTS.pattern + r"|child_process|(?<![.\w])system\b")  # also in Node, Perl and Ruby
_QUOTED = re.compile(r"""\\.|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|['"]""", re.S)  # the last one keeps it from starting over at each quote

def _unread(command: str, at: int, depth: int, prose: set[str]) -> str:
    """push_overwrites for a text whose quotes don't pair as a shell's do. A shell runs the lines before that place. A script
    in another language has its own quotes: the texts in them count, as prose when it starts no program."""
    texts, before = set(), {command[:at]}
    if depth >= _NESTED:
        return ""
    if depth:
        try:
            texts, before = _strings(command), set()
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            texts = {m[0][1:-1] for m in _QUOTED.finditer(command) if len(m[0]) > 2 and m[0][0] != "\\"}
        if not _STARTS.search(command):
            texts = {_PASS_WORD.sub("text", w) for w in texts}
    return next((why for w in sorted(texts | before) if re.search(r"\s", w) and (why := push_overwrites(w, depth + 1, prose))), "")

def _overwrites(command: str, depth: int, prose: set[str], last: bool) -> str:
    """push_overwrites for one reading of the command. Only the last one says what to do when it can't be read."""
    try:
        tokens = _tokenize(command)
    except _Unread as e:
        return _unread(command, e.at, depth, prose) if last else ""
    # Spaces, quotes and ; & | inside a word (a folder's name, a message) don't end it.
    words = [re.sub(r"[\s;&|'\"\\]|^$", "_", w) if not op else ";" if set(re.sub(r"[<>]&|&>", "", w)) & set(";&|()\n") else ">"
             for w, op in tokens]
    text = " ".join(words)
    if why := next((why for rx, why in (*_PUSH_OVERWRITES, *_GITHUB_DELETES, *_OWN_SETTINGS, *_SHOWS_PASSWORD) if rx.search(text)), "") or _deletes_branch(text) or _changes_release(text):
        return why
    names = {Path(w).name for w, op in tokens if not op}
    if depth < _NESTED and names & (_INLINE | {"eval", "foreach"}):
        shell = bool(names & {*_SHELL_PROGS, "eval", "foreach"})
        return next((why for w, op in tokens if not op and re.search(r"\s", w) and (why := push_overwrites(_PASS_WORD.sub("text", w) if w in prose else w, depth + 1, prose, shell))), "")
    # git -c alias.x='!git push -f': git runs what follows the !
    return next((why for w, op in tokens if not op and "=!" in w and depth < _NESTED and (why := push_overwrites(w.split("=!", 1)[1], depth + 1, prose))), "")

def _tag_push(command: str, access) -> str:
    from . import tagpush
    return tagpush.why(command, access)

def always_ask_reason(command: str, access=None) -> str:
    """Why a command must be approved every time ("" when it can be remembered)."""
    try:
        tokens = _tokenize(command)
    except ValueError:
        tokens = []
    saw_wsl = False
    for w, is_op in tokens:
        if is_op:
            if "(" in w or not set(w) & set("<>"):
                saw_wsl = False
            continue
        base = Path(w).name.lower()
        if base in _INTEROP_EXES:
            return "runs a Windows or WSL interop command"
        if base == "sudo":
            return "runs as root"
        if base == "wsl":
            saw_wsl = True
            continue
        if saw_wsl:
            wl = w.lower()
            if (
                re.match(r"-(?!-)[a-z]*u", wl)
                or wl == "--user"
                or wl.startswith("--user=")
                or wl == "--system"
            ):
                return "runs as another WSL user"
    norm = re.sub(
        r"(\\*)\r?\n",
        lambda m: m.group(1)[:-1] if not m.group(0).endswith("\r\n") and len(m.group(1)) % 2 == 1 else m.group(1) + "\n",
        command,
    )
    for rx, why in _ALWAYS_ASK:
        if rx.search(norm) or rx.search(command):  # a comment ends with its line, also after a backslash
            return why
    bare = []   # `git push "--delete" origin b`: the shell takes the quotes away, so look at each git command without them too
    for part in [*(split_chain(norm) or norm.splitlines()), *command.splitlines()] if "git" in norm else []:
        with contextlib.suppress(ValueError):
            bare.append(" ".join(w for w in shlex.split(part) if not re.search(r"\s", w)))   # no option holds a space: a message does
    for rx, why in _ALWAYS_ASK:
        if any(re.match(r"\S*git\s", b) and rx.search(b) for b in bare):
            return why
    if "checkout" in norm and (_checkout_puts_files_back(norm) or _checkout_puts_files_back(command)):
        return "discards changes"
    if why := push_overwrites(command) or _tag_push(command, access):
        return why
    if access is not None and access.command_touches_secrets(command):
        return "reads credentials or secrets"
    return ""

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
    from . import outside, sietch
    if sietch.ROOM.alone:  # no rule either: what is remembered now would hold in the next chats too
        forced = getattr(ui, "force_card", False)
        return {"why": outside.why(ui, cmd, forced if isinstance(forced, str) and forced else f"Asks every time: {why}" if why else hands_off_card_why(ui, cmd))}
    if why:
        return {"why": f"Asks every time: {why}"}
    if _destroys(ui, cmd):
        return {"why": hands_off_card_why(ui, cmd)}
    if acc is not None and (why := _opens_key(ui, _parts_and_folders(ui, cmd, acc.root))):  # asked each time, so no "Always"
        return {"why": f"Asks every time: {why}"}
    if getattr(ui, "force_card", False):  # a yes runs it outside the sandbox, once: the files it uses can change later
        return {}
    if to := _uploads(ui, cmd):
        from . import sites
        site = sites.on_card(ui, cmd)
        if not sites.allowed(ui.access):  # nor an "Always" for this text: that would be trust by another name
            return {"why": f"Sends data to {site or to}. Trusting new sites is off. Turn it on in Settings under Security, or with mentat sietch trust on."}
        if site:
            return {"why": "Sends data to a site you haven't trusted:", "site": site}
        return {"chat": True, "project": {"kind": "exact", "rule": cmd}}
    prefix = command_prefix(cmd)
    if prefix and _auto_allowed(ui, cmd, [prefix]):
        return {"chat": True, "project": {"kind": "prefix", "rule": prefix}}
    need = _chain_prefixes(ui, cmd)
    if need:  # `ps aux | grep x`: remember `ps`, so the next ps pipe doesn't ask again (grep is already allowed)
        return {"chat": True, "project": {"kind": "prefix", "rule": ", ".join(need), "parts": need}}
    if _always_outside(ui, cmd) is None:
        return {}
    return {"chat": True, "project": {"kind": "exact", "rule": cmd}}

_BLIND = {"cd", "pushd", "popd", "eval", "exec", "source", ".", "sudo", "su", "doas", "xargs", "parallel",
          "env", "nohup", "timeout", "nice", "watch", "ssh", "scp", "rsync", "sftp", "docker", "kubectl",
          "chroot", "command", "builtin", "trap", "alias", "setsid", "stdbuf", "ionice", "chrt", "taskset",
          "flock", "unbuffer", "script", "strace", "ltrace", "gdb", "busybox", "fakeroot", "unshare",
          "nsenter", "systemd-run", "at", "batch", "crontab", "bwrap", "firejail", "runuser", "pkexec",
          "wsl", "wsl.exe", "powershell.exe", "pwsh.exe", "cmd.exe",
          "sshpass", "autossh", "slogin", "mosh", "sshfs", "ssh-copy-id", "pssh", "pdsh", "parallel-ssh",
          "torsocks", "proxychains", "proxychains4", "caffeinate", "faketime", "entr", "dbus-run-session",
          "tmux", "screen", "function", "coproc", "time", "ssh-agent", "rsh", "dbclient", "podman", "docker-compose"}

_INLINE = {"bash", "sh", "zsh", "dash", "fish", "ksh", "python", "python3", "node", "perl", "ruby", "php",
           "deno", "bun", "pwsh", "powershell"}

# Shell words after which a new command starts (`if cd; then ...`, `! cd`, `{ cd; }`).
_SHELL_KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "time", "{", "}", "fi",
                   "done", "esac"}

_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")

_SYSTEM_BIN = ("/usr/", "/bin/", "/sbin/")

def in_hands_off(ui, path: str | Path, zones: list[Path] | None = None) -> bool:
    """True when Hands-off mode is on and the path (relative paths from the project) is inside one of
    the folders the person picked for it (or inside `zones` when given)."""
    zones = (getattr(ui, "hands_off", None) or []) if zones is None else zones
    if not zones or getattr(ui, "edit_held", False):  # an edit of what git runs
        return False
    acc = getattr(ui, "access", None)
    root = acc.root if acc is not None else Path.cwd()
    try:
        p = links.real(root / Path(str(path)).expanduser())
    except (OSError, RuntimeError, ValueError):  # links in a circle. ValueError: a NUL in it
        return False
    from . import sietch
    home = acc.home if acc is not None else Path.home().resolve()
    return any(p == z or z in p.parents for z in zones) and not sietch.sets_up(p, zones, home) or (
        zones == getattr(ui, "hands_off", None) and _in_scratch(ui, scratch_path(ui, p)))

def _text_ok(ui, text: str, zones: list[Path], depth: int, runs: bool = True) -> bool:
    """A quoted string with spaces may be code something else runs (`trap '...'`, `find -exec sh -c '...'`,
    `echo '...' | sh`, git aliases, awk system()): it must pass the same check as a command. Not `runs`: a message or a
    pattern, where @/lib/x is an import."""
    if depth > 2:
        return False
    if re.search(
        r"(^|[\s;&|({!'\"`])(cd|pushd|popd|eval|exec|source|sudo|scp|rsync|sftp|ssh|"
        r"(?i:wsl|[a-z0-9_.-]+\.exe))([\s;&|)}\"'`]|$)",
        text,
    ):
        return False
    for w in re.findall(r"[^\s'\"(){};|&<>,]+", text):  # check path-like words before command parse (catches ' ..')
        if w.startswith("~") or "/" in w or w.startswith(".."):
            if not in_hands_off(ui, w, zones):
                return False
        if runs and _hidden_path_outside(ui, w, zones):
            return False
    return True

# The few expansions Hands-off can see through (#302). `$(pwd)`, `$PWD` and `` `pwd` `` are the folder the
# command runs in. `NAME=$NAME:...` (also with export) only extends a search path the agent already has, so
# that self-reference is dropped before the check; every other `$` still goes to the card.
_PWD = re.compile(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`|\$\{PWD\}|\$PWD(?![A-Za-z0-9_])")

_SELF_REF = re.compile(r"(?P<pre>(?:^|[;&|(\n])\s*(?:export\s+)?)(?P<name>[A-Za-z_][A-Za-z0-9_]*)="
                            r"(?P<q>\"?)(?P<val>[^\s;&|()<>'\"`]*)(?P=q)(?=[\s;&|)]|$)")

# `uv run` options that take a value. --directory and --project move where it runs: checked as paths.
_UV_RUN_VALUE_OPTS = {"--with", "--with-editable", "--with-requirements", "--python", "-p", "--package",
                      "--extra", "--group", "--only-group", "--env-file", "--index", "--default-index",
                      "--directory", "--project", "--script", "-w"}

def hands_off_expand(ui, command: str) -> str:
    """The command with the expansions Hands-off understands written out (see _PWD, _SELF_REF)."""
    acc = getattr(ui, "access", None)
    root = str(acc.root if acc is not None else Path.cwd())
    out = _PWD.sub(lambda m: shlex.quote(root), command)

    def drop_self(m: re.Match) -> str:
        name, val = m.group("name"), m.group("val")
        parts = val.split(":")
        keep = [x for x in parts if x not in (f"${name}", f"${{{name}}}")]
        if len(keep) == len(parts):
            return m.group(0)
        rest = ":".join(x for x in keep if x)
        return f"{m.group('pre')}{name}={m.group('q')}{rest}{m.group('q')}"
    return _SELF_REF.sub(drop_self, out)

def hands_off_ok(ui, command: str, zones: list[Path] | None = None, _depth: int = 0) -> bool:
    """Hands-off runs a command without asking only when every argument that could be a path stays in the
    picked folders (or `zones`). Anything it can't see through ($VARS, `...`, cd, heredocs, {a,b} braces,
    a shell reading code from a pipe) goes back to the normal card."""
    return not hands_off_why(ui, command, zones, _depth)

def _assign_why(ui, val: str, zones: list[Path]) -> str:
    """Why an assignment's value (X=val, export X=val) reaches outside: each part of a a:b:c path list counts."""
    if "://" in val:
        return ""
    for part in val.split(":"):
        if part and ("/" in part or part.startswith(("~", "."))) and not in_hands_off(ui, part, zones):
            return f"{part} is outside your folders"
    return ""

def hands_off_card_why(ui, command: str) -> str:
    """The line on a Hands-off approval card that says why this command still asks (#302): only the reason."""
    from . import outside
    why = hands_off_asks(ui, command) if getattr(ui, "hands_off", None) else _preset_why(ui, command)
    return outside.why(ui, command, "I" + why[1:] if why.startswith("it") else why)

def _preset_why(ui, command: str) -> str:
    """Why an Aggressive preset asks before this command."""
    acc = getattr(ui, "access", None)
    if acc is None or not runs_most(ui) or preset_asks(ui, command):
        return ""
    return (f"it {why}" if (why := push_overwrites(command) or _tag_push(command, acc)) else f"it sends data to {to}" if (to := _uploads(ui, command))
            else _destroys(ui, command) or hands_off_why(ui, command, acc.folders))

# Programs that hand the work to something outside the sandbox: another computer, root, a service or Windows.
_LEAVES_SANDBOX = {"docker", "docker-compose", "podman", "kubectl", "ssh", "scp", "sftp", "slogin", "sshpass", "autossh",
                   "mosh", "sshfs", "ssh-copy-id", "pssh", "pdsh", "parallel-ssh", "rsh", "dbclient", "sudo", "su", "doas",
                   "pkexec", "runuser", "systemd-run", "nsenter", "at", "batch", "crontab", "tmux", "screen", "wsl"}
_RUNS_ARGUMENTS = _BLIND - {"cd", "pushd", "popd", "source", "."} | {"find", "uv"}  # another command stands in them
_ONLY_READS = _FILTERS - {"sort"} | {"ls", "stat", "file", "du", "echo", "diff"}
_PLAIN_PROGRAMS = _ONLY_READS | {"sort", "sed", "git", "gh", "pytest", "rm", "cp", "mv", "make", "npm"}  # what follows is no command

def hands_off_asks(ui, command: str, _depth: int = 0, _here: Path | None = None) -> str:
    """Why this command needs a card in Hands-off, or "". Where the write sandbox works, a command that can't be read
    ($VARS, heredocs, node -e) runs in it: a write outside the folders is stopped there and asks, and so does a push that
    overwrites. What still asks first is what the sandbox can't hold."""
    zones = getattr(ui, "hands_off", None) or []
    if not zones:
        return "Hands-off is off"
    if why := push_overwrites(command) or _tag_push(command, getattr(ui, "access", None)):
        return f"it {why}"
    from . import other_agents
    if name := other_agents.held(ui, command)[0]:
        return f"it starts another AI agent, {name}"
    if to := _uploads(ui, command):
        return f"it sends data to {to}"
    if why := _destroys(ui, command, _here):
        return why
    acc = getattr(ui, "access", None)
    _here = _here or (acc.root if acc is not None else Path.cwd())
    parts = _parts_and_folders(ui, command, _here)
    if why := _opens_key(ui, parts):
        return why
    why = hands_off_why(ui, command)
    if not why or not sandbox_ready() or not _guard_ready():
        return why
    for text, tokens, every, heres in parts:
        files = [i for i in range(1, len(tokens)) if tokens[i - 1][1] and set(tokens[i - 1][0]) & set("<>")]
        words = [w for i, (w, op) in enumerate(tokens) if not op and i not in files]
        prog = Path(words[0]).name if words else ""
        passes_on = prog in _RUNS_ARGUMENTS or "&>" in text  # one sh reads `x &>f cmd` as two commands
        for name in (Path(w).name for w in (words if passes_on else words[:1])):
            if name.lower() in _LEAVES_SANDBOX or name.lower().endswith(".exe"):
                return f"it uses {name}, which works outside the sandbox"
            if (name in _PLAIN_PROGRAMS or _is_inline(name)) and "&>" not in text:
                break
        if prog == "rsync" and any(re.match(r"rsync://|[\w.@-]+:", w) for w in words[1:]):
            return "it copies to or from another machine"
        if prog in ("code", "code-insiders") and any("install-extension" in w for w in words):
            return "it installs or removes a VS Code extension"
        if access_mod.leaves_by_wildcard(text) and not _shows_names_only(acc, words, heres):
            return _BY_WILDCARD
        if why := _reaches_private(ui, every, zones, prog in _ONLY_READS and not files, heres):
            return why
        if _depth < 2 and (prog in _SHELL_PROGS or prog in ("eval", "trap")):  # bash -c 'docker ps'
            if len(heres) > 20:
                return "it changes folder too often to check"
            inline = _inline_code(words)  # bash -c docker: one word is code too
            if why := next((y for w in words[1:] if (inline or re.search(r"\s", w)) and not w.startswith("-")
                            for here in heres if (y := hands_off_asks(ui, w, _depth + 1, here))), ""):
                return why
    return ""

def _parts_and_folders(ui, command: str, here: Path) -> list[tuple[str, list[tuple[str, bool]], list[str], list[Path]]]:
    """Each command in the text: the text, its tokens, its words, and the folders it may run in."""
    run_in = _folders_after_cd(ui, command, here)
    visited = list(dict.fromkeys([here, *(d for ds in run_in.values() for d in ds)]))
    out, heres, last = [], visited, ()
    for text in dict.fromkeys(text for text, _ in each_command(command)):
        try:
            tokens = _tokenize(text)
        except ValueError:
            tokens = [(w, False) for w in text.split()]
        every = [w for w, op in tokens if not op]
        if (key := tuple(every)) in run_in:
            heres, last = list(run_in[key]), key
        elif key and last[-len(key):] != key:  # else the same command without the `if` or X=1 in front
            heres, last = visited, ()
        out.append((text, tokens, every, heres))
    return out

def _shows_names_only(acc, words: list[str], heres: list[Path]) -> bool:
    """ls, rm, echo, test, find, `git add`: they never print what is in the files they name."""
    if words[:2] == ["git", "mv"]:  # under a name that isn't a key's, the next command could print it
        to = next((os.path.expanduser(w) for w in reversed(words[2:]) if not w.startswith("-")), "")
        return all(acc.is_secret(here / to) or os.path.isdir(here / to) for here in heres)
    if words[:1] == ["git"]:
        return (words[1:2] in (["add"], ["status"], ["rm"], ["check-ignore"], ["reset"], ["ls-files"])
                or words[1:3] in (["restore", "--staged"], ["restore", "-S"])) and not any(  # -p, -e, -i, -v, --stdin show text
            re.match(r"-\w*[peiv]|--(?:pa|e|inter|v|st(?!a)|s$)", w) for w in words[2:])
    if words[:1] == ["find"]:
        return not any(w.startswith(("-exec", "-ok", "-files")) for w in words)
    return words[:1] in ([x] for x in ("ls", "rm", "chmod", "chown", "touch", "test", "[", "[[", "stat", "echo", "printf"))

# Options of grep, rg, ag, ack and git grep that name no file, and those followed by a number.
_SEARCH_OPTION = re.compile(r"-[rRniIlLwvEFGPHhoqscaxzUuSNbZ0]*(?:[ABCm]?\d+)?|--(?:(?:include|exclude|exclude-dir|glob|type|colou?r|context|max-count)=.*|"
                            r"line-number|ignore-case|files-with-matches|word-regexp|fixed-strings|count|hidden|no-heading|colou?r|cached|untracked)")
_SEARCH_NUMBER = re.compile(r"-[rRniIlLwvEFGPHhoqscaxzUuSNbZ0]*[ABCm]")

def _without_search_text(words: list[str]) -> list[str]:
    """The words of a grep without the text it looks for, which may be a key's name. All of them when an option isn't known."""
    prog = Path(words[0]).name if words else ""
    first = 2 if words[:2] == ["git", "grep"] else 1
    if first == 1 and prog not in ("grep", "egrep", "fgrep", "rg", "ag", "ack"):
        return words
    text, given, i = None, set(), first
    while i < len(words):
        w, after = words[i], words[i + 1:i + 2]
        if w == "--":
            text = i + 1 if text is None else text
            break
        if w == "-e":
            given.add(i + 1)
        if w == "-e" or (_SEARCH_NUMBER.fullmatch(w) and after and after[0].isdigit()) or (prog == "rg" and w in ("-t", "-T", "-g")):
            i += 1
        elif w.startswith("-") and (w == "-" or not _SEARCH_OPTION.fullmatch(w)):
            return words
        elif not w.startswith("-") and text is None:
            text = i
        i += 1
    given = given or {text}
    return [w for i, w in enumerate(words) if i not in given or re.search(r"[*?\[]", w)]  # the shell may fill in a wildcard

def _opens_key(ui, parts: list, depth: int = 0) -> str:
    """Why these commands ask in any folder: a word leads to a key file (or other credentials) that is there."""
    acc = getattr(ui, "access", None)
    for _, tokens, words, heres in parts if acc is not None else ():
        run = words[next((i for i, w in enumerate(words) if w not in _SHELL_KEYWORDS and not _ASSIGN.match(w)), 0):]
        to_file = [i for i in range(1, len(tokens)) if tokens[i - 1][1] and set(tokens[i - 1][0]) & set("<>")]
        plain = [w for i, (w, op) in enumerate(tokens) if not op and i not in to_file]
        at = len(words) - len(run)
        if _shows_names_only(acc, plain[at:], heres):
            continue
        words = [*(tokens[i][0] for i in to_file), *plain[:at], *_without_search_text(plain[at:])]
        names = [Path(w).name for w in run]
        shell = names[:1] in (["eval"], ["trap"], ["watch"]) or any(n in _SHELL_PROGS for n in names)
        code = _inline_code(run) or names[:1] in (["eval"], ["trap"], ["watch"], ["sed"], ["awk"], ["gawk"], ["mawk"])
        for word in (_fill_text(ui, w) for w in words):
            pieces = re.findall(r"[^\s'\"(){}\[\];|&<>,=`]+", word) if code and not shell else []
            for here in heres:
                if why := next((f"{x} {is_key}" for x in dict.fromkeys([word, *pieces, *acc.path_readings(word)])
                                if (is_key := _is_key(acc, here, x, x == word or x in pieces))), ""):
                    return why
                if code and shell and depth < 3 and re.search(r"\s", word) and (
                        why := _opens_key(ui, _parts_and_folders(ui, word, here), depth + 1)):
                    return why
    return ""

def _is_key(acc, here: Path, name: str, fill: bool) -> str:
    """Whether the name leads to credentials that are there, in words, or "". `fill`: also try its wildcards, as the shell does."""
    many = "names more files than mentat can check"
    try:
        p = here / os.path.expanduser(name)
        if name and os.path.lexists(p):
            return "holds credentials" if p.exists() and acc.is_secret(p.resolve()) else ""
        if not fill or name.startswith("-") or not re.search(r"[*?\[{]", name):
            return ""
        from .workspace import _expand_braces  # imports this module
        every = _expand_braces(name)
        if len(every) >= 32:  # it stops there
            return many
        for one in every:
            for x in _filled(acc, here / os.path.expanduser(re.sub(r"\{[^{}/]*\}", "*", one))):  # {a..c}: any name
                if x.exists() and acc.is_secret(x.resolve()):
                    return "holds credentials"
        return ""
    except _TooMany:
        return many
    except (OSError, RuntimeError, ValueError):
        return ""

class _TooMany(Exception):
    """More names than mentat looks through before a command."""

def _filled(acc, path: Path) -> list[Path]:
    """What the wildcards in any part of a path lead to. In the last part only links and what a key is called: there may be
    thousands of others."""
    parts, at, end = path.parts, [Path(path.parts[0])], time.monotonic() + 2
    for n, part in enumerate(parts[1:], 2):
        if not re.search(r"[*?\[]", part):
            at = [d / part for d in at]
            continue
        found = [d / ".." for d in at] if n < len(parts) and part[0] == "." and access_mod.shell_match("..", part) else []
        for d in at:
            try:
                every = acc.is_secret(d.resolve())
                with os.scandir(d) as names:
                    for e in names:
                        if time.monotonic() > end:
                            raise _TooMany
                        if access_mod.shell_match(e.name, part) and (e.name[0] != "." or part[0] == ".") and (
                                e.is_dir() if n < len(parts) else every or e.is_symlink() or access_mod._SECRET_NAMES.match(e.name) or e.name in access_mod._SECRET_FILES):
                            found.append(d / e.name)
            except OSError:  # no folder, or not to be looked at
                continue
        at = found
    return at

def _folders_after_cd(ui, command: str, here: Path) -> dict[tuple, dict[Path, None]]:
    """The words of each command and the folders it runs in, after `cd FOLDER` with a plain name. One in ( ) counts there."""
    try:
        tokens = _tokenize(stdin_code(command))
    except ValueError:
        return {}
    out, outer, words, plain, start, redir = {}, [], [], [], here, False
    for w, op in [*tokens, ("\n", True)]:
        if not op:
            words.append(w)
            plain += [] if redir or w in _SHELL_KEYWORDS or re.match(r"-.", w) else [w]
        elif ends := set(re.sub(r"[<>]&|&>", "", w)) & set(";&|()\n"):
            out.setdefault(tuple(words), {})[here] = None
            if plain == ["cd"] and "-" not in words:
                here = ui.access.home if getattr(ui, "access", None) else Path.home()
            elif plain[:1] == ["cd"] and len(plain) == 2:
                try:
                    to = _fill_text(ui, plain[1])
                    here = start if re.search(r"[$`*?\[]|^-", to) else links.real(here / os.path.expanduser(to))
                except (OSError, RuntimeError, ValueError):  # links in a circle
                    here = start
            words, plain = [], []
            for ch in w if ends & set("()") else "":
                if ch == "(":
                    outer.append(here)
                elif ch == ")" and outer:
                    here = outer.pop()
        redir = op and bool(set(w) & set("<>"))
    return out

def free_read(ui, path: str, kind: str) -> bool:
    """Hands-off shows no card to read this: it is in the folders, or it is a plain file elsewhere and commands could
    read it too (they run in the write sandbox). Credentials always ask, a .env outside the folders, and a hidden folder that
    is private or that mentat doesn't know."""
    from . import sietch
    acc = getattr(ui, "access", None)
    if not in_hands_off(ui, path) and any(sietch.asks(x, acc.home if acc else Path.home()) for x in (Path(os.path.normpath(path)), Path(path).resolve())):
        return False
    return kind != "credentials" and (in_hands_off(ui, path) or (
        kind == "outside" and not access_mod.is_env_file(Path(path)) and bool(getattr(ui, "hands_off", None)) and sandbox_ready()))

def _reaches_private(ui, words: list[str], zones: list[Path], reads: bool, heres: list[Path]) -> str:
    """Why these words of a command ask although it runs in the sandbox: they name credentials, a .env outside the
    folders (not for `ls` or `test`, which don't open it), or (unless it only `reads`) a folder with the downloads of
    npm, uv and pip, which the sandbox has its own of, or one that holds such a folder, like `rm -rf ~`, or a hidden folder that mentat doesn't know.
    A .env counts from `heres`, where the command runs."""
    from . import sietch
    acc = getattr(ui, "access", None)
    if acc is None:
        return ""
    if words[:1] == ["cd"] and all(re.match(r"-.", w) for w in words[1:]):
        return "it goes to your home folder"
    open_to_all = [(acc.home / c).resolve() for c in _HOME_CACHES]
    shell = bool(words) and Path(words[0]).name in (*_SHELL_PROGS, "eval", "trap")
    inline = _inline_code(words)
    prog = next((w for w in words if w not in _SHELL_KEYWORDS and not _ASSIGN.match(w)), "")
    for at, word in enumerate(words):  # the first one, the program itself, may live in ~/.cache
        word = _fill_text(ui, word)
        spaced = any(c.isspace() for c in word) or words[0] in ("sed", "awk", "gawk", "mawk")
        code = inline or spaced
        if code and shell and _CD_HOME.search(word):
            return "it goes to your home folder"
        whole = [] if spaced else [word, *acc.path_readings(word)]
        pieces = re.findall(r"[^\s'\"(){}\[\];|&<>,=`]+", word) if code else []
        for piece in dict.fromkeys([*whole, *(r for x in pieces for r in [x, *acc.path_readings(x)])]):
            bare = re.split(r"[*?\[]", piece, maxsplit=1)[0]
            if bare != piece:
                bare = bare[:bare.rfind("/") + 1]  # ~/.c* may be ~/.cache
            for here in heres if prog not in ("ls", "test", "[", "[[", "stat", "echo") else ():
                try:
                    p = here / Path(bare).expanduser()
                    if not access_mod.is_env_file(p) and not os.path.islink(p):  # it may be a link to one
                        continue
                    p = p.resolve()
                except (OSError, RuntimeError, ValueError):
                    continue
                if access_mod.is_env_file(p) and acc.where(p) != "project" and not in_hands_off(ui, p, zones):
                    return f"{piece} may hold secrets"
            if not ("/" in bare or bare.startswith(("~", ".."))) or (code and not shell and not bare.strip("/~") and piece not in whole):
                continue  # a lone / or ~ in code is an operator
            try:
                said = acc.root / Path(bare).expanduser()
                p = said.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            if in_hands_off(ui, p, zones):
                continue
            if acc.is_secret(p):
                return f"{piece} holds credentials"
            if any(sietch.unlisted(x, acc.home) for x in (p, Path(os.path.normpath(said)))) and os.path.lexists(p) and not any(sietch.opens(x, p, acc.home) for x in (*acc.read_folders(), *acc.folders, *acc.session_ok)):
                return f"{piece} may hold a sign-in"
            if not reads and not (at == 0 and "/.cache/" in str(p)) and any(p == c or p in c.parents or c in p.parents for c in open_to_all):
                return f"{piece} is outside your folders"
    return ""

# Per-interpreter options taking a separate non-script value (so the next token must NOT satisfy inline_file).
_INLINE_VALUE_OPTS: dict[str, set[str]] = {
    "python": {"-W", "-X", "--check-hash-based-pycs"},
    "shell": {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"},
    "node": {"-r", "--require", "--import", "--loader", "--conditions", "-C", "--input-type", "--title"},
    "perl": {"-I", "-M", "-m"},
    "ruby": {"-I", "-r", "-C", "-K", "-E"},
    "php": {"-d", "-c", "-z"},
}


_SHELL_PROGS = ("bash", "sh", "zsh", "dash", "fish", "ksh")


def _inline_value_opts(prog: str) -> set[str]:
    if prog.startswith("python"):
        return _INLINE_VALUE_OPTS["python"]
    if prog in _SHELL_PROGS:
        return _INLINE_VALUE_OPTS["shell"]
    return _INLINE_VALUE_OPTS.get(prog, set())


def _takes_inline_value(prog: str, w: str) -> bool:
    opts = _inline_value_opts(prog)
    if w in opts:
        return True
    if len(w) > 2 and w[0] in "-+" and w[1] != w[0] and "=" not in w:
        pfx = w[0]
        for idx, ch in enumerate(w[1:], 1):
            if f"{pfx}{ch}" in opts:
                return idx == len(w) - 1
    return False


def _is_inline(prog: str) -> bool:
    return prog in _INLINE or bool(re.match(r"^python\d+(?:\.\d+)*$", prog))


def _is_inline_code_flag(prog: str, w: str) -> bool:
    if not _is_inline(prog):
        return False
    if prog in ("deno", "bun") and w == "eval":
        return True
    if prog in _SHELL_PROGS and len(w) > 1 and w[0] in "-+" and w[1] != w[0] and ("c" in w[1:] or "s" in w[1:]):
        return True
    if not w.startswith("-") or w == "-":
        return False
    opt = w.split("=", 1)[0]
    if prog in ("pwsh", "powershell"):
        return opt.lower() in ("-c", "-command", "-e", "-ec", "-enc", "-encodedcommand")
    if prog in _SHELL_PROGS and opt == "--stdin":
        return True
    if opt in ("-c", "-e", "--eval", "--command"):
        return True
    if prog == "node" and opt in ("-p", "--print"):
        return True
    if prog == "perl" and opt == "-E":
        return True
    if prog == "php" and opt in ("-r", "--run"):
        return True
    if not w.startswith("--"):
        if prog.startswith("python"):
            if w.startswith("-c") or (w[1] not in "WX" and "c" in w[1:]):
                return True
        elif w.startswith("-c") or "c" in w[1:]:
            return True
        if prog == "node" and (w.startswith(("-e", "-p")) or "e" in w[1:] or "p" in w[1:]):
            return True
        if prog == "perl" and (w.startswith(("-e", "-E")) or "e" in w[1:] or "E" in w[1:]):
            return True
        if prog in ("ruby", "deno", "bun") and (w.startswith("-e") or "e" in w[1:]):
            return True
        if prog == "php" and (w.startswith(("-r", "-R", "-B", "-E", "-F")) or "r" in w[1:]):
            return True
    return False


class _Unread(ValueError):
    """A quote without its end, or a last backslash. Up to `at` the text can be read: a shell runs those lines first."""
    def __init__(self, why: str, at: int):
        super().__init__(why)
        self.at = at

def _tokenize(command: str) -> list[tuple[str, bool]]:
    """POSIX-style shell tokenizer returning (token, is_op) pairs, where is_op=True ONLY for unquoted
    shell operators/separators (;&|<>()\\n). Raises ValueError (_Unread) on unclosed quotes or dangling backslash."""
    tokens: list[tuple[str, bool]] = []
    buf: list[str] = []
    in_word = False
    in_sq = in_dq = False
    i, n, line = 0, len(command), 0  # line: where the last line outside quotes starts
    op_chars = ";&|<>()\n"
    while i < n:
        ch = command[i]
        if in_sq:
            if ch == "'":
                in_sq = False
            else:
                buf.append(ch)
            i += 1
            continue
        if in_dq:
            if ch == "\\":
                if i + 1 >= n:
                    raise _Unread("trailing backslash in double quotes", line)
                nxt = command[i + 1]
                if nxt == "\n":
                    i += 2  # POSIX line continuation inside double quotes
                    continue
                if nxt in ('"', "\\", "$", "`"):
                    buf.append(nxt)
                else:
                    buf.append("\\")
                    buf.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_dq = False
            else:
                buf.append(ch)
            i += 1
            continue
        if ch == "\\":
            if i + 1 >= n:
                raise _Unread("trailing backslash", i)
            if command[i + 1] == "\n":
                # POSIX line continuation: deleted before token recognition (preserves in_word state).
                i += 2
                continue
            in_word = True
            buf.append(command[i + 1])
            i += 2
            continue
        if ch == "'":
            in_sq = True
            in_word = True
            i += 1
            continue
        if ch == '"':
            in_dq = True
            in_word = True
            i += 1
            continue
        if ch in " \t":
            if in_word:
                tokens.append(("".join(buf), False))
                buf, in_word = [], False
            i += 1
            continue
        if ch == "#" and not in_word:
            # Comment runs up to (not including) '\n', leaving '\n' as an unquoted command separator.
            while i < n and command[i] != "\n":
                i += 1
            continue
        if ch in op_chars:
            if in_word and ch in "<>" and re.fullmatch(r"\d+|\{\w+\}", "".join(buf)):
                buf, in_word = [], False  # 2>file, {fd}>file: part of the redirect, not a word
            if in_word:
                tokens.append(("".join(buf), False))
                buf, in_word = [], False
            if ch == "\n":
                tokens.append(("\n", True))
                i += 1
                line = i
                continue
            j = i
            while j < n and command[j] in ";&|<>()":
                j += 1
            tokens.append((command[i:j], True))
            i = j
            continue
        in_word = True
        buf.append(ch)
        i += 1
    if in_sq or in_dq:
        raise _Unread("unclosed quote", line)
    if in_word:
        tokens.append(("".join(buf), False))
    return tokens


def _hidden_path_outside(ui, word: str, zones: list[Path], at: bool = True) -> str:
    """A path outside the folders that doesn't start its word (-d @x, f=@x, if=x, -sTx, file://x), or ""."""
    acc = getattr(ui, "access", None)
    # The = in a web address starts no path.
    found = access_mod.file_args(word, at) if "://" in word or acc is None else acc.path_readings(word, at)
    from .prtext import OWN_BODY_FILES
    fine = {"", word, "/dev/null", "/dev/zero", "/dev/urandom", *OWN_BODY_FILES}
    return next((x for x in found if x not in fine and not in_hands_off(ui, re.split(r"[*?\[]", x, maxsplit=1)[0] or ".", zones)), "")

_BY_WILDCARD = "it has a wildcard that can leave your folders"

def hands_off_why(ui, command: str, zones: list[Path] | None = None, _depth: int = 0) -> str:
    """Why Hands-off can't run this command without a card, in a few plain words ('' when it can)."""
    zones = (getattr(ui, "hands_off", None) or []) if zones is None else zones
    if not zones:
        return "Hands-off is off"
    command = hands_off_expand(ui, command)
    if "$" in command or "`" in command:
        return "it uses $VARS or $(...), which can't be checked"
    try:
        tokens = _tokenize(command)
    except ValueError:
        return "its quoting can't be read"
    if why := push_overwrites(command) or _tag_push(command, getattr(ui, "access", None)):
        return f"it {why}"
    if access_mod.leaves_by_wildcard(command):
        return _BY_WILDCARD
    simple: list[list[str]] = [[]]
    for w, is_op in tokens:
        simple.append([]) if is_op else simple[-1].append(w)
    if any(starts_program(x) for x in simple) or any(access_mod.option_by_wildcard(text, _plain_words(text).split()) for text, _ in each_command(command)):
        return "one of its options starts another program"
    first = True
    prog = sub = ""  # sub: the word after the program
    inline_file = True  # an interpreter that was given no script reads code from stdin: can't check it
    inline_opt_val = False  # next token is the value of an interpreter option (e.g. python3 -W ignore)
    saw_herestring = False  # <<< seen anywhere in the current simple command (even before prog)
    uv_run = ""  # "run" right after `uv run`, "opt" when the next word is a uv option's value
    stdin_code = "it runs code from stdin or inline, which can't be checked"

    def end_of_command() -> bool:
        return not (_is_inline(prog) and (not inline_file or saw_herestring))

    redir = ""
    both_ways = False  # after `&>file`: one sh reads the next word as an argument, another as a new command
    for w, is_op in tokens:
        if is_op:
            if "<<" in w and "<<<" not in w:
                return "it uses a heredoc, which can't be checked"
            if redir:
                return "its redirect syntax can't be checked"
            if set(re.sub(r">\||[<>]&", "", w)) & set(";&|()\n"):  # also `;>x cmd`
                both_ways = "&>" in w
                if not end_of_command():
                    return stdin_code
                first, uv_run, prog, inline_file, inline_opt_val, saw_herestring = True, "", "", True, False, False
            if "(" not in w and set(w) & set("<>"):
                redir = w  # after a redirect it's a path
            continue
        if redir:  # the word after a redirect: a file, or here-string text (which an interpreter would run)
            here, redir = "<<<" in redir, ""
            if here:
                saw_herestring = True
                if not first and _is_inline(prog):
                    return stdin_code
                if not _text_ok(ui, w, zones, _depth):
                    return "it has quoted text that may run as code"
                continue
            if w != "/dev/null" and not in_hands_off(ui, re.split(r"[*?\[]", w, maxsplit=1)[0] or ".", zones):
                return f"it writes or reads {w}, outside your folders"
            continue
        if both_ways:
            return "its redirect syntax can't be checked"
        if "{" in w and ("," in w or ".." in w):
            return "it uses {a,b} braces, which can't be checked"  # {..,x} or {/tmp,.} expand to unseen paths
        sub = sub or ("" if first else w)
        opens = access_mod.at_opens_file(prog, sub, w)
        if (any(c.isspace() for c in w) or any(c in w for c in "!;()\"'`")) and not _text_ok(ui, w, zones, _depth, opens):
            return "it has quoted text that may run as code"
        if uv_run:  # `uv run [options] prog ...`: the program after the options is what runs
            if uv_run == "opt":
                uv_run = "run"
                if ("/" in w or w.startswith(("~", "."))) and not in_hands_off(ui, w, zones):
                    return f"{w} is outside your folders"
                continue
            if w.startswith("-"):
                if w.split("=", 1)[0] in ("--directory", "--project") and "=" in w:
                    v = w.split("=", 1)[1]
                    if not in_hands_off(ui, v, zones):
                        return f"{v} is outside your folders"
                elif w in _UV_RUN_VALUE_OPTS:
                    uv_run = "opt"
                continue
            uv_run, first = "", True  # fall through: this word is the program
        if first:
            if w in _SHELL_KEYWORDS or w == "-p":  # time -p
                continue
            if w.startswith("-"):
                return "it can't be told which program runs"  # time -v, time -o file
            if _ASSIGN.match(w):  # X=val cmd: the value may be a path, and the command comes next
                why = _assign_why(ui, w.split("=", 1)[1], zones)
                if why:
                    return why
                continue
            first = False
            prog, sub = Path(w).name, ""
            inline_file = not _is_inline(prog)
            if _is_inline(prog) and saw_herestring:
                return stdin_code
            if prog.lower() in _BLIND or prog.lower().endswith(".exe"):
                return f"it uses {prog}, which changes where or how it runs"
            if ("/" in w or w.startswith(("~", ".."))) and not w.startswith(_SYSTEM_BIN) and not in_hands_off(ui, w, zones):
                return f"it runs {w}, a program outside your folders"
            continue
        if prog == "uv" and w == "run" and not uv_run:
            uv_run = "run"
            continue
        if prog == "export" and _ASSIGN.match(w):  # export X=a:b: a search path, each part checked
            why = _assign_why(ui, w.split("=", 1)[1], zones)
            if why:
                return why
            continue
        if hidden := _hidden_path_outside(ui, w, zones, opens):
            return f"{hidden} is outside your folders"
        if "://" in w and "/../" not in w:
            continue
        if "::" not in w and ":" in w and not any(c.isspace() for c in w) and prog in ("git", "tar"):
            left, _, right = w.partition(":")
            if left and right:
                return "it names host:path, another machine"  # git/tar SSH host:path
        if prog in ("code", "code-insiders") and w.split("=", 1)[0] in ("--install-extension", "--uninstall-extension"):
            return "it installs or removes a VS Code extension"
        if prog == "find" and w in ("-exec", "-execdir", "-ok", "-okdir"):
            return "find runs a command, which can't be checked"
        if _is_inline_code_flag(prog, w):
            return stdin_code
        if _is_inline(prog) and not inline_file and _takes_inline_value(prog, w):
            inline_opt_val = True
            continue
        is_opt = w.startswith("-") or (prog in _SHELL_PROGS and w.startswith("+"))
        if is_opt and "=" not in w:
            if w == "-" and _is_inline(prog):
                return stdin_code  # python3 - : code from stdin
            # an option with its value attached: -C/tmp, -t/tmp, -C..
            val = w[2:] if not w.startswith(("--", "++")) else ("" if not ("/" in w or "~" in w) else w)
            if val and ("/" in val or val.startswith(("~", "."))) and not in_hands_off(ui, val, zones):
                return f"{val} is outside your folders"
            continue
        val = w.split("=", 1)[1] if is_opt and "=" in w else w
        if val.startswith("-") or not val:
            continue
        if prog == "gh":
            from . import prtext as _prtext
            if val in _prtext.OWN_BODY_FILES:
                continue
        if inline_opt_val:
            inline_opt_val = False
        elif not is_opt and _is_inline(prog):
            inline_file = True
        path_part = val.split("::", 1)[0] if "::" in val else val
        base = re.split(r"[*?\[]", path_part, maxsplit=1)[0] or "."
        if not in_hands_off(ui, base, zones):
            return f"{val} is outside your folders"
    if redir:
        return "its redirect syntax can't be checked"
    return "" if end_of_command() else stdin_code

# In the sandbox a command has its own ones (sietch._box), so what it does there isn't done to the person's.
_HOME_CACHES = (".cache", ".npm")

# `git` and `gh` for commands in the sandbox: they stop a push or delete that must ask, however it was written.
_GUARD = Path(__file__).parent / "guard"

def _guard_ready() -> bool:
    """False when the install lost the files' execute bit, or when mentat runs as root from another person's closed folder, which
    a command can't enter (sietch.powerless): then Hands-off asks for what it can't read."""
    closed = getattr(os, "getuid", lambda: 1)() == 0 and any(p.stat().st_uid and not p.stat().st_mode & 1 for p in _GUARD.parents)
    return not closed and all(os.access(_GUARD / x, os.X_OK) for x in ("git", "gh"))

def guard_log() -> str:
    """A new file name in the sandbox's own folder, for $MENTAT_GUARD_LOG: the guard writes there what it stopped."""
    tmp = _sandbox_tmp()
    return os.path.join(tmp, f"guard-{uuid.uuid4().hex}") if tmp else ""

def read_guard_log(path: str) -> str:
    try:
        text = Path(path).read_text(errors="replace").strip() if path else ""
        os.unlink(path)
        return text.splitlines()[0] if text else ""
    except OSError:
        return ""

def sandbox_argv(command: str, zones: list[Path], cwd: Path, home: Path | None = None, scratch: bool = False,
                 keep: list[Path] = (), env: dict[str, str] | None = None, own: frozenset[str] = frozenset(), apart: bool = False) -> list[str] | None:
    """Run a command that nobody approved inside bubblewrap: the whole disk read-only except the picked
    folders, a private TMPDIR and caches (npm, uv, pip) of the project's own. Catches what a word check can't see, like a
    script the model just wrote. It doesn't see the person's other folders or programs (sietch.py), except the
    folders in `keep`. `env`: what it starts with, and `own`
    the names that the project sets in it. `apart`: without mentat's terminal, for a caller that starts it on there. None when bwrap isn't installed or can't make namespaces here."""
    if isinstance(zones, ReadOnly):
        return _read_only_argv(command, zones, cwd)
    if not sandbox_ready():
        return None
    exe = shutil.which("bwrap") or "bwrap"
    home = (home or Path.home()).resolve()
    tmp = _sandbox_tmp()  # TMPDIR is writable. Without `scratch`, /tmp is read-only like the rest: a write there asks
    from . import envrc, holds, scope, sietch
    later: set[str] = set()
    front, back = sietch.view(home, cwd, zones, [*keep, _GUARD], tmp, command, scratch, later)
    repos = [g for z in zones for g in sietch.git_folders(Path(z), home)]
    settings, nested = sietch._surely(lambda: (sietch.git_settings(zones, repos, home), sietch.nested(zones, home)))  # before the room: this can end the one there is
    room = sietch.ROOM.enter()  # without one, a command has its own list of programs, so its servers end with it
    if not room and (sietch.ROOM.closed or sietch.ROOM.alone or not sandbox_ready()):
        return None  # its network was closed before, or should be: not open all at once
    # `env` first, so that no program in there starts with a sign-in that others could read from its environment
    argv = [*sietch.without_signins(env, own), *room, *scope.words(apart="-n" in room), exe, *([] if room else ["--unshare-pid"]), "--unshare-ipc", *sietch.powerless(), "--ro-bind", "/", "/", *front, "--dev", "/dev", *sietch.procs()]
    for dev in sorted(d for pat in _GPU_DEVICES for d in glob.glob(pat)):
        argv += ["--dev-bind-try", dev, dev]
    # English errors, so run_command recognises a blocked write; the text encoding stays UTF-8.
    argv += ["--unsetenv", "LANGUAGE", "--setenv", "LC_ALL" if os.environ.get("LC_ALL") else "LC_MESSAGES", "C.UTF-8"]
    net = sietch.ROOM.net if room else None  # once: another chat can end the room meanwhile
    if net:
        from . import roomnet
        argv += [*roomnet.hosts(), *sietch.without_lookups()]
        argv += ["--unsetenv", "all_proxy", "--unsetenv", "ALL_PROXY", *(w for k, v in net.variables.items() for w in ("--setenv", k, v))]
    if tmp:
        argv += _scratch_binds(boxed=True) if scratch else []
        argv += ["--bind", tmp, tmp, "--setenv", "TMPDIR", tmp, "--setenv", "npm_config_logs_dir", f"{tmp}/npm-logs"]  # the usual place opens empty
    extra = repos  # a git worktree keeps its index and refs in the main checkout's .git: commits need it
    for z in [*zones, *nested, *extra]:
        if Path(z).is_dir():
            argv += ["--bind", str(z), str(z)]
    argv += [*back, *settings]
    holds.HOLDS.hold(argv[argv.index(exe):], settings, later)
    envrc.WATCH.hold(zones)
    argv += [*(["--new-session"] if apart else []), "--die-with-parent", "--chdir", str(cwd), "--", "/bin/sh", "-c"]
    command = f"exec </dev/null\n{command}" if apart else command
    first = 'PATH="$0:$PATH"; export PATH; ' if _guard_ready() else ""
    first += sietch.links_to_data(front, home)
    if net:
        first += roomnet.java(net.port)
    return argv + ([first + 'exec /bin/sh -c "$1"', str(_GUARD), command] if first else [command])

# A private /dev hides the graphics card, which training and model scripts need.
_GPU_DEVICES = ("/dev/nvidia*", "/dev/dri", "/dev/kfd", "/dev/dxg")

def sandbox_ready() -> bool:
    """Whether commands can run in the write sandbox here."""
    from . import scope
    exe = shutil.which("bwrap")
    return bool(exe) and os.name != "nt" and _bwrap_works(exe) and not scope.open_bus()

_BWRAP_OK: dict[str, bool] = {}

_SANDBOX_TMP: list[str] = []
_SANDBOX_CACHE: list[str] = []

def _sandbox_tmp() -> str:
    """mentat's scratch folder: $TMPDIR in the sandbox, and /tmp too in Hands-off (scratch_on). On disk, one per mentat,
    because /tmp is memory on many machines and filled up. It goes when mentat ends."""
    return _own_folder(_SANDBOX_TMP)

def _sandbox_cache(project: str) -> str:
    """The same for what no list knows in ~/.cache, one per project. Never inside a folder that a command can write: it could put a link in its place."""
    if not (top := _own_folder(_SANDBOX_CACHE)):
        return ""
    os.makedirs(at := os.path.join(top, project or "none"), exist_ok=True)
    return at

def _own_folder(kept: list[str]) -> str:
    if kept and not os.path.isdir(kept[0]):
        kept.clear()
    if not kept:
        try:
            home = Path.home() / ".cache" / "mentat" / "scratch"
            home.mkdir(parents=True, exist_ok=True)
            path = tempfile.mkdtemp(prefix="run-", dir=home.resolve())
            _hold(path)
            for old in home.glob("run-*"):  # a killed mentat couldn't clean up; one that runs holds its folder
                if time.time() - old.stat().st_mtime > 60 and _hold(old, keep=False):
                    shutil.rmtree(old, True)
        except (OSError, RuntimeError):
            try:
                path = tempfile.mkdtemp(prefix="mentat-sandbox-")
            except OSError:
                return ""
        kept.append(path)
        atexit.register(shutil.rmtree, path, True)
    return kept[0]

def _hold(folder: str | Path, keep: bool = True) -> bool:
    """Lock the folder for as long as this process lives, or (not `keep`) only see whether nobody else holds it."""
    if os.name == "nt":
        return keep
    import fcntl
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    if not keep:
        os.close(fd)
    return True

_TMP = Path("/tmp")

def scratch_on(ui) -> bool:
    """Whether /tmp is mentat's scratch folder: in Hands-off, where commands run in the sandbox. Not when the person
    ticked /tmp or works on a project in it: then they want the real one."""
    zones = getattr(ui, "hands_off", None) or []
    acc = getattr(ui, "access", None)
    real = any(z == _TMP or _TMP in z.parents for z in [*zones, *(acc.folders if acc is not None else [])])
    return bool(zones) and not real and sandbox_ready() and bool(_sandbox_tmp())

def scratch_path(ui, p: Path, new: bool = False) -> Path:
    """/tmp/x as mentat's file tools and checks see it: in the scratch folder, unless only the real /tmp has it
    (or the folder in /tmp that holds it). A `new` whole file always goes to the scratch folder, and then that one counts."""
    if not (p == _TMP or _TMP in p.parents) or not scratch_on(ui):
        return p
    inner = p.relative_to(_TMP)
    mine = Path(_sandbox_tmp()) / inner
    return p if not new and inner.parts and (_TMP / inner.parts[0]).exists() and not mine.exists() else mine

def _in_scratch(ui, p: Path) -> bool:
    tmp = Path(_sandbox_tmp()) if scratch_on(ui) else None
    return tmp is not None and (p == tmp or tmp in p.parents)

def scratch_for(ui, command: str) -> bool:
    """Whether /tmp is the scratch folder for this command: not when it names a file that only the real /tmp has."""
    return scratch_on(ui) and all(scratch_path(ui, Path(m).resolve()) != Path(m).resolve()
                                  for m in re.findall(r"(?<![\w.~-])/tmp/[^\s'\"(){};|&<>,=`$*?\[\]]+", command))

def scratch_note(ui, command: str) -> str:
    """For a failed command that names /tmp: which folder it saw, since a file can be in the other one."""
    if "/tmp" not in command or not scratch_on(ui):
        return ""
    return (f"\nnote: /tmp was the computer's own here. Files you made in /tmp are in {_sandbox_tmp()}." if not scratch_for(ui, command)
            else f"\nnote: /tmp was your scratch folder {_sandbox_tmp()} here. For a file in the computer's own /tmp, give its full path.")

def _scratch_binds(boxed: bool = False) -> list[str]:
    """The scratch folder as /tmp, with what commands need from the real one: services' sockets (the display's, a
    database's) and what the environment names there (an ssh agent's). In the sandbox (`boxed`) not the display's or an editor's."""
    named = sorted({v for k, v in os.environ.items() if v.startswith("/tmp/") and k != "TMPDIR" and os.path.exists(v)}
                   | {str(f) for f in _TMP.glob("*") if f.is_socket()})
    if boxed:
        from . import sietch
        named = [v for v in named if not Path(v).is_socket() or sietch.tmp_socket(Path(v))]
        hide = {v: sietch.masks_in(Path(v)) if os.path.isdir(v) else [] for v in named}
        return ["--bind", _sandbox_tmp(), "/tmp", *(x for v, h in hide.items() if h is not None for x in ("--ro-bind-try", v, v, *h))]
    return ["--bind", _sandbox_tmp(), "/tmp", *(x for v in [*named, "/tmp/.X11-unix"] for x in ("--ro-bind-try", v, v))]

def approved_argv(command: str, cwd: Path) -> list[str] | None:
    """An approved command may write anywhere, but it still has to find the scripts that mentat put in "/tmp". None: run
    it as is (no /tmp in it, or sudo, which bwrap doesn't allow)."""
    if "/tmp" not in command or re.search(r"\bsudo\b", command):
        return None
    return [shutil.which("bwrap") or "bwrap", "--bind", "/", "/", "--dev-bind", "/dev", "/dev", *_scratch_binds(),
            "--chdir", str(cwd), "--", "/bin/sh", "-c", command]

def _bwrap_works(exe: str) -> bool:
    from . import scope, sietch
    if exe not in _BWRAP_OK:
        try:
            _BWRAP_OK[exe] = subprocess.run([*scope.words(), exe, *sietch.powerless(), "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--",
                                            "/bin/true"],
                                            capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _BWRAP_OK[exe] = False
    return _BWRAP_OK[exe]

class ReadOnly(list):
    """ui.sandbox for a calculation: the project, which it may read. It can write nowhere."""
    def __bool__(self) -> bool:
        return True  # never taken for "no sandbox"

_CALC_PATH = "/usr/bin:/bin"
_CALC_SYSTEM = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc/alternatives", "/etc/ld.so.cache", "/etc/localtime")

def _read_only_argv(command: str, folders: list[Path], cwd: Path, more: list[str] = ()) -> list[str]:
    """A calculation sees the system's programs and `folders`, nothing else: no network, no other files (home,
    /run and its sockets), no .env and no key file, no environment, and every write fails. Never None, so it can't run outside.
    `more`: bwrap's options that open something else, over what lies there (erg/script.py)."""
    from . import scope, sietch
    argv = ["/usr/bin/env", "-i", f"PATH={_CALC_PATH}", "LC_ALL=C.UTF-8", *scope.words(apart=True), shutil.which("bwrap") or "bwrap",
            "--unshare-all", "--cap-drop", "ALL", "--die-with-parent", "--dev", "/dev", *sietch.procs(),
            "--tmpfs", "/tmp"]
    folders = list(dict.fromkeys(map(str, [*folders, cwd])))
    for d in [*_CALC_SYSTEM, *folders]:
        argv += ["--ro-bind-try", d, d]
    for d in folders:  # code could respell the values, which masking can't catch
        secrets = sietch.secrets_in(Path(d))
        argv += ["--tmpfs", d, "--dir", str(cwd)] if secrets is None else [w for f in sorted(secrets) for w in ("--ro-bind", "/dev/null", str(f))]
    # As root /proc/sys would be writable; /dev and /tmp are memory, where a write would seem to work.
    argv += more
    for d in ("/proc", "/dev", "/tmp", "/"):
        argv += ["--remount-ro", d]
    return argv + ["--chdir", str(cwd), "--", "/bin/sh", "-c", command]

# Programs that only compute here, and the ones that may feed them or trim what they print.
_CALC = ("awk", "gawk", "mawk", "bc", "python -c", "python3 -c")
_CALC_HELPERS = (*sorted(_FILTERS), "echo", "printf", "sed", "tr", "paste", "seq")
_QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)

def is_calculation(ui, command: str) -> bool:
    """awk, bc or inline python on files in the project, that can run in the read-only sandbox. These words only
    decide what skips the card; what the code can reach is up to the sandbox."""
    from . import sietch
    acc = getattr(ui, "access", None)
    # A newline inside quotes is part of the code; anywhere else it starts another command.
    parts = split_chain(_QUOTED.sub(lambda m: m.group(0).replace("\n", "\v"), command.strip()))
    if acc is None or acc.home.is_relative_to(acc.root):
        return False  # a project that holds the home folder would show its credentials
    if any(p.is_relative_to(acc.home) and p.relative_to(acc.home).parts[0].startswith(".") for p in links.projects(acc.root) if p != acc.home):
        return False  # so would one in a hidden folder there, such as ~/.config
    if not parts or any(_names_other_folder(acc, p) for p in parts) or not any(_auto_allowed(ui, p, list(_CALC)) for p in parts):
        return False
    return (all(_auto_allowed(ui, p, [*_CALC, *_CALC_HELPERS]) and shutil.which(p.split(None, 1)[0], path=_CALC_PATH)
                and _stdlib_only(p) for p in parts) and _read_only_works()
            and all(sietch.secrets_in(f) is not None for f in dict.fromkeys((acc.root, *acc.folders))))  # else too big to look through

def _names_other_folder(acc, part: str) -> bool:
    """Names an existing path outside the project, like a folder the person allowed: this sandbox can't see it."""
    for w in re.findall(r"[^\s'\"(),=]+", part):
        if w.startswith(("/", "~", "..")) and w.strip("/") and w != "/dev/null":
            try:
                p = links.real(acc.root / Path(w).expanduser())
            except (OSError, RuntimeError, ValueError):  # links in a circle
                return True
            if p.exists() and not any(p.is_relative_to(f) for f in (acc.root, *acc.folders)):
                return True
    return False

def _stdlib_only(part: str) -> bool:
    """Inline python that imports a package or the project's own code needs the project's python: it asks."""
    words = shlex.split(part)
    if not words[0].startswith("python"):
        return True
    try:
        tree = ast.parse(words[2].replace("\v", "\n"))
    except (SyntaxError, ValueError, IndexError):
        return False
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "." for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    return all(n.split(".")[0] in sys.stdlib_module_names for n in names)

def _read_only_works() -> bool:
    """Some machines can make the write sandbox but not one without a network."""
    exe = shutil.which("bwrap")  # not sandbox_ready: this one has a network of its own on any Linux
    if not exe or os.name == "nt" or not _bwrap_works(exe):
        return False
    if "read-only" not in _BWRAP_OK:
        try:
            _BWRAP_OK["read-only"] = subprocess.run(_read_only_argv("true", [], Path("/usr")), capture_output=True,
                                                    timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _BWRAP_OK["read-only"] = False
    return _BWRAP_OK["read-only"]

AUTO_PRESETS = {
    "default": {"name": "default", "label": "Default",
                "about": "Applies edits in the project and runs the safe allowlist; asks before other commands.",
                "short": "edits and safe commands run; asks for the rest", "tip": "Asks before risky commands"},
    "aggressive": {"name": "aggressive", "label": "Aggressive", "aggressive": True,
                   "about": "Also runs any command that stays inside the project, without asking. Still asks for: "
                            "deleting files (rm -r/-f), force-push, history rewrites, discarding changes, sudo, "
                            "secrets, paths outside the project, $VARS, cd, xargs, ssh, inline code (bash -c), "
                            "and starting another AI agent (claude, codex).",
                   "short": "any command inside the project runs; asks for risky ones",
                   "tip": "Runs project commands without asking"},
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
        out.pop("tip")
    out["allow"] = clean(spec.get("allow"))
    out["ask"] = clean(spec.get("ask"))
    return out

# What may stand in front of the command itself: X=1, a redirect, a shell word, or a program that runs the rest.
_BEFORE_COMMAND = re.compile(r"""(?:[A-Za-z_]\w*\+?=(?:'[^']*'|"(?:\\.|[^"\\])*"|[^\s'"])*|\d*(?:&>|[<>])[<>&|]*\s*\S+"""
                             r"""|if|then|elif|else|do|while|until|!|\{|command|exec|nohup|time(?:\s+-p)?"""
                             r"""|nice(?:\s+-n\s*\S+)?|env(?:\s+-u\s+\S+|\s+-\S+)*"""
                             r"""|timeout(?:\s+-[ks]\s*\S+|\s+-\S+)*\s+\S+)(?:\s+|$)""")
# The text of a heredoc is input, not commands; its first line stays. For other modules: checks here use stdin_code.
_HEREDOC = re.compile(r"((?<!<)<<-?(?!<)[ \t]*(['\"]?)(\w+)(?!\w)\2[^\n]*\n).*?(?:^[ \t]*\3[ \t]*$|\Z)", re.S | re.M)

# What decides where a heredoc starts: an escape, quotes, a bracket, ${...}, a comment, <<<, <<TAG and a new line.
_STEP = re.compile(r"""\\.|"|\$?\(|\)|<<<|<<(?P<dash>-?)[ \t]*(?P<tag>(?:'[^'\n]+'|"[^"\n]+"|\\[^\n]|[^\s;&|()<>'"\\`])+)(?=[\s;&|()<>]|$)|\n"""
                   r"""|\$'(?:[^'\\]|\\.)*'|'[^']*'|\$\{[^{}\n]*\}|(?:(?<=[\s;&|()<>])|\A)\#[^\n]*""", re.S)

def _heredocs(command: str, ansi: bool = False) -> tuple[str, list[tuple[str, bool]]]:
    """The command with a mark (NUL n NUL) where each heredoc starts and one (NUL n. NUL) where its text stood, unless that is
    inside "...", and the texts, each with whether its $(...) run (a tag without quotes). When it can't be told where one ends, its text stays in the command.
    With `ansi`, $'...' outside those texts is written as the plain quotes that bash makes of it."""
    out, texts, waiting, opened, at, done = [], [], [], [], 0, 0  # opened: each " and where each ( is
    while m := _STEP.search(command, at):
        what, at = m[0], m.end()
        if opened[-1:] == ['"'] and what[0] != "\\" and what not in ('"', "$("):
            at = m.start() + 1  # only text here
        elif what == '"':
            opened = opened[:-1] if opened[-1:] == ['"'] else [*opened, '"']
        elif what in ("(", "$("):
            opened.append(at)
        elif what == ")":
            opened = opened[:-1]
        elif ansi and what[:2] == "$'":
            out.append(command[done:m.start()] + _ansi(_ANSI_QUOTED.match(what)))
            done = at
        elif m["tag"] and not any('"' not in (a, b) and b == a + 1 for a, b in zip(opened, opened[1:])):  # not 1 << 2
            tag = re.escape(re.sub(r"""['"\\]""", "", m["tag"]))
            out.append(f"{command[done:m.start()]} \0{len(texts) + len(waiting)}\0 ")
            waiting.append((re.compile(rf"^{chr(9) + '*' if m['dash'] else ''}{tag}$", re.M), not set(m["tag"]) & set("'\"\\")))
            done = at
        elif what == "\n":
            while waiting and (end := waiting[0][0].search(command, at)):
                out += [command[done:at], "" if '"' in opened else f"\0{len(texts)}.\0\n"]
                texts.append((command[at:end.start()], waiting.pop(0)[1]))
                done, at = end.end(), end.end() + 1
            if waiting:  # no end: the rest is read as commands, so no later text gets a mark of its own
                break
    return "".join(out) + command[done:], texts

def _runs_stdin(words: list[str]) -> str:
    """The shell ("bash") or other interpreter in a command that takes its code from stdin or from a heredoc, or ""."""
    if not words or Path(words[0]).name in _PLAIN_PROGRAMS | _ELSEWHERE:
        return ""
    for i, w in enumerate(words):
        prog, args = Path(w).name or w, words[i + 1:]
        if prog == "eval":
            return "bash"
        if prog in ("source", ".") or _is_inline(prog):
            script, value = "", False
            for a in args:
                if a == "-":  # stdin, and the rest are its arguments
                    break
                if not value and (a == "-m" or not a.startswith(("-", "+"))):
                    script = a
                    break
                value = not value and _takes_inline_value(prog, a)
            if script and not (_code_flag_follows(prog, args) or "\0" in script
                               or re.fullmatch(r"/dev/(?:stdin|fd/0)|/proc/self/fd/0", script)):
                return ""
            return prog if _is_inline(prog) and prog not in _SHELL_PROGS else "bash"
    return ""

def stdin_code(command: str, _depth: int = 0, ansi: bool = False) -> str:
    """The command without the texts of its heredocs. A text that a shell or another interpreter takes as its code is added
    as `bash -c TEXT`, so that it is checked like any command, and so are `bash <<< TEXT` and `echo TEXT | bash`. The
    rest (a file, a commit message) is only data. `ansi`: see _heredocs."""
    ansi = ansi and "$'" in command
    if "<<" not in command and "|" not in command and not ansi:
        return command
    whole, texts = _heredocs(command, ansi)
    rest = re.sub(r"\0\d+\.\0\n", "", whole)
    parts, given = [], []  # given: (a text, the part it stands in, the parts that may take it besides those a pipe feeds)
    for text, fed in _commands(rest):
        try:
            tokens = _tokenize(text)
        except ValueError:
            tokens = [(w, False) for w in text.split()]
        words, at = [w for i, (w, op) in enumerate(tokens) if not op and not (i and set(tokens[i - 1][0]) & set("<>") and tokens[i - 1][1])], len(parts)
        parts.append((fed, _runs_stdin(words), text))
        given += [(w, at, [text]) for (o, op), (w, _) in zip(tokens, tokens[1:]) if op and "<<<" in o]
        given += [(" ".join(words[1:]), at, [])] if words[:1] in (["echo"], ["printf"]) else []
    for mark, body in ((f"\0{n}\0", body) for n, (body, _) in enumerate(texts)):
        own = [text for *_, text in parts if mark in text]
        if "<(" in rest or any(re.match(r"\0|\}|(?:done|fi|esac)\b", x) or _ASSIGN.match(x) for x in own):  # (bash) <<EOF, X=$(cat <<EOF
            own = [text for *_, text in parts]
        given.append((body, next((i for i, (*_, text) in enumerate(parts) if mark in text), 0), own))
    code = [(n, f"{prog} -c {shlex.quote(chr(10) + body)}\n") for n, (body, at, own) in enumerate(given, len(texts) - len(given))
            for prog in sorted({prog for i, (fed, prog, text) in enumerate(parts) if prog and (text in own or (fed and i > at))})]
    code += [(n, (stdin_code(f'echo "{x}"', _depth + 1) if _depth < 20 else x) + "\n") for n, (body, runs) in enumerate(texts) if runs for x, _ in _commands(body, data=True)]
    for n, more in dict.fromkeys(code):  # where the text stood, so that a `cd` before it counts
        slot = f"\0{n}.\0\n"
        whole = whole.replace(slot, more + slot) if slot in whole else f"{whole}\n{more}"
    return re.sub(r"\0\d+\0", '<<""', re.sub(r"\0\d+\.\0\n", "", whole))

def each_command(command: str) -> list[tuple[str, bool]]:
    """Every place in the text where a command starts (see _commands), with the code that an interpreter gets on stdin."""
    return _commands(stdin_code(command))

_ANSI_QUOTED = re.compile(r"\$'((?:\\.|[^'\\])*)'", re.S)
_ANSI_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|c(.)|(.))", re.S)

def _ansi(m: re.Match) -> str:
    """What bash makes of $'...', in plain quotes."""
    def one(e: re.Match) -> str:
        code = int(e[1] or e[2] or e[3], 16) if e[1] or e[2] or e[3] else int(e[4], 8) if e[4] else 0
        if e[5]:  # \cJ is a new line
            return chr(ord(e[5]) & 31 or 32)
        return {"n": "\n", "t": "\t", "r": "\r"}.get(e[6], e[6]) if e[6] else chr(code) if 0 < code < 0x110000 else " "
    return shlex.quote(_ANSI_ESCAPE.sub(one, m[1]))

def _commands(command: str, data: bool = False) -> list[tuple[str, bool]]:
    """Every place in the text where a command starts, and whether a pipe feeds it: chains, pipes, new lines,
    (...), $(...), `...`, and what follows words like `time`. Unlike split_chain it never gives up. Only for
    asking or refusing more: it is not an exact shell parser. For `data` (a heredoc's text) only its $(...) and `...`."""
    parts = _read_commands(command, data)
    if "$'" in command and not data:  # bash reads \\' in $'...' as a quote in the text, dash as its end: both ways count
        parts = list(dict.fromkeys(parts + _read_commands(_ANSI_QUOTED.sub(_ansi, command), False)))
    return parts

def _read_commands(command: str, data: bool) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    cur: list[str] = []
    stack: list[tuple] = []  # for each open ( $( or `: which, where, and the text and state to go back to
    in_sq, in_dq, piped = False, data, False
    i, n = 0, len(command)
    while i < n:
        ch, two = command[i], command[i:i + 2]
        if in_sq:
            in_sq = ch != "'"
        elif ch == "\\":
            if two != "\\\n":
                cur.append(two)
            i += 2
            continue
        elif (ch == ")" and not in_dq) or (ch == "`" and stack and stack[-1][0] == "`"):
            out.append(("".join(cur), piped))
            cur, piped = [], False
            if stack:
                kind, start, before, in_dq, was_piped = stack.pop()
                if kind != "(" and len(stack) < 20:  # "a $(b) c" is one command, with b inside it
                    cur, piped = [*before, command[start:i + 1]], was_piped
            i += 1
            continue
        elif ch == "`" or two == "$(" or (ch == "(" and not in_dq):
            if ch == "(":
                out.append(("".join(cur), piped))
            stack.append((ch, i, cur, in_dq, piped))
            cur, piped, in_dq = [], piped and ch == "(", False
            i += len(two) if two == "$(" else 1
            continue
        elif ch == '"':
            in_dq = not in_dq or (data and not stack)
        elif in_dq:
            pass
        elif ch == "'":
            in_sq = True
        elif ch == "#" and (not cur or cur[-1].isspace()):
            i = command.find("\n", i)
            if i < 0:
                break
            continue
        elif ch in ";\n" or (ch == "|" and command[i - 1:i] != ">") or (
                ch == "&" and command[i - 1:i] not in ("<", ">", "|") and two != "&>"):
            if ch != "\n" or "".join(cur).strip():  # a pipe may end its line
                out.append(("".join(cur), piped))
                piped = ch == "|" and two != "||"
            cur = []
            i += 2 if two == "||" else 1
            continue
        cur.append(ch)
        i += 1
    if data:
        return [(x, False) for x in cur if len(x) > 1 and x[0] in "$`"]
    out.append(("".join(cur), piped))
    for start, _, before, _, was_piped in stack:  # never closed
        if start != "(":
            out.append(("".join(before), was_piped))
    parts = []
    for text, fed in out:
        text = text.strip()
        for _ in range(20):
            if text:
                parts.append((text, fed))
            m = _BEFORE_COMMAND.match(text)
            if not m:
                break
            text = text[m.end():]
    return parts

def _plain_words(text: str) -> str:
    return " ".join(re.sub(r"['\"\\]", "", text).split())

_SAME_WORD = {("npm", x): y for y, xs in {"install": "i in ins inst insta instal add isntall", "uninstall": "un unlink remove rm r", "test": "t tst",
                                          "update": "up upgrade udpate", "ci": "clean-install ic", "run": "run-script rum urn", "exec": "x"}.items() for x in xs.split()}
_SAME_WORD |= {("pnpm", x): y for x, y in {"i": "install", "rm": "remove", "un": "remove", "uninstall": "remove", "up": "update", "t": "test"}.items()}

_GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source"}

def _spellings(text: str, loose: bool = True) -> list[str]:
    """The text in the ways a preset's `ask` list may name it: without the program's folder, options before the action, or
    `uv run` in front, and with npm's short words written out. `loose` also leaves out every option, with and without its value."""
    try:
        words = shlex.split(text)
    except ValueError:
        words = _plain_words(text).split()
    if not words:
        return []
    out = [words]
    if (inner := started(words)) and inner != words:
        out.append(inner)
    for w in list(out):
        prog, rest = re.sub(r"^python3(?:\.\d+)?$", "python", w[0].rpartition("/")[2]), w[1:]
        if prog == "git":
            while rest and rest[0].startswith("-"):
                if rest[0] == "-c" and (alias := re.match(r"(?i)alias\.[^=]*=!?(.*)", " ".join(rest[1:2]), re.S)):
                    out += [["git", *alias[1].split()], alias[1].split()]  # `git -c alias.c=commit c`
                rest = rest[2 if rest[0] in _GIT_VALUES else 1:]
        ways = [rest]
        if loose and prog not in ("git", "python"):
            ways += [[x for x in rest if not x.startswith("-")], [x for x, before in zip(rest, ["", *rest]) if not x.startswith("-") and not re.match(r"-[^=]*$", before)]]
        out += [[prog, _SAME_WORD.get((prog, r[0]), r[0]), *r[1:]] if r else [prog] for r in ways]
    return list(dict.fromkeys(" ".join(" ".join(w).split()) for w in out))

def preset_asks(ui, command: str) -> bool:
    """Auto mode's preset says this command always asks (its `ask` list), even if the safe allowlist would run it."""
    p = getattr(ui, "auto_preset", None)
    if not p or not getattr(ui, "auto_edit", False) or not p.get("ask"):
        return False
    parts = {y for x in [command, *(text for text, _ in each_command(command))] for y in _spellings(x)}
    asks = {y for a in p["ask"] for y in (_plain_words(a), *_spellings(a, loose=False))}
    return any(re.match(re.escape(a) + r"(?=[\s<>]|$)", x) for a in asks if a for x in parts)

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
    if always_ask_reason(cmd, acc) or _uploads(ui, cmd) or _destroys(ui, cmd):
        return False
    from . import other_agents
    ai = other_agents.every_started(cmd)  # `allow: ["npx"]` doesn't name the agent that npx starts
    if p.get("allow") and all(_auto_allowed(ui, x) or _auto_allowed(ui, x, p["allow"]) for x in parts):
        if set(ai) <= {other_agents.started(a) for a in p["allow"]}:
            return True
    if p.get("aggressive") and acc is not None and not ai:
        return hands_off_ok(ui, cmd, acc.folders)
    return False

def auto_zones(ui) -> list[Path]:
    """Where a command that ran without a card may write: the Hands-off folders, else the project."""
    zones = list(getattr(ui, "hands_off", None) or [])
    acc = getattr(ui, "access", None)
    return zones or (acc.folders if acc is not None else [])

def list_zones(ui) -> list[Path]:
    """Where an allowed or remembered command may write: the project, and any Hands-off folders."""
    acc = getattr(ui, "access", None)
    return list(dict.fromkeys((acc.folders if acc is not None else []) + list(getattr(ui, "hands_off", None) or [])))

def runs_most(ui) -> bool:
    """Hands-off or an Aggressive preset: most commands run without a card, so what sends or deletes data asks."""
    return bool(getattr(ui, "hands_off", None) or getattr(ui, "auto_edit", False) and (getattr(ui, "auto_preset", None) or {}).get("aggressive"))

def _uploads(ui, command: str) -> str:
    """The other computer such a command sends data to: a remembered `curl` doesn't cover that, only its exact text."""
    from . import uploads
    return uploads.sends_to(ui, command) if runs_most(ui) else ""

def _destroys(ui, command: str, here: Path | None = None) -> str:
    """Why a command would delete data in a database where most run without a card, or "". No remembered rule but its exact text covers that."""
    acc = getattr(ui, "access", None)
    if not runs_most(ui):
        return ""
    here = here or (acc.root if acc is not None else Path.cwd())
    try:
        return databases.destroys(command, list(dict.fromkeys([here, *(d for ds in _folders_after_cd(ui, command, here).values() for d in ds)])))
    except Exception:  # a command this can't take apart gets a card, not a crash
        return databases.UNSEEN

def runs_unasked(ui, command: str) -> str:
    """_unasked, but in a chat that has read text from outside what no sandbox holds asks each time (outside.py)."""
    from . import outside
    why = _unasked(ui, command)
    if why and outside.unheld(ui, command):
        ui.sandbox = None
        return ""
    return why

# What sort and rg take that starts a program, also shortened.
_STARTS_ONE = re.compile(r"sort\b.*--co|rg\b.*--(?:pre|hostname-b)", re.S)
_QUOTED = re.compile(r"\\.|'[^']*'|\"((?:\\.|[^\"\\])*)\"", re.S)

def _may_start_one(part: str) -> bool:
    """sort or rg that may start another program: by an option, or by words that only the shell knows ($X, *, {a,b})."""
    if not re.match(r"(?:sort|rg)\b", part):
        return False
    return bool(_STARTS_ONE.match(re.sub(r"['\"\\]", "", part)) or re.search(r"[{*?\[]", _QUOTED.sub("", part))
                or re.search(r"\$['\"]", part) or re.search(r"\$[\w({]|`", _QUOTED.sub(lambda m: m[1] or "", part)))

def _own_places(ui) -> list[Path]:
    """The folders that mentat may change without a card."""
    acc = getattr(ui, "access", None)
    return [] if acc is None else [acc.root, acc.runs_in or acc.root, *list_zones(ui)]

def outside_path(ui, path: str) -> str:
    """PATH, or a variable like it, for a command that a rule lets run outside the sandbox: without the project's folders,
    where a file could stand in for this program or for one that it starts."""
    acc = getattr(ui, "access", None)
    if acc is None:
        return path
    at, places = acc.runs_in or acc.root, _own_places(ui)
    return os.pathsep.join(x for x in path.split(os.pathsep) if not any(
        access_mod._under(p, f) for p in (Path(os.path.normpath(at / x)), (at / x).resolve()) for f in places))

def _works_elsewhere(ui, command: str, names: set[str]) -> bool:
    """Only `names`, and filters of what they print, so the sandbox would just get in their way."""
    command, progs = command.strip().replace("$(pwd)", "."), set()
    for part, fed in each_command(command):
        progs.add(prog := (part.split(None, 1) or [""])[0])
        if prog in _FILTERS and not (fed and _only_filters(part)):  # it reads a file, which the sandbox may hide
            return False
        if _may_start_one(part) or access_mod.starts_here(part):
            return False
    return bool(progs & names) and progs <= names | _FILTERS and not any(_only_here(ui, x) for x in progs)

# Per filter: how many words it takes before a file, its options without a value (letters and long ones), and those with one.
_PURE = {"grep": (1, "abcEFGhHiIlLnoPqsvwxzyZ", "color colour count ignore-case invert-match line-number only-matching extended-regexp fixed-strings perl-regexp quiet word-regexp text line-buffered", "ABCem", "regexp max-count context after-context before-context"),
         "rg": (1, "cFiIlnNopPqsSUvwx", "count ignore-case invert-match line-number no-line-number only-matching fixed-strings pcre2 quiet word-regexp smart-case no-filename", "ABCem", "color colors regexp max-count context after-context before-context"),
         "head": (0, "qvz", "quiet verbose", "nc", "lines bytes"), "tail": (0, "qvzf", "quiet verbose follow", "nc", "lines bytes"),
         "wc": (0, "clmwL", "lines words bytes chars", "", ""), "cat": (0, "AbeEnstTuv", "number show-all", "", ""), "uniq": (0, "cdDiuz", "count repeated unique ignore-case", "fsw", ""),
         "sort": (0, "bdfghinMRrsuVz", "numeric-sort reverse unique human-numeric-sort version-sort ignore-case", "kt", "key field-separator"),
         "cut": (0, "sz", "complement only-delimited", "bcdf", "fields delimiter characters bytes output-delimiter"),
         "jq": (1, "rcMCSseajn", "raw-output raw-input compact-output slurp exit-status sort-keys null-input tab join-output color-output monochrome-output", "", "indent")}
_JQ_READS = re.compile(r"(?<![\w.])(?:import|include|env|input_filename)\b(?!\s*:)|\$ENV")
_JQ_TEXT = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)

def _only_filters(part: str) -> bool:
    """This grep, head or jq reads only what the pipe gives it: it names no file, and nothing that can turn out to be one."""
    if re.search(r"[{*?\[~]|\$['\"]", _QUOTED.sub(lambda m: m[0][:1] if m[0][0] in "'\"" else "", part)) or re.search(r"\$[\w({'\"]|`", _QUOTED.sub(lambda m: m[1] or "", part)):
        return False
    try:
        tokens = _tokenize(_HARMLESS_REDIRECT.sub(" ", part))
    except ValueError:
        return False
    if any(op for _, op in tokens):
        return False
    prog, *rest = [w for w, _ in tokens]
    takes, flags, longs, values, long_values = _PURE.get(prog, (0, "", "", "", ""))
    plain, i = [], 0
    while i < len(rest):
        w, i = rest[i], i + 1
        name, eq, _ = w[2:].partition("=")
        if w == "--":
            plain, i = plain + rest[i:], len(rest)
        elif w.startswith("--"):
            if name in long_values.split():
                i += not eq
            elif name not in longs.split():
                return False
            takes -= name == "regexp"
        elif re.fullmatch(r"-\d+", w) and prog in ("grep", "head", "tail"):
            continue
        elif w.startswith("-") and len(w) > 1:
            at = next((n for n, x in enumerate(w[1:], 1) if x not in flags), len(w))
            if at < len(w):
                if w[at] not in values:
                    return False
                takes -= w[at] == "e"
                i += at == len(w) - 1
        elif w != "-" or takes:  # grep's first - is what it looks for
            plain.append(w)
    return len(plain) <= max(takes, 0) and not (prog == "jq" and any(_JQ_READS.search(x if re.search(r"\\\(|#", x) else _JQ_TEXT.sub("", x)) for x in plain))

def _only_here(ui, prog: str) -> bool:
    """This program is a file in the project, which a .envrc can put in PATH, and there is no other: outside_path skips it."""
    acc = getattr(ui, "access", None)
    if acc is None:
        return False
    at, path = acc.runs_in or acc.root, (acc.direnv_env() or os.environ).get("PATH") or os.defpath
    if own := shutil.which(prog, path=outside_path(ui, path)):
        return any(access_mod._under(Path(own).resolve(), f) for f in _own_places(ui))
    return bool(shutil.which(prog, path=os.pathsep.join(str(at / x) for x in path.split(os.pathsep))))

def _always_outside(ui, command: str) -> bool | None:
    """Whether an "always" for this exact text runs outside the sandbox. None: it names docker, ssh or an AI agent, which fail
    in there, with something else that must not run outside. So it asks each time."""
    from . import other_agents
    names = _ELSEWHERE | set(other_agents.AGENTS)
    if _works_elsewhere(ui, command, names):
        return True
    named: list[str] = []
    other_agents.started(command, hit=lambda prog, _: named.append(prog) or "" if prog in names else "")
    return None if any(not _only_here(ui, x) for x in named) else False

def _unasked(ui, command: str) -> str:
    """Why this command runs without a card: "list", "hands-off", "preset", "calc", or "" when it asks. Sets
    ui.sandbox, the folders it may write to (ReadOnly: read); None runs it as is."""
    from . import other_agents
    ui.sandbox = None
    # A preset's `ask` list wins over the safe allowlist and remembered approvals: "always asks" means a card.
    if not preset_asks(ui, command):
        if _remembered_exact(ui, command):  # the person approved this text, not what its files say by now: it gets the sandbox too
            outside = _always_outside(ui, command)
            ui.sandbox = list_zones(ui) or None if outside is False else None
            return "" if outside is None else "list"
        acc = getattr(ui, "access", None)
        if acc is not None and _opens_key(ui, _parts_and_folders(ui, command, acc.root)):
            return ""
        if not _uploads(ui, command) and not _destroys(ui, command) and (_auto_allowed(ui, command) or remembered(ui, command)):
            # docker and ssh do their work outside any sandbox and keep state in the home folder.
            if not _works_elsewhere(ui, command, _ELSEWHERE):
                ui.sandbox = list_zones(ui) or None
            return "list"
    if other_agents.allowed(ui, command):
        return "hands-off"
    why = "hands-off" if not hands_off_asks(ui, command) else "preset" if preset_runs(ui, command) else ""
    if why:
        ui.sandbox = auto_zones(ui)
    elif not preset_asks(ui, command) and is_calculation(ui, command):
        ui.sandbox = ReadOnly([ui.access.root, *links.of(ui.access.root).values()])
        why = "calc"
    return why

def _remembered_exact(ui, command: str) -> bool:
    cmd = command.strip()
    acc = getattr(ui, "access", None)
    rules = list(getattr(ui, "chat_rules", [])) + (acc.command_rules() if acc is not None else [])
    return any(r["kind"] == "exact" and r["rule"].strip() == cmd for r in rules) and not always_ask_reason(cmd, acc)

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
        if r["kind"] == "prefix" and covers(r["rule"], cmd) and _auto_allowed(ui, cmd, [r["rule"]]):
            return True
    parts = split_chain(cmd)
    if parts and len(parts) > 1:  # a chain: every part is allowlisted or covered by a remembered prefix
        prefixes = [r["rule"] for r in rules if r["kind"] == "prefix"]
        return all(_auto_allowed(ui, p) or _auto_allowed(ui, p, [x for x in prefixes if covers(x, p)]) for p in parts)
    return False

def remember(ui, choice: str, rule: dict | None, site: str = "") -> str:
    """Store an approval the person chose on the card; returns a short confirmation."""
    if choice == "site" and site and getattr(ui, "access", None) is not None:
        from . import sites
        try:
            return f"Trusted in this project: {sites.change(ui.access, site, True)}"
        except ValueError as e:
            return f"{site} isn't trusted: {e}. The command runs this once."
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
