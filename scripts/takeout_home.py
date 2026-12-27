#!/usr/bin/env python3
"""A home as VS Code leaves it, with mentat's extension in it, to try src/mentat/takeout.py on. Goes together with that file.

  takeout_home.py FOLDER [linux|wsl|code-server]   makes it and prints what must be there after setup
  takeout_home.py FOLDER --check                   says what isn't

Start setup with HOME=FOLDER and, without a real VS Code, FOLDER/bin first on PATH. FOLDER/bin/calls lists what was started."""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ID, VERSION = "mentat.mentat-agent", "0.2.900"
SETTINGS = """{
  // what mentat uses
  "mentat.model": "qwen3.5:9b", /* mine */
  "mentat.autoEdit": true,
  "mentat.allowCommands": ["make test", "echo // no comment"],
  "editor.fontSize": 14,
}
"""


def _db(file: Path, rows: dict[str, dict], wal: bool = False) -> None:
    """VS Code 1.151's own table. With `wal` the rows are still only in the -wal file, as in one that is open."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        con = sqlite3.connect(Path(tmp, file.name))
        if wal:
            con.execute("PRAGMA journal_mode=wal")
        con.execute("CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)")
        con.executemany("INSERT INTO ItemTable VALUES (?, ?)", [("other.thing", "{}"), *((k, json.dumps(v)) for k, v in rows.items())])
        con.commit()
        for made in Path(tmp).glob(f"{file.name}*"):
            if not made.name.endswith("-shm"):
                shutil.copyfile(made, file.parent / made.name)  # Windows' folders in WSL take no file rights
        con.close()


def _extensions(folder: Path, names: list[str], lists: dict[Path, list[str]]) -> None:
    for n in names:
        (folder / f"{n}-{VERSION}").mkdir(parents=True)
        (folder / f"{n}-{VERSION}/package.json").write_text(json.dumps(
            {"publisher": n.partition(".")[0], "name": n.partition(".")[2], "version": VERSION, "engines": {"vscode": "^1.106.0"}}))
    for file, listed in lists.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps([{"identifier": {"id": n}, "version": VERSION, "relativeLocation": f"{n}-{VERSION}",
                                     "location": {"$mid": 1, "path": str(folder / f"{n}-{VERSION}"), "scheme": "file"}} for n in listed]))


def _program(home: Path, file: Path, extensions: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f'#!/bin/sh\necho "{file.name} $*" >> "{home}/bin/calls"\nfor last; do :; done\nrm -r "{extensions}/$last-{VERSION}"\n')
    file.chmod(0o755)


def make(home: Path, kind: str = "linux") -> dict:
    """Fills an empty folder. What must be true afterwards: {page, settings, allowed, gone, kept}."""
    home = home.resolve()
    work = {n: home / "work" / n for n in ("etl", "web shop ü", "infra", "tried")}
    for p in work.values():
        p.mkdir(parents=True)
    (home / "bin").mkdir()
    win, dev, server = home / "windows/Users/me", f"{ID}-dev", home / ".vscode-server"
    ext, user = home / ".vscode/extensions", home / ".config/Code/User"
    if kind == "wsl":
        ext, user = server / "extensions", win / "AppData/Roaming/Code/User"
        _extensions(win / ".vscode/extensions", [ID], {win / ".vscode/extensions/extensions.json": [ID]})
        _program(home, win / "AppData/Local/Programs/Microsoft VS Code/bin/code.cmd", win / ".vscode/extensions")
        _program(home, server / "bin/abc/bin/code-server", ext)
        (home / "bin/cmd.exe").write_text(f'#!/bin/sh\ncase "$2" in echo*) echo "{win}/AppData/Roaming";; *) shift; exec "$@";; esac\n')
        (home / "bin/wslpath").write_text("#!/bin/sh\nfor last; do :; done\necho \"$last\"\n")
        (home / "bin/powershell.exe").write_text(f"""#!{sys.executable}
import json, subprocess, sys
v = json.loads(sys.stdin.readline())
sys.exit(subprocess.run([v["program"], *v["words"]]).returncode)
""")
        for f in ("cmd.exe", "powershell.exe", "wslpath"):
            (home / "bin" / f).chmod(0o755)
    elif kind == "code-server":
        ext, user = home / ".local/share/code-server/extensions", home / ".local/share/code-server/User"
    if kind != "wsl":
        _program(home, home / "bin" / ("code" if kind == "linux" else kind), ext)

    names, profile = [ID, dev, f"{ID}-theme", "other.thing"], user / "profiles/mentat-dev"
    in_profile = {profile / "extensions.json": [dev]} if kind == "linux" else {}
    _extensions(ext, names, {ext / "extensions.json": [n for n in names if n != dev or not in_profile], **in_profile})
    (user / "globalStorage").mkdir(parents=True)
    (user / "globalStorage/storage.json").write_text(json.dumps({"userDataProfiles": [{"location": "mentat-dev", "name": "mentat dev"}]}))
    (user / "settings.json").write_text(SETTINGS, encoding="utf-8")
    _db(user / "globalStorage/state.vscdb", {ID: {"mentat.pinnedStarters": ["tests"], "mentat.hiddenStarters": ["explain"], "mentat.swapped": True}})
    _db(profile / "globalStorage/state.vscdb", {dev: {"mentat.pinnedStarters": ["tests", "review"]}})

    def window(name: str, uri: str, wal: bool = False, **rows: dict) -> None:
        _db(user / "workspaceStorage" / name / "state.vscdb", {{"usual": ID, "dev": dev}[k]: v for k, v in rows.items()}, wal)
        (user / "workspaceStorage" / name / "workspace.json").write_text(json.dumps({"folder": uri}))

    def uri(p: Path) -> str:
        return p.as_uri() if kind == "linux" else p.as_uri().replace("file://", "vscode-remote://" + ("wsl%2Bubuntu" if kind == "wsl" else "localhost%3A8080"))

    window("a1", uri(work["etl"]), usual={"mentat.mode": "ask", "mentat.bigSeen": True}, dev={"mentat.mode": "auto"})
    window("b2", uri(work["web shop ü"]), wal=True, usual={"mentat.mode": "auto", "mentat.autoPreset": "careful"})
    window("c3", uri(work["infra"]), usual={"mentat.mode": "hands-off"})
    window("d4", uri(work["tried"]), dev={"mentat.mode": "ask"})
    window("e5", "vscode-remote://wsl%2Bdebian/srv/x" if kind == "wsl" else "vscode-remote://ssh-remote%2Bbox/srv/x", usual={"mentat.mode": "auto"})
    if kind == "code-server":
        shutil.rmtree(user / "workspaceStorage/e5")
    modes = {"etl": {"mode": "ask"}, "web shop ü": {"mode": "auto", "preset": "careful"}, "infra": {}, "tried": {"mode": "ask"}}
    gone = [(ext / "extensions.json", ext, ID), (next(iter(in_profile), ext / "extensions.json"), ext, dev),
            *([(win / ".vscode/extensions/extensions.json", win / ".vscode/extensions", ID)] if kind == "wsl" else [])]
    must = {"page": {"projects": {str(work[n]): m for n, m in modes.items()}, "pinnedStarters": ["tests"], "hiddenStarters": ["explain"]},
            "settings": {"model": "qwen3.5:9b", "autoEdit": True}, "allowed": ["make test", "echo // no comment"],
            "gone": [[str(at), str(folder / f"{n}-{VERSION}"), n] for at, folder, n in gone], "kept": [str(ext / f"{n}-{VERSION}") for n in names[2:]], "vscode": [str(user / "settings.json"), SETTINGS]}
    (home / "must.json").write_text(json.dumps(must, indent=2, ensure_ascii=False), encoding="utf-8")
    return must


def check(home: Path) -> list[str]:
    """What isn't as it must be."""
    def read(name: str) -> dict:
        return json.loads((home / name).read_text(encoding="utf-8")) if (home / name).exists() else {}
    must, page, wrong = read("must.json"), read(".local/share/mentat/page.json"), []
    rows = page.get("projects") or {}
    now = {**{k: page.get(k) for k in must["page"]}, "projects": {p: {k: v for k, v in r.items() if k in ("mode", "preset")} for p, r in rows.items()}}
    saved, allowed = read(".config/mentat/settings.json"), read(".config/mentat/access.json").get("allowed_commands")
    for what, want, got in [*((k, v, now[k]) for k, v in must["page"].items()), *((k, v, saved.get(k)) for k, v in must["settings"].items()),
                            ("allowed commands", must["allowed"], allowed), ("VS Code's settings", must["vscode"][1], Path(must["vscode"][0]).read_text(encoding="utf-8")),
                            ("still installed", [], [p for at, p, n in must["gone"] if Path(p).exists() and f'"{n}"' in Path(at).read_text(encoding="utf-8")]),  # VS Code
                            # takes its list's line out at once, the folder at its next start
                            ("folders kept", must["kept"], [p for p in must["kept"] if Path(p).exists()]),
                            ("projects without a time", [], [p for p, r in rows.items() if not r.get("last")])]:
        if want != got:
            wrong.append(f"{what}: must be {want}, is {got}")
    return wrong


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    at, what = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) == 3 else "linux"
    if what == "--check":
        found = check(at)
        sys.exit("\n".join(found) or None)
    at.mkdir(parents=True, exist_ok=True)
    print(json.dumps(make(at, what), indent=2, ensure_ascii=False))
