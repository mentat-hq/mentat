"""Secrets in what a git command is about to commit or push (#373). No extra program. Only a push asks its site.

A commit is looked at before it runs: its `git add`s and `-a` are repeated on a copy of the index, with new objects in a
temporary folder, and the added lines are scanned. A push or a new pull request scans every commit the remote isn't known to have,
which also covers mentat's own checkpoints. Findings name the file, line and rule, never the value."""

from __future__ import annotations

import contextlib
import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from . import sietch
from .approvals import _HEREDOC, each_command

# Rule names as in gitleaks, so one name means the same in scripts/secret-scan.sh and in .gitleaks.toml.
RULES = {name: re.compile(rx) for name, rx in {
    "aws-access-token": r"\b((?:AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16})\b",
    "github-pat": r"\b(gh[pousr]_[0-9A-Za-z]{36})\b",
    "github-fine-grained-pat": r"\b(github_pat_\w{82})\b",
    "gitlab-pat": r"\b(glpat-[\w-]{20,})",
    "slack-token": r"\b(xox[abeoprs]-[\w-]{20,})",
    "slack-webhook-url": r"(hooks\.slack\.com/(?:services|workflows|triggers)/[\w+/]{43,56})",
    "stripe-access-token": r"\b((?:sk|rk)_(?:live|prod)_[0-9A-Za-z]{10,99})\b",
    "gcp-api-key": r"\b(AIza[\w-]{35})",
    "anthropic-api-key": r"\b(sk-ant-(?:api|admin|oat)\d\d-[\w-]{80,})",
    "openai-api-key": r"\b(sk-[\w-]{20,}T3BlbkFJ[\w-]{20,})",
    "huggingface-access-token": r"\b(hf_[A-Za-z]{34})\b",
    "npm-access-token": r"\b(npm_[0-9A-Za-z]{36})\b",
    "pypi-upload-token": r"(pypi-AgEIcHlwaS5vcmc[\w-]{50,})",
    "sendgrid-api-token": r"\b(SG\.[\w-]{22}\.[\w-]{43})",
    "jwt": r"\b(ey[\w-]{17,}\.ey[\w/-]{17,}\.[\w/-]{10,})",
    "docker-pat": r"\b(dckr_pat_[\w-]{27})",
}.items()}
PRIVATE_KEY = re.compile(r"-----BEGIN[ A-Z0-9]{0,40}PRIVATE KEY(?: BLOCK)?-----(.*)")
KEY_BODY = re.compile(r"""[\s"'+]*(?![0-9a-fA-F]+\W*$)[A-Za-z0-9+/=]{40,}(?:\\n)?[\s"',;+\\]*""")
# password = "...", API_KEY=..., "client_secret": "...": only a long, random-looking value counts, so not a path, a
# setting's name or a class: one piece of it is a UUID, or has 12 characters with digits in two places.
GENERIC = re.compile(r"""(?i)(?:api_?-?key|token|secret|passw(?:or)?d|credential|private_?-?key|access_?-?key)[\w.-]{0,60}+"""
                     r"""["']?\s*+(?::|=|:=|=>)\s*+["']?([\w.=+/~-]{20,600}+)["']?(?:[\s,;)}]|$)""")
RANDOM = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|"
                    r"(?=[A-Za-z+=~]*\d+[A-Za-z+=~]+\d)[A-Za-z0-9+=~]{12,}")
STOPWORDS = re.compile(r"(?i)example|placeholder|changeme|dummy|fake|sample|redacted|your[_-]|xxxx|1234567|abcdef|\.\.")
NOT_READ = re.compile(r"(?:^|/)(?:\.gitleaks\.toml|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|uv\.lock|poetry\.lock|"
                      r"Cargo\.lock|go\.sum|composer\.lock|Gemfile\.lock|bun\.lock)$")
ALLOW = "gitleaks:allow"  # at the end of a line, as in gitleaks
KEY_LINES = 4     # a private key's body starts at most this many lines below its header
SECONDS = 30


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    rule: str
    commit: str = ""

    def __str__(self) -> str:
        return f"{self.file}:{self.line} ({self.rule}" + (f", commit {self.commit})" if self.commit else ")")


def _entropy(text: str) -> float:
    return -sum(n / len(text) * math.log2(n / len(text)) for n in (text.count(c) for c in set(text)))


def scan_line(text: str, marks: bool = True) -> tuple[str, str] | None:
    """(rule, value) of the first secret in a line. `marks`: one with ALLOW is fine, as in a repository's files."""
    if marks and ALLOW in text:
        return None
    for name, rx in RULES.items():
        m = rx.search(text)
        if m and not STOPWORDS.search(m[1]) and _entropy(m[1]) > 2.5:
            return name, m[1]
    for m in GENERIC.finditer(text):
        value = m[1]
        if RANDOM.search(value) and not STOPWORDS.search(value) and _entropy(value) >= 3.5:
            return "generic-api-key", value
    return None


def is_config(p: Path) -> bool:
    """Whether p is a .gitleaks.toml (or what one links to): changing it can turn off secret scanning."""
    try:
        real = p.resolve()
    except (OSError, RuntimeError):
        real = p
    if ".gitleaks.toml" in (p.name.lower(), real.name.lower()):
        return True
    for d in real.parents:
        g = d / ".gitleaks.toml"
        try:
            if g.is_symlink() and g.resolve() == real:
                return True
        except (OSError, RuntimeError):
            continue
    return False


def _allowed(root: Path):
    """The project's .gitleaks.toml allowlists: a function (file, value) -> bool."""
    try:
        conf = tomllib.loads((root / ".gitleaks.toml").read_text())
        rows = [(a, [re.compile(x) for x in a.get("paths", [])], [re.compile(x) for x in a.get("regexes", [])])
                for a in [*conf.get("allowlists", []), conf.get("allowlist", {})]]
    except (OSError, ValueError, re.error, AttributeError, TypeError):
        return lambda file, value: False

    def allowed(file: str, value: str) -> bool:
        for a, paths, regexes in rows:
            hits = [any(p.search(file) for p in paths)] * bool(paths) + [any(r.search(value) for r in regexes)] * bool(regexes)
            if hits and (all(hits) if str(a.get("condition", "OR")).upper() == "AND" else any(hits)):
                return True
        return False
    return allowed


def scan_diff(diff: Iterable[str], root: Path, found: list[Finding] | None = None) -> list[Finding]:
    """Secrets on the added lines of a `git diff -U0` or `git log -p -c -U0`, given line by line. `found` also has them when
    git stops halfway."""
    allowed, found = _allowed(root), [] if found is None else found
    file, line, commit, key_at, cols = "", 0, "", 0, 1
    in_hunk = False
    for ln in diff:
        if ln.startswith("commit ") and not in_hunk or re.fullmatch(r"commit [0-9a-f]{7,40}", ln):
            commit, in_hunk = ln[7:15], False
        elif ln.startswith(("diff --git ", "diff --combined ", "diff --cc ")):
            in_hunk, file, key_at = False, "", 0
        elif not in_hunk and ln.startswith("+++ "):
            file = ln[4:].rstrip("\t")
            file = "" if file == "/dev/null" else file.strip('"').removeprefix("b/")
        elif m := re.match(r"(@+)@ (?:-\S+ )+\+(\d+)", ln):
            in_hunk, cols, line, key_at = True, len(m[1]), int(m[2]), 0
        elif in_hunk and file:
            if "\x00" in ln:  # real binary file shown because of --text
                file = ""
            elif ln[:cols] == "+" * cols:
                text, hit = ln[cols:], None
                if line > key_at + KEY_LINES:
                    key_at = 0
                if key_at and KEY_BODY.fullmatch(text):
                    hit, key_at = ("private-key", text, key_at), 0
                elif not NOT_READ.search(file):
                    if (k := PRIVATE_KEY.search(text)) and ALLOW not in text:
                        key_at = line
                        if re.search(r"[A-Za-z0-9+/=]{40,}", k[1]):
                            hit, key_at = ("private-key", text, line), 0
                    elif s := scan_line(text):
                        hit = (*s, line)
                if hit and not allowed(file, hit[1]):
                    found.append(Finding(file, hit[2], hit[0], commit))
                line += 1
            elif len(ln) >= cols and not (set(ln[:cols]) - {"+", " "}):
                line += 1
    return list(dict.fromkeys(found))


def _git(cwd: Path, *args: str, env: dict | None = None) -> Iterator[str]:
    """git's output, line by line. Raises OSError when git fails or takes too long."""
    with tempfile.TemporaryFile() as err, subprocess.Popen(
            sietch.git_words(("-c", "core.quotePath=false", "-c", "core.fsmonitor=false", *args), cwd, Path(env["GIT_INDEX_FILE"]).parent if env else None), cwd=cwd, stdout=subprocess.PIPE,
            stderr=err, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}) as p:
        late = threading.Event()
        timer = threading.Timer(SECONDS, lambda: (late.set(), p.kill()))
        timer.start()
        try:
            skip = False
            for raw in p.stdout or ():
                if skip:
                    if not raw.startswith((b"diff --git ", b"diff --combined ", b"diff --cc ", b"commit ")) or b"\x00" in raw:
                        continue
                    skip = False
                elif b"\x00" in raw:  # skip decoding the rest of a binary file under --text
                    skip = True
                    yield "\x00"
                    continue
                yield raw.decode(errors="replace").rstrip("\n")
            p.wait()
        finally:
            timer.cancel()
            p.kill()
        if late.is_set():
            raise OSError("the change is too large to scan")
        if p.returncode:
            err.seek(0)
            raise OSError(err.read(200).decode(errors="replace").strip())


def _repo(folder: Path) -> Path | None:
    """The top of the git project a folder is in, without asking git."""
    return next((d for d in (folder, *folder.parents) if (d / ".git").exists()), None)


def _store(repo: Path) -> Path:
    """The .git folder that holds a project's commits: one for all of its worktrees."""
    at = repo / ".git"
    if at.is_file():
        at = (repo / at.read_text().removeprefix("gitdir:").strip()).resolve()
    return at.parent.parent if at.parent.name == "worktrees" else at


DIFF = ("--no-color", "--no-ext-diff", "--no-textconv", "--text", "-U0", "--src-prefix=a/", "--dst-prefix=b/")
_ADD_FLAGS = {"-A", "--all", "-u", "--update", "-f", "--force", "--no-ignore-removal"}
_REDIRECT = re.compile(r"\d*&?[<>]+&?")
_MARKS = re.compile(_HEREDOC.pattern + r"|\\.|\$\(|[()'\"#\n]", re.S | re.M)


def _marked(command: str) -> str:
    """The command with the words '(' and ')' where each (...) and $(...) begins and ends: a `cd` holds until there."""
    quote, before = "", []

    def mark(m: re.Match) -> str:
        nonlocal quote
        t = m[0]
        if quote in ("'", "#"):
            if t[-1] == ("'" if quote == "'" else "\n"):
                quote = ""
        elif t == '"':
            quote = "" if quote else t
        elif t == "$(" or t == "(" and not quote:
            before.append(quote)
            quote = ""
            return t + "'(';"
        elif t == ")" and not quote and before:
            quote = before.pop()
            return ";')')"
        elif not quote and (t == "'" or t == "#" and not command[m.start() - 1:m.start()].strip()):
            quote = t
        return t
    return _MARKS.sub(mark, command) if "(" in command else command


def _commands(command: str, deep: int = 2) -> Iterator[list[str]]:
    """The words of each command in a line, also inside `bash -c "..."` and `eval`. ["("] and [")"] stand around what runs
    in a shell of its own."""
    for part, _ in each_command(_marked(command)):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        while words and (re.fullmatch(r"\w+=.*", words[0]) or words[0] == "sudo"):
            words = words[1:]
        if not words:
            continue
        words[0] = os.path.basename(words[0])
        if deep and words[0] in ("bash", "sh", "zsh", "eval") and len(words) > 1:
            if words[0] == "eval":
                yield from _commands(" ".join(words[1:]), deep - 1)
                continue
            yield ["("]
            yield from _commands(next((w for opt, w in zip(words, words[1:]) if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", opt)), ""), deep - 1)
            yield [")"]
        else:
            yield words


_HERE = re.compile(r"(?:\$\(|`)\s*(pwd|git rev-parse --show-toplevel)\s*(?:2>\s*/dev/null\s*)?[)`]")


def _typed(word: str, cwd: Path, old: Path) -> str:
    """A folder in a command, with what is known filled in: $PWD, $OLDPWD, `~`, and the project's top as `${PWD:top}`. Any
    other variable or `$(...)` keeps its `$` and can be every open project: see _places."""
    word = re.sub(r"\$(?:\{(OLD)?PWD(:top)?\}|(OLD)?PWD\b)", lambda m: str(
        _repo(cwd.resolve()) or cwd if m[2] else old if m[1] or m[3] else cwd), word)
    return os.path.expanduser(re.sub(r"\$\((?:.*\)|.*)|`(?:.*`|.*)", "$", word, flags=re.S))


def _cd(at: Path, to: str, physical: bool) -> Path:
    """Where `cd` leads: `..` drops the last name as typed, also one that is a link. bash tries the real folder next."""
    path = at / to
    named = Path(os.path.normpath(path))
    return path.resolve() if physical or not os.path.isdir(named) and os.path.isdir(path) else named


_DOES = ("add", "commit", "push", "init", "clone")


def git_steps(command: str, root: Path) -> list[tuple[Path, str, list[str]]]:
    """(real folder, what git does: one of _DOES, its words) in a command line, following `cd`, `pushd` and git's options."""
    cwd, old, dirs, outer, steps = root, root, [], [], []
    command = _HERE.sub(lambda m: "${PWD}" if m[1] == "pwd" else "${PWD:top}", command)
    for words in _commands(command):
        if words[0] == "(":
            outer.append((cwd, old, dirs[:]))
        elif words[0] == ")" and outer:
            cwd, old, dirs = outer.pop()
        elif words[0] in ("cd", "pushd", "popd"):
            to = next((w for w in words[1:] if w == "-" or w[:1] not in "-+"), "")
            if words[0] == "popd" or words[0] == "pushd" and not to:
                new = dirs.pop() if dirs else cwd
            else:
                new = old if to == "-" else _cd(cwd, _typed(to or "~", cwd, old), "-P" in words)
            if words[0] == "pushd":
                dirs.append(cwd)
            cwd, old = new, cwd
        elif words[:3] == ["gh", "pr", "create"]:
            steps.append((cwd.resolve(), "push", []))
        elif words[:3] == ["gh", "repo", "clone"]:
            steps.append((cwd.resolve(), "clone", []))
        elif words[0] == "git":
            at, store, i = cwd.resolve(), "", 1
            while i < len(words) and words[i].startswith("-"):
                opt, same_word, value = words[i].partition("=")
                if not same_word and opt in ("-C", "-c", "--git-dir", "--work-tree"):
                    i += 1
                    value = words[i] if i < len(words) else ""
                if opt == "-C":   # the system follows it, so `..` is the real folder's parent
                    at = (at / _typed(value, cwd, old)).resolve()
                elif opt == "--git-dir":
                    store = value
                i += 1
            if store:
                top = (at / _typed(store, cwd, old)).resolve()
                top = top.parent if top.name == ".git" else top
                at = at if at.is_relative_to(top) else top
            if i < len(words) and words[i] in _DOES:
                steps.append((at, words[i], words[i + 1:]))
    return steps


def _places(folder: Path, root: Path, projects: dict[str, Path]) -> list[Path]:
    """The folders a step may run in: one, unless the line alone doesn't say, as in a loop over `$p`. Then the nearest one
    that is there, and the projects named in the path or, after a `$`, all of them."""
    if os.path.isdir(folder):
        return [folder]
    parts = folder.parts
    var = next((i for i, part in enumerate(parts) if "$" in part), None)
    near = Path(*(part for part in parts if "$" not in part)).resolve()
    near = next(d for d in (near, *near.parents) if os.path.isdir(d))
    named = [top for name, top in projects.items() if name in parts[var or 0:]]
    if not named and (var is not None or near == root):
        named = list(projects.values())
    return [near] * (near != root or not named) + [top for top in named if not near.is_relative_to(top)]


def _staged(steps: list[tuple[Path, str, list[str]]], at: Path, unseen: list[list[str]],
            missed: list[str]) -> Iterator[str]:
    """What the commits in these steps, all in the project `at`, would add, worked out on a copy of the index. `unseen`
    gets the words of each `git add` of something that isn't there now or that only the shell can name, `missed` what
    git said when it ran out of time: the rest is still looked at."""
    top = Path(next(_git(at, "rev-parse", "--show-toplevel")))
    index = at / next(_git(at, "rev-parse", "--git-path", "index"))
    objects = (at / next(_git(at, "rev-parse", "--git-path", "objects"))).resolve()
    with tempfile.TemporaryDirectory(prefix="mentat-scan-") as tmp:
        env = {"GIT_INDEX_FILE": f"{tmp}/index", "GIT_OBJECT_DIRECTORY": f"{tmp}/objects",
               "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(objects)}
        os.mkdir(f"{tmp}/objects")
        if index.is_file():
            shutil.copyfile(index, f"{tmp}/index")
        for cwd, sub, words in steps:
            if sub == "add":   # without `2>&1` and `> log`
                args = [w for prev, w in zip(["", *words], words) if not (_REDIRECT.match(w) or _REDIRECT.fullmatch(prev))]
            else:
                args = words
            unknown = [w for w in args if "$" in w or "`" in w]
            paths = [w for w in args if not w.startswith("-") and w not in unknown]
            flags = [w for w in args if w in _ADD_FLAGS]
            if sub == "commit":
                values = {w for opt, w in zip(words, words[1:]) if re.fullmatch(r"-[a-z]*[mFCct]", opt)}
                paths = [w for w in paths if w not in values and (cwd / w).exists()]
                flags = ["-u"] if any(re.fullmatch(r"-[a-z]*a[a-z]*|--all", w) for w in words) else []
                if flags:
                    cwd, paths = top, []
            elif sub != "add":
                continue
            elif unknown:
                unseen.append(words)
            if not paths and not flags:
                continue
            try:
                list(_git(cwd, "add", *flags, "--", *paths, env=env))
            except OSError as e:
                if "too large" in str(e):
                    missed.append(str(e))
                    Path(f"{tmp}/index.lock").unlink(missing_ok=True)   # git was stopped, and the next one needs the index
                # What is there and refused, such as an ignored file, git refuses too when the command runs.
                elif sub == "add" and not unknown and not all(os.path.lexists(cwd / w) for w in paths):
                    unseen.append(words)
        yield from _git(top, "diff", "--cached", *DIFF, env=env)


def scan_commit(at: Path) -> list[Finding]:
    """The secrets that the last commit there added. Raises OSError when git can't say."""
    return scan_diff(_git(at, "diff", *DIFF, "HEAD~1", "HEAD"), at)


class PushApart(Exception):
    """The command commits and pushes at once, so the push can't be looked at first."""


class PartlyScanned(OSError):
    """No secret in what was scanned, but a part of the command could not be."""


def _named(file: str, repo: Path, tops: list[tuple[str, Path]]) -> str:
    """A file as mentat names it: in a folder of projects, with its project in front."""
    for name, top in tops:
        if (repo / file).is_relative_to(top):
            return (name / (repo / file).relative_to(top)).as_posix()
    return f"{repo.name}/{file}" if tops else file


def _push_words(words: list[str]) -> tuple[str, list[str]]:
    """The remote that a `git push` names, and what of this repository it sends by name."""
    plain: list[str] = []
    gone = False
    args, remote = iter(w for p, w in zip(["", *words], words) if not (_REDIRECT.match(w) or _REDIRECT.fullmatch(p))), ""
    for w in args:
        if w == "--":
            plain += args
            break
        if w.startswith("--repo="):
            remote = w.split("=", 1)[1]
        elif w in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
            val = next(args, "")
            remote = val if w == "--repo" else remote
        elif w in ("-d", "--delete") or w.startswith("--no-d"):
            gone = not w.startswith("--no")
        elif not w.startswith("-"):
            plain.append(w)
    if gone:   # takes branches away there and sends nothing
        return plain[0] if plain else remote, []
    return plain[0] if plain else remote, ["--all"] * ("--mirror" in words) + [x for w in plain[1:] if (x := w.lstrip("+").split(":")[0]) and x != "tag"]


def _sent(repo: Path, names: list[str], command: str, pushing) -> list[str]:
    """What `git log` has to read for these names. All there is when only the shell or a setting can say what goes out."""
    plain = re.sub(r"['\"\\]", "", command)
    every = ["--exclude=refs/stash", "--all"]
    # Taken back and set aside commits too, when the command itself speaks of them.
    if other := re.search(r"stash|reflog|_HEAD\b|@\{|\binclude(if)?\.|--config-env|GIT_CONFIG", plain, re.I):
        every = ["--all", "--reflog"]
    ids = [*re.findall(r"\b[0-9a-f]{7,40}\b", plain), *(["ORIG_HEAD", "FETCH_HEAD"] if other else [])]
    every += [sha for x in dict.fromkeys(ids) if (sha := pushing._git(repo, "rev-parse", "-q", "--verify", x + "^{commit}"))]
    if re.search(r"\bremote\.\S+\.(push|mirror)\b|\binclude(if)?\.|--config-env|GIT_CONFIG", plain, re.I):
        return every
    if not names:   # the settings only count without a name in the command
        kept = [ln.partition(" ") for ln in pushing._git(repo, "config", "--get-regexp", r"^remote\..*\.(push|mirror)$").splitlines()]
        names = [x for key, _, val in kept for x in ["--all" if key.endswith(".mirror") else val.lstrip("+").split(":")[0]] if x and x[0] != "^"]
    out = []
    for x in names:
        if x == "--all" or "$" in x or "`" in x:
            return every
        if not x.startswith("-"):
            sha = f"--glob={x}" if "*" in x else pushing._git(repo, "rev-parse", "-q", "--verify", x + "^{commit}")
            if not sha:
                return every
            out.append(sha)
    return out


def _named_remote(repo: Path, remote: str, pushing) -> str:
    """The name of the remote whose address this is, else the same."""
    names = pushing._git(repo, "remote").splitlines()
    if remote in names or not remote:
        return remote
    try:
        place = pushing.sites._remote(remote)
    except ValueError:
        place = ""
    for name in names:
        at, ways = pushing._ways(repo, name)
        if any(remote in way for way in ways) or place and at == place:
            return name
    return remote


def _remote_tips(repo: Path, remote: str, access_root: Path, pushing) -> tuple[tuple[str, ...] | None, str]:
    """Commit tips `remote` really has that exist in `repo`, or (None, reason) when mentat can't ask it. With a reason beside
    the tips, it also has some that aren't here yet."""
    from .access import Access
    try:
        if not remote:
            branch = pushing._git(repo, "symbolic-ref", "-q", "HEAD").removeprefix("refs/heads/")
            remote = (pushing._git(repo, "for-each-ref", "--format=%(push:remotename)", f"refs/heads/{branch}") if branch else pushing._git(repo, "config", "--get", "remote.pushDefault")) or "origin"
        place, ways = pushing._ways(repo, remote := _named_remote(repo, remote, pushing))
        ways = ways if ways[0] else [[remote], [remote]]  # a path, as it stands in the command
        if place:
            shas = list(pushing._site(repo, remote, place, seconds=10, access=Access(access_root))[0].values())
        elif (len(ways[0]) == 1 and ways[0] == ways[1] and ("://" not in (u := ways[0][0]) and ":" not in u or u.startswith("file://"))
              and (at := (repo / re.sub(r"^file://(?:localhost)?(?=/)", "", u)).resolve())
              and (at / "HEAD").is_file() and (at / "objects").is_dir() and not at.is_relative_to(repo.resolve()) and not at.is_relative_to(_store(repo).resolve())):
            shas = subprocess.run(["git", *pushing._TRUE, *sietch._QUIET, "--git-dir", str(at), "for-each-ref", "--format=%(objectname)", "refs/heads"], capture_output=True, text=True, errors="replace", timeout=10, check=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none", "GIT_TERMINAL_PROMPT": "0"}).stdout.split()
        else:
            return None, f"couldn't check {remote[:40]}"
        out = pushing._git(repo, "cat-file", "--batch-check=%(objecttype) %(objectname)", given="\n".join(dict.fromkeys(shas)) + "\n") if shas else ""
        here = tuple(ln.split()[1] for ln in out.splitlines() if ln.startswith("commit "))
        return here[:pushing.MOST], "" if len(here) == len(set(shas)) else f"{remote[:40]} has newer commits: `git fetch` first for a full check"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return None, f"couldn't check {(remote or 'remote')[:40]}: {e}"


def scan_command(command: str, root: Path, home: Path | None = None, inside: list[str] | tuple[str, ...] = ()) -> list[Finding]:
    """The secrets a command would commit or send, in every project it does so in, each by its own .gitleaks.toml. Raises
    OSError when git can't say, PartlyScanned when that holds for a part. git only runs in the project (with `home`, a
    worktree's checkout, and `inside`, the repositories in a folder of projects): another repo's config can name programs,
    and nobody approved the command yet."""
    every = git_steps(command, root)
    steps = [step for step in every if step[1] not in ("init", "clone")]
    if all(sub == "add" for _, sub, _ in steps):
        return []
    tops = [(name, (base / name).resolve()) for base in (root, home) if base for name in inside]
    projects = dict(tops[:len(inside)])
    ours = {_repo(top) for top in (root, home, *(top for _, top in tops)) if top}   # None: root is in no repository
    work: dict[Path | None, list[tuple[Path, str, list[str]]]] = {}
    places = [_places(folder, root, projects) for folder, _, _ in steps]
    # A folder that isn't there, in a command that makes a project, is that project, not the one around it. After `pushd` it
    # can be either: sh doesn't know that word and stays.
    makes = len(every) > len(steps) and "pushd" not in command
    new = [makes and not os.path.isdir(folder) and "$" not in str(folder) for folder, _, _ in steps]
    missed = ["it works in a project that isn't there yet"] * any(n and sub != "add" for n, (_, sub, _) in zip(new, steps))
    stores: dict[str, set[Path | None]] = {"add": set(), "commit": set(), "push": set()}
    for (_, sub, words), ats, n in zip(steps, places, new):
        for at in [*ats, root] if n else ats:   # when a new one can't be made, `cd` stays where it was
            if (repo := _repo(at)) in ours:
                stores[sub].add(repo and _store(repo))
            if not n:
                work.setdefault(repo, []).append((at, sub, words))
    # A push in one project can go before or after a commit in another: only commits it could send matter.
    if stores["commit"] & stores["push"]:
        raise PushApart
    does = {repo: {sub for _, sub, _ in todo} for repo, todo in work.items() if any(sub != "add" for _, sub, _ in todo)}
    known = [repo for repo in does if repo and repo in ours]
    found, scanned, unseen = [], 0, []
    missed += [f"it works {'in another' if repo else 'outside a'} git project" for repo in does if repo not in known]
    for repo in known:
        # Every branch and tag: which one goes out is not always in the command.
        if "commit" in does[repo]:
            scans = [_staged(work[repo], repo, unseen, missed)]
        else:
            from . import pushing  # late: pushing imports this module
            scans, every = [], []
            for remote, *sent in dict.fromkeys((at, *names) for _, sub, w in work[repo] if sub == "push" for at, names in [_push_words(w)]):
                sent = _sent(repo, sent, command, pushing)
                every += sent
                tips, why = _remote_tips(repo, remote, home or root, pushing)
                missed += [why] * (tips is None)
                noted = ["--not", "--remotes"]  # what the repository notes about its remotes: a command can write that
                # The noted ones alone are quick to look through. All that the site isn't known to have can take too long.
                for has in [noted] if tips is None else [["--not", *tips]] if tips and not why else [noted, ["--not", *tips] if tips else []]:
                    scans.append(_git(repo, *pushing._TRUE, "log", "-p", "-c", "--format=commit %H", *DIFF, "--branches", "--tags", "HEAD", *sent, *has))
        got: list[Finding] = []
        for diff in scans:
            try:
                scan_diff(diff, repo, got)
                scanned += 1
            except OSError as e:
                missed.append(str(e))
        if got and "commit" not in does[repo] and tips is not None and len(others := pushing._git(repo, "remote").splitlines()) > 1:
            # Old commits of the project that a fork was made of are out already, when that site says so.
            out = [*tips, *(sha for name in others for sha in _remote_tips(repo, name, home or root, pushing)[0] or ())]
            with contextlib.suppress(OSError):
                got = scan_diff(_git(repo, *pushing._TRUE, "log", "-p", "-c", "--format=commit %H", *DIFF, "--branches", "--tags", "HEAD", *every, *(["--not", *out] if out else [])), repo)
        found += [replace(f, file=_named(f.file, repo, tops)) for f in got]
    # With nothing else in the command that could make the file, or lead elsewhere, git won't find it either.
    plain = all(os.path.isdir(folder) for folder, _, _ in steps) and len(steps) == sum(1 for _ in _commands(command))
    for (_, _, words), ats in zip(steps, places):
        if len(ats) == sum(w is words for w in unseen) and not (plain and not re.search("[$`{~]", " ".join(words))):
            missed.append("what a `git add` in it takes isn't known yet")
    if missed and not found:
        raise (PartlyScanned if scanned else OSError)(", ".join(dict.fromkeys(missed)))
    return list(dict.fromkeys(found))
