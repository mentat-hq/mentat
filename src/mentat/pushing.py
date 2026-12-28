"""The push button of the page's terminal. The shell there has no sign-in (sietch.py), so mentat sends the commits itself, as it
does for its own `git push` (signin.py): plain, to the project's trusted sites, and only after the person's yes to `text`.
Nothing in the sandbox can start one. A program there can move branches meanwhile, so the yes is for one commit, and only the
opened folder's own repository counts, as it was before the shell started."""
from __future__ import annotations

import os
import re
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from . import secretscan, sietch, signin, sites, tagpush
from .access import Access
from .workspace import command_env

SECONDS = 180
OWN = "try it in your own terminal"


@dataclass(frozen=True)
class Push:
    at: Path
    remote: str
    branch: str
    sha: str
    place: str
    text: str
    calm: bool  # not to the branch that others build on

    @property
    def command(self) -> str:
        return f"git push {self.remote} {self.sha}:refs/heads/{self.branch}"


def mark(folder: Path) -> tuple:
    """Which repository is in the folder, to know it again. () for none, or for a worktree or submodule."""
    git = folder / ".git"
    try:
        return () if git.is_symlink() or not git.is_dir() else tuple((s.st_dev, s.st_ino) for s in (folder.stat(), git.stat()))
    except OSError:
        return ()


def _git(at: Path, *args: str) -> str:
    try:
        r = subprocess.run(sietch.git_words(args, at), cwd=at, capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError("git doesn't answer here") from e
    return r.stdout.strip() if r.returncode == 0 else ""


def look(at: Path, was: tuple) -> Push:
    """What a push from the project's folder `at` would send, and where. ValueError: why there is none."""
    if not was or mark(at) != was:
        raise ValueError("this button is for the repository of the project that is open")
    branch, sha = _git(at, "symbolic-ref", "-q", "HEAD").removeprefix("refs/heads/"), _git(at, "rev-parse", "-q", "--verify", "HEAD^{commit}")
    if not branch or not sha:
        raise ValueError("no branch is checked out" if sha else "there is no commit yet")
    if not re.fullmatch(r"\w[\w./+@#-]{0,199}", branch, re.ASCII):
        raise ValueError(f"the branch's name has a sign in it that mentat doesn't pass on: {OWN}")
    remote = _git(at, "for-each-ref", "--format=%(push:remotename)", f"refs/heads/{branch}") or "origin"
    addresses = _git(at, "remote", "get-url", "--push", "--all", remote).splitlines() if re.fullmatch(r"\w[\w.-]*", remote, re.ASCII) else []
    try:
        place = sites._remote(addresses[0]) if len(addresses) == 1 else ""
    except ValueError:
        place = ""
    if not place:
        raise ValueError("this branch has no single place on a site to push to")
    there = _git(at, "rev-parse", "-q", "--verify", f"refs/remotes/{remote}/{branch}")
    n = int(_git(at, "rev-list", "--count", sha, "--not", there or f"--remotes={remote}") or 0)
    if there and not n:
        raise ValueError(f"{place} already has every commit of {branch}")
    text = (f"Push {n} commit{'' if n == 1 else 's'} to {place}, {'branch' if there else 'as the new branch'} {branch}?" if n else
            f"Push the new branch {branch} to {place}? It has no new commits.")
    usual = _git(at, "symbolic-ref", "-q", f"refs/remotes/{remote}/HEAD").removeprefix(f"refs/remotes/{remote}/")
    push = Push(at, remote, branch, sha, place, text, branch not in ("main", "master", usual))
    _words(push)  # no question about a push that can't be
    return push


def _words(p: Push) -> tuple[list[str], dict[str, str]]:
    """What runs, once nothing speaks against it."""
    access, env = Access(p.at), command_env()
    if not sites.trusts(access, "https://" + p.place, git=True):
        raise ValueError(f"{p.place} isn't one of this project's trusted sites (Settings, Security)")
    if tag := tagpush.why(p.command, SimpleNamespace(root=p.at)):
        raise ValueError(f"this {tag}: {OWN}")
    try:
        found = secretscan.scan_diff(secretscan._git(p.at, "log", "-p", "--format=commit %H", *secretscan.DIFF, p.sha, "--not", "--remotes"), p.at)
    except OSError:
        raise ValueError(f"the commits couldn't be looked through for secrets: {OWN}") from None
    if found:
        raise ValueError(f"a secret is in these commits: {found[0]}")
    if (argv := signin.beside(p.command, [p.at], p.at, access, env)) is None:
        why = signin.why()
        raise ValueError("git is older than 2.31 here" if "2.31" in why else "another remote of this repository isn't a trusted site (Settings, Security)" if "trusted site" in why else
                         f"mentat gives no sign-in to a repository with these settings: {OWN}")
    return argv, env


def send(p: Push, was: tuple) -> str:
    """Sends it. A sentence for the person, ValueError: why not."""
    if not was or mark(p.at) != was:
        raise ValueError("another repository is in the project's folder now")
    argv, env = _words(p)
    proc = subprocess.Popen(argv, cwd=p.at, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    try:
        out = proc.communicate(timeout=SECONDS)[0]
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)  # git and its ssh too, else they finish it later
        proc.communicate()
        raise ValueError(f"it took longer than {SECONDS // 60} minutes") from None
    if proc.returncode:
        raise ValueError(next((said.format(p=p, own=OWN) for rx, said in _SAYS.items() if re.search(rx, out)), f"git stopped with an error: {OWN} to see it"))
    return f"Pushed to {p.place}, branch {p.branch}."


# Only sentences of mentat's own: a project's check before a push can print anything.
_SAYS = {r"\((?:non-fast-forward|fetch first)\)": "{p.place} has commits that you don't have. Pull them in your own terminal first",
         r"(?i)protected branch": "{p.place} protects the branch {p.branch}",
         r"\[remote rejected\]": "{p.place} refused it: {own} to see why",
         r"(?i)permission denied|authentication failed|could not read (?:username|password)|host key verification": "{p.place} didn't take your sign-in: {own}",
         r"(?i)could not resolve|connection (?:refused|timed out)|network is unreachable": "{p.place} can't be reached",
         r"(?m)\A(?![\s\S]*^(?:fatal|error): )": "the project's own check before a push stopped it: {own} to see why"}
