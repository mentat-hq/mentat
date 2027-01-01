"""A database's own driver: a few pinned packages, each checked against its sha256 in a .lock file beside this one.

They are fetched with uv the first time somebody asks that database, into ~/.local/share/mentat/engine/NAME/, apart from mentat's own packages, and only a
program of its own loads them. A computer without internet gets that folder copied over.
To move to newer ones, write the lines `NAME==VERSION` of the lock into a file and run
`uv pip compile FILE --no-deps --universal --python-version 3.11 --generate-hashes --no-header --no-annotate -o src/mentat/erg/sqlserver.lock`, then the tests.
snowflake.py still has its own copy of this, and comes here next."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import engine, enginebuild, release
from . import duck
from .address import without_password
from .readonly import ReadError


@dataclass(frozen=True)
class Driver:
    name: str  # of its .lock file and its folder
    package: str  # whose version the folder is called by
    called: str  # in words, such as "SQL Server's driver"
    size: str
    starts: str  # a short program that only ends well where the driver runs

    def folder(self) -> Path:
        """Where it belongs, there or not: one for each set of packages and each version of Python."""
        pinned = self._lock().read_bytes()
        version = re.search(rf"^{self.package}==([\d.]+)".encode(), pinned, re.MULTILINE)[1].decode()
        return engine.DIR / self.name / f"{version}-{hashlib.sha256(pinned).hexdigest()[:8]}-{sys.implementation.cache_tag}"

    def _lock(self) -> Path:
        return Path(__file__).with_name(f"{self.name}.lock")

    def install(self, say: Callable[[str], None] = lambda text: None) -> Path:
        """Puts the pinned packages in their folder, unless they are there, and says which. Two chats at once fetch them once."""
        here = self.folder()
        if here.is_dir():
            return here
        with engine._lock(f"{self.name}.lock"):
            if here.is_dir():
                return here
            if not (uv := release.uv()):
                raise ReadError(f"{self.called} needs uv to be fetched, and uv isn't on this computer. {enginebuild.copy_it(here)}.")
            say(f"Getting {self.called}, once ({self.size})")
            here.parent.mkdir(parents=True, exist_ok=True)
            with duck.scratch(here.parent) as tmp:
                new = Path(tmp, "new")
                # OWN_COPY: files shared with uv's cache or a project's venv could be changed from there
                try:
                    self._run("couldn't be fetched", uv, "pip", "install", "--quiet", *release.OWN_COPY, "--target", new, "--python", sys.executable, "--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", self._lock())
                except ReadError as e:
                    raise ReadError(f"{e}{'' if str(e).endswith('.') else '.'} {enginebuild.copy_it(here)}.") from None
                self._run("doesn't run on this computer", sys.executable, "-I", "-S", "-c", self.starts, new)
                for old in here.parent.glob(f"[0-9]*-{sys.implementation.cache_tag}"):
                    shutil.rmtree(old, ignore_errors=True)
                new.rename(here)
        return here

    def _run(self, what: str, *command: str | Path) -> None:
        """Away from the project's folder, whose uv.toml could name another source."""
        try:
            done = subprocess.run(command, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, check=False, text=True, errors="replace", timeout=duck.TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            why = "it took too long" if isinstance(e, subprocess.TimeoutExpired) else str(e)
        else:
            if not done.returncode:
                return
            why = " ".join(without_password(re.sub(r"//[^/\s]*@", "//", done.stderr))[0].split())[-300:]  # it names the address of the source, which can hold a password
            if missing := re.search(r"lib(?:ssl|crypto)\.so\.[\d.]+", why):
                why = f"it needs OpenSSL ({missing[0]}), which this Linux doesn't have. Whoever looks after this computer can add it: the package libssl3 on Ubuntu and Debian, openssl-libs on AlmaLinux."
        raise ReadError(f"{self.called} {what}: {why}")
