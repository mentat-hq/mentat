"""Build a self-contained offline installer tarball (dist/mentat-offline.tar.gz).

Contains mentat's Python wheel with its page, the wheels it needs (pinned by uv.lock), install.sh (Linux/WSL), install.ps1
(Windows: runs install.sh inside WSL), and README-OFFLINE.txt. mentat's own Python is a file beside it (dist/mentat-python-MACHINE.tar.gz).
Also writes dist/install.ps1 and dist/install.sh: the online installers, fixed to this build's release and wheel checksum.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import subprocess
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
# What `mentat web` shows and its app icon
PAGE = ("page/host.js", "page/app.js", "page/theme.css", "page/icons/mentat.svg", "page/icons/mentat.ico",
        *(f"page/media/{name}" for name in ("panel.html", "views.js", "rail.js", "markdown.js", "palette.css", "panel.css", "rail.css", "settings.css", "worker.css")))

INSTALL_SH = """#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"  # Windows starts this without your login's PATH
DIR="$(cd "$(dirname "$0")" && pwd)"
WHL="$(ls "$DIR"/mentat-*.whl | head -n 1)"
command -v uv >/dev/null || {
  echo "mentat installs with uv. Copy it to ~/.local/bin on this computer (one file, https://github.com/astral-sh/uv/releases), then run this again." >&2
  exit 1
}

# mentat's own Python, as release.PYTHON says. Unpacked beside its place first: one that was cut off is never used
WANT=">=3.14.5,<3.15"
OWN="$HOME/.local/share/mentat/python"
FILE="mentat-python-$(uname -m).tar.gz"
for at in "$DIR/$FILE" "$DIR/../$FILE"; do
  [ -f "$at" ] || continue
  mkdir -p "$OWN"
  new="$(mktemp -d "$OWN/.new-XXXXXX")"
  trap 'rm -rf "$new"' EXIT
  tar -xzf "$at" -C "$new" || { echo "$at is damaged. Copy it to this computer again. Nothing was installed." >&2; exit 1; }
  for python in "$new"/cpython-*; do [ -e "$OWN/${python##*/}" ] || mv "$python" "$OWN/"; done
  break
done
PYTHON="$(UV_PYTHON_INSTALL_DIR="$OWN" UV_PYTHON_PREFERENCE=only-managed uv python find --offline --system "$WANT")" || {
  echo "mentat needs its own Python 3.14, and uv finds none here. Nothing was installed." >&2
  echo "Put $FILE beside mentat-offline.tar.gz (both are at https://github.com/mentat-hq/mentat/releases/latest), then run this again." >&2
  echo "Is there no such file for this kind of processor? Copy the folder $OWN from a computer that has it and the same kind of processor." >&2
  exit 1
}
uv tool install --offline --no-index --find-links "$DIR" --force --no-cache --link-mode=copy --python "$PYTHON" "$WHL"

MENTAT="$(command -v mentat || echo "$HOME/.local/bin/mentat")"
"$MENTAT" setup --app-only || echo "To try that again: mentat setup --app-only" >&2
echo "Done. The model engine and a model come from another computer: see README-OFFLINE.txt."
"""

INSTALL_PS1 = """$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
  Write-Host "mentat runs in Linux inside Windows. Install WSL 2 with Ubuntu first, then run this again."
  exit 1
}
wsl.exe --cd $Dir -- bash ./install.sh
exit $LASTEXITCODE
"""

README_OFFLINE = """mentat's offline installer (needs no internet)
==============================================

It needs two more files on this computer: mentat-python-x86_64.tar.gz from the same release, and uv
(one file, https://github.com/astral-sh/uv/releases) in ~/.local/bin, inside WSL on Windows.

Linux / WSL:
  tar -xzf mentat-offline.tar.gz      (leave mentat-python-x86_64.tar.gz beside it, as it is)
  cd mentat-offline
  ./install.sh

Windows, in PowerShell (installs into your default WSL Linux):
  tar -xzf mentat-offline.tar.gz
  powershell -ExecutionPolicy Bypass -File .\\mentat-offline\\install.ps1

The model engine and a model are not in this bundle. Copy both from a computer where mentat already works:
  the folders engine and models in ~/.local/share/mentat (inside WSL on Windows)

Then search for "mentat" in your apps, or run: mentat web
"""


def pinned_installer(whl: Path, script: str = "install.ps1") -> str:
    """install.ps1 or install.sh with this wheel's release URL and SHA256 filled in: it installs this release and no other."""
    text = (ROOT / script).read_text(encoding="utf-8")
    version = re.fullmatch(r"mentat-([0-9.]+)-py3-none-any\.whl", whl.name)
    if not version:
        raise ValueError(f"unexpected wheel name: {whl.name}")
    url = f"https://github.com/mentat-hq/mentat/releases/download/v{version[1]}/{whl.name}"
    url_line, sha_line = ('$pinnedWheel = ""\n', '$pinnedSha256 = ""\n') if script.endswith(".ps1") else ('wheel=""\n', 'sha256=""\n')
    for empty, value in ((url_line, url), (sha_line, hashlib.sha256(whl.read_bytes()).hexdigest())):
        if text.count(empty) != 1:
            raise ValueError(f"{script} must have one line: {empty.strip()}")
        text = text.replace(empty, empty.replace('""', f'"{value}"'))
    return text


def needed_wheels(lock: dict) -> list[dict]:
    """The wheels mentat needs besides its own, as uv.lock pins them: url and hash, one per package, fit for any computer."""
    packages = {p["name"]: p for p in lock["package"]}
    names, todo = [], ["mentat"]
    while todo:
        for dep in packages[todo.pop()].get("dependencies", []):
            if dep["name"] not in names:
                names.append(dep["name"])
                todo.append(dep["name"])
    out = []
    for name in names:
        any_computer = [w for w in packages[name].get("wheels", []) if w["url"].endswith("-none-any.whl")]
        if not any_computer:
            raise ValueError(f"{name} has no wheel that fits every computer, so it can't go in the offline bundle")
        out.append(any_computer[0])
    return out


def download(wheel: dict, folder: Path) -> Path:
    with urllib.request.urlopen(wheel["url"], timeout=60) as r:
        data = r.read()
    if "sha256:" + hashlib.sha256(data).hexdigest() != wheel["hash"]:
        raise ValueError(f"{wheel['url']} is not the file uv.lock names")
    path = folder / wheel["url"].rsplit("/", 1)[1]
    path.write_bytes(data)
    return path


def build_python() -> Path:
    """The newest Python that .python-version allows, as uv downloads and checks it, packed for this kind of computer."""
    DIST.mkdir(exist_ok=True)
    out = DIST / f"mentat-python-{platform.machine()}.tar.gz"
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "UV_PYTHON_INSTALL_DIR": tmp, "UV_PYTHON_PREFERENCE": "only-managed"}
        subprocess.run(["uv", "python", "install", "--no-bin", (ROOT / ".python-version").read_text().strip()], env=env, check=True)
        found = [p for p in Path(tmp).glob("cpython-*") if not p.is_symlink()]  # uv adds a link with a shorter name
        if len(found) != 1:
            raise FileNotFoundError(f"expected one Python, uv installed {[p.name for p in found]}")
        for file in found[0].glob("lib/python3*/_sysconfigdata*.py"):  # not a folder that any user of the other computer can make
            file.write_text(file.read_text().replace(str(found[0]), f"/install/{found[0].name}"))

        def nobodys(info: tarfile.TarInfo) -> tarfile.TarInfo:  # as root, tar gives each file to the number that it names
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            return info
        with tarfile.open(out, "w:gz") as tf:
            tf.add(found[0], arcname=found[0].name, filter=nobodys)
    return out


def build_bundle() -> Path:
    DIST.mkdir(exist_ok=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(DIST)], cwd=ROOT, check=True)
    wheels = sorted(DIST.glob("mentat-*.whl"))
    if not wheels:
        raise FileNotFoundError("No wheel produced in dist/")
    whl = wheels[-1]
    with zipfile.ZipFile(whl) as zf:
        if missing := {f"mentat/{name}" for name in PAGE} - set(zf.namelist()):
            raise FileNotFoundError(f"The wheel lacks files of the page: {', '.join(sorted(missing))}")

    for script in ("install.ps1", "install.sh"):
        (DIST / script).write_text(pinned_installer(whl, script), encoding="utf-8", newline="")

    out = DIST / "mentat-offline.tar.gz"
    stage = DIST / "mentat-offline"
    stage.mkdir(exist_ok=True)
    (stage / "install.sh").write_text(INSTALL_SH)
    (stage / "install.sh").chmod(0o755)
    (stage / "install.ps1").write_text(INSTALL_PS1)
    (stage / "README-OFFLINE.txt").write_text(README_OFFLINE)
    needed = [download(w, stage) for w in needed_wheels(tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8")))]

    with tarfile.open(out, "w:gz") as tf:
        tf.add(whl, arcname=f"mentat-offline/{whl.name}")
        for name in ("install.sh", "install.ps1", "README-OFFLINE.txt", *(p.name for p in needed)):
            tf.add(stage / name, arcname=f"mentat-offline/{name}")
    return out


if __name__ == "__main__":
    for built in (build_bundle(), build_python()):
        print(f"Built {built} ({built.stat().st_size} bytes)")
