"""Where a database is: from any way to write it to one name, with no sign-in in it.

`sqlserver/sql01.corp.example/factory` and `snowflake/acme-plant1/plant` are such names. The same address gives the same name on every computer,
and a sign-in is kept under it. Two names for one server (sql01, sql01.corp.example) stay two names here: only the server itself or the person
can say that they are one, because a wrong guess would send a password to another server."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote

SQLSERVER, SNOWFLAKE = "sqlserver", "snowflake"
PORT = 1433
_HOST = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,62})(?:\.[a-z0-9_-]{1,63}){0,10}\.?|\d{1,3}(?:\.\d{1,3}){3}", re.IGNORECASE)
_ACCOUNT = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}(?:\.[a-z0-9-]{1,40}){0,3}", re.IGNORECASE)
_INSTANCE = re.compile(r"[a-z_#][a-z0-9_$#]{0,15}", re.IGNORECASE)
_DATABASE = re.compile(r"[\w$# .-]{1,128}")
_HOSTS = ("server", "data source", "address", "addr", "network address", "host", "servername")
_DATABASES = ("database", "initial catalog", "databasename", "db")
# Any key that ends in one of these: Password, access_token, private_key_file_pwd
_SECRET = r"[\w-]*(?:password|passwd|pwd|passphrase|token|secret|private_key|(?:api|access|account)[_ -]?key)"
# A value with what may stand around it: {a;b}}c} in ODBC, "a;b" or 'a;b' in .NET. One that isn't closed goes on to the end of the line.
_WRAPPED = r"""\{(?:[^}\n]|\}\})*(?:\}|$)|"(?:[^"\n]|"")*(?:"|$)|'(?:[^'\n]|'')*(?:'|$)"""
# Only at a line's start or behind a ; so that a query's own `WHERE token = @t` stays. A bare value can hold spaces and &.
_PAIR = re.compile(rf"(?im)((?:^|(?<=;))[^\S\n]*{_SECRET}[^\S\n]*=[^\S\n]*)((?:{_WRAPPED})?[^\n;]*)")
_IN_QUERY = re.compile(rf"(?i)([?&]{_SECRET}=)([^\s;&]+)")
_SCHEME = r"(?<![\w+.-])(?:(?!https?:)[a-z][\w+.-]*)://[^\s/@:;]*"
_IN_URL = re.compile(rf"(?i)({_SCHEME}):(\S*)@|(https?://(?:\[[\da-f:.]*\])?+[^\s/:;]*):(?!\d{{1,5}}/)(\S*)@")
_TYPING = re.compile(rf"(?i)({_SCHEME}):(?!\d{{1,5}}(?:[/;?,\\\s\"')>\]]|\.?(?:\s|$))|/)([^\s@]+)")  # no @ yet, and no port


class AddressError(ValueError):
    """Says in one sentence what can't be used."""


@dataclass(frozen=True)
class Address:
    kind: str
    host: str  # the account, for Snowflake
    database: str
    port: int = 0  # only if it isn't the usual one
    instance: str = ""

    @property
    def name(self) -> str:
        """The name under which this computer keeps the sign-in."""
        return f"{self.kind}/{self.server.lower()}/{self.database.lower()}"

    @property
    def server(self) -> str:
        """As SQL Server's own tools write it."""
        return self.host + (f"\\{self.instance}" if self.instance else "") + (f",{self.port}" if self.port else "")


@dataclass(frozen=True)
class Found:
    address: Address
    user: str = ""


def without_password(text: str) -> tuple[str, list[str]]:
    """The text with every password of an address taken out, and those passwords. For what a person typed, before anything keeps it."""
    taken: list[str] = []

    def cut(m: re.Match) -> str:
        key, value = [g for g in m.groups() if g is not None]
        address = "://" in key
        plain = unquote(value) if address or m.re is _IN_QUERY else _bare(value.rstrip())
        if plain:
            taken.append(plain)
        return key + ("@" if m.re is _IN_URL else "") if plain or address else m[0]

    def word(m: re.Match) -> str:  # looking for the last @ once per word keeps a long line quick
        before, at, after = m[0].rpartition("@")
        return _IN_URL.sub(cut, before + at) + _TYPING.sub(cut, after)
    text = re.sub(r"\S+", word, text)
    for kind in (_IN_QUERY, _PAIR):
        text = kind.sub(cut, text)
    return text, taken


def _bare(value: str) -> str:
    if len(value) > 1 and value[0] + value[-1] in ("{}", '""', "''"):
        return value[1:-1].replace(value[-1] * 2, value[-1])
    return value


def read(text: str) -> Found:
    """The address in `text`, which is a URL, a JDBC, ODBC or .NET connection string, or the page that Snowflake opens in a browser."""
    text = without_password(text.strip())[0]
    if m := re.match(r"(?i)(?:jdbc:)?snowflake://|https://(?=[^/]*snowflake(?:computing)?\.c)", text):
        return _snowflake(text[m.end():])
    if m := re.match(r"(?i)(?:jdbc:)?(?:sqlserver|mssql(?:\+\w+)?)://", text):
        return _sqlserver_url(text[m.end():])
    pairs = _pairs(text)
    if any(k in pairs for k in _HOSTS):
        host = next(pairs[k] for k in _HOSTS if k in pairs)
        return Found(_sqlserver(host, _first(pairs, _DATABASES)), _first(pairs, ("user id", "uid", "user")))
    raise AddressError("This is no address of a SQL Server or Snowflake database, such as sqlserver://sql01.corp.example/Factory.")


def _pairs(text: str) -> dict[str, str]:
    """key=value;key=value, with the keys in lowercase."""
    return {m[1].strip().lower(): _bare(m[2].strip()) for m in re.finditer(rf"(?m)(?<![^;=&?\n])([^;=&?\n]+)=[^\S\n]*((?:{_WRAPPED})?[^;&\n]*)", text)}


def _first(pairs: dict[str, str], keys: tuple[str, ...]) -> str:
    return next((pairs[k] for k in keys if pairs.get(k)), "")


def _sqlserver_url(rest: str) -> Found:
    before, _, more = rest.partition(";")
    before, _, query = before.partition("?")
    user, at, place = before.rpartition("@")
    place, _, database = (place if at else before).partition("/")
    pairs = {**_pairs(query), **_pairs(more)}
    host = place or _first(pairs, _HOSTS)
    return Found(_sqlserver(host + (f"\\{pairs['instancename']}" if pairs.get("instancename") else "") + (f",{pairs['portnumber']}" if pairs.get("portnumber") else ""),
                            unquote(database) or _first(pairs, _DATABASES)), unquote(user.partition(":")[0]) or _first(pairs, ("user", "user id", "username")))


def _sqlserver(server: str, database: str) -> Address:
    m = re.fullmatch(r"(?i)(?:tcp:)?([^\\,:]+)(?:\\([^\\,:]+))?(?:\s*[,:]\s*(\d{1,5}))?(?:\\([^\\,:]+))?", server.strip())
    host, instance, port = (m[1], m[2] or m[4] or "", int(m[3] or PORT)) if m else ("", "", 0)
    if host in (".", "(local)"):
        host = "localhost"
    if instance.lower() == "mssqlserver":  # what the only instance without a name is called
        instance = ""
    if not m or not _HOST.fullmatch(host) or instance and not _INSTANCE.fullmatch(instance) or not 0 < port < 65536:
        raise AddressError(f"{_short(server)} can't be the name of a SQL Server.")
    # The port decides which instance answers, so a named one with a port keeps both and never falls back to the usual port
    return Address(SQLSERVER, host.rstrip(".").lower(), _database(database), port if port != PORT or instance and m[3] else 0, instance.lower())


def _snowflake(rest: str) -> Found:
    before, _, query = re.sub(r"#.*", "", rest).partition("?")
    user, at, place = before.rpartition("@")
    host, _, path = (place if at else before).partition("/")
    parts, pairs = [unquote(p) for p in path.split("/") if p], _pairs(query)
    if host.lower() == "app.snowflake.com":  # /organization/account/#/...
        if len(parts) < 2:
            raise AddressError("Open Snowflake in the browser, sign in, and copy the whole address.")
        host, parts = f"{parts[0]}-{parts[1]}" if "." not in parts[0] and "-" not in parts[0] else f"{parts[1]}.{parts[0]}", []
    host = re.sub(r"(?i)(?::\d+)?$", "", host)
    account = re.sub(r"(?i)\.snowflakecomputing\.com$", "", host)
    if not _ACCOUNT.fullmatch(account):
        raise AddressError(f"{_short(host)} can't be the name of a Snowflake account.")
    return Found(Address(SNOWFLAKE, account.lower().replace("_", "-"), _database(parts[0] if parts else _first(pairs, _DATABASES))),
                 unquote(user.partition(":")[0]) or _first(pairs, ("user",)))


def _database(name: str) -> str:
    if not name.strip():
        raise AddressError("Which database? Put its name behind the server, such as sqlserver://sql01.corp.example/Factory.")
    if not _DATABASE.fullmatch(name) or name[0] in "-.":
        raise AddressError(f"{_short(name)} can't be the name of a database here.")
    return name.strip()


def _short(text: str) -> str:
    text = text.partition(":")[0]  # behind it could be a password
    return repr(text[:40] + ("…" if len(text) > 40 else ""))
