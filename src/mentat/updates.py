"""Whether a newer release is out. mentat only tells it: an update is always the person's own step.

It asks GitHub for the newest release's SHA256SUMS, as `mentat update` does, at most every 6 hours for all windows of this
computer, and a try that failed counts too. Never with `updateCheck` off, or in a mentat that didn't come
from a release. Nothing about the person is sent. What's new in that release is downloaded only when the person opens it (`coming`).
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import threading
import time
from pathlib import Path

from . import __version__, release, settings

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
    return settings.load()["updateCheck"] and release.installed()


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


def _words(r: dict) -> dict:
    """A release of a downloaded news.json, with only what the page and the terminal show. No film: those come with the release."""
    row = {"version": r["version"], "date": r["date"], "about": r.get("about", ""), "security": r["security"] is True,
           "notes": [{**{k: n[k] for k in ("topic", "kind", "title", "text", "where")}, "top": n["top"] is True, "points": list(n["points"])} for n in r["notes"]]}
    said = [row["version"], row["date"], row["about"], *(x for n in row["notes"] for k, v in n.items() if k != "top" for x in (v if k == "points" else [v]))]
    if not release.number(row["version"]) or not all(isinstance(x, str) and x.isprintable() for x in said):
        raise ValueError("not a release's words")
    return row


def coming(version: str) -> dict:
    """As `news`, of a newer release that isn't installed. older: only those that are newer than this mentat too. It asks GitHub, so
    only when the person wants to see it. RuntimeError says in one sentence why not."""
    if not release.installed():
        raise RuntimeError("Only a mentat that came from a release can show what's new in a newer one.")
    if not _may():
        raise RuntimeError("The check for updates is off, so mentat doesn't ask GitHub. To turn it on: Settings, App.")
    try:
        got = json.loads(release.words(version))
        return {**_words({**got, "version": version}), "older": [_words(r) for r in got["older"] if release.newer(r["version"], __version__)]}
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
        raise RuntimeError(f"What's new in {version} can't be shown here. Its web page has it.") from None
    except RuntimeError:
        raise RuntimeError("mentat can't reach GitHub now. Try again later.") from None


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


def since(got: dict, had: str = "") -> dict:
    """{since, security, notes}: all that `news` has from after `had`, else the version that this one replaced. since: that one, or "" if
    no release with notes was skipped. A note that a later release said again counts once."""
    had = had or (release.before(__version__) or ("",))[0]
    between = [r for r in got["older"] if had and release.newer(r["version"], had) and (r["notes"] or r["security"])]
    found: dict[str, dict] = {}
    for r in (got, *between):
        for n in r["notes"]:
            found.setdefault(n["topic"], n)
    return {"since": had if between else "", "security": any(r["security"] for r in (got, *between)), "notes": list(found.values())}


def untold() -> str:
    """The version before the update that no terminal chat has told of yet, or ""."""
    with contextlib.suppress(OSError, ValueError):
        if (release.folder() / "told").read_text() == __version__:
            return ""
    found = release.before(__version__)
    return found[0] if found and news() else ""


def told() -> None:
    """A terminal chat said where to read what's new in this version."""
    with contextlib.suppress(OSError):
        release.folder().mkdir(parents=True, exist_ok=True)
        (release.folder() / "told").write_text(__version__)


def notes() -> str:
    """The same as a web page, for sharing, or "" if it has none."""
    return release.notes(__version__) if release.installed() else ""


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
