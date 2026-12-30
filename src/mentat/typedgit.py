"""`git fetch` and `git pull`, typed in the page's terminal. The shell there is in the sandbox and has no sign-in (sietch.py), so the
wrapper `guard/git` asks here, and only the download runs outside.

It never runs in the project's repository, where a program of the sandbox can write: it goes into a new, empty one of mentat's own, from
the address that the remote had before the shell started. So no hook, setting, submodule or filter of the project counts in it.
Then the sandbox gets that copy, and git takes the commits over and merges them in there. Any program in the sandbox can ask
for this: all that it gets is what the project's trusted sites have in the project's own repository anyway."""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from . import approvals, pushing, sietch, signin, sites
from .access import Access
from .workspace import command_env

SECONDS = 1800
_OWN: list[str] = []  # mentat's folder for downloads. The sandbox can't write there
_NAME = re.compile(r"\w[\w.-]{0,99}", re.ASCII)
_REF = re.compile(r"(pull|merge-requests|changes)(/\d+){1,3}(/head|/merge)?", re.ASCII)  # what a site has besides branches and tags
_SHOWN = re.compile(r"(remote: )?(Enumerating|Counting|Compressing|Receiving|Resolving) [a-z]+: [\w ,.%()/|]+", re.ASCII)
_PERSONS = re.compile(r"(core\.sshcommand|ssh\.variant|(credential|http|url)\..+)", re.DOTALL)
# git's own list of what the project has would come from a git that reads the project's settings
_SET = {"core.hooksPath": "/dev/null", "core.fsmonitor": "false", "core.alternateRefsCommand": "true", "fetch.recurseSubmodules": "false", "fetch.writeCommitGraph": "false",
        "gc.auto": "0", "maintenance.auto": "false"}


def _settings(at: Path, *which: str) -> list[tuple[str, str, str]]:
    """git's settings there with where each is from. Only before the shell starts: later a program can write some."""
    r = subprocess.run(["git", "config", "--show-scope", "--includes", "-z", *which, "--list"], cwd=at, env=command_env(), capture_output=True, text=True, errors="replace", timeout=10)
    words = r.stdout.split("\0")
    return [(scope, *kv.partition("\n")[::2]) for scope, kv in zip(words[::2], words[1::2])]


class Project:
    """What counts of one of the open folders, as it was before the shell started."""

    def __init__(self, at: Path):
        self.at, self.was = at, pushing.mark(at)
        found = _settings(at) if self.was else []
        self.remotes = {k[7:-4]: v for scope, k, v in reversed(found) if scope == "local" and k.startswith("remote.") and k.endswith(".url")}
        # a sign-in can depend on the folder (includeIf), and the download runs in another one
        self.persons = [(k, v) for scope, k, v in found if scope in ("system", "global") and _PERSONS.fullmatch(k)]


class Door:
    """Where the wrapper asks: a socket in the sandbox's own folder. One download at a time."""

    def __init__(self, folders: list[Path]):
        self.projects = {f.resolve(): Project(f) for f in folders}
        self.at = os.path.join(approvals._sandbox_tmp(), f"git-{secrets.token_hex(4)}")
        self._gave: list[str] = []
        self._socket = socket.socket(socket.AF_UNIX)
        folder = os.open(os.path.dirname(self.at), os.O_PATH)
        try:
            self._socket.bind(f"/proc/self/fd/{folder}/{os.path.basename(self.at)}")  # a socket's own name has at most 107 characters
            self._socket.listen(8)
        except OSError:
            self._socket.close()
            raise
        finally:
            os.close(folder)
        threading.Thread(target=self._serve, daemon=True, name="mentat typed git").start()

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self._socket.shutdown(socket.SHUT_RDWR)  # else accept() goes on
        self._socket.close()
        for at in (self.at, *self._gave):  # the wrapper takes a copy away, unless it was killed
            shutil.rmtree(at, True) if os.path.isdir(at) else Path(at).unlink(missing_ok=True)

    def _serve(self) -> None:
        while True:
            try:
                asks, _ = self._socket.accept()
            except OSError:
                return
            with asks, contextlib.suppress(OSError):
                asks.settimeout(5)
                try:
                    self._answer(asks)
                except Refused as e:
                    _tell(asks, no=str(e))
                except ValueError as e:
                    _tell(asks, failed=str(e))
                except Exception:  # noqa: BLE001 - someone waits for a word
                    _tell(asks, failed="something went wrong in mentat")

    def _answer(self, asks: socket.socket) -> None:
        text = b""
        while not text.endswith(b"\n") and len(text) < 20_000 and (more := asks.recv(4096)):
            text += more
        m = json.loads(text)
        folder, names, refs = m["folder"], m["remotes"], m["refs"]
        project = self.projects.get(Path(str(folder)))
        if not project or not project.was or pushing.mark(project.at) != project.was:
            raise Refused(f"mentat signs in only for the open project's own repository. For others {pushing.OWN}")
        if not names or len(names) > 20 or len(refs) > 20 or not all(isinstance(r, str) and _REF.fullmatch(r) for r in refs):
            raise Refused(pushing.OWN)
        for name in names:
            if not isinstance(name, str) or not _NAME.fullmatch(name) or name not in project.remotes:
                raise Refused("mentat didn't know this remote when the shell started. Open a new one")
        top = Path(tempfile.mkdtemp(dir=approvals._own_folder(_OWN)))
        try:
            for name in names:
                _download(project, project.remotes[name], top / name, refs, m["tags"] is True, asks)
            into = os.path.join(approvals._sandbox_tmp(), f"got-{secrets.token_hex(8)}")
            os.rename(top, into)  # from here on the sandbox can write to it, and no git outside looks at it
            self._gave.append(into)
            _tell(asks, got=into)
        finally:
            shutil.rmtree(top, True)


class Refused(ValueError):
    """Not for mentat: git tries it in the sandbox, as it does without mentat."""


def _tell(asks: socket.socket, **what: str) -> None:
    asks.sendall(json.dumps(what).encode() + b"\n")


def _download(project: Project, address: str, into: Path, refs: list[str], tags: bool, asks: socket.socket) -> None:
    has = dict.fromkeys(pushing._git(project.at, "for-each-ref", f"--count={pushing.MOST}", "--sort=-committerdate", "--format=%(objectname)", "refs/heads", "refs/remotes").split())
    kind = "sha256" if pushing._git(project.at, "rev-parse", "--show-object-format") == "sha256" else "sha1"
    env = command_env()
    config = [*project.persons, *_SET.items()]
    env |= {"PATH": signin._path([project.at]), "GIT_ALLOW_PROTOCOL": signin.PROTOCOLS, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_CONFIG_COUNT": str(len(config))}
    env |= {f"GIT_CONFIG_{part}_{i}": x for i, kv in enumerate(config) for part, x in zip(("KEY", "VALUE"), kv)}

    def git(*words: str, given: str = "") -> str:
        r = subprocess.run(["git", *words], cwd=into, env=env, input=given, capture_output=True, text=True, errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""

    into.mkdir()
    git("init", "-q", "--bare", "--template=", f"--object-format={kind}", "--initial-branch=not-known", ".")
    git("config", "uploadpack.hideRefs", "refs/have")
    if not git("rev-parse", "--is-bare-repository"):
        raise ValueError("git is too old here")
    place = ""
    with contextlib.suppress(ValueError):
        place = "" if address.startswith("-") else sites._remote(git("ls-remote", "--get-url", address))
    if not place:
        raise Refused(f"this remote is no repository on a site: {pushing.OWN}")
    if not sites.trusts(Access(project.at), "https://" + place, git=True):
        raise Refused(f"{place} isn't one of this project's trusted sites (Settings, Security)")
    # What the project has isn't loaded again. Its files are only read, and the names of its commits
    (into / "objects/info").mkdir(exist_ok=True)
    (into / "objects/info/alternates").write_text(f"{project.at.resolve() / '.git/objects'}\n")
    with contextlib.suppress(OSError):
        (into / "shallow").write_text("".join(f"{x}\n" for x in sietch._small(project.at / ".git/shallow").split() if re.fullmatch(r"[0-9a-f]{40,64}", x)))
    git("update-ref", "--stdin", given="".join(f"create refs/have/{i} {x}\n" for i, x in enumerate(has) if re.fullmatch(r"[0-9a-f]{40,64}", x)))
    specs = ["heads/*", *(["tags/*"] if tags else []), *refs]
    _tell(asks, say=f"mentat: asking {place}\n")
    code, err = _run(["git", "fetch", "--progress", "--no-write-fetch-head", "--no-recurse-submodules", address, *(f"+refs/{x}:refs/{x}" for x in specs)], into, env, asks)
    if code:
        raise ValueError(f"{place} doesn't have that" if "find remote ref" in err else pushing._why(err, place, "", hook=False))


def _run(argv: list[str], at: Path, env: dict[str, str], asks: socket.socket) -> tuple[int, str]:
    """It ends with the one who asks, as after Ctrl+C. Of what it says only the progress goes on."""
    proc = subprocess.Popen(argv, cwd=at, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
    err, line, until = "", "", time.monotonic() + SECONDS
    try:
        while True:
            ready = select.select([proc.stderr, asks], [], [], 1)[0]
            if asks in ready:
                raise OSError("nobody waits for it")
            if time.monotonic() > until:
                raise ValueError(f"it took longer than {SECONDS // 60} minutes")
            if proc.stderr in ready:
                if not (data := os.read(proc.stderr.fileno(), 65536)):
                    return proc.wait(10), err
                *whole, line = re.split(r"(?<=[\r\n])", line + data.decode(errors="replace"))
                for text in whole:
                    if _SHOWN.fullmatch(text.strip()):
                        _tell(asks, say=text)
                    else:
                        err = (err + text)[-20_000:]
                line = line[-2000:]
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)  # its ssh too
        proc.wait()
        proc.stderr.close()
