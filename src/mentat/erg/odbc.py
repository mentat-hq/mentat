"""Windows' ODBC sources, for a mentat that runs in WSL: which SQL Server and database is behind a name such as the one in a JMP script.

Only the address comes from a source. The rows are read by winsql.py, because .NET's own ODBC reader doesn't know every type of SQL Server.
`check` is what a person runs on their own computer (`mentat doctor --database`) to see whether its company lets all of this work."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from . import winsql
from .address import Address, AddressError
from .address import read as read_address
from .readonly import ReadError

_HELPER = Path(__file__).with_name("odbc.ps1")
_ANSWERS = 60  # seconds. A cold Windows needs a few
_SQLSERVER = re.compile(r"(?i)SQL Server|SQL (?:Server )?Native Client(?: [\d.]+)?|ODBC Driver \d+ for SQL Server")  # Microsoft's own drivers
_ROW = "SELECT CAST('2026-02-28' AS date) AS made, CAST(NULL AS int) AS missing, N'' AS nothing, N'Prüfgerät 晶圆' AS note"
_CAME = '"made","missing","nothing","note"\n2026-02-28,,"","Prüfgerät 晶圆"\n'
_STEPS = ("Windows' PowerShell starts from WSL", "PowerShell isn't restricted", "The ODBC source is there", "The database knows your Windows account", "A row arrives as it was sent")


@dataclass(frozen=True)
class Source:
    name: str
    driver: str
    server: str = ""
    database: str = ""
    windows: bool = False  # it signs in with the Windows account

    def address(self, database: str = "") -> Address:
        """Where it leads. `database` is the one that a script names beside the source, which counts more."""
        if not _SQLSERVER.fullmatch(self.driver):
            raise ReadError(f'"{self.name}" uses {self.driver or "no driver"}, which isn\'t Microsoft\'s driver for SQL Server.')
        if not self.windows:
            raise ReadError(f'"{self.name}" doesn\'t sign in with your Windows account but another way, such as a SQL Server user name.')
        if not self.server:
            raise ReadError(f'"{self.name}" names no server.')
        if not (database := database or self.database):
            raise ReadError(f'"{self.name}" names no database. Say which one.')
        server, database = (text.replace("}", "}}") for text in (self.server, database))
        try:
            return read_address(f"Server={{{server}}};Database={{{database}}}").address
        except AddressError as e:
            raise ReadError(f'"{self.name}" can\'t be used: {e}') from None


def sources() -> tuple[str, list[Source]]:
    """The Windows account, and its ODBC sources by name."""
    p = winsql.start(_HELPER)
    try:
        out, err = p.communicate(timeout=_ANSWERS)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise winsql.NoSignIn(f"Windows' PowerShell gave no answer in {_ANSWERS} seconds.") from None
    if out.startswith(b"LIMITED"):
        raise winsql.Restricted
    if p.returncode or not out.startswith(b"{"):
        why = _clean((err or out).decode("utf-8", "replace"))[:300] or "it said nothing"
        if p.returncode == 2:  # the helper's own no
            raise ReadError(f"Windows didn't list its ODBC sources: {why}")
        raise winsql.NoSignIn(f"Windows' PowerShell didn't start, which your Windows sign-in needs: {why}")
    found: dict[str, Source] = {}
    try:
        said = json.loads(out)
        # As a 64-bit program finds them: the person's own before the computer's
        for s in sorted(said["sources"], key=lambda s: (s["type"] != "User", s["platform"] == "32-bit")):
            windows = s.get("trusted_connection", "").lower() == "yes" and not s.get("authentication")
            found.setdefault(s["name"].lower(), Source(*(_clean(s.get(k, "")) for k in ("name", "driver", "server", "database")), windows))
        return said["account"], sorted(found.values(), key=lambda s: s.name.lower())
    except (ValueError, KeyError):
        raise ReadError("Windows listed its ODBC sources in a way that mentat can't read.") from None


def find(name: str, known: list[Source]) -> Source:
    for s in known:
        if s.name.lower() == name.strip().lower():
            return s
    raise ReadError(f'Windows has no ODBC source called "{name}". ' + (f"It has {', '.join(s.name for s in known[:20])}." if known else "It has none."))


def _clean(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def check(name: str, may: Callable[[str], bool]) -> Iterator[tuple[bool | None, str]]:
    """Five yes or no answers about this computer, up to the first no, and None for each after it. `may` asks the person before Windows signs in.
    Without a name only the first three, and the third lists the sources."""
    done = 0
    try:
        for done, text in enumerate(_steps(name, may), 1):
            yield True, text
    except ReadError as e:
        yield False, str(e)
        yield from ((None, text) for text in _STEPS[done + 1:len(_STEPS) if name else 3])


def _steps(name: str, may: Callable[[str], bool]) -> Iterator[str]:
    try:
        account, known = sources()
    except ReadError as e:  # how far it came
        if not isinstance(e, winsql.NoSignIn) or isinstance(e, winsql.Restricted):
            yield _STEPS[0]
        if not isinstance(e, winsql.NoSignIn):
            yield _STEPS[1]
        raise
    yield from _STEPS[:2]
    if not name:
        if not known:
            raise ReadError("Windows has no ODBC source.")
        yield "ODBC sources in Windows:" + "".join(f"\n    {s.name}: {s.driver}" for s in known)
        return
    source = find(name, known)
    where = source.address(source.database or "master")  # every sign-in may open that one, and the row comes from no table
    yield f'"{source.name}" leads to {where.server}, database {source.database or "not named"}'
    if not may(f"Windows will sign in to {where.server} as {account}. Is that a server you know?"):
        raise ReadError("Windows didn't sign in, because you didn't say yes.")
    with tempfile.TemporaryDirectory() as folder:
        to = Path(folder) / "row.csv"
        try:
            table = winsql.read(where, _ROW, to)
        except winsql.Unproven as e:
            if not may(f"{e}\nIf the certificate has another name, the server's full name in the ODBC source can help. Whoever answers in its place could act as you on other company computers. Go on this once?"):
                raise
            table = winsql.read(where, _ROW, to, unproven=True)
        came = to.read_text(encoding="utf-8")
    if table.account.lower() != account.lower():
        raise ReadError(f"The database knows you as {table.account}, but Windows as {account}.")
    yield f"The database knows you as {table.account}"
    if came != _CAME:
        raise ReadError(f"A row arrived changed: {came!r}")
    yield "A row with a date, a missing value and an empty text arrived as it was sent"
