"""Snowflake's own driver for Python, no ODBC: a few pinned packages, each checked against its sha256 in snowflake.lock.

They are fetched with uv the first time somebody asks Snowflake, about 85 MB (250 MB on disk), into ~/.local/share/mentat/engine/snowflake/, apart from
mentat's own packages. A computer without internet gets that folder copied over.
To move to newer ones, write the lines `snowflake-connector-python` and `pyarrow` into a file and run
`uv pip compile FILE --universal --python-version 3.11 --generate-hashes --no-header --no-annotate -o src/mentat/erg/snowflake.lock`, then the tests."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from .. import engine, offline, release
from . import duck
from .address import without_password
from .readonly import ReadError

_PACKAGES = Path(__file__).with_name("snowflake.lock")
_STARTS = "import sys; sys.path.insert(0, sys.argv[1]); import pyarrow.parquet, snowflake.connector"


def folder() -> Path:
    """Where the driver belongs, there or not: one for each set of packages and each version of Python."""
    pinned = _PACKAGES.read_bytes()
    version = re.search(rb"connector-python==([\d.]+)", pinned)[1].decode()
    return engine.DIR / "snowflake" / f"{version}-{hashlib.sha256(pinned).hexdigest()[:8]}-{sys.implementation.cache_tag}"


def install(say: Callable[[str], None] = lambda text: None) -> None:
    """Put the pinned packages in their folder, unless they are there. Two chats at once fetch them once."""
    if folder().is_dir():
        return
    with engine._lock("snowflake.lock"):
        if folder().is_dir():
            return
        if offline.is_on():
            raise ReadError(f"Snowflake's driver isn't here yet and downloads are off. Copy {folder()} from a computer that has it, or allow downloads with `mentat offline off`.")
        if not (uv := release.uv()):
            raise ReadError("Snowflake's driver needs uv to be fetched, and uv isn't on this computer.")
        say("Getting Snowflake's driver, once (85 MB)")
        home = folder().parent
        home.mkdir(parents=True, exist_ok=True)
        with duck.scratch(home) as tmp:
            new = Path(tmp, "new")
            # OWN_COPY: files shared with uv's cache or a project's venv could be changed from there
            _run("couldn't be fetched", uv, "pip", "install", "--quiet", *release.OWN_COPY, "--target", new, "--python", sys.executable, "--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", _PACKAGES)
            _run("doesn't run on this computer", sys.executable, "-I", "-S", "-c", _STARTS, new)
            for old in home.glob(f"[0-9]*-{sys.implementation.cache_tag}"):
                shutil.rmtree(old, ignore_errors=True)
            new.rename(folder())


def _run(what: str, *command: str | Path) -> None:
    """Away from the project's folder, whose uv.toml could name another source."""
    try:
        done = subprocess.run(command, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, check=False, text=True, errors="replace", timeout=duck.TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        why = "it took too long" if isinstance(e, subprocess.TimeoutExpired) else str(e)
    else:
        if not done.returncode:
            return
        why = " ".join(without_password(re.sub(r"//[^/\s]*@", "//", done.stderr))[0].split())[-300:]  # it names the address of the source, which can hold a password
    raise ReadError(f"Snowflake's driver {what}: {why}")
