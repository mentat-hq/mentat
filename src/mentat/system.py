"""Facts about the machine, and a small command runner."""

from __future__ import annotations

import math
import os
import shlex
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path


CGROUPS, OWN_CGROUP = Path("/sys/fs/cgroup"), Path("/proc/self/cgroup")


def _limited(kind: str, mount: Path, own: Path) -> list[tuple[Path, bool]]:
    """The folders that can hold a container's limit for `kind`, and whether they are version 1's."""
    lines: list[str] = []
    with suppress(OSError, ValueError):
        lines = own.read_text().splitlines()
    found = []
    for line in lines:
        _, kinds, path = (line.split(":", 2) + ["", ""])[:3]
        if kinds and kind not in kinds.split(","):
            continue
        top = mount / kind if kinds else mount  # version 1 has a folder for each kind
        at = top / path.strip("/")
        # a limit further up holds too. In a container `path` can be the host's, and only `top` is there
        found += [(folder, bool(kinds)) for folder in (at, *at.parents) if folder.is_relative_to(top)]
    return found


def cpus(mount: Path = CGROUPS, own: Path = OWN_CGROUP) -> int:
    """Processors this process may use. In a container os.cpu_count() is the whole machine's: one rented card had 128, and 16 allowed."""
    may = float(os.cpu_count() or 1)
    with suppress(OSError, AttributeError):  # some systems don't have it, and a sandbox can refuse it
        may = float(len(os.sched_getaffinity(0)))
    for folder, old in _limited("cpu", mount, own):
        with suppress(OSError, ValueError, ArithmeticError):
            quota, period = ((folder / "cpu.cfs_quota_us").read_text(), (folder / "cpu.cfs_period_us").read_text()) if old else (folder / "cpu.max").read_text().split()
            if float(quota) > 0:  # "max" and -1: no limit
                may = min(may, float(quota) / float(period))
    return max(1, math.ceil(may))


def memory(mount: Path = CGROUPS, own: Path = OWN_CGROUP) -> tuple[float | None, float | None]:
    """All the memory this process may use and what is free of it, in MB. In a container /proc/meminfo is the whole machine's."""
    total, free = (detect_ram() or 0) * 1024 or None, None
    with suppress(OSError, StopIteration, ValueError, IndexError):
        free = next(int(line.split()[1]) / 1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    for folder, old in _limited("memory", mount, own):
        limit, used, cached = ("memory.limit_in_bytes", "memory.usage_in_bytes", "total_") if old else ("memory.max", "memory.current", "")
        with suppress(OSError, ValueError, ArithmeticError):
            most = int((folder / limit).read_text()) / 2**20  # "max" is a ValueError; version 1's "no limit" is a huge number
            total, free = min(total or most, most), None if free is None else min(free, most)
            left = most - int((folder / used).read_text()) / 2**20
            with suppress(OSError, ValueError, KeyError):  # files it has read count as used, but go when memory is needed, as MemAvailable has it
                stat = dict(line.split() for line in (folder / "memory.stat").read_text().splitlines())
                left += (int(stat[cached + "inactive_file"]) + int(stat[cached + "active_file"])) / 2**20
            if free is not None:
                free = max(0.0, min(free, left))
    return total, free


@dataclass
class Machine:
    os: str  # "linux", "wsl", "windows", "macos"
    gpu_name: str | None
    vram_gb: float | None
    ram_gb: float | None


def detect_os() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if "microsoft" in platform.uname().release.lower() or os.environ.get("WSL_DISTRO_NAME"):
        return "wsl"
    return "linux"


def parse_nvidia_smi(output: str) -> tuple[str, float] | None:
    """Parse `nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits`.
    With several GPUs, the one with the most memory wins."""
    best: tuple[str, float] | None = None
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            mib = float(parts[1])
        except ValueError:
            continue
        gb = round(mib / 1024, 1)
        if best is None or gb > best[1]:
            best = (parts[0], gb)
    return best


def detect_gpu() -> tuple[str | None, float | None]:
    smi = shutil.which("nvidia-smi")
    if not smi and detect_os() == "wsl" and Path("/usr/lib/wsl/lib/nvidia-smi").exists():
        smi = "/usr/lib/wsl/lib/nvidia-smi"
    if not smi:
        return None, None
    try:
        out = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    found = parse_nvidia_smi(out)
    return found if found else (None, None)


def parse_meminfo(text: str) -> float | None:
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            return round(int(line.split()[1]) / 1024 / 1024, 1)
    return None


def detect_ram() -> float | None:
    try:
        return parse_meminfo(Path("/proc/meminfo").read_text())
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))  # type: ignore[attr-defined]
            return round(stat.ullTotalPhys / 1024**3, 1)
        except Exception:
            return None
    return None


def detect() -> Machine:
    name, vram = detect_gpu()
    return Machine(detect_os(), name, vram, detect_ram())


def log() -> Path:
    """What the programs that the last setup ran had to say."""
    return Path.home() / ".local" / "share" / "mentat" / "setup.log"


class Runner:
    """Runs commands, or only prints them with dry_run."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self._logged = False

    def run(self, cmd: list[str] | str, *, check: bool = True, capture: bool = False, quiet: bool = False,
            input: str | None = None, shell: bool = False, env: dict | None = None, says: str | None = None) -> subprocess.CompletedProcess:
        """`says`: what the person reads instead of the command and its lines ("": nothing). Those show only if it fails, and
        stay in `log()`."""
        shown = cmd if isinstance(cmd, str) else " ".join(cmd)
        if self.dry_run or not quiet and says is None:
            print(f"  $ {shown}", flush=True)
        if self.dry_run:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        full_env = {**os.environ, **env} if env else None
        if says is not None:
            if input is not None or shell or capture:
                raise ValueError("`says` goes with a plain command")
            done = self._behind(cmd, shown, says, full_env)
            if check:
                done.check_returncode()
            return done
        return subprocess.run(cmd, check=check, text=True, capture_output=capture, input=input,
                              shell=shell, env=full_env)

    def _behind(self, cmd: list[str], shown: str, says: str, env: dict | None) -> subprocess.CompletedProcess:
        if cmd[0] == "sudo" and "-n" not in cmd and subprocess.run(["sudo", "-v"], check=False).returncode:
            return subprocess.CompletedProcess(cmd, 1, "", "")  # the password is asked for here, before the seconds count on that line
        live, began, count = bool(says) and sys.stdout.isatty(), time.monotonic(), ""
        with tempfile.TemporaryFile() as out:
            if says:
                print(f"  {says}...", end="" if live else "\n", flush=True)
            typed = None if cmd[0] == "wsl.exe" else subprocess.DEVNULL  # without a console wsl.exe never asks Windows for permission
            try:
                proc = subprocess.Popen(cmd, stdin=typed, stdout=out, stderr=subprocess.STDOUT, env=env)
                while True:
                    try:
                        code = proc.wait(1)
                        break
                    except subprocess.TimeoutExpired:
                        if live:
                            count = f" {time.monotonic() - began:.0f} s"
                            print(f"\r  {says}...{count}", end="", flush=True)
                    except KeyboardInterrupt:
                        with suppress(subprocess.TimeoutExpired):
                            proc.wait(5)  # Ctrl+C reached it too
                        proc.kill()
                        raise
            finally:
                if live:
                    print(flush=True)
            out.seek(0)
            raw = out.read()
        # wsl.exe mixes UTF-16 into UTF-8, and colors a progress bar
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw.replace(b"\0", b"").decode("utf-8", "replace"))
        try:
            log().parent.mkdir(parents=True, exist_ok=True)
            log().touch(0o600)
            with open(log(), "a" if self._logged else "w", encoding="utf-8") as f:
                f.write(f"$ {shown}\n{text}\n[exit {code}]\n")
            self._logged = True
        except OSError:
            pass
        if code:
            lines = (line.rstrip("\r").rpartition("\r")[2] for line in text.strip().split("\n"))  # of a progress bar only its end
            print(f"  [fail] {shown if len(shown) < 200 else shown[:200] + '...'}\n" + "".join(f"    {line}\n" for line in lines), end="", flush=True)
        return subprocess.CompletedProcess(cmd, code, text, "")

    def write(self, path: Path, content: str, *, sudo: bool = False) -> None:
        print(f"  write {path}", flush=True)
        if self.dry_run:
            return
        via = root_via_wsl()
        if sudo and via:  # setup started from Windows: root steps go through `wsl -u root`, no password prompt
            subprocess.run([*via, "sh", "-c", f"mkdir -p {shlex.quote(str(path.parent))} && cat > {shlex.quote(str(path))}"],
                           input=content.encode(), check=True)
        elif sudo and hasattr(os, "geteuid") and os.geteuid() != 0:
            subprocess.run(["sudo", "mkdir", "-p", str(path.parent)], check=True)
            subprocess.run(["sudo", "tee", str(path)], input=content, text=True, check=True,
                           stdout=subprocess.DEVNULL)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)


def root_via_wsl() -> list[str]:
    """Set by the Windows installer (MENTAT_ROOT_VIA_WSL=<distro>): root commands run as `wsl.exe -u root`,
    started from Windows, so nobody types a sudo password and the user does not get passwordless sudo."""
    distro = os.environ.get("MENTAT_ROOT_VIA_WSL")
    return ["wsl.exe", "-d", distro, "-u", "root", "--"] if distro else []


def sudo_prefix(non_interactive: bool = False) -> list[str]:
    via = root_via_wsl()
    if via:
        return via
    if os.name != "posix" or os.geteuid() == 0:  # os.geteuid is Unix-only
        return []
    return ["sudo", "-n"] if non_interactive else ["sudo"]
