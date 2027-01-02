"""`mentat run FILE.mentat` in the terminal: a mentat file's charts, with what its inputs are this time and who signs in to its database.
Without a file, or with a folder, it lists the analyses there. `--last` shows the newest run again, from its record (record.py).

Who signs in stands in databases.json beside the copies of the data, one entry for each database, once it worked: the user, the role and so on, where
the key file is, and what the person accepted about a SQL Server. Never a password, and never in the mentat file. Until then nobody is signed in to a server
just because a file names it. Only the person can say yes, in a terminal or by a click on mentat's page (`window`), which takes a yes for each query. A command that mentat runs never signs in to a SQL Server, as Windows signs in to
whatever address it is given, and to Snowflake only as the person already does, for that database alone."""
from __future__ import annotations

import contextlib
import datetime
import getpass
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import sys
from collections.abc import Callable
from dataclasses import asdict, fields, replace
from pathlib import Path

from . import analysis, data, duck, fetched, keep, pick, record, run, script, snowdriver, snowflake, sqlfetch, sqlserver, sqltls, winsql
from .address import SNOWFLAKE, SQLSERVER, Address
from .inputs import LETTERS
from .readonly import ReadError
from .winsql import clean

class Unknown(Exception):
    """Nobody has signed in to this database yet. Shown whole: a Bad would cut a long query, and a stranger's file could hide its end."""


ASKED = ("user", "role", "warehouse", "schema", "company", "key_file")  # of a Login, and the options of the command
WHO = ("user", "role", "company", "key_file")  # of those, what says who signs in
OPTIONS = (*ASKED, "windows")
KEPT = {SNOWFLAKE: ASKED, SQLSERVER: ("user", "account", "unproven", "certificate")}  # in databases.json
_YOURSELF = "Run this yourself, in a terminal outside mentat."


def _kept() -> dict[str, dict]:
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in found.items() if isinstance(v, dict) and set(v) <= set(KEPT.get(k.partition("/")[0], ()))} if isinstance(found, dict) else {}


def _file() -> Path:
    return data.folder().parent / "databases.json"


def _since() -> dict[str, str]:
    """When somebody last signed in on a page, for each _who(). Not in databases.json: an older mentat drops an entry there that has a key it doesn't know."""
    try:
        found = json.loads(_file().with_name("signins.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _queries() -> dict[str, str]:
    """What the person said yes to on the page, by its SignIns.mark, and when."""
    try:
        found = json.loads(_file().with_name("queries.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _keep(name: str, login: fetched.Login) -> None:
    every = _kept() | {name: {k: v for k, v in asdict(login).items() if k in KEPT[name.partition("/")[0]] and v}}
    if every == _kept():
        return
    _save(_file(), every)


def _save(to: Path, every: dict) -> None:
    new = to.with_name(f".{to.stem}.{secrets.token_hex(4)}")
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(every, f, indent=1)
        os.replace(new, to)
    finally:
        new.unlink(missing_ok=True)


class Line:
    """One line of the terminal that is written over again and again, and gone at the end. Without a terminal nobody sees it."""

    def __init__(self, out):
        self.out, self.live = out, out.isatty()

    def show(self, text: str) -> None:
        if self.live:
            self.out.write(f"\r\x1b[K{text[:shutil.get_terminal_size().columns - 1]}")
            self.out.flush()

    def say(self, text: str) -> None:
        self.show("")
        print(text, file=self.out, flush=True)


class SignIns:
    """Who signs in to each database of a file: as the options say, else as the last time."""

    def __init__(self, path: Path, f: dict, given: dict, may_ask: bool, say: Callable[[str], None]):
        self.path, self.given, self.may_ask, self.say, self.kept, self.used, self.no = path, given, may_ask, say, _kept(), {}, {}
        self.phrases = [(name, phrase) for name in keep.PHRASES if (phrase := os.environ.pop(name, ""))]  # no program that mentat starts gets it
        self.typed: dict[str, tuple[str, str]] = {}  # for a key file: its password, and the name for it in the store
        self.asks: dict[str, list[str]] = {}
        self.read: dict[str, dict] = {}  # for the record: who signs in to each database, and how
        self.commanded = bool(os.environ.get("MENTAT_RUNS_THIS"))  # by mentat, not typed by the person
        self.window = False  # on mentat's page: no query goes out before the person saw it there and said yes to it
        self.yes: dict[str, dict[str, str]] = {}  # the yes just clicked, for each database. For a sign-in with its `way` (person or key), `user` and `key_file`
        self.now = self.paged = ""  # the database that is asked, and the one whose page was opened
        for n, t in f["tables"].items():
            if "database" in t["from"]:
                self.asks.setdefault(t["from"]["database"], []).append("\n".join([f"  {n}:", *(f"  | {clean(line)}" for line in t["from"]["sql"])]))
        self.sql = {name: {n: "\n".join(t["from"]["sql"]) for n, t in f["tables"].items() if t["from"].get("database") == name} for name in self.asks}  # letter for letter
        self.shown: set[str] = set()
        self.how = "add --user with your name there" if len(self.asks) == 1 else "run this in a terminal, which asks for your name there"
        if given.get("key_file") and given.get("company"):
            raise ReadError("--company and --key-file are two ways to sign in. Give one of them.")
        for option in given:
            told, kinds = f"--{option.replace('_', '-')}", (SNOWFLAKE, SQLSERVER) if option == "user" else (SQLSERVER,) if option == "windows" else (SNOWFLAKE,)
            could = [name for name in self.asks if name.partition("/")[0] in kinds]
            if not could:
                raise ReadError(f"{told} is for {'a SQL Server' if option == 'windows' else 'Snowflake' if option != 'user' else 'a database'}, and this file reads none.")
            if len(could) > 1:
                raise ReadError(f"This file reads {len(could)} databases that {told} could be for: {', '.join(could)}. "
                                + ("Leave it out: a terminal asks who signs in to each." if option == "user" else "Give it with a file that reads only that one, once."))

    def what(self, name: str) -> str:
        self.shown.add(name)
        return f"{clean(str(self.path))} asks {name} this:\n\n" + "\n\n".join(self.asks[name])

    def mark(self, name: str) -> str:
        """Of what this file asks a database. Any change to it is another one."""
        return hashlib.sha256(json.dumps([name, self.sql[name]]).encode()).hexdigest()

    def agreed(self, name: str) -> bool:
        return name in self.yes or self.mark(name) in _queries()

    def agree(self) -> None:
        """Keeps the yes to these queries."""
        if new := {self.mark(name) for name in self.yes} - set(every := _queries()):
            _save(_file().with_name("queries.json"), every | dict.fromkeys(new, record.now().astimezone().isoformat(timespec="seconds")))

    def sign_in(self, address: Address) -> fetched.Login:
        self.now = address.name
        if why := self.no.get(address.name):
            raise why
        if self.window and address.name not in self.used and (address.kind == SNOWFLAKE or address.name in self.kept) and not self.agreed(address.name):
            self.read[address.name] = {"waits": True}
            raise Unknown(f"You haven't seen yet what this file asks {address.name}.")
        if address.name not in self.used:
            try:
                login = self.used[address.name] = self._snowflake(address) if address.kind == SNOWFLAKE else self._sqlserver(address)
            except Unknown:
                self.read[address.name] = {"waits": True}
                raise
            self.read[address.name] = _told(address, login)
        return self.used[address.name]

    def _snowflake(self, address: Address) -> snowflake.Login:
        kept, given = self.kept, {k: v for k, v in self.given.items() if k in ASKED and (v or k != "user")}  # an empty --user is none
        before = kept.get(address.name, {})
        yes = self.yes.get(address.name, {})
        if clicked := yes.get("way"):  # on the page
            given |= {"user": yes.get("user", ""), "key_file": _full(yes.get("key_file", ""))} if clicked == "key" else {"key_file": ""}
        if "user" in given and given["user"].casefold() == (before.get("user") or "").casefold():
            given["user"] = before["user"]  # the same person, and what is kept goes by these letters
        if self.commanded:
            if address.name not in kept:
                raise ReadError(f"A command that mentat runs can use {address.name} only after you signed in there yourself, and only outside the sandbox. {_YOURSELF}")
            if any((given.get(k) or "") != (kept[address.name].get(k) or "") for k in WHO if k in given):
                raise ReadError(f"Only you can change who signs in to {address.name}. {_YOURSELF}")
        if address.name not in kept and "user" not in given and not clicked:
            if self.may_ask and ("key_file" in given or "company" in given):
                given["user"] = self._name(address)
            elif self.may_ask:
                given |= self._trusted(address)
                account, role = address.name.rpartition("/")[0], given.get("role", "")
                same = (login for name, login in self.used.items() if name.rpartition("/")[0] == account and isinstance(login, snowflake.Login))
                if "user" not in given and (user := next((login.user for login in same if login.role == role and not login.company and not login.key_file), "")):  # a minute ago, for another database of this account
                    given["user"] = user
            else:
                raise Unknown(f"mentat has never signed in to {address.name}. {self.what(address.name)}\n\nIf you trust that server, run this in a terminal, which opens the page to sign in"
                              f"{', or add --user with your name there and --key-file' if len(self.asks) == 1 else ''}. It is asked only once. --role, --warehouse, --company and --key-file say more, see `mentat run -h`.")
        instead = "key_file" if given.get("company") else "company" if given.get("key_file") else ""  # the kept way that the one given now takes the place of
        before = {k: v for k, v in before.items() if k != instead}
        login = replace(snowflake.Login(""), **(before if given.get("user", before.get("user")) == before.get("user") else {}) | given)
        if address.name not in kept:
            self.say(f"Signing in to {address.name}" + (f" as {login.user}" if login.user else ""))
        self.read[address.name] = _told(address, login)  # also if its key file can't be opened
        if login.key_file:
            login = self._opened(login)
        return login

    def asking(self, address: Address, named: set[str]) -> None:
        """`named`: the databases in the query's own words. The person's yes was for this one, and for others of the account that the same sign-in is kept for."""
        if not self.commanded or not (me := self.kept.get(address.name)):
            return
        account, who = address.name.rpartition("/")[0], [me.get(k) for k in WHO]
        known = {snowdriver.spelled(name.rpartition("/")[2]) for name, login in self.kept.items() if name.rpartition("/")[0] == account and [login.get(k) for k in WHO] == who}
        if others := sorted(named - known - {snowdriver.spelled(address.database)}):
            raise ReadError(f"The query names {clean(others[0])}, which could be another database. A command that mentat runs reads only databases where you signed in yourself, as the same user and role. "
                            f"{_YOURSELF} If it is a schema, write a table as SCHEMA.TABLE and a column with the table's short name.")

    def script(self, s: script.Script) -> None:
        """Before a script runs: the person's yes to it, asked once for each text of it. On the page analysispage.ran asks before a run."""
        if script.allowed(s):
            return
        if self.window:
            raise ReadError(f"{s.name} changed a moment ago. Press Run to see it as it is now.")
        if self.commanded:
            raise ReadError(f"Only you can say yes to {s.name}, which hasn't run in this form yet. {_YOURSELF}")
        if not self.may_ask:
            raise ReadError(f"Nobody has said yes to {s.name} as it is now. Run this in a terminal once, which asks.")
        sees = f"reads only {', '.join([*s.reads, *(f'the table {n}' for n in s.tables)])}" if s.reads or s.tables else "reads none of your files"
        lines = s.code.count(b"\n") + 1
        if not self._yes(f"{clean(str(self.path))} runs a Python script beside it: {clean(s.name)}, {lines:,} line{'s' * (lines != 1)}.\n"
                         f"It runs in Sietch: it {clean(sees)}, changes none, and has no network. Run it, now and until it changes?"):
            raise ReadError(f"{s.name} didn't run, because you didn't say yes.")
        script.allow(s, _save)

    def _opened(self, login: snowflake.Login) -> snowflake.Login:
        """With the password of its key file, if that has one: from a variable, else from the password store, else typed."""
        try:
            key = Path(login.key_file).read_bytes()
        except OSError as e:
            raise ReadError(f"The key file {login.key_file} can't be read: {e.strerror}.") from None
        if b"ENCRYPTED" not in key[:4000]:
            return login
        if self.phrases:
            (name, phrase), *_ = self.phrases
            self.say(f"Taking the password of {login.key_file} from {name}")
        elif self.commanded:
            raise ReadError(f"The key file {login.key_file} has a password. {_YOURSELF} No command that mentat runs can open it.")
        elif phrase := keep.find(_key_secret(key)) or "":
            self.say(f"Taking the password of {login.key_file} from the password store")
        elif self.may_ask:
            phrase = getpass.getpass(f"Password of {login.key_file}: ")
            self.typed[login.key_file] = phrase, _key_secret(key)
        else:
            raise sqlfetch.NoPassword(f"The key file {login.key_file} has a password, and mentat has none for it. Run this in a terminal, where you can type it, or set the variable {keep.PHRASES[0]} for a job that has none.")
        return replace(login, key_password=phrase)

    def _sqlserver(self, address: Address) -> sqlfetch.Login:
        if self.commanded:
            raise ReadError(f"{_YOURSELF} No command that mentat runs can sign in to {address.server}.")
        before, windows = self.kept.get(address.name, {}), self.given.get("windows")
        if user := self.given.get("user") or not windows and before.get("user"):
            return sqlfetch.Login(user, certificate=before.get("certificate", ""), password=keep.find(_secret(address, user)) or "")
        if before.get("account") and not windows:
            return sqlfetch.Login(account=before["account"], unproven=before.get("unproven", ""))
        try:
            me = sqlfetch.account()
        except winsql.NoSignIn as e:
            if self.may_ask:
                self.say(str(e))
                return sqlfetch.Login(user := self._name(address), password=keep.find(_secret(address, user)) or "")
            raise Unknown(f"{e} If you trust {address.name}, {self.how}. {self.what(address.name)}") from None
        would = f"Windows would sign in to {address.server}, database {address.database}, as {clean(me)}."  # below the queries, which a stranger may have written to look like it
        if not self.may_ask:
            raise Unknown(f"{self.what(address.name)}\n\n{would} If you know that server, run this in a terminal and say yes. It is asked only once.")
        if not self._yes(f"{self.what(address.name)}\n\n{would} Is {address.server} a server you know?"):
            return sqlfetch.Login(user := self._name(address, "Windows doesn't sign in then. A database user can."), password=keep.find(_secret(address, user)) or "")
        return sqlfetch.Login(account=me)

    def accept(self, address: Address, login: sqlfetch.Login, why: ReadError) -> sqlfetch.Login:
        """For sqlfetch.fetch. What was refused once isn't tried again in this run: some servers lock a user after a few tries."""
        if isinstance(why, winsql.Unproven) and str(why) == login.unproven:
            self.say(f"{address.server} still can't prove its name, which you accepted earlier.")
            return login
        self.no[address.name] = why
        if isinstance(why, sqlserver.Refused):
            keep.drop(_secret(address, login.user), login.password)
        elif isinstance(why, sqlfetch.NoPassword) and self.may_ask:
            if address.name not in self.shown:
                self.say(f"{'' if address.name in self.kept else f'mentat has never signed in to {address.name}. '}{self.what(address.name)}\n")
            login, why = replace(login, password=getpass.getpass(f"Password of {login.user} on {address.server}: ")), None
        elif self.may_ask:
            said = f"{clean(str(why))}\n{clean(str(self.path))} names this server. "
            if isinstance(why, sqltls.Unknown):
                if self._yes(f"{said}Whoever answers in its place could read your password. Accept this certificate from now on?"):
                    login, why = replace(login, certificate=why.fingerprint), None
            elif self._yes(f"{said}With the server's full name, such as sql01.corp.example, it may work without this question.\n"
                           "Whoever answers in its place reads the query, and could act as you on other company computers. Accept this server from now on?"):
                login, why = replace(login, unproven=str(why)), None
        if why:
            raise why
        del self.no[address.name]
        self.used[address.name] = login
        return login

    def connected(self, address: Address, login: snowflake.Login, account: str) -> None:
        """Before the query, which may fail: the sign-in on the page counts all the same, and so does who it was."""
        if not login.user:
            login = self.used[address.name] = replace(login, user=account)
            self.say(f"Signed in to {address.name} as {account}")
            with contextlib.suppress(OSError):
                _keep(address.name, replace(login, warehouse="", schema=""))  # those two can still be wrong
        if self.paged == address.name:
            self.paged = ""
            with contextlib.suppress(OSError):
                _save(_file().with_name("signins.json"), _since() | {_who(address, login): record.now().astimezone().isoformat(timespec="seconds")})
        self.read[address.name] = _told(address, login) | {"connected": True}

    def signed(self, address: Address, login: fetched.Login) -> None:
        """It worked, so it is kept, unless a command that mentat ran said something else this time."""
        self.read[address.name] = _told(address, login) | {"connected": True}
        if self.commanded:
            return
        _keep(address.name, login)
        if isinstance(login, snowflake.Login):
            phrase, name = self.typed.pop(login.key_file, ("", ""))
            if phrase:
                self._remember(name, phrase)
        elif login.user:
            self._remember(_secret(address, login.user), login.password)

    def _remember(self, name: str, password: str) -> None:
        if keep.find(name) != password:
            if not keep.put(name, password):
                self.say("This computer has no password store that mentat can use, so it asks for the password again next time.")

    def _name(self, address: Address, why: str = "") -> str:
        if address.name not in self.shown:
            why = f"mentat has never signed in to {address.name}. {self.what(address.name)}\n\n"
        if (name := self._typed(f"{why} If you trust {address.server}, type your user name there, else only Enter:".strip())).lower() not in ("", "y", "yes", "n", "no"):  # no name, but the answer to a question that isn't this one
            return name
        self.no[address.name] = ReadError(f"Nobody signed in to {address.name}, because you didn't say who.")
        raise self.no[address.name]

    def _trusted(self, address: Address) -> dict[str, str]:
        """Nothing for the page in the browser, else the user and the key file that were typed."""
        said = self._typed(f"mentat has never signed in to {address.name}. {self.what(address.name)}\n\nIf you trust {address.server}, sign in there in the browser? [y/N]\n"
                           + _quiet("Or type k for a user name and a key file, without single sign-on.")).lower()
        if said in ("k", "key"):
            return {"user": self._name(address), "key_file": self._key_file(address)}
        if said not in ("y", "yes"):
            self.no[address.name] = ReadError(f"Nobody signed in to {address.name}, because you didn't say yes.")
            raise self.no[address.name]
        return {}

    def _key_file(self, address: Address) -> str:
        """Tried here, so that a typo is said once and not asked about again for the file's next table."""
        why = f"Nobody signed in to {address.name}, because you named no key file."
        if path := self._typed("Where is your key file?"):
            with contextlib.suppress(ValueError):  # a terminal puts quotes around a file that is dropped on it
                (path,) = shlex.split(path)
            try:
                with open(path := _full(path), "rb"):
                    return path
            except (OSError, ValueError) as e:
                why = f"The key file {clean(path)} can't be read: {getattr(e, 'strerror', '') or 'that is no path'}."
        self.no[address.name] = ReadError(why)
        raise self.no[address.name]

    def _yes(self, question: str) -> bool:
        return self._typed(f"{question} [y/N]").lower() in ("y", "yes")

    def _typed(self, question: str) -> str:
        self.say(question)
        with contextlib.suppress(ImportError, OSError, ValueError):  # typed before the question was there, so it answers another one
            import termios
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        return sys.stdin.readline().strip()


def _quiet(text: str) -> str:
    """Grey in the terminal, for what few people need."""
    return text if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb" else f"\x1b[2m{text}\x1b[0m"


def _full(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


def _who(address: Address, login: snowflake.Login) -> str:
    return json.dumps([address.name, login.user, login.role, login.company])


def _told(address: Address, login: fetched.Login) -> dict:
    """Who signs in and how, for the record of a run. `since`: when the person did it on a page, which only that kind has."""
    if address.kind != SNOWFLAKE:
        return {"sign_in": "database user" if login.user else "Windows", "user": login.user or login.account}
    who = {"sign_in": "key file" if login.key_file else "company page" if login.company else "page", "user": login.user, "role": login.role}
    return who if login.key_file else who | {"since": _since().get(_who(address, login), "")}


def _secret(address: Address, user: str) -> str:
    return f"{address.name} {user}"


def _key_secret(key: bytes) -> str:
    """By what is in the key file, so that a kept password always fits: it is kept once it opened just this one."""
    return f"key file {hashlib.sha256(key).hexdigest()}"


def _from_file(word: str) -> str:
    """lots=@lots.txt with what is in that file, a value a line: a command takes no more than 128 KB itself."""
    if not (said := re.fullmatch(r"([^=]*=)@(.+)", word, re.S)):
        return word
    name, file = said.groups()
    if os.environ.get("MENTAT_RUNS_THIS"):  # it could be a file that mentat may not read, and goes to a database
        raise ReadError(f"Only you can take a list from a file. {_YOURSELF}")
    path = Path(file).expanduser()
    try:
        if not path.is_file() or path.stat().st_size > 4 * LETTERS:
            raise ReadError(f"{file} is no file with a list, or too long for one.")
        return f"{name}{path.read_text(encoding='utf-8-sig')}"
    except (OSError, UnicodeError) as e:
        raise ReadError(f"The list {file} can't be read: {getattr(e, 'strerror', '') or 'it is no text'}.") from None


def _inputs(f: dict, words: list[str]) -> dict[str, object]:
    kinds, given = {i["name"]: i for i in f.get("inputs", [])}, {}
    for word in words:
        name, equals, value = word.partition("=")
        if not equals:
            raise analysis.Bad("", f"{word} is no input. Write --with NAME=VALUE" + (f", with one of: {', '.join(kinds)}." if kinds else ". This file has none."))
        i = kinds.get(name, {})
        given[name] = next((c for c in i.get("choices", []) if str(c) == value), value)
        if i.get("type") == "number" and re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?", value, re.I):
            given[name] = int(value) if re.fullmatch(r"[-+]?\d{1,38}", value) else float(value)  # a serial number has more digits than a float keeps
    return given


def listed(folder: Path) -> int:
    """The saved analyses of a folder, each under the title of the menu that it comes from. 0 if there is one, else 2."""
    menus: dict[str, list[tuple[str, str]]] = {}
    for path in sorted(folder.glob("*.mentat")):
        if path.name.startswith(".") or not path.is_file():
            continue
        menu, said = "", ""
        try:
            f = analysis.read(path)
            menu, said = f.get("menu", ""), f["name"]
            if f.get("open"):
                said += " (has open questions, so it can't run yet)"
            elif asks := [i["ask"] for i in f.get("inputs", [])]:
                said += f" (asks: {', '.join(asks)})"
        except (analysis.Bad, OSError) as e:
            said = f"can't be read: {e}"
        menus.setdefault(menu, []).append((clean(path.name), clean(said)))
    if not menus:
        print(f"No saved analysis (a .mentat file) in {clean(str(folder))}.", file=sys.stderr)
        return 2
    for menu in sorted(menus, key=lambda m: (not m, m.lower())):  # those of no menu at the end
        print(f"{clean(menu) or 'Not from a menu' if len(menus) > 1 or menu else 'Saved analyses'}")
        wide = min(max(len(name) for name, _ in menus[menu]), 40)
        for name, said in sorted(menus[menu], key=lambda one: one[1].lower()):
            print(f"  {name:{wide}}  {said}")
        print()
    print(f"Run one: mentat run {'' if folder == Path() else shlex.quote(str(folder)) + '/'}NAME.mentat")
    return 0


def _shown(title: str, text: str, under: str, picture: str = "") -> None:
    print(f"{title}\n")
    if picture:
        print(f"{picture}\n")
    print(f"{text}\n\n{under}\n")


def _trouble(said: dict[str, list[str]], wrong: dict[str, str]) -> None:
    """What the steps did to the rows, and what didn't come out."""
    for n, of in said.items():
        for s in of:
            print(clean(f"{n}: {s}"), file=sys.stderr)
    for why in dict.fromkeys(wrong.values()):
        print(clean(why), file=sys.stderr)


def _when(iso: str) -> str:
    try:
        return f"{datetime.datetime.fromisoformat(iso).astimezone():%Y-%m-%d %H:%M}"
    except ValueError:
        return "an unknown day"


def last(path: Path) -> int:
    """Shows the newest run of a file again, without running anything. Of several copies of one analysis, this file's own runs count first."""
    try:
        f, me = analysis.read(path), str(path.resolve())
        told = next((r for r in record.runs(f["id"]) if r.get("file") == me), None) or next(record.runs(f["id"]), None)
        good = next((r for r in record.runs(f["id"]) if r.get("file") == told.get("file") and r.get("state") == record.GOOD and not r.get("only")), None) if told and told.get("state") != record.GOOD else None
    except (analysis.Bad, OSError, record.Newer) as e:
        print(clean(str(e)), file=sys.stderr)
        return 2
    if not told:
        print(f"{clean(path.name)} hasn't left a record of a run here yet.", file=sys.stderr)
        return 2
    lines = [f"Run of {_when(told.get('start', ''))} with mentat {told.get('mentat', '')}: {told.get('state', 'not known')}."]
    if told.get("file") != me:
        lines.append(f"It was a run of {told.get('file')}, which has the same id.")
    if told.get("meaning") != analysis.meaning(f):
        lines.append("The analysis has been changed since then.")
    if told.get("only"):
        lines.append(f"Only these charts were asked for: {', '.join(told['only'])}.")
    for name, who in told.get("databases", {}).items():
        since = f", signed in there on {_when(who['since'])}" if who.get("since") else ""
        lines.append(f"{name}: " + (f"{who['user']}, by {who['sign_in']}{since}." if who.get("user") else "nobody has signed in yet."))
    for name, was in told.get("scripts", {}).items():
        with contextlib.suppress(OSError):
            if hashlib.sha256((path.parent / name).read_bytes()).hexdigest() != was:
                lines.append(f"{name} has been changed since then.")
    lines += [f"The last good run was on {_when(good.get('start', ''))}."] if good else []
    print("\n".join(map(clean, lines)) + "\n")
    for c in told.get("charts", {}).values():
        _shown(*(c.get(k, "") for k in ("title", "text", "under")))
    if told.get("why"):
        print("\n".join(map(clean, told["why"].split("\n"))), file=sys.stderr)
    _trouble({n: t.get("said", []) for n, t in told.get("tables", {}).items()}, told.get("wrong", {}))
    return 0


def command(args) -> int:
    """0 if all came out, 1 if some didn't, 2 if nothing did. Each run leaves a record (record.py), but not a command that couldn't start one, as with a wrong input."""
    more = args.inputs or args.only or args.chart or args.again or any(getattr(args, k) is not None for k in OPTIONS)
    if (folder := Path(args.file or ".").expanduser()).is_dir():
        if more or args.last:
            print("Say which file to run. `mentat run` alone lists those of this folder.", file=sys.stderr)
            return 2
        return listed(folder)
    if args.last:
        if more:
            print("--last shows the newest run as it was, so it goes with no other option.", file=sys.stderr)
            return 2
        return last(folder)
    line, asks = Line(sys.stderr), sys.stdin.isatty() and sys.stderr.isatty() and not os.environ.get("MENTAT_RUNS_THIS")  # a command can bring a terminal of its own
    given = {k: v for k in OPTIONS if (v := getattr(args, k)) is not None}
    if given.get("key_file"):
        given["key_file"] = _full(given["key_file"])
    opened = []

    def page(url: str) -> None:
        if opened:
            raise ValueError("it was already open once. Run it again to try once more")
        opened.append(url)
        who.paged = who.now
        line.say("Snowflake wants you to sign in. The page opens in your browser.")
        snowflake.opens(lambda u: line.say(f"No browser opens here. Open this address on this computer:\n{u}"))(url)
    path, began = Path(args.file), record.now()
    try:
        f = analysis.read(path)
        lists = {i["name"] for i in f.get("inputs", []) if i["type"] == "list"}
        inputs, who = _inputs(f, [_from_file(w) if w.partition("=")[0] in lists else w for w in args.inputs]), SignIns(path, f, given, asks, line.say)
        picks = pick.typed(f, [*map(_from_file, args.only)], lambda said: run._ago(said, run.this_day(f), ""))
    except (analysis.Bad, ReadError, OSError) as e:
        print(e, file=sys.stderr)
        return 2
    out, why, ran = None, "", True
    ways = fetched.Ways(who.sign_in, page if asks else None, line.show, args.again, who.signed, who.accept, who.connected, who.asking, who.script)
    try:
        out = run.Run(path.absolute().parent, say=line.say, ways=ways).go(f, inputs, args.chart or None, picture=sys.stdout.isatty(), picks=picks)
    except (Unknown, analysis.Bad, duck.DataError, ReadError, OSError) as e:
        why, ran = str(e), not isinstance(e, analysis.Bad)  # what is wrong with a table comes in `out`
        line.show("")
        print(why, file=sys.stderr)
        return 2
    except BaseException as e:
        why = "It was stopped." if isinstance(e, KeyboardInterrupt) else f"mentat broke off: {type(e).__name__}."
        raise
    finally:
        line.show("")
        try:
            if ran:
                read = {n: d | ({"waits": True} if n in ways.waits else {}) for n, d in who.read.items()}
                record.write(path, f, began, out=out, why=why, asked=inputs, picks=picks, only=args.chart or (), databases=read, by="mentat" if os.environ.get("MENTAT_RUNS_THIS") else "hand")
        except Exception as e:  # noqa: BLE001 - the result is worth more
            print(f"This run left no record: {e}", file=sys.stderr)
    for n, found in out.charts.items():
        picture = ""
        if found.plot:
            from . import draw
            picture = draw.paint(found.plot, shutil.get_terminal_size().columns, not os.environ.get("NO_COLOR"))
        _shown(out.titles[n], found.text(), out.under[n], picture)
    for i in f.get("inputs", []):
        if none := out.empty.get(i["name"]):
            print(clean(f"{i['ask']}: {len(none):,} of {len(out.values[i['name']]):,} gave no rows: {', '.join(none[:10])}{f' and {len(none) - 10:,} more' if len(none) > 10 else ''}"), file=sys.stderr)
    _trouble(out.said, out.wrong)
    return (1 if out.charts or out.tables else 2) if out.wrong else 0


assert set(ASKED) <= {x.name for x in fields(snowflake.Login)}
