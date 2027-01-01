"""A look into Windows' ODBC sources, once, for a script that names only a source: which SQL Server and database is behind it.

Those two are what mentat keeps. It never connects through ODBC, and a source that changes or goes away later changes nothing here."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import address, winsql
from .address import Address, AddressError
from .address import read as read_address
from .readonly import ReadError

_HELPER = Path(__file__).with_name("odbc.ps1")
_SQLSERVER = re.compile(r"(?i)SQL Server|SQL (?:Server )?Native Client(?: [\d.]+)?|ODBC Driver \d+ for SQL Server")  # Microsoft's own drivers


@dataclass(frozen=True)
class Source:
    name: str
    driver: str
    server: str = ""
    database: str = ""
    windows: bool = False  # it signs in with the Windows account

    def place(self, database: str = "") -> str:
        """Where it leads, as a mentat file names it, or "". Who signs in doesn't matter here."""
        kind = address.SQLSERVER if _SQLSERVER.fullmatch(self.driver.strip()) else address.SNOWFLAKE if "snowflake" in self.driver.lower() else ""
        server, database = self.server.strip(), (database or self.database).strip()
        try:
            if kind == address.SQLSERVER:
                return address._sqlserver(server, database).name if server and database else ""
            return read_address(f"snowflake://{server}/{database}").address.name if kind and server and database else ""
        except AddressError:
            return ""

    def address(self, database: str = "") -> Address:
        """Where it leads. `database` is the one that a script names beside the source, which counts more."""
        shown = winsql.clean(self.name)
        if not _SQLSERVER.fullmatch(self.driver.strip()):
            raise ReadError(f'"{shown}" uses {winsql.clean(self.driver) or "no driver"}, which isn\'t Microsoft\'s driver for SQL Server.')
        if not self.windows:
            raise ReadError(f'"{shown}" doesn\'t sign in with your Windows account but another way, such as a SQL Server user name.')
        if not (server := self.server.strip()):
            raise ReadError(f'"{shown}" names no server.')
        if not (database := (database or self.database).strip()):
            raise ReadError(f'"{shown}" leads to {winsql.clean(self.server)} but names no database. Say which one: SERVER/DATABASE.')
        if any(not c.isprintable() for c in server + database):
            raise ReadError(f'"{shown}" can\'t be used: its server or database holds a character that no name can hold.')
        server, database = (text.replace("}", "}}") for text in (server, database))
        try:
            return read_address(f"Server={{{server}}};Database={{{database}}}").address
        except AddressError as e:
            raise ReadError(f'"{shown}" can\'t be used: {e}') from None


def look_up(name: str) -> Source:
    known = _sources()
    by_name = {s.name.lower(): s for s in known}  # as Windows spells them, falling back to stripped input only when no name has those spaces
    if found := by_name.get(name.lower()) or by_name.get(name.strip().lower()):
        return found
    raise ReadError(f'Windows has no ODBC source called "{winsql.clean(name)}". For a server, write SERVER/DATABASE. '
                    + (f"It has {', '.join(winsql.clean(s.name) for s in known[:20])}." if known else "It has none."))


def _sources() -> list[Source]:
    found: dict[str, Source] = {}
    said = winsql.ask(_HELPER.read_text(encoding="ascii"))
    try:
        # As a 64-bit program finds them: the person's own before the computer's
        for s in sorted(json.loads(said)["sources"], key=lambda s: (s["type"] != "User", s["platform"] == "32-bit")):
            values = [s["name"], *(s.get(k, "") for k in ("driver", "server", "database"))]
            if not all(isinstance(v, str) for v in (*values, s.get("trusted_connection", ""))):
                raise TypeError
            windows = s.get("trusted_connection", "").lower() == "yes" and not s.get("authentication")
            found.setdefault(s["name"].lower(), Source(*values, windows))
    except (ValueError, KeyError, TypeError):
        raise ReadError("Windows listed its ODBC sources in a way that mentat can't read.") from None
    return sorted(found.values(), key=lambda s: s.name.lower())
