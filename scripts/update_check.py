#!/usr/bin/env python3
"""An update from one mentat to another, as `mentat update` does it, in a made-up home. Real installs with uv.

  update_check.py OLD [NEW]   two commits of this clone, such as v0.2.1173 HEAD, or a wheel's path

Installs OLD, saves a chat and settings, puts NEW over it and starts its `mentat update --ext-only`:
killed at several moments, then to its end, then once more. Then it goes back to OLD, which must still read what NEW saved,
and to NEW again. Then it loads the page and uninstalls everything."""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KILLED = (0.15, 0.3, 0.45, 0.6, 0.9, 1.3)  # seconds into the update
CHAT = '{"messages": [{"role": "user", "content": "a chat from before"}]}'
SETTINGS, ALLOWED = '{"autoEdit": true, "historyKeep": "30 days", "_fromVSCode": true, "_allowedFromVSCode": true}', '{"allowed_commands": ["make"]}'
PAGE = '{"pinnedStarters": ["tests"], "fromVSCode": ["pinnedStarters"]}'  # what 0.2.1173 leaves after the switch

# A chat as mentat itself saves it, once open and once filed, and what a version sees of both
AGENT = """import sys
from pathlib import Path
from mentat import agent, settings
home = Path.home()
a = agent.Agent(home, "fake:1b", agent.TerminalUI(), session_file=home / ".local/share/mentat/sessions/both.json")
"""
SAVES = AGENT + """
for text in ("a filed chat", "an open chat"):
    a.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": "yes"}]
    a.chat_record.job_start(1, "a job")
    a.save_session()
    if text == "a filed chat":
        a.reset()
settings.save({"historyKeep": "90 days", "railStyle": "stars"})
"""
READS = AGENT + """
now = settings.load()
print(a.load_session(), a.messages[-2]["content"], [c["title"] for c in a.list_sessions()], now["historyKeep"], now["railStyle"], now["autoEdit"])
"""
SEEN = "2 an open chat ['a filed chat'] 90 days stars True"


def main(old: str, new: str) -> None:
    uv = shutil.which("uv")
    if not uv:
        sys.exit("needs uv")
    with tempfile.TemporaryDirectory(prefix="mentat-update-") as tmp:
        home = Path(tmp).resolve()
        kept = {home / ".local/share/mentat/sessions/before.json": CHAT, home / ".config/mentat/settings.json": SETTINGS,
                home / ".config/mentat/access.json": ALLOWED, home / ".local/share/mentat/page.json": PAGE}
        for file, text in kept.items():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "UV_TOOL", "MENTAT_")) and k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        (home / "run").mkdir(mode=0o700)
        env |= {"HOME": str(home), "XDG_RUNTIME_DIR": str(home / "run"),  # never the real services of this computer
                "PATH": f"{home}/bin:{home}/.local/bin:{Path(uv).parent}:/usr/bin:/bin", "MENTAT_MODEL_ENSURE": "off",
                "UV_CACHE_DIR": subprocess.run([uv, "cache", "dir"], capture_output=True, text=True, check=True).stdout.strip()}

        def run(*cmd: str, ok: bool = True) -> str:
            done = subprocess.run(cmd, cwd=home, env=env, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
            said = done.stdout + done.stderr
            if ok and done.returncode:
                sys.exit(f"FAILED ({done.returncode}): {' '.join(cmd)}\n{said}")
            return said

        def install(ref: str) -> None:
            if ref.endswith(".whl"):
                what = str(Path(ref).resolve(strict=True))
            else:
                commit = subprocess.run(["git", "rev-parse", f"{ref}^{{commit}}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
                what = f"git+file://{ROOT}@{commit}"
            run(uv, "tool", "install", "--force", "--link-mode=copy", what)
            print(f"{ref}: {run('mentat', '--version').strip()}")
        install(old)
        run("mentat", "update", "--ext-only")
        install(new)
        for secs in KILLED:
            proc = subprocess.Popen(["mentat", "update", "--ext-only"], cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
            time.sleep(secs)
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        print(run("mentat", "update", "--ext-only"))
        for again in ("the update", "a second update"):
            if changed := [f.name for f, text in kept.items() if not json.loads(text).items() <= json.loads(f.read_text()).items()]:
                sys.exit(f"FAILED after {again}: changed {', '.join(changed)}")
            run("mentat", "update", "--ext-only")
        python = str(home / ".local/share/uv/tools/mentat/bin/python")
        run(python, "-c", SAVES)
        for step, ref in enumerate((new, old, new)):
            if step:
                install(ref)
                run("mentat", "update", "--ext-only")
            if (seen := run(python, "-c", READS).strip()) != SEEN:
                sys.exit(f"FAILED: {ref} reads the chats and settings of {new} as\n{seen}\nnot as\n{SEEN}")
        print(f"{old} reads what {new} saved, and {new} what {old} left")
        run("mentat", "setup", "--skip-vscode", "--dry-run", "--yes")
        server = subprocess.Popen(["mentat", "web", "--serve"], cwd=home, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # as after a start of the computer
        try:
            page(run, home)
            print(run("mentat", "uninstall", "--yes", "--chats"))
            server.wait(20)
        finally:
            if server.poll() is None:
                os.killpg(server.pid, signal.SIGKILL)
                server.wait()
        left = [str(p.relative_to(home)) for p in (home / ".local/bin/mentat", home / ".local/share/uv/tools/mentat", next(iter(kept)),
                home / ".config/systemd/user/mentat.service", *(home / ".local/share/applications").glob("*mentat*")) if os.path.lexists(p)]
        if left or not (home / ".config/mentat/settings.json").exists():
            sys.exit(f"FAILED: uninstall left {left}" if left else "FAILED: uninstall took the settings, and nobody asked for that")
        if ran := subprocess.run(["pgrep", "-af", str(home)], capture_output=True, text=True).stdout.strip():
            sys.exit(f"FAILED: still runs after the uninstall:\n{ran}")
    print("OK: nothing was lost, the page loads, and the uninstall took mentat away")


def page(run, home: Path) -> None:
    """Loads it and every file it names."""
    python = str(home / ".local/share/uv/tools/mentat/bin/python")
    found, end = None, time.monotonic() + 30
    while not found and time.monotonic() < end:
        time.sleep(0.5)
        found = re.search(r"http://([^/:\s]+):(\d+)(/\S*)", run(python, "-c", "from mentat import starter; print(starter.ask())"))
    if not found:
        sys.exit("FAILED: the page gave no address")
    host, port, path = found.groups()

    def get(path: str) -> bytes:
        con = http.client.HTTPConnection("127.0.0.1", int(port), timeout=10)
        con.request("GET", path, headers={"Host": f"{host}:{port}"})
        got = con.getresponse()
        body = got.read()
        if got.status != 200:
            sys.exit(f"FAILED: {path.partition('?')[0]} answers {got.status}")
        return body
    files = re.findall(r'(?:src|href)="?(/media/[^">\s]+)', get(path.partition("#")[0]).decode())
    if not any(f.endswith("app.js") for f in files):
        sys.exit(f"FAILED: the page doesn't name app.js: {files}")
    for file in files:
        get(file)
    print(f"the page loads, with {len(files)} files")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "HEAD")
