"""VS Code, the Cline extension, and their settings."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .system import Runner, sudo_prefix

CLINE = "saoudrizwan.claude-dev"
MENTAT_EXT = "mentat.mentat-agent"
REMOTE_WSL = "ms-vscode-remote.remote-wsl"
OLLAMA_ROOT = "http://127.0.0.1:11434"


def bundled_vsix() -> Path:
    return Path(__file__).resolve().parent / "ext" / "mentat-agent.vsix"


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

# Cline auto-approves reads, edits, all commands, browser and MCP by default. Ask instead,
# except for reading files inside the project.
SAFE_APPROVAL_ACTIONS = {
    "readFiles": True,
    "readFilesExternally": False,
    "editFiles": False,
    "editFilesExternally": False,
    "executeSafeCommands": False,
    "executeAllCommands": False,
    "useBrowser": False,
    "useMcp": False,
}


# Oldest VS Code the extensions accept (Cline 4.1 declares engines.vscode ^1.101.0).
MIN_VERSION = (1, 101, 0)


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
    print(f"  [warn] VS Code {fmt(v)} is older than {fmt(MIN_VERSION)}; Cline won't install on it.")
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


def install_extension(r: Runner, code: str, ext: str) -> None:
    r.run(code_cmd(code, "--install-extension", ext, "--force"))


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
        return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Code/User/settings.json"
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


# ---------- Cline configuration ----------
# Cline keeps its provider choice in ~/.cline/data (shared by the extension, CLI and SDK).
# These are the same files and keys `ollama launch cline --config` writes.

def cline_dir() -> Path:
    return Path(os.environ.get("CLINE_DATA_DIR", Path.home() / ".cline" / "data"))


def cline_providers(existing: dict, model: str, now: str) -> dict:
    cfg = dict(existing)
    cfg["version"] = 1
    cfg["lastUsedProvider"] = "ollama"
    providers = dict(cfg.get("providers") or {})
    entry = dict(providers.get("ollama") or {})
    settings = dict(entry.get("settings") or {})
    settings.pop("apiKey", None)
    settings.update({"provider": "ollama", "model": model, "baseUrl": OLLAMA_ROOT + "/v1"})
    entry.update({"settings": settings, "updatedAt": now, "tokenSource": "manual"})
    providers["ollama"] = entry
    cfg["providers"] = providers
    return cfg


def cline_global_state(existing: dict, model: str, context: int | None = None,
                       safe_approvals: bool = True) -> dict:
    cfg = dict(existing)
    cfg.update({
        "ollamaBaseUrl": OLLAMA_ROOT,
        "actModeApiProvider": "ollama",
        "actModeOllamaModelId": model,
        "actModeOllamaBaseUrl": OLLAMA_ROOT,
        "planModeApiProvider": "ollama",
        "planModeOllamaModelId": model,
        "planModeOllamaBaseUrl": OLLAMA_ROOT,
        "welcomeViewCompleted": True,
        # Cline only skips usage reporting when this says "disabled".
        "telemetrySetting": "disabled",
        # No catalogue of add-on (MCP) tools fetched from Cline's servers.
        "mcpMarketplaceEnabled": False,
    })
    if context:  # context window Cline asks Ollama for; match the server setting
        cfg["ollamaApiOptionsCtxNum"] = str(context)
    if safe_approvals:
        old = cfg.get("autoApprovalSettings") if isinstance(cfg.get("autoApprovalSettings"), dict) else {}
        cfg["autoApprovalSettings"] = {
            "version": int(old.get("version", 1)) + 1,
            "enabled": True,
            "favorites": old.get("favorites", []),
            "maxRequests": old.get("maxRequests", 20),
            "actions": dict(SAFE_APPROVAL_ACTIONS),
            "enableNotifications": old.get("enableNotifications", False),
        }
        # These legacy switches make Cline turn every approval back on at startup.
        cfg["yoloModeToggled"] = False
        cfg["autoApproveAllToggled"] = False
    return cfg


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def configure_cline(r: Runner, model: str, context: int | None = None, safe_approvals: bool = True) -> None:
    d = cline_dir()
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    prov_path, state_path = d / "settings" / "providers.json", d / "globalState.json"
    r.write(prov_path, json.dumps(cline_providers(_load(prov_path), model, now), indent=2) + "\n")
    r.write(state_path, json.dumps(cline_global_state(_load(state_path), model, context, safe_approvals), indent=2) + "\n")
    # Cline resets telemetrySetting from this shared file at every start, so opt out here too.
    shared = d / "settings" / "global-settings.json"
    r.write(shared, json.dumps({**_load(shared), "telemetryOptOut": True}, indent=2) + "\n")


def vscode_running(os_name: str) -> bool:
    """True if VS Code (or its WSL server, where Cline runs) is open. Cline keeps its settings in
    memory and saves them over the file later, so changes made while it runs are lost."""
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


def cline_problems() -> list[str]:
    """Cline settings that mentat turned off but are on again."""
    g = _load(cline_dir() / "globalState.json")
    if not g:
        return []
    found = []
    shared = _load(cline_dir() / "settings" / "global-settings.json")
    if g.get("telemetrySetting") != "disabled" or shared.get("telemetryOptOut") is not True:
        found.append("Cline usage reporting (telemetry) is on")
    actions = (g.get("autoApprovalSettings") or {}).get("actions") or {}
    risky = [k for k, v in actions.items() if v and not SAFE_APPROVAL_ACTIONS.get(k)]
    if risky or g.get("yoloModeToggled") or g.get("autoApproveAllToggled"):
        found.append("Cline auto-approves without asking: " + (", ".join(risky) or "everything (YOLO mode)"))
    if g.get("mcpMarketplaceEnabled") is not False:
        found.append("Cline's MCP marketplace is on (fetched from Cline's servers)")
    return found


def cline_model() -> str | None:
    """The Ollama model Cline is set to, or None if Cline isn't pointed at Ollama."""
    prov = _load(cline_dir() / "settings" / "providers.json")
    if prov.get("lastUsedProvider") == "ollama":
        return ((prov.get("providers") or {}).get("ollama") or {}).get("settings", {}).get("model")
    return None
