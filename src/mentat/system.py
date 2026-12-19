"""Facts about the machine, and a small command runner."""

from __future__ import annotations

import os
import shlex
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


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


class Runner:
    """Runs commands, or only prints them with dry_run."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run

    def run(self, cmd: list[str] | str, *, check: bool = True, capture: bool = False,
            input: str | None = None, shell: bool = False, env: dict | None = None) -> subprocess.CompletedProcess:
        shown = cmd if isinstance(cmd, str) else " ".join(cmd)
        print(f"  $ {shown}", flush=True)
        if self.dry_run:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        full_env = {**os.environ, **env} if env else None
        return subprocess.run(cmd, check=check, text=True, capture_output=capture, input=input,
                              shell=shell, env=full_env)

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


def os_name() -> str:
    """The OS name the model is told about (agent system prompt)."""
    if sys.platform.startswith("linux"):
        try:
            if "microsoft" in Path("/proc/version").read_text().lower():
                return "Linux on WSL"
        except OSError:
            pass
        return "Linux"
    return {"darwin": "macOS", "win32": "Windows"}.get(sys.platform, sys.platform)
