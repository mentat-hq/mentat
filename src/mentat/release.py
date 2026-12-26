"""The newest published release: its version, and its wheel, checked against the SHA256 that the release names (as install.sh does)."""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import urllib.request
from pathlib import Path

RELEASES = "https://github.com/mentat-hq/mentat/releases"
_MOST = 200_000_000  # bytes: a wheel is a few MB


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


def newest() -> tuple[str, str]:
    """The newest release's version, and its wheel's SHA256."""
    sums = _get(f"{RELEASES}/latest/download/SHA256SUMS", 100_000).decode(errors="replace")
    found = re.findall(r"(?m)^([0-9a-f]{64}) [ *]mentat-(\d+(?:\.\d+)*)-py3-none-any\.whl$", sums)
    if len(found) != 1:
        raise RuntimeError("the newest release doesn't name one mentat to install")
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
