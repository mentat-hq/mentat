"""Live `mentat --json` daemon registry and idle-only update restart (#577).

Tracks running `mentat --json` backends under `~/.cache/mentat/daemons/<pid>.json` and records
the installed build in `~/.cache/mentat/installed-version.json` on `mentat update`.
`mentat update` warns about live daemons running an older build (never killing them), and
`json_repl` exits cleanly with code 0 only when completely idle (no active turn, queued steer,
open approval/edit-confirm card, chat-scoped approvals, or incognito chat) so the VS Code
extension respawns on the new code. Dev-channel (`mentat try`) and editable/F5 checkouts are
scoped separately so they never collide with prod updates.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import sys
import time
from pathlib import Path

from . import __version__, devchannel

IDLE = object()
_STARTED = time.time()


def _cache_dir() -> Path:
    base = os.environ.get("MENTAT_CACHE_DIR", "").strip()
    return Path(base) if base else Path.home() / ".cache" / "mentat"


def daemons_dir() -> Path:
    return _cache_dir() / "daemons"


def stamp_path() -> Path:
    return _cache_dir() / "installed-version.json"


def installed_commit() -> str | None:
    try:
        import importlib.metadata
        raw = importlib.metadata.distribution("mentat").read_text("direct_url.json")
        if raw:
            info = json.loads(raw)
            return (info.get("vcs_info") or {}).get("commit_id")
    except Exception:
        pass
    return None


def _channel() -> str:
    if os.environ.get("MENTAT_DEV_ROOT", "").strip():
        return "dev"
    try:
        if Path(sys.prefix).resolve().is_relative_to(devchannel.dev_dir().resolve()):
            return "dev"
    except OSError:
        pass
    return "prod"


def _checkout() -> bool:
    """A developer's checkout: an editable install, or not installed at all (PYTHONPATH=src)."""
    import importlib.metadata
    try:
        raw = importlib.metadata.distribution("mentat").read_text("direct_url.json")
        return bool(json.loads(raw or "{}").get("dir_info", {}).get("editable"))
    except importlib.metadata.PackageNotFoundError:
        return True
    except Exception:
        return False


def current_build() -> dict[str, str]:
    commit = str(installed_commit() or "")
    channel = "editable" if _checkout() else _channel()  # a release or wheel file has no commit
    return {
        "version": str(__version__ or ""),
        "commit": commit,
        "channel": channel,
    }


def _write_json_atomic(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def register(root: Path | str, build: dict[str, str] | None = None, pid: int | None = None) -> Path | None:
    """Record a running `mentat --json` daemon so `mentat update` can detect stale backends."""
    p = os.getpid() if pid is None else int(pid)
    b = build if build is not None else current_build()
    try:
        return _write_json_atomic(daemons_dir() / f"{p}.json", {
            "pid": p,
            "version": str(b.get("version") or ""),
            "commit": str(b.get("commit") or ""),
            "channel": str(b.get("channel") or "prod"),
            "root": str(root),
            "started_at": time.time(),
        })
    except OSError:
        return None


def unregister(pid: int | None = None) -> None:
    p = os.getpid() if pid is None else int(pid)
    try:
        (daemons_dir() / f"{p}.json").unlink(missing_ok=True)
    except OSError:
        pass


@contextlib.contextmanager
def registered(root: Path | str, build: dict[str, str] | None = None):
    b = build if build is not None else current_build()
    register(root, b)
    try:
        yield b
    finally:
        unregister()


def write_installed_stamp(build: dict[str, str] | None = None) -> Path | None:
    """Persist the newly installed version/commit so idle prod daemons notice the update."""
    b = build if build is not None else current_build()
    try:
        return _write_json_atomic(stamp_path(), {
            "version": str(b.get("version") or ""),
            "commit": str(b.get("commit") or ""),
            "channel": str(b.get("channel") or "prod"),
            "updated_at": time.time(),
        })
    except OSError:
        return None


def read_installed_stamp() -> dict[str, str] | None:
    try:
        data = json.loads(stamp_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "version": str(data.get("version") or ""),
                "commit": str(data.get("commit") or ""),
                "channel": str(data.get("channel") or "prod"),
            }
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return None


def is_stale(my_build: dict[str, str], installed: dict[str, str] | None = None) -> bool:
    """True when `installed` identifies a different build on the same channel as `my_build`."""
    my_ch = str(my_build.get("channel") or "prod")
    if my_ch != "prod":
        return False
    target = installed if installed is not None else read_installed_stamp()
    if not target or str(target.get("channel") or "prod") != "prod":
        return False
    tc, mc = str(target.get("commit") or ""), str(my_build.get("commit") or "")
    if tc and mc:
        return tc != mc
    tv, mv = str(target.get("version") or ""), str(my_build.get("version") or "")
    if tv and mv:
        return tv != mv
    return False


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def stale_daemons(current: dict[str, str] | None = None) -> list[dict]:
    """Return live registered prod `mentat --json` daemons running an older build; prune dead PID files."""
    d = daemons_dir()
    if not d.is_dir():
        return []
    cur = current if current is not None else current_build()
    me = os.getpid()
    stale: list[dict] = []
    for path in sorted(d.glob("*.json")):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            pid = int(info.get("pid") or 0)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            path.unlink(missing_ok=True)
            continue
        if pid == me:
            continue
        if not pid_alive(pid):
            path.unlink(missing_ok=True)
            continue
        if is_stale(info, cur):
            stale.append(info)
    return stale


def format_stale_warning(stale: list[dict]) -> str:
    """Human-readable warning for `mentat update` when stale `mentat --json` daemons are still live."""
    parts = []
    for s in stale:
        ver = s.get("version") or "unknown"
        sha = (s.get("commit") or "")[:7]
        tag = f"{ver} ({sha})" if sha else ver
        root = s.get("root") or ""
        parts.append(f"PID {s['pid']} [{tag}] {root}".strip())
    joined = ", ".join(parts)
    return (
        f"{len(stale)} running mentat --json backend(s) are still on an older version ({joined}). "
        "Idle backends will restart automatically; reload VS Code once active turns finish."
    )


def poll_interval() -> float | None:
    raw = os.environ.get("MENTAT_DAEMON_POLL_S", "5").strip()
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return None
    return val if math.isfinite(val) and val > 0 else None


def should_exit_for_update(my_build: dict[str, str], agent, ui, orchestrator=None) -> bool:
    """True only when the backend is completely idle and a newer prod build is stamped on disk."""
    if getattr(agent, "incognito", False) or getattr(agent, "busy", False):
        return False
    if orchestrator is not None and (getattr(orchestrator, "busy", False)
                                      or getattr(orchestrator, "pending_steer", None)):
        return False
    if (getattr(agent, "steer", None) or getattr(agent, "runs_pending", 0)
            or getattr(ui, "waiting", None) or getattr(ui, "edit_pending", False)
            or getattr(ui, "chat_rules", None) or getattr(ui, "ssh_rules", None)):
        return False
    q = getattr(ui, "_q", None)
    if q is not None and not q.empty():
        return False
    try:  # only `mentat update` writes the stamp: one from before this start may be older than an offline install
        return stamp_path().stat().st_mtime > _STARTED and is_stale(my_build)
    except OSError:
        return False
