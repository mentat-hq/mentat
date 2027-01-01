"""The part of jslread.py that follows a JMP script through its tables: files, columns, formulas, and steps such as Summary and Join."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping

from . import readonly
from .formula import MARK, UNITS
from .jsl import JslError, Node, Script, key
from .jslbase import DAY, FILE, LOOK, Col, Day, Gap, In, Library, No, Only, Reader, Several, Tab, Text, _body, _join, file_name, path_key, slug

STATS = {"mean": "mean", "median": "median", "min": "min", "max": "max", "sum": "sum", "stddev": "sd"}
OPENS = {"open", "opendatabase", "executesql", "newsqlquery", "newtable", "summary", "split", "join", "stack", "transpose", "subset", "sort", "concatenate", "tabulate",
         "makeintodatatable", "currentdatatable", "include", "eval", "parse"}  # the table that is open may be another one afterwards
# Messages that leave a table's rows and values as they are, also where mentat can't read them. Every other one makes the table unknown
HARMLESS = OPENS - {"concatenate", "sort"} | {"newcolumn", "newscript", "setname", "setproperty", "addproperties", "datafilter", "save", "saveas", "savedatabase", "fit", "report",
                                              "label", "color", "marker", "markers", "colors", "setlabelcolumns", "columnname", "ncols", "nrows", "print", "movedselectedcolumns"}
JOIN_WORDS = {"with", "select", "selectwith", "bymatchingcolumns", "includenonmatches", "dropmultiples", "preservemaintableorder", "outputtable", "outputtablename",
              "mergesamenamecolumns", "copyformula", "suppressformulaevaluation", "invisible", "private", "matchflag"}
OUTPUT = {"outputtable", "outputtablename", "datatablename", "linktooriginaldatatable", "linked", "invisible", "private"}  # options that change nothing in the new table
SAVES = re.compile(r"save(?!$|as$|database|script|picture|pdf|text|journal|html|interactive|presentation|window|selection|capture|excel)")  # Save Residuals and the like add columns
WEEKS = "Weeks of Date Increment begin on a Sunday here. JMP's guide doesn't say on which day they do, so compare one with JMP"
PERIODS = {"indays": "day", "inhours": "hour", "inminutes": "minute"}
FILTERS = {"datafilter", "localdatafilter", "addfilter", "match", "where"}  # messages that can choose the rows of a filter


def _counts(node: Node) -> bool:
    """Whether it makes a column the frequency or weight of all that comes later."""
    return node.calls("preselectrole", "setpreselectrole") and any(p.key not in ("x", "y", "norole") for p in node.parts)


def _some(node: Node) -> bool:
    return node.kind == "text" and node.said != ""


def _named(item: list[str]) -> tuple[str, list[str]]:
    """The name that a part of SELECT gives its column, and what stands before it. No name if that isn't plain."""
    word = [bool(re.match(r"[^\W\d]", w)) for w in item]
    if len(item) > 2 and item[-2].lower() == "as":
        return item[-1], item[:-2]
    if word in ([True], [True, False, True]) and item[1:2] in ([], ["."]):
        return item[-1], item
    if word in ([True, True], [True, False, True, True]) and (len(item) == 2 or item[1] == "."):
        return item[-1], item[:-1]
    return "", item


def ordered(sql: str) -> str:
    """The one column of a query's result that its last ORDER BY names, or "" if there are more or it isn't sure."""
    text = MARK.sub(lambda m: f"@{m[1]} ", sql).replace("{?}", "0")
    try:
        found = [(word, text[start:end].strip('"[]')) for start, end, word in readonly.pieces(text)]
    except readonly.ReadError:
        return ""
    items, path, part, depth = [[]], [], "", 0
    for word, said in found:
        depth += (word == "(") - (word == ")")
        if depth > (word == "(") or word == ")":
            continue
        if word in ("union", "intersect", "except", "minus", "limit", "offset", "fetch", "for", "option", "top"):
            return ""  # other rows, or not in this order
        if word in ("select", "from", "order"):
            part, items = word, [[]] if word == "select" else items
        elif part == "select" and word == ",":
            items.append([])
        elif part == "select" and word != "distinct":
            items[-1].append(said)
        elif part == "order" and word not in ("by", "asc", "desc", ";"):
            path.append(said)
    if not _named(path)[0] or len(path) not in (1, 3):
        return ""
    low, each = [w.lower() for w in path], [(name, [w.lower() for w in of]) for name, of in map(_named, items)]
    fits = [name for name, _ in each if len(low) == 1 and name.lower() == low[0]] or [
        name for name, of in each if name and (of == low or of[-1:] == low[-1:] and {len(of), len(low)} == {1, 3})]
    return fits[0] if len(fits) == 1 else path[-1] if not fits and any(i[-1:] == ["*"] for i in items) else ""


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
        if not words or not re.match(r"[a-z_]|\[\]", words[-1]) or len(words) > 1 and words[-2] not in ("as", ".", ")") or words[-1] == "end" or (
                words[-2:-1] == ["."] and not re.fullmatch(r"((\[\]|[^\W\d][\w@#$]*)?\.)+(\[\]|[^\W\d][\w@#$]*)", "".join(words))):  # x + t.a has no name
            return {}
        said = item[-1][1].strip('"[]')
        if (short := slug(said, out, "column")) and said:
            out[short] = (said, words[0] in ("count", "count_big", "sum", "avg") and words[-3:-1] == [")", "as"] and words.count("(") == 1)
    return out


class Steps(Reader):
    def __init__(self, script: Script, file: str, told: dict[str, str] | None = None, library: Library | None = None, names: Mapping[str, object] | None = None, itself: str = "",
                 look: Callable[[str, str], Iterable[str] | None] | None = None):
        super().__init__(script, library, names, itself)
        self.told = {key(name): kind for name, kind in (told or {}).items()}  # what a person said of columns: number, category or time
        self.file = file  # the .jmp file that holds the script
        self.opened: dict[str, Tab] = {}  # by path, the .jmp tables that are open: JMP opens none twice
        self.look = look or (lambda table, file: None)  # the names of the columns in a table's file, None if it can't be read
        self.closed: set[str] = set()  # tables that have no other columns
        self.narrow: dict[str, bool] = {}  # joined tables that take only the named columns of the second one
        self.kinds: dict[tuple[str, str], str] = {}
        self.current: Tab | None = None
        self.lost = False  # which table is open can't be told any more
        self.blank: set[str] = set()  # columns that the script makes and whose values aren't known: no source has them
        self.somewhere: set[str] = set()  # those of them that some table has, and it isn't known which
        self.more = False  # the script may have added or renamed columns whose names aren't known

        self.joined: dict[tuple[str, str], list[str]] = {}  # a column that puts groups together, and those groups
        self.pairs: dict[tuple[str, str], tuple[str, str]] = {}  # by question and table, two columns that may be times
        self.told_of: dict[int, bool] = {}  # rows of a filter that a question is about already
        self.sorts: dict[str, tuple[str, int]] = {}  # by table, the one column that its rows were sorted by, and how many steps came before that
        self.new: set[tuple[int, str]] = set()  # the table and name of the columns that New Column made
        self.twins: dict[tuple[str, str], tuple[str, str]] = {}  # by table: two columns whose names differ only in spaces, the script's own and the other
        self.gone: set[tuple[str, str]] = set()  # a table and a name that a column of it had before Set Name
        self.spoiled: set[tuple[str, str]] = set()  # a table and a column, or "": the script changed them in a way that wasn't read

    def value(self, node: Node) -> object:
        if node.kind == "column":
            return Col(self.table(node.parts[0]) if node.parts else self.now(), node.said)
        return super().value(node)

    def run(self, node: Node) -> None:
        before = self.current
        self.more = self.more or any(SAVES.match(n.key) for n in node.all())
        super().run(node)
        if self.current and self.current.name not in self.found.tables:  # it came with a statement that couldn't be read
            self.current = before

    def _forget(self, node: Node) -> None:
        super()._forget(node)
        if (rows := [id(n) for n in node.all() if n.calls("where") and id(n) not in self.told_of]) and any(n.kind == "send" and n.parts[-1].key in FILTERS for n in node.all()):
            self._chosen(node)
            for one in rows:
                self.put(self.told_of, one, True)
        if any(n.key.startswith("close") for n in node.all()):
            self.opened = {}
        self.more = self.more or any(n.kind == "unread" or n.calls("setname", "newcolumns", "addmultiplecolumns", "eval", "parse", "include") or n.calls("newcolumn") and not (n.parts and n.parts[0].kind == "text")
                                     for n in node.all())
        if any(_counts(n) for n in node.all()):  # from here on it holds for every chart and summary
            self.spoiled |= {(name, "") for name in self.found.tables}
        for one in node.all():
            called, given = (one, one.parts) if one.kind == "call" else (one.parts[0], one.parts[1:]) if one.kind == "apply" else (None, [])
            if called and (called.key in self.names or any(n.key.lstrip(":") in self.own for n in (called, *(p for p in given if p.kind == "name")))):  # a function of the script's own can do anything to what it gets
                given = [*given]
                while given:
                    p = given.pop()
                    if p.kind == "list":
                        given += p.parts
                    elif (p.kind == "name" and isinstance(self.names.get(p.key), (Tab, Col)) or p.kind == "column" or p.calls("column", "ascolumn", "datatable", "currentdatatable")
                          or p.kind == "send" and not p.parts[-1].key.startswith("get")):  # not N Rows( dt ): that gives it a number
                        self._spoil(p, "setvalues")
            if one.kind == "unread" or one.calls(*OPENS) or one.kind == "name" and one.key in OPENS:  # JMP works on with a table that isn't known here
                self.lost = True
            if one.calls("newcolumn") and one.parts and one.parts[0].kind == "text":
                self.blank.add(key(one.parts[0].said))
                self.somewhere.add(key(one.parts[0].said))
            if one.kind == "send" and len(one.parts) == 2:
                self._spoil(one.parts[0], one.parts[1].key)
            elif one.kind == "sign" and one.said[-1] == "=" and one.said not in ("==", "!=", "<=", ">=", "=>") and one.parts:
                to = one.parts[0].parts[0] if one.parts[0].kind == "index" else one.parts[0]
                if to.kind == "column" or to.calls("column", "ascolumn") or isinstance(self.names.get(to.key), Col):
                    self._spoil(to, "setvalues")
                elif to.kind == "call":  # Excluded( Row State() ) = 1
                    self._spoil(to, "")

    def _spoil(self, to: Node, message: str) -> None:
        """Remember what a message or an assignment that wasn't read may have changed."""
        while to.kind == "send" and len(to.parts) == 2:
            to = to.parts[0]
        known = self.names.get(to.key) if to.kind == "name" else self.titles.get(key(to.parts[0].said)) if to.calls("datatable") and to.parts else None
        if to.kind == "column" or to.calls("column", "ascolumn"):
            of = self.names.get(to.parts[0].key) if to.parts and to.parts[0].kind == "name" else None
            tab, name = of if isinstance(of, Tab) else self.current, to.said if to.kind == "column" else to.parts[-1].said if to.parts else ""
        elif isinstance(known, Col):
            tab, name = known.tab, known.name
        else:
            tab, name = known if isinstance(known, Tab) else self.current, ""
            if known is not None and not isinstance(known, (Tab, Gap)) or message and to.kind == "name" and known is None:
                return  # a box or a chart
        if not tab:
            return
        tab.marked = None
        if name and message in ("setvalues", "setformula", "formula", "seteachvalue", "values", "recode", "datatype", "deleteformula"):
            self.spoiled.add((tab.name, key(name)))
        elif not name and message not in HARMLESS | self.charts and not message.startswith(("get", "select")):
            self.spoiled.add((tab.name, ""))

    def sound(self, tab: Tab) -> None:
        if (tab.name, "") in self.spoiled:
            raise No(f"the script changed the table {tab.name} before this in a way that wasn't read")

    def _chosen(self, node: Node, tab: Tab | None = None) -> None:
        """A filter that starts with some rows only selects them, or takes the others out of every chart, also those before it. That has to be asked."""
        self.leave(f"Which rows should the charts and tables show? All of them count now, and the script sets a filter: {self.script.source(node, 100)}", True, ("table", tab.name) if tab else None)

    def _known(self, parts: list[Node], known: set[str], what: str) -> None:
        """Refuses an option of a table step that isn't known: it may change the rows."""
        for p in parts:
            word = (p.parts[0].key if p.kind == "apply" else p.key).replace("-", "")  # Name( "Non-stacked columns" )( ... )
            if p.kind != "nothing" and (p.kind not in ("name", "call", "apply") or word not in known) and not (p.kind == "text" and key(p.said) in ("invisible", "private")):
                raise No(f"mentat doesn't know {self.script.source(p, 60)} in {what}")

    def _not_read(self, file: str) -> object:
        self.lost = True
        return super()._not_read(file)

    def _table(self, title: str, source: dict) -> Tab:
        self.current, self.lost = super()._table(title, source), False
        return self.current

    def _finish(self) -> None:
        super()._finish()
        waiting = {k: v for k, v in self.pairs.items() if k[1] in self.found.tables}
        while known := [k for k, pair in waiting.items() if "time" in (kinds := {self.kinds.get((k[1], c)) for c in pair}) and kinds <= {"time", None}]:
            for said, table in known:  # a later line of the script shows that they are times, and one pair can tell of the next
                a, b = waiting.pop((said, table))
                for s in self.found.tables[table].get("steps", []):
                    if "as" in s:  # alone, or where nothing beside it binds as much
                        s["as"] = "".join(p if p[:1] == "'" else re.sub(rf"(?<![-*/] ){re.escape(f'[{a}] - [{b}]')}(?! [*/])", f"days([{a}], [{b}]) * {DAY}", p) for p in re.split("('[^']*')", s["as"]))
                self.kinds |= {(table, a): "time", (table, b): "time"}
                if said in self.found.open and sum(q == said for q, _ in self.pairs) == 1:
                    self.found.open.remove(said)
        for (table, short), kind in self.kinds.items():
            if table in self.found.tables and short in (expect := self.found.tables[table].get("expect", {})):
                expect[short]["kind"] = kind

    # ---- files ----
    def now(self) -> Tab:
        if self.lost:
            raise No("which table is open isn't known here")
        if not self.current:
            self.current = self._table("data", {"file": self.file})
            if not self.file:
                self.place("data", "Which file or query holds the data? The script takes the table that is open.")
        return self.current

    def _call_currentdatatable(self, node: Node, parts: list[Node]) -> object:
        if parts:
            self.current, self.lost = self.table(parts[0]), False
        return self.now()

    def _call_close(self, node: Node, parts: list[Node]) -> object:
        self.opened = {}
        if not parts or self.names.get(parts[0].key, self.titles.get(key(parts[0].parts[0].said)) if parts[0].calls("datatable") and parts[0].parts else None) is self.current:
            self.lost = True

    def _call_datatable(self, node: Node, parts: list[Node]) -> object:
        title = self.plain(parts[0]) if parts and parts[0].kind != "number" else ""
        if not title:
            raise No("which table it means isn't known")
        if key(title) not in self.titles:
            before = self.current, self.lost
            new = self._table(title, {"file": self.file if key(self.file) in (key(title), key(title) + ".jmp") else ""})
            if before[0]:
                self.current, self.lost = before
            self.place(new.name, f"Which file or query holds the table {title}? The script expects it to be open.")
        return self.titles[key(title)]

    def _call_open(self, node: Node, parts: list[Node]) -> object:
        where = self.value(parts[0]) if parts and parts[0].kind != "send" else FILE
        file = "" if where is FILE else file_name(self.path(parts[0]))
        if re.search(r"(?i)\.(jsl|jrn|jrp|pdf|html?)$", file) or re.match(r"(?i)https?:", str(where)):
            raise No("mentat doesn't open this")
        at = path_key(self.path(parts[0])) if file.lower().endswith(".jmp") else ""
        if at in self.opened:
            self.current, self.lost = self.opened[at], False
            return self.current
        title = next((self.plain(p.parts[0]) for p in parts if p.calls("outputtable") and p.parts), re.sub(r"\.\w+$", "", file))
        tab = self._table(title, {"file": file})
        if file:
            self.put(self.found.paths, tab.name, self.path(parts[0]))
        if not file:
            self.place(tab.name, f"Which file goes into the table {tab.name}? The script asks for it.")
        for p in parts:
            for col in p.parts if p.calls("columns") else ():
                if col.kind == "sign" and col.said == "=" and col.parts[1].kind in ("name", "call"):
                    self._kind(tab, col.parts[0].said, col.parts[1])
                elif col.calls("newcolumn", "column") and col.parts and col.parts[0].kind == "text":
                    for kind in col.parts[1:]:
                        self._kind(tab, col.parts[0].said, kind)
            if p.calls("worksheets", "worksheetsettings"):
                self.leave(f"Which sheet of {file or 'the file'}: {self.script.source(p, 60)}", ask=True)
            for q in p.parts if p.calls("importsettings") else ():
                usual = {"datastarts": "2", "columnnamesstart": "1", "labels": "1"}.get(q.key)
                if usual and [c.said for c in q.parts] != [usual] or q.calls("linestoread") and q.parts and q.parts[0].kind == "number":
                    self.leave(f"Which lines of {file or 'the file'} count? The script says: {self.script.source(q, 60)}.", ask=True)
        if at:
            tab.file = self.path(parts[0])
            self.found.looks[tab.file] = file
            self.put(self.opened, at, tab)
            if ran := self._run_held(tab, "On Open"):
                self.leave(f"{file} holds a script On Open. JMP asks before it runs it, and here it ran")
            elif ran is False:
                self.spoiled.add((tab.name, ""))
                self._not_read(f"the script On Open in {file}")
        return tab

    def _run_held(self, tab: Tab, name: str) -> bool | None:
        """Runs a script that the .jmp file keeps beside its table. None if it holds none of that name, False if that isn't sure or it can't be read."""
        held, at, k = self.library.get(path_key(tab.file)), path_key(tab.file), key(name)
        if not isinstance(held, list):
            return None
        fits = [text for text in held if key(text[:400]).startswith((f"{k}(", f'newscript("{k}"'))]
        try:
            if len(fits) != 1 or "" in held or not _body(Script(fits[0]), name):
                return False if fits or "" in held else None
        except JslError:
            return False
        before, self.current, self.lost = (self.current, self.lost), tab, False
        if not self._read_in(f"{at}: {k}", f"{name} in {file_name(tab.file)}", fits[0], held=name):
            self.current, self.lost = before
            return False
        self.lost = self.lost or self.current is tab and before[0] is not tab  # which of the two is open now isn't sure
        return True

    def _table_runscript(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        name = self.plain(parts[0]) if len(parts) == 1 and parts[0].kind != "number" else ""
        if not name or not tab.file or any(re.search(r"(?i)\bnew\s*script\s*\(", s.text) for s in (self.script, *self.script.included) if s not in self.held):
            raise No("what this script does isn't known")
        self.found.includes.setdefault(tab.file, (file_name(tab.file), self.within[-1]))
        if not self._run_held(tab, name):
            raise No(f"what it does isn't known: no script of that name was read from {file_name(tab.file)}")
        return LOOK

    def _call_filesindirectory(self, node: Node, parts: list[Node]) -> object:
        return Gap(self.script.source(node, 80))  # to look at a folder changes nothing. What uses the list can't be told

    def _call_pickfile(self, node: Node, parts: list[Node]) -> object:
        return FILE

    # ---- columns ----
    def key(self, name: str, table: str) -> str:
        """The name as JMP finds the column: the one that is written just so, or else the only one that is the same without spaces."""
        k, said, pairs, left, seen = key(name), name.strip().lower(), set(), [table], {table}
        while left:  # a table made from another has its columns
            t = self.found.tables[at := left.pop()]
            if pair := self.twins.get((at, k)):
                pairs.add(pair)
            left += [n for n in (t["from"].get("table"), *(s.get("with") for s in t.get("steps", []))) if n and n not in seen]
            seen |= {*left}
        if not pairs:
            return k
        if len(pairs) > 1 or said not in next(iter(pairs)):
            raise No(f"it isn't sure which column {name} means")
        return f"{k}\0{said}"

    def _twin(self, col: Col, node: Node) -> None:
        """A formula can't take its own column, so a name in it that differs from that one only in spaces is another column."""
        own, k = col.name.strip().lower(), key(col.name)
        said = {n.said.strip().lower() for n in node.all() if n.kind == "column" and key(n.said) == k}
        if len(said) == 1 and own not in said and self.key(col.name, col.tab.name) == k:
            self.away(col.tab, rows=False)  # a table made from this one before has only the other
            self.put(self.twins, (col.tab.name, k), (own, said.pop()))

    def col(self, tab: Tab | str, name: str) -> str:
        """The column's name here. A table that comes from a file or a query gets it in `expect`."""
        table = tab if isinstance(tab, str) else tab.name
        cols, k, t = self.cols[table], self.key(name, table), self.found.tables[table]
        if k in cols:
            return cols[k]
        if table in self.closed:
            raise No(f"the table {table} has no column {name}")
        short = ""
        joins = [s for s in t.get("steps", []) if s["step"] == "join"]
        ask = ""
        for s in joins:
            source, other = t["from"]["table"], s["with"]
            used = [self.key(name, one) in self.cols[one] for one in (source, other)]  # the script itself says that it is there
            seen: dict[str, bool | None] = {}
            mine, theirs = self._has(source, name, seen), table not in self.narrow and self._has(other, name, seen)
            if mine is False and theirs is False:
                raise No(f"the joined table {table} has no column {name}")
            if mine is not False and theirs is not False and not (mine is None and used[1] and other in self.closed):  # a summary's Mean(nm) is the script's own name
                ask = f"Which of the joined tables holds {name}: {source} or {other}?"
            if theirs and not mine and used[1] or mine is False:
                want = self.col(other, name)
                if want in self._taken(table):
                    raise No(f"two joined tables have a column {name}")
                short = want
                self.add(s["take"], short)
                if kind := self.kinds.get((other, short)):
                    self.kinds.setdefault((table, short), kind)
        if ask:
            self.leave(ask, ask=True)
        if not short and (table, k) in self.gone:
            raise No(f"the script gave the column {name} another name before this")
        if not short and "table" in t["from"]:
            short = self.col(t["from"]["table"], name)
            if kind := self.kinds.get((t["from"]["table"], short)):
                self.kinds.setdefault((table, short), kind)
        elif not short:
            if k in self.blank:
                raise No(f"the column {name} gets its values in a way that wasn't read")
            short = slug(name, cols.values(), "column")
            self.put(t.setdefault("expect", {}), short, {"column": name} if short != name else {})
            if key(name) in self.told:
                self.put(self.kinds, (table, short), self.told[key(name)])
        self.put(cols, k, short)
        return short

    def _has(self, table: str, name: str, seen: dict[str, bool | None]) -> bool | None:
        """Whether the table has this column, as the script, its file or the SELECT of its query says. None if none of them tells."""
        if table not in seen:
            seen[table] = self._looked(table, name, seen)
        return seen[table]

    def _looked(self, table: str, name: str, seen: dict[str, bool | None]) -> bool | None:
        k, t = self.key(name, table), self.found.tables[table]
        if k in self.cols[table]:
            return True
        if table in self.closed or (table, k) in self.gone:
            return False
        source = t["from"].get("table", "")
        if source:
            has = [self._has(source, name, seen)]
        else:
            names = selected("\n".join(t["from"]["sql"])).values() if "sql" in t["from"] else [(c, False) for c in self.look(table, t["from"]["file"]) or ()]
            has = [None if not names else key(name) in {key(c) for c, _ in names} or (None if self.more or key(name) in self.somewhere else False)]
        for s in t.get("steps", []):
            if s["step"] == "stack" and self.cols[source].get(k) in s["columns"]:
                return False
            if s["step"] in ("join", "append"):
                has.append(None if s["step"] == "append" else table not in self.narrow and self._has(s["with"], name, seen))
        return True if any(has) else None if None in has else False

    def _taken(self, table: str) -> set[str]:
        """The column slugs that this table already brings along from its source."""
        out: set[str] = set()
        while table:
            out |= set(self.cols[table].values())
            table = "" if table in self.closed else self.found.tables[table]["from"].get("table", "")
        return out

    def _kind(self, tab: Tab, name: str, said: Node) -> None:
        word = said.key if said.kind == "name" else key(said.said) if said.kind == "text" else ""
        if said.calls("datatype", "modelingtype") and said.parts:
            return [self._kind(tab, name, p) for p in said.parts][0]
        if said.calls("format") and said.parts and said.parts[0].kind == "text" and re.search(r"(?i)[dmy].*[/-].*[dmy]|date", said.parts[0].said):
            word = "date"
        kind = {"character": "category", "nominal": "category", "ordinal": "category", "continuous": "number", "numeric": "number", "date": "time"}.get(word)
        if kind:
            short, now = self.col(tab, name), self.kinds.get((tab.name, self.col(tab, name)))
            if not (kind == "number" and now):  # Numeric, Nominal is a group, and Continuous says nothing of a date
                self.kinds[tab.name, short] = kind
        return None

    def made(self, tab: Tab, name: str, kind: str = "") -> str:
        """A new column of a step."""
        cols = self.cols[tab.name]
        if self.key(name, tab.name) in cols:
            raise No(f"the script writes over the column {name}")
        self.put(cols, self.key(name, tab.name), short := slug(name, cols.values(), "column"))
        if short != name:
            self.put(self.found.tables[tab.name].setdefault("labels", {}), short, name)
        if kind:
            self.kinds[tab.name, short] = kind
        return short

    def step(self, tab: Tab, step: dict) -> None:
        self.sound(tab)
        if "steps" not in self.found.tables[tab.name]:
            self.put(self.found.tables[tab.name], "steps", [])
        steps = self.found.tables[tab.name]["steps"]
        self.add(steps, {"id": slug(step.get("column") or step["step"], {s["id"] for s in steps}), **step})
        self.put(self.found.lines, ("step", tab.name, steps[-1]["id"]), self.at)

    def away(self, tab: Tab, rows: bool = True) -> None:
        """Before rows or a column's name change: what already hangs on the table keeps it as it was, and the script goes on with a new one."""
        if tab.name in self.used:
            old, by = tab.name, self.rows_by(tab)
            self.undo.append(lambda: setattr(tab, "name", old))
            tab.name = slug(old, self.found.tables)
            self.put(self.found.tables, tab.name, {"from": {"table": old}})
            self.put(self.cols, tab.name, dict(self.cols[old]))
            self.put(self.sorts, tab.name, (by, 0))
            self.kinds |= {(tab.name, c): kind for (t, c), kind in self.kinds.items() if t == old}
            self.spoiled |= {(tab.name, c) for t, c in self.spoiled if t == old}
            self.gone |= {(tab.name, c) for t, c in self.gone if t == old}
            if old in self.closed:
                self.closed.add(tab.name)
            if rows and (titles := [c["title"] for c in self.found.charts.values() if c["table"] == old]):
                self.leave(f"The rows of {old} change after these are drawn: {', '.join(titles)}. Should they show the rows as they were?", ask=True)

    def whole(self, tab: Tab) -> None:
        """Before a new table takes the rows of this one."""
        self.sound(tab)
        if tab.excluded:
            raise No(f"JMP keeps the rows that it excludes in {tab.name}, and whether the new table gets them isn't known")

    def derived(self, tab: Tab, title: str, how: str, grouped: bool = False) -> Tab:
        """A new table made from this one, whose columns it knows."""
        if grouped:  # a summary passes over excluded rows
            self.sound(tab)
        else:
            self.whole(tab)
        self.hang(tab.name)
        new = self._table(title or f"{tab.name} {how}", {"table": tab.name})
        self.put(self.sorts, new.name, (self.rows_by(tab), 0))  # as they are now: a later sort of the one doesn't move the other
        self.spoiled |= {(new.name, c) for t, c in self.spoiled if t == tab.name}
        return new

    def _call_column(self, node: Node, parts: list[Node]) -> object:
        tab = self.table(parts[0]) if len(parts) == 2 else self.now()
        if not parts or parts[-1].kind != "text" and not isinstance(self.value(parts[-1]), str):
            raise No("which column it means isn't known")
        return Col(tab, self.value(parts[-1]))

    def column(self, tab: Tab, node: Node) -> str:
        """The column that a role, a formula or a step names."""
        if node.calls("column", "ascolumn") and node.parts and node.parts[-1].kind in ("text", "column", "name"):
            return self.column(tab, node.parts[-1])
        known = self.names.get(node.key) if node.kind == "name" else None
        if not (node.kind in ("column", "text") or isinstance(known, Col) or node.kind == "name" and node.key in self.cols[tab.name]):
            raise No("which column it means isn't known")
        name = known.name if isinstance(known, Col) else node.said
        if (tab.name, key(name)) in self.spoiled:
            raise No(f"the script changed the column {name} before this in a way that wasn't read")
        return self.col(tab, name)

    def _call_newcolumn(self, node: Node, parts: list[Node]) -> object:
        return self._new_column(self.now(), parts)

    def _new_column(self, tab: Tab, parts: list[Node]) -> Col:
        name = self.plain(parts[0]) if parts else ""
        if not name:
            raise No("the new column has no name")
        if had := self.cols[tab.name].get(self.key(name, tab.name)):
            t = self.found.tables[tab.name]
            if name.strip().lower() != (t.get("expect", {}).get(had, {}).get("column") or t.get("labels", {}).get(had, had)).strip().lower():
                self.spoiled.add((tab.name, key(name)))  # which of the two a name means from here on isn't sure
            raise No(f"the script writes over the column {name}")
        made = Col(tab, name)
        if any(_counts(p) for p in parts[1:]):
            raise No("mentat can't count rows by the numbers of a column")
        self.blank.add(key(name))
        self.new.add((id(tab), key(name)))
        for p in parts[1:]:
            if p.calls("formula", "setformula", "seteachvalue") and p.parts:
                self._formula(made, p.parts[0])
            elif p.calls("setvalues", "values"):
                raise No("the script writes the values itself")
        for p in parts[1:]:
            if self.key(name, tab.name) in self.cols[tab.name]:
                self._kind(tab, name, p)
        if self.key(name, tab.name) not in self.cols[tab.name]:
            self.somewhere.add(key(name))
        return made

    def _formula(self, col: Col, node: Node) -> None:
        if self.key(col.name, col.tab.name) in self.cols[col.tab.name]:
            raise No(f"the script writes over the column {col.name}")
        if (id(col.tab), key(col.name)) in self.new:  # else a formula may set the values of a column that the table has already
            self._twin(col, node)
        said = self.formula(col.tab, node)
        self.step(col.tab, {"step": "add", "column": self.made(col.tab, col.name, self._formula_kind(col.tab, node)), "as": said})

    def _formula_kind(self, tab: Tab, node: Node) -> str:
        """What a translated formula gives, or '' when it can't be told yet."""
        if node.kind == "number":
            return "number"
        if node.kind == "text":
            return "category"
        if node.kind == "column" or node.calls("column", "ascolumn") or node.kind == "name" and node.key not in self.names:
            return self.kinds.get((tab.name, self.column(tab, node)), "")
        if node.kind == "name":
            value = self.names[node.key]
            if isinstance(value, Col):
                return self.kinds.get((tab.name, self.column(tab, node)), "")
            if isinstance(value, In):
                return {"number": "number", "date": "time"}.get(value.type, "category")
            return "number" if type(value) in (int, float) else "category"
        if node.kind == "sign":
            return "category" if node.said == "||" else "time" if self._moves(tab, node) else "number"
        if node.key in ("substr", "substring", "left", "char", "concat", "word", "uppercase", "lowercase", "trim", "trimwhitespace"):
            return "category"
        if node.key == "dateincrement":
            return "time"
        if node.key in ("if", "match"):
            branches = [*node.parts[1::2], node.parts[-1]] if node.key == "if" else [*node.parts[2:-1:2], node.parts[-1]]
            kinds = {k for p in branches if (k := self._formula_kind(tab, p))}
            return kinds.pop() if len(kinds) == 1 else ""
        return "number"

    # ---- texts and tests ----
    def _call_concatitems(self, node: Node, parts: list[Node]) -> object:
        between = self.value(parts[1]) if len(parts) == 2 else " "
        if parts and parts[0].kind in ("name", "call") and isinstance(several := self.value(parts[0]), Several) and several.between is None and isinstance(between, str):
            return Several(several.asked, between)
        if not parts or parts[0].kind != "list" or not isinstance(between, str):
            raise No("mentat can't work this out without running the script")
        out = []
        for one in parts[0].parts:
            out += [between, self.text(one)] if out else [self.text(one)]
        return _join(out)

    def _call_evalinsert(self, node: Node, parts: list[Node]) -> object:
        if len(parts) != 1 or not isinstance(text := self.value(parts[0]), str):
            raise No("mentat can't work this out without running the script")
        out = []
        for i, piece in enumerate(text.split("^")):
            value = self.names.get(key(piece), Gap(piece)) if i % 2 else piece
            out.append(str(value) if type(value) in (int, float) else value if isinstance(value, (str, Text, In, Day, Only, Gap)) else Gap(piece))
        return _join(out)

    def _call_try(self, node: Node, parts: list[Node]) -> object:
        before = len(self.found.unread)
        if not parts or any(n.key in ("throw", "stop") for n in parts[0].all()):
            raise self.unknown("try")
        value = self._do(parts[0])
        if len(self.found.unread) > before:  # then the other part may run
            self._forget(node)
        return value

    # ---- formulas and conditions ----
    def formula(self, tab: Tab, node: Node, rank: int = 0) -> str:
        """In the mentat file's own small language."""
        said, parts, no = node.said, node.parts, No(f"a formula in mentat has nothing for {self.script.source(node, 60)}")
        go = lambda n, r=0: self.formula(tab, n, r)
        test = lambda n, r=0: go(n, r) if not self._finds(n) else f"({go(n)} > 0)" if r > 3 else f"{go(n)} > 0"  # a place that is found counts as true
        if node.kind == "number":
            return said
        if node.kind == "text":
            return "'" + said.replace("'", "''") + "'"
        if node.kind == "column" or node.calls("column", "ascolumn") or node.kind == "name" and node.key not in self.names:
            return f"[{self.column(tab, node)}]"
        if node.kind == "name":
            value = self.names[node.key]
            if isinstance(value, Col):
                return f"[{self.column(tab, node)}]"
            if type(value) in (int, float):
                return str(value)
            if isinstance(value, str):
                return "'" + value.replace("'", "''") + "'"
            if isinstance(value, In):
                return f"{{{self.use(value)}}}"
            raise no
        if node.kind == "sign":
            if len(parts) == 1:
                if said not in "-!":
                    raise no
                return f"-{go(parts[0], 6)}" if said == "-" else f"not {test(parts[0], 6)}"
            if said == "^" and parts[1].kind == "number" and parts[1].said in ("2", "3"):
                out = " * ".join([go(parts[0], 6)] * int(parts[1].said))
                return f"({out})" if rank > 5 else out
            if said == "^" and not any(p.kind == "sign" and p.said == "^" for p in parts):  # which of two comes first isn't sure
                return f"power({', '.join(map(go, parts))})"
            if said == "||":
                return f"join({', '.join(go(p.parts[0] if p.calls('char') and len(p.parts) == 1 else p) for p in parts)})"  # join takes numbers too
            word, own = {"|": ("or", 1), "&": ("and", 2), "==": ("=", 3), "!=": ("!=", 3), "<": ("<", 3), "<=": ("<=", 3), ">": (">", 3), ">=": (">=", 3),
                         "+": ("+", 4), "-": ("-", 4), "*": ("*", 5), "/": ("/", 5)}.get(said, ("", 0))
            if not word:
                raise no
            if len(parts) > 2 and self._moves(tab, node):  # a + b + c is one sign with three parts
                return self.formula(tab, Node("sign", "+", [Node("sign", "+", parts[:-1], node.start, node.end), parts[-1]], node.start, node.end), rank)
            if self._moves(tab, node):
                return f"later({go(parts[0])}, {'-' * (said == '-')}{go(parts[1].parts[0], 6)}, '{PERIODS[parts[1].key]}')"
            if said == "-" and self._times(tab, parts):
                out = f"days({go(parts[0])}, {go(parts[1])}) * {DAY}"
                return f"({out})" if rank > 5 else out
            out = f" {word} ".join((test if own < 3 else go)(p, own + (i > 0 or own == 3)) for i, p in enumerate(parts))
            return f"({out})" if own < rank else out
        if node.kind != "call":
            raise no
        name, n = node.key, len(parts)
        if name == "if" and n >= 3 and n % 2:
            out = go(parts[-1])
            for i in range(n - 3, -1, -2):
                out = f"if({test(parts[i])}, {go(parts[i + 1])}, {out})"
            return out
        if name == "match" and n >= 4 and n % 2 == 0:
            return f"match({', '.join(map(go, parts))})"
        first = parts[1].parts[-1] if name in ("substr", "substring") and n == 2 and parts[1].kind == "sign" and parts[1].said == "+" and parts[1].parts[0].calls("length") else parts[1] if n == 2 else None
        if name in ("substr", "substring") and n == 2 and first.kind == "number" and float(first.said) >= 1:  # what JMP does before the first letter isn't known
            return f"part({go(parts[0])}, {go(parts[1])}, length({go(parts[0])}))"
        if name == "word" and (n == 2 or n == 3 and parts[2].kind == "text" and parts[2].said):
            return f"word({go(parts[1])}, {go(parts[0])}, {go(parts[2]) if n == 3 else chr(39) + ' ' + chr(39)})"
        if name in ("year", "month", "day", "hour") and n == 1:
            if not self._time(tab, parts[0]):
                raise no
            return f"{name}({go(parts[0])})"
        if name == "dateincrement" and 2 <= n <= 4:
            return self._date_increment(tab, parts, no)
        if name in ("substr", "substring") and n == 2 and self._after_find(parts[1]):
            return f"part({go(parts[0])}, {go(parts[1])}, length({go(parts[0])}))"
        if name in ("substr", "substring") and n == 3 and not (parts[1].kind == "number" and float(parts[1].said) >= 1 or self._after_find(parts[1])) or name == "left" and n == 2 and parts[1].kind != "number":
            raise no  # what JMP does before the first letter isn't known, nor with less than no letters
        if name in ("substr", "substring") and n == 3 and not self._never_empty(parts[2]):
            raise no
        if name in ("substr", "substring") and n == 3 and parts[2].kind != "number":  # a count below 0 is the rest of the text
            text, start, count = map(go, parts)
            return f"if({count} < 0, part({text}, {start}, length({text})), part({text}, {start}, {count}))"
        if name in ("substr", "substring") and n == 3 or name == "left" and n == 2:
            return f"part({go(parts[0])}, {go(parts[1]) if n == 3 else 1}, {go(parts[-1])})"
        if self._finds(node):
            return f"find({go(parts[0])}, {go(parts[-1])})"
        if name == "power" and n == 2:
            return f"power({go(parts[0])}, {go(parts[1])})"
        if name == "exp" and n == 1:
            return f"exp({go(parts[0])})"
        if name == "char" and n == 1:
            return f"join({go(parts[0])}, '')"
        if name == "concat" and n > 1:
            return f"join({', '.join(map(go, parts))})"
        if name == "log10" and n == 1:
            return f"ln({go(parts[0])}) / ln(10)" if rank < 6 else f"(ln({go(parts[0])}) / ln(10))"
        plain = {"abs": "abs", "ismissing": "is_empty", "log": "ln", "ln": "ln", "sqrt": "sqrt", "root": "sqrt", "uppercase": "upper", "lowercase": "lower",
                 "trim": "trim", "trimwhitespace": "trim", "length": "length", "num": "number"}.get(name)
        if plain and n == 1 or name == "round" and n in (1, 2):
            return f"{plain or 'round'}({', '.join(map(go, parts))})"
        if name in ("indays", "inhours", "inminutes") and n == 1:
            return f"{go(parts[0], 5)} * {({'indays': DAY, 'inhours': 3600, 'inminutes': 60}[name])}" if rank < 6 else f"({go(parts[0], 5)} * {({'indays': DAY, 'inhours': 3600, 'inminutes': 60}[name])})"
        raise no

    def _moves(self, tab: Tab, node: Node) -> bool:
        """A time plus or minus In Days( n ) and the like."""
        p = node.parts
        if len(p) > 2 and node.said == "+":
            return all(x.kind == "call" and x.key in PERIODS for x in p[1:]) and self._formula_kind(tab, p[0]) == "time"
        return len(p) == 2 and node.said in ("+", "-") and p[1].kind == "call" and p[1].key in PERIODS and len(p[1].parts) == 1 and self._formula_kind(tab, p[0]) == "time"

    def _time(self, tab: Tab, node: Node) -> bool:
        """Whether this can be a time. A column whose kind isn't known is one from here on."""
        if node.kind == "column" or node.kind == "name" and (node.key not in self.names or isinstance(self.names[node.key], Col)):
            return self.kinds.setdefault((tab.name, self.column(tab, node)), "time") == "time"
        return self._formula_kind(tab, node) in ("time", "")

    def _date_increment(self, tab: Tab, parts: list[Node], no: No) -> str:
        """Date Increment( time, "Week", <how many=1>, <"start"> ): from the start of the week on, which is a Sunday in JMP. "actual" keeps the
        time of day. What it does to the 31st in a shorter month isn't known, nor what less than a whole unit gives."""
        time, unit, *more = parts
        if not self._time(tab, time) or any(p.kind != "text" for p in (unit, *more[1:])) or (unit := unit.said.strip().lower()) not in UNITS:
            raise no
        how = more[1].said.strip().lower() if more[1:] else "start"
        many = more[0] if more else None
        less = bool(many and many.kind == "sign" and many.said == "-" and len(many.parts) == 1)
        number = many.parts[0] if less else many
        if how not in ("start", "actual") or number and not (number.kind == "number" and float(number.said).is_integer()) or how == "actual" and unit in UNITS[-3:]:
            raise no
        count = int(float(number.said)) * (-1 if less else 1) if number else 1
        out = self.formula(tab, time)
        if how == "start":
            if unit == "week" and WEEKS not in self.found.left_out:
                self.add(self.found.left_out, WEEKS)
                self.put(self.found.lines, WEEKS, self.at)
            out = f"start({out}, '{'sunday' if unit == 'week' else unit}')"
        return f"later({out}, {count}, '{unit}')" if count else out

    def _finds(self, node: Node) -> bool:
        """Contains( text, "y" ), or Munger( text, 0, "y" ), which looks for it from the start and is 0 without it."""
        p = node.parts
        return node.calls("contains") and len(p) == 2 and _some(p[1]) or node.calls("munger") and len(p) == 3 and p[1].kind == "number" and p[1].said in ("0", "1") and _some(p[2])

    def _never_empty(self, node: Node) -> bool:
        """A count of letters that is worked out from numbers, searches and lengths."""
        return node.kind == "number" or self._finds(node) or node.calls("length") and len(node.parts) == 1 or node.kind == "sign" and node.said in ("+", "-") and all(map(self._never_empty, node.parts))

    def _after_find(self, node: Node) -> bool:
        """A place that a search gives, and at least one behind it: never before the first letter."""
        return node.kind == "sign" and node.said == "+" and len(node.parts) == 2 and self._finds(node.parts[0]) and node.parts[1].kind == "number" and float(node.parts[1].said) >= 1

    def _times(self, tab: Tab, parts: list[Node]) -> bool:
        """Whether these are two times. JMP counts the seconds between them, and a number doesn't say that it is one."""
        if len(parts) == 2 and all(p.kind == "column" for p in parts):
            a, b = (self.column(tab, p) for p in parts)
            kinds = {self.kinds.get((tab.name, a)), self.kinds.get((tab.name, b))}
            if kinds in ({"time"}, {"time", None}):  # if the other one is a number after all, `expect` refuses the data
                for c in (a, b):
                    self.kinds.setdefault((tab.name, c), "time")
                return True
            if not kinds & {"number", "category"}:
                said = f"Are {parts[0].said} and {parts[1].said} times? Then JMP counts the seconds between them."
                self.leave(said, True, ("table", tab.name))
                self.pairs[said, tab.name] = (a, b)
        return False

    def where(self, tab: Tab, node: Node) -> list[list]:
        """Conditions that all have to hold: [column, op, value]."""
        if node.kind == "sign" and node.said == "&":
            return [w for p in node.parts for w in self.where(tab, p)]
        if node.kind == "sign" and node.said == "|":
            if len(ways := self._ways(tab, node)) == 1:
                return ways[0]
        elif node.kind == "sign" and node.said in ("==", "!=", "<", "<=", ">", ">="):
            a, b, op = *node.parts, node.said
            if a.kind != "column" and b.kind == "column":
                a, b, op = b, a, {"<": ">", "<=": ">=", ">": "<", ">=": "<="}.get(op, op)
            if a.kind == "column":
                value = self.value(b) if op != "!=" else None  # an empty cell passes that in JMP only for texts
                if isinstance(value, In):
                    self.direct.add(value.name)
                    return [[self.column(tab, a), "=" if op == "==" else op, f"{{{self.use(value)}}}"]]
                if isinstance(value, str) and value and not re.search(r"[{}]", value) or type(value) in (int, float) and abs(value) < 1e9:  # a date is a larger number
                    return [[self.column(tab, a), "=" if op == "==" else op, value]]
        raise No("mentat has no such condition for rows")

    def _ways(self, tab: Tab, node: Node) -> list[list]:
        """The conditions of which any one is enough, each as where() gives it."""
        if node.kind != "sign" or node.said != "|":
            return [self.where(tab, node)]
        each = [w for p in node.parts for w in self._ways(tab, p)]
        if all(len(w) == 1 and w[0][1] in ("=", "in") and w[0][0] == each[0][0][0] for w in each) and not any(MARK.search(str(w[0][2])) for w in each):
            return [[[each[0][0][0], "in", [v for w in each for v in (w[0][2] if w[0][1] == "in" else [w[0][2]])]]]]
        return each

    # ---- messages ----
    def _table_newcolumn(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        return self._new_column(tab, parts)

    def _table_setname(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        if parts and (title := self.plain(parts[0])):
            self.titles[key(title)] = tab

    def _table_sort(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        self.leave(f"The order of the rows: {self.script.source(message, 80)}")
        by = [c for p in parts if p.calls("by") for c in p.parts]
        new = tab if any(p.calls("replacetable") or p.kind == "name" and p.key == "replacetable" for p in parts) else self.derived(tab, self._output(parts), "sorted")
        self.put(self.sorts, new.name, (self._called(by[0]) if len(by) == 1 else "", len(self.found.tables[new.name].get("steps", []))))
        return new

    def _table_sortbycolumn(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        self.put(self.sorts, tab.name, ("", 0))
        self.leave(f"The order of the rows: {self.script.source(message, 80)}")

    def _called(self, node: Node) -> str:
        """The name of the column that a node means now, or ""."""
        if node.calls("column", "ascolumn") and node.parts:
            return self._called(node.parts[-1])
        known = self.names.get(node.key) if node.kind == "name" else None
        return known.name if isinstance(known, Col) else node.said if node.kind in ("column", "text") else ""

    def rows_by(self, tab: Tab) -> str:
        """The one column that the rows of a table go by, from a sort or the end of its query, or "" if that isn't sure."""
        table = self.found.tables[tab.name]
        by, done = self.sorts[tab.name] if tab.name in self.sorts else (ordered("\n".join(table["from"].get("sql", []))), 0)
        if any(s["step"] in ("group", "join", "append", "stack", "split") for s in table.get("steps", [])[done:]) or (tab.name, self.key(by, tab.name)) in self.gone or (tab.name, key(by)) in self.spoiled:
            return ""
        return by

    def order(self, tab: Tab) -> str:
        """The same as a column that a chart can take."""
        return self.col(tab, by) if (by := self.rows_by(tab)) else ""

    def _output(self, parts: list[Node]) -> str:
        return next((self.plain(p.parts[0]) for p in parts if p.calls("outputtable", "outputtablename", "datatablename") and p.parts), "")

    def _table_summary(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        by, made = [], [("N Rows", ["count"])]
        for p in parts:
            if p.calls("group"):
                known = {short for _, short in by}
                by += [(c.said, short) for c in p.parts if (short := self.column(tab, c)) not in known and not known.add(short)]
            elif p.calls(*STATS):
                for c in p.parts:
                    said = {"stddev": "Std Dev"}.get(p.key, p.key.capitalize())
                    made.append((f"{said}({c.said})", [STATS[p.key], self.column(tab, c)]))
            elif p.calls("n") and p.parts:
                made += [(f"N({c.said})", ["count", self.column(tab, c)]) for c in p.parts]
            elif p.calls("n", "quantiles", "range", "cv", "nmissing", "variance", "%oftotal", "stderr", "interquartilerange"):
                self.leave(f"In the summary of {tab.name}: {self.script.source(p, 80)}")
            elif not (p.calls("freq", "weight") and [key(c.said) for c in p.parts] == ["none"] or p.calls("statisticscolumnnameformat") and p.parts and key(self.plain(p.parts[0])) in ("column", "stat(column)")):
                self._known([p], OUTPUT | {"n"}, "a summary")
        if sum(p.calls("group") for p in parts) > 1:
            self.leave(f"Does the summary of {tab.name} group by all of these: {', '.join(said for said, _ in by)}? The script names them one by one.", True, ("table", tab.name))
        if not by:
            raise No("mentat's groups need a column")
        naming = next((key(self.plain(p.parts[0])) for p in parts if p.calls("statisticscolumnnameformat") and p.parts), "")
        source = tab.name
        new = self.derived(tab, self._output(parts), f"by {by[0][1]}", grouped=True)
        for said, short in by:
            self.cols[new.name][self.key(said, new.name)] = short
            if kind := self.kinds.get((source, short)):
                self.kinds[new.name, short] = kind
        columns = {}
        for said, how in made:
            inner = said[said.find("(") + 1:-1]
            if how[0] == "count" and naming == "column" and self.key(inner, new.name) in self.cols[new.name]:
                self.leave(f"In the summary of {tab.name}: {said}. The script gives it a name that another column has")
                continue
            columns[self.made(new, inner if naming == "column" and len(how) == 2 else said, "number")] = how
        self.step(new, {"step": "group", "by": [short for _, short in by], "columns": columns})
        self.closed.add(new.name)
        return new

    def _table_join(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        other = next((self.table(p.parts[0]) for p in parts if p.calls("with") and p.parts), None)
        pairs = next((p.parts for p in parts if p.calls("bymatchingcolumns")), [])
        if not other or not pairs or other.name == tab.name:
            raise No("mentat joins two tables by columns that match")
        mine, theirs = [], []
        for p in pairs:
            if p.kind != "sign" or p.said not in ("=", "=="):
                raise No("mentat joins two tables by columns that match")
            mine.append(self.column(tab, p.parts[0]))
            theirs.append(self.column(other, p.parts[1]))
        self._known(parts, JOIN_WORDS, "a join")
        if any(p.calls("dropmultiples") and 1 in self._ones(p) for p in parts):
            raise No("mentat has no such join")
        keep = next((self._ones(p) for p in parts if p.calls("includenonmatches")), (0, 0))
        if keep not in ((0, 0), (1, 0)):
            raise No("mentat keeps rows without a partner only from the first table")
        chosen = [c for p in parts if p.calls("selectwith") for c in p.parts]
        take = [self.column(other, c) for c in chosen]
        self.whole(other)
        self.hang(other.name)
        source, new = tab.name, self.derived(tab, self._output(parts), f"with {other.name}")
        link = slug(f"{source} {other.name}", self.found.links)
        self.put(self.found.links, link, {"columns": {new.name: mine, other.name: theirs}})  # the joined table starts as the first of the two
        if chosen:
            self.put(self.narrow, new.name, True)
        for c in mine:
            self.cols[new.name][next(k for k, v in self.cols[source].items() if v == c)] = c
        for c in take:
            if c in self._taken(new.name):
                raise No(f"two joined tables have a column {c}")
            self.cols[new.name][next(k for k, v in self.cols[other.name].items() if v == c)] = c
        self.step(new, {"step": "join", "with": other.name, "link": link, "take": take, "unmatched": "keep" if keep[0] else "drop"})
        if other.name not in self.closed and not chosen:
            self.leave(f"{new.name} has only those columns of {other.name} that are used later. JMP takes all")
        return new

    def _ones(self, node: Node) -> tuple:
        return tuple(int(p.said) if p.kind == "number" else -1 for p in node.parts)

    def _table_stack(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        told = {p.key: p.parts for p in parts if p.kind == "call"}
        if not told.get("columns") or not told.get("sourcelabelcolumn") or not told.get("stackeddatacolumn") or "numberofseries" in told:
            raise No("mentat stacks columns only with a name for both new ones")
        self._known(parts, OUTPUT | {"columns", "sourcelabelcolumn", "stackeddatacolumn", "nonstackedcolumns", "keep", "drop"}, "a stack")
        columns = [self.column(tab, c) for c in told["columns"]]
        name, value = self.plain(told["sourcelabelcolumn"][0]), self.plain(told["stackeddatacolumn"][0])
        new = self.derived(tab, self._output(parts), "stacked")
        self.cols[new.name] = {k: c for k, c in self.cols[tab.name].items() if c not in columns}
        self.step(new, {"step": "stack", "columns": columns, "name": self.made(new, name, "category"), "value": self.made(new, value, "number")})
        return new

    def _table_concatenate(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        own = OUTPUT | {"appendtofirsttable", "createsourcecolumn"}
        self._known([p for p in parts if p.kind not in ("name", "call") and not (p.kind == "text" and key(p.said) in own)], own, "this step")
        others = [self.table(p) for p in parts if p.kind in ("name", "call") and p.key not in own]
        if not others:
            raise No("which table it adds isn't known")
        here = any("appendtofirsttable" in (p.key, key(p.said)) and self._ones(p) != (0,) for p in parts)
        if here:
            self.away(tab)
        new = tab if here else self.derived(tab, self._output(parts), "and more")
        for other in others:
            self.whole(other)
            self.hang(other.name)
            self.step(new, {"step": "append", "with": other.name})
        return new

    def _table_selectwhere(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        tab.marked = None
        if len(parts) != 1:
            raise No("mentat has no such condition for rows")
        tab.marked = (self._ways(tab, parts[0]), False)

    def _table_clearrowselection(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        self._table_clearselect(tab, message, parts)

    def _table_clearselect(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        tab.marked = None

    def _table_close(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        self.lost = self.lost or tab is self.current
    _table_closewindow = _table_close

    def _table_invertrowselection(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        if not tab.marked:
            raise No("which rows are selected isn't known")
        tab.marked = (tab.marked[0], not tab.marked[1])

    def _rows(self, tab: Tab, keep: bool, why: str) -> None:
        if not tab.marked:
            raise No("which rows are selected isn't known")
        ways, others = tab.marked
        if keep != others and len(ways) > 1:
            raise No("mentat can't keep the rows that meet one of several conditions, only leave them out")
        self.away(tab)
        for where in ways:
            self.step(tab, {"step": "keep" if keep != others else "leave_out", "where": where, "why": why})
        tab.marked = None

    def _table_deleterows(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        if parts:
            raise No("which rows are deleted isn't known")
        self._rows(tab, False, "The script deletes these rows")

    def _table_exclude(self, tab: Tab, message: Node, parts: list[Node]) -> None:
        if parts and self._ones(message) != (1,) or not parts and tab.excluded:  # without a 1 it brings back those that are excluded
            raise No("mentat can't bring excluded rows back")
        self._rows(tab, False, "The script excludes these rows")
        self._excluded(tab)
    _table_hideandexclude = _table_exclude

    def _call_foreachrow(self, node: Node, parts: list[Node]) -> None:
        """Only the way to exclude the selected rows one by one: If( Selected( Row State() ), Excluded( Row State() ) = 1 )."""
        def state(n: Node, *names: str) -> bool:
            return n.calls(*names) and len(n.parts) == 1 and n.parts[0].calls("rowstate") and not n.parts[0].parts

        def one(n: Node) -> bool:
            return n.kind == "number" and n.said == "1"
        if len(parts) != 1 or not parts[0].calls("if") or len(parts[0].parts) != 2:
            raise self.unknown("foreachrow")
        test, then = parts[0].parts
        does = then.parts if then.kind == "block" else [then]
        if test.kind == "sign" and test.said == "==" and one(test.parts[1]):
            test = test.parts[0]
        if not state(test, "selected") or not all(d.kind == "sign" and d.said == "=" and state(d.parts[0], "excluded", "hidden") and one(d.parts[1]) for d in does) or not any(d.parts[0].key == "excluded" for d in does):
            raise self.unknown("foreachrow")
        tab = self.now()
        self._rows(tab, False, "The script excludes these rows")
        self._excluded(tab)

    def _excluded(self, tab: Tab) -> None:
        before, tab.excluded = tab.excluded, True
        self.undo.append(lambda: setattr(tab, "excluded", before))

    def _table_subset(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        self._known(parts, OUTPUT | {"selectedrows", "allrows", "columns", "allcolumns", "selectedcolumnsonly", "selectedcolumns", "suppressformulaevaluation"}, "a subset")
        chosen = not any(p.key == "allrows" and self._ones(p) != (0,) or p.calls("selectedrows") and self._ones(p) == (0,) for p in parts)
        if chosen and not tab.marked:
            raise No("which rows are selected isn't known")
        marked, new = tab.marked, self.derived(tab, self._output(parts), "part")
        if chosen:
            new.marked = marked
            self._rows(new, True, "The script takes only these rows")
        return new

    def _table_datafilter(self, tab: Tab, message: Node, parts: list[Node]) -> object:
        columns = [c for p in message.all() if p.calls("addfilter") for q in p.parts if q.calls("columns") for c in q.parts]
        if not columns:
            raise No("mentat's filters need a column")
        for c in columns:
            short = self.column(tab, c)
            self.add(self.found.filters, {"id": slug(short, {f["id"] for f in self.found.filters}), "table": tab.name, "column": short,
                                          "as": {"number": "range", "time": "dates"}.get(self.kinds.get((tab.name, short), ""), "pick")})
        self.hang(tab.name)
        if any(p.calls("where") for p in message.all()):
            self._chosen(message, tab)
            if any(p.calls("include") for p in message.all()):
                self._excluded(tab)
        tab.marked = None  # a filter selects rows itself
        return LOOK

    # ---- messages to a column ----
    def _col_setformula(self, col: Col, message: Node, parts: list[Node]) -> None:
        if not parts:
            raise No("the formula is missing")
        self._formula(col, parts[0])
    _col_formula = _col_seteachvalue = _col_setformula

    def _col_modelingtype(self, col: Col, message: Node, parts: list[Node]) -> None:
        self._kind(col.tab, col.name, message)
    _col_datatype = _col_format = _col_modelingtype

    def _col_setname(self, col: Col, message: Node, parts: list[Node]) -> None:
        said, short, cols = self.plain(parts[0] if parts else None), self.col(col.tab, col.name), self.cols[col.tab.name]
        if not said or cols.get(self.key(said, col.tab.name), short) != short:
            raise No(f"there is already a column {said}")
        if self.key(said, col.tab.name) != (old := self.key(col.name, col.tab.name)):
            self.away(col.tab, rows=False)  # a table made from this one keeps the old name
            table = col.tab.name
            cols = self.cols[table]
            del cols[old]
            self.undo.append(lambda: cols.__setitem__(old, short))
            self.gone.add((table, old))
            self.undo.append(lambda: self.gone.discard((table, old)))
            if (table, key(col.name)) in self.spoiled:
                self.spoiled.add((table, key(said)))
        self.put(cols, self.key(said, col.tab.name), short)
        before, col.name = col.name, said
        self.undo.append(lambda: setattr(col, "name", before))
        self.put(self.found.tables[col.tab.name].setdefault("labels", {}), short, said)
