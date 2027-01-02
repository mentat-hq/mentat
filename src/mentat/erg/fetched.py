"""Rows of a database for a mentat file (run.py): one query, its inputs bound, fetched into a Parquet file that DuckDB then works on.
From Snowflake (snowflake.py) or a SQL Server (sqlfetch.py).

The file lies beside the copies of data files (data.once) and nowhere else, not in /tmp either. The same query with the same inputs, asked by the same
person, finds it again, so changed steps or charts fetch nothing. One that reads the clock is always asked anew. `Ways.again` fetches anew, and the chart says when its rows were read."""
from __future__ import annotations

import contextlib
import datetime
import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from . import data, duck, inputs, pick, readonly, snowflake, snowonly, sqlfetch, sqlserver, sqltls, winsql
from .address import SNOWFLAKE, SQLSERVER, Address, _sqlserver as at_server
from .analysis import Bad, _digest
from .formula import MARK, near
from .readonly import ReadError

FORMAT = 1  # of the fetched files: a higher one fetches all of them again
KINDS = (SNOWFLAKE, SQLSERVER)  # what a mentat file can read. It may also name postgres
Login = snowflake.Login | sqlfetch.Login
# Words that give something else each time
_CLOCK = {"current_date", "current_time", "current_timestamp", "getdate", "localtime", "localtimestamp", "sysdate", "getutcdate", "sysdatetime", "sysutcdatetime", "sysdatetimeoffset", "newid", "rand"}
VERSIONS = 2  # of a table's rows that stay, and of the table: they can be many GB


NEEDED = (snowflake.PageNeeded, sqlfetch.NoPassword, sqlserver.Refused, sqltls.Unknown, winsql.NoSignIn, winsql.Unproven)  # only the person can go on from there


def _nobody(address: Address) -> Login:
    raise ReadError(f"mentat doesn't know who signs in to {address.name}.")


def _refuse(address: Address, login: sqlfetch.Login, why: ReadError) -> sqlfetch.Login:
    raise why


def _no_script(s: object) -> None:
    raise ReadError("Nobody said yes to this script.")


@dataclass
class Ways:
    """What a run needs from the person for a database, and for a script. `page` as for snowflake.read, `progress` gets the line that shows how far it is, again and again."""
    sign_in: Callable[[Address], Login] = _nobody
    page: Callable[[str], None] | None = None
    progress: Callable[[str], None] = lambda text: None
    again: bool = False
    signed: Callable[[Address, Login], None] = lambda address, login: None  # this one could sign in
    accept: Callable[[Address, sqlfetch.Login, ReadError], sqlfetch.Login] = _refuse  # as for sqlfetch.fetch
    connected: Callable[[Address, Login, str], None] = lambda address, login, account: None  # it is signed in to Snowflake as this user, and the query begins
    asking: Callable[[Address, set[str]], None] = lambda address, named: None  # before a query goes to a database, with the databases that it names itself. Raises ReadError
    script: Callable[[object], None] = _no_script  # before a script.Script runs. Raises ReadError without the person's yes
    waits: set[str] = field(default_factory=set)  # databases that gave nothing because somebody has to sign in first
    far: Callable[[int, int | None], None] = lambda rows, of: None  # like `progress`, as numbers, once rows come


class Progress:
    """How far a query is. Nobody knows how long the server works, so that only shows the seconds. Then the rows count up, for Snowflake to their total. SQL Server never says one."""

    def __init__(self, show: Callable[[str], None], works: str = "Snowflake is working", far: Callable[[int, int | None], None] = lambda rows, of: None):
        self.works, self.show, self.far, self.said, self.since, self.rows, self.of, self.paged = works, show, far, "", 0.0, None, None, False

    def page(self) -> None:
        self.paged = True

    def came(self, rows: int, of: int | None) -> None:
        if self.rows is None:
            self.since = time.monotonic()
        self.rows, self.of = rows, of
        self.tick()

    def tick(self) -> None:
        if (text := self.text()) != self.said:
            self.said = text
            self.show(text)
            if self.rows:
                self.far(self.rows, self.of)

    def text(self) -> str:
        if self.rows is None:
            return "Waiting for you to sign in on the page" if self.paged else "Signing in to Snowflake"
        if self.of is None and self.rows:
            return f"{self.rows:,} rows so far"
        if self.of is None:
            s = int(time.monotonic() - self.since)
            return f"{self.works} · {f'{s // 60} min ' if s >= 60 else ''}{s % 60} s"
        return f"{self.rows:,} of {self.of:,} rows" + (f" · {100 * self.rows // self.of}%" if self.of else "")


_AFTER = {"and", ")", "group", "order", "having", "qualify", "limit", "union", "except", "intersect", "minus", "option", ""}  # what can follow a condition that stands beside others


def _all(sql: str, found: list[tuple[int, int, str]], names: set[str], at: str) -> str:
    """The query for inputs that mean all: NULL in their place, which is right only within a condition `(@tool IS NULL OR tool = @tool)` of its own that
    has to hold beside others. Anywhere else, such as behind NOT, it would drop rows in silence. `found`: the pieces of the query."""
    words, open_, close, inside, out = [w for *_, w in found], [], {}, [], sql
    for i, word in enumerate(words):
        if word == "(":
            open_.append(i)
        elif word == ")":
            close[open_.pop()] = i

    def passes(i: int) -> bool:
        """Whether this bracket is such a condition, and the one around it none that could turn it round"""
        around = max((j for j, end in close.items() if j < i < end), default=None)
        return (words[i + 1].startswith("@") and words[i + 2:i + 5] == ["is", "null", "or"] and words[i - 1] in ("where", "and", "on")
                and (words[close[i] + 1:close[i] + 2] or [""])[0] in _AFTER and (around is None or words[around + 1] in ("select", "with")))
    for i, word in enumerate(words):
        if word == "(":
            inside.append(words[i + 1][1:] if passes(i) else "")
        elif word == ")":
            inside.pop()
        elif word.startswith("@") and word[1:] in names and word[1:] not in inside:
            raise Bad(at, f"the query needs {{{word[1:]}}}, so it can't mean all here. Give it a value.")
    for start, end, word in reversed(found):
        if word.startswith("@") and word[1:] in names:
            out = f"{out[:start]}NULL{out[end:]}"
    return out


def source(run, said: dict, plan, at: str) -> tuple[object, Callable[[], data.Table]]:
    """For run.SOURCES. The rows are fetched here already, if they aren't kept: when they were read decides whether the table made of them still holds."""
    kind, host, name = said["database"].split("/", 2)
    if kind not in KINDS:
        raise Bad(at, f"mentat can't read {said['database']} for a mentat file yet, only Snowflake and SQL Server.")
    text, picks = "\n".join(said["sql"]), run.picks.get(at.partition("/")[2], [])
    given = {n: plan.values.get(n) for n in MARK.findall(text)}
    if "now" in given:
        raise Bad(at, "{now} can't be filled in yet. Take an input that is a date.")
    every = {n for n, v in given.items() if v is None}
    given = {n: datetime.date.fromisoformat(v) if plan.inputs[n][0] == "time" else Decimal(v) if type(v) is int and not -2**63 <= v < 2**63 else v for n, v in given.items() if n not in every}
    sql, ways = MARK.sub(r"@\1", text), run.ways
    address = Address(SNOWFLAKE, host, name) if kind == SNOWFLAKE else at_server(host, name)
    try:
        asked, found = _one(kind, sql)
        if every:
            sql = _all(asked, found, every, at)
        if kind == SNOWFLAKE:  # whether it only reads, before anybody is asked to sign in
            filled, bound = snowonly.bind(sql, given)
            ways.asking(address, snowonly.databases(asked, found))
        else:
            query = inputs.bind(sql, given)
            filled, bound = query.sql, [query.types, query.values, *([query.lists] if query.lists else [])]
        login = ways.sign_in(address)
        if kind == SNOWFLAKE and not login.user:  # first who it is, as the rows are kept for that person
            with duck.scratch(run.home) as tmp:
                _ask(run, address, login, "SELECT 1 A", {}, Path(tmp, "who"))
            login = ways.sign_in(address)
        who = [login.user, login.role, login.schema] if kind == SNOWFLAKE else [login.user or login.account, bool(login.user)]
        if run.looks:
            with duck.scratch(run.home) as tmp:
                columns, login = _columns(run, address, login, sql, given, Path(tmp))
            ways.signed(address, login)
            remember(run.home, address.name, text, {c: pick.kind_of(said) for c, said in columns.items()})
            raise Looked
        version = json.dumps([FORMAT, address.name, *who, sql, filled, bound, *([[[*p, *_meant(at, plan, p[0])] for p in picks]] if picks else [])])  # `filled` tells how many values each list has
        anew = version not in run.fetched and (ways.again or bool(_CLOCK & {word for *_, word in found}))  # once a run, also for two tables
        run.fetched.add(version)
        if run.most is not None:
            anew = False
            if not data.kept(version, run.home):
                raise data.Wait
        began, fetch = time.time(), _snowflake if kind == SNOWFLAKE else _sqlserver

        def make(tmp: Path, to: Path, ask: Callable) -> dict:
            if not picks:
                return fetch(run, address, login, sql, given, tmp, to, ask)
            word, who = pick.whole([w for *_, w in _one(kind, sql)[1]]), login
            if not word:
                columns, who = _columns(run, address, login, sql, given, tmp)
                named, kinds = _fit(at, picks, plan, columns)
                asks, more, left = pick.around(sql, columns, named, kinds, given, kind == SNOWFLAKE)
                left = [p for p, by in zip(picks, named) if any(by is x for x in left)]  # by the file's own names again
                try:
                    return fetch(run, address, who, asks, given | more, tmp, to, ask) | {"left": left}
                except readonly.Answered as e:  # the database may work out a column for rows that the query itself leaves out, and fail on one
                    run.say(f"{address.name} can't filter this query ({e}), so mentat reads all of it")
            got = fetch(run, address, who, sql, given, tmp, to, ask)
            why = f"the query {'is in brackets' if word == '(' else 'has ' + word.upper()}" if word else "the database couldn't filter it"
            return got | {"left": picks, "notes": [f"all rows were read and then filtered here, where L1 and l1 are two texts, since {why}", *got["notes"]]}
        got = data.once(version, f"{plan.f['id']}/{at} rows", make, run.home, run.stopped, run.say, VERSIONS, anew)
    except ReadError as e:
        if run.stopped():
            raise duck.DataError("stopped") from None
        if isinstance(e, NEEDED):
            ways.waits.add(address.name)
        raise Bad(at, str(e)) from None
    remember(run.home, address.name, text, {n: "category" if c.kind == "text" else c.kind for n, c in got.columns.items()},
             None if picks else {n: [got.read, c.values] for n, c in got.columns.items() if c.kind == "category" and c.values})  # of some rows they would look like all there are
    if got.read < began and not anew:
        run.say(f"Using the rows of {address.name} that were read {when(got.read)}")
    return [version, got.read], lambda: got


class Looked(Exception):
    """Only the columns were asked for, and they are remembered now."""


def _seen(home: Path | None) -> Path:
    return (home or data.folder()) / "queries.json"  # data.once takes names that begin as a hex number for its own


def known(home: Path | None, database: str, sql: str) -> dict:
    """What earlier runs saw of a query: `columns`, each with what it is, and for some of them `values`, when they were read and all that there were then."""
    return _all_seen(home).get(_digest([database, sql]), {})


def whole(database: str, sql: str) -> str:
    """The word that makes mentat read this query whole and filter it here. For a query that can't run at all, none."""
    try:
        return pick.whole([w for *_, w in _one(database.partition("/")[0], MARK.sub(r"@\1", sql))[1]])
    except ReadError:
        return ""


def _all_seen(home: Path | None) -> dict:
    try:
        return all_ if isinstance(all_ := json.loads(_seen(home).read_text(encoding="utf-8")), dict) else {}
    except (OSError, ValueError):
        return {}


def remember(home: Path | None, database: str, sql: str, columns: dict[str, str], values: dict[str, list] | None = None) -> None:
    every, key = _all_seen(home), _digest([database, sql])
    now = {"columns": columns, "values": {c: v for c, v in (every.get(key, {}).get("values", {}) if values is None else values).items() if c in columns}}
    if every.get(key) == now:
        return
    every.pop(key, None)
    with contextlib.suppress(OSError):  # the page then asks for them again
        _seen(home).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = _seen(home).with_name(f"queries.{os.getpid()}-{threading.get_ident()}.part")
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(dict([*every.items(), (key, now)][-100:]), f)
        part.replace(_seen(home))


FORGETS = "This computer has no password store that mentat can use, so Snowflake asks you to sign in again after mentat ends"


def _one(kind: str, sql: str) -> tuple[str, list[tuple[int, int, str]]]:
    """The query, if it is one SELECT, and its pieces, by the rules of its database."""
    if kind == SNOWFLAKE:
        return snowonly.one(sql)
    sql = readonly.one(sql)
    return sql, list(readonly.pieces(sql))


def when(read: float) -> str:
    return f"{datetime.datetime.fromtimestamp(read):%Y-%m-%d %H:%M}"


def _columns(run, address: Address, login: Login, sql: str, given: dict, tmp: Path) -> tuple[dict[str, str], Login]:
    """What the query gives, as the server calls it, without reading a row."""
    run.say(f"Asking {address.name} which columns the query has")
    if address.kind == SNOWFLAKE:
        return _ask(run, address, login, sql, given, tmp / "look", look=True).columns, login
    got, login, _ = sqlfetch.fetch(address, login, sql, given, tmp, tmp / "look", duck.query, run.ways.accept, timeout=data.TIMEOUT, stopped=run.stopped, look=True)
    return got.columns, login


def _meant(at: str, plan, column: str) -> tuple[str, str]:
    """The query's column behind the file's name, and what it is here. Rows are kept under both, since the file can change them."""
    e = plan.f["tables"][at.partition("/")[2]]["expect"].get(column, {})
    return e.get("column", column), e.get("kind", "")


def _fit(at: str, picks: list, plan, columns: dict[str, str]) -> tuple[list, dict[str, str]]:
    """The picks by the names that the query gives its columns, and what each of those is here."""
    named, kinds = [], {}
    for column, op, value in picks:
        want, kind = _meant(at, plan, column)
        if (name := pick.source(want, columns)) is None:
            raise Bad(at, f"the query gives no column {want}.{near(want, columns)}")
        kinds[name] = kind or pick.kind_of(columns[name])
        named.append([name, op, value])
    pick.check(at, named, kinds)
    return named, kinds


def _snowflake(run, address: Address, login: snowflake.Login, sql: str, given: dict, tmp: Path, to: Path, ask: Callable) -> dict:
    read, t = time.time(), _ask(run, address, login, sql, given, to)
    run.ways.signed(address, login)
    return _looked(run, t, read, f"The role that read {address.name}", _wide(t) + [FORGETS] * t.forgets, tmp, to, ask)


def _ask(run, address: Address, login: snowflake.Login, sql: str, given: dict, to: Path, look: bool = False) -> snowflake.Table:
    snowflake.install(run.say)
    far = Progress(run.ways.progress, far=run.ways.far)

    def page(url: str) -> None:
        run.ways.page(url)
        far.page()

    def hello(account: str) -> None:
        run.ways.connected(address, login, account)
    return snowflake.read(address, login, sql, to, inputs=given, page=run.ways.page and page, timeout=data.TIMEOUT, stopped=_ticks(run, far), say=far.came, hello=hello, **{"look": True} if look else {})


def _wide(t: sqlserver.Table) -> list[str]:
    """Snowflake plans a query for longer the more columns it has: 1,000 took 4 s, 5,000 about 85 s. 10,000 units of 5,000 parameters came in 155 s as columns, in 51 s as long rows."""
    if len(t.columns) <= 1000 or t.spent["snowflake"] < 30:
        return []
    return [f"{len(t.columns):,} columns took {t.spent['snowflake']:.0f} s in Snowflake. In mentat's test, long rows with a `split` step took a third of the time"]


def _sqlserver(run, address: Address, login: sqlfetch.Login, sql: str, given: dict, tmp: Path, to: Path, ask: Callable) -> dict:
    run.say(f"Signing in to {address.name} as {login.user or login.account}")
    far, read = Progress(run.ways.progress, f"Asking {address.server}", run.ways.far), time.time()
    far.came(0, None)
    t, login, notes = sqlfetch.fetch(address, login, sql, given, tmp, to, ask, run.ways.accept, timeout=data.TIMEOUT, stopped=_ticks(run, far), say=lambda rows: far.came(rows, None))
    run.ways.signed(address, login)
    return _looked(run, t, read, f"The sign-in that read {address.name}", notes, tmp, to, ask)


def _ticks(run, far: Progress) -> Callable[[], bool]:
    def stopped() -> bool:  # asked five times a second, also while nothing comes
        far.tick()
        return run.stopped()
    return stopped


def _looked(run, t, read: float, who: str, notes: list[str], tmp: Path, to: Path, ask: Callable) -> dict:
    run.ways.progress(f"Looking at {t.rows:,} rows")
    about = data._parquet(to, tmp, to, ask, known=True)
    could = [f"{who} could also change data there. One that can only read is safer"] if t.writes else []
    return about | {"direct": False, "read": read, "notes": could + notes + about["notes"]}
