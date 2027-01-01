"""Rows from a SQL Server into a file, by one SELECT. mentat asks itself, beside the sandbox (sietch.py): no script sees the sign-in, and the
password is never in a command, a variable or an error.

Three things keep it to reading: the query has to be one SELECT, everything is rolled back, and `Table.writes` says when the sign-in itself could
change a table, so that the person can use one that can't. The connection is always encrypted, and the certificate has to be one that this computer
trusts or that the person accepted for this server by its fingerprint."""
from __future__ import annotations

import contextlib
import datetime
import errno
import logging
import os
import re
import ssl
import struct
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .address import SQLSERVER, Address
from .inputs import Bound, bind
from .readonly import ReadError
from .sqltls import EXPIRED, OTHER_NAME, Trust, Unknown, encrypt

TIMEOUT, ANSWERS = 600, 15  # seconds for all the rows, and for the sign-in
DESCRIBE = "SELECT name, system_type_name, error_number, error_message FROM sys.dm_exec_describe_first_result_set({}, {}, 0) ORDER BY column_ordinal"
_REFUSED = "{} refuses this user name or password."
_CUT = {"image", "geometry", "geography", "hierarchyid", "sql_variant", "xml"}
# A right by a role on the whole database, on a table, view or synonym, or to run a procedure, which can do anything its owner can. Then any
# other right given to this sign-in that isn't one to read: on one column, to act as someone else, to create
WHO = "SELECT DB_NAME(), CASE WHEN " + " OR ".join(
    [f"HAS_PERMS_BY_NAME(QUOTENAME(DB_NAME()), 'DATABASE', '{p}') = 1" for p in ("CONTROL", "INSERT", "UPDATE", "DELETE", "ALTER", "EXECUTE", "CREATE TABLE", "ALTER ANY SCHEMA", "ALTER ANY ROLE", "ALTER ANY USER")]
    + [f"EXISTS (SELECT 1 FROM sys.objects WHERE type IN ({kinds}) AND is_ms_shipped = 0 AND HAS_PERMS_BY_NAME(QUOTENAME(SCHEMA_NAME(schema_id)) + '.' + QUOTENAME(name), 'OBJECT', '{p}') = 1)"
       for kinds, some in (("'U', 'V', 'SN'", ("INSERT", "UPDATE", "DELETE", "ALTER")), ("'P', 'PC'", ("EXECUTE", "ALTER"))) for p in some]
    + ["EXISTS (SELECT 1 FROM sys.database_permissions WHERE major_id >= 0 AND state IN ('G', 'W') AND permission_name NOT IN ('CONNECT', 'SELECT', 'REFERENCES', 'SHOWPLAN')"
       " AND permission_name NOT LIKE 'VIEW %' AND (grantee_principal_id = USER_ID() OR IS_MEMBER(USER_NAME(grantee_principal_id)) = 1))"]) + " THEN 1 ELSE 0 END"


@dataclass(frozen=True)
class Table:
    file: Path
    columns: dict[str, str]  # name and SQL Server's type
    rows: int
    database: str  # as the server spells it
    writes: bool  # this sign-in could also change something in this database
    account: str = ""  # who read them, as the server says it. Only winsql.py and snowflake.py ask
    spent: Mapping[str, float] = field(default_factory=dict)  # where the time went, in seconds, and the most megabytes held. Only snowflake.py says


class Refused(ReadError):
    """This user name or password. A password that was kept is wrong now, and trying it again can lock the user."""


class Said(Exception):
    """An error of the server, by its number."""
    def __init__(self, said: str, number: int = 0):
        super().__init__(said)
        self.number = number


def read(address: Address, user: str, password: str, sql: str, to: Path, *, inputs: Mapping | None = None, certificate: str = "", timeout: float = TIMEOUT,
         stopped: Callable[[], bool] = lambda: False, say: Callable[[int], None] = lambda rows: None) -> Table:
    """Writes the rows to `to` as CSV and says what they are. `to` is there only if all of them came. `inputs`: inputs.py."""
    import pytds
    query = bind(sql, inputs)
    if address.kind != SQLSERVER:
        raise ReadError(f"{address.name} is no SQL Server.")
    if max(len(user), len(password)) > 128:
        raise ReadError("SQL Server takes no user name or password over 128 characters.")
    if "\\" in user:
        raise ReadError("Company accounts (DOMAIN\\name) don't work here yet. Use a SQL Server user name.")
    done, why, conn, failed = threading.Event(), [], None, None
    part, handle = beside(to)
    try:
        with open(handle, "w", encoding="utf-8", newline="") as f:
            conn = _connect(address, user, password, certificate)
            ends = time.monotonic() + timeout

            def watch() -> None:  # a query that only counts sends nothing for minutes, so the connection is cut from beside it
                while not done.wait(0.2):
                    if (now := stopped()) or time.monotonic() > ends:
                        why.append("stopped" if now else too_long(timeout))
                        with contextlib.suppress(OSError, AttributeError):  # it may just have ended by itself
                            conn._tds_socket.sock.shutdown(2)
                        return
            threading.Thread(target=watch, daemon=True).start()
            with conn.cursor() as ask:
                ask.execute(WHO)
                database, writes = ask.fetchone()
                columns = _columns(ask, query)
                ask.execute(query.call("%s"), (query.sql, query.types, *query.values.values()))
                rows, real = 0, [kind == "real" for kind in columns.values()]
                f.write(",".join(map(cell, columns)) + "\n")
                while some := ask.fetchmany(5000):
                    f.writelines((",".join(map(cell, row, real)) or '""') + "\n" for row in some)  # an empty line would be no row
                    rows += len(some)
                    say(rows)
                if ask.nextset():
                    raise ReadError("That is more than one query. Take one at a time.")
        if not why:
            os.replace(part, to)
            return Table(to, columns, rows, database, bool(writes))
    except (pytds.Error, Said, OSError, struct.error, UnicodeError) as e:
        failed = why[0] if why else plain(e, address, user, conn is not None)
    finally:
        done.set()
        if conn:
            conn.close()  # nothing was committed, so the server rolls back
        part.unlink(missing_ok=True)
    raise (Refused if failed == _REFUSED.format(address.server) else ReadError)(failed or why[0])  # out here, so that the other error, which can hold the query or the password, doesn't hang on it


def beside(to: Path) -> tuple[Path, int]:
    """A new file for the rows until all of them are there, never through a link that lies in its place."""
    part = to.with_name(f".{to.name}.part")
    try:
        part.unlink(missing_ok=True)
        return part, os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as e:
        raise ReadError(f"The rows can't be kept in {to.parent}: {e.strerror}.") from None


def too_long(timeout: float) -> str:
    return f"The query took over {f'{timeout / 60:.0f} minutes' if timeout >= 120 else f'{timeout:.0f} seconds'} and was stopped."


def _columns(ask, query: Bound) -> dict[str, str]:
    """What the query would give, before it runs."""
    ask.execute(DESCRIBE.format("%s", "%s"), (query.sql, query.types))
    return checked(ask.fetchall())


def checked(found: list) -> dict[str, str]:
    """The columns of a query, from what the server says about them (DESCRIBE), if each can go into a CSV."""
    seen = set()
    if bad := next((r for r in found if r[2]), None):
        raise Said(bad[3], bad[2])
    if not found:
        raise ReadError("The query gives no table.")
    for i, (name, kind, *_) in enumerate(found, 1):
        if not name:
            raise ReadError(f"Column {i} of the query has no name. Give it one with AS.")
        if name.lower() in seen:
            raise ReadError(f"Two columns of the query are called {name}. Give one another name with AS.")
        if kind in _CUT or kind is None:
            raise ReadError(f"{name} is no number, text or date ({kind or 'a type of its own'}). Leave it out.")
        seen.add(name.lower())
    return {name: kind for name, kind, *_ in found}


def cell(value, real: bool = False) -> str:
    """A value in the CSV. Texts always have quotes, so that an empty one isn't taken for a missing value."""
    if value is None:
        return ""
    if isinstance(value, str):
        return '"' + value.replace('"', '""') + '"'
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, float):  # a real is stored with 7 digits, and 0.1 would come out as 0.10000000149011612
        return next(s for p in (6, 7, 8, 9) if struct.pack("f", float(s := f"{value:.{p}g}")) == struct.pack("f", value)) if real else repr(value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (bytes, bytearray)):
        return "0x" + value.hex()
    return value.isoformat(" ") if isinstance(value, datetime.datetime) else str(value)


def plain(e: Exception, address: Address, user: str, connected: bool = True) -> str:
    """An error of the server or the network in words for the person."""
    number, said, server = getattr(e, "number", 0), str(e.args[0] if e.args else e), address.server
    name = (re.findall(r"'([^']*)'", said) or [""])[0]
    if number == 18456 and said != getattr(e, "text", said):  # a second message stands before it: the database, not the sign-in
        number = 4060
    if isinstance(e, UnicodeError):
        if connected:
            sent = isinstance(e, UnicodeEncodeError) and e.encoding.lower() != "utf-8"  # the file is UTF-8, and nothing that goes to the server is
            return "The query holds a character that SQL Server can't take." if sent else "A text holds a character that can't be written into a file. Leave its column out."
        return "The user name or password holds a character that SQL Server can't take."
    if isinstance(e, ssl.SSLError):
        return f"{server} and this computer can't agree on an encrypted connection ({e.reason or 'no reason given'})."
    if isinstance(e, OSError):
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            return "There is no space left on this computer for the rows."
        return f"The connection to {server} broke off." if connected else (f"{server} doesn't answer. Check the VPN or the address"
                                                                                   + (", or give the port instead of the instance." if address.instance and not address.port else "."))
    return {18456: _REFUSED.format(server),
            18452: _REFUSED.format(server),
            18486: f"{user} is locked on {server}. Ask its owner.",
            18487: f"The password of {user} has expired. Set a new one first.",
            18488: f"{user} has to set a new password first.",
            4060: f"{user} can't open {address.database} on {server}: it doesn't exist, or {user} may not use it.",
            207: f"There is no column {name}.",
            208: f"There is no table {name} in {address.database}.",
            229: f"{user} may not read {name}. Ask its owner, or sign in as someone else.",
            }.get(number if name or number > 300 else 0) or f"{server} says: {' '.join(said.split())[:300]}"


def _connect(address: Address, user: str, password: str, certificate: str):
    """A signed-in connection. The password goes out only after the certificate was checked."""
    import pytds
    from pytds import tls
    logging.getLogger("pytds").setLevel(logging.CRITICAL)  # it logs what it sends
    tls.OPENSSL_AVAILABLE, tls.create_context, tls.establish_channel = True, Trust, encrypt  # Python's own TLS, so pyOpenSSL isn't needed

    def go(trust: str):
        return pytds.connect(address.host if address.port else address.server, address.database, user, password, port=address.port or (None if address.instance else 1433),
                             cafile=trust, login_timeout=ANSWERS, timeout=None, appname="mentat", autocommit=False)
    try:
        return go(f"{address.server} {certificate}" if certificate else "known")
    except ssl.SSLCertVerificationError as e:
        why = {10: EXPIRED, 62: OTHER_NAME, 64: OTHER_NAME}.get(e.verify_code, "")  # OpenSSL's numbers
    try:
        return go(f"{address.server} ")  # ends in Unknown, with the fingerprint, before anything is sent
    except Unknown as e:
        raise (Unknown(e.server, e.certificate, False, why) if why else e) from None
