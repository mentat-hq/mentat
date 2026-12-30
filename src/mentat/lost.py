"""The window for when mentat can't start from its icon (start.py). It says so, starts it again, or goes back to the version before.

It needs nothing that may be what's broken: the standard library, release.py and basics.py, all loaded before anything
happens, since going back replaces mentat's files. Who gets in, on a random port of 127.0.0.1:

- The connection must come from this account, as in web.py. In WSL the key decides: there the browser's connections are root's.
- The browser gets a one-time code behind the # of the address and swaps it for a key, which every request carries in a
  header of its own. That keeps out a command in Sietch, which is this account on the same network.
- Host must be this server, a POST must come from its own page as JSON, and no other site may frame it.
- No request names a version. It was read from release.py's note before the window opened.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, release
from .basics import BROWSERS, QUIET, SNAP, owner
from .start import TOLD, offline
from .system import detect_os

PATIENCE = 20  # seconds for a browser to fetch the page
HELD = 15  # seconds that a question for the state waits for news
GONE = 10  # seconds without a question: the window was closed

# The same name as mentat's own window, so that the dock shows its icon.
WHERE = "/mentat"
# As starter.WINDOW, which also knows the window's size.
EDGE = r"""$a = [Console]::In.ReadLine(); $q = [string][char]34; $dir = Join-Path $env:LOCALAPPDATA 'mentat\window';
try { Start-Process msedge -ArgumentList ('--app=' + $a), ('--user-data-dir=' + $q + $dir + $q), '--no-first-run', '--no-default-browser-check' -ErrorAction Stop }
catch { Start-Process $a -ErrorAction Stop }"""


class Window(ThreadingHTTPServer):
    """What the window shows (`say`), and what was pressed in it (`pressed`)."""

    daemon_threads = True

    def __init__(self, wsl: bool):
        self.wsl, self.code, self.key = wsl, secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.pressed: queue.SimpleQueue[str] = queue.SimpleQueue()
        self.fetched = threading.Event()
        self.news = threading.Condition()
        self.state: dict = {"n": 0}
        self.asking, self.asked, self.used, self.seen = 0, time.monotonic(), False, 0
        super().__init__(("127.0.0.1", 0), _Request)
        self.home = f"127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)  # HTTPServer's asks the DNS for this computer's name
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address) -> bool:
        uid = owner(client_address, self.server_address[:2])
        return uid == os.getuid() or (self.wsl and uid in (None, 0))

    def handle_error(self, request, client_address) -> None:
        pass  # a window that closed

    def say(self, title: str, text: str, *buttons: str, bar: bool = False, code: str = "") -> None:
        """buttons: "back" and "again", the first one in colour. code: what to type in a terminal instead."""
        with self.news:
            self.state = {"n": self.state["n"] + 1, "title": title, "text": text, "buttons": buttons, "bar": bar, "code": code}
            self.news.notify_all()

    def press(self, button: object, n: object) -> None:
        """Only what this state shows, and only once."""
        with self.news:
            if n == self.state["n"] and button in self.state.get("buttons", ()):
                self.state = {**self.state, "buttons": ()}
                self.pressed.put(str(button))

    def next(self, n: object) -> dict:
        """The state, once it is another one than `n`, or after a while."""
        with self.news:
            self.asking, self.used = self.asking + 1, True  # with the first answer the code ends
            self.news.wait_for(lambda: self.state["n"] != n, HELD)
            return self.state

    def answered(self, n: int = 0) -> None:
        with self.news:
            self.asking, self.asked, self.seen = self.asking - 1, time.monotonic(), max(self.seen, n)
            self.news.notify_all()

    def redeem(self, code: object) -> str | None:
        """The key. Again for the same code while nobody has used it: Esc in a page that loads cuts the answer off."""
        with self.news:
            return self.key if not self.used and isinstance(code, str) and secrets.compare_digest(code.encode(), self.code.encode()) else None

    def wait(self) -> str | None:
        """What was pressed. None when the window is closed."""
        while True:
            with contextlib.suppress(queue.Empty):
                return self.pressed.get(timeout=0.5)
            with self.news:
                if not self.asking and time.monotonic() - self.asked > GONE:
                    return None

    def told(self) -> None:
        """Until the window shows the last thing said, but not for long."""
        with self.news:
            self.news.wait_for(lambda: self.seen == self.state["n"], 3)


class _Request(BaseHTTPRequestHandler):
    server: Window
    timeout = 20

    def log_message(self, *args) -> None:
        pass

    def version_string(self) -> str:
        return "mentat"

    def send_error(self, code, message=None, explain=None) -> None:
        self._answer(403)

    def _answer(self, status: int, body: bytes = b"", kind: str = "text/plain", rules: str = "default-src 'none'") -> None:
        self.send_response(status)
        for name, value in {"Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(body)), "Cache-Control": "no-store",
                            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin",
                            "Cross-Origin-Resource-Policy": "same-origin", "Content-Security-Policy": rules + "; frame-ancestors 'none'"}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _is(self, name: str, *right: str | None) -> bool:
        found = self.headers.get_all(name) or [None]
        return len(found) == 1 and found[0] in right

    def do_GET(self) -> None:
        if self.path != WHERE or not self._is("Host", self.server.home) or not self._is("Sec-Fetch-Site", None, "none", "same-origin"):
            return self._answer(403)
        nonce = secrets.token_urlsafe(18)
        self._answer(200, page(nonce).encode(), "text/html", f"default-src 'none'; connect-src 'self'; style-src 'nonce-{nonce}'; "
                     f"script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'")
        self.server.fetched.set()

    def do_POST(self) -> None:
        window, length = self.server, self.headers.get("Content-Length") or ""
        if not (self._is("Host", window.home) and self._is("Origin", f"http://127.0.0.1:{window.server_port}") and self._is("Content-Type", "application/json")
                and self._is("Sec-Fetch-Site", None, "same-origin") and re.fullmatch("[0-9]{1,3}", length)):
            return self._answer(403)
        if self.path != "/key" and not secrets.compare_digest((self.headers.get("X-Mentat-Key") or "").encode(), window.key.encode()):
            return self._answer(403)
        try:
            sent = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError):
            sent = None
        if not isinstance(sent, dict):
            return self._answer(403)
        if self.path == "/key" and (key := window.redeem(sent.get("code"))):
            return self._answer(200, json.dumps({"key": key}).encode(), "application/json")
        if self.path == "/press":
            window.press(sent.get("button"), sent.get("n"))
            return self._answer(204)
        if self.path != "/state":
            return self._answer(403)
        shown = 0
        try:
            state = window.next(sent.get("n"))
            self._answer(200, json.dumps(state).encode(), "application/json")
            shown = state["n"]
        finally:
            window.answered(shown)


# ---------- the browser ----------

def _open(window: Window) -> bool:
    """mentat's own window, or a tab where there is only another browser. True once a browser has fetched the page."""
    address = f"http://127.0.0.1:{window.server_port}{WHERE}#{window.code}"
    if window.wsl:
        shell = shutil.which("powershell.exe") or "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", " ".join(EDGE.split())], input=address + "\n", text=True, timeout=60,
                           cwd="/mnt/c" if os.path.isdir("/mnt/c") else "/", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return window.fetched.wait(PATIENCE)
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    app = next((b for b in BROWSERS if shutil.which(b)), "")
    folder = Path.home() / ("snap/chromium/common/mentat" if SNAP.exists() and app.startswith("chromium") else ".local/share/mentat/window")  # starter._windows
    own = [app, f"--ozone-platform={'wayland' if os.environ.get('WAYLAND_DISPLAY') else 'x11'}", f"--user-data-dir={folder}", *QUIET, f"--app={address}"]
    for cmd in (own if app else [], ["xdg-open", address]):
        if not cmd or not shutil.which(cmd[0]):
            continue
        proc = subprocess.Popen(cmd, cwd="/", start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + PATIENCE
        while time.monotonic() < end and not proc.poll():
            if window.fetched.wait(0.05):
                return True
    return False


# ---------- what it does ----------

def _reason(text: object) -> str:
    """A reason as one short sentence: its first line, or what it comes down to."""
    if re.search(r"could not reach .*urlopen error|dns error|error sending request|Failed to fetch", str(text), re.DOTALL):
        return "There is no internet connection."
    line = next((s.strip() for s in str(text).splitlines() if s.strip()), "It didn’t work")
    line = "".join(c for c in line[:1].upper() + line[1:] if c.isprintable()).rstrip(".")
    return line + "." if len(line) <= 90 else line[:89].rstrip() + "…"


def _start() -> tuple[subprocess.Popen, dict | None]:
    """mentat's icon once more. What it said: {} when its window is open, else why not. None when it said nothing."""
    cmd = [str(release.command())] if release.command() else [sys.executable, "-P", "-m", "mentat"]
    proc = subprocess.Popen([*cmd, "web", "--app"], env={**os.environ, TOLD: "1"}, cwd=Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, errors="replace")
    for line in proc.stdout or ():
        if line.startswith(TOLD + " "):
            with contextlib.suppress(ValueError):
                if isinstance(said := json.loads(line[len(TOLD):]), dict):
                    return proc, said
    return proc, None


def _stay(proc: subprocess.Popen) -> int:
    """In WSL the program behind the icon stays for as long as the page runs (starter.stay)."""
    for _ in proc.stdout or ():
        pass
    return proc.wait()


def _go_back(window: Window, found: tuple[str, str], half: bool) -> tuple[tuple[str, str], bool] | None:
    """None when it is done, else what a next try needs. `half`: it stopped after mentat was gone."""
    version, sha256 = found
    window.say(f"Going back to {version}", "Installing. This takes about a minute.", bar=True)
    try:
        sha256 = release.published(version, sha256)
        release.put(version, sha256, __version__)
    except (RuntimeError, OSError) as e:
        print(f"  [fail] {e}", flush=True)
        if half := half or isinstance(e, release.HalfWay):
            window.say(f"Couldn’t go back to {version}", "The installation stopped half way. Try again to finish it.", "again")
        else:
            window.say(f"Couldn’t go back to {version}", f"{_reason(e)} Nothing was changed.", "back", code="mentat update --back")
        return (version, sha256), half
    with contextlib.suppress(OSError):  # it is there already, and repairs the rest when it starts
        release.settle(__version__, asks=False)
    return None


def _failed(window: Window, why: str, other: bool, found: tuple[str, str] | None) -> None:
    if other or not found:
        window.say("mentat didn’t start" if other else f"mentat {__version__} didn’t start", f"{_reason(why)} You can try again.", "again")
    elif offline():
        window.say(f"mentat {__version__} didn’t start", f"The arrow takes you back to {found[0]} and goes online once for it,\nalthough offline mode is on.", "back", "again")
    else:
        window.say(f"mentat {__version__} didn’t start", f"The arrow takes you back to {found[0]}. Your chats stay as they are.", "back", "again")


def show(why: str, other: bool) -> int:
    """Until mentat runs or the window is closed. RuntimeError when no browser shows it. On the main thread, which holds
    signals off in release.put."""
    window = Window(detect_os() == "wsl")
    found = None if release.was_good(__version__) else release.before(__version__)
    half, back = False, ""
    _failed(window, why, other, found)
    try:
        if not _open(window):
            raise RuntimeError("no browser opened")
        window.asked = time.monotonic()
        while pressed := window.wait():
            if found and (half or pressed == "back"):
                version = found[0]
                if left := _go_back(window, found, half):
                    found, half = left
                    continue
                found, half, back = None, False, f"mentat {version} is back"
                window.say(back, "Its window is opening. You can close this one.")
            else:
                window.say("Starting mentat", "This takes a moment.", bar=True)
            proc, said = _start()
            if said == {} or (said is None and proc.wait() == 0):
                if not back:
                    window.say("mentat is open", "You can close this window.")
                window.told()
                return _stay(proc)
            said = said or {}
            if back:
                window.say(back, "But it didn’t open. You can try again.", "again")
                continue
            _failed(window, str(said.get("why") or "It stopped at once"), said.get("other") is True, found)
        return 1
    finally:
        window.shutdown()
        window.server_close()


# ---------- the page ----------

def _theme() -> str:
    """color-scheme for the theme in Settings, with nothing of settings.py."""
    chosen = "dark"
    with contextlib.suppress(OSError, ValueError, AttributeError):
        chosen = json.loads((Path.home() / ".config" / "mentat" / "settings.json").read_text(encoding="utf-8")).get("theme")
    return {"light": "light", "computer": "light dark"}.get(str(chosen), "dark")


def _logo() -> str:
    try:
        return (Path(__file__).parent / "page" / "icons" / "mentat.svg").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""


def page(nonce: str) -> str:
    return PAGE.replace("NONCE", nonce).replace("SCHEME", _theme()).replace("LOGO", _logo())


# Colours: palette.css and theme.css, copied since those may be what's broken. Icons: undo and again of ui/src.
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>mentat</title>
<style nonce="NONCE">
:root { color-scheme: SCHEME; --bg: light-dark(#ebe5da, #191a1b); --fg: light-dark(#262220, #bfbfbf); --soft: light-dark(#57514a, #8c8c8c);
  --line: light-dark(#d6cdbd, #2a2b2c); --spice: light-dark(#98450b, #e8913a); --ink: light-dark(color-mix(in srgb, #98450b 65%, #3d2810), #e8913a); }
body { margin: 0; height: 100vh; box-sizing: border-box; padding: 56px 24px 0 80px; background: var(--bg); color: var(--fg); font: 13px/1.5 system-ui, Ubuntu, sans-serif; }
body > svg { display: block; width: 40px; height: 40px; margin-bottom: 16px; }
h1 { font-size: 15px; line-height: 22px; font-weight: 600; margin: 0 0 8px; }
p { margin: 0; color: var(--soft); white-space: pre-line; overflow-wrap: anywhere; }
#do { position: relative; width: fit-content; display: flex; align-items: center; gap: 8px; margin-top: 18px; height: 28px; }
button { display: flex; align-items: center; justify-content: center; width: 28px; height: 28px; padding: 0; border: 1px solid var(--line); border-radius: 6px; background: none; color: var(--fg); cursor: pointer; }
button:first-child { border-color: color-mix(in srgb, var(--spice) 55%, transparent); background: color-mix(in srgb, var(--spice) 18%, transparent); color: var(--ink); }
button:hover { border-color: var(--soft); }
button:focus-visible { outline: 1px solid var(--soft); outline-offset: 2px; }
button svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.4; stroke-linecap: round; stroke-linejoin: round; }
button::after { content: attr(aria-label); position: absolute; top: 5px; left: 100%; margin-left: 10px; white-space: nowrap; font: 12px/1.5 system-ui, Ubuntu, sans-serif; color: var(--soft); opacity: 0; pointer-events: none; }
button:hover::after, button:focus-visible::after { opacity: 1; }
#alt { margin-top: 14px; } #alt[hidden] { display: none; }
code { font: 12.5px "Droid Sans Mono", monospace; color: var(--fg); }
.bar { width: 240px; height: 3px; border-radius: 2px; background: var(--line); overflow: hidden; }
.bar::before { content: ""; display: block; width: 28%; height: 100%; border-radius: 2px; background: var(--soft); animation: go 1.6s ease-in-out infinite alternate; }
@keyframes go { to { transform: translateX(257%); } }
@media (prefers-reduced-motion: reduce) { .bar::before { animation: none; margin-left: 34%; } }
</style></head><body>
LOGO
<main aria-live="polite"><h1 id="title"></h1><p id="text"></p></main><div id="do"></div><p id="alt" hidden>Or in a terminal: <code></code></p>
<script nonce="NONCE">
const by = (id) => document.getElementById(id), KEY = "mentat-lost", code = location.hash.slice(1);
const ICONS = { back: '<path d="M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3"/><path d="M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6"/>',
  again: '<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13.2 2.6c-.1 1.5-.6 2.4-1.7 2.9-.9-.7-1.8-.9-2.9-.8"/>' }, NAMES = { back: "Go back", again: "Try again" };
let key = sessionStorage.getItem(KEY) || "";
const ask = async (path, body) => {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Mentat-Key": key }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(String(r.status));
  return r;
};
const show = (s) => {
  by("title").textContent = s.title; by("text").textContent = s.text;
  by("alt").hidden = !s.code; by("alt").lastElementChild.textContent = s.code;
  by("do").replaceChildren(...s.buttons.map((name) => {
    const b = document.createElement("button");
    b.type = "button"; b.ariaLabel = NAMES[name]; b.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICONS[name]}</svg>`;
    b.onclick = () => { for (const x of by("do").children) x.disabled = true; ask("/press", { button: name, n: s.n }).catch(() => {}); };
    return b;
  }));
  if (s.bar) by("do").append(Object.assign(document.createElement("div"), { className: "bar" }));
};
(async () => {
  let s = { n: 0 };
  for (let failed = 0; failed < 5;) {
    try {
      if (code && location.hash) {
        key = (await (await ask("/key", { code })).json()).key;
        sessionStorage.setItem(KEY, key);
        history.replaceState(null, "", location.pathname);
      }
      const next = await (await ask("/state", { n: s.n })).json();
      if (next.n !== s.n) show(next);
      s = next; failed = 0;
    } catch { failed++; await new Promise((r) => setTimeout(r, 300)); }
  }
  if (!s.n || s.buttons.length || s.bar) show({ title: "This window has ended", text: "Open mentat again from your apps.", buttons: [], code: "" });
})();
</script></body></html>
"""
