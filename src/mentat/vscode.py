"""VS Code settings."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .system import Runner, sudo_prefix

MENTAT_EXT = "mentat.mentat-agent"
REMOTE_WSL = "ms-vscode-remote.remote-wsl"
OLLAMA_ROOT = "http://127.0.0.1:11434"


def bundled_vsix() -> Path:
    """The VS Code extension to install. An installed wheel carries it (built with the wheel, hatch_build.py);
    a source checkout (editable install) packs it from vscode-extension/ with this install's version."""
    here = Path(__file__).resolve().parent
    packed = here / "ext" / "mentat-agent.vsix"
    src = here.parent.parent / "vscode-extension"
    if packed.is_file() or not (src / "package.json").is_file():
        return packed
    from . import __version__, vsix
    out = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mentat" / "ext" / "mentat-agent.vsix"
    return vsix.build(src, out, __version__)


# Settings that stop VS Code sending usage data or phoning home for updates/extensions.
PRIVACY_SETTINGS = {
    "telemetry.telemetryLevel": "off",
    "telemetry.feedback.enabled": False,
    "workbench.enableExperiments": False,
    "workbench.settings.enableNaturalLanguageSearch": False,
    "update.mode": "none",
    "update.showReleaseNotes": False,
    "extensions.autoCheckUpdates": False,
    "extensions.autoUpdate": False,
}

# Optional settings to hide VS Code's built-in Copilot chat and inline prompts.
COPILOT_DISABLE_SETTINGS = {
    "chat.disableAIFeatures": True,
    "chat.commandCenter.enabled": False,
    "github.copilot.enable": {"*": False},
}


# Oldest VS Code the extensions accept.
MIN_VERSION = (1, 106, 0)


# ---------- finding and installing VS Code ----------

def _windows_localappdata_from_wsl() -> Path | None:
    try:
        raw = subprocess.run(["cmd.exe", "/c", "echo %LOCALAPPDATA%"], capture_output=True, text=True,
                             timeout=20, cwd="/mnt/c").stdout.strip()
        if raw and "%" not in raw:
            out = subprocess.run(["wslpath", "-u", raw], capture_output=True, text=True, timeout=10).stdout.strip()
            return Path(out) if out else None
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def wsl_code_candidates(localappdata: Path | None, mnt: Path = Path("/mnt/c")) -> list[Path]:
    """Where Windows VS Code's WSL launcher (bin/code, a shell script) can live, best guess first.
    Used when Windows paths aren't on the WSL PATH (appendWindowsPath=false)."""
    rel = Path("Programs/Microsoft VS Code/bin/code")
    cands = [localappdata / rel] if localappdata else []
    cands += sorted(mnt.glob("Users/*/AppData/Local/Programs/Microsoft VS Code/bin/code"))
    cands.append(mnt / "Program Files/Microsoft VS Code/bin/code")
    seen, out = set(), []
    for c in cands:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def find_code(os_name: str | None = None) -> str | None:
    found = shutil.which("code")
    if found:
        return found
    if os.name == "nt":
        for cand in (
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/bin/code.cmd",
            Path("C:/Program Files/Microsoft VS Code/bin/code.cmd"),
        ):
            if cand.exists():
                return str(cand)
    elif os_name == "wsl" or os.environ.get("WSL_DISTRO_NAME"):
        for cand in wsl_code_candidates(_windows_localappdata_from_wsl()):
            if cand.exists():
                return str(cand)
    return None


def parse_version(text: str) -> tuple[int, ...] | None:
    """First line of `code --version`, e.g. '1.151.0' -> (1, 151, 0)."""
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", first)
    return tuple(int(x) for x in m.groups()) if m else None


def code_version(code: str) -> tuple[int, ...] | None:
    try:
        out = subprocess.run(code_cmd(code, "--version"), capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_version(out.stdout)


def fmt(v: tuple[int, ...]) -> str:
    return ".".join(map(str, v))


WINGET_UPGRADE = ["winget", "upgrade", "-e", "--id", "Microsoft.VisualStudioCode", "--silent",
                  "--accept-package-agreements", "--accept-source-agreements"]


def check_version(r: Runner, code: str, os_name: str, ask) -> None:
    """Warn if VS Code is too old for the extensions; offer to update it (never without a yes).
    `ask(question) -> bool` decides; on WSL the update has to happen on Windows, so only advise."""
    if r.dry_run:
        print(f"  (would check VS Code is {fmt(MIN_VERSION)} or newer)")
        return
    v = code_version(code)
    if v is None:
        print("  [warn] couldn't read the VS Code version; continuing")
        return
    if v >= MIN_VERSION:
        print(f"  [ok]   VS Code {fmt(v)}")
        return
    print(f"  [warn] VS Code {fmt(v)} is older than {fmt(MIN_VERSION)}; the mentat extension won't install on it.")
    if os_name == "wsl":
        print("         Update VS Code on Windows (Help > Check for Updates, or in PowerShell:\n"
              "         winget upgrade -e --id Microsoft.VisualStudioCode), then run setup again.")
        return
    if not ask("  Update VS Code now? Close any open VS Code windows first."):
        print("         Skipped. The extension install below will probably fail.")
        return
    if os_name == "windows":
        r.run(WINGET_UPGRADE, check=False)
    else:
        install_linux(r)
    v2 = code_version(code)
    print(f"  [{'ok' if v2 and v2 >= MIN_VERSION else 'warn'}]   VS Code now {fmt(v2) if v2 else 'unknown'}")


def install_linux(r: Runner) -> None:
    """Install VS Code from Microsoft's official package (Debian/Ubuntu or Fedora/RHEL)."""
    if shutil.which("apt-get"):
        url, suffix, cmd = ("https://update.code.visualstudio.com/latest/linux-deb-x64/stable", ".deb",
                            ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q"])
    elif shutil.which("dnf"):
        url, suffix, cmd = ("https://update.code.visualstudio.com/latest/linux-rpm-x64/stable", ".rpm",
                            ["dnf", "install", "-y"])
    else:
        raise RuntimeError("Install VS Code from https://code.visualstudio.com, then run setup again.")
    with tempfile.TemporaryDirectory() as tmp:
        pkg = Path(tmp) / f"code{suffix}"
        r.run(["curl", "-fsSL", url, "-o", str(pkg)])
        r.run([*sudo_prefix(), *cmd, str(pkg)])


def code_cmd(code: str, *args: str) -> list[str]:
    # .cmd shims on Windows need cmd.exe to run.
    return (["cmd", "/c", code] if code.lower().endswith(".cmd") else [code]) + list(args)


def extensions(code: str) -> list[str]:
    try:
        out = subprocess.run(code_cmd(code, "--list-extensions"), capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line.strip().lower() for line in out.stdout.splitlines() if line.strip()]


def extension_versions(code: str) -> dict[str, str] | None:
    """Installed extensions and their versions. None: VS Code's list couldn't be read."""
    try:
        out = subprocess.run(code_cmd(code, "--list-extensions", "--show-versions"), capture_output=True,
                             text=True, check=True, timeout=60)  # the panel's Update button waits 180 s
    except (OSError, subprocess.SubprocessError):
        return None
    pairs = (line.strip().lower().partition("@") for line in out.stdout.splitlines())
    return {name: version for name, at, version in pairs if at}


def install_extension(r: Runner, code: str, ext: str) -> None:
    r.run(code_cmd(code, "--install-extension", ext, "--force"))


def update_phone_copy(r: Runner, ext: str) -> bool | None:
    """Install the extension into the VS Code page for the phone (scripts/phone/setup.sh), which keeps its own
    copy. None: no page is set up here. False: it is, but the install didn't work; the desktop's went through."""
    home = Path.home()
    if not (home / ".config/systemd/user/mentat-web.service").is_file():
        return None
    servers = sorted((home / ".vscode/cli/serve-web").glob("*/bin/code-server"), key=lambda p: p.stat().st_mtime)
    if not servers:
        return False
    data = home / ".local/share/mentat-web/server"
    cmd = [str(servers[-1]), "--server-data-dir", str(data), "--extensions-dir", str(data / "extensions"),
           "--install-extension", ext, "--force"]
    print("  $ " + " ".join(cmd), flush=True)
    try:
        if not r.dry_run:
            subprocess.run(cmd, check=True, timeout=90)  # the panel's Update button waits 180 s for everything
    except (OSError, subprocess.SubprocessError):
        return False
    return True


# ---------- JSON with comments (VS Code settings) ----------

def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments (outside strings) and trailing commas."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(c)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def merge_json_file(path: Path, updates: dict, r: Runner) -> bool:
    """Merge top-level keys into a JSON(C) file. Returns False (and leaves the file alone)
    if the existing file can't be parsed. Keeps a .bak copy of the old file."""
    data: dict = {}
    if path.exists():
        raw = path.read_text(encoding="utf-8")
        if raw.strip():
            try:
                data = json.loads(strip_jsonc(raw))
            except json.JSONDecodeError:
                print(f"  ! could not parse {path}; left unchanged")
                return False
            if not isinstance(data, dict):
                return False
        if data.get("extensions.autoUpdate") == "off":  # what VS Code itself makes of false (seen in 1.125, not 1.120)
            updates = {k: v for k, v in updates.items() if k != "extensions.autoUpdate" or v is not False}
        if not r.dry_run and all(data.get(k) == v for k, v in updates.items()):
            return True
        if not r.dry_run:
            shutil.copy2(path, path.with_name(path.name + ".bak"))
    data.update(updates)
    r.write(path, json.dumps(data, indent=2) + "\n")
    return True


def user_settings_path(os_name: str) -> Path | None:
    if os_name == "windows":
        return Path(os.environ["APPDATA"]) / "Code/User/settings.json"
    if os_name == "macos":
        return Path.home() / "Library/Application Support/Code/User/settings.json"
    if os_name == "linux":
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Code/User/settings.json"
    if os_name == "wsl":
        # The VS Code window runs on Windows; its user settings live there.
        try:
            appdata = subprocess.run(["cmd.exe", "/c", "echo %APPDATA%"], capture_output=True, text=True,
                                     timeout=20, cwd="/mnt/c").stdout.strip()
            if appdata and "%" not in appdata:
                win = subprocess.run(["wslpath", "-u", appdata], capture_output=True, text=True,
                                     timeout=10).stdout.strip()
                return Path(win) / "Code/User/settings.json"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None



def vscode_running(os_name: str) -> bool:
    """True if VS Code (or its WSL server) is open."""
    if os_name == "windows":
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Code.exe"], capture_output=True, text=True).stdout
        return "Code.exe" in out
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            cmd = proc.read_bytes().replace(b"\0", b" ").decode(errors="ignore")
        except OSError:
            continue
        if ".vscode-server/" in cmd or "/share/code/code" in cmd or "/code/code " in cmd or "Visual Studio Code" in cmd:
            return True
    return False
