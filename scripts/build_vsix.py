"""Pack vscode-extension/ into a .vsix for a local test (Python stdlib only).

Nothing here is committed: the wheel build packs the real one (hatch_build.py), and the version comes from
the commit count (src/mentat/vsix.py), so a PR never bumps a version or rebuilds a binary.

(no flag)   build dist/mentat-agent.vsix with this checkout's version
--install   ...and install it into VS Code
--try       local test of the working tree: install that vsix and the CLI from this tree (`mentat update`
            or Update puts you back on GitHub main)
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "vscode-extension"
OUT_VSIX = ROOT / "dist" / "mentat-agent.vsix"

_spec = importlib.util.spec_from_file_location("_mentat_vsix", ROOT / "src" / "mentat" / "vsix.py")
vsix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vsix)


def build(out: Path = OUT_VSIX) -> Path:
    return vsix.build(EXT_DIR, out, vsix.build_version(ROOT))


def install(path: Path) -> None:
    targets = [[], ["--extensions-dir", str(Path.home() / ".vscode-server" / "extensions")]]
    for extra in targets:
        subprocess.run(["code", *extra, "--install-extension", str(path), "--force"], check=True)


if __name__ == "__main__":
    out = build()
    print(f"Built {out} (mentat {vsix.build_version(ROOT)}, {out.stat().st_size} bytes)")
    if "--install" in sys.argv[1:] or "--try" in sys.argv[1:]:
        install(out)
    if "--try" in sys.argv[1:]:
        subprocess.run(["uv", "tool", "install", "--force", "--link-mode=copy", str(ROOT)], check=True)
        print("Installed. Reload the VS Code window (Developer: Reload Window) to test.")
