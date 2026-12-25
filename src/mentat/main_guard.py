"""No commits or merges on main and no push to it, in whichever repository a shell command runs its git in.

mentat's own folder may be no repository itself and hold several, so every git command is judged where it runs: after
`cd`, `git -C`, `( ... )`, a loop or `bash -c`. Where the text doesn't say which folder, each project it could be counts.
It reads text only: a script or a git alias that does it is not seen, GitHub's branch protection is."""
from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path

from . import links
from .approvals import _GIT_TAKES_VALUE, _HEREDOC, _SHELL_KEYWORDS, _tokenize

WRITES = ("commit", "merge", "cherry-pick", "revert", "am")
WHY = ("main only changes through a pull request: commit on a branch (git switch -c mentat/<topic>), "
       "push the branch, and open a PR for review")
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
_WRAPPERS = {"timeout", "sudo", "nice", "xargs", "stdbuf"}  # they run the command that follows
_PWD = re.compile(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`")
_TOP = re.compile(r"\$\(\s*git rev-parse --show-toplevel\s*\)|`\s*git rev-parse --show-toplevel\s*`")
_VAR = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
_OPS = re.compile(r"&?[<>]+[&|]?|&&|\|\||\|&|.", re.S)
_NEW_BRANCH = re.compile(r"-[a-zA-Z]*[bBcC]$|--(?:create|force-create|orphan)$")


class Guard:
    def __init__(self, root: Path, git: Callable[..., tuple[int, str]], home: Path | None = None):
        self.root, self.git = root.resolve(), git   # git(*args, cwd=folder) -> (exit code, output)
        self.own = (self.root, (home or root).resolve(), *links.of(self.root).values(), *links.of(home or root).values())
        self.here = [self.root]                     # the folders the next command may run in
        self.back = [self.root]                     # for `cd -`
        self.pushed: list[list[Path]] = []          # for popd
        self.vars: dict[str, list[str]] = {}        # NAME=value and `for NAME in ...`
        self.moved: dict[str, str] = {}             # repository: the branch an earlier command switched it to
        self.known: dict[tuple, tuple[str, str, set[str]] | None] = {}

    def check(self, command: str, depth: int = 0) -> str:
        """What is wrong with the command, or ''."""
        command = _TOP.sub("${GIT_TOP_}", _PWD.sub("${PWD}", _HEREDOC.sub(r"\1", command)))
        try:
            tokens = _tokenize(command)
        except ValueError:  # a quote left open: read it line by line, as plain words
            tokens = [t for seg in re.split(r"&&|\|\||[;|\n]", command) for t in [*((w, False) for w in seg.split()), (";", True)]]
        outer: list[tuple[list[Path], list[str]]] = []  # for each open (: where it was, and the words before a $(
        words: list[str] = []
        skip = False  # the word after > or < is a file
        for text, is_op in [*tokens, ("\n", True)]:
            if not is_op:
                words += [] if skip else [text]
                skip = False
                continue
            for op in _OPS.findall(text):
                if skip := bool(set(op) & set("<>")):
                    continue
                if op == "(" and words and words[-1].endswith("$"):  # git push $(git remote) main: one command
                    outer.append((self.here, words))
                    words = []
                    continue
                before = self.here
                if words and (bad := self._command(words, depth)):
                    return bad
                words = []
                if op in ("&", "|", "|&"):  # that command ran beside this shell: its cd doesn't count
                    self.here = before
                elif op == "(":
                    outer.append((self.here, []))
                elif op == ")" and outer:
                    self.here, words = outer.pop()
        return ""

    def _command(self, words: list[str], depth: int) -> str:
        opts: list[str] = []
        while words and (words[0] in _SHELL_KEYWORDS or words[0] in ("command", "builtin", "exec", "nohup", "export", "env")
                         or re.match(r"\w+=", words[0])):
            word, *words = words
            name, is_set, value = word.partition("=")
            if name == "GIT_DIR":
                opts = [f"--git-dir={value}"]
            elif is_set:
                self.vars[name] = self._values(value)
        if not words:
            return ""
        prog, rest = Path(words[0]).name, words[1:]
        if prog in _WRAPPERS and "git" in rest:
            prog, rest = "git", rest[rest.index("git") + 1:]
        if prog == "for" and rest[1:2] == ["in"]:
            self.vars[rest[0]] = [v for w in rest[2:] for v in self._values(w)]
        elif prog in ("cd", "pushd"):
            to = next((w for w in rest if w == "-" or not w.startswith("-")), "~")
            if prog == "pushd":
                self.pushed.append(self.here)
            self.here, self.back = self._go(self.here, to), self.here
        elif prog == "popd" and self.pushed:
            self.here = self.pushed.pop()
        elif prog == "git":
            return self._git_command(rest, opts)
        elif prog == "eval" and depth < 2:
            return self.check(" ".join(rest), depth + 1)
        elif depth < 2 and (at := next((i for i, w in enumerate(words) if Path(w).name in _SHELLS), None)) is not None:
            c = next((i for i, w in enumerate(words) if i > at and re.fullmatch(r"-\w*c", w)), len(words))
            here = self.here
            bad = self.check(" ".join(words[c + 1:c + 2]), depth + 1)
            self.here = here
            return bad
        return ""

    def _values(self, word: str) -> list[str]:
        """The word with its known variables written out, once per value. An unknown one stays as $NAME."""
        out = [word]
        for m in _VAR.finditer(word):
            name = m[1] or m[2]
            if name == "PWD":  # the command's folder; mentat's own PWD may be another
                known = [str(p) for p in self.here]
            elif name == "GIT_TOP_":
                known = [top for p in self.here for code, top in [self.git("rev-parse", "--show-toplevel", cwd=p)] if code == 0]
            else:
                known = self.vars.get(name) or ([os.environ[name]] if name in os.environ and name != "OLDPWD" else [])
            out = [w.replace(m[0], v) for w in out for v in known or [m[0]]][:20]
        return out

    def _go(self, start: list[Path], to: str) -> list[Path]:
        """Where `cd to` leads from each folder. A folder that isn't there leaves it where it was, as the shell does."""
        if to == "-":
            return self.back
        out: list[Path] = []
        for word in self._values(to):
            if re.search(r"[$`*?{]", word):  # can't tell: the folder itself, or any project in it
                out += [p for at in {*start, self.root} for p in (at, *(g.parent for g in sorted(at.glob("*/.git"))[:30]))]
                continue
            for at in start:
                try:
                    there = (at / os.path.expanduser(word)).resolve()
                    out.append(there if there.is_dir() else at)
                except (OSError, ValueError):  # a name too long, or with a null byte
                    out.append(at)
        return list(dict.fromkeys(out)) or start

    def _git_command(self, words: list[str], opts: list[str]) -> str:
        where = self.here
        while words and words[0].startswith("-"):
            opt, *words = words
            if opt == "-C" and words:
                where = self._go(where, words[0])
            elif opt == "--git-dir" and words:
                opts = [f"{opt}={words[0]}"]
            elif opt.startswith("--git-dir="):
                opts = [opt]
            if opt in _GIT_TAKES_VALUE:
                words = words[1:]
        if not words or words[0] not in (*WRITES, "checkout", "switch", "pull", "push"):
            return ""
        opts = [self._values(o)[0] for o in opts]
        bad = next((bad for at in where if (bad := self._judge(words[0], words[1:], opts, at))), "")
        return bad and bad + (" The command doesn't say which folder it runs in: name it." if len(where) > 1 else "")

    def _repo(self, opts: list[str], at: Path) -> tuple[str, str, set[str]] | None:
        """(git folder, branch, the branches to protect) of the repository at a folder. None: none, or no commit yet."""
        key = (at, *opts)
        if key not in self.known:
            code, out = self.git(*opts, "rev-parse", "--absolute-git-dir", "--abbrev-ref", "HEAD", cwd=at)
            if code != 0 or "\n" not in out:
                self.known[key] = self._repo([], at) if opts else None
            elif not any(at == p or p in at.parents for p in self.own) and not self.git(*opts, "remote", cwd=at)[1]:
                self.known[key] = (*out.split("\n", 1), set())  # a scratch repository elsewhere: nothing to open a PR on
            else:
                _, head = self.git(*opts, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=at)
                main = {head.split("/", 1)[1]} if head.startswith("origin/") else set()
                self.known[key] = (*out.split("\n", 1), {"main", "master"} | main)
        return self.known[key]

    def _judge(self, sub: str, rest: list[str], opts: list[str], at: Path) -> str:
        args = [v for w in rest if not w.startswith("-") for v in self._values(w)]
        to = {r.lstrip("+").split(":")[-1].removeprefix("refs/heads/") for r in args[1:]} if sub == "push" else set()
        folder = "" if at == self.root else f" in {at}"
        no_push = f"NOT RUN: pushing to main{folder} is not allowed (it is protected). Nothing happened. {WHY}."
        repo = self._repo(opts, at)
        if repo is None:  # a push that names main still counts: the repository may be made earlier in the command
            return no_push if to & {"main", "master"} and self.git("rev-parse", "--git-dir", cwd=at)[0] != 0 else ""
        name, on, protected = repo
        on = self.moved.get(name, on)
        if sub in ("checkout", "switch"):
            new = any(_NEW_BRANCH.match(w) for w in rest)
            if args and "--" not in rest and (new or len(args) == 1 and not os.path.lexists(at / args[0][:200])):
                self.moved[name] = args[0]  # else it puts files back
        elif sub in WRITES and on in protected:
            return f"NOT RUN: `git {sub}` on {on}{folder}. Nothing happened. {WHY}."
        elif sub == "pull" and on in protected and "--no-ff" in rest:
            return f"NOT RUN: `git pull --no-ff` on {on}{folder} makes a merge commit. Use `git pull --ff-only`."
        elif sub == "push":
            current = not to or to & {"@", "HEAD"} or any(re.search(r"[$`]", t) for t in to)
            if to & protected or (current and on in protected):
                return no_push
        return ""
