#!/usr/bin/env python3
"""Is this machine ready to work on mentat? Checks the local tools and prints the fix for each missing one.

  python3 scripts/maintainer_check.py

It only looks: it installs nothing and changes no setting. Exit 0 when scripts/prepush.sh can run here, 1 when something
under "Every push" is missing. The other groups never fail it. Start page: docs/maintainers.md.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))
import ci_guards  # noqa: E402  (which commit emails a push accepts)
from mentat import enginebuild  # noqa: E402  (the libraries llama.cpp's server needs)

PYTHON, NODE = (3, 10), 22  # the hooks run on the system's python3; uv brings the 3.11 or newer that mentat itself needs
# The same places the check scripts look in: scripts/vscode-real-check.mjs and scripts/uicheck/run.mjs.
VSCODE = ("/usr/share/code/code", "/opt/visual-studio-code/code", "/snap/code/current/usr/share/code/code",
          "/Applications/Visual Studio Code.app/Contents/MacOS/Electron")
CHROME = ("/snap/bin/chromium", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome")
Row = "tuple[bool, str, str]"  # ready?, what, fix


def run(*cmd: str) -> tuple[int, str]:
    """(exit code, output); 127 when the program is missing or hangs."""
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, r.stdout.strip()


def has(tool: str, fix: str, why: str = "") -> Row:
    return bool(shutil.which(tool)), tool + (f" ({why})" if why else ""), fix


def node() -> Row:
    found = re.match(r"v(\d+)", run("node", "--version")[1])
    ok = bool(found) and int(found[1]) >= NODE and bool(shutil.which("npm"))
    return ok, f"Node {NODE} or newer, with npm (found: {found[0] if found else 'none'})", \
        "https://nodejs.org/en/download, or on Ubuntu: sudo snap install node --classic"


def email() -> Row:
    mail = run("git", "config", "user.email")[1]
    return bool(run("git", "config", "user.name")[1] and ci_guards.ALLOWED_EMAIL_RE.search(mail)), \
        "git name, and an email that isn't personal (every commit is public)", \
        'git config user.name "YOUR NAME" && git config user.email "YOUR-GITHUB-LOGIN@users.noreply.github.com"'


def libraries() -> Row:
    why = enginebuild.missing_libraries()
    return not why, "libraries of the model server (libgomp, libstdc++)", why.rpartition("Install with: ")[2]


def hooks() -> Row:
    path = run("git", "rev-parse", "--git-path", "hooks")[1]
    return (ROOT / path).resolve() == ROOT / ".githooks", "git hooks on in this clone", "git config core.hooksPath .githooks"


def file_at(what: str, env: str, places: tuple[str, ...], fix: str) -> Row:
    return any(p and Path(p).exists() for p in (os.environ.get(env), *places)), what, f"{fix}, or set {env} to its path"


def sandbox() -> Row:
    if not shutil.which("bwrap"):
        return False, "bwrap (sandbox tests)", "sudo apt install bubblewrap"
    return run("bwrap", "--ro-bind", "/", "/", "true")[0] == 0, "bwrap can start a sandbox (sandbox tests)", \
        "installed, but this system blocks it, as containers and newer Ubuntu do; leave it, CI runs those tests"


def groups() -> list[tuple[str, list[Row]]]:
    apt = "sudo apt install "
    return [
        ("Every push", [
            (sys.version_info >= PYTHON, f"python3 {PYTHON[0]}.{PYTHON[1]} or newer", apt + "python3"),
            has("curl", apt + "curl", "downloads the secret scanner on the first commit"),
            has("uv", "curl -LsSf https://astral.sh/uv/install.sh | sh, then open a new terminal"),
            node(),
            has("pgrep", apt + "procps"),
            libraries(),
            email(),
            hooks(),
            (run("git", "rev-parse", "--verify", "-q", "origin/main")[0] == 0, "origin/main is known here",
             "git fetch origin main:refs/remotes/origin/main"),
        ]),
        ("Pull requests", [
            (run("gh", "auth", "token")[0] == 0, "gh, logged in", "https://cli.github.com, then: gh auth login"),
        ]),
        ("UI changes", [
            ((ROOT / "ui/node_modules/.package-lock.json").is_file(), "packages for the panel's views",
             "npm ci --ignore-scripts --prefix ui"),
            file_at("Chromium or Chrome", "MENTAT_UICHECK_CHROME", CHROME, "sudo snap install chromium"),
            file_at("VS Code", "MENTAT_VSCODE", VSCODE, "https://code.visualstudio.com/download"),
        ]),
        ("Tests skipped without these (CI runs them, except restic)", [
            has("flock", apt + "util-linux"), has("age", apt + "age"), has("zstd", apt + "zstd"),
            has("restic", apt + "restic"), sandbox(),
        ]),
    ]


def report(found: list[tuple[str, list[Row]]]) -> int:
    for title, rows in found:
        print(f"\n{title}")
        for ok, what, fix in rows:
            print(f"  [ok]      {what}" if ok else f"  [missing] {what}\n            fix: {fix}")
    missing = sum(not ok for ok, _, _ in found[0][1])
    if missing:
        print(f"\n{missing} missing for a push. Fix those, then run this again.")
        return 1
    print("\nReady to push. Now run: bash scripts/prepush.sh")
    return 0


if __name__ == "__main__":
    raise SystemExit(report(groups()))
