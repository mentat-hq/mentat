"""`git fetch`, `git pull` and `git push`, typed in the page's terminal. The shell there is in the sandbox and has no sign-in (sietch.py), so the
wrapper `guard/git` asks here, and only the download runs outside.

It never runs in the project's repository, where a program of the sandbox can write: it goes into a new, empty one of mentat's own, from
the address that the remote had before the shell started. So no hook, setting, submodule or filter of the project counts in it.
Then the sandbox gets that copy, and git takes the commits over and merges them in there. Any program in the sandbox can ask
for this: all that it gets is what the project's trusted sites have in the project's own repository anyway.

A push goes the way of the push button (pushing.py): the page asks the person, and mentat itself looks up what goes where."""
from __future__ import annotations

import collections
import contextlib
import json
import os
import re
import secrets
import select
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from . import approvals, ghcard, pushing, sietch, signin, sites, typedgh
from .access import Access
from .workspace import command_env

SECONDS = 1800
_OWN: list[str] = []  # mentat's folder for downloads. The sandbox can't write there
_NAME = re.compile(r"\w[\w.-]{0,99}", re.ASCII)
_SHOWN = re.compile(r"(remote: )?(Enumerating|Counting|Compressing|Receiving|Resolving) [a-z]+: [\w ,.%()/|]+", re.ASCII)
_PERSONS = re.compile(r"(core\.sshcommand|ssh\.variant|(credential|http|url)\..+)", re.DOTALL)
# git's own list of what the project has would come from a git that reads the project's settings
_SET = {"core.hooksPath": "/dev/null", "core.fsmonitor": "false", "core.alternateRefsCommand": "true", "fetch.recurseSubmodules": "false", "fetch.writeCommitGraph": "false",
        "gc.auto": "0", "maintenance.auto": "false", "core.commitGraph": "false", "core.multiPackIndex": "false"}


def _settings(at: Path | str) -> list[tuple[str, str, str]]:
    """git's settings there with where each is from. Only before the shell starts: later a program can write some."""
    r = subprocess.run(["git", "config", "--show-scope", "--includes", "-z", "--list"], cwd=at, env=command_env(), capture_output=True, text=True, errors="replace", timeout=10)
    words = r.stdout.split("\0")
    return [(scope, *kv.partition("\n")[::2]) for scope, kv in zip(words[::2], words[1::2]) if "\n" in kv]


class Project:
    """What counts of one of the open folders, as it was before the shell started."""

    def __init__(self, at: Path):
        self.at, self.was = at, pushing.mark(at)
        found = _settings(at) if self.was else []
        self.remotes = {k[7:-4]: v for scope, k, v in reversed(found) if scope == "local" and k.startswith("remote.") and k.endswith(".url")}
        self.specs = {name: [v.lstrip("+").partition(":")[0] for scope, k, v in found if scope == "local" and k == f"remote.{name}.fetch"] for name in self.remotes}
        # a sign-in can depend on the folder (includeIf), and the download runs in another one, where the rest counts anyway
        usual = _settings(approvals._own_folder(_OWN)) if self.was else []
        self.place = self._place({k[7:-12]: v for scope, k, v in found if scope == "local" and k.startswith("remote.") and k.endswith(".gh-resolved")})
        self.persons = [(k, v) for scope, k, v in found if scope in ("system", "global") and _PERSONS.fullmatch(k) and (scope, k, v) not in usual]

    def _place(self, chosen: dict[str, str]) -> str:
        """The repository that gh takes for the project's: the one that the person chose with it, else as it picks among the remotes."""
        name = next((x for x in (*chosen, "upstream", "github", "origin", *self.remotes) if x in self.remotes), "")
        address = self.remotes.get(name, "")
        if not address or address.startswith("-"):
            return ""
        with contextlib.suppress(ValueError, OSError, subprocess.SubprocessError):
            r = subprocess.run(["git", "ls-remote", "--get-url", address], cwd=approvals._own_folder(_OWN), env=command_env(), capture_output=True, text=True, errors="replace", timeout=10)
            place, other = sites._remote(r.stdout.strip()), chosen.get(name, "base")
            return place if other == "base" else sites._remote("https://" + place.partition("/")[0] + "/" + other)
        return ""


class Door:
    """Where the wrapper asks: a socket in the sandbox's own folder. One download at a time."""

    def __init__(self, folders: list[Path], push: Callable[[Path, int, Callable[[], bool]], str], change: Callable | None = None):
        """`push`: asks the person and pushes from this folder, for this process group and as long as someone waits for it. What to say then, ValueError: why not.
        `change`: the same for a gh command (ghcard.py). It gets what makes the card and what then runs it."""
        self._push, self._change = push, change
        self.projects = {f.resolve(): Project(f) for f in folders}
        self.at = os.path.join(approvals._sandbox_tmp(), sietch.DOOR + secrets.token_hex(4))
        self._gave: list[str] = []
        self._reads, self._lately = threading.BoundedSemaphore(3), collections.deque(maxlen=60)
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
        text, until = b"", time.monotonic() + 5
        while not text.endswith(b"\n") and len(text) < 500_000 and time.monotonic() < until and (more := asks.recv(65536)):
            text += more
        m = json.loads(text)
        if "gh" in m:
            now = time.monotonic()
            if len(self._lately) == 60 and now - self._lately[0] < 60:
                raise Refused("that were 60 gh commands in a minute: wait a little")
            if not self._reads.acquire(blocking=False):
                raise Refused("three gh commands already run here")
            self._lately.append(now)
            try:  # a download doesn't wait for it, nor it for a download
                threading.Thread(target=self._gh, args=(asks.dup(), m), daemon=True, name="mentat typed gh").start()
            except BaseException:
                self._reads.release()
                raise
            return None
        folder, names, refs = m["folder"], m["remotes"], m["refs"]
        project = self.projects.get(Path(str(folder)))
        if not project or not project.was or pushing.mark(project.at) != project.was:
            raise Refused(f"mentat signs in only for the open project's own repository. For others {pushing.OWN}")
        if m.get("push") is True:
            try:
                return _tell(asks, done=self._push(project.at, _group(asks), lambda: not select.select([asks], [], [], 0)[0]))
            except pushing.Nothing as e:
                return _tell(asks, done=str(e))
        if not names or len(names) > 20 or len(refs) > 20 or not all(isinstance(r, str) for r in refs):
            raise Refused(pushing.OWN)
        for name in names:
            if not isinstance(name, str) or not _NAME.fullmatch(name) or name not in project.remotes:
                raise Refused("mentat didn't know this remote when the shell started. Open a new one")
        top = Path(tempfile.mkdtemp(dir=approvals._own_folder(_OWN)))
        try:
            for name in names:
                try:
                    _download(project, name, top / name, refs, project.specs[name] if m["usual"] is True else [], m["tags"] is True, asks)
                except Refused:
                    shutil.rmtree(top / name, True)  # with --all git asks this one itself, in the sandbox
                    if name == names[-1] and not os.listdir(top):
                        raise
            into = os.path.join(approvals._sandbox_tmp(), f"got-{secrets.token_hex(8)}")
            os.rename(top, into)  # from here on the sandbox can write to it, and no git outside looks at it
            self._gave.append(into)
            for old in self._gave[:-8]:
                shutil.rmtree(old, True)
            self._gave = self._gave[-8:]
            _tell(asks, got=into)
        finally:
            shutil.rmtree(top, True)

    def _gh(self, asks: socket.socket, m: dict) -> None:
        with asks, contextlib.suppress(OSError):
            try:
                project, words, columns = self.projects.get(Path(str(m["folder"]))), m["gh"], m.get("columns")
                if not project or not project.was or pushing.mark(project.at) != project.was or not project.place:
                    raise Refused(f"here gh works only for the open project's own repository. For others {pushing.OWN}")
                if not isinstance(words, list) or len(words) > 60 or not all(isinstance(w, str) and "\0" not in w for w in words):
                    raise Refused(pushing.OWN)
                access, place = Access(project.at), project.place
                if not sites.trusts(access, "https://" + place, git=True):
                    raise Refused(f"{place} isn't one of this project's trusted sites (Settings, Security)")
                branch, columns = str(m.get("branch") or "").lstrip("-"), min(max(columns, 20), 1000) if type(columns) is int and columns else 0
                asks.settimeout(typedgh.SECONDS)  # a pager can stop to read

                def run(words: list[str], tell: Callable[..., None] = _tell, columns: int = columns) -> int:
                    return typedgh.run(words, place, list(self.projects), approvals._own_folder(_OWN), asks, tell, columns)

                def read(*words: str) -> dict:
                    said = {"out": "", "err": ""}
                    if run(typedgh.fenced([*words], place, access, branch), lambda _, **more: said.update({k: said[k] + v for k, v in more.items()}), 0):
                        raise typedgh.No(typedgh._ESCAPES.sub("", said["err"]).strip()[:500] or "gh couldn't look it up")
                    return json.loads(said["out"])

                if self._change and ghcard.command(words):
                    code = self._change(_group(asks), lambda: not select.select([asks], [], [], 0)[0], lambda: ghcard.look(words, place, branch, read), run)
                else:
                    code = run(typedgh.fenced(words, place, access, branch))
                _tell(asks, code=code if code >= 0 else 1)
            except ValueError as e:
                _tell(asks, no=str(e))
            except Exception:  # noqa: BLE001 - someone waits for a word
                _tell(asks, no="it didn't work: something went wrong")
            finally:
                self._reads.release()


def _group(asks: socket.socket) -> int:
    """The process group of the one who asks, as seen from here. 0: gone."""
    pid = struct.unpack("3i", asks.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
    try:
        return os.getpgid(pid) if pid else 0
    except OSError:
        return 0


class Refused(ValueError):
    """Not for mentat: git tries it in the sandbox, as it does without mentat."""


def _tell(asks: socket.socket, **what: str | int) -> None:
    asks.sendall(json.dumps(what).encode() + b"\n")


def _download(project: Project, name: str, into: Path, refs: list[str], specs: list[str], tags: bool, asks: socket.socket) -> None:
    """`refs`: names that were typed. `specs`: what git fetches from this remote without one."""
    address = project.remotes[name]
    has = dict.fromkeys(pushing._git(project.at, "for-each-ref", f"--count={pushing.MOST}", "--sort=-committerdate", "--format=%(objectname)", "refs/heads", "refs/remotes").split())
    kind = "sha256" if pushing._git(project.at, "rev-parse", "--show-object-format") == "sha256" else "sha1"
    env = command_env()
    config = [*project.persons, *_SET.items()]
    env |= {"PATH": signin._path([project.at]), "GIT_ALLOW_PROTOCOL": signin.PROTOCOLS, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_DIR": str(into), "GIT_CONFIG_COUNT": str(len(config))}
    env |= {f"GIT_CONFIG_{part}_{i}": x for i, kv in enumerate(config) for part, x in zip(("KEY", "VALUE"), kv)}

    def git(*words: str, given: str = "") -> str:
        r = subprocess.run(["git", *words], cwd=into, env=env, input=given, capture_output=True, text=True, errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""

    into.mkdir()
    git("init", "-q", "--bare", "--template=", f"--object-format={kind}", "--initial-branch=not-known")
    git("config", "uploadpack.hideRefs", "refs/have")
    if git("config", "uploadpack.hideRefs") != "refs/have":
        raise ValueError("git can't make a repository for the download: it may be older than 2.31")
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
    _tell(asks, say=f"mentat: asking {place}\n")
    if refs:  # a name can be a branch or a tag, and only names that the site has go on
        code, err = _run(["git", "ls-remote", address], into, env, asks, into / "there")
        if code:
            raise ValueError(pushing._why(err, place, "", hook=False))
        there = {ln.partition("\t")[2].rstrip("\n") for ln in open(into / "there", encoding="utf-8", errors="replace")}
        for ref in refs:
            if not (found := there & {ref if ref.startswith("refs/") else f"refs/{x}{ref}" for x in ("", "tags/", "heads/")}):
                raise ValueError(f"{place} has no branch or tag with this name")
            specs = [*specs, *found]
    specs = [*specs, *(["refs/tags/*"] if tags else [])]
    if not specs or not all(x.lstrip("^").startswith("refs/") for x in specs):
        raise Refused(f"this remote has settings of its own for what git fetches: {pushing.OWN}")
    code, err = _run(["git", "fetch", "--progress", "--no-write-fetch-head", "--no-recurse-submodules", address, *(x if x[0] == "^" else f"+{x}:{x}" for x in dict.fromkeys(specs))], into, env, asks)
    if code:
        raise ValueError(pushing._why(err, place, "", hook=False))


def _run(argv: list[str], at: Path, env: dict[str, str], asks: socket.socket, out: str | Path = os.devnull) -> tuple[int, str]:
    """It ends with the one who asks, as after Ctrl+C. Of what it says only the progress goes on."""
    with open(out, "wb") as f:
        proc = subprocess.Popen(argv, cwd=at, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.PIPE, start_new_session=True)
    err, line, until = "", "", time.monotonic() + SECONDS
    try:
        while True:
            ended = proc.poll() is not None  # a sign-in helper can stay, and hold the pipe
            ready = select.select([proc.stderr, asks], [], [], 0 if ended else 0.2)[0]
            if ended and proc.stderr not in ready:
                return proc.returncode, err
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
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)  # its ssh too
            proc.wait()
        proc.stderr.close()
