"""A push that sends a tag asks every time, in every mode: in many repositories a new tag publishes a release.

The words say it for `--tags` or `refs/tags/v1` (approvals._PUSH_OVERWRITES). Here is what only the repository knows: a pushed
name that is a tag there, or settings that send tags with a bare `git push`."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import sietch
from .cmdrules import GIT
from .main_guard import Guard

WHY = "pushes a tag, which can publish a release"
UNREAD = "pushes a name that can't be read here, which may be a tag"
_NO = {"false", "no", "off", "0"}
_VERSION = re.compile(r"v?\d+\.\d[\w.+-]*|v\d+")
_SETS = re.compile(r"(?i)\bfollowtags\b(?!\s*=?\s*(?:false|no|off|0)\b)|\bremote\.[^\s=]+\.(?:push|mirror)\b|\bbranch\.[^\s=]+\.merge\b|\bGIT_CONFIG(?!_COUNT\b)")
_SETTINGS = r"^(push\.followtags|remote\..*\.(push|mirror)|branch\..*\.merge)$"
# How the current branch is written out: as HEAD, a push of it.
_BRANCH = re.compile(r"\$\(\s*git\s+(?:branch\s+--show-current|rev-parse\s+--abbrev-ref\s+(?:HEAD|@)|symbolic-ref\s+(?:-q\s+)?--short\s+(?:-q\s+)?HEAD)\s*\)")


def _git(*args: str, cwd: Path) -> tuple[int, str]:
    try:
        r = subprocess.run(sietch.git_words(args, cwd), cwd=cwd, capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        return -1, str(e)
    return r.returncode, r.stdout.strip()


class _Tags(Guard):
    """Follows the folders of a command as the guard for main does, and looks at its pushes."""

    def __init__(self, root: Path):
        super().__init__(root, _git)
        self.made: set[str] = set()  # by a `git tag` earlier in the command

    def _command(self, words: list[str], depth: int) -> str:
        first = self._values(words[0])[:1] if "$" in words[0] else words[:1]
        words = [*first, *words[1:]]
        if "xargs" in words and {"push", "send-pack"} & {*words}:
            return UNREAD
        if Path(words[0]).name in ("read", "mapfile", "readarray", "printf") or words[:2] == ["while", "read"]:
            self.vars |= {w: ["$?"] for w in words[1:] if re.fullmatch(r"\w+", w)}  # from a file or a program
        elif words[0] in (".", "source"):
            self.vars = {name: ["$?"] for name in self.vars}
        self.vars |= {w.partition("+=")[0]: ["$?"] for w in words if re.match(r"\w+\+=", w)}
        inside = [w[w.index("$(") + 2:w.rindex(")")] for w in words if re.search(r"\$\([\s\S]*\)", w)] + [x for w in words for x in w.split("`")[1::2]]
        for inner in inside if depth < 2 else ():
            here = self.here
            if bad := self.check(inner, depth + 1):
                return bad
            self.here = here
        for i in [i for i, w in enumerate(words) if i and Path(w).name == "git"][:5]:  # after env, setsid, `uv run` or any other program that starts it
            if (bad := self._git_command(words[i + 1:], [])):
                return bad
        return super()._command(words, depth)

    def _git_command(self, words: list[str], opts: list[str]) -> str:
        if "tag" in words:
            self.made |= {v for w in words[words.index("tag") + 1:] if not w.startswith("-") for v in self._values(w)}
        return super()._git_command(["push" if {"push", "send-pack"} & {w, *(self._values(w) if w.startswith("$") else ())} else w for w in words], opts)

    def _judge(self, sub: str, rest: list[str], opts: list[str], at: Path) -> str:
        if sub != "push":
            return ""
        refs = dict.fromkeys(v for w in rest if not w.startswith("-") for v in self._values(w))
        if len(refs) > 40:  # each one asks git, and nobody reads that many on a card
            return UNREAD
        for ref in refs:
            if why := self._sends(ref, opts, at):
                return why
        code, out = self.git(*opts, "config", "--get-regexp", _SETTINGS, cwd=at)
        if code not in (0, 1, 128):  # 1: none is set, 128: no repository
            return UNREAD
        for key, value in (ln.partition(" ")[::2] for ln in out.splitlines()) if code == 0 else ():
            if key.endswith(".merge"):
                sends = value.startswith("refs/tags/")  # push.default=upstream sends the branch there
            elif key.endswith(".push"):
                sends = self._sends(value, opts, at)  # also for a branch that is named
            else:
                sends = value.lower() not in _NO and (key != "push.followtags" or "--no-follow-tags" not in rest)
            if sends:
                return WHY
        return ""

    def _is(self, kind: str, name: str, opts: list[str], at: Path) -> bool | None:
        code, _ = self.git(*opts, "show-ref", "--verify", "--quiet", f"refs/{kind}/{name}", cwd=at)
        return True if code == 0 else False if code in (1, 128) else None  # 128: no repository, or a name that none can have

    def _sends(self, ref: str, opts: list[str], at: Path) -> str:
        """Why one `from:to` of a push sends a tag, or may do so."""
        ref = ref.lstrip("+")
        if re.search(r"[$`?\[\]{}\\]", ref):  # the shell puts in what it finds
            return UNREAD
        for name in ref.split(":", 1):
            if name.startswith(("refs/tags/", "tags/")) or "*" in name and not name.startswith(("refs/heads/", "refs/notes/")) or name in self.made:
                return WHY
            if name and not name.startswith("refs/"):
                if (tag := self._is("tags", name, opts, at)) is None:
                    return UNREAD
                if tag or _VERSION.fullmatch(name) and not self._is("heads", name, opts, at):
                    return WHY
        return ""


def why(command: str, access) -> str:
    """Why this command's push must ask, or ''."""
    bare = re.sub(r"[\\'\"]", "", command)
    if "git" not in bare or not re.search(r"\b(?:push|send-pack)\b", bare):
        return ""
    if access is None:  # on another computer: no repository to look into
        return WHY if re.search(GIT + rf"\s+push\s[^\n;&|]*\s(?:{_VERSION.pattern})(?=\s|$)", bare) else ""
    if _SETS.search(bare):
        return WHY
    command = _BRANCH.sub("HEAD", command)
    folders = dict.fromkeys(Path(p) for p in (getattr(access, "runs_in", None), access.root) if p)
    return next((bad for at in folders if (bad := _Tags(at).check(command))), "")


HEAD = "refs/heads/mentat-the-branch-that-is-checked-out"


def only_branches(rest: list[str]) -> list[str]:
    """The words of a plain push with each name as the branch it stands for: a tag that a step before it makes under that name
    isn't sent. HEAD alone becomes `HEAD` above, for at_run()."""
    out, seen = [], 0
    for w in rest:
        if not w.startswith("-") and w != "push":
            seen += 1
            if seen > 1:
                start, there, to = w.partition(":")
                if not there:
                    w = HEAD if start in ("HEAD", "@") else start if start.startswith("refs/") else f"refs/heads/{start}"
                elif not to.startswith("refs/"):
                    w = f"{start}:refs/heads/{to}"
        out.append(w)
    return out


def at_run(line: str, around: str) -> str:
    """The shell line of that push, which asks git for the checked out branch once the steps before it are done."""
    return line.replace(HEAD, f'"$({around} git symbolic-ref -q HEAD | grep ^refs/heads/ || echo refs/heads/no-branch-is-checked-out)"')
