"""git and gh commands that need a sign-in, run beside the sandbox (sietch.py), so that scripts in it need none.

mentat runs a plain `git push` or `git fetch`, or a `gh` command from the list below, itself, when the project's remotes are
sites that the person trusts (sites.py). Nothing else in the command gets out: in `make x && git push` only the push does.
There is no helper that a script could call. What isn't plain runs in the sandbox like any other command."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from . import prtext, sietch, sites
from .approvals import _HOME_CACHES, _tokenize, sandbox_argv

PROTOCOLS = "https:ssh"
_WORD = 120_000  # Linux takes no longer word on a command line, and each step in the sandbox has some 30,000 characters
_GIT = {"push": {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--tags", "--follow-tags", "-n", "--dry-run", "--porcelain"},
        "fetch": {"-q", "--quiet", "-v", "--verbose", "--tags", "-t", "-p", "--prune", "--all"}}
_GH = {"pr": {"create", "view", "list", "checks", "diff", "merge", "edit", "comment", "ready", "status", "close", "reopen"},
       "issue": {"create", "view", "list", "edit", "comment", "close", "reopen", "status"},
       "run": {"list", "view", "watch"}, "repo": {"view"}, "label": {"list"}}
_GH_OPTIONS = set("title body base head label json limit state search assignee reviewer milestone squash merge rebase auto delete-branch comments draft "
                  "fill log log-failed job branch workflow status add-label remove-label add-assignee remove-assignee add-reviewer author name-only "
                  "watch required reason comment jq body-file".split())
_LASTS = {"cd", "export", "source", ".", "pushd", "popd", "alias", "set", "unset", "eval", "exec", "trap", "exit", "umask", "read"}  # these change the shell itself


def _steps(command: str) -> list[str] | None:
    """The parts of `a && b && c`. None when they can't run one by one."""
    if "<<" in command:
        return None
    out, cur, quote, i = [], "", "", 0
    while i < len(command):
        ch = command[i]
        if ch == "\\" and quote != "'":
            cur, i = cur + command[i:i + 2], i + 2
            continue
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif command.startswith("&&", i):
            out.append(cur)
            cur, i = "", i + 2
            continue
        cur, i = cur + ch, i + 1
    out = [s.strip() for s in (*out, cur)]
    return out if all(out) and not quote else None


def _needs(words: list[str]) -> bool:
    """Whether a step's words start git or gh for something that can need a sign-in."""
    if words[:1] == ["gh"]:
        return True
    return words[:1] == ["git"] and next((w for w in _after(words) if not w.startswith("-")), "") in ("push", "fetch", "pull")


def _after(words: list[str]) -> list[str]:
    """git's words after its `-C folder`."""
    i = 1
    while words[i:i + 1] == ["-C"]:
        i += 2
    return words[i:]


def _at(words: list[str], cwd: Path) -> Path:
    for folder in words[2:len(words) - len(_after(words)):2] if words[0] == "git" else ():
        cwd = Path(os.path.normpath(cwd / folder))
    return cwd


def _plain(words: list[str], cwd: Path, access) -> bool:
    if any("$" in w or "`" in w for w in words):
        return False  # only the shell knows what it says
    if words[0] == "git":
        name, *rest = _after(words) or [""]
        options, names = [w for w in rest if w.startswith("-")], [w for w in rest if not w.startswith("-")]
        return name in _GIT and set(options) <= _GIT[name] and not any(re.search(r"[:/~]", w) for w in names[:1])
    if len(words) < 3 or words[2] not in _GH.get(words[1], ()):
        return False
    if "://" in "".join(words[3:4]) and not sites.trusts(access, words[3]):
        return False
    for i, w in enumerate(words[3:], 3):
        if not w.startswith("-") or re.search(r"\s", w.partition("=")[0]) or w == "-":
            continue
        name, _, value = w.partition("=")
        if not (re.fullmatch(r"-[tbBHlLsSaArmdcfqjF]", name) or name.startswith("--") and name[2:] in _GH_OPTIONS):
            return False
        value = value or (words[i + 1] if i + 1 < len(words) else "")
        if name in ("-q", "--jq") and re.search(r"env|input", value, re.I):
            return False  # jq can print the sign-in from the environment
        if name in ("-F", "--body-file") and value not in prtext.OWN_BODY_FILES:
            p = (cwd / value).resolve()
            if not p.is_relative_to(access.root.resolve()) or access.is_secret(p):
                return False
    return True


def _known(cwd: Path, access, path: str) -> bool:
    """Whether every remote of the repository here is a site that the person trusts."""
    try:
        r = subprocess.run([shutil.which("git", path=path) or "/usr/bin/git", "-C", str(cwd), "config", "--local", "--get-regexp", r"^remote\..*\.(push)?url$"], capture_output=True, text=True,
                           errors="replace", timeout=10)
        addresses, mine = [ln.partition(" ")[2] for ln in r.stdout.splitlines()], sites.trusted(access)
        return bool(addresses) and all(any(sites.covers(s, "https://" + sites._remote(a)) for s in mine) for a in addresses)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _held(top: Path, zones: list[Path]) -> bool:
    """Whether commands can't change this repository's settings: a project's own, the one it is a part of, or a submodule."""
    if top in sietch._places(zones) or any(top in sietch._repository(Path(z), Path.home()) for z in zones):
        return True
    own = next(iter(sietch.git_folders(top, Path.home())), None)
    return own is not None and not sietch.ROOM.busy() and any(own.is_relative_to(Path(z).resolve() / ".git/modules") for z in zones) and not sietch._keys(own / "config", own)


def _was_there(top: Path) -> bool:
    """Not a repository that a command made while its programs still run: they can change its settings at any moment."""
    return all(any(g == top / ".git" for g, _ in before) for before in sietch.ROOM.pending.values())


def _tail(step: list[tuple[str, bool]]) -> tuple[list[str], str] | None:
    """The words of one command and the `2>&1 | tail -3` after it. None for anything more."""
    ops = [i for i, (_, op) in enumerate(step) if op]
    end = ops[0] if ops else len(step)
    rest = " ".join(w for w, _ in step[end:])
    if not re.fullmatch(r"(>& 1)? ?(\| (tail|head) (-n )?-?\d+)?", rest):
        return None
    return [w for w, _ in step[:end]], (" 2>&1" if rest.startswith(">&") else "") + (" " + rest[rest.index("|"):] if "|" in rest else "")


# git runs this hook before a push and starts the project's own checks from it: here, in the sandbox.
_HOOK = ('h=$(git rev-parse --git-path hooks/pre-push); [ -x "$h" ] || exit 0; b=$(git symbolic-ref -q HEAD || echo HEAD); s=$(git rev-parse HEAD); '
         'printf "%s %s %s %s\\n" "$b" "$s" "$b" "$(printf %s "$s" | tr 0-9a-f 0)" > "$TMPDIR/push"; '
         'git hook run --to-stdin="$TMPDIR/push" pre-push -- "$0" "$(git remote get-url --push "$0")"')


def _body(words: list[str]) -> str:
    """The project's file that `gh` takes its text from. It is read in the sandbox: a step before can have swapped it."""
    for i, w in enumerate(words[:-1]):
        if words[0] == "gh" and w in ("-F", "--body-file") and words[i + 1] not in prtext.OWN_BODY_FILES:
            words[i + 1], name = "-", words[i + 1]
            return name
    return ""


def beside(command: str, zones: list[Path], root: Path, access, env: dict[str, str] | None = None, **box) -> list[str] | None:
    """The command with its plain git and gh steps outside the sandbox and the rest in it. None: all of it runs in the sandbox.
    `env`: what the command gets, with the project's own variables."""
    steps = _steps(command)
    if not steps or access is None:
        return None
    cwd, out, found = root, [], False
    for n, text in enumerate(steps):
        try:
            step = _tokenize(text)
        except ValueError:
            return None
        words = [w for w, op in step if not op]
        if words[:1] == ["cd"] and len(step) == 2:
            cwd = Path(os.path.normpath(cwd / words[1]))
            if not any(cwd.resolve().is_relative_to(Path(z).resolve()) for z in zones) or not cwd.is_dir() or re.search(r"[$`*?~]", words[1]):
                return None
            continue
        got = _tail(step)
        if got and _needs(got[0]):
            words, tail = got
            at = _at(words, cwd)
            top = next((p for p in (at, *at.parents) if os.path.lexists(p / ".git")), None)
            if top is None:
                return None
            sietch.git_words(("rev-parse",), at)  # turns off what a program left there that has ended
            # only a repository whose settings no command could change: a deeper one could hold a program to start
            if not _held(top, zones) or not (_plain(words, at, access) and _known(at, access, _path(zones)) and _was_there(top)):
                return None
            around = _env(top, zones, env)
            if around is None:
                return None
            rest = _after(words) if words[0] == "git" else words[1:]
            if rest[0] == "push":
                remote = next((w for w in rest[1:] if not w.startswith("-")), "origin")
                hook = sandbox_argv(f"sh -c {shlex.quote(_HOOK)} {shlex.quote(remote)}", zones, at, **box)
                if hook is None:
                    return None
                out.append(shlex.join(hook))
            fetch = ["--no-recurse-submodules"] if words[0] == "git" else []
            if any(w.startswith("--body-file=") for w in words):
                return None
            body, feed = _body(words), ""
            if body:
                boxed, rest = sandbox_argv(f"cat -- {shlex.quote(body)}", zones, at, **box), words[1:]
                if boxed is None:
                    return None
                feed = f"b=$({shlex.join(boxed)}; echo .) && printf %s \"${{b%.}}\" | "
            path = f"PATH={shlex.quote(_path(zones))}; export PATH; cd {shlex.quote(str(at))} && "
            out.append(f"({path}{feed}" + shlex.join([*around, words[0], *rest[:1], *fetch, *rest[1:]]) + tail + ")")
            found = True
            continue
        ops = {w for w, op in step if op}
        if _LASTS & set(words) or re.match(r"\w+=", text) or n and ops & {";", "||", "&", "\n"} or any(_needs(words[i:]) for i in range(len(words))):
            return None
        boxed = sandbox_argv(text, zones, cwd, **box)
        if boxed is None:
            return None
        out.append(shlex.join(boxed))
    if not found or max(map(len, out)) > _WORD or sum(map(len, out)) > 8 * _WORD:
        return None
    return ["/bin/sh", "-c", " && ".join(f'eval "${{{n}}}"' for n in range(1, len(out) + 1)), "sh", *out]  # each step a word of its own


def _path(zones: list[Path]) -> str:
    """Where programs are, without folders that a command can write to: a project's own .venv/bin could hold another `git`."""
    free = [*map(Path, zones), *(Path.home() / c for c in _HOME_CACHES)]
    return os.pathsep.join(d for d in os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep)
                           if os.path.isabs(d) and not any(Path(d).resolve().is_relative_to(z.resolve()) for z in free))


def _env(top: Path, zones: list[Path], env: dict[str, str] | None) -> list[str] | None:
    """`env` with what git and gh get. The repository is named, so that one made meanwhile isn't found instead."""
    git, own = top / ".git", next(iter(sietch.git_folders(top, Path.home())), top / ".git")
    if git.is_file():
        try:
            git = (top / sietch._small(git).partition("gitdir:")[2].strip()).resolve()
        except OSError:
            return None
    if not own.is_dir() or not (git / "HEAD").exists() or git != own.resolve() and not git.is_relative_to(own.resolve()):
        return None
    # The project's variables (direnv) name a sign-in at most: another one can start a program.
    changed = [k for k, v in (env or {}).items() if os.environ.get(k) != v and k not in (*sietch.SIGNIN_VARS[:4], "PATH")]
    settings = {"core.hooksPath": "/dev/null", "core.fsmonitor": "false", "push.recurseSubmodules": "no", "log.showSignature": "false"}
    config = [f"GIT_CONFIG_COUNT={len(settings)}", *(x for i, (k, v) in enumerate(settings.items()) for x in (f"GIT_CONFIG_KEY_{i}={k}", f"GIT_CONFIG_VALUE_{i}={v}"))]
    return ["/usr/bin/env", *(w for k in changed for w in ("-u", k)), *(f"{k}={os.environ[k]}" for k in changed if k in os.environ),
            f"GIT_ALLOW_PROTOCOL={PROTOCOLS}", "GIT_TERMINAL_PROMPT=0", "GH_PROMPT_DISABLED=1", "GH_PAGER=cat", "GIT_PAGER=cat", "GH_NO_EXTENSION_UPDATE_NOTIFIER=1",
            *config, f"GIT_DIR={git}", f"GIT_WORK_TREE={top}", f"GIT_COMMON_DIR={own}", f"GIT_OBJECT_DIRECTORY={own / 'objects'}"]
