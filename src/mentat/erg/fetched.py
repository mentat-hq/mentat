"""Rows of a database for a mentat file (run.py): one query, its inputs bound, fetched into a Parquet file that DuckDB then works on. Snowflake only, so far.

The file lies beside the copies of data files (data.once) and nowhere else, not in /tmp either. The same query with the same inputs, asked by the same
person, finds it again, so changed steps or charts fetch nothing. One that reads the clock is always asked anew. `Ways.again` fetches anew, and the chart says when its rows were read."""
from __future__ import annotations

import datetime
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import data, duck, snowflake
from .address import SNOWFLAKE, Address
from .analysis import Bad
from .formula import MARK
from .readonly import ReadError
from .snowonly import bind, one

FORMAT = 1  # of the fetched files: a higher one fetches all of them again
_CLOCK = {"current_date", "current_time", "current_timestamp", "getdate", "localtime", "localtimestamp", "sysdate"}
VERSIONS = 2  # of a table's rows that stay, and of the table: they can be many GB


def _nobody(address: Address) -> snowflake.Login:
    raise ReadError(f"mentat doesn't know who signs in to {address.name}.")


@dataclass
class Ways:
    """What a run needs from the person for a database. `page` as for snowflake.read, `progress` gets the line that shows how far it is, again and again."""
    sign_in: Callable[[Address], snowflake.Login] = _nobody
    page: Callable[[str], None] | None = None
    progress: Callable[[str], None] = lambda text: None
    again: bool = False
    signed: Callable[[Address, snowflake.Login], None] = lambda address, login: None  # this one could sign in


class Progress:
    """How far a query is. Nobody knows how long the server works, so that only shows the seconds. Then the rows count up to their total."""

    def __init__(self, show: Callable[[str], None]):
        self.show, self.said, self.since, self.rows, self.of, self.paged = show, "", 0.0, None, None, False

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

    def text(self) -> str:
        if self.rows is None:
            return "Waiting for you to sign in on the page" if self.paged else "Signing in to Snowflake"
        if self.of is None:
            s = int(time.monotonic() - self.since)
            return f"Snowflake is working · {f'{s // 60} min ' if s >= 60 else ''}{s % 60} s"
        return f"{self.rows:,} of {self.of:,} rows" + (f" · {100 * self.rows // self.of}%" if self.of else "")


_AFTER = {"and", ")", "group", "order", "having", "qualify", "limit", "union", "except", "intersect", "minus", ""}  # what can follow a condition that stands beside others


def _all(sql: str, names: set[str], at: str) -> str:
    """The query for inputs that mean all: NULL in their place, which is right only within a condition `(@tool IS NULL OR tool = @tool)` of its own that
    has to hold beside others. Anywhere else, such as behind NOT, it would drop rows in silence."""
    sql, found = one(sql)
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
    if kind != SNOWFLAKE:
        raise Bad(at, f"mentat can't read {said['database']} for a mentat file yet. Snowflake is the only database so far.")
    text = "\n".join(said["sql"])
    inputs = {n: plan.values.get(n) for n in MARK.findall(text)}
    if "now" in inputs:
        raise Bad(at, "{now} can't be filled in yet. Take an input that is a date.")
    every = {n for n, v in inputs.items() if v is None}
    inputs = {n: v for n, v in inputs.items() if n not in every}
    inputs = {n: datetime.date.fromisoformat(v) if plan.inputs[n][0] == "time" else v for n, v in inputs.items()}
    sql, address, ways = MARK.sub(r"@\1", text), Address(SNOWFLAKE, host, name), run.ways
    try:
        if every:
            sql = _all(sql, every, at)
        filled, bound = bind(sql, inputs)  # whether it only reads, before anybody is asked to sign in
        login = ways.sign_in(address)
        version = json.dumps([FORMAT, address.name, login.user, login.role, login.schema, sql, filled, bound])  # `filled` tells how many values each list has
        anew = version not in run.fetched and (ways.again or bool(_CLOCK & {word for *_, word in one(sql)[1]}))  # once a run, also for two tables
        run.fetched.add(version)
        began = time.time()
        got = data.once(version, f"{plan.f['id']}/{at} rows", lambda tmp, to, ask: _fetch(run, address, login, sql, inputs, tmp, to, ask), run.home, run.stopped, run.say, VERSIONS, anew)
    except ReadError as e:
        if run.stopped():
            raise duck.DataError("stopped") from None
        raise Bad(at, str(e)) from None
    if got.read < began and not anew:
        run.say(f"Using the rows of {address.name} that were read {when(got.read)}")
    return [version, got.read], lambda: got


def when(read: float) -> str:
    return f"{datetime.datetime.fromtimestamp(read):%Y-%m-%d %H:%M}"


def _fetch(run, address: Address, login: snowflake.Login, sql: str, inputs: dict, tmp: Path, to: Path, ask: Callable) -> dict:
    snowflake.install(run.say)
    far, read = Progress(run.ways.progress), time.time()

    def stopped() -> bool:  # asked five times a second, also while nothing comes
        far.tick()
        return run.stopped()

    def page(url: str) -> None:
        run.ways.page(url)
        far.page()
    t = snowflake.read(address, login, sql, to, inputs=inputs, page=run.ways.page and page, timeout=data.TIMEOUT, stopped=stopped, say=far.came)
    run.ways.signed(address, login)
    run.ways.progress(f"Looking at {t.rows:,} rows")
    about = data._parquet(to, tmp, to, ask, known=True)
    could = [f"The role that read {address.name} could also change data there. One that can only read is safer"] if t.writes else []
    return about | {"direct": False, "read": read, "notes": could + about["notes"]}
