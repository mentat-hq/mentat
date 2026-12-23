"""Remove Ollama from this computer, once mentat runs on llama.cpp (#706).

`mentat uninstall --ollama` does it. `mentat update` offers it once in a terminal; nothing here runs by itself.
Only what Ollama's own Linux installer and mentat put there is touched, by full path. An Ollama that came another
way (snap, a package manager, a container) or that is in use is left alone, with the reason.
"""
from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from . import engine, gpuqueue, llamacpp, offline, ollama
from .system import Runner, sudo_prefix

PROGRAM = Path("/usr/local/bin/ollama")
SHARE = Path("/usr/share/ollama")  # its user's home: the models
UNIT = Path("/etc/systemd/system/ollama.service")
SYSTEM = [PROGRAM, Path("/usr/local/lib/ollama"), SHARE, UNIT, ollama.DROPIN.parent,
          Path("/etc/systemd/system/default.target.wants/ollama.service")]
HOME = Path.home()
GATE = HOME / ".config/systemd/user/mentat-gpu-gate.service"
OWN = [HOME / ".ollama", GATE, GATE.parent / "default.target.wants" / GATE.name]
KEPT = HOME / ".config" / "mentat" / "keep-ollama"  # they said no: never offered again


def _there(paths: list[Path]) -> list[Path]:
    return [p for p in paths if p.is_symlink() or p.exists()]


def _size(path: Path) -> int | None:
    """Bytes on disk, or None when part of it is closed to this user."""
    try:
        out = subprocess.run(["du", "-sk", "--", str(path)], capture_output=True, text=True, timeout=60)
        return int(out.stdout.split()[0]) * 1024 if out.returncode == 0 else None
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def _get(path: str) -> dict | None:
    try:
        return ollama.api(path)
    except (OSError, ValueError):
        return None


def _models_elsewhere() -> str:
    """The folder of Ollama's models when it isn't one of the paths that go, or ''."""
    env = ""
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        env = subprocess.run(["systemctl", "show", "ollama", "-p", "Environment", "--value"], capture_output=True, text=True,
                             timeout=10).stdout
    set_to = [w.split("=", 1)[1] for w in shlex.split(env) if w.startswith("OLLAMA_MODELS=")]
    folder = Path(set_to[-1]) if set_to else SHARE / ".ollama" / "models"
    with contextlib.suppress(OSError):
        folder = folder.resolve()
    return "" if any(folder.is_relative_to(p.resolve()) for p in (SHARE, OWN[0])) else str(folder)


def plan() -> dict:
    """What would go: {"paths": [(path, bytes or None)], "models": [names] or None (can't be told), "elsewhere": folder
    of models that stay, "bytes": what is known to come free}."""
    tags, elsewhere = _get("/api/tags"), _models_elsewhere()
    models = (tags or {}).get("models", [])
    paths = [(p, _size(p)) for p in _there(SYSTEM) + _there(OWN)]
    known = sum(n or 0 for _, n in paths)
    if any(n is None for _, n in paths) and not elsewhere:
        known += sum(m.get("size", 0) for m in models)
    return {"paths": paths, "models": None if tags is None else [m["name"] for m in models], "elsewhere": elsewhere, "bytes": known}


def blocked(needed: list[str]) -> str:
    """Why it can't be removed now, or ''. `needed`: the models mentat uses here, the worker first."""
    found = shutil.which("ollama")
    if found and Path(found) != PROGRAM:
        return f"Ollama at {found} wasn't put there by its installer. Remove it the way it was installed."
    if not _there(SYSTEM + OWN):
        return "Ollama isn't installed here"
    if os.environ.get("SUDO_USER"):
        return "run this without sudo: it asks for your password itself"
    if not llamacpp.on() or _chosen() == "ollama":
        return "mentat is set to use Ollama (`mentat engine use llamacpp` changes that)"
    if any(p.is_symlink() for p in SYSTEM[:3]):
        return "one of Ollama's folders is a link to another place. Remove it by hand."
    if (_get("/api/ps") or {}).get("models"):
        return "Ollama has a model loaded, so something is using it. Try again when it is idle."
    missing = [m for m in needed if not engine.complete(m)]
    if not engine.binary() or missing:
        return f"llama.cpp has to be ready first. Missing: {', '.join(missing) or 'llama.cpp'} (run: mentat setup)"
    if any(gpuqueue.jobs()):
        return "a GPU job is running or waiting (`mentat gpu`). Try again when it is done."
    return ""


def answers(model: str) -> str:
    """Why llama.cpp can't take over, after asking it one question, or ''."""
    try:
        engine.start()
        engine.check(model)
        return ""
    except (OSError, RuntimeError, ValueError, KeyError) as e:
        return f"llama.cpp has to answer first, and it didn't: {e}"


def _chosen() -> str:
    """The engine in the settings file, which the VS Code panel follows whatever this terminal's environment says."""
    try:
        return llamacpp.CONFIG.read_text().strip().lower()
    except (OSError, ValueError):
        return ""


def offered() -> bool:
    """`mentat update` may ask: mentat set this Ollama up, it isn't used by mentat now, and nobody said no yet."""
    return llamacpp.on() and ollama.DROPIN.exists() and not KEPT.exists()


def remove(r: Runner) -> list[str]:
    """Delete it. Returns what is left, for the message."""
    su = sudo_prefix()
    if su == ["sudo"] and r.run(["sudo", "-v"], check=False).returncode:
        raise RuntimeError("no sudo, so nothing was changed")
    was_offline = offline.is_on()
    if UNIT.exists():
        r.run([*su, "systemctl", "disable", "--now", UNIT.name], check=False)
    if not r.dry_run and _still_runs():
        if UNIT.exists():
            r.run([*su, "systemctl", "enable", "--now", UNIT.name], check=False)
        raise RuntimeError("Ollama also runs outside its service, so nothing was deleted. Stop it (`pgrep -ax ollama` shows it), "
                           "then try again.")
    if _there(OWN[1:]):
        r.run(["systemctl", "--user", "disable", "--now", GATE.name], check=False)
    if _there([offline.RULES_PATH, offline.UNIT_PATH]):
        offline.remove_rule(r)
        r.run([*su, "rm", "-f", "--", str(offline.UNIT_PATH)])
    if was_offline:
        r.write(offline.FLAG, "on\n")  # offline mode itself stays on
    for p in _there(SYSTEM):
        r.run([*su, "rm", "-rf", "--one-file-system", "--", str(p)])
    r.run([*su, "systemctl", "daemon-reload"], check=False)
    if _has("passwd", "ollama"):
        r.run([*su, "userdel", "ollama"], check=False)
    if _has("group", "ollama"):  # userdel leaves the group while someone else is in it
        r.run([*su, "groupdel", "ollama"], check=False)
    for p in _there(OWN):
        r.run(["rm", "-rf", "--one-file-system", "--", str(p)])
    r.run(["systemctl", "--user", "daemon-reload"], check=False)
    return [] if r.dry_run else [str(p) for p in _there(SYSTEM + OWN)]


def _still_runs() -> bool:
    try:
        return subprocess.run(["pgrep", "-x", "ollama"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return _get("/api/version") is not None


def _has(database: str, name: str) -> bool:
    try:
        return subprocess.run(["getent", database, name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def keep() -> None:
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    KEPT.write_text("Ollama stays; `mentat uninstall --ollama` removes it\n")

