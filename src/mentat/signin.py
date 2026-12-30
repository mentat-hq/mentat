"""git and gh commands that need a sign-in, run beside the sandbox (sietch.py), so that scripts in it need none.

mentat runs a plain `git push` or `git fetch`, or a `gh` command from the list below, itself, when the project's remotes are
sites that the person trusts (sites.py). Nothing else in the command gets out: in `make x && git push` only the push does.
There is no helper that a script could call. What isn't plain runs in the sandbox like any other command."""
from __future__ import annotations

import os
import re
import secrets
import shlex
import shutil
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

from . import prtext, sietch, sites, tagpush
from .approvals import _HOME_CACHES, _tokenize, sandbox_argv

PROTOCOLS = "https:ssh"
_WORD = 120_000  # Linux takes no longer word on a command line, and each step in the sandbox has some 30,000 characters
_GIT = {"push": {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--no-follow-tags", "-n", "--dry-run", "--porcelain"},
        "ls-remote": {"--symref"},  # only for mentat itself: _needs doesn't know it
        "fetch": {"-q", "--quiet", "-v", "--verbose", "--tags", "-t", "-p", "--prune", "--all"}}
_GH = {"pr": {"create", "view", "list", "checks", "diff", "merge", "edit", "comment", "ready", "status", "close", "reopen"},
       "issue": {"create", "view", "list", "edit", "comment", "close", "reopen", "status"},
       "run": {"list", "view", "watch"}, "repo": {"view"}, "label": {"list"}}
_LOOKS = {"view", "list", "checks", "diff", "status", "watch"}
_GH_OPTIONS = set("title body base head label json limit state search assignee reviewer milestone squash merge rebase auto delete-branch comments draft "
                  "fill log log-failed job branch workflow status add-label remove-label add-assignee remove-assignee add-reviewer author name-only "
                  "watch required reason comment jq body-file".split())
# Options that take no word after them. With a letter it depends on the command.
_BARE = {"squash", "merge", "rebase", "auto", "delete-branch", "comments", "draft", "fill", "log", "log-failed", "name-only", "watch", "required"}
_BARE_LETTERS = {"pr merge": "smrd", "pr create": "df", "pr view": "c", "issue view": "c", "pr close": "d", "pr list": "d", "pr status": "c", "run list": "a"}
_LASTS = {"cd", "export", "source", ".", "pushd", "popd", "alias", "set", "unset", "eval", "exec", "trap", "exit", "umask", "read"}  # these change the shell itself


LAST = threading.local()  # workers run their commands at the same time


def _no(why: str) -> None:
    """All of the command stays in the sandbox. `why` is for the note, in case it then misses a sign-in."""
    LAST.why = why


def why() -> str:
    """Why this thread's last command got no sign-in, or what to do when it had one."""
    return getattr(LAST, "why", "") or _ALONE


_ALONE = ("scripts and chains here have no sign-in for git, gh or ssh. Run `git push origin HEAD`, `git fetch` or the `gh` command "
          "by itself, not in a script or with other options.")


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


def _plain(words: list[str], cwd: Path, access, zones: list[Path] = ()) -> bool:
    if any("$" in w or "`" in w for w in words):
        return False  # only the shell knows what it says
    if sietch.ROOM.alone and (_after(words)[:1] != ["fetch"] if words[0] == "git" else words[2:3] and words[2] not in _LOOKS):
        return False  # this chat has read text from outside: what sends something has asked, or stays in the sandbox
    if words[0] == "git":
        name, *rest = _after(words) or [""]
        options, names = [w for w in rest if w.startswith("-")], [w for w in rest if not w.startswith("-")]
        return name in _GIT and set(options) <= _GIT[name] and not any(re.search(r"[:/~]", w) for w in names[:1])
    if len(words) < 3 or words[2] not in _GH.get(words[1], ()):
        return False
    if sum(w in ("-F", "--body-file") for w in words) > 1 or any(w.startswith(("--body-file=", "-F=")) for w in words):
        return False
    i = 2
    while (i := i + 1) < len(words):
        w = words[i]
        if not w.startswith("-") or w == "-":
            if words[1] == "repo" and "://" not in w:  # `gh repo view` also takes owner/repo and host/owner/repo
                if re.search(r"[@:]", w):
                    return False
                w = "https://" + (w if w.count("/") > 1 else "github.com/" + w)
            if "://" in w and not sites.trusts(access, w, git=True):
                return False
            continue
        name, _, value = w.partition("=")
        if not (re.fullmatch(r"-[tbBHlLsSaArmdcfqjF]", name) or name.startswith("--") and name[2:] in _GH_OPTIONS):
            return False
        bare = name[2:] in _BARE if name.startswith("--") else name[1] in _BARE_LETTERS.get(" ".join(words[1:3]), "")
        if not bare and "=" not in w:
            i += 1
            value = words[i] if i < len(words) else ""
            if value in ("-F", "--body-file"):
                return False  # _body would take it for the option
        if name in ("-q", "--jq") and re.search(r"env|input", value, re.I):
            return False  # jq can print the sign-in from the environment
        if name in ("-F", "--body-file") and (value not in prtext.OWN_BODY_FILES or "=" in w):
            p = (cwd / value).resolve()
            if "=" in w or not any(p.is_relative_to(Path(z).resolve()) for z in (access.root, *zones)) or access.is_secret(p) or sietch.secret_name(p.name):
                return False
    return True


def _known(around: list[str], cwd: Path, access, path: str, words: list[str]) -> bool:
    """Whether every remote of the repository here is a site that the person trusts, and the command goes to one of them.
    Asked just as the command will run."""
    try:
        r = subprocess.run([*around, shutil.which("git", path=path) or "/usr/bin/git", "config", "--get-regexp", r"^(remote\..*\.(push)?url|remote\.pushdefault|branch\..*\.(push)?remote)$"], capture_output=True, text=True,
                           errors="replace", timeout=10, cwd=cwd)
        found, mine = [ln.partition(" ")[::2] for ln in r.stdout.splitlines()], sites.trusted(access)
        # an address like no_push is no place, and GIT_ALLOW_PROTOCOL lets git use no folder
        addresses = [v for k, v in found if k.endswith("url") and not re.fullmatch(r"[\w.-]+", v)]
        names = {k[7:].rpartition(".")[0] for k, _ in found if k.startswith("remote.") and k.endswith(".url")}
        to = next((w for w in _after(words)[1:] if not w.startswith("-")), "") if words[0] == "git" else ""
        if not to and any(v != "." and v not in names for k, v in found if not k.endswith("url")):
            return False  # an address in the place of a name
        usual = next((v for k, v in found if k == "remote.pushdefault" and "push" in words), "origin")
        if words[0] == "git" and "--all" not in words and (to or usual) not in names:
            return False  # git would look for one in other files
        return bool(addresses) and all(any(sites.covers(s, "https://" + sites._remote(a)) for s in mine) for a in addresses)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _held(top: Path, zones: list[Path]) -> bool:
    """Whether commands can't change this repository's settings: a project's own, the one it is a part of, a worktree of
    these in the project, or a submodule."""
    tops = {p.resolve() for p in (*sietch._places(zones), *(r for z in zones for r in sietch._repository(Path(z), Path.home())))}
    own = next(iter(sietch.git_folders(top, Path.home())), None)
    try:
        if ((own or top / ".git") / "config").stat().st_nlink > 1:
            return False  # a second name for the file stays open to commands
    except OSError:
        return False
    if top in tops:
        real = {Path(z).resolve() for z in zones}
        if own is None and real & {*top.parents} and not real & {top, top.parent}:
            return False  # a command can move a folder above it and put another repository there
        return _shares(top, own, _path(zones))
    if own is None or not any(top.is_relative_to(Path(z).resolve()) for z in zones):
        return False
    held = {(p / ".git").resolve() for p in tops} | {g for z in zones for g in sietch.git_folders(Path(z), Path.home())}
    if own in held:
        return _shares(top, own, _path(zones))
    return not sietch.ROOM.busy() and not sietch.others(top) and any(own == m.resolve() for g in held for m in sietch._submodules(g)) and not sietch._keys(own / "config", own)


_SPARSE = {"core.sparsecheckout", "core.sparsecheckoutcone", "index.sparse"}  # what `git sparse-checkout` writes


def _shares(top: Path, own: Path | None, path: str) -> bool:
    """Whether all of the settings are in the repository's one file, which commands can't change: read from there alone, as git does. With extensions.worktreeConfig
    each worktree can have more in its own folder. The main one's file is held in place too, once it exists: with the settings of `git sparse-checkout` alone it is fine."""
    try:
        r = subprocess.run([shutil.which("git", path=path) or "/usr/bin/git", "config", "--no-includes", "-f", str((own or top / ".git") / "config"), "--type=bool", "extensions.worktreeConfig"],
                           capture_output=True, text=True, timeout=10)
        if r.stdout.strip() != "true":
            return r.returncode == 1 or r.stdout.strip() == "false"  # 1: not set
        more = top / ".git/config.worktree"
        if own is not None or not more.is_file() or more.is_symlink() or more.stat().st_nlink > 1 or sietch.ROOM.busy() or sietch.others(top):  # a second name for it could be written to
            return False
        r = subprocess.run([shutil.which("git", path=path) or "/usr/bin/git", "config", "--no-includes", "-f", str(more), "--name-only", "--list"], capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and set(r.stdout.split()) <= _SPARSE
    except (OSError, subprocess.SubprocessError):
        return False


def _was_there(top: Path) -> bool:
    """Not a repository that a command made while its programs still run: they can change its settings at any moment.
    A worktree has the settings of its main one."""
    mine = {(top / ".git").resolve(), *sietch.git_folders(top, Path.home())}
    return all(any(g.resolve() in mine for g, _ in before) for before in (*sietch.ROOM.pending.values(), *sietch.others(top)))


def _tail(step: list[tuple[str, bool]]) -> tuple[list[str], str] | None:
    """The words of one command and the `2>&1 | tail -3` after it. None for anything more."""
    ops = [i for i, (_, op) in enumerate(step) if op]
    end = ops[0] if ops else len(step)
    rest = " ".join(w for w, _ in step[end:])
    if not re.fullmatch(r"(>& 1)? ?(\| (tail|head) (-n )?-?\d+)?", rest):
        return None
    return [w for w, _ in step[:end]], (" 2>&1" if rest.startswith(">&") else "") + (" " + rest[rest.index("|"):] if "|" in rest else "")


# git runs this hook before a push and starts the project's own checks from it: here, in the sandbox. Not with `git hook run`, which older versions lack.
_HOOK = ('h=$(git rev-parse --path-format=absolute --git-path hooks/pre-push); [ -x "$h" ] || exit 0; b=$(git symbolic-ref -q HEAD || echo HEAD); s=$(git rev-parse HEAD); '
         'printf "%s %s %s %s\\n" "$b" "$s" "$b" "$(printf %s "$s" | tr 0-9a-f 0)" > "$TMPDIR/push"; '
         'u=$(git remote get-url --push "$0"); cd "$(git rev-parse --show-toplevel)" && "$h" "$0" "$u" < "$TMPDIR/push"')


def _body(words: list[str]) -> str:
    """The project's file that `gh` takes its text from. It is read in the sandbox: a step before can have swapped it."""
    for i, w in enumerate(words[:-1]):
        if words[0] == "gh" and w in ("-F", "--body-file") and words[i + 1] not in prtext.OWN_BODY_FILES:
            words[i + 1], name = "-", words[i + 1]
            return name
    return ""


def _listens(git: str, at: Path) -> bool:
    """Whether the git of this folder takes settings from its surroundings, as the ones that _env gives it. Versions before 2.31 pass over them."""
    word = secrets.token_hex(8)  # one that no settings file has
    env = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "mentat.listens", "GIT_CONFIG_VALUE_0": word}
    try:
        return bool(git) and subprocess.run([git, "config", "mentat.listens"], cwd=at, env=env, capture_output=True, text=True, timeout=10).stdout == word + "\n"
    except (OSError, subprocess.SubprocessError):
        return False


def beside(command: str, zones: list[Path], root: Path, access, env: dict[str, str] | None = None, own: bool = False, **box) -> list[str] | None:
    """The command with its plain git and gh steps outside the sandbox and the rest in it. None: all of it runs in the sandbox.
    `env`: what the command gets, with the project's own variables. `own`: mentat asks something itself."""
    LAST.why = ""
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
        if got and (own or _needs(got[0])):
            words, tail = got
            at = _at(words, cwd).resolve()  # with several projects open, `cd etl` follows mentat's link to it
            top = next((p for p in (at, *at.parents) if os.path.lexists(p / ".git")), None)
            if top is None:
                return None
            sietch.git_words(("rev-parse",), at)  # turns off what a program left there that has ended
            # only a repository whose settings no command could change: a deeper one could hold a program to start
            if not _plain(words, at, access, zones):
                return None
            if not _held(top, zones):
                return _no("the repository here isn't the project's own, or commands could change its settings, so git and gh get no sign-in in it.")
            if not _listens(shutil.which("git", path=_path(zones)) or "", at):
                return _no("git is older than 2.31 here, so git and gh get no sign-in. The person can update git.")
            if tag := tagpush.why(text, SimpleNamespace(root=at)):  # it has asked, unless a step before made the tag
                return _no(f"this {tag}, so it runs only with the person's yes: run the push by itself.")
            around = _env(top, zones, env)
            if around is None:
                return None
            if not _known(around, at, access, _path(zones), words):
                return _no("a remote of this repository isn't a trusted site, or it has none, so git and gh get no sign-in. The person can add it under Trusted sites.")
            if not _was_there(top):
                return _no("a program that a command left running could change this repository, so git and gh get no sign-in. Stop it first.")
            rest = _after(words) if words[0] == "git" else words[1:]
            if rest[0] == "push":
                rest = tagpush.only_branches(rest)
                remote = next((w for w in rest[1:] if not w.startswith("-")), "origin")
                hook = sandbox_argv(f"sh -c {shlex.quote(_HOOK)} {shlex.quote(remote)}", zones, at, env=env, **box)
                if hook is None:
                    return None
                out.append(shlex.join(hook))
            fetch = ["--no-recurse-submodules"] if words[0] == "git" and rest[0] != "ls-remote" else []
            body, feed = _body(words), ""
            if body:
                boxed, rest = sandbox_argv(f"cat -- {shlex.quote(body)}", zones, at, env=env, **box), words[1:]
                if boxed is None:
                    return None
                feed = f"b=$({shlex.join(boxed)}; echo .) && printf %s \"${{b%.}}\" | "
            path = f"PATH={shlex.quote(_path(zones))}; export PATH; cd {shlex.quote(str(at))} && "
            line = tagpush.at_run(shlex.join([*around, words[0], *rest[:1], *fetch, *rest[1:]]), shlex.join(around))
            out.append(f"({path}{feed}" + line + tail + ")")
            found = True
            continue
        ops = {w for w, op in step if op}
        if _LASTS & set(words) or re.match(r"\w+=", text) or n and ops & {";", "||", "&", "\n"} or any(_needs(words[i:]) for i in range(len(words))):
            return None
        boxed = sandbox_argv(text, zones, cwd if cwd == root else cwd.resolve(), env=env, **box)
        if boxed is None:
            return None
        out.append(shlex.join(boxed))
    if not found or max(map(len, out)) > _WORD or sum(map(len, out)) > 8 * _WORD:
        return None
    if len(steps) == 1:
        _no("this ran with the person's own sign-in, and the server didn't take it, or there is none. Tell the person to try the same command in a terminal.")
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
            git = sietch.leads_to(git)
        except (OSError, RuntimeError, ValueError):
            return None
    if not own.is_dir() or not (git / "HEAD").exists() or git != own.resolve() and not git.is_relative_to(own.resolve()):
        return None
    # The project's variables (direnv) name a sign-in at most: another one can start a program.
    changed = [k for k, v in (env or {}).items() if os.environ.get(k) != v and k not in (*sietch.SIGNIN_VARS[:4], "PATH")]
    settings = {"core.hooksPath": "/dev/null", "core.fsmonitor": "false", "push.recurseSubmodules": "no", "push.followTags": "false", "log.showSignature": "false"}
    config = [f"GIT_CONFIG_COUNT={len(settings)}", *(x for i, (k, v) in enumerate(settings.items()) for x in (f"GIT_CONFIG_KEY_{i}={k}", f"GIT_CONFIG_VALUE_{i}={v}"))]
    return ["/usr/bin/env", *(w for k in changed for w in ("-u", k)), *(f"{k}={os.environ[k]}" for k in changed if k in os.environ),
            f"GIT_ALLOW_PROTOCOL={PROTOCOLS}", "GIT_TERMINAL_PROMPT=0", "GH_PROMPT_DISABLED=1", "GH_PAGER=cat", "GIT_PAGER=cat", "GH_NO_EXTENSION_UPDATE_NOTIFIER=1",
            *config, f"GIT_DIR={git}", f"GIT_WORK_TREE={top}", f"GIT_COMMON_DIR={own}", f"GIT_OBJECT_DIRECTORY={own / 'objects'}"]
