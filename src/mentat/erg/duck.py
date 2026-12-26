"""DuckDB reads the data files, as its own program in its own process: one pinned release, checked against its sha256.

It is fetched the first time a data file needs it, about 25 MB, and lies in ~/.local/share/mentat/engine/duckdb/<version>/.
A computer without internet gets that folder copied over.
To move to a newer one: change VERSION and BUILDS (pypi.org/project/duckdb-cli has the links), then run the tests.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path

from .. import engine, enginebuild, offline

VERSION = "2.0.1"
URL = "https://files.pythonhosted.org/packages/"
# System -> the official package that holds the program (link, sha256, bytes)
BUILDS = {
    "linux-x86_64": ("6a/a4/402c39041ccd4a0f6fac4e63ae42215a42d11336bace1278c48541febdf8/duckdb_cli-2.0.1-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
                     "44131cf22c717febcb9bb9f1ae117690f1e2ff6947a3154150ddf2ad40d8b31b", 24763757),
    "linux-aarch64": ("33/f1/88537dac2de8dcf1560eeeaa2da05576abf8c54c6ec8d5f2190a5d6a05ce/duckdb_cli-2.0.1-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
                      "0086b3175b3bb7867fcc26558729c1764b61eb86f968fb14a7a4eac66105e028", 22620255),
}


class DataError(RuntimeError):
    """What went wrong with the data, in words for the model and the person."""


def program() -> Path:
    """Where the program belongs, there or not."""
    return engine.DIR / "duckdb" / VERSION / "duckdb"


def installed() -> bool:
    return os.access(program(), os.X_OK)


def _answers(file: Path) -> str:
    """Why this program can't be used here, or ''."""
    try:
        out = subprocess.run([file, "-no-init", "-version"], capture_output=True, text=True, timeout=30, env=_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    if out.returncode or not out.stdout.startswith(f"v{VERSION} "):
        return ((out.stderr or out.stdout).strip().splitlines() or [f"exit code {out.returncode}"])[-1]
    return ""


def install(say: Callable[[str], None] = lambda text: None) -> None:
    """Put the pinned program in its folder, unless it is there. Two chats at once fetch it once."""
    if installed():
        return
    where = f"{sys.platform}-{platform.machine()}"
    if where not in BUILDS:
        raise DataError(f"mentat reads data files on Linux and WSL only, for now (this is {where})")
    with engine._lock("duckdb.lock"):
        if installed():
            return
        if offline.is_on():
            raise DataError(f"DuckDB, which reads data files, isn't here yet and downloads are off. Copy {program().parent} from a "
                            "computer that has it, or allow downloads with `mentat offline off`")
        link, sha, size = BUILDS[where]
        say(f"Getting DuckDB, once ({size / 1e6:.0f} MB)")
        home = program().parent.parent
        home.mkdir(parents=True, exist_ok=True)
        with _scratch() as tmp:
            new = Path(tmp, VERSION)
            new.mkdir()
            try:
                enginebuild.fetch(URL + link, sha, size, Path(tmp, "package"))
                with zipfile.ZipFile(Path(tmp, "package")) as z, z.open("duckdb_cli/duckdb") as src, open(new / "duckdb", "wb") as out:
                    shutil.copyfileobj(src, out)
            except (OSError, RuntimeError) as e:
                raise DataError(f"DuckDB, which reads data files, couldn't be fetched: {e}") from None
            (new / "duckdb").chmod(0o755)
            if why := _answers(new / "duckdb"):
                raise DataError(f"DuckDB doesn't run on this computer: {why}")
            for old in home.glob("[0-9]*"):
                shutil.rmtree(old, ignore_errors=True)
            new.rename(program().parent)


def _scratch() -> tempfile.TemporaryDirectory:
    """A folder that goes away afterwards. Those of a mentat that was killed go away now."""
    home = program().parent.parent
    for left in home.glob(".tmp-*-*"):
        try:
            os.kill(int(left.name.split("-")[1]), 0)
        except ProcessLookupError:
            shutil.rmtree(left, ignore_errors=True)
        except (OSError, ValueError):
            pass
    return tempfile.TemporaryDirectory(dir=home, prefix=f".tmp-{os.getpid()}-")


def _env() -> dict[str, str]:
    """Nothing of the person's: no keys, and none of the variables that change how DuckDB answers."""
    return {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TZ") if k in os.environ}


def state() -> str:
    """For `mentat doctor`."""
    if not installed():
        return "comes with the first data file"
    return f"doesn't run: {why}" if (why := _answers(program())) else str(program())
