"""A table of a mentat file that a Python script beside it makes: `"from": {"script": "rms.py", "reads": ["lots.csv"], "writes": "rms.csv"}`.
`"tables": ["runs"]` gives it other tables of the same file, also from a database, which mentat reads itself: they lie beside the script as runs.parquet.

Anybody can have written that script, so it runs only in a sandbox of its own, and only after the person said yes to this very text with these `reads` and `tables`. It sees those files, a fixed
set of packages (scripts.lock) and the system's programs. It has no network, and what it writes goes into a folder that is thrown away: mentat takes the files in `writes` out of it.
They are kept like the rows of a database, so the script runs again only when it, what it reads or the packages changed, or when the person asks for it."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import data, duck
from .analysis import Bad
from .drivers import Driver
from .readonly import ReadError
from .winsql import clean

FORMAT = 1  # of what is kept: a higher one runs all scripts again
VERSIONS = 2  # of a script's table that stay
LONGEST = 10_000_000  # bytes of a script; a notebook holds its pictures too
FILES = 20_000  # in a folder that it reads, and in all that it writes
MOST, FREE = 5_000_000_000, 1_000_000_000  # bytes that it may write, and that stay free on the disk
SPARE = 500_000_000  # bytes of memory that stay free
LOOK = 0.25  # seconds between two looks at that
PACKAGES = Driver("scripts", "pandas", "Python packages for scripts", "300 MB", "import sys; sys.path.insert(0, sys.argv[1]); import matplotlib, openpyxl, plotly, pyarrow.parquet, seaborn, sklearn, statsmodels.api, xgboost")
NAMED = "pandas, numpy, scipy, pyarrow, scikit-learn, statsmodels, xgboost, matplotlib, seaborn, plotly and openpyxl"
# Limits come first: in the sandbox nothing can raise them again. Then the cells, as one module, so that what they define can be pickled.
_RUNNER = """import json, multiprocessing, os, random, resource, sys, traceback, types
for what, most in ((resource.RLIMIT_AS, int(sys.argv[1])), (resource.RLIMIT_FSIZE, int(sys.argv[2])), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_NPROC, 8000)):
    resource.setrlimit(what, (most, most))
os.nice(10)
multiprocessing.set_start_method("fork")  # the other ways would look for the script as a file
with open("/in/code.json", encoding="utf-8") as f:
    cells = json.load(f)
import numpy
random.seed(0)
numpy.random.seed(0)
main = sys.modules["__main__"] = types.ModuleType("__main__")
main.__dict__.update(__file__=sys.argv[3], display=print)
sys.argv[:] = [sys.argv[3]]
try:
    for name, code in cells:
        exec(compile(code, name, "exec", dont_inherit=True), main.__dict__)
except Exception as e:
    names = {name for name, _ in cells}
    lines = [(f.lineno, f.filename) for f in traceback.extract_tb(e.__traceback__) if f.filename in names]
    if isinstance(e, SyntaxError) and e.filename in names:
        lines.append((e.lineno, e.filename))
    where = "line %s of %s: " % lines[-1] if lines else ""
    print("\\n" + " ".join(f"{where}{type(e).__name__}: {e}"[:600].split()), file=sys.stderr)
    sys.exit(1)
"""


def _lines(text: str) -> str:
    """With the ends of lines that everybody sees as such: for Python a lone carriage return is one too."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


@dataclass(frozen=True)
class Script:
    """What the person says yes to."""
    name: str
    code: bytes
    reads: tuple[str, ...]
    tables: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return hashlib.sha256(json.dumps([hashlib.sha256(self.code).hexdigest(), sorted(self.reads), *([sorted(self.tables)] if self.tables else [])]).encode()).hexdigest()

    def cells(self) -> list[tuple[str, str]]:
        """Its text, or for a notebook each cell of code, without the lines that only a notebook understands."""
        if not self.name.endswith(".ipynb"):
            return [(self.name, _lines(self.code.decode("utf-8-sig")))]
        out = []
        for n, cell in enumerate(json.loads(self.code)["cells"], 1):
            code = _lines("".join(cell["source"]))
            if cell["cell_type"] == "code" and (not code.startswith("%%") or code.startswith(("%%time", "%%capture"))):
                out.append((f"cell {n}", "\n".join("" if line.startswith(("%", "!")) else line for line in code.split("\n"))))
        return out


# ---- the person's yes ----
def _yes() -> Path:
    return data.folder().parent / "scripts.json"  # in mentat's own folder, which Sietch keeps closed


def allowed(s: Script) -> bool:
    try:
        return s.key in json.loads(_yes().read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False


def allow(s: Script, save: Callable[[Path, dict], None]) -> None:
    try:
        every = json.loads(_yes().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        every = {}
    _yes().parent.mkdir(parents=True, exist_ok=True)
    save(_yes(), (every if isinstance(every, dict) else {}) | {s.key: s.name})


# ---- a run ----
def source(run, said: dict, plan, at: str) -> tuple[object, Callable[[], data.Table]]:
    """For run.SOURCES. Tables of one script with the same `reads` come from one run of it, so that they always fit together."""
    name, reads, given = said["script"], sorted(said.get("reads", [])), sorted(said.get("tables", []))
    try:
        script, before = _read(run, said), _states(run, reads)
    except ReadError as e:
        raise Bad(at, str(e)) from None
    run.hashes[name] = hashlib.sha256(script.code).hexdigest()
    group = json.dumps([FORMAT, name, script.key, PACKAGES.folder().name, before, *([run.ready[n][0] for n in given])])
    version = {t["from"]["writes"]: f"{group}\n{t['from']['writes']}" for t in plan.f["tables"].values() if t["from"].get("script") == name and sorted(t["from"].get("reads", [])) == reads and sorted(t["from"].get("tables", [])) == given}
    mine, came = said["writes"], run.scripts.setdefault(group, {})

    def kept(file: str, make: Callable | None = None) -> data.Table:
        return data.once(version[file], f"{plan.f['id']}/{name} {file}", make, run.home, run.stopped, run.say, VERSIONS, make is not None)
    if run.most is not None and not data.kept(version[mine], run.home):
        raise data.Wait
    if not came and run.most is None and (run.ways.again or not all(data.kept(v, run.home) for v in version.values())):
        try:
            run.ways.script(script)
            with duck.scratch(run.home or data.folder()) as tmp:
                _run(run, script, Path(tmp))
                if _states(run, reads) != before:
                    raise ReadError(f"What {name} reads changed while it ran. Run it again.")
                for file in version:
                    try:
                        came[file] = kept(file, _taken(name, Path(tmp, "work", file)))
                    except duck.DataError as e:
                        came[file] = str(e)
        except (ReadError, OSError) as e:
            came |= dict.fromkeys(version, str(e))
        if run.stopped():
            raise duck.DataError("stopped")
    got = came.get(mine) or kept(mine)
    if isinstance(got, str):
        raise Bad(at, got)
    return [version[mine], got.read], lambda: got


def _read(run, said: dict) -> Script:
    name = said["script"]
    try:
        code = _found(run, name).read_bytes()
    except OSError as e:
        raise ReadError(f"{name} can't be read: {e.strerror}.") from None
    if len(code) > LONGEST:
        raise ReadError(f"{name} is too large for a script.")
    s = Script(name, code, *(tuple(sorted(said.get(k, []))) for k in ("reads", "tables")))
    try:
        s.cells()
    except (ValueError, KeyError, TypeError):
        raise ReadError(f"{name} is no {'notebook' if name.endswith('.ipynb') else 'text'} that mentat can read.") from None
    return s


def unasked(run, f: dict) -> Script | None:
    """The first script of the file that has no yes yet. One that can't be read says so in the run."""
    for t in f["tables"].values():
        if t["from"].get("script"):
            try:
                s = _read(run, t["from"])
            except (ReadError, duck.DataError):
                continue
            if not allowed(s):
                return s
    return None


def _found(run, name: str) -> Path:
    try:
        path = run.find(name).resolve()
        path.stat()
    except OSError:
        raise ReadError(f"there is no {name} beside the mentat file.") from None
    if path != (here := run.folder.resolve() / name) and here.exists():  # elsewhere only as the window finds it, which checks that place
        raise ReadError(f"{name} is a link to another place, which a script can't follow.")
    return path


def _states(run, reads: list[str]) -> list:
    """What tells whether a file, or one in a folder, changed."""
    out = []
    for name in reads:
        path, inside = _found(run, name), []
        for at, _, files in os.walk(path):
            inside += [[os.path.relpath(p, path), s.st_size, s.st_mtime_ns] for p in (os.path.join(at, f) for f in files) for s in [os.lstat(p)]]
            if len(inside) > FILES:
                raise ReadError(f"{name} holds more than {FILES:,} files.")
        was = path.stat()
        out.append([str(path), sorted(inside)] if path.is_dir() else [str(path), was.st_size, was.st_mtime_ns])
    return out


def _taken(script: str, file: Path) -> Callable[[Path, Path, Callable], dict]:
    """For data.once, when nothing of the script runs any more. What lies there is read like any file that a stranger sent."""
    def make(tmp: Path, to: Path, ask: Callable) -> dict:
        try:
            plain = stat.S_ISREG(file.lstat().st_mode)
        except OSError:
            plain = False
        if not plain:
            raise duck.DataError(f"{script} ran, but it didn't write {file.name}.")
        if file.suffix == ".parquet":
            file.rename(to)
            about = data._parquet(to, tmp, to, ask)
        else:
            about = data._text(file, tmp, to, ask)
        return about | {"direct": False, "read": time.time()}
    return make


def _argv(run, s: Script, top: Path) -> list[str]:
    from .. import approvals, sietch
    if not approvals._read_only_works():
        raise ReadError(f"{s.name} runs only in Sietch, and that doesn't work here. {sietch.missing()}".strip() + ".")
    python, base = Path(sys.executable).resolve(), Path(sys.base_prefix).resolve()
    if Path.home().is_relative_to(base):  # all of it would be open to the script
        raise ReadError(f"mentat's Python lies in {base}, which holds your own files too, so no script can run with it.")
    binds = ["--ro-bind", str(base), str(base), "--ro-bind", str(PACKAGES.install(run.say)), "/packages", "--ro-bind", str(top / "in"), "/in", "--bind", str(top / "work"), "/work",
             "--tmpfs", "/dev/shm"]  # where programs that work together meet, as of scikit-learn
    for name in s.reads:
        path = _found(run, name)
        hidden = sietch.secrets_in(path) if path.is_dir() else [path] if sietch.secret_name(path.name) else []
        if hidden is None:
            raise ReadError(f"{name} is too big to look through for passwords, so {s.name} can't have it.")
        binds += ["--ro-bind", str(path), f"/work/{name}", *(w for p in hidden for w in ("--ro-bind", "/dev/null", str(Path("/work", name, p.relative_to(path)))))]
    binds += [w for n in s.tables for w in ("--ro-bind", str(run.ready[n][1].resolve()), f"/work/{n}.parquet")]
    memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") * 3 // 4
    command = shlex.join([str(python), "-P", "-s", "-S", "/in/runner.py", str(memory), str(MOST), s.name])
    return approvals._read_only_argv(f"HOME=/work/.home TMPDIR=/work/.home MPLBACKEND=Agg PYTHONPATH=/packages PYTHONHASHSEED=0 exec {command}", [], Path("/work"), binds)


def _run(run, s: Script, top: Path) -> None:
    """Until its end, or ReadError with what it stopped at."""
    from .fetched import Progress
    for name in ("in", "work", "work/.home"):
        (top / name).mkdir()
    (top / "in/runner.py").write_text(_RUNNER, encoding="utf-8")
    (top / "in/code.json").write_text(json.dumps(s.cells()), encoding="utf-8")
    argv, why, over, far, ends = _argv(run, s, top), "", False, Progress(run.ways.progress, f"{s.name} is running"), time.monotonic() + data.TIMEOUT
    far.came(0, None)
    with open(top / "said", "w+b") as said:
        ran = subprocess.Popen(argv, cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said, start_new_session=True)
        try:
            while not why:
                try:
                    ran.wait(LOOK)
                    over = True
                    break
                except subprocess.TimeoutExpired:
                    far.tick()
                    why = "stopped" if run.stopped() else "It took over an hour" if time.monotonic() > ends else _full(top)
        finally:
            ran.kill()  # and with it all that it started
            ran.wait()
            gone = time.monotonic() + 5
            while not over and (top / "work").exists() and time.monotonic() < gone:  # the last of them may still write for a moment
                shutil.rmtree(top / "work", ignore_errors=True)
                time.sleep(0.05)
        said.seek(max(0, said.seek(0, 2) - 4000))
        last = clean((said.read().decode(errors="replace").strip().splitlines() or [""])[-1])[:400]
    if why or ran.returncode:
        more = f" mentat runs scripts with {NAMED}." if "ModuleNotFoundError" in last else ' A script sees only the files that stand under "reads", and tables under "tables".' if "FileNotFoundError" in last else ""
        raise ReadError(f"{s.name} stopped. {why or last and f'It says: {last}' or 'It ended without a word, as when the memory is used up'}".rstrip(".") + "." + more)


def _full(top: Path) -> str:
    """Whether it wrote too much. A folder that it closed could hide how much."""
    size, files, closed = 0, 0, []
    for at, folders, names in os.walk(top, onerror=closed.append):
        files += len(folders) + len(names)
        for n in names:
            try:
                size += os.lstat(os.path.join(at, n)).st_size
            except OSError:
                continue
        if size > MOST or files > FILES:
            return f"It wrote more than {MOST // 10**9} GB or {FILES:,} files"
    if any(isinstance(e, PermissionError) for e in closed):
        return "It closed a folder that it writes in"
    with open("/proc/meminfo") as f:
        left = next((int(line.split()[1]) * 1024 for line in f if line.startswith("MemAvailable")), SPARE)
    return "The memory is nearly used up" if left < SPARE else "The disk is nearly full" if shutil.disk_usage(top).free < FREE else ""
