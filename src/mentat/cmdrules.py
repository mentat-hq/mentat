"""How much of a command "Always allow" remembers: the words that say what it does, and never less.

`gh pr view 5` is remembered as `gh pr view`, not `gh pr`, which would also run `gh pr merge`. Where the words
can't tell (options before the subcommand, a command inside another one, a query), only the exact text counts.
"""

from __future__ import annotations

import re
import shlex

_WORD = re.compile(r"[A-Za-z][\w:-]*")
# `git` with the options that may stand before its subcommand: `git -C DIR -c a.b=c push` is a push too.
_VALUE = r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|\$\([^()]*\)|`[^`]*`|\$(?!\()|[^\s'"\\;&|$`])+"""
_TAKES_VALUE = r"(?:[Cc]|-(?:git-dir|work-tree|namespace|super-prefix|config-env|attr-source))"
GIT = rf"\bgit(?:\s+-(?:{_TAKES_VALUE}\s+{_VALUE}|(?!{_TAKES_VALUE}\s)[\w-]+(?:={_VALUE})?))*"

# The first word says it all: what follows are files, names and options.
_PLAIN = frozenset("""
ps scp sftp rsync ping curl wget cat ls head tail wc grep egrep fgrep rg find tree file stat which diff cmp jq yq sed
sort uniq cut tr tee echo printf date sleep test true false cd pwd cp mv ln mkdir rmdir rm touch chmod chown kill pkill
pgrep killall tar zip unzip gzip gunzip xz df du free uptime uname whoami id hostname lsof ss netstat dig host nslookup
lsblk top htop journalctl man open xdg-open code vim nano less more sha256sum md5sum base64 xxd od seq basename dirname
realpath readlink pytest py.test javac gcc g++ clang cc rustc tsc
eslint prettier black isort flake8 mypy pyright pylint vitest jest mocha tox nox
""".split())

_SHELLS = frozenset("bash sh zsh dash fish ksh".split())
# Their first word is the rule too, but what they do is up to the script or command they are given.
_INTERPRETERS = _SHELLS | frozenset("python python2 python3 node deno ruby perl php java awk ssh".split())
_VERSIONED_INTERP = re.compile(r"(python|node|ruby|perl|php)\d*(?:\.\d+)*$")
_STDIN_PATH = re.compile(r"/dev/(?:stdin|fd/0)|/proc/self/fd/0")
# Per interpreter: (code/stdin short flags, code long opts, value short flags, value long opts, attached-only short flags).
_INTERP_OPTS: dict[str, tuple[str, frozenset[str], str, frozenset[str], str]] = {
    "python": ("ci", frozenset({"--command"}), "WX", frozenset({"--check-hash-based-pycs"}), ""),
    "node": ("epi", frozenset({"--eval", "--print", "--interactive"}), "rC",
             frozenset({"--require", "--import", "--loader", "--conditions", "--input-type", "--title", "--env-file", "--env-file-if-exists", "--experimental-loader"}), ""),
    "ruby": ("e", frozenset(), "IrCE", frozenset({"--encoding", "--external-encoding", "--internal-encoding"}), "iWTxKF"),
    "perl": ("eE", frozenset(), "IMm", frozenset(), "iDxCFV"),
    "php": ("rRBEF", frozenset({"--run", "--process-code", "--process-begin", "--process-end", "--process-file"}), "dcz", frozenset(), ""),
    "shell": ("csC", frozenset({"--command", "--stdin", "--init-command"}), "oO", frozenset({"--rcfile", "--init-file"}), ""),
}

# What they run is another command, or a query: remembering their name would allow anything.
_OPAQUE = frozenset("""
env xargs command exec eval sudo doas su setsid ionice chrt taskset chroot flock parallel busybox script strace ltrace
entr unshare systemd-run watch tmux screen aws-vault direnv psql mysql mariadb sqlite3 duckdb mongosh mongo redis-cli
sqlcmd cqlsh clickhouse-client
""".split())
_OPAQUE_WORDS = {("gh", "api"), ("gh", "alias"), ("gh", "extension"), ("az", "rest"), ("snow", "sql"), ("bq", "query"),
                 ("git", "submodule", "foreach"), ("git", "bisect", "run"), ("deno", "eval"), ("deno", "repl"), ("deno", "run", "-"), ("deno",)}
_CARRIES = frozenset("docker podman docker-compose kubectl yarn pnpm npm bun nvm".split())  # they take another command along
_AWKS = frozenset("awk gawk mawk nawk".split())
_AWK_STARTS = re.compile(r"\bsystem\s*\(|(?<!\|)\|(?!\|)|@")  # awk code that runs a command: @ loads a library or calls by name

# They run the command after them: the rule is theirs plus that command's own. The number says how many words of their own
# come first (`timeout 60 ...`).
_RUNNERS = {tuple(k.split()): n for k, n in {
    "uv run": 0, "uvx": 0, "uv tool run": 0, "npx": 0, "npm exec": 0, "npm x": 0, "pnpm exec": 0, "pnpm dlx": 0, "yarn exec": 0,
    "yarn dlx": 0, "bunx": 0, "bun x": 0, "poetry run": 0, "pdm run": 0, "hatch run": 0, "pipx run": 0, "conda run": 0,
    "mamba run": 0, "bundle exec": 0, "xvfb-run": 0, "timeout": 1, "rustup run": 1, "time": 0, "nohup": 0, "nice": 0, "stdbuf": 0}.items()}
_RUNNER_VALUES = frozenset("""
--group --only-group --with --extra --python -p --package --project --directory --env-file --index -n --name -k -s
--kill-after --signal
""".split())

# Tools with one word for the action, then names: `git checkout topic`, `docker restart web`.
_ACTION = frozenset("""
git npm pnpm yarn bun cargo docker podman docker-compose kubectl pip pip3 uv poetry pdm conda mamba systemctl brew apt
apt-get dnf yum snap helm ollama bundle gem composer rustup ruff gh
""".split())
# ... and the words of theirs that only open a group, so the action is the word after: `git stash drop`.
_GROUPS = {
    "git": "stash remote worktree submodule config notes bisect lfs reflog flow",
    "docker": "compose image volume container network system builder context stack service secret swarm node plugin manifest",
    "kubectl": "config rollout auth set",
    "helm": "repo plugin dependency registry",
    "npm": "run run-script config cache token owner team org access profile pkg dist-tag",
    "yarn": "run config cache global",
    "bun": "run pm",
    "uv": "pip tool python cache self",
    "poetry": "config cache env self source",
    "pip": "config cache",
    "conda": "env config",
    "brew": "services",
}
_GROUPS |= {"podman": _GROUPS["docker"], "pnpm": _GROUPS["yarn"], "pip3": _GROUPS["pip"], "pdm": _GROUPS["poetry"],
            "mamba": _GROUPS["conda"]}
# ... and those after which every word counts: another command, or deeper groups.
_DEEP = {(p, w) for p, ws in {"docker": "exec run buildx trust", "podman": "exec run", "docker-compose": "exec run",
                              "kubectl": "exec run debug", "yarn": "workspace workspaces", "cargo": "xtask",
                              "gh": "codespace"}.items() for w in ws.split()}
_DEEP |= {(p, g, w) for p in ("docker", "podman") for g in ("compose", "container") for w in ("exec", "run")}
# Any other tool keeps every word. These name files and addresses there, which don't change what the command does.
_WITH_FILES = frozenset("aws az gcloud go dotnet terraform tofu".split())


def command_prefix(command: str) -> str:
    """The rule for a simple command: `npm test`, `git stash list`, `az group delete`, `pytest`. "" when only the
    exact text can be remembered."""
    try:
        w = shlex.split(command)
    except ValueError:
        return ""
    return " ".join(w[:_size(w)])


def _own_words(w: list[str]) -> int:
    """How many words stand before the command that `uv run`, `npx` or `timeout 60` starts, 0 for another program."""
    words = (w[0].rsplit("/", 1)[-1], *w[1:3])
    for n in (3, 2, 1):
        if words[:n] in _RUNNERS and len(words) >= n:
            at = n
            while at < len(w) and w[at].startswith("-"):
                at += 2 if w[at] in _RUNNER_VALUES else 1
            return at + _RUNNERS[words[:n]]
    return 0


def started(w: list[str]) -> list[str]:
    """The command that runs in the end: `tar -xf a` for `uv run timeout 60 tar -xf a`."""
    for _ in range(4):
        if not w or not (at := _own_words(w)):
            break
        w = w[at:]
    return w


def _interp_kind(prog: str) -> str:
    """Base interpreter family (`python3.12` -> `python`, `bash` -> `shell`), or ''."""
    if prog in _SHELLS:
        return "shell"
    m = _VERSIONED_INTERP.fullmatch(prog)
    return m.group(1) if m else ""


def _has_code(kind: str, args: list[str]) -> bool:
    """Whether one of the words can be an option for code, or for code from the input."""
    code, lcode, *_ = _INTERP_OPTS[kind]
    return any(a == "-" or a.split("=", 1)[0] in lcode or re.match(rf"-(?!-)\w*[{code}]", a) for a in args)


def _interp_size(kind: str, args: list[str]) -> int:
    """Words kept for a script interpreter: 1 for a script, up to the module for `python -m mod`, 0 for inline code or stdin."""
    code, lcode, vals, lvals, attached = _INTERP_OPTS[kind]
    if any("data:" in a for a in args):  # node --import data:text/javascript,... and php -d auto_prepend_file=data:...
        return 0
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return 1 if i + 1 < len(args) and args[i + 1] not in ("", "-") and not _STDIN_PATH.fullmatch(args[i + 1]) else 0
        if a in ("", "-") or (kind == "shell" and a == "+"):
            return 0
        if not a.startswith("-") and not (kind == "shell" and a.startswith("+")):
            return 0 if _STDIN_PATH.fullmatch(a) else 1
        if kind == "node" and a == "--test" or args in (["--version"], ["-V"], ["-v"]):  # alone: `ruby -v -e x` runs x
            return 1
        if a.startswith("--"):
            opt = a.split("=", 1)[0]
            if opt in lcode:
                return 0
            if opt not in lvals and "=" not in a and _has_code(kind, args[i + 1:]):  # it may take the next word
                return 0
            i += 2 if opt in lvals and "=" not in a else 1
            continue
        if kind in ("perl", "ruby") and re.search(r"\s", a):   # '-F: -e': the next option is in the same word
            return 0
        for j, ch in enumerate(a[1:], 1):
            if ch in code:
                return 0
            if kind == "perl" and (ch in "Mm" or re.match(r"dt?[:=]", a[j:])):  # -M'strict;code' and -d:'Mod;code': perl reads a name as code
                name = re.sub(r"^(?:[Mm]|dt?[:=])", "", a[j:])
                if ch in "Mm" and not name:   # the module as the next word
                    i += 1
                    name = args[i] if i < len(args) else ""
                if not re.fullmatch(r"-?[\w:]+(?:=[\w:,]*)?", name):
                    return 0
                break
            if kind == "perl" and ch == "F" and a[j + 1:j + 2] in ("/", "'", '"'):  # a quoted pattern is code too
                return 0
            if kind == "python" and ch == "m":
                if j + 1 < len(a):
                    return 0 if re.search(r"\s", a) else i + 2
                return i + 3 if i + 1 < len(args) and args[i + 1] and not re.search(r"\s", args[i + 1]) else 0
            if ch in vals and kind == "shell":  # -oc posix CODE: the letters go on, the value is the next word
                i += 1
                continue
            if ch in vals:
                i += j + 1 == len(a)
                break
            if ch in attached and not (kind == "perl" and ch == "V" and a[j + 1:j + 2] != ":"):   # -Ve is -V -e
                break
        i += 1
    return 0


def _size(w: list[str], runners: int = 3) -> int:
    """How many of the words the rule keeps, 0 for none."""
    if not w or "=" in w[0]:
        return 0
    prog = w[0].rsplit("/", 1)[-1]
    words = (prog, *w[1:3])
    if prog in _OPAQUE or words[:2] in _OPAQUE_WORDS or words in _OPAQUE_WORDS:
        return 0
    if at := _own_words(w):
        rest = _size(w[at:], runners - 1) if runners else 0
        return at + rest if rest else 0
    if prog in _AWKS and any(_AWK_STARTS.search(x) for x in w[1:] if not re.fullmatch(r"(?:-F)?[^\w@]{1,3}", x)) or (  # -F '|' is no code
            prog == "deno" and any("data:" in x for x in w)):
        return 0
    if kind := _interp_kind(prog):
        return _interp_size(kind, w[1:])
    for i, x in enumerate(w[1:], 1):   # bash -c '...', python3 -c '...' inside find -exec or docker exec
        if (k := "node" if (name := x.rsplit("/", 1)[-1]) in ("tsx", "ts-node") else _interp_kind(name)) and (k == "shell" or prog in _CARRIES or prog == "find" and w[i - 1].startswith(("-exec", "-ok"))) and _has_code(k, w[i + 1:]) and _interp_size(k, w[i + 1:]) == 0:
            return 0
    if prog in _PLAIN or prog in _INTERPRETERS or len(w) == 1:
        return 1
    if prog in _ACTION and words[:2] not in _DEEP and words not in _DEEP:
        size = 2 if w[1] not in _GROUPS.get(prog, "").split() else 3
        if prog == "gh":
            size = 4 if w[2:3] in (["deploy-key"], ["autolink"], ["gitignore"], ["license"]) else 3
        if _WORD.fullmatch(w[1]) and not any(x.startswith("-") for x in w[2:size]):
            return min(size, len(w))
    # Any other tool, or options before the action: every word may say what it does, so all of them count.
    # `make build :app:publish` is remembered as it is, `aws --profile dev s3 ls s3://b` as `aws --profile dev s3 ls`.
    if any(re.search(r"\s", x) for x in w):   # a quoted text: a query, a message, a command
        return 0
    says = _WORD if prog in _WITH_FILES else re.compile(r"(?!-|\w+=).+")
    return max((i + 1 for i, x in enumerate(w) if i and says.fullmatch(x)), default=0)


def covers(rule: str, command: str) -> bool:
    """May a remembered `rule` that the command starts with stand for it? Not when it says less than the command's
    own rule would: `gh pr`, `az` and `make`, saved before the rules were this narrow, allow no `gh pr merge`."""
    own = command_prefix(command).split()
    return bool(own) and len(rule.split()) >= len(own)


def names_no_action(rule: str) -> bool:
    """Is the rule only an interpreter, a shell or a wrapper (`bash`, `python3 -m`, `timeout 60 sh`)? It doesn't say what runs."""
    w = rule.split()
    while w and w[-1].startswith("-"):
        w.pop()
    return not w or (last := w[-1].rsplit("/", 1)[-1]) in _INTERPRETERS | _OPAQUE or bool(_interp_kind(last))


def stays_with_more_words(command: str) -> bool:
    """Is the command's rule the same when another word follows? `docker restart` is; `make` is not `make deploy`."""
    return command_prefix(command) == command_prefix(command + " x")
