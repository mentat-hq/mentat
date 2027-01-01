"""The llama.cpp build mentat installs: one pinned release, each archive checked against its sha256.

    mentat engine install      # into ~/.local/share/mentat/engine/llama.cpp/<build>/

To move to a newer build: change BUILD and the checksums, then run a chat, a worker task and an image on it.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import platform
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from . import system, trust
from .system import Runner, sudo_prefix

BUILD = "b13638"
CANT = "this computer's processor can't run the model engine"
URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/"
_BIN = f"llama-{BUILD}-bin-ubuntu-"
# Kind -> archives (name, sha256, bytes). The second CUDA one holds NVIDIA's libraries, so no CUDA install is needed.
ARCHIVES = {
    "cuda": [(f"{_BIN}cuda-12.8-x64.tar.gz", "731fc12e9d2a0ec4e093776199873b2fab71f63f67a8da2c449eb01be0be9d3f", 255050836),
             (f"cudart-{_BIN}cuda-12.8-x64.tar.gz", "c0866f334021f2a8c39e9bccd79946ca3657b97d5f3c712b0da4f54efd58b751", 594373753)],
    "vulkan": [(f"{_BIN}vulkan-x64.tar.gz", "e5cccb60b9e434a8a45cd838684c584ea2aa761d6d855e194241283645d9095d", 29499624)],
    "cpu": [(f"{_BIN}x64.tar.gz", "62c807f09f4450e346cbd288115e13950ff49f4ff8ad6bf86650ed4eb7aa09e4", 24813799)],
}


def kind() -> str:
    """Which build fits this machine. Vulkan covers AMD and Intel cards, and needs the system's own Vulkan loader."""
    if sys.platform != "linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise RuntimeError("mentat can download llama.cpp only for Linux and WSL on x86-64, for now")
    if system.detect_gpu()[0]:
        return "cuda"
    cards = [p.read_text().strip() for p in Path("/sys/class/drm").glob("card*/device/vendor")]
    loader = any(Path(d, "libvulkan.so.1").exists() for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib"))
    return "vulkan" if loader and "0x1002" in cards else "cpu"  # an AMD card; Intel's built-in graphics aren't faster


def _bar(done: int, size: int) -> None:
    print(f"\r  {done / 1e6:5.0f} / {size / 1e6:.0f} MB", end="\n" if done >= size else "", flush=True)


def fetch(url: str, sha: str, size: int, dest: Path, progress: Callable[[int, int], None] | None = None) -> None:
    """One file of a known size and checksum, or a RuntimeError that says why not."""
    host, got, done = urlsplit(url).netloc, hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=120, context=trust.web()) as resp, open(dest, "wb") as out:
            while done <= size and (chunk := resp.read(4 << 20)):
                out.write(chunk)
                got.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, size)
    except OSError as e:
        raise RuntimeError(f"the download from {host} failed ({e}); try again") from None
    if done < size:
        raise RuntimeError(f"the download from {host} was cut off after {done / 1e6:.0f} MB; try again")
    if got.hexdigest() != sha:
        raise RuntimeError(f"checksum mismatch for {url.rsplit('/', 1)[1]}; nothing was installed")


def copy_it(folder: Path, more: str = "") -> str:
    """What a download that failed says last, for a computer without internet (docs/offline.md)."""
    return f"No internet here? Copy the folder {folder} from a computer that has it{more}"


def missing_libraries() -> str:
    """What to do about system libraries that the build needs and this computer lacks (a bare Linux, a new WSL), or ''."""
    def there(name: str) -> bool:
        try:
            ctypes.CDLL(name)
            return True
        except OSError:
            return False
    names = [n for n in ("libgomp.so.1", "libstdc++.so.6") if not there(n)]
    return (f"llama.cpp needs {' and '.join(names)}, missing on this computer. Install with: sudo "
            + ("dnf install libgomp libstdc++" if shutil.which("dnf") and not shutil.which("apt-get")
               else "apt-get install libgomp1 libstdc++6")) if names else ""


def system_libraries(r: Runner) -> None:
    """Install them if they are missing; sudo is asked for only then. install() says so if that didn't work."""
    if not missing_libraries():
        return
    if shutil.which("apt-get"):
        r.run([*sudo_prefix(), "apt-get", "update", "-q"], check=False, says="Reading the list of packages")
        r.run([*sudo_prefix(), "apt-get", "install", "-y", "libgomp1", "libstdc++6"], check=False, says="Installing two libraries that the engine needs")
    elif shutil.which("dnf"):
        r.run([*sudo_prefix(), "dnf", "install", "-y", "libgomp", "libstdc++"], check=False, says="Installing two libraries that the engine needs")


def _runs(server: Path, what: str) -> str:
    """Why this build can't be used here, or ''."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLAMA_", "LD_"))}
    try:
        out = subprocess.run([server, "--list-devices"], capture_output=True, text=True, timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    if out.returncode == -signal.SIGILL:
        return CANT
    if out.returncode:
        return ((out.stderr or out.stdout).strip().splitlines() or [f"exit code {out.returncode}"])[-1]
    name = {"cuda": "CUDA0:", "vulkan": "Vulkan0:"}.get(what, "")  # the log on stderr names CUDA with no GPU too
    return "" if name in out.stdout else f"it doesn't see the GPU ({name[:-2]})"


def install(root: Path, what: str = "") -> str:
    """Put the pinned build in root/<BUILD>, unless it is there and runs. Swapped in whole, after it was tried."""
    what, dest = what or kind(), root / BUILD
    if (dest / "llama-server").exists() and not _runs(dest / "llama-server", what):
        return f"llama.cpp {BUILD} is already installed"
    if why := missing_libraries():  # before the download, which would only fail at its first start
        raise RuntimeError(why)
    root.mkdir(parents=True, exist_ok=True)
    need = 4 * sum(size for *_, size in ARCHIVES[what])  # the archive, and what comes out of it
    if (free := shutil.disk_usage(root).free) < need:
        raise RuntimeError(f"not enough disk space: the llama.cpp build needs {need / 1e9:.1f} GB in {root} while it installs, and {free / 1e9:.1f} GB are free. Make room, then try again")
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".new-") as tmp:
        build = Path(tmp, "build")
        build.mkdir()
        for name, sha, size in ARCHIVES[what]:
            print(f"  {name}")
            archive = Path(tmp, "archive.tar.gz")
            try:
                fetch(URL + name, sha, size, archive, _bar)
            except RuntimeError as e:
                raise RuntimeError(f"{e}. {copy_it(dest, ' and the same kind of graphics card')}") from None
            with tarfile.open(archive) as tar:
                # Nothing outside the folder. Python before 3.11.4 has no filter; the checksum already vouches for the file
                tar.extractall(Path(tmp, "out"), **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
            archive.unlink()
            for f in Path(tmp, "out").glob("*/*"):
                f.rename(build / f.name)
            shutil.rmtree(Path(tmp, "out"))
        why = _runs(build / "llama-server", what)
        if why and what == "vulkan":  # no working Vulkan driver for the card: slower beats nothing
            print(f"  {why}. Using the CPU build.")
            return install(root, "cpu")
        if why:
            raise RuntimeError(f"{why}: it lacks something that the downloaded llama.cpp uses" if why == CANT else
                               f"the downloaded llama.cpp doesn't run here, so it wasn't installed: {why.rstrip('.')}. Update this computer's system"
                               f"{'' if what == 'cpu' else ' and its graphics driver'}, then try again")
        if dest.exists():
            dest.rename(Path(tmp, "old"))
        build.rename(dest)
    return f"llama.cpp {BUILD} installed ({what})"
