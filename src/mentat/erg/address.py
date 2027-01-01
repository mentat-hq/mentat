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
_HOST = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,62})(?:\.[a-z0-9_-]{1,63}){0,10}\.?|\d{1,3}(?:\.\d{1,3}){3}", re.IGNORECASE | re.ASCII)
_ACCOUNT = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}(?:\.[a-z0-9-]{1,40}){0,3}", re.IGNORECASE | re.ASCII)
_INSTANCE = re.compile(r"[a-z_#][a-z0-9_$#]{0,15}", re.IGNORECASE | re.ASCII)
_DATABASE = re.compile(r"[\w$# .-]{1,128}")
_HOSTS = ("server", "data source", "address", "addr", "network address", "host", "servername")
_DATABASES = ("database", "initial catalog", "databasename", "db")
# Any key that ends in one of these: Password, access_token, private_key_file_pwd
_SECRET = r"[\w-]*(?:password|passwd|pwd|passphrase|token|secret|private_key|(?:api|access|account|secret|shared|subscription)[_ -]?key)"
# A value with what may stand around it: {a;b}}c} in ODBC, "a;b" or 'a;b' in .NET. One that isn't closed goes on to the end of the line.
_WRAPPED = r"""\{(?:[^}\n]|\}\})*(?:\}|$)|"(?:[^"\n]|"")*(?:"|$)|'(?:[^'\n]|'')*(?:'|$)"""
# Only at a line's start or behind a ; so that a query's own `WHERE token = @t` stays. A bare value can hold spaces and &.
_PAIR = re.compile(rf"(?im)((?:^|(?<=;))[^\S\n]*{_SECRET}[^\S\n]*=[^\S\n]*)((?:{_WRAPPED})?(?:[^\n;]+(?:;(?![^\S\n]|;|[^;=\n]*=|$)[^;\n]*)*)?)")
_IN_QUERY = re.compile(rf"(?i)([?&]{_SECRET}=)([^\s;&]+)")
_URL = re.compile(r"(?ia)(?<![\w+.-])([\w+.-]+)://")
_WEB = re.compile(r"(?ia)(?:.*[\d_.-])?https?")
_FILES = re.compile(r"(?ia)(?:.*\+)?(?:ssh|sftp|scp|rsync|git)")  # user@server:folder is usual there
_USER = re.compile(r"(?ia)(?:[^:/;]*@)?(?:\[[\da-f:.]*\])?[^:/;]*")  # or the server, whose IPv6 address holds a :
_PORT = re.compile(r"""(?a)\d{1,5}(?:(?=[/;?,\\"')>\]])|\.?$)""")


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
    return _scrub(text)[:2]


def _password_spans(word: str) -> tuple[list[tuple[int, int]], bool]:
    """Where the passwords of the URLs in a word start and end, and whether one could also be read another way, so that the server isn't certain.
    A password that isn't escaped can hold anything, so it goes on to the word's last @: too much is cut before too little."""
    spans, unsure, last, at = [], False, word.rfind("@"), 0
    while m := _URL.search(word, at):
        at, web = m.end(), _WEB.fullmatch(m[1])
        start = _USER.match(word, at).end() + 1
        if word[start - 1:start] != ":":
            continue
        if port := _PORT.match(word, start):  # a server and its port, unless an @ follows that is in no value of an option
            after = _URL.search(word, start)
            path, *options = re.split("[;&?]", re.sub(f"=(?:{_WRAPPED})", "=", word[port.end():after.start() if after else None]))
            if web and word[port.end():port.end() + 1] == "/" or (web or not after or last < after.start()) and "@" not in path and all("=" in o.partition("@")[0] for o in options if "@" in o):
                continue
        if last > start:
            spans.append((start, last))
            unsure = unsure or bool(re.search("[/?;]", word[start:last]))
            at = last
        elif last < start < len(word) and not web and not port and word[start] != "/" and not ("@" in word[at:start] and _FILES.fullmatch(m[1])):  # no @ yet
            spans.append((start, len(word)))
            break
    return spans, unsure


def _scrub(text: str) -> tuple[str, list[str], bool]:
    """without_password, and whether a password could hide where the server's name starts."""
    taken, unsure = [], []

    def cut(m: re.Match) -> str:
        if m.re is _PAIR and ";" in re.sub(_WRAPPED, "", m[2]):
            unsure.append(True)
        if plain := (unquote(m[2]) if m.re is _IN_QUERY else _bare(m[2].rstrip())):
            taken.append(plain)
        return m[1] if plain else m[0]

    def word(m: re.Match) -> str:
        spans, doubt = _password_spans(m[0])
        unsure.append(doubt)
        out, at = "", 0
        for start, end in spans:
            taken.append(unquote(m[0][start:end]))
            out, at = out + m[0][at:start], end
        return out + m[0][at:]

    text = re.sub(r"\S+", word, text)
    for kind in (_IN_QUERY, _PAIR):
        text = kind.sub(cut, text)
    return text, taken, any(unsure)


def _bare(value: str) -> str:
    if len(value) > 1 and value[0] + value[-1] in ("{}", '""', "''"):
        return value[1:-1].replace(value[-1] * 2, value[-1])
    return value


def read(text: str) -> Found:
    """The address in `text`, which is a URL, a JDBC, ODBC or .NET connection string, or the page that Snowflake opens in a browser."""
    text, _, unsure = _scrub(text.strip())
    if not unsure:
        if m := re.match(r"(?ia)(?:jdbc:)?snowflake://|https://(?=[^/]*snowflake(?:computing)?\.c)", text):
            return _snowflake(text[m.end():])
        if m := re.match(r"(?ia)(?:jdbc:)?(?:sqlserver|mssql(?:\+\w+)?)://", text):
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
    place, _, database = before.partition("/")
    user, _, place = place.rpartition("@")
    pairs = {**_pairs(query), **_pairs(more)}
    host = place or _first(pairs, _HOSTS)
    return Found(_sqlserver(host + (f"\\{pairs['instancename']}" if pairs.get("instancename") else "") + (f",{pairs['portnumber']}" if pairs.get("portnumber") else ""),
                            unquote(database) or _first(pairs, _DATABASES)), unquote(user.partition(":")[0]) or _first(pairs, ("user", "user id", "username")))


def _sqlserver(server: str, database: str) -> Address:
    if re.match(r"(?i)\s*(?:np:)?\\\\", server):
        raise AddressError("This is a named pipe of a SQL Server, which mentat doesn't use. Give the server's name, such as sql01.corp.example.")
    m = re.fullmatch(r"(?ia)(?:tcp:|np:|lpc:)?([^\\,:]+)(?:\\([^\\,:]+))?(?:\s*[,:]\s*(\d{1,5}))?(?:\\([^\\,:]+))?", server.strip())
    host, instance, port = (m[1], m[2] or m[4] or "", int(m[3] or PORT)) if m else ("", "", 0)
    if host in (".", "(local)"):
        host = "localhost"
    if instance.isascii() and instance.lower() == "mssqlserver":  # what the only instance without a name is called
        instance = ""
    if not m or not _HOST.fullmatch(host) or instance and not _INSTANCE.fullmatch(instance) or not 0 < port < 65536:
        raise AddressError(f"{_short(server)} can't be the name of a SQL Server.")
    # The port decides which instance answers, so a named one with a port keeps both and never falls back to the usual port
    return Address(SQLSERVER, host.rstrip(".").lower(), _database(database), port if port != PORT or instance and m[3] else 0, instance.lower())


def _snowflake(rest: str) -> Found:
    before, _, query = re.sub(r"#.*", "", rest).partition("?")
    host, _, path = before.partition("/")
    user, _, host = host.rpartition("@")
    parts, pairs = [unquote(p) for p in path.split("/") if p], _pairs(query)
    if host.isascii() and host.lower() == "app.snowflake.com":  # /organization/account/#/...
        if len(parts) < 2:
            raise AddressError("Open Snowflake in the browser, sign in, and copy the whole address.")
        host, parts = f"{parts[0]}-{parts[1]}" if "." not in parts[0] and "-" not in parts[0] else f"{parts[1]}.{parts[0]}", []
    host = re.sub(r"(?ia)(?::\d+)?$", "", host)
    account = re.sub(r"(?ia)\.snowflakecomputing\.com$", "", host)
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
