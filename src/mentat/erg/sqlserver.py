"""Rows from a SQL Server into a Parquet file, by one SELECT. mentat asks itself, beside the sandbox (sietch.py): no script sees the sign-in, and the
password is never in a command, a variable or an error.

Three things keep it to reading: the query has to be one SELECT, everything is rolled back, and `Table.writes` says when the sign-in itself could
change a table, so that the person can use one that can't. The connection is always encrypted, and the certificate has to be one that this computer
trusts or that the person accepted for this server by its fingerprint.

The driver is Microsoft's own, written in Rust, without ODBC. drivers.py fetches it once (sqlserver.lock pins it), and it runs as a program of its own (sqldriver.py)."""
from __future__ import annotations

import contextlib
import datetime
import errno
import json
import os
import re
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .address import SQLSERVER, Address
from .drivers import Driver
from .inputs import bind
from .readonly import Answered, ReadError
from .sqltls import NoAnswer, server

TIMEOUT, ANSWERS = 600, 15  # seconds for all the rows, and for the sign-in
DESCRIBE = "SELECT name, system_type_name, error_number, error_message FROM sys.dm_exec_describe_first_result_set({}, {}, 0) ORDER BY column_ordinal"
_REFUSED = "{} refuses this user name or password, or {} may not open {}."  # it gives all three the same number
_FULL = "There is no space left on this computer for the rows."
_HELPER = Path(__file__).with_name("sqldriver.py")
DRIVER = Driver("sqlserver", "mssql-python", "SQL Server's driver", "70 MB", "import sys; sys.path.insert(0, sys.argv[1]); import ctypes, pathlib, pyarrow.parquet, mssql_python, mssql_py_core\n"
                "for it in pathlib.Path(mssql_py_core.__file__).parent.rglob('mssqlodbc.so'): ctypes.CDLL(str(it))")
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
    forgets: bool = False  # the person signed in, and this computer can't keep it after mentat ends. Only snowflake.py says


class Refused(ReadError):
    """This user name or password. A password that was kept is wrong now, and trying it again can lock the user."""


class Said(Exception):
    """An error of the server, by its number. `ran`: the query had begun."""
    def __init__(self, said: str, number: int = 0, ran: bool = False):
        super().__init__(said)
        self.number, self.ran = number, ran


def read(address: Address, user: str, password: str, sql: str, to: Path, *, inputs: Mapping | None = None, certificate: str = "", timeout: float = TIMEOUT,
         stopped: Callable[[], bool] = lambda: False, say: Callable[[int], None] = lambda rows: None, look: bool = False) -> Table:
    """Writes the rows to `to` as Parquet and says what they are. `to` is there only if all of them came. `inputs`: inputs.py. `look`: only which columns there would be."""
    query = bind(sql, inputs)
    if address.kind != SQLSERVER:
        raise ReadError(f"{address.name} is no SQL Server.")
    if max(len(user), len(password)) > 128:
        raise ReadError("SQL Server takes no user name or password over 128 characters.")
    if "\\" in user:
        raise ReadError("Company accounts (DOMAIN\\name) don't work here yet. Use a SQL Server user name.")
    if re.search(r"[\ud800-\udfff\0]", user + password):
        raise ReadError("The user name or password holds a character that SQL Server can't take.")
    driver = DRIVER.install()
    part, handle = beside(to)
    try:
        with open(handle, "wb") as file, tempfile.NamedTemporaryFile("w", suffix=".pem") as proof:
            port, shown = server(address, certificate)
            proof.write(ssl.DER_cert_to_PEM_cert(shown))
            proof.flush()
            # Only the certificate that was just looked at, so that the password can't go to another server
            connect = {"Server": f"tcp:{address.host},{port}", "Database": address.database, "UID": user, "PWD": password, "Encrypt": "yes", "ServerCertificate": proof.name, "APP": "mentat"}
            got = _ask({"driver": str(driver), "connect": ";".join(f"{k}={{{v.replace('}', '}}')}}}" if k in ("Database", "UID", "PWD", "ServerCertificate") else f"{k}={v}" for k, v in connect.items()),
                        "who": WHO, "describe": DESCRIBE.format("?", "?"), "look": query.look, "make": query.make(), "fill": [*zip(query.fill("?"), (x for _, x in query.lists.values()), strict=True)],
                        "query": query.call("?"), "values": [query.sql, query.types, *query.values.values()]}, file.fileno(), to, timeout, stopped, say, look)
        if not look:
            os.replace(part, to)
        return got
    except (Said, OSError) as e:
        failed, kind = plain(e, address, user, not isinstance(e, NoAnswer)), Answered if getattr(e, "ran", False) and e.number > 0 else ReadError
    finally:
        part.unlink(missing_ok=True)
    raise (Refused if failed == _REFUSED.format(address.server, user, address.database) else kind)(failed)  # out here, so that the other error, which can hold the query, doesn't hang on it


def _ask(question: dict, handle: int, to: Path, timeout: float, stopped: Callable[[], bool], say: Callable[[int], None], look: bool = False) -> Table:
    """One query through sqldriver.py. To stop it, that program is ended: the server then rolls back."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("MSSQL_", "ODBC"))}  # settings that no one sees here
    env |= {"MSSQL_PYTHON_NATIVE_PROVIDER": "mssql-odbc", "ARROW_DEFAULT_MEMORY_POOL": "system", "MALLOC_ARENA_MAX": "2"}
    p = subprocess.Popen([sys.executable, "-I", "-S", str(_HELPER), str(handle)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/",
                         env=env, encoding="utf-8", pass_fds=[handle], start_new_session=True)
    done, why, since, database, writes, columns = threading.Event(), [], time.monotonic(), "", True, {}

    def watch() -> None:  # a query that only counts says nothing for minutes, so it is ended from beside it
        while not done.wait(0.2):
            most, late = (timeout, too_long(timeout)) if database else (ANSWERS, "The server doesn't answer to the sign-in.")
            if (now := stopped()) or time.monotonic() - since > most:
                why.append("stopped" if now else late)
                p.kill()
                return
    threading.Thread(target=watch, daemon=True).start()

    def tell(what: object) -> None:
        with contextlib.suppress(OSError):  # it has ended: what it said is why
            p.stdin.write(json.dumps(what) + "\n")
            p.stdin.flush()
    try:
        tell(question)
        for line in p.stdout:
            match json.loads(line):
                case {"is": "in", "database": database, "writes": writes}:
                    since = time.monotonic()
                case {"is": "columns", "columns": found}:
                    columns = checked(found)
                    if look:
                        return Table(to, columns, 0, database, writes)
                    tell("go")
                case {"is": "rows", "rows": rows}:
                    say(rows)
                case {"is": "long"}:
                    raise ReadError("One of the texts is longer than 16 MB, so none of the rows is used.")
                case {"is": "done", "rows": rows, "more": more}:
                    if more:
                        raise ReadError("That is more than one query. Take one at a time.")
                    if not why:
                        return Table(to, columns, rows, database, writes)
                case {"is": "error", "number": number, "said": said}:
                    if not why:
                        raise Said(re.sub(r"^(?:.*?\[SQL Server\]|(?:\[[^\]]*\])+)", "", said), number, bool(columns))
        raise ReadError(why[0] if why else f"SQL Server's driver broke off (code {p.wait()}).")
    except json.JSONDecodeError:  # a line cut off by the kill
        raise ReadError(why[0] if why else "SQL Server's driver broke off.") from None
    finally:
        done.set()
        p.kill()
        p.wait()
        p.stdout.close()
        with contextlib.suppress(OSError):
            p.stdin.close()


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
    if isinstance(e, ssl.SSLError):
        return f"{server} and this computer can't agree on an encrypted connection ({getattr(e, 'reason', None) or e.strerror or 'no reason given'})."
    if isinstance(e, OSError):
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            return _FULL
        return f"The connection to {server} broke off." if connected else (f"{server} doesn't answer. Check the VPN or the address"
                                                                                   + (", or give the port instead of the instance." if address.instance and not address.port else "."))
    refused = _REFUSED.format(server, user, address.database)
    return {-errno.ENOSPC: _FULL, -errno.EDQUOT: _FULL, 18456: refused, 18452: refused,
            18486: f"{user} is locked on {server}. Ask its owner.",
            18487: f"The password of {user} has expired. Set a new one first.",
            18488: f"{user} has to set a new password first.",
            4060: f"{user} can't open {address.database} on {server}: it doesn't exist, or {user} may not use it.",
            207: f"There is no column {name}.",
            208: f"There is no table {name} in {address.database}.",
            468: f"The query compares texts of two collations: {said[:200]} For a list of more than 2,000 values, write COLLATE DATABASE_DEFAULT behind its column, as in lot COLLATE DATABASE_DEFAULT IN (...).",
            130: f"{said[:200]} A list of more than 2,000 values can't stand inside SUM, COUNT or the like.",
            144: f"{said[:200]} A list of more than 2,000 values can't stand in GROUP BY.",
            229: f"{user} may not read {name}. Ask its owner, or sign in as someone else.",
            }.get(number if name or not 0 < number < 300 else 0) or f"{server} says: {' '.join(said.split())[:300]}"
