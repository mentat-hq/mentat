"""Build a self-contained offline installer tarball (dist/mentat-offline.tar.gz).

Contains mentat's Python wheel, the wheels it needs (pinned by uv.lock), the standalone VS Code .vsix extension,
install.sh (Linux/WSL), install.ps1 (Windows), and README-OFFLINE.txt.
Also writes dist/install.ps1 and dist/install.sh: the online installers, fixed to this build's release and wheel checksum.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import tarfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
VSIX = DIST / "mentat-agent.vsix"

INSTALL_SH = """#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
WHL="$(ls "$DIR"/mentat-*.whl | head -n 1)"

if command -v uv >/dev/null 2>&1; then
  uv tool install --offline --no-index --find-links "$DIR" --force --link-mode=copy "$WHL"
elif command -v python3 >/dev/null 2>&1; then
  python3 -m pip install --no-index --find-links "$DIR" --user --force-reinstall "$WHL" || {
    echo "This Python lets pip install nothing for your user. Copy uv to this computer (one file, https://github.com/astral-sh/uv/releases), then run this again." >&2
    exit 1
  }
else
  echo "Need uv or python3 installed." >&2
  exit 1
fi

if command -v code >/dev/null 2>&1; then
  code --install-extension "$DIR/mentat-agent.vsix" --force
fi

echo "Done. Reload VS Code (Ctrl+Shift+P -> Developer: Reload Window) and click the Mentat icon."
"""

INSTALL_PS1 = """$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Whl = (Get-ChildItem -Path $Dir -Filter "mentat-*.whl" | Select-Object -First 1).FullName

if (Get-Command uv -ErrorAction SilentlyContinue) {
  uv tool install --offline --no-index --find-links $Dir --force --link-mode=copy $Whl
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  python -m pip install --no-index --find-links $Dir --user --force-reinstall $Whl
} else {
  Write-Error "Need uv or python installed."
  exit 1
}

if (Get-Command code -ErrorAction SilentlyContinue) {
  code --install-extension (Join-Path $Dir "mentat-agent.vsix") --force
  Write-Host "Installed Mentat CLI + VS Code extension. Reload VS Code to activate."
} else {
  Write-Host "Installed Mentat CLI. Install mentat-agent.vsix via VS Code Extensions -> Install from VSIX..."
}
"""

README_OFFLINE = """Mentat Offline Installer (Zero Internet Required)
==================================================

Linux / WSL:
  tar -xzf mentat-offline.tar.gz
  cd mentat-offline
  ./install.sh

Windows (VS Code extension only; run install.sh inside WSL for the CLI):
  Expand-Archive / tar -xzf mentat-offline.tar.gz
  .\\mentat-offline\\install.ps1

The model engine and a model are not in this bundle. Copy both from a computer where mentat already works:
  the folders engine and models in ~/.local/share/mentat (inside WSL on Windows)
"""

THIRD_PARTY = """The wheels beside this file are other people's work, unchanged. Each one holds its own license.

python-tds is under the MIT license, except its file pytds/lcid.py, which comes from LibForensics
(Copyright 2010 Michael Murr) under the GNU Lesser General Public License, version 3 or later.
Its text is in LGPL-3.txt, and GPL-3.txt belongs to it. The source is readable in the wheel.
"""
# The texts as Debian and Ubuntu bring them, so also the computer that builds the release
LICENSES = Path("/usr/share/common-licenses")
LICENSE_SHA256 = {"LGPL-3": "e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118", "GPL-3": "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"}


def third_party(folder: Path) -> list[str]:
    """Writes the notice and the license texts that have to go with the wheels, and says their names."""
    (folder / "THIRD-PARTY.txt").write_text(THIRD_PARTY, encoding="utf-8")
    for name, sha in LICENSE_SHA256.items():
        text = (LICENSES / name).read_bytes() if (LICENSES / name).is_file() else b""
        if hashlib.sha256(text).hexdigest() != sha:
            raise ValueError(f"{LICENSES / name} isn't the license text that python-tds needs, so build the bundle on Ubuntu or Debian")
        (folder / f"{name}.txt").write_bytes(text)
    return ["THIRD-PARTY.txt", *(f"{name}.txt" for name in LICENSE_SHA256)]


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


def build_bundle() -> Path:
    DIST.mkdir(exist_ok=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(DIST)], cwd=ROOT, check=True)
    wheels = sorted(DIST.glob("mentat-*.whl"))
    if not wheels:
        raise FileNotFoundError("No wheel produced in dist/")
    whl = wheels[-1]
    # The same vsix the wheel carries (hatch_build.py packs it at build time; nothing is committed).
    with zipfile.ZipFile(whl) as zf:
        VSIX.write_bytes(zf.read("mentat/ext/mentat-agent.vsix"))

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
        tf.add(VSIX, arcname="mentat-offline/mentat-agent.vsix")
        for name in ("install.sh", "install.ps1", "README-OFFLINE.txt", *(p.name for p in needed), *third_party(stage)):
            tf.add(stage / name, arcname=f"mentat-offline/{name}")
    return out


if __name__ == "__main__":
    bundle = build_bundle()
    print(f"Built {bundle} ({bundle.stat().st_size} bytes)")
