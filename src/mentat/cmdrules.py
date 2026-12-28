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

_SHELLS = frozenset("bash sh zsh dash fish".split())
# Their first word is the rule too, but what they do is up to the script or command they are given.
_INTERPRETERS = _SHELLS | frozenset("python python2 python3 node deno ruby perl php java awk ssh".split())

# What they run is another command, or a query: remembering their name would allow anything.
_OPAQUE = frozenset("""
env xargs command exec eval sudo doas su setsid ionice chrt taskset chroot flock parallel busybox script strace ltrace
entr unshare systemd-run watch tmux screen aws-vault direnv psql mysql mariadb sqlite3 duckdb mongosh mongo redis-cli
sqlcmd cqlsh clickhouse-client
""".split())
_OPAQUE_WORDS = {("gh", "api"), ("gh", "alias"), ("gh", "extension"), ("az", "rest"), ("snow", "sql"), ("bq", "query"),
                 ("git", "submodule", "foreach"), ("git", "bisect", "run")}

# They run the command after them: the rule is theirs plus that command's own. The number says how many words of their own
# come first (`timeout 60 ...`).
_RUNNERS = {tuple(k.split()): n for k, n in {
    "uv run": 0, "uvx": 0, "uv tool run": 0, "npx": 0, "npm exec": 0, "npm x": 0, "pnpm exec": 0, "pnpm dlx": 0, "yarn exec": 0,
    "yarn dlx": 0, "bunx": 0, "bun x": 0, "poetry run": 0, "pdm run": 0, "hatch run": 0, "pipx run": 0, "conda run": 0,
    "mamba run": 0, "bundle exec": 0, "xvfb-run": 0, "timeout": 1, "time": 0, "nohup": 0, "nice": 0, "stdbuf": 0}.items()}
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
    for i, x in enumerate(w):   # bash -c '...', also inside docker exec
        if x.rsplit("/", 1)[-1] in _SHELLS and any(re.fullmatch(r"-\w*c", y) for y in w[i + 1:]):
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
    return not w or w[-1].rsplit("/", 1)[-1] in _INTERPRETERS | _OPAQUE


def stays_with_more_words(command: str) -> bool:
    """Is the command's rule the same when another word follows? `docker restart` is; `make` is not `make deploy`."""
    return command_prefix(command) == command_prefix(command + " x")
