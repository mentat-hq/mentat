"""Rows from Snowflake into a Parquet file, by one SELECT. The rules are those of sqlserver.py: mentat asks itself, beside the sandbox (sietch.py),
no script sees the sign-in, and `Table.writes` says when the role could change something.

Three ways to sign in. In the browser on Snowflake's own page, or on the company's (`company`), which needs a setting of the account to be remembered.
Or with a key file. A page opens only if the caller gives `page`, at most once per call, and never by itself again: whoever calls passes it only right
after the person asked for it. What the browser sign-in leaves is kept by keep.py, not in the driver's own file.

The driver is Snowflake's own for Python, no ODBC, and runs as a program of its own (snowdriver.py). That one stays signed in until mentat ends or
four hours pass without a query, so that a company whose sign-ins aren't remembered asks once, not for each query. It takes one query at a time.

On Snowflake's own page nobody has to know a user name: whoever signs in is the user, `Table.account` says who, and from then on it has to be the same person.
mentat asks for a sign-in that lasts there, which an account gives for 90 days unless it was set otherwise.

The driver is a few pinned packages, each checked against its sha256 in snowflake.lock.
They are fetched with uv the first time somebody asks Snowflake, about 85 MB (250 MB on disk), into ~/.local/share/mentat/engine/snowflake/, apart from
mentat's own packages. A computer without internet gets that folder copied over.
To move to newer ones, write the lines `snowflake-connector-python` and `pyarrow` into a file and run
`uv pip compile FILE --universal --python-version 3.14 --generate-hashes --no-header --no-annotate -o src/mentat/erg/snowflake.lock`, then the tests."""
from __future__ import annotations

import atexit
import contextlib
import errno
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import engine, enginebuild, release, starter
from . import duck, keep, snowdriver
from .address import SNOWFLAKE, Address, without_password
from .readonly import Answered, ReadError
from .snowonly import bind
from .sqlserver import TIMEOUT, Said, Table, beside, checked, too_long

_PACKAGES = Path(__file__).with_name("snowflake.lock")
_HELPER = Path(__file__).with_name("snowdriver.py")
ANSWERS, SIGN_IN, STOPS = 40, 180, 5  # seconds for Snowflake to answer, with a slow password store, for the person to sign in on the page, and for a query to stop
ARRIVES = 60 + ANSWERS  # seconds from the page to a session: snowdriver.py asks for the tokens twice, 30 s each
DOWNLOADS, MEMORY, PIECE = 8, 96, 48  # pieces fetched at once, up to 10 (on a real account 8 beat 4 and 10), and megabytes: of those together, and of one unpacked (Snowflake's least)
# On a real account: at most 375 MB for 20 million rows. Snowflake sends 5,000 columns 3 to 29 rows at a time, and 40,000 of those rows took about 590 MB:
# Parquet keeps a list of every piece of every column until the file ends, 4 MB for each 48 MB of rows
_ENDED = {390104, 390110, 390111, 390112, 390114, 390195}  # Snowflake's numbers for a sign-in that is over
_STARTS = "import sys; sys.path.insert(0, sys.argv[1]); import pyarrow.parquet, snowflake.connector"


@dataclass(frozen=True)
class Login:
    user: str  # "": whoever signs in on Snowflake's own page
    role: str = ""  # "": the user's usual one. Never the others beside it
    warehouse: str = ""  # "": the user's usual one. Who has none gets the one used before
    schema: str = ""  # "": the database's PUBLIC
    company: bool = False
    key_file: str = ""
    key_password: str = field(default="", repr=False)


class PageNeeded(ReadError):
    """No sign-in is remembered, or it no longer counts. The person can sign in on a page: call again with `page`."""


class _Over(Exception):
    """This sign-in has ended, or another chat has a newer one. Once more, from the start."""


def folder() -> Path:
    """Where the driver belongs, there or not: one for each set of packages and each version of Python."""
    pinned = _PACKAGES.read_bytes()
    version = re.search(rb"connector-python==([\d.]+)", pinned)[1].decode()
    return engine.DIR / "snowflake" / f"{version}-{hashlib.sha256(pinned).hexdigest()[:8]}-{sys.implementation.cache_tag}"


def install(say: Callable[[str], None] = lambda text: None) -> None:
    """Put the pinned packages in their folder, unless they are there. Two chats at once fetch them once."""
    if folder().is_dir():
        return
    with engine._lock("snowflake.lock"):
        if folder().is_dir():
            return
        if not (uv := release.uv()):
            raise ReadError(f"Snowflake's driver needs uv to be fetched, and uv isn't on this computer. {enginebuild.copy_it(folder())}.")
        say("Getting Snowflake's driver, once (85 MB)")
        home = folder().parent
        home.mkdir(parents=True, exist_ok=True)
        with duck.scratch(home) as tmp:
            new = Path(tmp, "new")
            # OWN_COPY: files shared with uv's cache or a project's venv could be changed from there
            try:
                _run("couldn't be fetched", uv, "pip", "install", "--quiet", *release.OWN_COPY, "--target", new, "--python", sys.executable, "--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", _PACKAGES)
            except ReadError as e:
                raise ReadError(f"{e}{'' if str(e).endswith('.') else '.'} {enginebuild.copy_it(folder())}.") from None
            _run("doesn't run on this computer", sys.executable, "-I", "-S", "-c", _STARTS, new)
            for old in home.glob("[0-9]*-*"):  # also of an older Python, 250 MB
                shutil.rmtree(old, ignore_errors=True)
            new.rename(folder())


def _run(what: str, *command: str | Path) -> None:
    """Away from the project's folder, whose uv.toml could name another source."""
    try:
        done = subprocess.run(command, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, check=False, text=True, errors="replace", timeout=duck.TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        why = "it took too long" if isinstance(e, subprocess.TimeoutExpired) else str(e)
    else:
        if not done.returncode:
            return
        why = " ".join(without_password(re.sub(r"//[^/\s]*@", "//", done.stderr))[0].split())[-300:]  # it names the address of the source, which can hold a password
    raise ReadError(f"Snowflake's driver {what}: {why}")


def read(address: Address, login: Login, sql: str, to: Path, *, inputs: Mapping | None = None, page: Callable[[str], None] | None = None, timeout: float = TIMEOUT,
         stopped: Callable[[], bool] = lambda: False, say: Callable[[int, int | None], None] = lambda rows, of: None, hello: Callable[[str], None] = lambda account: None,
         look: bool = False) -> Table:
    """Writes the rows to `to` as Parquet and says what they are and who read them. `to` is there only if all of them came. `inputs`: inputs.py. `look`: only which columns there would be.
    `page` shows the person an address to sign in at, such as `opens` below, and raises ValueError where it can't.
    `hello` gets the user's name once they are signed in. `say` gets 0 and None then, and later the rows that are written and how many there will be."""
    query, values = bind(sql, inputs)
    if address.kind != SNOWFLAKE:
        raise ReadError(f"{address.name} is no Snowflake database.")
    if not login.user and (login.company or login.key_file):
        raise ReadError("Which user name do you have in Snowflake? This way to sign in needs it.")
    install()
    question = {"sql": query, "values": values, "database": address.database, "schema": login.schema, "warehouse": login.warehouse, "timeout": math.ceil(timeout), "downloads": DOWNLOADS, "waiting": MEMORY, "look": look}
    with _lock:
        helper = _helpers.setdefault(_which(address, login), _Helper(address, login))
    while not helper.free.acquire(timeout=0.2):  # another chat's query
        if stopped():
            raise ReadError("stopped")
    part, talk = None, _Talk(address, login, page, say, hello)
    try:
        for last in (False, True):
            part, handle = beside(to)
            try:
                helper.ask(question, handle, talk, timeout, stopped)
                break
            except _Over:
                helper.end()
                if last:
                    raise PageNeeded(f"The sign-in of {login.user or 'the one who signed in'} at Snowflake has ended.") from None
            finally:
                os.close(handle)
        if not look:
            os.replace(part, to)
        return Table(to, talk.columns, talk.rows, talk.database, talk.writes, talk.account, talk.spent, talk.forgets is True)
    except OSError as e:
        failed, kind = f"The rows of {address.host} can't be read: {e.strerror}.", ReadError
    except Said as e:
        failed, kind = _plain(e, address, replace(login, user=login.user or talk.account), talk.signed), Answered if talk.columns and e.number > 0 and e.number != 630 else ReadError
    finally:
        if part:
            part.unlink(missing_ok=True)
        if talk.account and not login.user:  # it stays with this person
            helper.connect["user"] = talk.account
            with _lock:
                if _helpers.get(_which(address, login)) is helper:
                    del _helpers[_which(address, login)]
                here = _helpers.setdefault(_which(address, replace(login, user=talk.account)), helper)
            if here is not helper:  # there was one already
                helper.end()
        helper.free.release()
    raise kind(failed)


def _which(address: Address, login: Login) -> tuple:
    return (address.host.lower(), login.user, login.role, login.company, login.key_file, login.key_password)


def _scope(role: str) -> str:
    """What the sign-in on Snowflake's own page is for: one that lasts, and this role alone. Snowflake takes the role as it is spelled there, in capitals unless it was made in quotes."""
    if not role:
        return "refresh_token"
    if re.fullmatch(r"[A-Za-z_][\w$]*", role, re.ASCII):
        return f"refresh_token session:role:{role.upper()}"
    return f"refresh_token session:role-encoded:{urllib.parse.quote(role[1:-1].replace(chr(34) * 2, chr(34)) if role[0] == role[-1] == chr(34) else role, safe='')}"


def opens(show: Callable[[str], None]) -> Callable[[str], None]:
    """A `page` for `read`: the person's browser, or the address as text for `show` where none opens. It has to be opened on this computer, where the answer
    comes back to. It holds the account and the user name, so it is only for the person to see and never for a log or a saved chat."""
    def page(url: str) -> None:
        try:
            starter.open_link(url)
        except (ValueError, OSError):
            show(url)
    return page


class _Helper:
    """snowdriver.py, signed in as one person with one role at one account."""

    def __init__(self, address: Address, login: Login):
        self.free, self.writing, self.p, self.files, self.signed, self.number = threading.Lock(), threading.Lock(), None, None, False, 0
        self.connect = {"account": address.host, "user": login.user, "secondary_roles": "NONE", "application": "mentat", "login_timeout": ANSWERS + SIGN_IN,
                        "authenticator": "SNOWFLAKE_JWT" if login.key_file else "EXTERNALBROWSER" if login.company else "OAUTH_AUTHORIZATION_CODE",
                        "client_store_temporary_credential": not login.key_file,
                        "session_parameters": {"ABORT_DETACHED_QUERY": True, "MULTI_STATEMENT_COUNT": 1, "CLIENT_TELEMETRY_ENABLED": False, "CLIENT_RESULT_CHUNK_SIZE": PIECE},
                        **({} if login.key_file or login.company else {"oauth_scope": _scope(login.role)}),
                        **{k: v for k, v in (("role", login.role), ("private_key_file", login.key_file), ("private_key_password", login.key_password)) if v}}

    def start(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("SNOWFLAKE_", "SF_"))}  # settings that no one sees here
        env |= {"ARROW_DEFAULT_MEMORY_POOL": "system", "MALLOC_ARENA_MAX": "2"}  # gives back what an earlier query held
        self.files, theirs = socket.socketpair()
        with theirs:  # a session of its own, so that Ctrl+C in the terminal doesn't end the sign-in
            self.p = subprocess.Popen([sys.executable, "-I", "-S", str(_HELPER), str(theirs.fileno())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/",
                                      env=env, encoding="utf-8", pass_fds=[theirs.fileno()], start_new_session=True)
        self.tell({"driver": str(folder()), "connect": self.connect})

    def tell(self, what: dict) -> None:
        with contextlib.suppress(OSError, ValueError, AttributeError), self.writing:  # it has ended: what it said is why
            self.p.stdin.write(json.dumps(what) + "\n")
            self.p.stdin.flush()

    def end(self) -> None:
        """It stops the query, signs off and goes when its input ends."""
        p, self.p, self.signed = self.p, None, False
        if not p:
            return
        with contextlib.suppress(OSError):
            p.stdin.close()
        try:
            p.wait(STOPS + 3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdout.close()
        self.files.close()

    def ask(self, question: dict, handle: int, talk: _Talk, timeout: float, stopped: Callable[[], bool]) -> None:
        """One query. A stop keeps the sign-in, unless the helper doesn't answer to it."""
        if self.p and self.p.poll() is not None:
            self.end()
        if not self.p:
            self.start()
        old, p, done, why = self.signed, self.p, threading.Event(), []
        number = self.number = self.number + 1
        talk.begins()

        def watch() -> None:
            while not done.wait(0.2):
                most, late = (timeout, too_long(timeout)) if talk.database else (SIGN_IN, f"Nobody signed in to {talk.address.host} within {SIGN_IN // 60} minutes." + f" {snowdriver.OFF}" * (not talk.login.company)) if talk.opened else (
                    ARRIVES, f"You signed in, but {talk.address.host} doesn't answer. Try again, or check the VPN.") if talk.came else (
                    ANSWERS, f"{talk.address.host} doesn't answer. Check the VPN or the address.")
                if (now := stopped()) or time.monotonic() - talk.since > most:
                    why.append("stopped" if now else late)
                    self.tell({"stop": number})
                    if not (old or talk.database) or not done.wait(STOPS):
                        p.kill()
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            with contextlib.suppress(OSError):
                socket.send_fds(self.files, [b"f"], [handle])
            self.tell({"number": number, **question})
            for line in p.stdout:
                if (answer := talk.hear(json.loads(line))) is not None:
                    self.tell({"answer": answer})
                if talk.rows is not None:
                    break
            else:
                if old and not talk.database:  # it went by itself since the last query
                    raise _Over
                raise ReadError(f"Snowflake's driver broke off (code {p.wait()}).")
        except json.JSONDecodeError:  # a line cut off by the kill
            raise ReadError(why[0] if why else "Snowflake's driver broke off.") from None
        except Said as e:
            if why:
                raise ReadError(why[0]) from None
            raise (_Over() if old and e.number in _ENDED else e) from None
        except (ReadError, _Over):
            if why:
                raise ReadError(why[0]) from None
            raise
        finally:
            done.set()
            self.signed = self.signed or talk.signed
            if not (self.signed and talk.over) or p.poll() is not None:  # one that is left in the middle of a question would answer the next with it
                self.end()
        if why:
            raise ReadError(why[0])


_helpers: dict[tuple, _Helper] = {}
_lock = threading.Lock()


@atexit.register
def sign_off() -> None:
    """Every sign-in that is still open ends. Nobody waits for it: the helpers sign off by themselves when their input closes."""
    for helper in _helpers.values():
        if helper.p:
            with contextlib.suppress(OSError):
                helper.p.stdin.close()


class _Talk:
    """What the helper says about one call of `read`, and mentat's answers."""

    def __init__(self, address: Address, login: Login, page: Callable[[str], None] | None, say: Callable[[int, int | None], None], hello: Callable[[str], None]):
        self.address, self.login, self.page, self.say, self.hello, self.found, self.dropped = address, login, page, say, hello, {}, {}
        self.asked, self.forgets = False, None  # the person was shown the page, and nothing that came of it lasts
        self.begins()

    def begins(self) -> None:
        self.refused, self.opened, self.came, self.over, self.signed = None, False, False, False, False
        self.since, self.database, self.account, self.columns, self.rows, self.writes, self.spent = time.monotonic(), "", "", {}, None, True, {}

    def hear(self, said: dict):
        """An answer for the helper, or None if it waits for none."""
        self.over, self.signed = said["is"] in ("done", "error"), self.signed or said["is"] in ("who", "in") or said.get("signed", False)
        match said["is"]:
            case "ask":
                return self._ask(said)
            case "in":
                self.since, self.database = time.monotonic(), said["database"]
                self._is(said["account"])
                self.say(0, None)
            case "who":
                self.since, self.opened, self.came = time.monotonic(), False, False
                self._is(said["account"])
            case "came":  # the person has signed in on the page
                self.since, self.came, self.opened = time.monotonic(), True, False
            case "rows":
                self.say(said["rows"], said["of"])
            case "done":
                self.rows, self.writes, self.spent = said["rows"], said["writes"], said["spent"]
            case "error":
                raise self.refused or Said(said["said"], said["number"])
        return None

    def _is(self, account: str) -> None:
        if not self.account:
            self.account = account
            self.hello(account)

    def _ask(self, said: dict):
        start = time.monotonic()
        try:
            return self._answer(said)
        finally:
            self.since += time.monotonic() - start  # a slow password store is not a slow Snowflake

    def _answer(self, said: dict):
        name = f"snowflake {self.address.host.lower()} {said.get('name', '')}"
        match said["what"]:
            case "columns":
                try:
                    self.columns = checked([(name, kind, 0, "") for name, kind in said["columns"]])
                except ReadError as e:
                    self.refused = e
                    return False
            case "find":
                self.found[name] = keep.find(name) or ""
                return self.found[name]
            case "put":
                self.found[name] = said["secret"]
                stays = keep.put(name, said["secret"], brief=name.endswith('"short"]'))
                if self.asked:
                    self.forgets = not stays and self.forgets is not False
            case "drop":
                if secret := self.found.pop(name, ""):
                    self.dropped[name] = secret
                    keep.drop(name, secret)
            case "page":
                return self._page(said["url"])
        return True

    def _page(self, url: str) -> bool:
        if any((new := keep.find(name)) and new != old for name, old in self.dropped.items()):
            self.dropped, self.refused = {}, _Over()  # somebody signed in meanwhile, in another chat or window
            return False
        try:
            if not self.page:
                raise PageNeeded(f"Snowflake wants {self.login.user or 'you'} to sign in in the browser.")
            page, self.page, self.asked = self.page, None, True  # once, whatever happens
            page(url)
            self.since, self.opened = time.monotonic(), True
        except (PageNeeded, ValueError) as e:
            self.refused = e if isinstance(e, PageNeeded) else ReadError(f"The page to sign in to Snowflake can't be opened: {e}.")
            return False
        return True


def _plain(e: Said, address: Address, login: Login, signed: bool) -> str:
    """An error of the server or the driver in words for the person."""
    said = re.sub(r"https?://\S+", "(an address)", " ".join(str(e).split()))
    name = (re.findall(r"'([^']*)'", said) or [""])[0]
    # Not once signed in: an error of a query can repeat any words of it
    key = "" if signed or not login.key_file else said.replace(login.key_file, "")
    if "Insecure file permissions" in key:
        return f"Other users of this computer could change the key file {login.key_file}, so Snowflake's driver doesn't take it. This helps: chmod 600 {shlex.quote(login.key_file)}"
    if re.search(r"load the private key|private_key_file", key):  # it never left this computer
        return (f"The password of the key file {login.key_file} is wrong, or the file is damaged." if re.search(r"passphrase is wrong|no passphrase", key) else
                f"{login.key_file} holds no private key that Snowflake's driver can read. Such a file begins with a line like -----BEGIN PRIVATE KEY-----.")
    return {-errno.ENOSPC: "There is no space left on this computer for the rows.",
            -errno.EDQUOT: "There is no space left on this computer for the rows.",
            snowdriver.OTHER: f"{said} signed in on the page, not {login.user}, so mentat stopped there. If that page signs in somebody else by itself, sign out of Snowflake in the browser first. "
                            f"Is it the same person under a new name? Then add --user {shlex.quote(said)}.",
            snowdriver.FAILED: said,
            390100: f"{address.host} refuses {login.user}.",
            390144: f"{address.host} refuses this key for {login.user}. Check the user name. If it is right, the public half of this key has to be set for it.",
            390189: f"{login.user} may not use the role {login.role}, or it doesn't exist.",
            606: "Snowflake needs a warehouse to run a query, and none is set. Which one may you use?",
            904: f"There is no column {name}." if name else "",
            2003: f"There is no table {name}, or this role may not read it." if name else "",
            2043: f"{login.user} can't open {address.database}{f', its schema {login.schema}' if login.schema else ''}{f' or the warehouse {login.warehouse}' if login.warehouse else ''}: "
                  "it doesn't exist, or this role may not use it.",
            630: "The query took too long, and Snowflake stopped it.",
            }.get(e.number) or f"Snowflake says: {said[:300]}"
