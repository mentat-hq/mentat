"""Package vscode-extension/ into src/mentat/ext/mentat-agent.vsix using Python stdlib only.

--bump      bump the patch version first
--sync      copy package.json's version to the Python package (no bump)

One version for all of mentat: vscode-extension/package.json is the source of truth. --bump and --sync
copy it to pyproject.toml, src/mentat/__init__.py and uv.lock, and tests/test_version.py checks they match.
--install   install the bundled vsix into VS Code
--try       local test without touching the repo: build a vsix in a temp dir (not the bundled one),
            install it, and install the CLI from this working tree. Commit nothing; `mentat update`
            or Update puts you back on GitHub main.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "vscode-extension"
OUT_VSIX = ROOT / "src" / "mentat" / "ext" / "mentat-agent.vsix"

CONTENT_TYPES = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension=".json" ContentType="application/json"/>
  <Default Extension=".js" ContentType="application/javascript"/>
  <Default Extension=".svg" ContentType="image/svg+xml"/>
  <Default Extension=".png" ContentType="image/png"/>
  <Default Extension=".md" ContentType="text/markdown"/>
  <Default Extension=".vsixmanifest" ContentType="text/xml"/>
</Types>
"""


def manifest(pkg: dict) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="en-US" Id="{pkg['name']}" Version="{pkg['version']}" Publisher="{pkg['publisher']}"/>
    <DisplayName>{pkg['displayName']}</DisplayName>
    <Description xml:space="preserve">{pkg['description']}</Description>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code"/>
  </Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Icons.Default" Path="extension/media/icon.png" Addressable="true"/>
  </Assets>
</PackageManifest>
"""


def build(out: Path = OUT_VSIX) -> Path:
    pkg = json.loads((EXT_DIR / "package.json").read_text())
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("extension.vsixmanifest", manifest(pkg))
        for p in sorted(EXT_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, f"extension/{p.relative_to(EXT_DIR).as_posix()}")
    return out


# Where the Python side keeps its copy of the version: (file, pattern whose group 1 is the version).
VERSION_COPIES = [
    (ROOT / "pyproject.toml", re.compile(r'(?m)^version = "([^"]+)"')),
    (ROOT / "src" / "mentat" / "__init__.py", re.compile(r'(?m)^__version__ = "([^"]+)"')),
    (ROOT / "uv.lock", re.compile(r'name = "mentat"\nversion = "([^"]+)"')),
]


def ext_version() -> str:
    return json.loads((EXT_DIR / "package.json").read_text())["version"]


def version_copies() -> dict[str, str | None]:
    """The version each Python-side file holds now (None when the pattern isn't found)."""
    out = {}
    for f, pat in VERSION_COPIES:
        m = pat.search(f.read_text()) if f.exists() else None
        out[f.relative_to(ROOT).as_posix()] = m.group(1) if m else None
    return out


def sync_versions(version: str | None = None) -> str:
    """Write package.json's version (or `version`) into every Python-side copy."""
    version = version or ext_version()
    for f, pat in VERSION_COPIES:
        if not f.exists():
            continue
        text = f.read_text()
        m = pat.search(text)
        if m:
            f.write_text(text[:m.start(1)] + version + text[m.end(1):])
    return version


def bump_patch() -> str:
    pkg_path = EXT_DIR / "package.json"
    pkg = json.loads(pkg_path.read_text())
    major, minor, patch = (int(x) for x in pkg["version"].split("."))
    pkg["version"] = f"{major}.{minor}.{patch + 1}"
    pkg_path.write_text(json.dumps(pkg, indent=2) + "\n")
    return sync_versions(pkg["version"])


def install(vsix: Path) -> None:
    targets = [[], ["--extensions-dir", str(Path.home() / ".vscode-server" / "extensions")]]
    for extra in targets:
        subprocess.run(["code", *extra, "--install-extension", str(vsix), "--force"], check=True)


def try_local() -> None:
    """Install the working tree (extension + CLI) for a local test, leaving the repo untouched."""
    out = build(Path(tempfile.mkdtemp(prefix="mentat-try-")) / "mentat-agent.vsix")
    print(f"Built {out} (working tree, not committed)")
    install(out)
    subprocess.run(["uv", "tool", "install", "--force", "--offline", "--link-mode=copy", str(ROOT)], check=True)
    print("Installed. Reload the VS Code window (Developer: Reload Window) to test.")


if __name__ == "__main__":
    if "--try" in sys.argv[1:]:
        try_local()
        sys.exit(0)
    if "--bump" in sys.argv[1:]:
        print(f"Bumped mentat version to {bump_patch()}")
    elif "--sync" in sys.argv[1:]:
        print(f"Synced mentat version {sync_versions()}")
    out = build()
    print(f"Built {out} ({out.stat().st_size} bytes)")
    if "--install" in sys.argv[1:]:
        install(out)
