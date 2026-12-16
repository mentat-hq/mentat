"""Package vscode-extension/ into src/mentat/ext/mentat-agent.vsix using Python stdlib only."""

from __future__ import annotations

import json
import subprocess
import sys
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


def build() -> Path:
    pkg = json.loads((EXT_DIR / "package.json").read_text())
    OUT_VSIX.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_VSIX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("extension.vsixmanifest", manifest(pkg))
        for p in sorted(EXT_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, f"extension/{p.relative_to(EXT_DIR).as_posix()}")
    return OUT_VSIX


def bump_patch() -> str:
    pkg_path = EXT_DIR / "package.json"
    pkg = json.loads(pkg_path.read_text())
    major, minor, patch = (int(x) for x in pkg["version"].split("."))
    pkg["version"] = f"{major}.{minor}.{patch + 1}"
    pkg_path.write_text(json.dumps(pkg, indent=2) + "\n")
    return pkg["version"]


def install(vsix: Path) -> None:
    targets = [[], ["--extensions-dir", str(Path.home() / ".vscode-server" / "extensions")]]
    for extra in targets:
        subprocess.run(["code", *extra, "--install-extension", str(vsix), "--force"], check=True)


if __name__ == "__main__":
    if "--bump" in sys.argv[1:]:
        print(f"Bumped extension version to {bump_patch()}")
    out = build()
    print(f"Built {out} ({out.stat().st_size} bytes)")
    if "--install" in sys.argv[1:]:
        install(out)
