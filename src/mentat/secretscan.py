"""Secrets in what a git command is about to commit or push (#373). Local, no network, no extra program.

A commit is looked at before it runs: its `git add`s and `-a` are repeated on a copy of the index, with new objects in a
temporary folder, and the added lines are scanned. A push or a new pull request scans every commit no remote has yet,
which also covers mentat's own checkpoints. Findings name the file, line and rule, never the value."""

from __future__ import annotations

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
from dataclasses import dataclass
from pathlib import Path

from .approvals import each_command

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
GENERIC = re.compile(r"""(?i)(?:api_?-?key|token|secret|passw(?:or)?d|credential|private_?-?key|access_?-?key)[\w.-]{0,60}"""
                     r"""["']?\s*(?::|=|:=|=>)\s*["']?([\w.=+/~-]{20,600})["']?(?:[\s,;)}]|$)""")
RANDOM = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|"
                    r"(?=[A-Za-z+=~]*\d+[A-Za-z+=~]+\d)[A-Za-z0-9+=~]{12,}")
STOPWORDS = re.compile(r"(?i)example|placeholder|changeme|dummy|fake|sample|redacted|your[_-]|xxxx|1234567|abcdef|\.\.")
NOT_READ = re.compile(r"(?:^|/)(?:\.gitleaks\.toml|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|uv\.lock|poetry\.lock|"
                      r"Cargo\.lock|go\.sum|composer\.lock|Gemfile\.lock|bun\.lock)$")
ALLOW = "gitleaks:allow"  # at the end of a line, as in gitleaks
LONG_LINE = 5000  # minified code and data: only the rules that name a kind of key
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


def scan_line(text: str) -> tuple[str, str] | None:
    """(rule, value) of the first secret in a line."""
    if ALLOW in text:
        return None
    for name, rx in RULES.items():
        m = rx.search(text)
        if m and not STOPWORDS.search(m[1]) and _entropy(m[1]) > 2.5:
            return name, m[1]
    for m in GENERIC.finditer(text) if len(text) <= LONG_LINE else ():
        value = m[1]
        if RANDOM.search(value) and not STOPWORDS.search(value) and _entropy(value) >= 3.5:
            return "generic-api-key", value
    return None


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


def scan_diff(diff: Iterable[str], root: Path) -> list[Finding]:
    """Secrets on the added lines of a `git diff -U0` or `git log -p -U0`, given line by line."""
    allowed, found = _allowed(root), []
    file, line, commit, key_at = "", 0, "", 0
    in_hunk = False
    for ln in diff:
        if ln.startswith("commit ") and not in_hunk or re.fullmatch(r"commit [0-9a-f]{7,40}", ln):
            commit, in_hunk = ln[7:15], False
        elif ln.startswith("diff --git "):
            in_hunk, file, key_at = False, "", 0
        elif not in_hunk and ln.startswith("+++ "):
            file = ln[4:].rstrip("\t")
            file = "" if file == "/dev/null" else file.strip('"').removeprefix("b/")
        elif m := re.match(r"@@ -\S+ \+(\d+)", ln):
            in_hunk, line, key_at = True, int(m[1]), 0
        elif in_hunk and ln.startswith("+") and file:
            text, hit = ln[1:], None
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
    return list(dict.fromkeys(found))


def _git(cwd: Path, *args: str, env: dict | None = None) -> Iterator[str]:
    """git's output, line by line. Raises OSError when git fails or takes too long."""
    with tempfile.TemporaryFile() as err, subprocess.Popen(
            ["git", "-c", "core.quotePath=false", "-c", "core.fsmonitor=false", *args], cwd=cwd, stdout=subprocess.PIPE,
            stderr=err, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}) as p:
        late = threading.Event()
        timer = threading.Timer(SECONDS, lambda: (late.set(), p.kill()))
        timer.start()
        try:
            for raw in p.stdout or ():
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


DIFF = ("--no-color", "--no-ext-diff", "--no-textconv", "-U0", "--src-prefix=a/", "--dst-prefix=b/")
_ADD_FLAGS = {"-A", "--all", "-u", "--update", "-f", "--force", "--no-ignore-removal"}


def _commands(command: str, deep: int = 2) -> Iterator[list[str]]:
    """The words of each command in a line, also inside `bash -c "..."` and `eval`."""
    for part, _ in each_command(command):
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
            yield from _commands(words[-1], deep - 1)
        else:
            yield words


def git_steps(command: str, root: Path) -> list[tuple[Path, str, list[str]]]:
    """(folder, "add", "commit" or "push", its words) in a command line, following `cd` and `git -C`."""
    cwd, steps = root, []
    for words in _commands(command):
        if words[0] == "cd":
            to = next((w for w in words[1:] if not w.startswith("-")), "")
            if not re.search(r"[$`]", to):   # else unknown: most likely the project's own top folder
                cwd = (cwd / os.path.expanduser(to)).resolve()
        elif words[:3] == ["gh", "pr", "create"]:
            steps.append((cwd, "push", []))
        elif words[0] == "git":
            at, i = cwd, 1
            while i < len(words) and words[i].startswith("-"):
                if words[i] == "-C" and i + 1 < len(words):
                    at = (at / words[i + 1]).resolve()
                i += 2 if words[i] in ("-C", "-c", "--git-dir", "--work-tree") else 1
            if i < len(words) and words[i] in ("add", "commit", "push"):
                steps.append((at, words[i], words[i + 1:]))
    return steps


def _staged(steps: list[tuple[Path, str, list[str]]]) -> Iterator[str]:
    """What the commits in these steps would add, worked out on a copy of the index."""
    at = next(cwd for cwd, sub, _ in steps if sub == "commit")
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
            paths = [w for w in words if not w.startswith("-") and "$" not in w and "`" not in w]
            flags = [w for w in words if w in _ADD_FLAGS]
            if sub == "commit":
                values = {w for opt, w in zip(words, words[1:]) if re.fullmatch(r"-[a-z]*[mFCct]", opt)}
                paths = [w for w in paths if w not in values and (cwd / w).exists()]
                flags = ["-u"] if any(re.fullmatch(r"-[a-z]*a[a-z]*|--all", w) for w in words) else []
                if flags:
                    cwd, paths = top, []
            elif sub != "add":
                continue
            if not paths and not flags:
                continue
            try:
                list(_git(cwd, "add", *flags, "--", *paths, env=env))
            except OSError:
                continue   # git will refuse it the same way when the command runs
        yield from _git(top, "diff", "--cached", *DIFF, env=env)


class PushApart(Exception):
    """The command commits and pushes at once, so the push can't be looked at first."""


def scan_command(command: str, root: Path, home: Path | None = None, inside: list[str] | tuple[str, ...] = ()) -> list[Finding]:
    """The secrets a command would commit or send. Raises OSError when git can't say. git only runs in the project (with
    `home`, a worktree's checkout, and `inside`, the repositories in a folder of projects): another repo's config can name
    programs, and nobody approved the command yet."""
    steps = git_steps(command, root)
    commits, pushes = (any(sub == want for _, sub, _ in steps) for want in ("commit", "push"))
    if not commits and not pushes:
        return []
    ours = {_repo(top) for top in (root, home, *((root / name).resolve() for name in inside)) if top}
    if any(_repo(cwd) not in ours for cwd, _, _ in steps):
        raise OSError("it works in another git project")
    if commits and pushes:
        raise PushApart
    if commits:
        return scan_diff(_staged(steps), root)
    # Every branch and tag: which one goes out is not always in the command.
    return scan_diff(_git(steps[0][0], "log", "-p", "--format=commit %H", *DIFF, "--branches", "--tags", "HEAD", "--not",
                          "--remotes"), root)
