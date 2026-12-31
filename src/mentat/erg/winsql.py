"""Rows from a SQL Server into a file, read as the Windows user who is signed in, for a mentat that runs in WSL.

Linux doesn't have that person's Windows sign-in, so Windows' own PowerShell asks the server (winsql.ps1). mentat never sees or keeps a password.
The rules are those of sqlserver.py: one SELECT, rolled back, always encrypted, and the server has to prove its name. For that Windows' own list
of certificates counts, which on a company's computer holds the company's too. `unproven` is only for a server that the person accepted.

Whoever calls `read` asks the person before the first use of any server, also of one that proves its name: Windows signs in to whatever address
it is given, and a stranger's server could use that. Neither the model nor a project's file may give that yes, or set `unproven`."""
from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path

from .address import SQLSERVER, Address
from .inputs import bind
from .readonly import ReadError
from .sqlserver import DESCRIBE, TIMEOUT, WHO, Said, Table, beside, cell, checked, plain, too_long

_HELPER = Path(__file__).with_name("winsql.ps1")
_WINDOWS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
ANSWER = 60  # seconds for a short question. A cold Windows needs a few
_NONE = "\uffff".encode()  # what the helper writes for a missing value
_CERTIFICATE = {-2146893019: "Windows doesn't know who made its certificate", -2146893022: "its certificate was made for another name", -2146893016: "its certificate has expired",
                -2146762487: "Windows doesn't know who made its certificate"}


class NoSignIn(ReadError):
    """The Windows sign-in can't be used on this computer, whatever the server. A SQL Server user name still can."""


class Restricted(NoSignIn):
    """PowerShell starts, but the computer's rules keep it from doing this."""

    def __init__(self) -> None:
        super().__init__("PowerShell is restricted on this computer, most likely by your company, and your Windows sign-in needs it. Use a SQL Server user name.")


class Unproven(ReadError):
    """The server can't prove its name. The person can accept that for this server."""


def clean(text: str) -> str:
    """One line without signs that a terminal would obey."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def start(script: str) -> subprocess.Popen:
    """Windows' PowerShell with that script. It is an argument, which others on the computer can see, so nothing secret in there."""
    try:
        return subprocess.Popen([_powershell(), "-NoProfile", "-NonInteractive", "-OutputFormat", "Text", "-Command", script],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd="/mnt/c" if os.path.isdir("/mnt/c") else "/")
    except OSError as e:
        raise NoSignIn(f"Windows doesn't let mentat start PowerShell ({e.strerror}), which your Windows sign-in needs. Use a SQL Server user name.") from None


def ask(script: str) -> str:
    """What a short script says about this Windows. It ends with 2 and a reason if it can't."""
    p = start("if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') { 'LIMITED'; exit 3 }\n" + script)
    try:
        out, err = p.communicate(timeout=ANSWER)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise NoSignIn(f"Windows' PowerShell gave no answer in {ANSWER} seconds.") from None
    if out.startswith(b"LIMITED"):
        raise Restricted
    if p.returncode or not out:
        why = clean(err.decode("utf-8", "replace"))[:300] or "it said nothing"
        raise ReadError(f"Windows says: {why}") if p.returncode == 2 else NoSignIn(f"Windows' PowerShell didn't start, which your Windows sign-in needs: {why}")
    return out.decode("utf-8", "replace")


def account() -> str:
    """The Windows user who is signed in. No server is asked."""
    name = ask("$out = (New-Object Text.UTF8Encoding $false).GetBytes([Security.Principal.WindowsIdentity]::GetCurrent().Name)\n"
               "[Console]::OpenStandardOutput().Write($out, 0, $out.Length)")
    if not re.fullmatch(r"[^\\\x00-\x1f]+\\[^\\\x00-\x1f]+", name):
        raise NoSignIn(f"Windows' PowerShell didn't start, which your Windows sign-in needs: {name[:300]!r}")
    return name


def _powershell() -> str:
    exe = _WINDOWS if os.path.exists(_WINDOWS) else shutil.which("powershell.exe")
    if not exe:
        raise NoSignIn("Only a mentat in WSL on Windows can sign in with your Windows account. Use a SQL Server user name.")
    return exe


def read(address: Address, sql: str, to: Path, *, inputs: Mapping | None = None, unproven: bool = False, timeout: float = TIMEOUT,
         stopped: Callable[[], bool] = lambda: False, say: Callable[[int], None] = lambda rows: None) -> Table:
    """Writes the rows to `to` as CSV and says what they are and who read them. `to` is there only if all of them came. `inputs`: inputs.py."""
    query = bind(sql, inputs)
    if address.kind != SQLSERVER:
        raise ReadError(f"{address.name} is no SQL Server.")
    ask = " ".join(base64.b64encode(s.encode()).decode() for s in (
        address.server, address.database, WHO + ", ORIGINAL_LOGIN()", DESCRIBE.format("@p0", "@p1"), "yes" if unproven else "no", query.call("@p{}"), query.sql, query.types, *query.values.values()))
    part, handle = beside(to)
    done, why, told = threading.Event(), [], []
    try:
        with open(handle, "wb") as f:
            p = start(_HELPER.read_text(encoding="ascii"))

            def end() -> None:  # the helper ends itself when its stdin does. Killing only cuts the Linux side of it
                with contextlib.suppress(OSError):
                    p.stdin.close()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()

            def watch() -> None:
                ends = time.monotonic() + timeout
                while not done.wait(0.2):
                    if (now := stopped()) or time.monotonic() > ends:
                        why.append("stopped" if now else too_long(timeout))
                        end()
                        return

            def listen() -> None:
                for line in p.stderr:
                    word, _, rest = line.decode("utf-8", "replace").strip().partition(" ")
                    if word == "ROWS":
                        say(int(rest))
                    told.append((word, rest))
            head, whole = b"", False
            ear = threading.Thread(target=listen, daemon=True)
            ear.start()
            threading.Thread(target=watch, daemon=True).start()
            about = {}
            try:
                _tell(p, ask)
                head = p.stdout.readline()
                if head.startswith(b"{"):
                    about = json.loads(head)
                    columns = checked([(c["name"], c["kind"] or None, int(c["error"] or 0), c["said"]) for c in about["columns"]])
                    f.write((",".join(map(cell, columns)) + "\n").encode())
                    _tell(p, "go")
                    whole = _rows(p.stdout, f, b'""' if len(columns) == 1 else b"")  # an empty line would be no row
                p.wait()
                ear.join()
            finally:
                done.set()
                end()
        if why:
            raise ReadError(why[0])
        said = dict(told)
        if head.startswith(b"LIMITED"):
            raise Restricted
        if not about or p.returncode or "DONE" not in said or not whole:
            raise _error(said, told, address, about.get("account", ""))
        os.replace(part, to)
        return Table(to, columns, int(said["ROWS"]), about["database"], about["writes"], about["account"])
    except (Said, OSError) as e:
        failed = why[0] if why else _words(e, address)
    finally:
        part.unlink(missing_ok=True)
    raise ReadError(failed)


def _tell(p: subprocess.Popen, line: str) -> None:
    with contextlib.suppress(BrokenPipeError, ValueError):  # it has ended, or was stopped: what it said is why
        rest = line.encode("ascii") + b"\n"
        while rest:  # past Python's own buffer, whose lock would keep `end` from closing it
            rest = rest[p.stdin.raw.write(rest):]


def _words(e: Exception, address: Address, account: str = "", connected: bool = True) -> str:
    said = plain(e, address, account or "your Windows account", connected)
    return "Y" + said[1:] if said.startswith("your ") else said


def _error(said: dict[str, str], told: list, address: Address, account: str) -> Exception:
    """Why the helper gave up, in words for the person."""
    if "MANY" in said:
        return ReadError("That is more than one query. Take one at a time.")
    if "ODD" in said:
        return ReadError(f"{said['ODD']} holds a character that can't be written into a file. Leave the column out.")
    if "ERROR" not in said:  # not the helper's words: PowerShell's own, or those of what kept it from starting
        words = " ".join(" ".join(line).strip() for line in told if line[0] not in ("ROWS", "")) or "it said nothing"
        return ReadError(f"PowerShell broke off before all rows came: {words[:300]}") if account else NoSignIn(
            f"Windows' PowerShell didn't start, which your Windows sign-in needs: {words[:300]}")
    e = json.loads(said["ERROR"])
    number, server, words = e["number"], address.server, " ".join(e["said"].split())[:300]
    if number in _CERTIFICATE and e["step"] == "open":
        return Unproven(f"{server} can't prove that it is {server}: {_CERTIFICATE[number]}. Accept it only on your company's network.")
    if number in (18456, 18452):
        return ReadError(f"{server} doesn't let your Windows account in. Ask its owner, or use a SQL Server user name.")
    if e["class"] >= 20 and (e["step"] == "read" or number > 0 or number in (-1, -2)):  # the network's own numbers, not the server's
        return ReadError(_words(OSError(), address, account, e["step"] == "read"))
    return ReadError(_words(Said(words, number), address, account))


def _rows(out, f, none: bytes) -> bool:
    """The helper's rows into the file. They are CSV but for the mark of a missing value, which is a whole cell, so no line's end cuts it.
    Whether all came: the last line is two marks."""
    rest = b""
    while some := out.read1(1 << 20):
        some, line, rest = (rest + some).rpartition(b"\n")
        f.write((some + line).replace(b'"' + _NONE + b'"', none).replace(_NONE, none))
    return rest == _NONE * 2
