"""Moves what only VS Code has into mentat's own files, then takes mentat's extension out of VS Code. Deleted after its release.

VS Code keeps an extension's state in SQLite files on the side that draws the window: for a WSL window that is Windows, for
code-server and `code serve-web` the browser. Taking the extension out leaves that state where it is (tried with 1.151)."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

from . import access, presets, settings, starter, vscode, webfiles, webstate

IDS = (vscode.MENTAT_EXT, vscode.DEV_EXT)
APPS = (("Code", ".vscode", "code", "Microsoft VS Code"), ("Code - Insiders", ".vscode-insiders", "code-insiders", "Microsoft VS Code Insiders"))
STARTERS = {"pinned": "pinnedStarters", "hidden": "hiddenStarters"}


class Side(NamedTuple):
    """One place that has extensions."""
    name: str
    extensions: Path
    user: Path | None  # VS Code's User folder: state, settings, profiles
    tool: Callable[[], list[str] | None]  # the program that takes an extension out
    root: Path | None = None  # a VS Code server's own data
    away: str = ""  # who keeps the state, when this computer can't read it


def _sides(wsl: bool) -> list[Side]:
    home = Path.home()
    file = vscode.user_settings_path("wsl" if wsl else "linux")
    if not file and len(found := list(Path("/mnt/c/Users").glob("*/AppData/Roaming/Code/User/settings.json"))) == 1:
        file = found[0]  # Windows programs can't be started from here
    base, out = file.parents[2] if file else None, []
    for app, dot, program, folder in APPS:
        user, root = base / app / "User" if base else None, home / f"{dot}-server"
        if not wsl:
            out.append(Side(f"VS {app}", home / dot / "extensions", user, lambda p=program: [c] if (c := shutil.which(p)) else None))
        out.append(Side(f"VS {app} in WSL" if wsl else f"VS {app} over SSH", root / "extensions", user if wsl else None,
                        lambda r=root, p=program: _server(r) or ([c] if wsl and (c := shutil.which(p)) else None),
                        root, "" if wsl else "the computer you connect from"))
        if wsl and base:
            out.append(Side(f"VS {app} on Windows", base.parents[1] / dot / "extensions", user,
                            lambda b=base, p=program, f=folder: _windows(b.parent / "Local", p, f)))
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    phone, web = home / ".local/share/mentat-web/server", data / "code-server"
    return [*out, Side("the phone's page", phone / "extensions", phone / "data/User", lambda: _server(phone), phone, "the browser"),
            Side("code-server", web / "extensions", web / "User", lambda: [c, "--extensions-dir", str(web / "extensions")] if (c := shutil.which("code-server")) else None,
                 away="the browser")]


def _server(root: Path) -> list[str] | None:
    found = [*root.glob("bin/*/bin/code-server*"), *root.glob("cli/servers/*/server/bin/code-server*"),
             *(Path.home() / ".vscode/cli/serve-web").glob("*/bin/code-server")]
    newest = max(found, key=lambda p: p.stat().st_mtime, default=None)
    return [str(newest), "--server-data-dir", str(root), "--extensions-dir", str(root / "extensions")] if newest else None


def _windows(local: Path, program: str, folder: str) -> list[str] | None:
    """`code` typed in WSL means WSL's own extensions, so Windows' code.cmd is started by its path."""
    for c in webfiles.wsl_code_candidates(local):
        cmd = Path(str(c).replace("Microsoft VS Code", folder)).with_name(f"{program}.cmd")
        if cmd.is_file():
            return ["code.cmd", subprocess.run(["wslpath", "-w", str(cmd)], capture_output=True, text=True, timeout=10).stdout.strip()]
    return None


# ---------- what is installed ----------

def _json(file: Path, kind: type = dict):
    """Empty when it isn't there, ValueError when it can't be read."""
    try:
        text = vscode.strip_jsonc(file.read_text(encoding="utf-8-sig")).strip()
        data = json.loads(text) if text else kind()
    except (FileNotFoundError, NotADirectoryError):
        return kind()
    except (OSError, ValueError) as e:
        raise ValueError(f"can't read {file}: {e}") from None
    if not isinstance(data, kind):
        raise ValueError(f"can't read {file}: it isn't what VS Code writes")
    return data


def _profiles(user: Path) -> dict[str, Path]:
    rows = _json(user / "globalStorage/storage.json").get("userDataProfiles") or []
    return {p["name"]: user / "profiles" / p["location"] for p in rows if isinstance(p, dict) and isinstance(p.get("location"), str) and p.get("name")}


def _folders(side: Side, ext: str) -> list[Path]:
    return [p for p in side.extensions.glob(f"{ext}-*") if re.fullmatch(re.escape(ext) + r"-\d+\.\d+\.\d+", p.name)]


def _installed(side: Side) -> list[tuple[str, str | None]]:
    """(extension, its profile): None is the usual one, "" one of a server's, which no command reaches. A folder that no list
    names is a left-over that VS Code clears away itself at its next start."""
    have = [i for i in IDS if _folders(side, i)]
    if not have:
        return []
    lists = [("", f) for f in side.root.glob("data/User/profiles/*/extensions.json")] if side.root else [
        (name, at / "extensions.json") for name, at in _profiles(side.user).items()] if side.user else []
    out = [(i, name) for name, file in lists for i in have if i in _listed(file)]
    usual = side.extensions / "extensions.json"
    named = _listed(usual) if usual.exists() else set(have) - {i for i, _ in out}
    return [*((i, None) for i in have if i in named), *out]


def _listed(file: Path) -> set[str]:
    return {str((e.get("identifier") or {}).get("id")).lower() for e in _json(file, list) if isinstance(e, dict)}


def left(wsl: bool) -> list[str]:
    """For doctor: where mentat's extension still is."""
    out = []
    for s in _sides(wsl):
        try:
            out += [f"{ext} in {s.name}" + (f", profile {p}" if p else "") for ext, p in _installed(s)]
        except (OSError, ValueError) as e:
            out.append(f"maybe in {s.name}, {e}")
    return out


# ---------- what VS Code remembers ----------

def _state(db: Path) -> dict[str, dict]:
    """{extension: what it saved}. Read from a copy: VS Code may be open, and Windows' files can't be locked from WSL."""
    parts = [db.with_name(db.name + end) for end in ("", "-wal", "-journal")]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(5):
                before = [(s.st_mtime_ns, s.st_size) if p.exists() and (s := p.stat()) else None for p in parts]
                for p, there in zip(parts, before):
                    shutil.copyfile(p, Path(tmp, p.name)) if there else Path(tmp, p.name).unlink(missing_ok=True)
                if before == [(s.st_mtime_ns, s.st_size) if p.exists() and (s := p.stat()) else None for p in parts]:
                    break
            else:
                raise ValueError("VS Code is writing to it, close VS Code")
            con = sqlite3.connect(Path(tmp, db.name))
            try:
                if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'ItemTable'").fetchone():
                    return {}  # VS Code made the file and never wrote to it
                rows = con.execute("SELECT key, value FROM ItemTable WHERE key IN (?, ?)", IDS).fetchall()
            finally:
                con.close()
        out = {k: json.loads(v) for k, v in rows}
        if not all(isinstance(v, dict) for v in out.values()):
            raise ValueError("it isn't what mentat wrote")
        return out
    except (OSError, ValueError, sqlite3.Error) as e:
        raise ValueError(f"can't read {db}: {e}") from None


def _here(uri: str, side: Side, wsl: bool) -> Path | None:
    """The folder on this Linux that VS Code means, None for one on Windows, another distro or another computer."""
    u = urlsplit(uri)
    kind, _, name = unquote(u.netloc).partition("+")
    if u.scheme == "file":
        mine = not wsl and not u.netloc
    else:
        mine = u.scheme == "vscode-remote" and (side.away == "the browser" or wsl and kind == "wsl" and name.casefold() == _distro().casefold())
    if not mine:
        return None
    path = Path(unquote(u.path))
    try:
        return path.resolve()  # as the page names it
    except (OSError, RuntimeError):
        return path


def _distro() -> str:
    if name := os.environ.get("WSL_DISTRO_NAME"):
        return name
    root = subprocess.run(["wslpath", "-w", "/"], capture_output=True, text=True, timeout=10).stdout.strip()  # \\wsl.localhost\Ubuntu\
    if not (name := root.strip("\\").rpartition("\\")[2]):
        raise ValueError("can't tell what Windows calls this Linux")
    return name


# ---------- moving ----------

def _move_settings(sides: list[Side], dry: bool) -> list[str]:
    now = settings._read(settings.path())
    seen: dict = {}
    files = [f for s in reversed(sides) for f in (s.user and s.user / "settings.json", s.root and s.root / "data/Machine/settings.json")]
    for file in filter(None, [settings.vscode_file(), *files]):  # the later one counts: a server's own over the person's, as in VS Code
        seen |= {k.removeprefix("mentat."): v for k, v in _json(file).items() if k.startswith("mentat.")}
    done = now.get(settings.SEEDED) and now.get(settings.ALLOW_SEEDED)
    new = [] if done else [k for k, v in seen.items() if k in settings.TABLE and k != settings.ALLOW and k not in now and settings._valid(settings.TABLE[k], v)]
    new = ([] if now.get(settings.SEEDED) else sorted(new)) + (["your allowed commands"] if seen.get(settings.ALLOW) and not done else [])
    own = seen.get("autoPresets")  # a setting until Dec 24 2026
    if isinstance(own, list) and own and not presets.path().exists():
        new.append("your Auto presets")
        if not dry:
            access.write_json(presets.path(), own)
    if not dry and not done:
        settings.take_over(seen)
    return [f"Settings from VS Code: {', '.join(new)}."] if new else []


def _move_state(sides: list[Side], wsl: bool, dry: bool) -> tuple[list[str], list[str]]:
    """What was moved or can't be, and what couldn't be read."""
    page, lines, wrong = webstate.State(), [], []
    everywhere, rows, away, stay = [], [], [], []  # what one extension saved for all projects, then for each

    def read(db: Path) -> dict[str, dict]:
        try:
            return _state(db) if db.exists() else {}
        except ValueError as e:
            wrong.append(str(e))
            return {}

    for side in {s.user: s for s in sides if s.user}.values():
        profiles = _profiles(side.user)
        for folder in (side.user, *profiles.values()):
            everywhere += read(folder / "globalStorage/state.vscdb").items()
            try:
                if folder != side.user and any(k.removeprefix("mentat.") in settings.TABLE for k in _json(folder / "settings.json")):
                    stay.append(str(folder / "settings.json"))
            except ValueError as e:
                wrong.append(str(e))
        for db in side.user.glob("workspaceStorage/*/state.vscdb"):
            saved = read(db)
            if not saved or not (about := db.with_name("workspace.json")).exists():
                continue  # mentat never ran there, or a window without a folder
            try:
                about = _json(about)
                uri = about.get("folder") or about.get("workspace") or about.get("configuration") or ""
                path = _here(uri, side, wsl) if about.get("folder") else None
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                wrong.append(str(e))
                continue
            for ext, had in saved.items():
                if path:
                    rows.append((ext == vscode.MENTAT_EXT, db.stat().st_mtime, path, had))
                elif had.get("mentat.mode", "edit") != "edit":
                    away.append(f"{unquote(uri)} ({had['mentat.mode']})")
    if wrong:  # the page's own values win next time, so nothing half known may get there
        return [], wrong
    # The usual extension's word counts, the dev copy's only where that has none. A folder made anew has two: the newest.
    projects = {path: (when, had) for _, when, path, had in sorted(rows, key=lambda r: r[:2])}
    known, modes = page.projects(), []
    for path, (when, had) in projects.items():
        row, new, mode, preset = known.get(str(path), {}), {}, had.get("mentat.mode"), had.get("mentat.autoPreset")
        if "last" not in row:
            new["last"] = int(when)
        if "mode" not in row:  # what the page saved wins
            new |= {"mode": mode} if mode in webstate.SAFE else {}
            new |= {"preset": preset} if isinstance(preset, str) and preset else {}
        if new.get("mode", "edit") != "edit":
            modes.append(f"{path.name} {mode}" + (f" {preset}" if mode == "auto" and preset else ""))
        if new and not dry:
            page.project(path, **new)
    if projects:
        lines.append(f"Projects from VS Code: {len(projects)}" + (f", with their modes ({', '.join(modes)})." if modes else "."))
    usual, dev = ([had for ext, had in everywhere if ext == i] for i in IDS)
    for word, key in STARTERS.items():
        names, tried = ([n for had in some for n in had.get(f"mentat.{key}") or [] if isinstance(n, str)] for some in (usual or dev, dev))
        if new := [n for n in dict.fromkeys(names) if n not in page.names(key) and key not in page.names("fromVSCode")]:
            lines.append(f"Starters from VS Code, {word}: {', '.join(new)}.")
            if not dry:
                page.take(key, new)
        if rest := [n for n in dict.fromkeys(tried) if n not in names]:
            lines.append(f"Not moved, {word} only in the dev copy: {', '.join(rest)}.")
    if any(had.get("mentat.swapped") for had in usual or dev):
        lines.append("Not moved: the swapped sides. mentat's page has no such setting.")
    if away:
        lines.append(f"Not moved, since they aren't one folder on this computer's Linux: {', '.join(sorted(away))}.")
    for path in projects:
        try:
            if '"mentat.' in (path / ".vscode/settings.json").read_text(encoding="utf-8"):
                stay.append(str(path / ".vscode/settings.json"))
        except (OSError, ValueError):
            pass
    if stay:
        lines.append(f"mentat settings of one project or profile stay in VS Code, mentat doesn't read them: {', '.join(stay)}.")
    return lines, wrong


def _take_out(side: Side, ext: str, profile: str | None) -> str:
    """'' or why it is still there."""
    try:
        tool = side.tool() if profile != "" else None
        words = [*(["--profile", profile] if profile else []), "--uninstall-extension", ext]
        if tool and tool[0] == "code.cmd" and re.search(r'[&|<>^%"]', profile or ""):
            return "Windows can't pass this profile's name on. Remove the extension in VS Code yourself"
        if tool and tool[0] == "code.cmd":  # cmd.exe would take the quotes of two names with spaces apart
            starter._powershell("$v = [Console]::In.ReadLine() | ConvertFrom-Json; $w = @($v.words); & $v.program @w; exit $LASTEXITCODE",
                                json.dumps({"program": tool[1], "words": words}))
            return ""
        if tool:
            got = subprocess.run([*tool, *words], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
            said = [x for x in (got.stdout + got.stderr).splitlines() if "DEP0" not in x and "--trace-deprecation" not in x]
            return "" if got.returncode == 0 else " ".join(said)[-300:] or f"{tool[0]} failed"
        for folder in _folders(side, ext):
            if folder.is_symlink() or folder.resolve().parent != side.extensions.resolve():
                return f"{folder} is a link, remove it yourself"
            shutil.rmtree(folder)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return str(e)
    return ""


def _phone(dry: bool) -> list[str]:
    """scripts/phone, gone since the extension left: VS Code on the phone, as two services and a Tailscale rule."""
    units = Path.home() / ".config/systemd/user"
    names = [n for n in ("mentat-web-auth.service", "mentat-web.service") if (units / n).exists()]
    if not names:
        return []
    if dry:
        return ["The phone's page with VS Code would end: it needed the extension."]
    try:
        done = subprocess.run(["systemctl", "--user", "disable", "--now", *names], capture_output=True, text=True, timeout=60)
        if done.returncode:
            raise OSError(done.stderr.strip()[-200:])
        for n in names:
            (units / n).unlink()
        shutil.rmtree(units / "mentat-web.service.wants", ignore_errors=True)
    except (OSError, subprocess.SubprocessError) as e:
        return [f"The phone's page with VS Code still runs: {e}. End it yourself: systemctl --user disable --now {' '.join(names)}"]
    return ["The phone's page with VS Code is off: it needed the extension. To end its address too: sudo tailscale serve --https=8765 off"]


def run(wsl: bool, dry: bool = False, keep: bool = True) -> list[str]:
    """What happened, one line each. Nothing when there is no mentat extension. Without `keep` nothing of it is moved to mentat:
    mentat goes too."""
    lines, wrong, have = [], [], {}
    for side in _sides(wsl):
        try:
            if found := _installed(side):
                have[side] = found
        except (OSError, ValueError) as e:
            wrong.append(str(e))
    if not have and not wrong:
        return _phone(dry)
    sides = list(have)
    if keep and any(not s.user and not s.away for s in sides):
        wrong.append("can't find VS Code's folder on Windows")
    if keep and not wrong:
        try:
            settings.may_change()
            lines = _move_settings(sides, dry)
            said, wrong = _move_state(sides, wsl, dry)
            lines += said
        except (OSError, ValueError) as e:
            wrong.append(str(e))
    lines += [f"{s.name}: {s.away} keeps the modes and starters picked there. mentat can't read them from here." for s in sides if s.away and keep]
    if wrong and keep:
        return [*lines, f"mentat's extension stays in VS Code for now: {'. '.join(wrong)}. Put that right, then run mentat update again."]
    lines += [f"mentat couldn't look for its old VS Code extension: {w}" for w in wrong]
    for side, found in have.items():
        for ext, profile in found:
            where = f"{ext} in {side.name}" + (f", profile {profile}" if profile else "")
            why = "" if dry else _take_out(side, ext, profile)
            try:
                if not why and not dry and (ext, profile) in _installed(side):
                    why = "VS Code still lists it"
            except (OSError, ValueError) as e:
                why = str(e)
            lines.append(f"Still there: {where}. {why}" if why else f"Taken out: {where}.")
    lines += _phone(dry)
    return ["Only a look, nothing is changed. It would say:", *lines] if dry else lines
