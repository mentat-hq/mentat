"""Secrets of a database sign-in on this computer, each under a name: in the desktop's password store, never as they are in a file of mentat's own.

The store, such as GNOME Keyring or KWallet, is asked over D-Bus, as the Secret Service API says, so nothing else has to be installed. WSL has none, so there
Windows encrypts for its signed-in user and mentat keeps what comes of it. Without either, as on most servers, a secret is known until mentat ends.
A store that commands in the sandbox (sietch.py) could reach counts as none. It can wait for the person to unlock it."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from ..system import detect_os

PHRASES = ("PRIVATE_KEY_PASSPHRASE", "SNOWSQL_PRIVATE_KEY_PASSPHRASE")  # where a job without a terminal can have the password of a Snowflake key file. The names of Snowflake's own `snow` and SnowSQL, so that one setup serves both
_NAME, _ROOT = "org.freedesktop.secrets", "/org/freedesktop/secrets"
_WAIT = 25  # seconds for the store, and for Windows. Snowflake's driver gives up after 30
PAUSE = 600  # seconds after a store that didn't answer or that the person didn't unlock, so that nobody waits for it again and again
# The secret comes and goes through stdin and stdout. Only commands that PowerShell also allows where a company restricts its language. Every program of this Windows user can undo it, as with
# the store of a desktop, and a company's domain controllers hold a spare key. Where a company has PowerShell write down what its commands get or say, the secret would be in there, so then it is not asked.
_UNLOGGED = """foreach ($r in 'HKLM:', 'HKCU:') { foreach ($k in 'ModuleLogging', 'Transcription') {
  $p = Get-ItemProperty -LiteralPath ($r + '\\Software\\Policies\\Microsoft\\Windows\\PowerShell\\' + $k) -ErrorAction SilentlyContinue; if ($p.EnableModuleLogging -eq 1 -or $p.EnableTranscripting -eq 1) { exit 3 } } }; """
_SEAL = "$input | ConvertTo-SecureString -AsPlainText -Force | ConvertFrom-SecureString"
_OPEN = "$s = $input | ConvertTo-SecureString; (New-Object System.Management.Automation.PSCredential 'x', $s).GetNetworkCredential().Password"
_known: dict[str, str] = {}
_again = _later = 0.0


def _bus() -> str:
    """The way to the store, or "" unless it is a file in /run, which the sandbox hides. It doesn't hide an abstract socket, as some remote desktops have."""
    bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path={os.environ.get('XDG_RUNTIME_DIR', '')}/bus"
    at = re.fullmatch(r"(unix:path=/run/[^,;%]+)(,guid=\w+)?", bus)
    return at[1] if at and ".." not in bus else ""


class _Store:
    """The open store. Everything with it ends at one time, with a TimeoutError."""

    def __init__(self, conn, end: float):
        self.conn, self.end = conn, end
        self.session = self.ask(_ROOT, "Service", "OpenSession", "sv", "plain", ("s", ""))[1]  # plain: the bus is a socket of this user alone

    def left(self) -> float:
        return max(0.0, self.end - time.monotonic())

    def ask(self, path: str, kind: str, method: str, signature: str | None = None, *body):
        from jeepney import DBusAddress, new_method_call
        from jeepney.wrappers import unwrap_msg
        to = DBusAddress(path, _NAME, f"org.freedesktop.Secret.{kind}")
        return unwrap_msg(self.conn.send_and_get_reply(new_method_call(to, method, signature, body), timeout=self.left()))

    def prompt(self, path: str) -> None:
        """Lets the store ask the person, where it has to. "/" is no question."""
        from jeepney import MatchRule, message_bus
        from jeepney.wrappers import unwrap_msg
        if path == "/":
            return
        rule = MatchRule(type="signal", interface="org.freedesktop.Secret.Prompt", member="Completed", path=path)
        with self.conn.filter(rule) as answers:
            unwrap_msg(self.conn.send_and_get_reply(message_bus.AddMatch(rule), timeout=self.left()))
            self.ask(path, "Prompt", "Prompt", "s", "")
            if self.conn.recv_until_filtered(answers, timeout=self.left()).body[0]:
                raise TimeoutError("not unlocked")

    def items(self, name: str) -> list[str]:
        """What is kept under this name, unlocked."""
        found, locked = self.ask(_ROOT, "Service", "SearchItems", "a{ss}", _about(name))
        if locked:
            self.prompt(self.ask(_ROOT, "Service", "Unlock", "ao", locked)[1])
        return found + locked

    def lookup(self, name: str) -> str | None:
        for item in self.items(name):
            return bytes(self.ask(item, "Item", "GetSecret", "o", self.session)[0][2]).decode(errors="replace")
        return None

    def store(self, name: str, secret: str) -> str | None:
        home = self.ask(_ROOT, "Service", "ReadAlias", "s", "default")[0]
        if home == "/":  # nobody has made a store here yet, and mentat is not the one to ask for its password
            return None
        self.prompt(self.ask(_ROOT, "Service", "Unlock", "ao", [home])[1])
        about = {"org.freedesktop.Secret.Item.Label": ("s", "mentat: database sign-in"),
                 "org.freedesktop.Secret.Item.Attributes": ("a{ss}", _about(name) | {"xdg:schema": "org.freedesktop.Secret.Generic"})}  # as secret-tool, which older ones of mentat used
        self.prompt(self.ask(home, "Collection", "CreateItem", "a{sv}(oayays)b", about, (self.session, b"", secret.encode(), "text/plain"), True)[1])
        return secret

    def clear(self, name: str) -> None:
        for item in self.items(name):
            self.prompt(self.ask(item, "Item", "Delete")[0])


def _about(name: str) -> dict[str, str]:
    """What an item is found by. Any program of this user can list it, also while the store is locked, so the name is a hash."""
    return {"application": "mentat", "secret": hashlib.sha256(name.encode()).hexdigest()}


def _with(do: Callable[[_Store], str | None]) -> str | None:
    """What `do` gets from the store, or None."""
    global _again
    bus, start = _bus(), time.monotonic()
    if not bus or start < _again:
        return None
    try:
        from jeepney.io import blocking
        with blocking.open_dbus_connection(bus, auth_timeout=5) as conn:  # the bus itself then greets, without a limit
            return do(_Store(conn, start + _WAIT))
    except TimeoutError:
        _again = time.monotonic() + PAUSE
    except Exception:  # no bus, no store on it, one that says no, or an answer that jeepney can't read: a query goes on without it
        pass
    return None


def _sealed(name: str) -> Path:
    """What Windows encrypted, in a folder that the sandbox hides."""
    return Path.home() / ".local/share/mentat/kept" / _about(name)["secret"]


def _windows(script: str, text: str) -> str:
    """What PowerShell makes of the text, or "". It takes 2 to 3 seconds."""
    global _later
    from .winsql import NoSignIn, _powershell
    if detect_os() != "wsl" or time.monotonic() < _later:
        return ""
    try:
        done = subprocess.run([_powershell(), "-NoProfile", "-NonInteractive", "-Command", _UNLOGGED + script], input=text.encode() + b"\n", capture_output=True, check=False, cwd="/mnt/c" if os.path.isdir("/mnt/c") else "/", timeout=_WAIT)
    except subprocess.TimeoutExpired:
        _later = time.monotonic() + PAUSE
        return ""
    except (OSError, NoSignIn):
        return ""
    return "" if done.returncode else done.stdout.decode(errors="replace").strip()


def _seal(name: str, secret: str) -> bool:
    at = _sealed(name)
    if not re.fullmatch(r"[0-9a-f]{64,}", sealed := _windows(_SEAL, json.dumps([name, secret]))):  # the name too, so that one file can't take the place of another
        return False
    new = at.with_name(f"{at.name}.{os.getpid()}.{time.monotonic_ns()}")
    try:
        at.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(sealed)
            f.flush()
            os.fsync(f.fileno())  # Windows ends WSL without waiting for its disk, and the file was empty after that
        os.replace(new, at)
    except OSError:
        new.unlink(missing_ok=True)
        return False
    return True


def _unseal(name: str, sealed: str = "") -> str | None:
    try:
        whose, secret = json.loads(_windows(_OPEN, sealed or _sealed(name).read_text()))
    except (OSError, ValueError, TypeError):
        return None
    return secret if whose == name else None


def find(name: str) -> str | None:
    if name not in _known and (kept := _with(lambda s: s.lookup(name)) or _unseal(name)):
        _known.setdefault(name, kept)  # one that came in meanwhile is newer
    return _known.get(name)


def put(name: str, secret: str, brief: bool = False) -> bool:
    """Whether it stays here after mentat ends. `brief`: it is over in minutes, so Windows isn't asked for it."""
    _known[name] = secret
    if _with(lambda s: s.store(name, secret)) is not None:
        _sealed(name).unlink(missing_ok=True)  # an old one from before there was a store
        return True
    return not brief and _seal(name, secret)


def drop(name: str, refused: str) -> None:
    """This secret was refused. One that another chat or window has kept since then stays, so ask `find` again before the person has to sign in.
    A store that doesn't answer keeps the refused one, until it is refused again."""
    if _known.get(name) == refused:
        _known.pop(name, None)
    _with(lambda s: s.clear(name) if s.lookup(name) == refused else None)
    with contextlib.suppress(OSError):
        if _unseal(name, sealed := (at := _sealed(name)).read_text()) == refused and at.read_text() == sealed:
            at.unlink()
