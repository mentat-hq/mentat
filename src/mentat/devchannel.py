"""Dev channel: try an open PR (or main) in a separate VS Code profile without touching prod.

Prod is what `mentat update` installs, the newest release: the CLI from `uv tool` and the extension in the default VS Code
profile. The dev channel sits next to it:
- the CLI goes into its own venv under DEV_DIR/<sha>/ (prod's ~/.local/bin/mentat is never touched);
- the extension is the PR's bundled .vsix, repacked as `mentat.mentat-agent-dev` (so it never shares an
  extensions folder with prod) with a channel.json that points it at the dev CLI;
- it is installed into the VS Code profile "mentat dev" only.

The PR's own source already carries a matching .vsix (CI's test_vsix_in_sync enforces it), so no CI
artifact or GitHub login is needed: uv installs straight from the PR's head commit.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import demo, offline, vscode
from .system import Runner

REPO = "mentat-hq/mentat"
GIT_URL = f"https://github.com/{REPO}"
PROFILE = "mentat dev"
DEV_NAME = "mentat-agent-dev"
DEV_EXT = f"mentat.{DEV_NAME}"


def dev_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "mentat" / "dev"


def state_file() -> Path:
    return dev_dir() / "state.json"


def load_state() -> dict:
    try:
        return json.loads(state_file().read_text())
    except (OSError, ValueError):
        return {}


# ---------- GitHub (gh if present, else the public REST API) ----------

class Offline(RuntimeError):
    pass


def require_online() -> None:
    """Listing and installing contact GitHub: each checks once, before its first call."""
    if offline.is_on():
        raise Offline("offline mode is on; run 'mentat offline off' first")


def _api(path: str):
    if shutil.which("gh"):
        out = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            return json.loads(out.stdout)
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "mentat-cli"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ci_state(sha: str) -> str:
    """pass / fail / pending / none for the required CI job "checks" on a commit."""
    runs = (_api(f"repos/{REPO}/commits/{sha}/check-runs?check_name=checks") or {}).get("check_runs") or []
    if not runs:
        return "none"
    run = max(runs, key=lambda r: r.get("started_at") or "")
    if run.get("status") != "completed":
        return "pending"
    return "pass" if run.get("conclusion") == "success" else "fail"


def list_prs(with_ci: bool = True) -> list[dict]:
    """Open PRs, newest first, with branch, commit count, last update and CI (asked for in parallel:
    one call per PR in a row made the Settings list hang on "Loading PRs")."""
    require_online()
    pulls = _api(f"repos/{REPO}/pulls?state=open&per_page=50") or []

    def one(p: dict) -> dict:
        sha = p["head"]["sha"]
        return {
            "number": p["number"], "title": p["title"], "sha": sha, "branch": p["head"]["ref"],
            "draft": bool(p.get("draft")), "updated": p.get("updated_at") or "",
            "ci": ci_state(sha) if with_ci else "unknown",
        }

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, pulls))


def pr_status(n: int) -> dict:
    """open / merged / closed and the head sha of one PR (the dev profile's PR may have moved on)."""
    p = _api(f"repos/{REPO}/pulls/{n}")
    state = "merged" if p.get("merged_at") else p.get("state", "open")
    return {"status": state, "head": p["head"]["sha"]}


def current_with_status(prs: list[dict]) -> dict:
    """What the dev profile runs, plus whether its PR is still open and has new commits ("head")."""
    cur = load_state()
    n = cur.get("pr")
    if not n:
        return cur
    hit = next((p for p in prs if p["number"] == n), None)
    try:
        info = {"status": "open", "head": hit["sha"]} if hit else pr_status(n)
    except Exception:  # noqa: BLE001 - offline: show what we know
        return cur
    return {**cur, **info}


def resolve(ref: str) -> dict:
    """'main' or a PR number -> {ref, pr, title, sha}. A merged or closed PR is refused: the list may be stale."""
    if ref in ("main", "back"):
        sha = _api(f"repos/{REPO}/commits/main")["sha"]
        return {"ref": "main", "pr": None, "title": "main", "sha": sha}
    n = int(str(ref).lstrip("#"))
    p = _api(f"repos/{REPO}/pulls/{n}")
    if p.get("state") != "open":
        raise RuntimeError(f"PR {n} is {'merged' if p.get('merged_at') else 'closed'}, refresh the list")
    return {"ref": f"pr{n}", "pr": n, "title": p["title"], "sha": p["head"]["sha"]}


# ---------- VS Code profile ----------

def _code_flags() -> list[str]:
    """Test hook: point `code` at a throwaway user-data/extensions dir (never set in normal use)."""
    flags = []
    if os.environ.get("MENTAT_CODE_USER_DATA_DIR"):
        flags += ["--user-data-dir", os.environ["MENTAT_CODE_USER_DATA_DIR"]]
    if os.environ.get("MENTAT_CODE_EXTENSIONS_DIR"):
        flags += ["--extensions-dir", os.environ["MENTAT_CODE_EXTENSIONS_DIR"]]
    return flags + os.environ.get("MENTAT_CODE_FLAGS", "").split()


def code_user_dir(os_name: str) -> Path | None:
    if os.environ.get("MENTAT_CODE_USER_DATA_DIR"):
        return Path(os.environ["MENTAT_CODE_USER_DATA_DIR"]) / "User"
    settings = vscode.user_settings_path(os_name)
    return settings.parent if settings else None


def profile_location(user_dir: Path) -> str | None:
    try:
        data = json.loads((user_dir / "globalStorage" / "storage.json").read_text())
    except (OSError, ValueError):
        return None
    for p in data.get("userDataProfiles") or []:
        if p.get("name") == PROFILE:
            return p.get("location")
    return None


def profile_exists(user_dir: Path) -> bool:
    return profile_location(user_dir) is not None


def set_profile_cli(user_dir: Path, cli: Path) -> None:
    """mentat.command in the dev profile's settings, so PR builds older than channel.json also run the
    dev CLI. Prod's settings are a different file."""
    loc = profile_location(user_dir)
    if loc:
        settings = user_dir / "profiles" / loc / "settings.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        vscode.merge_json_file(settings, {**vscode.PRIVACY_SETTINGS, "mentat.command": str(cli)}, Runner())


def add_profile(user_dir: Path) -> None:
    """Register the profile the way VS Code does (only while VS Code is closed: it keeps this file in
    memory and would write over us)."""
    path = user_dir / "globalStorage" / "storage.json"
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    profiles = data.setdefault("userDataProfiles", [])
    if not any(p.get("name") == PROFILE for p in profiles):
        profiles.append({"location": "mentat-dev", "name": PROFILE})
    (user_dir / "profiles" / "mentat-dev").mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=4))


def open_window(code: str, folder: str | None = None) -> None:
    """A new window in the dev profile; with no folder it is an empty window."""
    subprocess.Popen(vscode.code_cmd(code, *_code_flags(), "--profile", PROFILE, "--new-window", *([folder] if folder else [])),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def try_folder() -> str:
    """The dev window's own copy of the demo project. Not ~/mentat-demo: `mentat demo` opens that one in prod."""
    folder = dev_dir().parent / "mentat-dev-demo"
    if demo.create(folder):
        note = folder / "TRY.md"
        note.write_text(note.read_text(encoding="utf-8").replace("`mentat demo --reset`, then", "an empty folder: delete this one, try the PR again and"),
                        encoding="utf-8")
    return str(folder)


def ensure_profile(code: str, user_dir: Path, os_name: str, wait_s: float = 30) -> bool:
    """Make sure the dev profile exists. Returns True if a window was opened for it.

    A running VS Code owns storage.json, so it has to create the profile itself: open a window in it on
    its own demo project. Never the prod workspace: a folder already open in a prod window just brings that
    window forward, the profile is never made, and `--install-extension --profile` then fails."""
    if profile_exists(user_dir):
        return False
    if not vscode.vscode_running(os_name):
        add_profile(user_dir)
        return False
    open_window(code, try_folder())
    for _ in range(int(wait_s * 2)):
        if profile_exists(user_dir):
            return True
        time.sleep(0.5)
    raise RuntimeError(f"VS Code did not create the profile '{PROFILE}'. Create it in VS Code (Profiles > New Profile) and try again")


# ---------- build and install ----------

def repack_vsix(src: Path, dst: Path, channel: dict) -> Path:
    """Copy the PR's vsix as the dev extension (own id, own name) with channel.json inside."""
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename == "extension/package.json":
                pkg = json.loads(data)
                pkg["name"] = DEV_NAME
                pkg["displayName"] = "mentat dev"
                data = (json.dumps(pkg, indent=2) + "\n").encode("utf-8")
            elif item.filename == "extension.vsixmanifest":
                text = data.decode("utf-8")
                text = re.sub(r'(<Identity [^>]*\bId=")[^"]*"', rf'\g<1>{DEV_NAME}"', text, count=1)
                text = re.sub(r"<DisplayName>[^<]*</DisplayName>", "<DisplayName>mentat dev</DisplayName>", text, count=1)
                data = text.encode("utf-8")
            elif item.filename == "extension/channel.json":
                continue
            zo.writestr(item.filename, data)
        zo.writestr("extension/channel.json", json.dumps(channel, indent=2) + "\n")
    return dst


def _venv_bin(venv: Path, name: str) -> Path:
    return venv / ("Scripts" if os.name == "nt" else "bin") / (name + (".exe" if os.name == "nt" else ""))


def install_cli(sha: str, log=print) -> Path:
    """uv venv + install mentat at this commit into DEV_DIR/<sha12>/venv. Returns the venv."""
    if not shutil.which("uv"):
        raise RuntimeError("uv not found")
    venv = dev_dir() / sha[:12] / "venv"
    if not _venv_bin(venv, "mentat").exists():
        shutil.rmtree(venv, ignore_errors=True)
        log(f"Installing mentat {sha[:7]} into {venv}")
        subprocess.run(["uv", "venv", "-q", str(venv)], check=True)
        subprocess.run(["uv", "pip", "install", "-q", "--python", str(_venv_bin(venv, "python")),
                        "--no-cache", "--link-mode=copy", f"mentat @ git+{GIT_URL}@{sha}"], check=True)
    return venv


def bundled_vsix_in(venv: Path) -> Path:
    found = sorted(venv.glob("lib*/**/mentat/ext/mentat-agent.vsix")) or \
        sorted(venv.glob("Lib/site-packages/mentat/ext/mentat-agent.vsix"))
    if not found:
        raise RuntimeError(f"no bundled vsix in {venv}")
    return found[0]


def prune(keep: str) -> None:
    for d in dev_dir().iterdir() if dev_dir().is_dir() else []:
        if d.is_dir() and d.name != keep[:12]:
            shutil.rmtree(d, ignore_errors=True)


def install(ref: str, open_dir: str | None = None, os_name: str = "linux", log=print) -> dict:
    """Install `ref` ('main' or a PR number) into the dev channel. Returns the new state.
    open_dir: then open a dev window on it ("" = its own demo project)."""
    require_online()
    target = resolve(ref)
    venv = install_cli(target["sha"], log=log)
    cli = _venv_bin(venv, "mentat")
    label = "main" if target["pr"] is None else f"PR {target['pr']}"
    channel = {"channel": "dev", "label": label, "pr": target["pr"], "sha": target["sha"],
               "title": target["title"], "cli": str(cli)}
    vsix = repack_vsix(bundled_vsix_in(venv), venv.parent / "mentat-agent-dev.vsix", channel)

    code = vscode.find_code(os_name)
    if not code:
        raise RuntimeError("VS Code `code` command not found")
    user_dir = code_user_dir(os_name)
    if user_dir:
        ensure_profile(code, user_dir, os_name)
    log(f"Installing {label} into the VS Code profile '{PROFILE}'")
    subprocess.run(vscode.code_cmd(code, *_code_flags(), "--profile", PROFILE, "--install-extension", str(vsix), "--force"),
                   check=True, capture_output=True, text=True)
    if user_dir:
        set_profile_cli(user_dir, cli)
    state = {**channel, "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    state_file().parent.mkdir(parents=True, exist_ok=True)
    state_file().write_text(json.dumps(state, indent=2) + "\n")
    prune(target["sha"])
    # After state.json: a dev window already open on the folder comes forward, sees the new build there and reloads.
    if open_dir is not None:
        open_window(code, open_dir or try_folder())
    return state
