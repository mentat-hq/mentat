"""Whether a newer release is out. mentat only tells it: an update is always the person's own step.

It asks GitHub for the newest release's SHA256SUMS, as `mentat update` does, at most every 6 hours for all windows of this
computer, and a try that failed counts too. Never in offline mode, with `updateCheck` off, or in a mentat that didn't come
from a release. Nothing about the person is sent, and nothing else is downloaded.
"""

from __future__ import annotations

import base64
import json
import os
import threading
import time
from pathlib import Path

from . import __version__, offline, release, settings

EVERY = 6 * 3600  # seconds


def _file() -> Path:
    """at: when it was last asked. version: the answer."""
    return release.folder() / "newest.json"


def _known() -> tuple[float, str]:
    try:
        data = json.loads(_file().read_text())
        return float(data["at"]), release.number(data["version"])
    except (OSError, ValueError, LookupError, TypeError, OverflowError, RecursionError):
        return 0.0, ""


def _note(version: str) -> None:
    file = _file()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"at": time.time(), "version": version}))
    tmp.replace(file)


def _may() -> bool:
    return settings.load()["updateCheck"] and release.installed() and not offline.is_on()


def out() -> str:
    """The version of a newer release that is out, as far as mentat knows without asking now, or ""."""
    version = _known()[1]
    return version if version and release.newer(version, __version__) and version != release.gone_back_from() and _may() else ""


def news() -> dict | None:
    """What's new in this mentat: {date, security, notes, about, older}, written by scripts/release_notes.py. A note with a `film` says its seconds. older: the same for
    each release before, with its version, the newest first. Only a release has the file."""
    try:
        got = json.loads((Path(__file__).parent / "news.json").read_text(encoding="utf-8"))
        got = {"about": "", "older": [], **got}
        return got if [n["kind"] for r in (got, *got["older"]) for n in r["notes"]] or got["security"] else None
    except (OSError, ValueError, LookupError, TypeError):
        return None


def film(topic: object) -> dict | None:
    """The film of a new feature, for the page: {clip, still}. None: it has none."""
    got = news()
    if not got or not any(n["topic"] == topic and n.get("film") for r in (got, *got["older"]) for n in r["notes"]):
        return None
    try:
        data = {end: base64.b64encode((Path(__file__).parent / "page" / "films" / f"{topic}.{end}").read_bytes()).decode() for end in ("mp4", "jpg")}
    except OSError:
        return None
    return {"clip": f"data:video/mp4;base64,{data['mp4']}", "still": f"data:image/jpeg;base64,{data['jpg']}"}


def since(got: dict) -> dict:
    """{since, security, notes}: all that `news` has from after the version that this one replaced. since: that one, or "" if no
    release with notes was skipped. A note that a later release said again counts once."""
    had = (release.before(__version__) or ("",))[0]
    between = [r for r in got["older"] if had and release.newer(r["version"], had) and (r["notes"] or r["security"])]
    found: dict[str, dict] = {}
    for r in (got, *between):
        for n in r["notes"]:
            found.setdefault(n["topic"], n)
    return {"since": had if between else "", "security": any(r["security"] for r in (got, *between)), "notes": list(found.values())}


def notes() -> str:
    """The same as a web page, for sharing, or "" if it has none or mentat is offline."""
    return release.notes(__version__) if release.installed() and not offline.is_on() else ""


def look() -> None:
    """Ask, if it is time."""
    at, version = _known()
    if 0 <= time.time() - at < EVERY or not _may():
        return
    try:
        _note(version)  # first: the other windows don't ask too
        _note(release.number(release.newest()[0]) or version)
    except (OSError, RuntimeError):
        pass  # no internet, or a full disk: again in 6 hours


def look_soon() -> None:
    """Without anybody waiting for it: the answer is for the next chat."""
    threading.Thread(target=look, daemon=True, name="mentat updates").start()
