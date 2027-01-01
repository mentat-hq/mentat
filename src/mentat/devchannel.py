"""Dev channel: try an open PR (or main) beside the mentat you use, without touching it.

Yours is what `mentat update` installs, the newest release. A tried one goes into its own venv under DEV_DIR/<sha>/
(~/.local/bin/mentat is never touched), and `mentat try N` runs its page in that terminal until Ctrl+C. Your own page can
stay open: a tried one takes any free port, never yours. Both use the same settings, models and chats.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import release, trust

REPO = "mentat-hq/mentat"
GIT_URL = f"https://github.com/{REPO}"


def dev_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "mentat" / "dev"


def is_me() -> bool:
    """This process is a tried mentat."""
    return Path(sys.prefix).resolve().is_relative_to(dev_dir().resolve())


def my_dir() -> Path:
    """Where this tried mentat lives: DEV_DIR/<sha>."""
    return Path(sys.prefix).parent


def state_file() -> Path:
    return dev_dir() / "state.json"


def load_state() -> dict:
    try:
        return json.loads(state_file().read_text())
    except (OSError, ValueError):
        return {}


# ---------- GitHub (gh if present, else the public REST API) ----------

def _api(path: str):
    if shutil.which("gh"):
        out = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            return json.loads(out.stdout)
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "mentat-cli"})
    with urllib.request.urlopen(req, timeout=30, context=trust.web()) as resp:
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
    """open / merged / closed and the head sha of one PR (it may have moved on since you tried it)."""
    p = _api(f"repos/{REPO}/pulls/{n}")
    state = "merged" if p.get("merged_at") else p.get("state", "open")
    return {"status": state, "head": p["head"]["sha"]}


def current_with_status(prs: list[dict]) -> dict:
    """What was tried last, plus whether its PR is still open and has new commits ("head")."""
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
    """'main' or a PR number -> {ref, pr, title, sha, by}. A merged or closed PR is refused: the list may be stale. So is
    one from somebody's copy of the repository: its code would run here with your rights."""
    if ref in ("main", "back"):
        sha = _api(f"repos/{REPO}/commits/main")["sha"]
        return {"ref": "main", "pr": None, "title": "main", "sha": sha}
    try:
        n = int(str(ref).lstrip("#"))
    except ValueError:
        raise ValueError(f"{str(ref)[:60]!r} is not a pull request's number. Use main or a number from mentat try --list") from None
    p = _api(f"repos/{REPO}/pulls/{n}")
    if p.get("state") != "open":
        raise RuntimeError(f"PR {n} is {'merged' if p.get('merged_at') else 'closed'}, refresh the list")
    if ((p["head"].get("repo") or {}).get("full_name") or "").lower() != REPO:
        raise RuntimeError(f"PR {n} comes from another repository, and trying it would run its code here. Read it first, then check it out yourself")
    return {"ref": f"pr{n}", "pr": n, "title": p["title"], "sha": p["head"]["sha"], "by": (p.get("user") or {}).get("login") or ""}


# ---------- install ----------

def _venv_bin(venv: Path, name: str) -> Path:
    return venv / ("Scripts" if os.name == "nt" else "bin") / (name + (".exe" if os.name == "nt" else ""))


def install_cli(sha: str, log=print) -> Path:
    """uv venv + install mentat at this commit into DEV_DIR/<sha12>/venv. Returns the venv."""
    if not shutil.which("uv"):
        raise RuntimeError(f"uv not found on your PATH, and mentat needs it to try a pull request. Install it ({release.UV_PAGE}), then start mentat again from a new terminal")
    venv = dev_dir() / sha[:12] / "venv"
    whole = venv.with_name("installed")  # written last: an install that was stopped leaves a mentat that can't start
    # Both from /: a project's uv.toml could name another source
    if not whole.exists() or not _venv_bin(venv, "python").exists():  # an update takes away a Python that nothing runs on
        whole.unlink(missing_ok=True)
        shutil.rmtree(venv, ignore_errors=True)
        log(f"Installing mentat {sha[:7]} into {venv}")
        made = subprocess.run(["uv", "venv", "-q", *release.PYTHON, str(venv)], cwd="/", env={**os.environ, **release.own_python()}, stderr=subprocess.PIPE, text=True)
        if made.returncode:
            raise RuntimeError(f"{made.stderr.strip()}\n{release.no_python()}".strip())
        subprocess.run(["uv", "pip", "install", "-q", "--python", str(_venv_bin(venv, "python")),
                        "--no-cache", "--link-mode=copy", f"mentat @ git+{GIT_URL}@{sha}"], cwd="/", check=True, stderr=subprocess.PIPE, text=True)
        whole.touch()
    return venv


def prune(keep: str) -> None:
    """The ones tried before go, except one whose page still runs: it holds the lock in its folder."""
    from .web import Bell
    for d in dev_dir().iterdir() if dev_dir().is_dir() else []:
        if d.is_dir() and d.name != keep[:12]:
            bell = Bell(d)
            if bell.held:
                shutil.rmtree(d, ignore_errors=True)
            bell.close()


def install(ref: str, log=print) -> dict:
    """Install `ref` ('main' or a PR number) into the dev channel. Returns the new state."""
    target = resolve(ref)
    if target["pr"]:
        log(f"PR {target['pr']} by {target['by']}: {target['title']} (checks: {ci_state(target['sha'])})")
    venv = install_cli(target["sha"], log=log)
    state = {"label": "main" if target["pr"] is None else f"PR {target['pr']}", "pr": target["pr"], "sha": target["sha"],
             "title": target["title"], "cli": str(_venv_bin(venv, "mentat")),
             "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    state_file().write_text(json.dumps(state, indent=2) + "\n")
    prune(target["sha"])
    return state
