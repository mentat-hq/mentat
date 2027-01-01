"""The published releases: the newest one and the one that was here before. Each wheel is checked against the SHA256 that its
release names (as install.sh does). Only the standard library at the top: start.py goes back with this when the rest is broken."""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Iterator
from pathlib import Path

RELEASES = "https://github.com/mentat-hq/mentat/releases"
NOTES = "https://mentat-hq.github.io/mentat"  # scripts/release_page.py. A version without a page there leads on to its release on GitHub
_MOST = 200_000_000  # bytes: a wheel is a few MB
OLDEST = "0.2.1173"  # nothing before it can be gone back to: that was the VS Code extension. Raise it when a saved file's format changes
FROM = "MENTAT_UPDATED_FROM"  # how an update tells the new mentat what it replaced: `mark`, or "-" for one that is no release


def _get(url: str, most: int, wait: float = 60) -> bytes:
    from . import trust  # here: the way back from a saved wheel works without it
    try:
        with urllib.request.urlopen(url, timeout=wait, context=trust.web()) as resp:
            data = resp.read(most + 1)
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError(f"could not reach the releases on GitHub ({e})") from None
    if len(data) > most:
        raise RuntimeError(f"{url.rsplit('/', 1)[1]} from GitHub is too large to be a release's")
    return data


def folder() -> Path:
    """Where the wheel stays: uv notes its place, and own_url reads there which release this is."""
    base = os.environ.get("MENTAT_CACHE_DIR", "").strip()
    return (Path(base) if base else Path.home() / ".cache/mentat") / "release"


def own_url(installed_from: str) -> str | None:
    """The address on GitHub of the release that `wheel` put here, from the place uv installed it from."""
    name = installed_from.rsplit("/", 1)[-1]
    m = re.fullmatch(r"mentat-([0-9.]+)-py3-none-any\.whl", name)
    return f"{RELEASES}/download/v{m[1]}/{name}" if m and installed_from == (folder() / name).as_uri() else None


def newest(at: str = "latest/download") -> tuple[str, str]:
    """The newest release's version, and its wheel's SHA256."""
    sums = _get(f"{RELEASES}/{at}/SHA256SUMS", 100_000).decode(errors="replace")
    found = re.findall(r"(?m)^([0-9a-f]{64}) [ *]mentat-(\d+(?:\.\d+)*)-py3-none-any\.whl$", sums)
    if len(found) != 1:
        raise RuntimeError("the release on GitHub doesn't name exactly one mentat to install")
    return found[0][1], found[0][0]


def words(version: str) -> bytes:
    """That release's news.json, checked as a wheel is. RuntimeError if GitHub can't be reached, LookupError if the release has none."""
    at = f"{RELEASES}/download/v{version}"
    found = re.findall(r"(?m)^([0-9a-f]{64}) [ *]news\.json$", _get(f"{at}/SHA256SUMS", 100_000, 10).decode(errors="replace"))
    if len(found) != 1:
        raise LookupError("it has no news.json")
    data = _get(f"{at}/news.json", 5_000_000, 10)
    if hashlib.sha256(data).hexdigest() != found[0]:
        raise LookupError("its news.json is not the published one")
    return data


def newer(a: str, b: str) -> bool:
    """Whether version `a` comes after `b`."""
    number = lambda v: [int(x) for x in re.findall(r"\d+", v)]
    return number(a) > number(b)


def _file(version: str) -> Path:
    return folder() / f"mentat-{version}-py3-none-any.whl"


def _sum(version: str) -> str:
    """The SHA256 of that release's wheel, if it is still here, else ""."""
    try:
        return hashlib.sha256(_file(version).read_bytes()).hexdigest()
    except OSError:
        return ""


def wheel(version: str, sha256: str, running: str = "") -> Path:
    """That release's wheel, downloaded unless it is still here. RuntimeError if it isn't the published one. The one of the
    `running` version stays, for the way back."""
    at = _file(version)
    if _sum(version) != sha256:
        data = _get(f"{RELEASES}/download/v{version}/{at.name}", _MOST)
        if hashlib.sha256(data).hexdigest() != sha256:
            raise RuntimeError("the downloaded mentat is not the published one, so it was not installed")
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(data)
    for old in set(at.parent.glob("mentat-*.whl")) - {at, _file(running)}:
        old.unlink()
    return at


# ---------- the install ----------

INSTALL = "https://github.com/mentat-hq/mentat#try-it"
SECURITY = "https://github.com/mentat-hq/mentat/security/advisories/new"
ISSUES = "https://github.com/mentat-hq/mentat/issues"
UV_PAGE = "https://docs.astral.sh/uv/getting-started/installation/"
OWN_COPY = ("--no-cache", "--link-mode=copy")  # a whole copy of its own
# The Python that the tests run on (.python-version). uv alone takes any that it finds, another one after the next install.
# The ones before 3.14.5 need more memory, and an old uv knows only a beta. install.sh and install.ps1 say the same.
PYTHON = ("--python", ">=3.14.5,<3.15")


def own_python() -> dict[str, str]:
    """For uv's commands: that Python comes from mentat's own folder, so a change to the person's own ones can't reach it."""
    return {"UV_PYTHON_INSTALL_DIR": str(Path.home() / ".local/share/mentat/python"), "UV_PYTHON_PREFERENCE": "only-managed"}


def by_hand(what: str | Path, python: tuple[str, ...] = PYTHON) -> str:
    """The install as a command for a terminal. Without the two settings uv doesn't look in mentat's own folder."""
    own = [f"{k}={shlex.quote(v)}" for k, v in own_python().items()] if python == PYTHON else []
    return " ".join([*own, "uv tool install --force", shlex.join([*OWN_COPY, *python, str(what)])])


def no_python() -> str:
    """After an install that failed: what to do if that Python is what's missing, else "". In one line: the page shows only the last one."""
    at = Path(own_python()["UV_PYTHON_INSTALL_DIR"])
    if any(at.glob("cpython-3.14.*/bin/python3*")):
        return ""
    return ("mentat needs its own Python 3.14, which uv downloads once (33 MB). If this uv doesn't know it, run `uv self update`. "
            f"No internet here? Copy the folder {at} from a computer that has it and the same kind of processor.")


def is_uvx(path: str | Path) -> bool:
    """True when *path* lives inside an ephemeral uvx cache environment."""
    raw = Path(path)
    uv_cache = os.environ.get("UV_CACHE_DIR")
    cache_path = Path(uv_cache).resolve() if uv_cache else None
    for candidate in (raw, raw.resolve()):
        posix = candidate.as_posix()
        if "/archive-" in posix or "/.cache/uv/" in posix or "/uv/cache/" in posix:
            return True
        if cache_path and (candidate == cache_path or candidate.is_relative_to(cache_path)):
            return True
    return False


def bin_dir() -> Path:
    return Path(os.environ.get("UV_TOOL_BIN_DIR") or os.environ.get("XDG_BIN_HOME") or Path.home() / ".local" / "bin")


def uv() -> str | None:
    """uv lies beside the mentat command by default, so a terminal without that folder on its PATH has neither.
    Never a project's own, such as one in its venv: commands in the sandbox can write there, and this one runs outside.
    The way back from a broken mentat uses this too, so nothing else of mentat is asked which folders are projects."""
    beside = (folder / "uv" for folder in (bin_dir(), Path.home() / ".local" / "bin"))
    here = ""
    with contextlib.suppress(FileNotFoundError):  # the folder that the terminal is in was deleted
        here = os.getcwd()
    projects = [Path(f).resolve() for f in (here, os.environ.get("VIRTUAL_ENV")) if f]
    projects = [f for f in projects if not Path.home().resolve().is_relative_to(f)]  # the home folder and those above it are no project
    path = [p for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(p) and not any(q.is_relative_to(f) for q in (Path(p), Path(p).resolve()) for f in projects)]
    return shutil.which("uv", path=os.pathsep.join(path)) or next((str(p) for p in beside if os.access(p, os.X_OK)), None)


def command() -> Path | None:
    """Locate a persistent installed `mentat` binary, ignoring ephemeral uvx paths."""
    cand = bin_dir() / "mentat"
    if cand.is_file() and os.access(cand, os.X_OK) and not is_uvx(cand):
        return cand
    which = shutil.which("mentat")
    if which and not is_uvx(which):
        return Path(which)
    return None


def _run(cmd: list[str], env: dict[str, str], **kw) -> str:
    """What it prints. RuntimeError with its own words if it fails."""
    env = {k: v for k, v in os.environ.items() if k != "UV_NO_CACHE"} | env  # what `put` fetches has to be there for its real step
    try:
        done = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", **kw)
    except OSError as e:
        raise RuntimeError(str(e)) from None
    if done.returncode:
        raise RuntimeError(done.stdout.strip() or f"exit code {done.returncode}")
    return done.stdout


def _version(mentat: str | Path | None) -> str:
    """What that command says that it is, or "" if it doesn't start."""
    try:
        return (_run([str(mentat or "mentat"), "--version"], {}).split() or [""])[-1]
    except RuntimeError:
        return ""


class HalfWay(RuntimeError):
    """The old mentat may be gone, and the new one isn't there."""


@contextlib.contextmanager
def _alone() -> Iterator[None]:
    """One install at a time: from a terminal, from Settings, or from the window of a mentat that didn't start."""
    folder().mkdir(parents=True, exist_ok=True)
    with open(folder() / "lock", "w") as lock:
        try:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:  # native Windows: mentat runs in WSL there
            pass
        except BlockingIOError:
            raise RuntimeError("another update of mentat is running") from None
        except OSError:  # a file system without locks
            pass
        yield


@contextlib.contextmanager
def _unhurried() -> Iterator[None]:
    """Ctrl+C or a closed terminal waits: between the old mentat and the new one there is none."""
    kept = {}
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        with contextlib.suppress(AttributeError, ValueError):  # not on Windows; not from another thread
            kept[getattr(signal, name)] = signal.signal(getattr(signal, name), signal.SIG_IGN)
    try:
        yield
    finally:
        for sig, was in kept.items():
            signal.signal(sig, was)


KEPT = "so mentat keeps the one it has"


def _renew_python(tool: str) -> str:
    """Python's security fixes: nothing else of this computer brings them to mentat's own. "" or, in one sentence, why not: that stops no update."""
    if no_python():
        return ""  # the install fetches the newest
    try:
        _run([tool, "python", "install", "--no-bin", "--upgrade", PYTHON[1]], own_python(), cwd="/")  # a project's uv.toml could name another source
        return ""
    except RuntimeError as e:
        return f"uv could not look for a newer Python 3.14, {KEPT}: {str(e).splitlines()[-1].strip()}"


def _drop_pythons() -> None:
    """The own ones that nothing runs on any more, 100 MB each. What runs now, this process too, stays until a later update."""
    at, mentat = Path(own_python()["UV_PYTHON_INSTALL_DIR"]).resolve(), command()
    new = (mentat.resolve().parent / "python").resolve() if mentat else Path()
    if not new.is_relative_to(at):
        return
    used = {str(new)}
    for exe in Path("/proc").glob("[0-9]*/exe"):
        with contextlib.suppress(OSError):  # it ended, or is another account's
            used.add(os.readlink(exe))
    for one in at.glob("cpython-3.*"):
        if not one.is_symlink() and not any(x.startswith(f"{one}/") for x in used):
            shutil.rmtree(one, ignore_errors=True)


def put(version: str, sha256: str, running: str, was: str = "") -> str:
    """This release in place of the `running` one. `was`: that one's `mark` (or "-"), noted for the way back; "" for a step back.
    uv takes the old one away before it writes the new one, so everything that can fail is done in a scratch folder first: then
    the real step needs no internet and takes a moment. RuntimeError says why not. It returns what the person should know, or "". The caller loads nothing more of mentat's
    afterwards: the files are the other version's."""
    if not (tool := uv()):
        raise RuntimeError(f"uv not found. Install uv first, since mentat updates itself with it ({UV_PAGE})")
    starter = None
    if not was:
        with contextlib.suppress(Exception):  # a mentat whose page is broken goes back too
            from . import starter
    with _alone():
        at = wheel(version, sha256, running)
        for left_over in folder().glob("try-*"):
            shutil.rmtree(left_over, ignore_errors=True)
        with tempfile.TemporaryDirectory(prefix="try-", dir=folder(), ignore_cleanup_errors=True) as scratch:
            # A step back stays on the Python that runs now: it has to work without internet
            kept = _renew_python(tool) if was else ""
            python, env = (PYTHON, own_python()) if was else (("--python", os.path.realpath(sys.executable)), {})
            cache = {"UV_CACHE_DIR": f"{scratch}/cache", **env}  # its own, as with --no-cache, but both steps use it
            install = [tool, "tool", "install", "--force", OWN_COPY[1], *python, str(at)]
            try:
                _run(install, {**cache, "UV_TOOL_DIR": f"{scratch}/tools", "UV_TOOL_BIN_DIR": f"{scratch}/bin"})
            except RuntimeError as e:
                raise RuntimeError(f"{e}\n{was and no_python()}".strip()) from None
            if _version(shutil.which("mentat", path=f"{scratch}/bin")) != version:
                raise RuntimeError(f"the downloaded mentat doesn't start as {version}")
            with _unhurried():
                for last in (False, True):
                    try:
                        _run([*install[:3], "--offline", *install[3:]], cache, start_new_session=True)
                        break
                    except RuntimeError as e:
                        if last and _version(command()) == running:
                            raise  # the old one is still whole
                        if last:
                            raise HalfWay(f"{e}\nTo finish it, run: {by_hand(at, python)} && mentat update --ext-only") from None
                if was:
                    with contextlib.suppress(OSError):
                        replaced(was, version)  # the new one notes it as well, but may break before that and then needs the way back
                    with contextlib.suppress(OSError):
                        _drop_pythons()
                else:
                    with contextlib.suppress(OSError):
                        left(running)
                    with contextlib.suppress(Exception):  # as above
                        starter and starter.forget()  # the older one makes its own app entries, maybe under other names
    return kept


def settle(was: str, asks: bool = True) -> int:
    """The new one finishes its own install, such as its app entry and its page, and notes what it replaced (a `mark`, or "-").
    After a step back that is the newer one: it changes no note, but an older release would guess without it. Its exit code. OSError if it doesn't start.
    asks: false where nobody can answer a question."""
    return subprocess.run([str(command() or "mentat"), "update", "--ext-only"], stdin=None if asks else subprocess.DEVNULL, env={**os.environ, FROM: was}).returncode


# ---------- the way back ----------

def _note() -> Path:
    """now: the version that it is about. back: the release before that one, sha256: its wheel's, where known. left: the one
    that was gone back from."""
    return folder() / "before.json"


def _write(**note: str) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    tmp = _note().with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(note))
    tmp.replace(_note())


def mark(version: str) -> str:
    """This release, for the one that replaces it: its version, and its wheel's SHA256 if `wheel` put it here."""
    return f"{version} {_sum(version)}".strip()


def replaced(was: str, version: str) -> None:
    """`version` runs now, where `was` did: a `mark`. The same version again, or a step back, changes nothing."""
    m = re.fullmatch(r"(\d+(?:\.\d+)*)(?: ([0-9a-f]{64}))?", was)
    if not m:
        _write()
    elif newer(version, m[1]):
        known = before(version) or ("", "")
        _write(now=version, back=m[1], sha256=m[2] or (known[1] if known[0] == m[1] else ""))


def before(version: str) -> tuple[str, str] | None:
    """The release that `version` replaced, and its wheel's SHA256 or "". None if `version` came another way than by an update."""
    try:
        note = json.loads(_note().read_text())
        back, sha256 = str(note["back"]) if note["now"] == version else "", str(note.get("sha256") or "")
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        return None
    return (back, sha256) if re.fullmatch(r"\d+(?:\.\d+)*", back) and newer(version, back) and not newer(OLDEST, back) else None


def published(version: str, sha256: str) -> str:
    """The SHA256 of that release's wheel. RuntimeError if the release isn't the one that was here (`sha256`, or "" for not known)."""
    if sha256 and _sum(version) == sha256:
        return sha256  # the very one that was here
    found, now = newest(f"download/v{version}")
    if found != version or sha256 not in ("", now):
        raise RuntimeError(f"mentat {version} on GitHub is not the one you had")
    return now


def number(text) -> str:
    """`text` if it is a version that can be shown and compared, else ""."""
    return text if isinstance(text, str) and re.fullmatch(r"\d{1,6}(?:\.\d{1,6}){1,3}", text, re.ASCII) else ""


def notes(version: str) -> str:
    """The web page that says what's new in that release."""
    return f"{NOTES}/{version}/"


def installed() -> bool:
    """Whether this mentat came from a release."""
    from . import windows
    return str(windows.own_source()).startswith(f"{RELEASES}/")


def gone_back_from() -> str:
    """The version that `left` noted, or ""."""
    try:
        return number(json.loads(_note().read_text())["left"])
    except (OSError, ValueError, LookupError, TypeError, RecursionError):
        return ""


def left(version: str) -> None:
    """`version` was gone back from."""
    _write(left=version)


def good(version: str) -> None:
    """`version` has shown its page: from now on the window for when it doesn't start offers no way back. Settings still does."""
    if before(version) and not was_good(version):  # one that is only tried, or a checkout, is not the one that the note is about
        with contextlib.suppress(OSError):
            (folder() / "good").write_text(version)


def was_good(version: str) -> bool:
    try:
        return (folder() / "good").read_text() == version
    except (OSError, ValueError):
        return False
