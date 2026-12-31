"""The push button of the page's terminal. The shell there has no sign-in (sietch.py), so mentat sends the commits itself, as it
does for its own `git push` (signin.py): plain, to the project's trusted sites, and only after the person's yes to `text`.
Nothing in the sandbox can start one. A program there can move branches meanwhile, so the yes is for one commit, and only the
opened folder's own repository counts, as it was before the shell started."""
from __future__ import annotations

import os
import re
import signal
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from . import secretscan, sietch, signin, sites, tagpush
from .access import Access
from .workspace import command_env

SECONDS = 180
ASKS = 30    # seconds for what the site has
MOST = 500   # commits of the site that are named to git: with fewer it only looks through more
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
    base: tuple[str, ...]  # the site has these commits, so what comes before them isn't looked through

    @property
    def command(self) -> str:
        return f"git push {self.remote} {self.sha}:refs/heads/{self.branch}"


class NoSite(ValueError):
    """The push goes to no site, such as to a folder."""


class Nothing(ValueError):
    """Everything is there already."""


def mark(folder: Path) -> tuple:
    """Which repository is in the folder, to know it again. () for none, or for a worktree or submodule."""
    git = folder / ".git"
    try:
        return () if git.is_symlink() or not git.is_dir() else tuple((s.st_dev, s.st_ino) for s in (folder.stat(), git.stat()))
    except OSError:
        return ()


# A program in the sandbox could write these, and git would show other commits than the ones that it sends
_TRUE = ("-c", "core.useReplaceRefs=false", "-c", "core.commitGraph=false")


def _git(at: Path, *args: str, given: str | None = None) -> str:
    """`given`: what it reads. Then it has to work."""
    try:
        r = subprocess.run(sietch.git_words((*_TRUE, *args), at), cwd=at, input=given or "", capture_output=True, text=True, errors="replace", timeout=10 if given is None else SECONDS)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError("git doesn't answer here") from e
    if r.returncode and given is not None:
        raise ValueError(f"git can't compare the commits here: {OWN}")
    return r.stdout.strip() if r.returncode == 0 else ""


def _site(at: Path, remote: str, place: str, seconds: float = ASKS, access: Access | None = None) -> tuple[dict[str, str], str]:
    """The site's branches with their commits, and the one that others build on. Asked there, since what the repository notes about
    it (refs/remotes) can be written in the sandbox."""
    access, env = access or Access(at), command_env()
    if not sites.trusts(access, "https://" + place, git=True):
        raise ValueError(f"{place} isn't one of this project's trusted sites (Settings, Security)")
    code, out, err = _run(_signed(f"git ls-remote --symref {remote} HEAD 'refs/heads/*'", at, access, env, own=True), at, env, seconds)
    if code:
        raise ValueError(_why(err, place, "", hook=False))
    rows = [ln.split("\t") for ln in out.splitlines() if ln.count("\t") == 1]
    return ({ref.removeprefix("refs/heads/"): sha for sha, ref in rows if ref.startswith("refs/heads/") and re.fullmatch(r"[0-9a-f]{40,64}", sha)},
            next((x.removeprefix("ref: refs/heads/") for x, ref in rows if ref == "HEAD" and x.startswith("ref: ")), ""))


def _new(at: Path, sha: str, has: Iterable[str]) -> tuple[int, tuple[str, ...]]:
    """How many commits of `sha` aren't in those that the site `has`, and where theirs begin."""
    lines = _git(at, "rev-list", "--boundary", "--ignore-missing", sha, "--stdin", given="".join(f"^{x}\n" for x in has)).split()
    n = sum(ln[0] != "-" for ln in lines)
    return n, tuple(ln[1:] for ln in lines if ln[0] == "-")[:MOST] if n else (sha,)


def _ways(at: Path, remote: str) -> tuple[str, list[list[str]]]:
    ways = [_git(at, "remote", "get-url", *way, "--all", remote).splitlines() for way in (["--push"], [])] if re.fullmatch(r"\w[\w.-]*", remote, re.ASCII) else [[], []]
    try:
        places = {sites._remote(a) for way in ways for a in way}  # one that is asked elsewhere than it is pushed to can't be compared
        return (places.pop() if len(places) == len(ways[0]) == 1 else ""), ways
    except ValueError:
        return "", ways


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
    place, _ = _ways(at, remote)
    if not place:
        raise NoSite("this branch has no single place on a site to push to")
    theirs, usual = _site(at, remote, place)
    there = theirs.get(branch, "")
    n, base = _new(at, sha, theirs.values())
    if there and _git(at, "cat-file", "-t", there) == "commit":
        n = _new(at, sha, [there])[0]
        if not n:
            raise (Nothing if there == sha else ValueError)(f"{place} already has every commit of {branch}")
    elif there and not n:
        raise ValueError(_BEHIND.format(place=place))
    text = (f"Push {n} commit{'' if n == 1 else 's'} to {place}, {'branch' if there else 'as the new branch'} {branch}?" if n else
            f"Push the new branch {branch} to {place}? It has no new commits.")
    push = Push(at, remote, branch, sha, place, text, branch not in ("main", "master", usual), base)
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
        found = secretscan.scan_diff(secretscan._git(p.at, *_TRUE, "log", "-p", "-c", "--format=commit %H", *secretscan.DIFF, p.sha, "--not", *p.base), p.at)
    except OSError:
        raise ValueError(f"the commits couldn't be looked through for secrets: {OWN}") from None
    if found:
        raise ValueError(f"a secret is in these commits: {found[0]}")
    return _signed(p.command, p.at, access, env), env


def _signed(command: str, at: Path, access: Access, env: dict[str, str], own: bool = False) -> list[str]:
    """What runs this git command with the person's sign-in, beside the sandbox."""
    if (argv := signin.beside(command, [at], at, access, env, own=own)) is None:
        why = signin.why()
        raise ValueError("git is older than 2.31 here" if "2.31" in why else "another remote of this repository isn't a trusted site (Settings, Security)" if "trusted site" in why else
                         f"mentat gives no sign-in to a repository with these settings: {OWN}")
    return argv


def _run(argv: list[str], at: Path, env: dict[str, str], seconds: float) -> tuple[int, str, str]:
    proc = subprocess.Popen(argv, cwd=at, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    try:
        out, err = proc.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)  # git and its ssh too, else they finish it later
        proc.communicate()
        raise ValueError(f"it took longer than {seconds:.0f} seconds") from None
    return proc.returncode, out, err


def send(p: Push, was: tuple) -> str:
    """Sends it. A sentence for the person, ValueError: why not."""
    if not was or mark(p.at) != was:
        raise ValueError("another repository is in the project's folder now")
    argv, env = _words(p)
    code, out, err = _run(argv, p.at, env, SECONDS)
    if code:
        raise ValueError(_why(f"{out}\n{err}", p.place, p.branch))
    return f"Pushed to {p.place}, branch {p.branch}."


def _why(out: str, place: str, branch: str, hook: bool = True) -> str:
    said = next((said for rx, said in _SAYS.items() if re.search(rx, out)), "")
    return (said if said and (hook or said != _HOOK) else "git stopped with an error: {own} to see it").format(place=place, branch=branch, own=OWN)


# Only sentences of mentat's own: a project's check before a push can print anything.
_BEHIND = "{place} has commits that you don't have. Run git pull first"
_HOOK = "the project's own check before a push stopped it: {own} to see why"
_SAYS = {r"\((?:non-fast-forward|fetch first)\)": _BEHIND,
         r"(?i)protected branch": "{place} protects the branch {branch}",
         r"\[remote rejected\]": "{place} refused it: {own} to see why",
         r"(?i)permission denied|authentication failed|could not read (?:username|password)|host key verification": "{place} didn't take your sign-in: {own}",
         r"(?i)could not resolve|connection (?:refused|timed out)|network is unreachable": "{place} can't be reached",
         r"(?m)\A(?![\s\S]*^(?:fatal|error): )": _HOOK}
