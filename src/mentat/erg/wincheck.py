"""Can mentat read this SQL Server with the person's Windows sign-in? They run it on their own computer (`mentat doctor --database`), because
only there it shows what the company's rules allow. Yes or no, line by line, and no table is read."""
from __future__ import annotations

import re
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

from . import winsql
from .address import SQLSERVER, Address, AddressError, read
from .readonly import ReadError

_ROW = "SELECT CAST('2026-02-28' AS date) AS made, CAST(NULL AS int) AS missing, N'' AS nothing, N'Prüfgerät 晶圆' AS note"
_CAME = '"made","missing","nothing","note"\n2026-02-28,,"","Prüfgerät 晶圆"\n'
STARTS, FREE, KNOWN, ROW = "Windows' PowerShell starts from WSL", "PowerShell isn't restricted", "The database knows your Windows account", "A row arrives as it was sent"


def check(where: str, may: Callable[[str], bool]) -> Iterator[tuple[bool | None, str]]:
    """The answers up to the first no, then None for each that wasn't tried. `where` is SERVER/DATABASE or any other address of one, or the name
    of an ODBC source, which is looked up. Without it only what Windows allows. `may` asks the person before Windows signs in."""
    done, steps = 0, [STARTS, FREE, *([KNOWN, ROW] if where else [])]
    try:
        for done, text in enumerate(_steps(where, may), 1):
            yield True, winsql.clean(text)
    except ReadError as e:
        yield False, winsql.clean(str(e))
        yield from ((None, text) for text in steps[done + 1:])


def _steps(where: str, may: Callable[[str], bool]) -> Iterator[str]:
    try:
        me = winsql.account()
    except winsql.Restricted:
        yield STARTS
        raise
    yield STARTS
    yield FREE
    if not where:
        return
    address, source = _address(where), ""
    if not address:
        from . import odbc
        found = odbc.look_up(where)
        address, source = found.address(), f' (from the ODBC source "{winsql.clean(found.name)}")'
    in_database = f", database {address.database}" if address.database else ""
    if not may(f"Windows will sign in to {address.server}{in_database}{source}, as {me}. Is that a server you know?"):
        raise ReadError("Windows didn't sign in, because you didn't say yes.")
    with tempfile.TemporaryDirectory() as folder:
        to = Path(folder) / "row.csv"
        try:
            table = winsql.read(address, _ROW, to)
        except winsql.Unproven as e:
            if not may(f"{winsql.clean(str(e))}\nWith the server's full name, such as sql01.corp.example, it may work without this question.\n"
                       "Whoever answers in its place could act as you on other company computers. Go on this once?"):
                raise
            table = winsql.read(address, _ROW, to, unproven=True)
        came = to.read_text(encoding="utf-8")
    if not _same(me, table.account):
        raise ReadError(f"The database knows you as {table.account}, but Windows as {me}.")
    if address.database and table.database.lower() != address.database.lower():
        raise ReadError(f"The database that answered is {table.database or 'none'}, not {address.database}.")
    yield f"{address.server}, database {table.database}, knows you as {table.account}" + (f", and Windows as {me}" if table.account.lower() != me.lower() else "")
    if came != _CAME:
        raise ReadError(f"A row arrived changed: {came!r}")
    yield "A row with a date, a missing value and an empty text arrived as it was sent"


def _same(windows: str, database: str) -> bool:
    """Whether both can be one person. A computer that is signed in to the company's cloud account says AzureAD\\AnaSilva where the company's servers say
    CORP\\ana, and a server without a domain has an ana of its own: SQL01\\ana."""
    (place, me), (_, you) = (name.lower().rpartition("\\")[::2] for name in (windows, database))
    you = you.partition("@")[0]  # a server in the cloud may say ana@corp.example
    return me == you or place == "azuread" and you not in ("", "guest", "anonymous logon")


def _address(text: str) -> Address | None:
    """None: it can only be a name."""
    short = re.fullmatch(r"[^/=]+/[^/=]+", text.strip())
    if not short and "://" not in text and "=" not in text:
        return None
    try:
        address = read(f"sqlserver://{text.strip()}" if short else text).address
    except AddressError as e:
        raise ReadError(str(e)) from None
    if address.kind != SQLSERVER:
        raise ReadError(f"{address.name} is no SQL Server.")
    return address
