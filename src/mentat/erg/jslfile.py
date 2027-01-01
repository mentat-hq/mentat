"""A JMP script as a mentat file: what jslread.py finds in it, put into the form that analysis.py takes. Plain code, no model.

What a mentat file has no place for, what wasn't understood and what analysis.py refuses is listed with its line, never dropped or guessed. A part that
can't go in takes along everything that is worked out from it, so no chart shows a table with a step missing."""
from __future__ import annotations

import copy
import hashlib
import itertools
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, field

from . import address, analysis, formula, readonly, snowonly
from .analysis import Bad
from .formula import MARK
from .jsl import key as plain_key
from .jslbase import Library, file_name, slug
from .jslread import Found, JslError, read, stored
from .scrub import clean

SENTENCES = 480  # of left_out in the file. Made has them all
MOST_FILES, MOST_LETTERS = 200, 2_000_000  # of one menu: its analyses, and what is read for them, since each reads its whole script
_WORDS = {"number": "a number", "category": "a text", "time": "a date or time"}


@dataclass
class Made:
    """`file` is the mentat file, or None as long as `needs` isn't empty, or if nothing of the script fits into one (`left_out` says why)."""
    file: dict | None = None
    needs: dict[str, str] = field(default_factory=dict)  # what only a person can tell before there is a file, and the question. The answers go into `places`
    shared: set[str] = field(default_factory=set)  # those of `needs` that mean the same in every script: a server or an ODBC source. The others are this script's own tables
    behind: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # by the key of `needs`, the ODBC source, the database and the kind of server that the script names, if it says nothing else of where that is
    unsure: dict[str, tuple[str, list[str]]] = field(default_factory=dict)  # by column, what it counts as in the question of `open`, and its tables. `kinds` answers it
    left_out: list[str] = field(default_factory=list)  # as in the file, but also there when no file is
    open: list[str] = field(default_factory=list)
    name: str = ""  # the analysis's, also when there is no file, and the title of its menu
    menu: str = ""
    found: Found = field(default_factory=Found)  # with `sign_in` and `sources`, for the sign-in card


def convert(script: str, file: str, name: str = "", menu: str = "", places: Mapping[str, str] | None = None, kinds: dict[str, str] | None = None,
            press: tuple = (), own: Mapping[str, str] | None = None, library: Library | None = None, names: Mapping[str, object] | None = None) -> Made:
    """`script` is a .jsl file's text, or one script of the .jmp called `file`. `places` answers `needs`: a database (as address.py names it, or any
    address that it reads) or a file's name. `kinds` answers whether a column is a number, category or time. `press`: one of the analyses in `found.menu`.
    `own`: the answers about this script's tables, if `places` holds those for several scripts: another one's table of the same name is another table.
    `library` and `names`: see jslread.read(). Raises JslError if it can't be read."""
    shared, tables = ({key.lower(): said for key, said in (box or {}).items()} for box in (places, places if own is None else own))
    file = file_name(file)
    if re.search("[\ud800-\udfff]", script):
        raise JslError("The script holds a character that isn't one. Save it as UTF-8 again.")
    of_table = file.lower().endswith(".jmp")
    script_name, found = stored(script, file, kinds, press) if of_table else ("", read(script, "", kinds, press, library, names, file))
    made = Made(found=found)
    f = {"mentat": analysis.format_of({"inputs": found.inputs, "tables": found.tables, "charts": found.charts}), "id": "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(10)), "version": 1,
         "name": _line(name or script_name or ("" if MARK.search(found.title) else found.title) or re.sub(r"\.\w+$", "", file) or "Analysis"), **({"menu": _line(menu)} if menu else {}),
         "came_from": {"file": file if _fits(file) else "script.jsl", "sha256": hashlib.sha256((clean(script) or "").encode()).hexdigest(), **({"script": _line(script_name)} if script_name else {})},
         **copy.deepcopy({"inputs": found.inputs, "tables": found.tables, "links": found.links, "limits": found.limits, "filters": found.filters, "charts": found.charts})}
    made.name, made.menu = f["name"], f.get("menu", "")
    _Maker(f, made, shared, tables, {plain_key(c): kind for c, kind in (kinds or {}).items()}).go()
    return made


def convert_menu(start: str, scripts: Library, places: Mapping[str, str] | None = None, kinds: dict[str, str] | None = None,
                 own: Mapping[str, tuple[dict[str, str], dict[str, str]]] | None = None) -> tuple[dict[str, Made], list[str]]:
    """The script `start` and all that its buttons start, each as a file of its own that stands under the menu's title. `scripts`: text by file name, and by path_key() for a .jmp file
    the list of the scripts in it.
    By the script's name, with the button's behind it where it is a part of that script. Beside them what was missing or can't be read.
    `own`: `places` and `kinds` of one of them, by that same name. With it, `places` answers only what is `shared`."""
    texts, out, said, waiting = {f.lower(): (f, text) for f, text in scripts.items()}, {}, [], [(start, "", "", (), "", {})]
    library = {f: text for f, (_, text) in texts.items()}
    begun = {start.lower(): ("", start.lower())}  # by script, the button that started it first, and the path that this one names
    seen, letters = set(), 0
    while waiting:
        file, name, menu, press, path, names = waiting.pop(0)
        where = re.sub(r"[\\/]+", "/", path or file).lower().removeprefix("./")
        if (file.lower(), press) in seen:
            first, before = begun.get(file.lower(), ("", ""))
            if before and where != before:
                said.append(f"The button {name} names another folder for {file} than {first or 'the menu itself'} does. If that is another script, convert it by itself: {path or file}")
            elif first and not (file in out and out[file].found.menu):  # no way back to a menu
                said.append(f"The button {name} starts {file} like {first}, so there is one analysis for both.")
            continue
        if not press and name:
            begun[file.lower()] = name, where
        letters += len(texts.get(file.lower(), ("", ""))[1])
        if len(seen) >= MOST_FILES or letters > MOST_LETTERS and seen:
            said.append(f"The menu is too large. Only its first {len(seen)} parts were read, and this one was left out, with all after it: {name or file}")
            break
        seen.add((file.lower(), press))
        if not isinstance(texts.get(file.lower(), (file, None))[1], str):
            said.append(f"{file} isn't there" + (f", which the button {name} starts" if name else "") + ".")
            continue
        file, text = texts[file.lower()]
        if (start_by := next((b for m in out.values() for b in m.found.menu if b.get("file", "").lower() == file.lower()), {})).get("opened") and not re.match(r"\ufeff?\s*//!", text):
            said.append(f"The button {start_by['name']} opens {file}, which JMP only shows: it runs a script that it opens if the first line is //!. It was read as if it ran.")
        key, n = f"{file}: {name}" if press else file, 2
        while key in out:
            key, n = f"{file}: {name} {n}", n + 1
        tables, columns = (own or {}).get(key, ({}, {}))
        try:
            made = convert(text, file, name, menu, places, {**(kinds or {}), **columns}, press, None if own is None else tables, library, names)
        except JslError as e:
            said.append(f"{file}: {e}")
            continue
        out[key] = made
        letters += made.found.letters
        for path, (included, by) in made.found.includes.items():
            where = re.sub(r"[\\/]+", "/", path).lower()
            no = f"{texts.get(by, (by,))[0]} includes {path}, and the scripts name another folder for {included} too. Both were read as the same script."
            if begun.setdefault(included.lower(), ("", where))[1] != where and no not in said:
                said.append(no)
        chosen = bool(press) and isinstance(press[-1], tuple)  # not a menu of its own
        waiting += [(b.get("file", file), b["name"], menu if chosen else name if press else made.found.title, b.get("press", ()), b.get("path", ""), names if "press" in b else made.found.shared.get(b["file"].lower(), {})) for b in made.found.menu]
    return out, said


def _line(text: str, most: int = 300) -> str:
    """One line that analysis.py takes: no letter that hides something, and no password."""
    text = address.without_password(" ".join("".join(c if c.isprintable() else " " for c in text).split()))[0]
    return text if len(text) <= most else text[:most - 1] + "…"


def _fits(file: str) -> bool:
    try:
        analysis._file(file, "")
        return True
    except Bad:
        return False


class _Maker:
    def __init__(self, f: dict, made: Made, places: dict[str, str], own: dict[str, str], kinds: dict[str, str]):
        self.f, self.made, self.found, self.places, self.own = f, made, made.found, places, own
        self.kinds = kinds
        self.questions: dict[str, tuple] = {}
        self.waits: dict[str, set[str]] = {}  # by the key of `needs`, the tables that wait for the answer
        self.asks = {i["name"]: i["ask"] for i in self.found.inputs}

    def go(self) -> None:
        found, f, made = self.found, self.f, self.made
        menu = bool(found.menu) and all("press" in b for b in found.menu) and (found.picked or not found.charts)  # each of its analyses has all this too
        for said in found.left_out if not menu else ():
            self.say(said)
        for u in found.unread:
            self.say(f"Not understood: {u['text']} ({u['why']})", u["line"])
        self._inputs()
        self._sources()
        self._columns()
        for said in found.open:
            if said not in found.places.values():
                self.ask(said, *found.about.get(said, []))
        if menu:
            f["tables"], f["links"], f["limits"], f["filters"] = {}, {}, {}, []
            made.left_out = [s for s in made.left_out if "Not understood: " in s]
        self._settle()
        there = {("table", t) for t in f["tables"]} | {("input", i["name"]) for i in f["inputs"]}
        for said, about in self.questions.items():  # one about something that is gone would only be in the way
            self.say(said, to=made.open if not about or there.intersection(about) else None)
        made.unsure = {c: (kind, left) for c, (kind, ts) in made.unsure.items() if (left := [t for t in ts if t in f["tables"]])}
        made.needs = {key: said for key, said in made.needs.items() if self.waits[key] & f["tables"].keys()}
        if not f["tables"]:
            self.say("The script only starts others" if found.menu else "Nothing else of the script belongs into a mentat file" if made.left_out else "The script does nothing that belongs into a mentat file")
        made.shared &= made.needs.keys()
        made.left_out, made.open = list(dict.fromkeys(made.left_out)), list(dict.fromkeys(made.open))
        if not f["tables"] or made.needs:
            return
        more = len(made.left_out) - SENTENCES
        f["left_out"] = made.left_out[:SENTENCES] + ([f"And {more:,} more parts of the script"] if more > 0 else [])
        f["open"] = made.open[:SENTENCES]
        f = {k: v for k, v in f.items() if v or k in ("tables", "charts")}
        analysis.text(f)  # it has been checked, but nothing leaves here that can't be written
        made.file = f

    def say(self, said: str, line: int = 0, to: list | None = None) -> None:
        """A sentence of `left_out`, with its line in front."""
        line = line or self.found.lines.get(said, 0)
        said = MARK.sub(lambda m: self.asks.get(m[1], m[0]), said)
        said = _line(f"L{self.found.where(line)[1:]}: {said}" if line else said, 900)
        try:
            analysis.plain(said, "left_out")
        except Bad:
            said = f"Line {line}: something that can't be shown here"
        (self.made.left_out if to is None else to).append(said)

    def ask(self, said: str, *about: tuple[str, str]) -> None:
        """A question for `open`, about some ("table", name) or ("input", name). It falls away with the last of them."""
        self.questions[said] = about

    # ---- before the check ----
    def _inputs(self) -> None:
        for i in self.f["inputs"]:
            i["ask"] = _line(i["ask"])
            start = i["start"]
            if i["type"] == "number" and type(start) not in (int, float):
                i["start"] = 0
                self.ask(f"What does {i['ask']} start with? The script doesn't say, and 0 stands there now.", ("input", i["name"]))
            elif i["type"] == "text" and not isinstance(start, str):
                i["start"] = "" if start is None else str(start)
            elif i["type"] == "date" and str(start).startswith("today+"):
                i["start"] = "today"
                self.ask(f"{i['ask']} is {start[6:-1]} days after today in the script, and a mentat file can't start later than today. Which day is meant?", ("input", i["name"]))
            elif i["type"] == "choice":
                i["choices"] = list(dict.fromkeys(i["choices"]))

    def _sources(self) -> None:
        """Where each table comes from. What stands in for a place that isn't known never leaves here, since then there is no file."""
        seen: dict[str, str] = {}
        for t, table in self.f["tables"].items():
            source, known = table["from"], self.found.sources.get(t, {})
            if "database" in source:
                named = "/".join(v for v in (known.get("dsn") or known.get("server"), known.get("database")) if v)  # one source can lead to several databases
                key = (named or t).lower()
                key = f"dsn {key}" if known.get("dsn") and key in self.f["tables"] else key
                if named and key not in self.f["tables"]:
                    self.made.shared.add(key)
                try:
                    if said := (self.places.get(key) if key in self.made.shared else "") or self.own.get(t):
                        source["database"] = said if analysis.DATABASE.fullmatch(said) else address.read(said).address.name
                    if source["database"]:
                        analysis._database(source["database"], "")
                except (address.AddressError, Bad) as e:
                    source["database"] = ""
                    self.made.needs[key] = f"{self.found.places.get(t, f'Which server and database holds {t}?')} The answer can't be used: {e}"
                if not source["database"] and known.get("dsn") and not known.get("server"):
                    self.made.behind[key] = known["dsn"], known.get("database", ""), known.get("kind", "")
                if not source["database"]:
                    self.waits.setdefault(key, set()).add(t)
                    self.made.needs.setdefault(key, self.found.places.get(t, f"Which server and database holds {t}?"))
                    source["database"] = {"snowflake": "snowflake/not-known/not-known", "sqlserver": "sqlserver/not-known/not-known"}.get(known.get("kind", ""), "postgres/not-known/not-known")
                source["sql"] = [piece for line in source["sql"] for piece in _short(line)]
                self._schema(t, source, known)
                if session := [f"the {k} {known[k]}" for k in ("warehouse", "role") if known.get(k)]:
                    self.say(f"From the connection, {' and '.join(session)}: they belong to the sign-in, not to the analysis", self.found.lines.get(("table", t), 0))
            elif "file" in source:
                path = re.sub(r"[\\/]+", "/", self.found.paths.get(t, "")).lower()
                twice = next((o for o, p in seen.items() if path and p != path and file_name(p) == file_name(path)), "")
                seen[t] = path
                source["file"] = self.own.get(t) or source["file"]
                if twice and t not in self.own:
                    self.waits.setdefault(t, set()).add(t)
                    self.made.needs[t] = f"The tables {twice} and {t} come from two files called {source['file']} in different folders. A mentat file names no folder: give the file of {t} another name, and say which."
                elif not _fits(source["file"]):
                    self.waits.setdefault(t, set()).add(t)
                    self.made.needs[t] = self.found.places.get(t) or f"Which file holds the table {t}? {source['file'][:80]!r} can't be a file's name here."
                    source["file"] = "not-known.csv"

    def _schema(self, t: str, source: dict, known: dict) -> None:
        """A Snowflake connection can name the schema that a table's bare name is looked for in. The file can't, so it goes into the query."""
        if not (schema := known.get("schema")) or not source["database"].startswith("snowflake/"):
            return
        text, line = "\n".join(source["sql"]).strip(), self.found.lines.get(("table", t), 0)
        new = qualified(text, schema)
        if new is None:
            self.ask(f"In which schema are the tables in the query of {t}? The connection says {schema}, and mentat couldn't write it into the query for sure.", ("table", t))
        elif new != text:
            source["sql"] = new.split("\n")
            self.say(f"The connection's schema {schema} now stands in the query of {t}, in front of each table's name", line)

    def _columns(self) -> None:
        """The kind of each column in `expect`, from how the script uses it, and columns for a query that nothing of the script's uses."""
        tables = self.f["tables"]
        used = {x for t in tables.values() for x in analysis.needs(t)}
        for t, table in tables.items():
            if "sql" in table["from"] and not table.get("expect") and t not in used:
                if columns := selected("\n".join(table["from"]["sql"])):
                    table["expect"] = {c: ({"column": said} if c != said else {}) | ({"kind": kind} if (kind := self.kinds.get(plain_key(said)) or ("number" if number else "")) else {}) for c, (said, number) in columns.items()}
        sure, likely = Kinds(self.f).go()
        for t, table in tables.items():
            unsure, texts = {}, []
            for c, e in table.get("expect", {}).items():
                said = e.get("column", c)
                if "kind" not in e:
                    kind = sure.get((t, c))
                    if not kind:
                        kind = likely.get((t, c), "")
                        if kind == "category":
                            texts.append(said)
                        else:
                            unsure.setdefault(kind or "category", []).append(said)
                    e["kind"] = kind or "category"
                table["expect"][c] = {k: e[k] for k in ("kind", "column") if k in e}
                if "column" in e:
                    table.setdefault("labels", {}).setdefault(c, _line(said))
            if texts:
                self.say(f"The script doesn't say what these columns of {t} hold, and only groups, matches or joins by them, so they count as texts: {', '.join(texts)}")
            for kind, names in unsure.items():
                for said in names:
                    self.made.unsure.setdefault(said, (kind, []))[1].append(t)
                self.ask(f"What do these columns of {t} hold, numbers, texts or times? The script doesn't say, and each counts as {_WORDS[kind]} now: {', '.join(names)}", ("table", t))
            self.f["tables"][t] = {k: table[k] for k in ("from", "expect", "steps", "labels") if table.get(k)}

    # ---- the check ----
    def _settle(self) -> None:
        """Takes out what analysis.py refuses, with all that hangs on it, until the rest is right."""
        f = self.f
        for t in list(f["tables"]):
            if t in f["tables"] and (source := f["tables"][t]["from"]).get("database", "").startswith("snowflake/"):  # analysis.py knows SQL Server's rules only
                try:
                    snowonly.one(MARK.sub(r"@\1", "\n".join(source["sql"])).replace("{?}", "0"))
                except readonly.ReadError as e:
                    self._drop_table(t, str(e))
        while f["tables"]:
            try:
                analysis.check({k: v for k, v in f.items() if v or k in ("tables", "charts")})
                return
            except Bad as e:
                self._drop(e)

    def _drop(self, e: Bad) -> None:
        f, why = self.f, str(e).removeprefix(f"{e.at[:200]}: ")
        part, _, rest = e.at.partition("/")
        which, _, rest = rest.partition("/")
        box = f.get(part)
        if part == "tables" and rest.startswith("labels/") and which in box:
            box[which]["labels"].pop(rest.partition("/")[2], None)
        elif part in ("tables", "charts", "links") and box:  # without a name there are too many of them
            which = which if which in box else next(reversed(box))
            if part == "tables":
                self._drop_table(which, why, rest.split("/")[1] if rest.startswith("steps/") else "")
            elif part == "charts":
                self._drop_chart(which, why)
            else:
                del box[which]
                self.say(f"The link {which}: {why}")
        elif part == "limits" and which in box:
            self._drop_limits(which, why, rest)
        elif part in ("inputs", "filters") and box:
            key = {"inputs": "name", "filters": "id"}[part]
            one = next((x for i, x in enumerate(box, 1) if which in (x[key], str(i))), box[-1])
            box.remove(one)
            self.say(f"The question {one['ask']}: " + ("nothing that could be converted uses its answer" if e.idle else why) if part == "inputs" else f"The filter on {one['column']}: {why}")
        else:
            self.say(f"Nothing of the script fits into a mentat file: {e}")
            f["tables"] = {}

    def _drop_chart(self, name: str, why: str) -> None:
        self.say(f"The chart {self.f['charts'].pop(name)['title']}: {why}", self.found.lines.get(("chart", name), 0))

    def _drop_limits(self, table: str, why: str, column: str = "") -> None:
        limits = self.f["limits"].get(table, {})
        for c in [column] if column in limits else list(limits):
            del limits[c]
            self.say(f"The limits of {c}: {why}")
        if not limits:
            self.f["limits"].pop(table, None)

    def _drop_table(self, name: str, why: str, step: str = "") -> None:
        f = self.f
        if "expect" not in f["tables"][name] and why.startswith('"expect"'):
            why = "nothing that was understood says which columns are needed"
        line = self.found.lines.get(("step", name, step), 0) if step else self.found.lines.get(("table", name), 0)
        self.say(f"The table {name}: {f'its step {step}: ' if step else ''}{why}", line)
        del f["tables"][name]
        gone = f"it needs the table {name}, which isn't converted"
        for c in [c for c, one in f["charts"].items() if one["table"] == name]:
            self._drop_chart(c, gone)
        self._drop_limits(name, gone)
        for s in [s for s in f["filters"] if s["table"] == name]:
            f["filters"].remove(s)
            self.say(f"The filter on {s['column']}: {gone}")
        for t in [t for t, one in f["tables"].items() if name in analysis.needs(one)]:
            if t in f["tables"]:
                self._drop_table(t, gone)
        for link in [n for n, one in f["links"].items() if name in one["columns"]]:
            f["links"].pop(link)  # its join is gone too


# ---- queries ----
def _short(line: str) -> list[str]:
    """A line of a query in pieces that fit into the file, cut only at a space outside of texts, names and comments."""
    out = []
    while len(line) > 3900:
        cut = 0
        for m in re.finditer(r"""'[^']*(?:'|$)|"[^"]*(?:"|$)|\[[^\]]*(?:\]|$)|(?:--|/\*).*|( )""", line[:3900]):
            cut = m.start() if m[1] else cut
        if not cut:
            break
        out.append(line[:cut])
        line = line[cut + 1:]
    return [*out, line]


def qualified(sql: str, schema: str) -> str | None:
    """A Snowflake query with the schema in front of each table that has none, or None where it isn't sure which names are tables."""
    if not re.fullmatch(r"(?a)[A-Za-z_][\w$]*", schema):
        return None
    try:
        _, found = snowonly.one(MARK.sub(lambda m: f"@{m[1]} ", sql).replace("{?}", "0  "))  # as long as before, so that the places hold
    except readonly.ReadError:
        return None
    words, clause, at, tables = [w for *_, w in found], [""], [], set()  # tables: each word FROM that names some
    name = lambda i: i < len(words) and re.match(r'[a-z_"]', words[i])
    own = {w.strip('"') for i, w in enumerate(words) if name(i) and (words[i + 1:i + 3] == ["as", "("] or words[i + 1:i + 2] == ["("] and words[i - 1] in ("with", ",", "recursive"))}
    for i, word in enumerate(words):
        before, after = words[i - 1] if i else "", words[i + 1] if i + 1 < len(words) else ""
        if clause[-1] == "from" and (before in ("join", ",", "(") or i - 1 in tables) and name(i) and words[i + 1:i + 2] not in (["."], ["("]) and word not in ("select", "with", "lateral", "values"):
            if word.strip('"') not in own:
                at.append(found[i][0])
        if word == "(":
            clause.append("from" if clause[-1] == "from" and (before in ("join", ",", "(") or i - 1 in tables) else "")
        elif word == ")":
            clause.pop()
        elif word == "from" and before != "distinct" and clause[-1]:  # not that of IS DISTINCT FROM, nor of TRIM(a FROM b)
            if clause[-1] != "select":
                return None
            clause[-1] = word
            tables.add(i)
        elif word in ("select", "where", "having", "qualify", "union", "except", "intersect", "minus") or word in ("group", "order") and after == "by" or word == "limit" and after == "'" and before != ".":
            clause[-1] = word
    for start in reversed(at):
        sql = f"{sql[:start]}{schema}.{sql[start:]}"
    return sql


def selected(sql: str) -> dict[str, tuple[str, bool]]:
    """The columns that a plain SELECT gives, by a name for the file: the name there, and whether it counts or adds up. Empty if one of them isn't told."""
    text = MARK.sub(lambda m: f"@{m[1]} ", sql)
    try:
        found = list(readonly.pieces(text))
    except readonly.ReadError:
        return {}
    if not found or found[0][2] != "select":
        return {}
    items, depth = [[]], 0
    for start, end, word in found[1:]:
        depth += (word == "(") - (word == ")")
        if depth == 0 and word in ("from", "union"):
            break
        if depth == 0 and word == ",":
            items.append([])
        else:
            items[-1].append((word, text[start:end]))
    out: dict[str, tuple[str, bool]] = {}
    for item in items:
        words = [w for w, _ in item]
        while words and words[0] in ("distinct", "all"):
            words, item = words[1:], item[1:]
        if not words or not re.match(r"[a-z_]|\[\]", words[-1]) or len(words) > 1 and words[-2] not in ("as", ".", ")") or words[-1] == "end":
            return {}
        said = item[-1][1].strip('"[]')
        if (short := slug(said, out, "column")) and said:
            out[short] = (said, words[0] in ("count", "count_big", "sum", "avg") and words[-3:-1] == [")", "as"] and words.count("(") == 1)
    return out


# ---- kinds ----
Place = tuple[str, str]


class Kinds:
    """What the columns in `expect` hold, told from what is done with them. A column is followed through all tables back to where it comes from."""

    def __init__(self, f: dict):
        self.f, self.at = f, {}  # table -> column -> the place it comes from
        self.sure: dict[Place, str] = {}
        self.likely: dict[Place, str] = {}
        self.tried: dict[Place, tuple] = {}  # by the column that a formula makes: what was known when it was tried last
        self.inputs = {i["name"]: "number" if i["type"] == "number" or i["type"] == "choice" and not any(isinstance(c, str) for c in i["choices"]) else
                       "time" if i["type"] == "date" else "list" if i["type"] == "list" else "category" for i in f["inputs"]}

    def go(self) -> tuple[dict[Place, str], dict[Place, str]]:
        """What is sure, and what only fits best."""
        for t, table in self.f["tables"].items():
            for c, e in table.get("expect", {}).items():
                if "kind" in e:
                    self.sure[t, c] = e["kind"]
        before = -1
        while before != len(self.sure):  # a kind found late can tell another one
            before, self.at = len(self.sure), {}
            left = list(self.f["tables"])
            while ready := [t for t in left if not analysis.needs(self.f["tables"][t]) - self.at.keys()]:
                for t in ready:
                    self.at[t] = self._table(t, self.f["tables"][t])
                    left.remove(t)
            for s in self.f["filters"]:
                self.note(self.at.get(s["table"], {}).get(s["column"]), {"range": "number", "dates": "time"}.get(s["as"]), "category")
            for c in self.f["charts"].values():
                self._chart(self.at.get(c["table"], {}), c["chart"])
        return self.sure, self.likely

    def note(self, place: Place | None, sure: str | None, likely: str = "") -> None:
        if place and sure:
            self.sure.setdefault(place, sure)
        elif place and likely:
            self.likely.setdefault(place, likely)

    def same(self, a: Place | None, b: Place | None) -> None:
        for one, other in ((a, b), (b, a)):
            if one and other:
                self.note(one, self.sure.get(other), "category")

    def _where(self, cols: dict[str, Place], rows: list) -> None:
        for column, _, value in rows:
            one = value[0] if isinstance(value, list) else value
            if not isinstance(one, str):
                self.note(cols.get(column), "number")
            elif m := MARK.fullmatch(one):
                self.note(cols.get(column), self.inputs.get(m[1]))
            elif not re.match(r"\d{4}-\d\d-\d\d", one):
                self.note(cols.get(column), "category")

    def _chart(self, cols: dict[str, Place], d: dict) -> None:
        self._where(cols, d.get("where", []))
        if d.get("stat") != "count":
            self.note(cols.get(d.get("y")), "number")
        self.note(cols.get(d.get("group")), None, "category")
        self.note(cols.get(d.get("phase")), None, "category")
        if d["chart"] == "bar":
            self.note(cols.get(d["x"]), None, "category")
        elif d["chart"] in ("scatter", "line") or d["chart"] == "control" and "within" not in d:
            self.likely[cols.get(d["x"]) or ("", "")] = "number"  # or a time, which has to be asked

    def _table(self, t: str, table: dict) -> dict[str, Place]:
        source = table["from"].get("table")
        cols = dict(self.at[source]) if source else {c: (t, c) for c in table.get("expect", {})}
        for s in table.get("steps", []):
            verb, new = s["step"], lambda c, s=s: (f"{t}/{s['id']}", c)
            if verb in ("keep", "leave_out"):
                self._where(cols, s["where"])
            elif verb == "add":
                self._formula(cols, s, new(s["column"]))
                cols[s["column"]] = new(s["column"])
            elif verb == "group":
                out = {c: cols[c] for c in s["by"] if c in cols}
                for place in out.values():
                    self.note(place, None, "category")
                for c, how in s["columns"].items():
                    place = cols.get(how[-1]) if len(how) == 2 else None
                    if how[0] in ("min", "max") and place:
                        out[c] = place
                    else:
                        self.note(place, None if how[0] == "count" else "number")
                        self.sure[new(c)] = "number"
                        out[c] = new(c)
                cols = out
            elif verb in ("join", "append"):
                other = self.at[s["with"]]
                pairs = zip(*(self.f["links"].get(s["link"], {"columns": {}})["columns"].get(x, []) for x in (t, s["with"])), strict=False) if verb == "join" else ((c, c) for c in cols)
                for a, b in pairs:
                    self.same(cols.get(a), other.get(b))
                cols |= {c: other[c] for c in s.get("take", []) if c in other}
            elif verb == "stack":
                gone = [cols.pop(c) for c in s["columns"] if c in cols]
                for place in gone[1:]:
                    self.same(gone[0], place)
                self.sure[new(s["name"])] = "category"
                cols |= {s["name"]: new(s["name"]), **({s["value"]: gone[0]} if gone else {})}
        return cols

    def _formula(self, cols: dict[str, Place], step: dict, new: Place) -> None:
        """Tries the kinds that its columns could have. What every one that works has in common is sure."""
        try:
            names = list(dict.fromkeys(value for what, value, *_ in formula.tokens(step["as"]) if what == "column"))
        except formula.FormulaError:
            return
        places = list(dict.fromkeys(cols[n] for n in names if n in cols))
        if self.tried.get(new) == (known := tuple(map(self.sure.get, places))):
            return
        self.tried[new] = known
        free = [p for p in places if p not in self.sure]
        inputs = {n: (kind, "any" if kind == "time" else "") for n, kind in self.inputs.items()}
        works = []
        for kinds in itertools.product(("number", "category", "time"), repeat=len(free)) if len(free) <= 5 else ():
            has = {**self.sure, **dict(zip(free, kinds, strict=True))}
            try:
                works.append((kinds, formula.parse(step["as"], {n: (has[cols[n]], "") for n in names if n in cols}, inputs).type[0]))
            except formula.FormulaError:
                continue
        for i, place in enumerate(free):
            if len(kinds := {k[i] for k, _ in works}) == 1:
                self.sure[place] = kinds.pop()
            elif kinds and "time" not in kinds:  # a text put together, where a number does as well
                self.likely.setdefault(place, "category")
            elif kinds and "category" not in kinds:  # a > b: two numbers or two times. It has to be asked, and one that works stands in for it
                self.likely[place] = "number"
        if len(gives := {kind for _, kind in works}) == 1:
            self.sure[new] = {"truth": "number"}.get(kind := gives.pop(), kind)
