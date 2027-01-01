"""DuckDB reads the data files, as its own program in its own process: one pinned release, checked against its sha256.

It is fetched the first time a data file needs it, about 25 MB, and lies in ~/.local/share/mentat/engine/duckdb/<version>/.
A computer without internet gets that folder copied over.
To move to a newer one: change VERSION and BUILDS (pypi.org/project/duckdb-cli has the links), then run the tests.
"""
from __future__ import annotations

import contextlib
import contextvars
import ctypes
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path

from .. import engine, enginebuild, offline, system

VERSION = "2.0.1"
URL = "https://files.pythonhosted.org/packages/"
# System -> the official package that holds the program (link, sha256, bytes)
BUILDS = {
    "linux-x86_64": ("6a/a4/402c39041ccd4a0f6fac4e63ae42215a42d11336bace1278c48541febdf8/duckdb_cli-2.0.1-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
                     "44131cf22c717febcb9bb9f1ae117690f1e2ff6947a3154150ddf2ad40d8b31b", 24763757),
    "linux-aarch64": ("33/f1/88537dac2de8dcf1560eeeaa2da05576abf8c54c6ec8d5f2190a5d6a05ce/duckdb_cli-2.0.1-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
                      "0086b3175b3bb7867fcc26558729c1764b61eb86f968fb14a7a4eac66105e028", 22620255),
}
TIMEOUT = 600
LONGEST = 128 * 1024 - 1  # bytes in one argument, as Linux allows
PAUSE = 600  # seconds after a fetch that failed
_again = 0.0  # when it may be tried in the chat again
_libc = ctypes.CDLL(None) if sys.platform == "linux" else None
INSTEAD: contextvars.ContextVar[Callable | None] = contextvars.ContextVar("instead", default=None)  # answers the questions of one chart among many (together.py)


class DataError(RuntimeError):
    """What went wrong with the data, in words for the model and the person."""


def program() -> Path:
    """Where the program belongs, there or not."""
    return engine.DIR / "duckdb" / VERSION / "duckdb"


def installed() -> bool:
    return os.access(program(), os.X_OK)


def possible() -> bool:
    """Whether it is here or can be fetched. After a failed try not for a while, or a model without internet is sent to it again and again."""
    return installed() or f"{sys.platform}-{platform.machine()}" in BUILDS and not offline.is_on() and time.monotonic() >= _again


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
    global _again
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
        _again = time.monotonic() + PAUSE  # it is here before that matters, or it failed
        home = program().parent.parent
        home.mkdir(parents=True, exist_ok=True)
        with scratch() as tmp:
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


def scratch(home: Path | None = None) -> tempfile.TemporaryDirectory:
    """A folder in `home` that goes away afterwards. Those of a mentat that was killed go away now."""
    home = home or program().parent.parent
    home.mkdir(parents=True, exist_ok=True, mode=0o700)  # a sign-in to a database can come before anything was read here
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
    return {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ} | {"TZ": "UTC"}  # never this computer's zone


def _quoted(value: str, mark: str) -> str:
    if "\0" in value:
        raise DataError("a name or value in the data holds a NUL character")
    return mark + value.replace(mark, mark * 2) + mark


def text(value: str | Path) -> str:
    """A value as SQL text."""
    return _quoted(str(value), "'")


def _pattern(path: str | Path) -> str:
    """The path of one file for DuckDB, which would take [ * ? in it as a pattern for several files."""
    return "".join(f"[{c}]" if c in "[*?" else c for c in str(Path(path).absolute()))


def file(path: str | Path) -> str:
    """A file to read, as SQL text."""
    return text(_pattern(path))


def name(column: str) -> str:
    """A column as SQL."""
    return _quoted(column, '"')


def limits() -> tuple[int, int]:
    """Threads and memory in MB: half of the threads, and at most a quarter of the memory or half of what is free. The model
    and the editor keep theirs."""
    cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 2
    free = 0.0
    with contextlib.suppress(OSError, StopIteration, ValueError):
        free = next(int(line.split()[1]) / 1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable"))
    total = (system.detect_ram() or 4) * 1024
    return max(1, cores // 2), int(max(512, min(8192, total / 4, (free or total) / 2)))


def _settings(files: Iterable[Path], tmp: str) -> str:
    """It may touch the named files and its own scratch folder, nothing else, and the query can't change that."""
    threads, memory = limits()
    allowed = ",".join(f"{file(f)},{text(Path(f).absolute())}" for f in files)  # it looks for both
    return (f"SET autoinstall_known_extensions=false;SET autoload_known_extensions=false;SET threads={threads};SET memory_limit='{memory}MB';"
            f"SET temp_directory={text(tmp)};SET max_temp_directory_size='{shutil.disk_usage(tmp).free // 2_000_000}MB';"
            f"SET allowed_paths=[{allowed}];SET allowed_directories=[{text(tmp)}];SET enable_external_access=false;SET lock_configuration=true;\n")


def _dies_with_mentat() -> None:
    _libc.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG


def _tables(out: str) -> list[list[dict]]:
    """One table per statement that answers with rows, as DuckDB prints them: JSON lists, one after another."""
    read, found, out = json.JSONDecoder(parse_constant=lambda _: None).raw_decode, [], out.strip()  # NaN and infinity: no value
    while out:
        table, end = read(out)
        found.append(table)
        out = out[end:].lstrip()
    return found


def query(sql: str | list[str], files: Iterable[Path] = (), *, write: Path | None = None, timeout: float = TIMEOUT,
          stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None) -> list[list[dict]]:
    """Runs SQL that mentat wrote and returns the rows of each SELECT in it. It can read `files` and write `write`, nothing else.
    SQL over LONGEST goes in as a list of parts, each of whole statements.

    Paths, names and values go in with file(), name() and text(). Sums of whole numbers and decimals come back as text: cast
    them to DOUBLE or BIGINT. Two columns of one name in a SELECT come back as one."""
    files = [Path(f) for f in files]
    if not write and (instead := INSTEAD.get()):
        return instead(sql, files)
    for f in files:
        if not f.is_file():
            raise DataError(f"{f.name} isn't there any more")
    install(say)
    try:
        with scratch() as tmp:
            settings = _settings([*files, *([write] if write else [])], tmp)
            return _run([settings, *([sql] if isinstance(sql, str) else sql)], Path(tmp), timeout, stopped)
    except (OSError, UnicodeError) as e:
        raise DataError(f"DuckDB couldn't start: {e}") from None


def _run(parts: list[str], tmp: Path, timeout: float, stopped: Callable[[], bool]) -> list[list[dict]]:
    if max(len(p.encode()) for p in parts) > LONGEST:
        raise DataError("the question names too many columns at once")
    if any(p.lstrip().startswith(".") for p in parts):  # .shell runs a program and .read opens any file, whatever _settings() allows
        raise DataError("the question starts with a dot, which is a command to DuckDB's program and no SQL")
    # As arguments, never on stdin: there a line in a column's name could end the statement and run a command
    command = [program(), "-no-init", "-no-agent", "-json", "-bail", *(a for p in parts for a in ("-c", p))]
    out, err, end = tmp / "out", tmp / "err", time.monotonic() + timeout
    with out.open("wb") as o, err.open("wb") as e:
        run = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=o, stderr=e, env=_env(), cwd=tmp, preexec_fn=_libc and _dies_with_mentat)
        try:
            while run.poll() is None:
                if stopped():
                    raise DataError("stopped")
                if (now := time.monotonic()) > end:
                    raise DataError(f"reading the data took over {timeout / 60:.0f} minutes and was stopped")
                time.sleep(min(0.1, 0.001 + (now - end + timeout) / 20))  # Popen.wait() looks only every 50 ms, longer than most questions take
        finally:
            if run.poll() is None:
                run.kill()
                run.wait()
    if run.returncode:
        first = err.read_text(encoding="utf-8", errors="replace").strip().split("\n\n")[0]  # after it comes the SQL, which is ours
        raise DataError(" ".join(first.split())[:400] or f"DuckDB ended with code {run.returncode}")
    return _tables(out.read_text(encoding="utf-8"))


def state() -> str:
    """For `mentat doctor`."""
    if not installed():
        return "comes with the first data file"
    return f"doesn't run: {why}" if (why := _answers(program())) else str(program())
