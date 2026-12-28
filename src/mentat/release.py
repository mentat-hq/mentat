"""The published releases: the newest one and the one that was here before. Each wheel is checked against the SHA256 that its
release names (as install.sh does)."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import urllib.request
from pathlib import Path

RELEASES = "https://github.com/mentat-hq/mentat/releases"
NOTES = "https://mentat-hq.github.io/mentat"  # scripts/release_page.py. A version without a page there leads on to its release on GitHub
_MOST = 200_000_000  # bytes: a wheel is a few MB
OLDEST = "0.2.1173"  # nothing before it can be gone back to: that was the VS Code extension. Raise it when a saved file's format changes
FROM = "MENTAT_UPDATED_FROM"  # how an update tells the new mentat what it replaced: `mark`, or "-" for one that is no release


def _get(url: str, most: int) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = resp.read(most + 1)
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError(f"could not reach the releases on GitHub ({e})") from None
    if len(data) > most:
        raise RuntimeError(f"{url.rsplit('/', 1)[1]} is larger than a release's")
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
        raise RuntimeError("the release doesn't name one mentat to install")
    return found[0][1], found[0][0]


def newer(a: str, b: str) -> bool:
    """Whether version `a` comes after `b`."""
    number = lambda v: [int(x) for x in re.findall(r"\d+", v)]
    return number(a) > number(b)


def wheel(version: str, sha256: str) -> Path:
    """That release's wheel, downloaded. RuntimeError if it isn't the published one."""
    name = f"mentat-{version}-py3-none-any.whl"
    data = _get(f"{RELEASES}/download/v{version}/{name}", _MOST)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise RuntimeError("the downloaded mentat is not the published one, so it was not installed")
    at = folder()
    at.mkdir(parents=True, exist_ok=True)
    for old in at.glob("mentat-*.whl"):
        old.unlink()
    (at / name).write_bytes(data)
    return at / name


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
    try:
        return f"{version} {hashlib.sha256((folder() / f'mentat-{version}-py3-none-any.whl').read_bytes()).hexdigest()}"
    except OSError:
        return version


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
