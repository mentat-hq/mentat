"""The WSL half of scripts/wsl_terminal_check.ps1, run with mentat's own Python. Nothing here presses a key.

  clipboard PATH   read the real Windows clipboard's picture, and the picture at a C:\\ path
  keys             show nothing; write down the bytes Windows Terminal sends for each key, until "Z"
  listening        wait until `keys` listens
  chat             mentat's terminal chat against the fake model, its screen recorded
  ready            wait until the chat takes input
  screen TEXT      wait until the chat has shown TEXT
  sent MARK        wait for the message with MARK, print its text and picture sizes
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

DIR = Path("/tmp/wsl-check")
KEYS, SCREEN, REQUESTS = DIR / "keys.txt", DIR / "screen.log", DIR / "requests.jsonl"
MARKS = ["alt-v", "slash-paste", "path-text", "plain-text", "ctrl-v", "empty"]
PORT = 11999
WAIT_S = 25  # PowerShell alone may take 10 s to read the clipboard


def size(b64: str) -> str:
    raw = base64.b64decode(b64)
    return "{}x{}".format(*struct.unpack(">II", raw[16:24])) if raw.startswith(b"\x89PNG") else "not a PNG"


def clipboard(path: str) -> None:
    from mentat import pictures
    shutil.rmtree(DIR, ignore_errors=True)  # the first step: an earlier run's messages must not count
    b64, why = pictures.from_clipboard()
    found = pictures.path_of(path)
    print(f"clipboard={size(b64) if b64 else why} path={size(pictures.from_file(found) or '') if found else 'not found'}")


def keys() -> None:
    import termios
    import tty
    was = termios.tcgetattr(0)
    tty.setraw(0)
    os.write(1, b"\x1b[?2004h")
    KEYS.write_text("listening")
    got = b""
    try:
        while not got.endswith(b"Z"):
            got += os.read(0, 1024)
            KEYS.write_text(repr(got))
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, was)


def chat() -> None:
    home, proj = DIR / "home", DIR / "proj"
    proj.mkdir(parents=True, exist_ok=True)
    trust = home / ".config" / "mentat" / "access.json"
    trust.parent.mkdir(parents=True, exist_ok=True)
    trust.write_text(json.dumps({"trusted_folders": [str(proj)]}))
    turns = [{"when": m, "steps": [{"say": f"got {m}"}]} for m in MARKS]
    (DIR / "script.json").write_text(json.dumps({"model": "fake:1b", "turns": turns}))
    fake = subprocess.Popen([sys.executable, str(Path(__file__).parent / "uicheck" / "fake_ollama.py"),
                             str(DIR / "script.json"), "--port", str(PORT), "--log", str(REQUESTS)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env = {**os.environ, "HOME": str(home), "MENTAT_LLAMACPP_API": f"http://127.0.0.1:{PORT}"}
    mentat = shutil.which("mentat") or str(Path(sys.executable).with_name("mentat"))
    try:
        time.sleep(1)
        subprocess.run(["script", "-qfc", f"{mentat} --model fake:1b --incognito --no-checks", str(SCREEN)],
                       env=env, cwd=proj, check=False)
    finally:
        fake.kill()


def shown() -> str:
    """The chat's screen as it looks now, with the lines that scrolled off above it."""
    import pyte
    raw = SCREEN.read_bytes().decode("utf-8", "replace") if SCREEN.exists() else ""  # read_text drops the \r
    window = re.search(r'COLUMNS="(\d+)" LINES="(\d+)"', raw[:300])  # script's own first line
    cols, lines = map(int, window.groups()) if window else (120, 30)
    screen = pyte.HistoryScreen(cols, lines, history=2000)
    pyte.Stream(screen).feed(raw)
    past = ["".join(row[x].data for x in range(cols)) for row in screen.history.top]
    return "\n".join(line.rstrip() for line in past + screen.display)


def until(test, what: str):
    end = time.monotonic() + WAIT_S
    while time.monotonic() < end:
        if found := test():
            return found
        time.sleep(0.2)
    print(f"never came: {what}. The screen's end: {shown()[-600:]!r}")
    sys.exit(1)


def message(mark: str) -> str:
    for line in REQUESTS.read_text().splitlines() if REQUESTS.exists() else []:
        for m in json.loads(line)["messages"]:
            parts = m["content"] if isinstance(m.get("content"), list) else [{"text": str(m.get("content"))}]
            text = " ".join(p["text"] for p in parts if p.get("text"))
            if m.get("role") == "user" and mark in text:
                urls = [p["image_url"]["url"] for p in parts if p.get("image_url")]
                return f"text={text!r} pictures={[size(u.split(',', 1)[1]) for u in urls]}"
    return ""


def main() -> None:
    DIR.mkdir(exist_ok=True)
    what, *rest = sys.argv[1:]
    if what == "clipboard":
        clipboard(rest[0])
    elif what == "keys":
        keys()
    elif what == "chat":
        chat()
    elif what == "listening":
        until(KEYS.exists, "the key listener")
    elif what == "ready":
        until(lambda: "┃ Try" in shown(), "the chat's input box")
    elif what == "screen":
        until(lambda: rest[0] in shown(), rest[0])
    elif what == "sent":
        print(until(lambda: message(rest[0]), f"a message with {rest[0]}"))
        until(lambda: f"got {rest[0]}" in shown(), "the answer")


if __name__ == "__main__":
    main()
