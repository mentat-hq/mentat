"""`mentat run FILE.mentat` in the terminal: a mentat file's charts, with what its inputs are this time and who signs in to its database.
Without a file, or with a folder, it lists the analyses there.

Who signs in stands in databases.json beside the copies of the data, one entry for each database, once it worked: the user, the role and so on, where
the key file is, and what the person accepted about a SQL Server. Never a password, and never in the mentat file. Until then nobody is signed in to a server
just because a file names it. For a SQL Server only the person can say yes, in a terminal, and no command that mentat runs signs in to one: Windows signs in to
whatever address it is given."""
from __future__ import annotations

import getpass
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

from . import analysis, data, duck, fetched, keep, run, snowflake, sqlfetch, sqlserver, sqltls, winsql
from .address import SNOWFLAKE, SQLSERVER, Address
from .readonly import ReadError
from .winsql import clean

class Unknown(Exception):
    """Nobody has signed in to this database yet. Shown whole: a Bad would cut a long query, and a stranger's file could hide its end."""


ASKED = ("user", "role", "warehouse", "schema", "company", "key_file")  # of a Login, and the options of the command
OPTIONS = (*ASKED, "windows")
KEPT = {SNOWFLAKE: ASKED, SQLSERVER: ("user", "account", "unproven", "certificate")}  # in databases.json


def _kept() -> dict[str, dict]:
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in found.items() if isinstance(v, dict) and set(v) <= set(KEPT.get(k.partition("/")[0], ()))} if isinstance(found, dict) else {}


def _file() -> Path:
    return data.folder().parent / "databases.json"


def _keep(name: str, login: fetched.Login) -> None:
    new = _file().with_name(f".databases.{secrets.token_hex(4)}")
    every = _kept() | {name: {k: v for k, v in asdict(login).items() if k in KEPT[name.partition("/")[0]] and v}}
    if every == _kept():
        return
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(every, f, indent=1)
        os.replace(new, _file())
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
        self.asks: dict[str, list[str]] = {}
        for n, t in f["tables"].items():
            if "database" in t["from"]:
                self.asks.setdefault(t["from"]["database"], []).append("\n".join([f"  {n}:", *(f"  | {clean(line)}" for line in t["from"]["sql"])]))
        if given and len(self.asks) > 1:
            raise ReadError(f"This file reads {len(self.asks)} databases: {', '.join(self.asks)}. Sign in to each by a file that reads only that one, then run this one without those options.")

    def what(self, name: str) -> str:
        return f"{clean(str(self.path))} asks {name} this:\n\n" + "\n\n".join(self.asks[name])

    def sign_in(self, address: Address) -> fetched.Login:
        if why := self.no.get(address.name):
            raise why
        if address.name not in self.used:
            self.used[address.name] = self._snowflake(address) if address.kind == SNOWFLAKE else self._sqlserver(address)
        return self.used[address.name]

    def _snowflake(self, address: Address) -> snowflake.Login:
        if self.given.get("windows"):
            raise ReadError(f"--windows is for a SQL Server, and {address.name} is Snowflake.")
        kept, given = self.kept, {k: v for k, v in self.given.items() if k in ASKED}
        if not given and address.name not in kept:
            raise Unknown(f"mentat has never signed in to {address.name}. {self.what(address.name)}\n\nIf you trust that server, add --user with your name there. "
                          "It is asked only once. --role, --warehouse, --company and --key-file say more, see `mentat run -h`.")
        before = kept.get(address.name, {})
        login = replace(snowflake.Login(""), **(before if given.get("user", before.get("user")) == before.get("user") else {}) | given)
        if address.name not in kept:
            self.say(f"Signing in to {address.name} as {login.user}")
        if login.key_file:
            try:
                locked = b"ENCRYPTED" in Path(login.key_file).read_bytes()[:4000]
            except OSError as e:
                raise ReadError(f"The key file {login.key_file} can't be read: {e.strerror}.") from None
            if locked and not self.may_ask:
                raise ReadError(f"The key file {login.key_file} has a password. Run this in a terminal, where you can type it.")
            if locked:
                login = replace(login, key_password=getpass.getpass(f"Password of {login.key_file}: "))
        return login

    def _sqlserver(self, address: Address) -> sqlfetch.Login:
        if os.environ.get("MENTAT_RUNS_THIS"):
            raise ReadError(f"Run this yourself, in a terminal outside mentat. No command that mentat runs can sign in to {address.server}.")
        if odd := [k for k in self.given if k not in ("user", "windows")]:
            raise ReadError(f"--{odd[0].replace('_', '-')} is for Snowflake, and {address.name} is a SQL Server.")
        before, windows = self.kept.get(address.name, {}), self.given.get("windows")
        if user := self.given.get("user") or not windows and before.get("user"):
            return sqlfetch.Login(user, certificate=before.get("certificate", ""), password=keep.find(_secret(address, user)) or "")
        if before.get("account") and not windows:
            return sqlfetch.Login(account=before["account"], unproven=before.get("unproven", ""))
        try:
            me = sqlfetch.account()
        except winsql.NoSignIn as e:
            raise Unknown(f"{e} If you trust {address.name}, add --user with that name. {self.what(address.name)}") from None
        would = f"Windows would sign in to {address.server}, database {address.database}, as {clean(me)}."  # below the queries, which a stranger may have written to look like it
        if not self.may_ask:
            raise Unknown(f"{self.what(address.name)}\n\n{would} If you know that server, run this in a terminal and say yes. It is asked only once.")
        if not self._yes(f"{self.what(address.name)}\n\n{would} Is {address.server} a server you know?"):
            self.no[address.name] = ReadError(f"Windows didn't sign in to {address.server}, because you didn't say yes.")
            raise self.no[address.name]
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

    def signed(self, address: Address, login: fetched.Login) -> None:
        """It worked, so it is kept."""
        _keep(address.name, login)
        if isinstance(login, sqlfetch.Login) and login.user and keep.find(name := _secret(address, login.user)) != login.password:
            keep.put(name, login.password)
            if not keep.lasts():
                self.say("This computer has no password store that mentat can use, so it asks for the password again next time.")

    def _yes(self, question: str) -> bool:
        self.say(f"{question} [y/N]")
        return sys.stdin.readline().strip().lower() in ("y", "yes")


def _secret(address: Address, user: str) -> str:
    return f"{address.name} {user}"


def _inputs(f: dict, words: list[str]) -> dict[str, object]:
    kinds, given = {i["name"]: i for i in f.get("inputs", [])}, {}
    for word in words:
        name, equals, value = word.partition("=")
        if not equals:
            raise analysis.Bad("", f"{word} is no input. Write --with NAME=VALUE" + (f", with one of: {', '.join(kinds)}." if kinds else ". This file has none."))
        i = kinds.get(name, {})
        given[name] = next((c for c in i.get("choices", []) if str(c) == value), value)
        if i.get("type") == "number" and re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?", value, re.I):
            given[name] = float(value)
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


def command(args) -> int:
    """0 if all came out, 1 if some didn't, 2 if nothing did."""
    if (folder := Path(args.file or ".").expanduser()).is_dir():
        if args.inputs or args.chart or args.again or any(getattr(args, k) is not None for k in OPTIONS):
            print("Say which file to run. `mentat run` alone lists those of this folder.", file=sys.stderr)
            return 2
        return listed(folder)
    line, asks = Line(sys.stderr), sys.stdin.isatty() and sys.stderr.isatty()
    given = {k: v for k in OPTIONS if (v := getattr(args, k)) is not None}
    if given.get("key_file"):
        given["key_file"] = str(Path(given["key_file"]).expanduser().absolute())
    opened = []

    def page(url: str) -> None:
        if opened:
            raise ValueError("it was already open once. Run it again to try once more")
        opened.append(url)
        line.say("Snowflake wants you to sign in. The page opens in your browser.")
        snowflake.opens(lambda u: line.say(f"No browser opens here. Open this address on this computer:\n{u}"))(url)
    try:
        path = Path(args.file)
        f = analysis.read(path)
        who = SignIns(path, f, given, asks, line.say)
        ways = fetched.Ways(who.sign_in, page if asks else None, line.show, args.again, who.signed, who.accept)
        out = run.Run(path.absolute().parent, say=line.say, ways=ways).go(f, _inputs(f, args.inputs), args.chart or None, picture=sys.stdout.isatty())
    except (Unknown, analysis.Bad, duck.DataError, ReadError, OSError) as e:
        line.show("")
        print(e, file=sys.stderr)
        return 2
    finally:
        line.show("")
    for n, found in out.charts.items():
        print(f"{out.titles[n]}\n")
        if found.plot:
            from . import draw
            print(draw.paint(found.plot, shutil.get_terminal_size().columns, not os.environ.get("NO_COLOR")) + "\n")
        print(f"{found.text()}\n\n{out.under[n]}\n")
    for n, said in out.said.items():
        for s in said:
            print(clean(f"{n}: {s}"), file=sys.stderr)
    for why in dict.fromkeys(out.wrong.values()):
        print(clean(why), file=sys.stderr)
    return (1 if out.charts or out.tables else 2) if out.wrong else 0


assert set(ASKED) <= {x.name for x in fields(snowflake.Login)}
