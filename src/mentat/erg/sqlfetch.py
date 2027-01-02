"""Rows of a SQL Server for a mentat file (fetched.py), in one Parquet file. As the Windows user (winsql.py) or as a database user (sqlserver.py).

The Windows one writes CSV. DuckDB turns it into typed columns by what the server itself says about them, so nothing is guessed: a cell that doesn't fit, a
line too few or a type that isn't in _TYPES stops the fetch. The CSV lies beside the copies of the data and is gone at the end."""
from __future__ import annotations

import functools
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import duck, sqlserver, sqltls, winsql
from .address import Address
from .readonly import ReadError
from .sqlserver import Table

LONGEST = 16_000_000  # bytes of one row
_TYPES = {"bit": "SMALLINT", "tinyint": "SMALLINT", "smallint": "SMALLINT", "int": "INTEGER", "bigint": "BIGINT", "money": "DECIMAL(19,4)", "smallmoney": "DECIMAL(10,4)", "float": "DOUBLE", "real": "DOUBLE",
          "date": "DATE", "time": "TIME", "datetime": "TIMESTAMP", "datetime2": "TIMESTAMP", "smalldatetime": "TIMESTAMP", "datetimeoffset": "TIMESTAMPTZ"} | dict.fromkeys(
    ("char", "varchar", "text", "nchar", "nvarchar", "ntext", "uniqueidentifier", "binary", "varbinary", "timestamp", "rowversion"), "VARCHAR")


@dataclass(frozen=True)
class Login:
    user: str = ""  # of the database. "": the Windows user
    account: str = ""  # the Windows user who said yes to this server, as Windows writes it
    unproven: str = ""  # why this server can't prove its name, in the words that the person accepted. Windows sign-in only
    certificate: str = ""  # the fingerprint that the person accepted. Database user only
    password: str = field(default="", repr=False)


class NoPassword(ReadError):
    """Only now is one needed: rows that are here already need none."""


@functools.cache
def account() -> str:
    """Asked once, since PowerShell takes a while to start."""
    return winsql.account()


def fetch(address: Address, login: Login, sql: str, inputs: Mapping, tmp: Path, to: Path, ask: Callable, accept: Callable[[Address, Login, ReadError], Login], **more) -> tuple[Table, Login, list[str]]:
    """The rows in `to`, who signed in, and notes. `accept` gets a missing or refused password or a server that can't prove its name, and gives the login to go on with, or raises."""
    rows = tmp / "rows.csv"

    def read(login: Login, unproven: bool = False) -> Table:
        if login.user:
            return sqlserver.read(address, login.user, login.password, sql, to, inputs=inputs, certificate=login.certificate, **more)
        return winsql.read(address, sql, rows, inputs=inputs, unproven=unproven, **more)
    if not login.user and (now := account()).lower() != login.account.lower():
        raise ReadError(f"You said yes to {address.server} as {login.account}, and Windows is signed in as {now}. Run this once with --windows to say it for {now}.")
    if login.user and not login.password:
        login = accept(address, login, NoPassword(f"{address.server} needs the password of {login.user}. Run this in a terminal, where you can type it."))
    accepted = False  # also a server that was accepted unproven has to try to prove its name
    while True:
        try:
            got = read(login, accepted)
            break
        except (winsql.Unproven, sqltls.Unknown, sqlserver.Refused) as e:  # one after the other: a new certificate, and behind it a password that is refused
            if accepted and isinstance(e, winsql.Unproven):
                raise
            login, accepted = accept(address, login, e), True
    if not login.user and not more.get("look"):
        _parquet(got, to, ask)
        rows.unlink()
    return got, login, [f"{c}: SQL Server fills this column up with blanks ({said}), and those at the end were taken off" for c, said in got.columns.items() if _filled(said)]


def _filled(said: str) -> bool:
    """A char or nchar. The server doesn't tell 'A' from 'A ' there."""
    return said.partition("(")[0].lower() in ("char", "nchar")


def _parquet(got: Table, to: Path, ask: Callable) -> None:
    kinds, cut = {}, []
    for c, said in got.columns.items():
        kind = said.partition("(")[0].lower()
        kinds[c] = said.upper().replace("NUMERIC", "DECIMAL") if kind in ("decimal", "numeric") else _TYPES.get(kind)
        if not kinds[c]:
            raise ReadError(f"{c} is no number, text or date ({said}). Leave it out.")
        if _filled(said):
            cut.append(f"rtrim({duck.name(c)}, ' ') AS {duck.name(c)}")
    # In a table of one column that reader writes a missing value as "", as an empty text. A mentat file takes both as empty (run._as)
    how = f"auto_detect=false, header=true, delim=',', quote='\"', escape='\"', new_line='\\n', nullstr='', allow_quoted_nulls={'true' if len(kinds) == 1 else 'false'}"
    how += f", max_line_size={LONGEST}, buffer_size={2 * LONGEST}, parallel=false, columns={{{', '.join(f'{duck.text(c)}: {duck.text(kind)}' for c, kind in kinds.items())}}}"
    try:
        n = ask(f"COPY (SELECT * {f'REPLACE ({chr(44).join(cut)}) ' if cut else ''}FROM read_csv({duck.file(got.file)}, {how})) TO {duck.text(to)} (FORMAT parquet, COMPRESSION zstd);"
                f"SELECT count(*) n FROM read_parquet({duck.file(to)})", [got.file], write=to)[-1][0]["n"]
    except duck.DataError as e:
        if "CSV Error" in str(e) or "Conversion Error" in str(e):  # its words repeat the row
            raise ReadError(f"The rows came, but one of them is longer than {LONGEST // 1_000_000} MB or doesn't fit what the server said about its columns, so none is used.") from None
        raise
    if n != got.rows:
        raise ReadError(f"{got.rows:,} rows came, but {n:,} could be read back, so none is used.")
