"""Pack the VS Code extension (vscode-extension/) into a .vsix, Python stdlib only.

mentat has one version, made when it is built, not committed: <major>.<minor> from vscode-extension/package.json
and the patch is the number of commits on the built commit (`git rev-list --count HEAD`), so every merge to
main is a new, higher version and no PR has to bump anything. The wheel build (hatch_build.py) puts that
version in the package metadata and packs mentat/ext/mentat-agent.vsix with the same version in its
package.json. A source checkout without a built vsix (editable install) packs one on demand (vscode.bundled_vsix).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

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



def build_version(root: Path) -> str:
    """mentat's version for a build of the checkout at `root` (see the module docstring).

    MENTAT_VERSION overrides it. Without git history (no .git, or a shallow clone, whose count would be too
    low) the patch is 0, which reads as "unknown build", never as a newer one."""
    if os.environ.get("MENTAT_VERSION"):
        return os.environ["MENTAT_VERSION"].strip()
    major, minor = json.loads((root / "vscode-extension" / "package.json").read_text())["version"].split(".")[:2]
    patch = 0
    try:
        git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=20)
        if git("rev-parse", "--is-shallow-repository").stdout.strip() == "false":
            out = git("rev-list", "--count", "HEAD").stdout.strip()
            patch = int(out) if out.isdigit() else 0
    except (OSError, subprocess.TimeoutExpired):
        pass
    return f"{major}.{minor}.{patch}"


def build(ext_dir: Path, out: Path, version: str) -> Path:
    """Pack ext_dir into out, with `version` in its package.json and manifest."""
    pkg = json.loads((ext_dir / "package.json").read_text())
    pkg["version"] = version
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=out.parent, prefix=f".{out.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        os.close(fd)
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", CONTENT_TYPES)
            zf.writestr("extension.vsixmanifest", manifest(pkg))
            for p in sorted(ext_dir.rglob("*")):
                if not p.is_file():
                    continue
                name = f"extension/{p.relative_to(ext_dir).as_posix()}"
                if name == "extension/package.json":
                    zf.writestr(name, json.dumps(pkg, indent=2) + "\n")
                else:
                    zf.write(p, name)
        if os.name != "nt":
            os.chmod(tmp, 0o644)
        for attempt in range(20):
            try:
                os.replace(tmp, out)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 19:
                    raise
                time.sleep(0.025)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return out
