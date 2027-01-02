"""What jslread.py finds in a JMP script (Found), and the part of it that follows variables, texts, windows, databases and queries."""
from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Set
from dataclasses import dataclass, field

from . import address
from .inputs import listed
from .jsl import JslError, Node, Script, key
from .scrub import GONE, _is_key, _plain, clean

Library = Mapping[str, str | list[str]]
DAY = 86400
LONGEST = 200_000  # letters of a text that a script puts together
MOST_FOLLOWED = 200_000  # words and signs of its own functions that are read where they are called
MOST_WORK = 500_000  # words and signs of its own functions looked at to follow a script
QUIET = {"namesdefaulttohere", "show", "print", "write", "wait", "clearlog", "clearglobals", "clearsymbols", "deletesymbols", "caption", "beep",
         "spacerbox", "picturebox"}
QUIET_SENT = {"deletetableproperty", "savescripttodatatable", "savescripttojournal", "renametableproperty", "evalformula", "runformulas", "clearselect", "close",
              "closewindow", "bringwindowtofront", "movewindow", "sizewindow", "setwindowsize", "journal", "optimizedisplay", "setwidth", "gotorow", "colorbycolumn",
              "markerbycolumn", "suppresseval", "showwindow", "setwrap", "setheight", "enabled", "fontcolor", "setfontsize", "setfontstyle", "framesize", "setdisplaywidth", "updatewindow"}
HOLDERS = {"vlistbox", "hlistbox", "lineupbox", "panelbox", "outlinebox", "borderbox", "tabbox", "tabpagebox", "scrollbox", "vcenterbox", "hcenterbox", "ifbox",
           "datafiltercontextbox", "vsplitterbox", "hsplitterbox"}
ASKING = {"texteditbox": "text", "numbereditbox": "number", "combobox": "choice", "radiobox": "choice", "listbox": "choice", "checkbox": "choice"}
MANY = {"for", "while", "if", "foreach", "foreachrow", "function", "expr", "try", "eval", "parse", "newwindow", "stop", "throw"}
PURE = {"concat", "concatenate", "concatitems", "evalinsert", "substitute", "char", "trim", "trimwhitespace", "num", "today", "format", "indays", "inhours", "inminutes", "if", "contains", "getdefaultdirectory"}
STARTS = {"open", "opendatabase", "executesql", "newsqlquery", "include"}  # a button with one of these, or with a chart, is an analysis of its own
MAKES = {"summary", "tabulate", "join", "split", "stack", "transpose", "subset", "runscript"}  # and with one of these it has a table of its own
CHANGES = {"deleterows", "exclude", "hideandexclude", "newcolumn", "newcolumns", "deletecolumns", "concatenate", "update", "setvalues", "setformula", "formula", "seteachvalue", "setname",
           "addrows", "recode", "datafilter", "foreachrow", "invertrowselection", "selectwhere", "clearselect"}  # what it does to a table that other buttons may use
GAP = "mentatgap"  # a name that no script has
CONTROL = ("if", "for", "while", "try", "match", "choose", "local", "foreach", "foreachrow", "eval", "evallist")  # each part can be a statement
DAY_FORMATS = {"yyyy-mm-dd", "yyyymmdd", "m/d/y", "d/m/y", "y/m/d", "mm/dd/yyyy", "dd/mm/yyyy", "yyyy/mm/dd", "ddmonyyyy", "date short"}
DATABASES = (("snowflake", "snowflake"), ("postgres", "postgres"), ("mysql", "mysql"), ("mariadb", "mysql"), ("oracle", "oracle"),
             ("sql server|native client|sqlncli|msodbcsql", address.SQLSERVER))
@dataclass
class Found:
    inputs: list[dict] = field(default_factory=list)
    tables: dict[str, dict] = field(default_factory=dict)
    links: dict[str, dict] = field(default_factory=dict)
    filters: list[dict] = field(default_factory=list)
    limits: dict[str, dict] = field(default_factory=dict)  # by table and column: low, high, target
    charts: dict[str, dict] = field(default_factory=dict)
    menu: list[dict] = field(default_factory=list)  # buttons that each start an analysis: name, and the `file` of another script (with its `path`, if the button names a folder) or `press`, for go()
    picked: bool = False  # what comes after a choice from the menu can't be told without one
    sources: dict[str, dict] = field(default_factory=dict)  # by table, what the script says of its database: kind, dsn, server, database, warehouse, ...
    sign_in: dict[str, dict] = field(default_factory=dict)  # by table, who signs in: `name`, or `asked`, the question. Never a part of the analysis
    left_out: list[str] = field(default_factory=list)  # understood, but a mentat file has no place for it
    open: list[str] = field(default_factory=list)  # questions for a person
    unread: list[dict] = field(default_factory=list)  # line, text, why
    title: str = ""  # of its first window
    places: dict[str, str] = field(default_factory=dict)  # by table, the question in `open` which file or database it comes from
    paths: dict[str, str] = field(default_factory=dict)  # by table, its file as the script writes it, with the folder. It can hold a person's name
    about: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # by question in `open`, every ("table", name) or ("input", name) it is asked for
    lines: dict[object, int] = field(default_factory=dict)  # where a sentence of left_out or open, a ("table", name), ("step", table, id) or ("chart", name) comes from
    starts: dict[object, int] = field(default_factory=dict)  # the same, as where its statement starts: a line can hold several
    hidden: bool = False  # a password was taken out of the script
    hidden_in: list[str] = field(default_factory=list)  # and out of these that it includes
    files: list[tuple[int, str]] = field(default_factory=list)  # the scripts that it includes, each with the lines before it
    includes: dict[str, tuple[str, str]] = field(default_factory=dict)  # by path as the script writes it: the file of a script that it includes, also if that isn't there, and the file that does
    looks: dict[str, str] = field(default_factory=dict)  # by path, each .jmp file that it opens, which can hold a script that then runs by itself
    shared: dict[str, dict[str, object]] = field(default_factory=dict, repr=False)  # by file in small letters: texts and numbers that a script started by a button finds in its variables. They can name who signs in, so they go nowhere else
    letters: int = 0  # of the scripts that it includes
    understood: int = 0  # statements, of which `partly` have a line in left_out or open
    partly: int = 0
    script: Script | None = field(default=None, repr=False)
    ran: list[Node] = field(default_factory=list, repr=False)  # the statements that were understood, for jslcount.py
    skipped: list[Node] = field(default_factory=list, repr=False)  # and those that weren't
    uncounted: bool = False  # it runs something that isn't there to be read, so nobody knows how much there is

    @property
    def statements(self) -> int:
        return self.understood + sum(u["statements"] for u in self.unread)

    def where(self, line: int) -> str:
        above, file = next(((n, f) for n, f in reversed(self.files) if line > n), (0, ""))
        return f"line {line - above}" + (f" of {file}" if file else "")


class No(Exception):
    """Why a part can't be read."""


@dataclass(eq=False)
class Tab:
    """A data table in a variable. Its name changes when the script takes rows out of a table that something else already uses."""
    name: str
    marked: tuple | None = None  # selected rows: the conditions, and whether they are all others
    file: str = ""  # the path of the .jmp file that it was opened from, which can hold scripts
    excluded: bool = False  # some rows are left out here that JMP keeps in the table and only passes over


@dataclass(eq=False)
class Col:
    tab: Tab
    name: str


@dataclass(eq=False)
class In:
    """What a person fills in."""
    name: str
    ask: str
    type: str
    start: object = ""
    choices: list[str] = field(default_factory=list)
    empty: str = ""
    box: str = ""  # its kind, as in ASKING
    place: int = 0  # where it starts in the script


@dataclass(frozen=True)
class Several:
    """What a person types as several values with commas between them. `between`: what the script puts there instead, or None while it is a list."""
    asked: In
    between: str | None = None


@dataclass(frozen=True)
class Pick:
    """The number of the choice that a person takes, from 1 on."""
    asked: In


@dataclass(frozen=True)
class Marks:
    """The choices with a tick, of a Check Box."""
    asked: In


@dataclass(frozen=True)
class Tick:
    """Whether this choice of a Check Box has one."""
    asked: In
    number: int


@dataclass(eq=False)
class Kept:
    """What the script keeps to run later: a Function with the names it takes and those of its own, or an Expr."""
    body: Node
    takes: list[str] | None = None  # None: an Expr
    own: set[str] = field(default_factory=set)
    all_own: bool = False  # {Default Local}

    def names(self) -> set[str]:
        """What it has for itself."""
        own = self.own | set(self.takes or ())
        if self.all_own:
            own |= {n.key for one in self.body.all() if one.kind == "sign" and one.said in ("=", "||=", "+=", "-=", "*=", "/=") for n in one.parts[0].all() if n.kind == "name" and not n.key.startswith("::")}
        return own


@dataclass(frozen=True)
class Day:
    """The day of the run, some days before or after."""
    days: int
    odd: bool = False  # the script writes it in another way than 2026-01-31


@dataclass(frozen=True)
class Gap:
    """A piece of a text that isn't known, as the script writes it."""
    said: str


class Folder(Gap):
    """The start of a path: the script's own folder, ./, or one that JMP knows by a name."""


@dataclass(eq=False)
class Only:
    """A piece of a text that falls away when the choice that means all is taken."""
    asked: In
    parts: list
    empty: str = ""  # that choice


@dataclass(eq=False)
class Window:
    boxes: dict
    buttons: dict[int, Node] = field(default_factory=dict)  # by id, those with a script of their own


class Text(list):
    """A text with pieces that aren't plain: In, Day, Only, Gap. Only _join makes one, and nothing changes it afterwards."""
    size = 0  # its letters, with 100 for each other piece


COUNT, LOOK, FILE, BUTTON = object(), object(), object(), object()  # a number of rows, a chart or window on the screen, a file that a person picks, OK or Cancel


def _guard(node: Node) -> Node | None:
    """The Return of `If( N Rows( dt ) == 0, ...; Return() )`: a chart needs rows anyway, so what comes after it is read as if there were some."""
    if not node.calls("if") or len(node.parts) != 2 or node.parts[0].kind != "sign" or node.parts[0].said != "==":
        return None
    rows, none = node.parts[0].parts
    last = node.parts[1].parts[-1] if node.parts[1].kind == "block" and node.parts[1].parts else node.parts[1]
    return last if rows.calls("nrows", "nrow") and none.kind == "number" and none.said == "0" and last.kind in ("call", "name") and last.key == "return" else None


def _starter(does: Node) -> Node:
    return Node("call", "Button Box", [does, does], does.start, does.end)


def _asks_nothing(option: Node) -> bool:
    """<<Set Icon( "x" ) and its like, not one that holds a script."""
    return option.kind == "send" and len(option.parts) == 1 and not any(n.kind in ("call", "block", "sign", "send", "unread") for q in option.parts[0].parts for n in q.all())


def _button(box: Node) -> Node:
    """A button whose script stands in <<Set Function( Function( {this}, ... ) ) or <<Set Script( ... ), as if it stood behind its name."""
    for p in reversed(box.parts):  # the last one counts, and not what stands behind the name
        held, does = p.parts[0] if p.kind == "send" and len(p.parts) == 1 else p, None
        if held.calls("setscript") and len(held.parts) == 1:
            does = held.parts[0]
        elif held.calls("setfunction") and len(held.parts) == 1 and (f := held.parts[0]).calls("function") and len(f.parts) == 2 and f.parts[0].kind == "list" and len(f.parts[0].parts) < 2:
            does = f.parts[1]
        if does:
            return Node(box.kind, box.said, [*box.parts[:1], *(o for o in box.parts[1:] if _asks_nothing(o)), does], box.start, box.end, box.deep)
    return box


def _here(script: Script) -> bool:
    return any(s.calls("namesdefaulttohere") and [p.said for p in s.parts] != ["0"] for s in script.statements)


def _body(script: Script, name: str) -> list[Node] | None:
    """The statements of a script that a .jmp file keeps as Its Name( ... ) or New Script( "Its name", ... ), if that is its name."""
    if len(script.statements) != 1 or (one := script.statements[0]).kind != "call" or not one.parts:
        return None
    if one.key == "newscript" and one.parts[0].kind == "text":
        return one.parts[1:] if key(one.parts[0].said) == key(name) else None
    return one.parts if one.key == key(name) else None


def mixes(before: str, script: str) -> bool:
    """Whether the two together hold a password that can't be seen in one of them alone. Both are cleaned already."""
    return clean(both := f"{before}\n;\n{script}") != both


def slug(name: str, taken: object = (), other: str = "table") -> str:
    """A name as the mentat file wants it: small letters, digits and _."""
    plain = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or other
    plain = (plain if plain[0].isalpha() else f"{other[0]}_{plain}")[:36].rstrip("_")
    n, out = 2, plain
    while out in taken:
        out, n = f"{plain}_{n}", n + 1
    return out


class Reader:
    charts: set[str] = set()  # names of charts and analyses
    file = ""

    def __init__(self, script: Script, library: Library | None = None, names: Mapping[str, object] | None = None, itself: str = ""):
        """`library`: the scripts that this one can include, by file name in small letters, and by path_key() for a .jmp file the list of those in it. `names`: the variables that it finds. `itself`: its own file name."""
        self.script, self.found, self.names = script, Found(hidden=script.hidden), dict(names or {})
        self.library, self.parts, self.within = library or {}, {}, [itself.lower()]
        self.given = "".join('{} = "{}";\n'.format(name, str(value).replace('"', '\\!"')) for name, value in self.names.items())
        if mixes(self.given, script.text):
            self.given, self.names = "", {}
        self.folder: str | Folder = Folder("./")  # what Get Default Directory() gives
        self.held: list[Script] = []  # those of `parts` that a .jmp file keeps
        self.inner = ""  # the title of the first window in the scripts that it includes
        self.touched: set[str] = set()  # variables that a button sets
        self.chosen: set[str] = set()  # questions whose answer is what the menu starts
        self.own: dict[str, dict[int, Node]] = {}  # by name, what the script keeps to run later: a Function, an Expr, or another name of one
        self.inside: dict[int, set[str]] = {}  # what each of those names
        self.ran: dict[int, int] = {}  # and the turn at which what it changes was forgotten last
        self.turn = self.work = 0  # a turn ends when a statement changes what is known
        self.titles: dict[str, Tab] = {}
        self.cols: dict[str, dict[str, str]] = {}  # by table: a column as JMP finds it, and its name here
        self.asked: list[In] = []
        self.waiting: dict[int, Node] = {}  # buttons of a layout in a variable that no window shows yet
        self.used: set[str] = set()  # inputs that something uses, and tables that something hangs on
        self.direct: set[str] = set()  # inputs that a query or a condition compares with, whatever is chosen
        self.single: set[str] = set()  # inputs that are one value somewhere, so they can't be a list
        self.signs: list[In] = []  # what a person fills in only to sign in
        self.who: list[In] = []  # who that is
        self.odd: list[In] = []  # days that the script writes in another way than 2026-01-31
        self.press: tuple = ()  # the start of each pressed button, and for a choice that is taken the start of its box and its number
        self.following: list[Kept] = []
        self.followed = self.nested = self.kept_count = 0  # words read that way, statements inside each other, and functions that the script makes
        self.sure: dict[Kept, tuple[int, bool]] = {}  # by Kept, how many functions there were, and whether it can be followed
        self.filed = False  # a choice starts another script
        self.starting: list[str] = []  # the scripts of that choice, until something comes after them that they can change
        self.pressing = False  # one of those is being read
        self.later: list[tuple[list[Node], bool, list[str]]] = []  # by window that doesn't wait, its buttons, whether a pressed one opened it, and the scripts around it: nobody can press one before the script is through
        self.told: dict[int, tuple[list[Node], bool]] = {}  # by where a Parse( ... ) stands, what _told says
        self.part, self.undo = False, []
        self.on: tuple[str, str] | None = None  # what the questions are about that come up now
        self.at = 0  # the line of the statement that is read
        self.begin = 0  # and where it starts
        self.hint = ""  # the variable that gets the value: a name for a table without a title

    def go(self, press: tuple = ()) -> Found:
        """`press`: which buttons of a menu are pressed, as `menu` names them. Without it the analyses that a menu starts stand only there."""
        self.press, self.found.script = press, self.script
        for node in self._merged(self.script.statements):
            self.run(node)
        while self.later:
            *window, self.within = self.later.pop(0)
            self._press(*window)
        self._finish()
        self.found.title = self.found.title or self.inner * bool(self.found.menu)
        for file in self.found.shared:  # one that another script of the menu sets depends on what was pressed before
            self.touched |= {key(name) for name in re.findall(r"::\s*([^\W\d][\w ]*?)\s*(?:\|\||[-+*/])?=(?!=)", str(self.library.get(file, "")))}
        for file, names in self.found.shared.items():
            self.found.shared[file] = {name: value for name, value in names.items() if name.lstrip(":") not in self.touched}
        return self.found

    def _start(self, name: str, button: Node) -> None:
        """A choice of the menu that starts another script, with the variables as they are now."""
        started = self._started(button)
        alone, names = started.pop("alone", ""), {}
        for n, value in self.names.items():
            if n.startswith("::"):
                names[n] = value
            elif not alone and not _here(self.script):
                names |= {n: value, f"::{n}": self.names.get(f"::{n}", value)}
        self.found.shared.setdefault(started["file"].lower(), {n: value for n, value in names.items() if type(value) in (str, int, float)})
        self.add(self.found.menu, {"name": name, **started})

    # ---- statements ----
    def run(self, node: Node) -> None:
        if node.kind == "block":
            for one in self._merged(node.parts):
                self.run(one)
            return
        if node.kind == "nothing":
            return
        line, begin, self.at, self.begin = self.at, self.begin, self.script.line(node), node.start
        self.nested += 1
        self._learn(node)
        call = self._follows(node)
        if not call and not (node.kind == "sign" and node.said == "=" and (node.parts[1].calls("function", "expr") or node.parts[1].kind == "name" and isinstance(self.names.get(node.parts[1].key), Kept))):  # to keep it runs nothing
            self._runs(node)
        outside, self.part, before, self.undo = self.part, False, self.undo, []
        try:
            if self.starting and any(n.kind in ("call", "name") and n.key in STARTS | MAKES | CHANGES | self.charts for n in node.all()):
                files, self.starting = self.starting, []
                self.undo.append(lambda: setattr(self, "starting", files))
                for file in files:
                    self._not_read(file)
            if call:
                self._follow(node, *call)
            elif isinstance(self.value(node), Only) and not (node.kind == "sign" and node.said in ("=", "||=")):
                raise No("which way it goes is only known when the script runs")
            self.found.understood += 1
            self.found.partly += self.part
            self.found.ran.append(node)
            self.turn += 1
        except No as e:
            for back in reversed(self.undo):
                back()
            self.turn += bool(self.undo)
            self.skip(node, str(e))
        self.part, self.undo, self.at, self.begin = outside, before, line, begin
        self.nested -= 1

    def skip(self, node: Node, why: str) -> None:
        parses = [n for n in node.all() if n.calls("parse")]
        now = bool(parses) and not any(n.calls("function", "expr", "buttonbox") for n in node.all()) and not self._named(node) & self.own.keys()
        known = {k: v for k, v in self.names.items() if k.lstrip(":") not in self._sets(node)} if now else {}
        for n in parses:  # what the variables hold now counts only for now
            self.told.pop(n.start, None)
            self._told(n, known)
        self._forget(node)
        self._runs(node, True)
        for n in parses:
            self.told.pop(n.start, None)
        self.found.skipped.append(node)
        self.found.unread.append({"line": self.script.line(node), "text": self.script.source(node), "why": why, "statements": _size(node)})

    def _forget(self, node: Node) -> None:
        if hidden := next((n for n in node.all() if n.calls("parse") and not self._told(n)[1] or n.kind == "unread" and "parse" in self.script.loose(n)[0]), None):
            self.found.uncounted = True
            self.leave(f"What does the script run here: {self.script.source(hidden, 80)}? It is made while it runs, and it can change what comes after.", ask=True)
        gap = Gap(self.script.source(node, 80))
        for name in self._sets(node):
            for same in (name, f"::{name}"):  # with and without :: it can be one variable
                if same == name or same in self.names:
                    self.names[same] = gap

    def _told(self, node: Node, names: Mapping[str, object] | None = None) -> tuple[list[Node], bool]:
        """The statements in the text of Parse( "..." ), and whether they show all that it does. A piece that isn't known stands in them as GAP, which may be a value or a column.
        `names`: the variables, where it surely runs with those."""
        if node.start not in self.told:
            pieces = [_written(p, names or {}) for p in node.parts]
            try:
                told = Script(pieces[0]).statements if len(pieces) == 1 and pieces[0] is not None else None
            except JslError:
                told = None
            inside = [n for one in told or () for n in one.all()]
            runs = told is not None and not any(
                n.kind == "unread" or n.calls("parse", "function", "expr", "include") or GAP in n.key and n.kind == "call" or any(GAP in q.key for p in _set_in(n) for q in p.all())
                or (n.kind == "block" or n.calls(*CONTROL)) and any(p.kind == "name" and GAP in p.key for p in n.parts) for n in inside) and not any(GAP in n.key for n in told)
            self.told[node.start] = [one for one in told or () if not any(n.kind == "unread" or n.calls("parse") for n in one.all())], runs
        return self.told[node.start]

    def _sets(self, node: Node) -> set[str]:
        """The variables that get a value in it, without ::."""
        out: set[str] = set()
        for one in node.all():
            if one.kind == "sign" and one.said in ("=", "||=", "+=", "-=", "*=", "/=", "++", "--") and one.parts:
                out |= {n.key.lstrip(":") for n in one.parts[0].all() if n.kind == "name" or n.kind == "column" and n.parts and not isinstance(self.names.get(n.parts[0].key), Tab)}
            elif one.calls("substituteinto", "insertinto", "concatto", "removefrom") and one.parts:
                out.add(one.parts[0].key.lstrip(":"))
            elif one.calls("substitute") and any(self._sets(one.parts[0]) & self._named(old) for old in one.parts[1::2]):  # Substitute( Expr( a = 5 ), Expr( a ), Expr( sql ) )
                out |= {name for new in one.parts[2::2] for name in self._named(new)}
            elif one.calls("parse"):
                out |= {name for told in self._told(one)[0] for name in self._sets(told)}
            elif one.kind == "unread":
                out |= set(self.script.loose(one)[1])
        return out

    def _named(self, node: Node, buttons: bool = True) -> set[str]:
        """The variables and functions that it names, without ::. Without `buttons`: not those in the scripts of its buttons."""
        out: set[str] = set()
        for one in node.all() if buttons else _pruned(node):
            if one.kind in ("name", "call") or one.kind == "column" and one.parts:  # here:f is a name too
                out.add(one.key.lstrip(":"))
            elif one.kind == "text" and "^" in one.said:  # Eval Insert( "^f()^" )
                out |= {key(w) for piece in one.said.split("^")[1::2] for w in re.findall(r"[^\W\d][\w ]*+", piece)}
            elif one.kind == "unread":
                out |= self.script.loose(one)[0]
            if one.calls("parse"):
                out |= {name for told in self._told(one)[0] for name in self._named(told)}
        return out

    def _learn(self, node: Node) -> None:
        """The functions and expressions of the script's own that it makes."""
        for one in node.all():
            if one.kind == "unread":
                words, sets = self.script.loose(one)
                if sets and words & {"function", "expr", "parse"}:
                    self.own.setdefault(sets[0], {})[id(one)] = one
                    self.kept_count += 1
            elif one.kind == "sign" and one.said == "=" and len(one.parts) == 2 and any(
                    n.calls("function", "expr") or n.kind in ("name", "column") and n.key.lstrip(":") in self.own for n in one.parts[1].all()) or one.kind == "sign" and one.said == "=" and len(one.parts) == 2 and _keeps(one.parts[1]):
                for n in one.parts[0].all():
                    if n.kind == "name" or n.kind == "column" and n.parts:
                        self.own.setdefault(n.key.lstrip(":"), {})[id(one)] = one.parts[1]
                        self.kept_count += 1

    def _follows(self, node: Node) -> tuple[Node | None, Kept, list[Node]] | None:
        """For f( a, b ), x = f( a ), an Expr's name or Eval( it ), as a statement: what gets the value, what runs, and with what. None where that isn't sure."""
        to, call = node.parts if node.kind == "sign" and node.said == "=" and node.parts[0].kind == "name" else (None, node)
        if call.calls("eval") and len(call.parts) == 1 and call.parts[0].kind == "name":
            call = call.parts[0]
        kept = self.names.get(call.key) if call.kind in ("name", "call") else None
        if not isinstance(kept, Kept) or (kept.takes is None) != (call.kind == "name") or kept.takes is not None and len(kept.takes) != len(call.parts):
            return None
        if kept in self.following or self.nested > 60 or not all(_pure(p) for p in call.parts) or any(self._named(p) & self.own.keys() for p in call.parts) or not self._sure(kept):
            return None
        self.followed += self.script.size(kept.body)
        return (to, kept, call.parts) if self.followed <= MOST_FOLLOWED else None

    def _sure(self, kept: Kept) -> bool:
        """Whether it runs to its end and its own names stay apart from those outside."""
        if (known := self.sure.get(kept)) and known[0] == self.kept_count:
            return known[1]
        body = kept.body.parts if kept.body.kind == "block" else [kept.body]
        end = body[-1:] if body[-1].calls("return") and len(body[-1].parts) == 1 else []
        end += [_guard(one) for one in body if _guard(one)]
        ok = not any(n.kind in ("call", "name") and n.key in ("return", "recurse") and n not in end or n.kind == "unread" and "return" in self.script.loose(n)[0] for n in kept.body.all())
        ok = ok and not any(one.kind in ("call", "name") and one.key in ("stop", "throw") for one in body)
        if ok and (own := kept.names()):
            ok = self._apart(kept) and not self._others(kept.body) & own
        self.sure[kept] = self.kept_count, ok
        return ok

    def _apart(self, kept: Kept) -> bool:
        """Whether its own names can't mean those outside: not by ::a or here:a, and with Default Local none is read before it surely has a value."""
        own = kept.names()
        if any((n.kind == "column" and n.parts or n.said.startswith("::")) and n.key.lstrip(":") in own for n in kept.body.all()):
            return False
        return not kept.all_own or self._set_first(kept.body, own, set(kept.takes or ()) | kept.own) is not None

    def _set_first(self, node: Node, own: set[str], seen: set[str]) -> set[str] | None:
        """Which of these names surely have a value after it, or None if it can read one that has none yet."""
        if node.kind == "name":
            return None if node.key in own - seen else seen
        if node.kind == "unread":
            return None if self._named(node) & (own - seen) else seen
        if node.kind == "sign" and node.said == "=" and node.parts[0].kind == "name":
            after = self._set_first(node.parts[1], own, seen)
            return None if after is None else after | {node.parts[0].key}
        in_turn = node.kind != "call" or node.calls("for", "while")
        now, ends = seen, []
        for one in node.parts:
            if (after := self._set_first(one, own, now if in_turn else seen)) is None:
                return None
            now = after
            ends.append(after)
        if node.calls("if") and len(ends) % 2 and len(ends) > 1:
            return seen | set.intersection(*ends[1::2], ends[-1])
        return seen if node.kind == "call" else now  # what else a command does with its parts, or whether it gets to them, isn't sure

    def _follow(self, node: Node, to: Node | None, kept: Kept, given: list[Node]) -> None:
        """Reads what the script keeps where it runs. Its own names mean nothing outside of it, and those outside keep what they had."""
        body = kept.body.parts if kept.body.kind == "block" else [kept.body]
        own = kept.names()
        values = dict(zip(kept.takes or (), (self._given(p) for p in given), strict=True))
        before = {name: self.names[name] for name in own if name in self.names}
        self.names |= {name: Gap(name) for name in kept.own} | values
        self.following.append(kept)
        try:
            for one in body[:-1] if to else body:
                if _guard(one) and self.true(one.parts[0]):  # raises No where it can't be told, since then the rest may never run
                    raise No("it stops here when there is no row")
                self.run(one)
            if to:
                last = body[-1].parts[0] if body[-1].calls("return") and len(body[-1].parts) == 1 else body[-1]
                self.run(Node("sign", "=", [to, last], last.start, last.end))
                value = self.names.get(to.key, Gap(to.said))
        finally:
            self.following.pop()
            for name in own:
                self.names.pop(name, None)
                if name in before:
                    self.names[name] = before[name]
        if to:
            self.names[to.key] = value

    def _given(self, node: Node) -> object:
        try:
            return self.value(node) if node.kind != "column" else Gap(node.said)  # a column's name alone means its value in one row
        except No:
            return Gap(self.script.source(node, 80))

    def _others(self, body: Node) -> set[str]:
        """All that the script's other functions name that this one can run, but for what is their own."""
        out, left, seen = set(), [n for n in self._named(body) if n in self.own], set()
        while left:
            if (name := left.pop()) not in seen:
                seen.add(name)
                kept = self.names.get(name)
                for one in self.own[name].values():
                    names = self._named(one)
                    left += [n for n in names if n in self.own]
                    out |= names - (kept.names() if isinstance(kept, Kept) and one.end >= kept.body.end >= one.start and self._apart(kept) else set())
                    self.work += self.script.size(one)
                if self.work > MOST_WORK:
                    raise JslError("The script runs its own functions too often for mentat to follow.")
        return out

    def _runs(self, node: Node, buttons: bool = False) -> None:
        """A function or an expression of the script's own that this names can run now, and all that it changes isn't known any more. What a button does comes later."""
        if not self.own:
            return
        left, seen = [n for n in self._named(node, buttons) if n in self.own], set()
        while left:
            if (name := left.pop()) in seen:
                continue
            seen.add(name)
            for number, body in list(self.own[name].items()):
                if number not in self.inside:
                    self.inside[number] = self._named(body)
                left += [n for n in self.inside[number] if n in self.own and n not in seen]
                self.work += 1 + len(self.inside[number])
                if self.ran.get(number) == self.turn:
                    continue  # nothing was understood since it was forgotten last
                self.ran[number] = self.turn
                self.work += self.script.size(body)
                self._forget(body)
            if self.work > MOST_WORK:
                raise JslError("The script runs its own functions too often for mentat to follow.")

    # Every change goes through these three, so that a statement that turns out not to be readable leaves nothing behind
    def mark(self, name: object) -> None:
        """This comes from the statement that is read."""
        self.put(self.found.lines, name, self.at)
        self.put(self.found.starts, name, self.begin)

    def put(self, box: dict, name: object, value: object) -> None:
        had, old = name in box, box.get(name)
        box[name] = value
        self.undo.append(lambda: box.__setitem__(name, old) if had else box.pop(name, None))

    def add(self, box: list, value: object) -> None:
        box.append(value)
        self.undo.append(lambda: box.remove(value))

    def hang(self, name: str) -> None:
        """Something uses this input or table."""
        if name not in self.used:
            self.used.add(name)
            self.undo.append(lambda: self.used.discard(name))

    def leave(self, said: str, ask: bool = False, about: tuple[str, str] | None = None) -> None:
        self.part = True
        if said not in (where := self.found.open if ask else self.found.left_out):
            self.add(where, said)
            self.mark(said)
        if about := about or self.on:
            self.put(self.found.about, said, [*self.found.about.get(said, []), about])

    def place(self, table: str, said: str) -> None:
        """Only a person can tell where this table comes from."""
        self.leave(said, ask=True)
        self.put(self.found.places, table, said)

    # ---- values ----
    def value(self, node: Node) -> object:
        said = node.said
        if node.kind == "text":
            return said
        if node.kind == "number":
            return float(said) if re.search(r"[.eE]", said) else int(said)
        if node.kind == "name":
            if node.key in self.names:
                if isinstance(self.names[node.key], Kept) and self.names[node.key].takes is None:
                    raise No("what it does is only known when the script runs")
                return self.names[node.key]
            if node.key in QUIET | {"stop", "throw"}:
                return None
            raise No(f"{said} isn't known")
        if node.kind == "list":
            return [self.value(p) for p in node.parts]
        if node.kind == "call":
            return self._call(node)
        if node.kind == "send" and len(node.parts) == 2:
            return self._send(node, *node.parts)
        if node.kind == "sign":
            return self._sign(node, said, node.parts)
        if node.kind == "index":
            return self._index(node)
        raise No("mentat doesn't know this command" if node.kind != "unread" else "its grammar isn't known")

    def _sign(self, node: Node, said: str, parts: list[Node]) -> object:
        if said in ("=", "||=") and parts[0].kind == "name":
            name = parts[0].key
            if said == "=":
                self.hint = parts[0].said if parts[1].kind == "call" else ""
                self.names[name] = self.value(parts[1])
            else:
                if not isinstance(had := self.value(parts[0]), (str, Text, In, Day, Only, Several, Gap)):
                    raise No("mentat can't work this out without running the script")
                self.names[name] = _join([had, self.text(parts[1])])
            if (twin := name[2:] if name.startswith("::") else f"::{name}") in self.names:  # nobody can tell whether it is the same variable
                self.names[twin] = Gap(self.script.source(node, 80))
            return self.names[name]
        if said == "||":
            return _join([self.text(p) for p in parts])
        if said in ("+", "-", "*", "/"):
            values = [self.value(p) for p in parts]
            if all(type(v) in (int, float) for v in values):
                return _count(said, values)
            if said in "+-" and len(values) == 2 and isinstance(values[0], Day) and type(values[1]) in (int, float) and values[1] % DAY == 0:
                return Day(values[0].days + int(values[1] // DAY) * (1 if said == "+" else -1))
        raise No("mentat can't work this out without running the script")

    def _index(self, node: Node) -> object:
        box = self.value(node.parts[0])
        if len(node.parts) == 2 and node.parts[1].kind == "number":
            n = node.parts[1].said
            if isinstance(box, list) and n.isdigit() and 0 < int(n) <= len(box):
                return box[int(n) - 1]
            if n == "1" and (isinstance(box, In) and box.box == "listbox" or isinstance(box, Pick) and box.asked.box == "listbox"):
                return box  # the first that is chosen
        if isinstance(box, Window) and len(node.parts) == 2 and node.parts[1].kind == "text":
            if (name := key(node.parts[1].said)) == "button":
                return BUTTON
            if name in box.boxes:
                return box.boxes[name]
        if box is LOOK:
            return LOOK
        raise No("mentat can't work this out without running the script")

    def text(self, node: Node) -> object:
        """A piece of a text; one that can't be told is a gap."""
        try:
            value = self.value(node)
        except No:
            return Gap(self.script.source(node, 80))
        return value if isinstance(value, (str, Text, In, Day, Only, Several, Gap)) else Gap(self.script.source(node, 80))

    def path(self, node: Node | None) -> str:
        """A text without gaps that names a file."""
        return self.plain(node, True).removeprefix("./").lstrip("/" if self._own_folder(node) else "")

    def _own_folder(self, node: Node | None) -> bool:
        value = self.text(node) if node else ""
        return isinstance(value, Text) and isinstance(value[0], Folder) and value[0].said == "./"

    def plain(self, node: Node | None, path: bool = False) -> str:
        """A text without gaps, for names and titles. An input stands in it as {name}."""
        value = self.text(node) if node else ""
        out = []
        for part in value if isinstance(value, Text) else [value]:
            if path and not out and isinstance(part, Folder):
                part = part.said
            if not isinstance(part, (str, In)):
                raise No("a part of this text is only known when the script runs")
            out.append(part.replace("{", "(").replace("}", ")") if isinstance(part, str) else f"{{{self.titled(part)}}}")
        return " ".join("".join(out).split())

    def titled(self, asked: In) -> str:
        self.hang(asked.name)
        return asked.name

    def use(self, asked: In, several: bool = False) -> str:
        """`several`: as a list of values. An input can't be both, but for a title."""
        if several and asked.name in self.single or not several and asked.type == "list":
            raise No(f"the script takes {asked.ask} as one value and as several")
        if several:
            before, asked.type = asked.type, "list"
            self.undo.append(lambda: setattr(asked, "type", before))
        elif asked.name not in self.single:
            self.single.add(asked.name)
            self.undo.append(lambda: self.single.discard(asked.name))
        self.hang(asked.name)
        return asked.name

    def _call(self, node: Node) -> object:
        name, parts = node.key, node.parts
        if name in QUIET:
            return None
        if go := getattr(self, f"_call_{name}", None):
            return go(node, parts)
        if name in HOLDERS | ASKING.keys() | {"textbox", "buttonbox"}:
            return self._window(node)
        if name in ("concat", "concatenate"):
            return _join([self.text(p) for p in parts])
        if name in ("char", "trim", "trimwhitespace", "num") and parts:
            value = self.value(parts[0])
            if value is COUNT or isinstance(value, In):
                return value
            if name == "char" and type(value) in (int, float) and len(parts) == 1:
                if not math.isfinite(value):
                    raise No("the number gets too large")
                return str(int(value) if value == int(value) else value)
            if name.startswith("trim") and isinstance(value, str):
                return value.strip()
        if name in ("indays", "inhours", "inminutes") and len(parts) == 1 and type(n := self.value(parts[0])) in (int, float):
            return n * {"indays": DAY, "inhours": 3600, "inminutes": 60}[name]
        raise self.unknown(name)

    def unknown(self, name: str) -> No:
        return No("mentat doesn't know this command" if name not in MANY else "what it does is only known when the script runs")

    def _call_expr(self, node: Node, parts: list[Node]) -> object:
        if len(parts) != 1:
            raise self.unknown("expr")
        return Kept(parts[0])

    def _call_function(self, node: Node, parts: list[Node]) -> object:
        own = parts[1].parts if len(parts) > 2 and parts[1].kind == "list" else []
        if len(parts) != 2 + bool(len(parts) > 2 and parts[1].kind == "list") or parts[0].kind != "list" or any(p.kind != "name" for p in parts[0].parts + own):
            raise self.unknown("function")  # one with a start value for what it takes, for example
        return Kept(parts[-1], [p.key for p in parts[0].parts], {p.key for p in own if p.key != "defaultlocal"}, any(p.key == "defaultlocal" for p in own))

    def _call_today(self, node: Node, parts: list[Node]) -> object:
        return Day(0)

    def _call_format(self, node: Node, parts: list[Node]) -> object:
        value = self.value(parts[0]) if parts else None
        said = self.value(parts[1]).lower() if len(parts) == 2 and parts[1].kind == "text" else ""
        if isinstance(value, (Day, In)) and said in DAY_FORMATS:
            if said not in ("yyyy-mm-dd", "yyyy/mm/dd", "y/m/d"):
                if isinstance(value, Day):
                    return Day(value.days, True)
                self.odd.append(value)
            return value
        raise No("mentat can't work this out without running the script")

    def _call_getdefaultdirectory(self, node: Node, parts: list[Node]) -> object:
        return self.folder

    def _call_setdefaultdirectory(self, node: Node, parts: list[Node]) -> object:
        path = self.path(parts[0] if parts else None)
        self.put(self.__dict__, "folder", Folder(path.rstrip("/\\") + "/") if path else self.folder)

    def _call_getpathvariable(self, node: Node, parts: list[Node]) -> object:
        return Folder(f"${self.plain(parts[0] if parts else None)}/")

    def _call_contains(self, node: Node, parts: list[Node]) -> object:
        marks = self.value(parts[0]) if len(parts) == 2 else None
        if isinstance(marks, Marks) and parts[1].kind == "text" and parts[1].said in marks.asked.choices:
            return Tick(marks.asked, marks.asked.choices.index(parts[1].said) + 1)
        raise self.unknown("contains")

    def _call_nrows(self, node: Node, parts: list[Node]) -> object:
        if len(parts) == 1 and isinstance(self.value(parts[0]), Tab):
            return COUNT
        raise No("mentat can't work this out without running the script")
    _call_nrow = _call_nrows

    def _call_substitute(self, node: Node, parts: list[Node]) -> object:
        if len(parts) < 3 or len(parts) % 2 == 0:
            raise No("mentat can't work this out without running the script")
        text = self.text(parts[0])
        if isinstance(text, In) and len(parts) == 3 and isinstance(new := self.value(parts[2]), str):
            return self._several(text, self.value(parts[1]), new)
        if isinstance(text, (In, Several)):
            raise No("it changes what a person types")
        if any(isinstance(p, Several) for p in (text if isinstance(text, Text) else [])) and any("," in str(self.value(p)) or "'" in str(self.value(p)) for p in parts[1::2]):
            raise No("it changes what a person types")
        for old, new in zip(parts[1::2], parts[2::2]):
            if not isinstance(what := self.value(old), str) or not what or isinstance(text, Gap):
                raise No("mentat can't work this out without running the script")
            piece, out = self.text(new), []
            for part in text if isinstance(text, Text) else [text]:
                split = part.split(what) if isinstance(part, str) else [part]
                if len(split) * len(piece if isinstance(piece, str) else "") > LONGEST:
                    raise No("the text gets too long")
                for i, one in enumerate(split):
                    out += [piece, one] if i else [one]
            text = _join(out)
        return text

    def _several(self, asked: object, at: object, between: str | None = None) -> Several:
        """`at`: the letters that each separate two values, or for a replacement the one text that does."""
        if not isinstance(asked, In) or asked.type not in ("text", "list") or not isinstance(at, str) or not at or not set(at) <= set(",;\t\r\n ") or not set(at) - {" "} or between is not None and len(at) > 1:
            raise No("it changes what a person types")
        if " " in at:
            self.leave(f"A space separates two values of {asked.ask} in the script too. In mentat only a comma, a semicolon or a new line does")
        if "," not in at:
            self.leave(f"A comma separates two values of {asked.ask} in mentat too, and in the script it doesn't")
        start = [one.strip() for one in re.split(f"[{re.escape(at)}]", str(asked.start or ""))]
        if between is not None and len(start) > 1 and "" in start or [one for one in dict.fromkeys(start) if one] != listed(str(asked.start or "")):
            self.leave(f"mentat takes the values that {asked.ask} starts with apart in another way than the script: {', '.join(listed(str(asked.start or ''))) or 'none'}")
        return Several(asked, between)

    def _call_words(self, node: Node, parts: list[Node]) -> object:
        return self._several(self.value(parts[0]) if parts else None, self.value(parts[1]) if len(parts) == 2 else " ")

    def _call_substituteinto(self, node: Node, parts: list[Node]) -> object:
        if not parts or parts[0].kind != "name":
            raise No("mentat can't work this out without running the script")
        self.names[parts[0].key] = self._call_substitute(node, parts)

    def _call_if(self, node: Node, parts: list[Node]) -> object:
        """Only where the answer is known: a table with rows, a window that wasn't cancelled, two plain values."""
        if self._ticked(node, parts) or self._pick(node, parts):
            return None
        for i in range(0, len(parts) - 1, 2):
            if (piece := self._choice(parts[i], parts[i + 1:])) is not None:
                return piece
            if self.true(parts[i]):
                return self._do(parts[i + 1])
        return self._do(parts[-1]) if len(parts) % 2 else None

    def _call_match(self, node: Node, parts: list[Node]) -> object:
        """Match( choice, 1, a, 2, b, c ) is If( choice == 1, a, choice == 2, b, c )."""
        if len(parts) < 3:
            raise self.unknown("if")
        tests = [Node("sign", "==", [parts[0], p], p.start, p.end) if i % 2 == 0 and i + 2 < len(parts) else p for i, p in enumerate(parts[1:])]
        return self._call_if(node, tests)

    def _pick(self, node: Node, parts: list[Node]) -> bool:
        """If( choice == 1, Include( "a.jsl" ), choice == 2, ... ) on a radio or combo box is a menu, if it tells its choices apart and they start something."""
        told, asked = {}, None  # by the number of a choice, what it runs
        for test, does in zip(parts[::2], parts[1::2], strict=False):
            if test.kind != "sign" or test.said != "==" or not _pure(test):
                return False
            a, b = (self._given(p) for p in test.parts)
            one, number = (a.asked, True) if isinstance(a, Pick) else (a, False)
            if not isinstance(one, In) or one.box not in ("radiobox", "combobox", "listbox") or one.type != "choice" or asked and one is not asked:
                return False
            asked = one
            if type(b) is int and number and 0 < b <= len(one.choices):
                told.setdefault(b, does)
            elif isinstance(b, str) and not number and b in one.choices:
                told.setdefault(one.choices.index(b) + 1, does)
        if not asked or len(asked.choices) < 2 or len(told) < len(asked.choices) - 1 or not any(self._reach(_starter(does))[3] for does in parts[1::2] + parts[-1:]):
            return False
        self.chosen.add(asked.name)
        self._offer(node, [(choice, told.get(i, parts[-1] if len(parts) % 2 else None), (asked.place, i)) for i, choice in enumerate(asked.choices, 1)])
        return True

    def _offer(self, node: Node, choices: list[tuple[str, Node | None, tuple[int, int]]]) -> None:
        """A menu: what each choice is called, what it runs, and what stands for it in `press`."""
        if self.filed:
            raise No("the script goes on after a choice that starts another script")
        if not self.found.picked:  # else that comes up again once the first choice is taken
            before = [a.choices[n - 1] for a in self.asked if (n := self._which(a))]
            for choice, does, press in choices:
                if file := self._file_of(_starter(does)) if does else "":
                    self.filed = True
                    if file not in self.starting:
                        self.starting.append(file)
                    self._start(" / ".join([*before, choice]), _starter(does))
                else:
                    self.add(self.found.menu, {"name": " / ".join([*before, choice]), "press": (*self.press, press)})
        self.found.picked = True
        self._forget(node)
        self._runs(node, True)

    def _tick(self, test: Node) -> Tick | None:
        """The tick that a condition looks at: If( cb << Get( 1 ), ... ), == 1 or > 0."""
        if test.kind == "sign" and (test.said, test.parts[-1].said) in (("==", "1"), (">", "0")):
            test = test.parts[0]
        return value if _pure(test) and isinstance(value := self._given(test), Tick) else None

    def _ticked(self, node: Node, parts: list[Node]) -> bool:
        """Each tick that starts something is one of a menu. In JMP several can be set, and then one starts after the other."""
        if len(parts) % 2 or len(parts) < 4 or None in (ticks := [self._tick(test) for test in parts[::2]]) or not any(self._reach(_starter(does))[3] for does in parts[1::2]):
            return False
        self.chosen |= {t.asked.name for t in ticks}
        if at := next((p[1] for p in self.press if isinstance(p, tuple) and p[0] == node.start), 0):
            uses, sets = self._reach(_starter(parts[2 * at - 1]))[:2]
            others = [t.asked.choices[t.number - 1] for t, does in zip(ticks, parts[1::2], strict=True) if does is not parts[2 * at - 1] and ((reach := self._reach(_starter(does)))[2] or reach[1] & uses - sets)]
            if others:
                self.leave(f"Other ticks can change the tables or what this one uses, and none of them is set here: {', '.join(others)}")
            self._do(parts[2 * at - 1])
        else:
            self._offer(node, [(t.asked.choices[t.number - 1], does, (node.start, i)) for i, (t, does) in enumerate(zip(ticks, parts[1::2], strict=True), 1)])
        return True

    def _asked_by(self, one: Node) -> tuple[object, object] | None:
        """What the test of If( test, does ) looks at, if a menu can hang on it, and for which choice."""
        if not one.calls("if") or len(one.parts) != 2 or self._sets(one.parts[1]) & self._named(one.parts[0]):
            return None
        test = one.parts[0]
        if tick := self._tick(test):
            return Tick, (tick.asked.name, tick.number)
        if test.kind != "sign" or test.said != "==" or not _pure(test):
            return None
        a, b = (self._given(p) for p in test.parts)
        number, a = isinstance(a, Pick), a.asked if isinstance(a, Pick) else a
        if not isinstance(a, In) or a.type != "choice" or type(b) is not (int if number else str):
            return None
        return a, b if number or b not in a.choices else a.choices.index(b) + 1

    def _merged(self, statements: list[Node]) -> Iterator[Node]:
        """The statements, but If( c == 1, a ); If( c == 2, b ) as the one If( c == 1, a, c == 2, b ), where they start something."""
        i = 0
        while i < len(statements):
            first, i = statements[i], i + 1
            same, by = [first], {}
            if asked := self._asked_by(first):
                by[asked[1]] = [*first.parts]
                while i < len(statements) and (other := self._asked_by(statements[i])) and other[0] is asked[0]:
                    test, does = statements[i].parts
                    if had := by.get(other[1]):  # both run
                        had[1] = Node("block", "", [*(had[1].parts if had[1].kind == "block" else had[1:]), does], had[1].start, does.end)
                    by.setdefault(other[1], [test, does])
                    same.append(statements[i])
                    i += 1
            if len(same) > 1 and any(self._reach(_starter(does))[3] for _, does in by.values()):
                same = [Node("call", "If", [p for parts in by.values() for p in parts], first.start, same[-1].end)]
            yield from same

    def _which(self, asked: In) -> int:
        """The number of the choice that is taken in this reading, or 0."""
        return next((p[1] for p in self.press if isinstance(p, tuple) and p[0] == asked.place), 0)

    def _do(self, node: Node) -> object:
        if node.kind in ("text", "number", "name", "list") or node.kind == "sign" and node.said not in ("=", "||="):
            return self.value(node)
        self.run(node)
        return None

    def _choice(self, test: Node, then: list[Node]) -> Only | None:
        """If( chosen == "All tools", "", " AND tool = '" || chosen || "'" )"""
        if test.kind != "sign" or test.said != "==" or len(then) != 2 or then[0].kind != "text" or then[0].said or not _pure(then[1]):
            return None
        asked, means = self.text(test.parts[0]), self.text(test.parts[1])
        if isinstance(asked, In) and asked.type == "choice" and means in asked.choices:
            rest = self.text(then[1])
            return Only(asked, list(rest) if isinstance(rest, Text) else [rest], means)
        return None

    def true(self, test: Node) -> bool:
        if test.kind == "sign" and test.said in ("==", "!=", ">"):
            a, b = (self.value(p) for p in test.parts)
            if a is COUNT and b == 0:
                return test.said != "=="
            if a is BUTTON and b in (-1, 1):
                return (b == 1) == (test.said == "==")
            if type(a) in (str, int, float) and type(b) in (str, int, float) and test.said != ">":
                return (a == b) == (test.said == "==")
        raise No("which way it goes is only known when the script runs")

    def _call_include(self, node: Node, parts: list[Node]) -> object:
        """The other script is read here, as if its statements stood in this one."""
        path = self.path(parts[0] if parts else None)
        file, name = file_name(path), file_name(path).lower()
        options = {p.parts[0].key for p in parts[1:] if p.kind == "send" and p.parts}
        text = self.library.get(name) if name.endswith(".jsl") else None
        if name.endswith(".jsl"):
            self.found.includes.setdefault(path, (file, self.within[-1]))
        if not isinstance(text, str) or options - {"newcontext", "namesdefaulttohere"} or not self._read_in(name, file, text, options):
            return self._not_read(file)
        return Gap(self.script.source(node, 80))

    def _read_in(self, name: str, file: str, text: str, options: Set[str] = frozenset(), held: str = "") -> bool:
        """Reads another script as if its statements stood here. `held`: its name in a .jmp file, where it is kept as Name( script )."""
        if name in self.within or len(self.within) > 20:
            return False
        if name not in self.parts:
            try:
                if mixes(self.given + "\n;\n".join(s.text for s in (self.script, *self.script.included)), clean(text) or ""):
                    return False
                script = self.script.include(text)
            except JslError:
                return False
            if held:
                script.statements = _body(script, held) or []
                self.held.append(script)
            self.parts[name] = script
            self.found.files.append((script.above, file))
            self.found.hidden_in += [file] * (script.hidden or bool(held) and GONE in text)
            self.found.letters += len(text)
        script = self.parts[name]
        self.followed += len(script.tokens)
        if self.followed > MOST_FOLLOWED:
            return False
        outside, alone, apart = self.names, "newcontext" in options, options or _here(script) != _here(self.script)
        if apart:  # what a plain name means on the other side isn't sure: JMP's guide doesn't tell all of it
            self.names = {n: v if n.startswith("::") or not alone else Gap(n) for n, v in outside.items()}
            before = dict(self.names)
        self.within.append(name)
        try:
            for one in self._merged(script.statements):
                self.run(one)
        finally:
            self.within.pop()
            if apart:
                new, self.names = {n: v for n, v in self.names.items() if before.get(n) is not v}, outside
                self.names |= {n: v if n.startswith("::") or not alone and n not in outside else Gap(n) for n, v in new.items()} | {n[2:]: Gap(n[2:]) for n in new if n[2:] in outside}
        return True

    def _not_read(self, file: str) -> object:
        self.found.uncounted = True
        self.leave(f"What does {file} do? The script runs it first, and it can change what comes after.", ask=True)
        return Gap(file)

    # ---- windows ----
    def _call_newwindow(self, node: Node, parts: list[Node]) -> object:
        boxes: dict[str, object] = {}
        buttons: list[Node] = []
        if parts and parts[0].kind == "text":
            if self.within[1:]:
                self.inner = self.inner or self._said(node)  # of a script that signs in, perhaps
            else:
                self.found.title = self.found.title or self._said(node)
        self._boxes(parts[1:] if parts and parts[0].kind != "send" else parts, boxes, buttons, [""])
        for button in buttons:
            self.waiting.pop(id(button), None)  # for good: also if the window fails, it is read once
            if button.parts[1:2] and not self._file_of(button):
                self._options(button.parts[1:])
        options = [p.parts[0] if p.kind == "send" and len(p.parts) == 1 else p for p in parts[1:] or parts]
        if any(p.key.startswith("modal") and [q.said for q in p.parts] != ["0"] or p.calls("type") and any("modal" in key(q.said) for q in p.parts) for p in options):  # it waits for an answer
            self._press(buttons, self.pressing)
        elif buttons:
            self.add(self.later, (buttons, self.pressing, [*self.within]))
        return Window(boxes)

    def _file_of(self, button: Node) -> str:
        """The script that a button starts, if it does nothing else."""
        return self._started(button).get("file", "")

    def _started(self, button: Node) -> dict[str, str]:
        does = [one.parts[0] if one.calls("try") and one.parts else one for p in button.parts[1:] for one in (p.parts if p.kind == "block" else [p])]
        does = [one for one in does if not (one.calls(*QUIET) or _asks_nothing(one) or one.kind == "send" and len(one.parts) == 2 and one.parts[1].key in QUIET_SENT and one.parts[0].kind == "name")]
        if len(does) != 1 or not does[0].calls("include", "open") or not does[0].parts or any(p.kind == "send" and p.parts[0].key not in ("newcontext", "namesdefaulttohere") for p in does[0].parts[1:]):
            return {}
        try:
            path = self.path(does[0].parts[0])
        except No:
            return {}
        file, opened = file_name(path), does[0].calls("open")
        return {} if not file or opened and not file.lower().endswith(".jsl") else {"file": file, **({"path": path} if file != path else {}), **({"opened": "1"} if opened else {}), **({"alone": "1"} if len(does[0].parts) > 1 else {})}

    def _pressed(self, button: Node) -> None:
        if file := self._file_of(button):
            self._start(self._said(button) or file, button)
            return
        for one in button.parts[1:]:
            if one.kind != "send" or len(one.parts) == 2 and not (one.parts[1].key in QUIET_SENT and one.parts[0].kind == "name" and one.parts[0].key not in self.names):
                self.run(one)  # but not w << Close Window, for a window that has no name yet

    def _press(self, buttons: list[Node], inside: bool) -> None:
        """The buttons of one window. Several that start an analysis are a menu, of which one is pressed. Otherwise each is, one after the other.
        `inside`: a pressed button opened the window."""
        before, self.pressing = self.pressing, inside
        reach = {b.start: self._reach(b) for b in buttons if not self._file_of(b)}
        self.touched |= {name for _, sets, *_ in reach.values() for name in sets}
        starts, named = [n for n, (*_, does) in reach.items() if does], lambda which: ", ".join(self._said(b) or f"in {self.found.where(self.script.line(b))}" for b in buttons if b.start in which)
        menu = starts and len(starts) + sum(b.start not in reach for b in buttons) > 1
        if chosen := [b for b in buttons if b.start in self.press]:
            one, self.at, self.pressing = chosen[0], self.script.line(chosen[0]), True
            uses = reach.get(one.start, [set()])[0]
            if others := [n for n, (_, sets, changes, _) in reach.items() if n != one.start and (changes or sets & uses - reach[one.start][1])]:
                self.leave(f"Other buttons of the window can change the tables or what this one uses, and none of them is pressed before it here: {named(others)}")
            buttons = [one]
        elif menu and self._hang_together([reach[n] for n in starts]):
            self.at = self.script.line(next(b for b in buttons if b.start == starts[0]))
            self.leave(f"These buttons build on each other, so here each is pressed once, in the order they stand in: {named(starts)}")
        elif menu and (self.filed or self.press and not inside):
            self.at = self.script.line(buttons[0])
            self.leave(f"Another menu of the script, from which nothing is picked here: {named([b.start for b in buttons])}")
            buttons = [b for b in buttons if b.start in reach and b.start not in starts]
        elif menu and self.found.picked:  # it comes up again once the choice is taken
            buttons = []
        elif menu:
            for b in buttons:
                if b.start in starts:
                    self.add(self.found.menu, {"name": self._said(b) or f"Button in {self.found.where(self.script.line(b))}", "press": (*self.press, b.start)})
                else:
                    self._pressed(b)
            buttons = []
        for button in buttons:
            self._pressed(button)
        self.pressing = before

    def _reach(self, button: Node) -> tuple[set[str], set[str], bool, set[str]]:
        """What it names, the variables that it sets, whether it can change a table that it didn't make, and what it starts, with the script's own functions
        that it can run."""
        names, sets, does, left, seen, table = set(), set(), set(), button.parts[1:], set(), False
        while left:
            node = left.pop()
            sets |= self._sets(node)
            for n in node.all():
                if n.kind in ("call", "name") and n.key in STARTS | MAKES | CHANGES | self.charts:
                    does.add(n.key)
                table |= n.kind == "sign" and n.said[-1] == "=" and n.said not in ("==", "!=", "<=", ">=") and any(q.kind == "column" for q in n.parts[:1])
            for name in (more := self._named(node)) - seen:
                left += self.own.get(name, {}).values()
            seen |= more
            names |= more
            self.work += self.script.size(node)
            if self.work > MOST_WORK:
                raise JslError("The script runs its own functions too often for mentat to follow.")
        return names, sets, (table or bool(does & (CHANGES | {"runscript"}))) and not does & STARTS, does - CHANGES

    def _hang_together(self, starts: list[tuple[set, set, bool, set]]) -> bool:
        """Whether one of these buttons needs what another one makes, such as Load and Draw."""
        tables = {name.lstrip(":") for name, value in self.names.items() if isinstance(value, Tab)}
        for names, sets, _, does in starts:
            others = [one for one in starts if one[0] is not names]
            if (names - sets) & set().union(*(one[1] for one in others)):
                return True
            if not does & STARTS and not names & tables and any(one[3] & STARTS for one in others):  # it draws from the table that is open
                return True
        return False

    def _options(self, parts: list[Node]) -> None:
        """<<On Close( ... ) and its like hold a script that runs when something happens."""
        for p in parts:
            if p.kind == "send" and len(p.parts) == 1 and any(n.kind in ("call", "block", "sign", "send", "unread") for q in p.parts[0].parts for n in q.all()):
                self.skip(p, "what it does is only known when the script runs")

    def _window(self, node: Node) -> object:
        if node.key in ASKING:
            return self._asks(node, node.said, "")
        boxes: dict[str, object] = {}
        found: list[Node] = []
        self._boxes([node], boxes, found, [""])
        buttons = {id(b): b for b in found if len(b.parts) > 1}
        if len(buttons) > 200:
            raise No("the script has more buttons than mentat follows")
        for number, button in buttons.items():
            self.put(self.waiting, number, button)
        return Window(boxes, buttons) if boxes or buttons else LOOK

    def _boxes(self, nodes: list[Node], boxes: dict, buttons: list, label: list[str]) -> None:
        self._options(nodes)
        for node in (_button(n) if n.calls("buttonbox") else n for n in nodes):
            name, box = "", node
            if node.kind == "sign" and node.said == "=" and node.parts[0].kind == "name":
                name, box = node.parts[0].key, _button(node.parts[1]) if node.parts[1].calls("buttonbox") else node.parts[1]
            if box.kind == "name" and isinstance(self.names.get(box.key), (In, Window)):
                label[0] = ""  # it was for this box
            if box.kind == "name" and isinstance(held := self.names.get(box.key), Window):
                boxes.update(held.boxes)
                buttons += [b for number, b in held.buttons.items() if number in self.waiting and not any(b is other for other in buttons)]
                if name:
                    self.names[name] = held
                continue
            if box.kind in ("send", "name") and len(box.parts) < 2 or box.kind in ("text", "number", "nothing") or box.calls("spacing", "ncol"):
                continue  # an option, such as <<Modal
            if box.calls("textbox"):
                if said := self._said(box):  # of two labels in a row nobody knows which box they mean
                    label[0] = "\0" if label[0] else said
            elif box.calls("buttonbox"):
                buttons.append(box)
            elif box.calls(*ASKING):
                self.names[name] = boxes[name] = self._asks(box, name, label[0])
                label[0] = ""
                continue
            elif box.calls(*HOLDERS):
                if box.calls("panelbox", "outlinebox"):
                    label[0] = self._said(box) or label[0]
                self._boxes(box.parts, boxes, buttons, label)
            else:
                self.run(node)
                continue
            if name:
                self.names[name] = LOOK

    def _said(self, box: Node) -> str:
        try:
            return self.plain(box.parts[0]) if box.parts and box.parts[0].kind != "send" else ""
        except No:
            return ""

    def _asks(self, box: Node, name: str, label: str) -> In:
        self._options(box.parts)
        kind, first = ASKING[box.key], next((p for p in box.parts if p.kind != "send"), None)
        for p in box.parts[1:]:
            if p.kind in ("call", "block", "sign", "send") and len(p.parts) > 1:
                self.skip(p, "what it does is only known when the script runs")
        name = re.sub(r"_?(edit)?_?box$", "", name[:40])
        ask = label.strip(" :\n\0") or name or "Value"
        short = slug(ask, other="input")
        asked = In(slug(short if len(short) <= 24 else name or short[:24], {a.name for a in self.asked} | {"now", "today"}, "input"), ask, kind, box=box.key, place=box.start)
        try:
            value = self.value(first) if first else ""
        except No:
            value = None
        if box.key == "listbox" and not any(p.calls("maxselected") for p in box.parts):
            self.leave(f"May several be chosen for {ask}?", True, ("input", asked.name))
        if kind == "choice":
            value = [value] if box.key == "checkbox" and isinstance(value, str) and value else value
            if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
                asked.choices, asked.start = value, value[0]
            else:
                asked.type = "text"
                self.leave(f"Which choices are there for {ask}? The script makes them while it runs.", True, ("input", asked.name))
        elif isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            asked.type, asked.start = "date", value
        elif type(value) in (str, int, float):
            asked.start = value
        elif value is not None or first:
            self.leave(f"What does {ask} start with? The script makes it while it runs.", True, ("input", asked.name))
        if len(self.asked) >= 200:
            raise No("the script asks more than mentat follows")
        self.add(self.asked, asked)
        return asked

    # ---- tables ----
    def table(self, node: Node) -> Tab:
        if isinstance(value := self.value(node), Tab):
            return value
        raise No("which table it means isn't known")

    def _table(self, title: str, source: dict) -> Tab:
        if len(self.found.tables) >= 200:
            raise No("the script makes more tables than mentat follows")
        name = slug(title or "table", self.found.tables)
        self.put(self.found.tables, name, {"from": source})
        self.mark(("table", name))
        self.put(self.cols, name, {})
        tab = Tab(name)
        if title:
            self.put(self.titles, key(title), tab)
        return tab

    def _call_createdatabaseconnection(self, node: Node, parts: list[Node]) -> object:
        return self.text(parts[0]) if parts else Gap("Create Database Connection()")

    def _call_opendatabase(self, node: Node, parts: list[Node]) -> object:
        if len(parts) < 2:
            raise No("it names no query")
        query, place = self.text(parts[1]), self.text(parts[0])
        if isinstance(query, str) and re.fullmatch(r'[\w.$#"\[\]]+', query.strip()):
            query = f"SELECT * FROM {query.strip()}"
        try:
            title = self.plain(parts[2]) if len(parts) > 2 and parts[2].kind != "name" or len(parts) > 2 and parts[2].key in self.names else ""
        except No:
            title = ""
        tab = self._table(title or self.hint, {"database": "", "sql": []})
        self.on = "table", tab.name
        try:
            self._place(tab, place, title or tab.name)
            self.found.tables[tab.name]["from"]["sql"] = self._sql(query, title or tab.name)
        finally:
            self.on = None
        return tab
    _call_executesql = _call_opendatabase

    def _call_newsqlquery(self, node: Node, parts: list[Node]) -> object:
        """JMP's own query window. Only with its SQL as a text: one that is put together from Select( ) and From( ) has none to read."""
        given = {p.key: p.parts for p in parts if p.kind == "call" and len(p.parts) == 1}
        if "customsql" not in given or "connection" not in given:
            raise No("its query is made of JMP's own parts, not of SQL")
        if len(given) != len(parts) or not given.keys() <= {"connection", "customsql", "queryname", "version", "preservesqlformatting"}:
            raise No("it has an option that mentat doesn't know")
        return self._call_opendatabase(node, [*given["connection"], *given["customsql"], *given.get("queryname", [])])

    def _table_runforeground(self, tab: Tab, node: Node, parts: list[Node]) -> None:
        """<< Run Foreground on a New SQL Query, which counts as its table from the start."""
        if parts:
            raise self.unknown("runforeground")
    _table_run = _table_runbackground = _table_runforeground

    def _place(self, tab: Tab, place: object, title: str) -> None:
        """Which database it is. Who signs in is told apart from that."""
        parts = place if isinstance(place, Text) else [place]
        said = "".join(p.replace("\0", "") if isinstance(p, str) else f"\0{i}\0" for i, p in enumerate(parts))
        said = re.sub(r"(?i)^\s*odbc:", "", said)  # so New SQL Query writes it
        pairs = {k: v for k, v in address._pairs(said).items() if v and "[removed]" not in v}
        first = lambda *names: next((pairs[n] for n in names if n in pairs), "")
        plain = lambda v: re.sub(r"\0(\d+)\0", lambda m: f"({getattr(parts[int(m[1])], 'ask', 'not known')})", v)
        if who := first("uid", "user", "user id", "username", "login"):
            asked = [getattr(parts[int(i)], "ask", "") for i in re.findall(r"\0(\d+)\0", who)]
            self.who += [parts[int(i)] for i in re.findall(r"\0(\d+)\0", who) if isinstance(parts[int(i)], In)]
            self.put(self.found.sign_in, tab.name, {"asked": asked[0]} if asked else {"name": who})
        self.signs += [p for p in parts if isinstance(p, In)]
        about = {"dsn": first("dsn"), "server": first(*address._HOSTS, "account"), "database": first(*address._DATABASES),
                 **{k: first(k) for k in ("warehouse", "schema", "role", "authenticator")}}
        told = f"{first('driver')} {about['dsn']} {about['server']} {'snowflake' if about['warehouse'] or about['authenticator'].lower() == 'externalbrowser' else ''}".lower()
        kind = about["kind"] = next((kind for words, kind in DATABASES if re.search(words, told)), "")
        self.put(self.found.sources, tab.name, known := {k: plain(v) for k, v in about.items() if v})
        name = f"{kind}/{about['server'].lower()}/{about['database'].lower()}" if kind and about["server"] and about["database"] and "\0" not in about["server"] + about["database"] else ""
        try:
            if name and kind == address.SQLSERVER:
                name = address._sqlserver(about["server"], about["database"]).name
            elif name and kind == address.SNOWFLAKE:
                name = address.read(f"snowflake://{about['server']}/{about['database']}").address.name
        except address.AddressError:
            name = ""
        self.found.tables[tab.name]["from"]["database"] = name
        if not name:
            self.place(tab.name, f"Which server and database holds {title}?" + (f" The script says: {', '.join(f'{k} {v}' for k, v in known.items())}." if known else ""))

    def _sql(self, query: object, title: str) -> list[str]:
        """The query's lines with {name} for each input, which is bound later and never put into the text."""
        holes: list[object] = []

        def flat(parts: list, sometimes: bool = False) -> str:
            out = ""
            for part in parts:
                if isinstance(part, str):
                    if re.search(r"[{}]", part):
                        self.leave(f"The query of {title} holds a {{ or }} of its own. What stands there?", ask=True)
                    out += part.replace("\0", "")
                elif isinstance(part, Only):
                    m = re.match(r"(?is)(\s*(?:and|where)\s)(.*)", rest := flat(part.parts, True))
                    if not m or part.asked.empty not in ("", part.empty) or re.search(r"(?i)\b(?:or|group|order|having|union|limit)\b|--|/\*", rest):
                        holes.append(Gap("a part that is there only sometimes"))
                        out += f"\0{len(holes) - 1}\0"
                        continue
                    self.undo.append(lambda a=part.asked, old=part.asked.empty: setattr(a, "empty", old))
                    part.asked.empty = part.empty
                    holes.append(part.asked)
                    out += f"{m[1]}(\0{len(holes) - 1}\0 IS NULL OR {m[2].strip()})"
                else:
                    if isinstance(part, In) and not sometimes:
                        self.direct.add(part.name)
                    holes.append(part)
                    out += f"\0{len(holes) - 1}\0"
            return out
        text = flat(query if isinstance(query, Text) else [query])
        if not re.match(r"(?is)(?:\s++|--[^\n]*\n|/\*.*?\*/|\()*+(?:select|with|\0)", text):
            self.leave(f"The query of {title} isn't a SELECT. mentat only reads: which query gives the same rows?", ask=True)
        if "[removed]" in text:
            self.leave(f"A password was taken out of the query of {title}. What belongs there?", ask=True)

        def fill(number: str, how: str) -> str:
            part = holes[int(number)]
            if isinstance(part, Day):
                part = self._since(part)
            if isinstance(part, Several) and how == "in" and re.fullmatch(r"'\s*,\s*'", part.between or ""):
                return f"{{{self.use(part.asked, True)}}}"
            if isinstance(part, Several):
                part = Gap(f"the values of {part.asked.ask}, put together in a way that mentat can't tell")
            if isinstance(part, Gap):
                self.leave(f"What goes into the query of {title} here: {part.said}", ask=True)
                return "{?}"
            if how == "piece":
                self.leave(f"{part.ask} is only a piece of a longer text in the query of {title}. How should the query compare it?", ask=True)
            elif how == "bare" and part.type == "text" and re.fullmatch(r"-?\d+(\.\d+)?", str(part.start)):
                part.type, part.start = "number", float(part.start) if "." in str(part.start) else int(part.start)
            elif how == "list" or how == "bare" and part.type != "number":
                self.leave(f"{part.ask} goes into the query of {title} as it is typed. Is it one value, or several with commas?", ask=True)
            return f"{{{self.use(part)}}}"

        def piece(m: re.Match) -> str:
            """A text in quotes, a comment, or an input that stands by itself."""
            if whole := re.fullmatch(r"(?i)(?:date\s*|timestamp\s*|n)?'\0(\d+)\0'", m[0]):
                return fill(whole[1], "in" if m[0][0] in "'Nn" and re.search(r"(?i)\bin\s*\(\s*$", text[max(m.start() - 40, 0):m.start()]) and re.match(r"\s*\)", text[m.end():]) else "whole")
            if m[0][0] in "-/":
                return re.sub(r"\0\d+\0", "...", m[0])  # a comment
            quoted, before = re.fullmatch(r"(?s)([nN]?)'(.*)'", m[0]), text[max(m.start() - 40, 0):m.start()]
            if "\0" in m[0] and quoted and re.search(r"(?i)(?:[=<>,]|\b(?:like|between|and|in\s*\())\s*$", before) and all(self._typed(holes[int(i)]) for i in re.findall(r"\0(\d+)\0", m[0])):
                # '%{lots}%': the input is bound by itself, and every database puts the pieces together
                split = re.split(r"\0(\d+)\0", quoted[2])
                return "CONCAT(" + ", ".join(fill(one, "text") if i % 2 else f"{quoted[1]}'{one}'" for i, one in enumerate(split) if one) + ")"
            if m[0][0] != "\0":
                return re.sub(r"\0(\d+)\0", lambda one: fill(one[1], "piece"), m[0])
            before, after = text[max(m.start() - 40, 0):m.start()], text[m.end():m.end() + 9]
            if after == " IS NULL " or re.search(r"(?i)(?:[=<>]|\b(?:between|and|top|limit))\s*$", before) and not re.match(r"[^\s;)]", after):
                return fill(m[1], "null" if after == " IS NULL " else "bare")
            return fill(m[1], "list" if re.search(r"[(,]\s*$", before) else "piece")
        text = re.sub(r'''(?is)(?:\b(?:date|timestamp)\s*|\bn)?'(?:[^']|'')*+(?:'|$)|"(?:[^"]|"")*+(?:"|$)|\[(?:[^\]]|\]\])*+(?:\]|$)|`(?:[^`]|``)*+(?:`|$)|--[^\n]*|/\*.*?(?:\*/|$)|\0(\d+)\0''', piece, text)
        lines = [line.rstrip() for line in text.expandtabs(4).splitlines() if line.strip()]
        edge = min((len(line) - len(line.lstrip()) for line in lines), default=0)
        return [line[edge:] for line in lines]

    def _typed(self, part: object) -> bool:
        """Whether the database writes this input into a text as the script does. A number can get other digits."""
        return isinstance(part, Day) and not part.odd or isinstance(part, In) and part.type != "number" and part not in self.odd

    def _since(self, day: Day) -> In:
        start = f"today-{-day.days}d" if day.days < 0 else f"today+{day.days}d" if day.days else "today"
        for a in self.asked:
            if a.type == "date" and a.start == start:
                return a
        ask = "Since" if day.days < 0 else "Until"
        self.add(self.asked, In(slug(ask, {a.name for a in self.asked}), ask, "date", start))
        return self.asked[-1]

    def _send(self, node: Node, to: Node, message: Node) -> object:
        target = self.value(to)
        if message.kind not in ("name", "call"):
            raise No("mentat doesn't know this command")
        name, parts = message.key, message.parts
        if isinstance(self.names.get(name), Tab) and isinstance(target, Col):  # Column("a") << Set Name("b") << dt
            return target
        if isinstance(target, In):
            return self._from_box(target, name, parts)
        for kind, prefix in ((Tab, "table"), (Col, "col")):
            if isinstance(target, kind) and (go := getattr(self, f"_{prefix}_{name}", None)):
                return go(target, message, parts) or target
        if name in ("settext", "settitle") and parts:  # a note in the window; what it says has to be known
            pieces = self.text(parts[0])
            if any(isinstance(p, Gap) and not re.match(r"(?i)char\(\s*n ?rows?\(", p.said) for p in (pieces if isinstance(pieces, Text) else [pieces])):
                raise No("the text that it shows is worked out while the script runs")
            return target
        if name in QUIET_SENT:
            return target
        raise self.unknown(name)

    def _from_box(self, asked: In, name: str, parts: list[Node]) -> object:
        if asked.box == "checkbox" and name in ("get", "getselected") and asked.type == "choice":
            which = self.value(parts[0]) if len(parts) == 1 else len(asked.choices) == 1 and not parts
            if name == "getselected" and not parts:
                return Marks(asked)
            if name == "getselected" or type(which) not in (int, bool) or not 0 < which <= len(asked.choices):
                raise No("which choices have a tick is only known when the script runs")
            return Tick(asked, int(which))
        if name == "getselectedindices" and asked.box == "listbox" and asked.type == "choice":
            return [at] if (at := self._which(asked)) else Pick(asked)
        if (at := self._which(asked)) and at <= len(asked.choices) and name in ("get", "gettext", "getselected"):
            said = at if name == "get" else asked.choices[at - 1]
            return [said] if asked.box == "listbox" else said
        if name == "get" and asked.box in ("radiobox", "combobox"):
            return Pick(asked)
        if name in ("gettext", "getselected") or name == "get" and asked.type == "number":
            return asked
        if name in QUIET_SENT:
            return asked
        raise No("mentat doesn't know this command")

    # ---- the end ----
    def _finish(self) -> None:
        for button in list(self.waiting.values()):
            self.skip(button, "what it does is only known when the script runs")
        for a in self.asked:
            if a.name not in self.used:
                if a.name in self.chosen or self._which(a) or a in self.signs or _is_key(_plain(a.ask)):
                    continue
                self.found.left_out.append(f"The question {a.ask}: nothing that was read uses its answer")
                continue
            if a.empty and a.name in self.direct:
                self.found.open.append(f"What happens with {a.empty} for {a.ask}? The script leaves a part of a query out then, and compares with it elsewhere.")
            one = {"name": a.name, "ask": a.ask, "type": a.type, "start": listed(str(a.start or "")) if a.type == "list" else None if a.start == a.empty and a.empty else a.start}
            if a in self.who:
                one["start"], one["type"] = ([], "list") if a.type == "list" else ("", "text")
                self.found.left_out.append(f"What {a.ask} starts with, or its choices: it is used to sign in too")
            elif a.type == "choice":
                one["choices"] = [c for c in a.choices if c != a.empty]
                if a.empty:
                    one["empty"] = a.empty
            self.found.inputs.append(one)


def _set_in(node: Node) -> list[Node]:
    """What gets a value by this sign or command itself."""
    sets = node.kind == "sign" and node.said in ("=", "||=", "+=", "-=", "*=", "/=", "++", "--") or node.calls("substituteinto", "insertinto", "concatto", "removefrom")
    return node.parts[:1] if sets else []


def _keeps(node: Node) -> bool:
    """Whether it is a Parse( ... ) that a variable keeps and that can run later. Num( Parse( "5" ) ) is a number."""
    return node.calls("parse") or (node.kind == "list" or node.calls("nameexpr", "evalexpr")) and any(map(_keeps, node.parts))


def _written(node: Node, names: Mapping[str, object]) -> str | None:
    """A text that the script writes down, with GAP for the pieces that are only known when it runs. None if nothing of it is written there."""
    if node.kind == "text":
        return node.said
    if node.kind == "name" and isinstance(value := names.get(node.key), (str, Text)):
        return "".join(p if isinstance(p, str) else GAP for p in value)
    if node.calls("evalinsert") and len(node.parts) == 1 and node.parts[0].kind == "text":
        return "".join(GAP if i % 2 else piece for i, piece in enumerate(node.parts[0].said.split("^")))
    if node.kind == "sign" and node.said == "||" or node.calls("concat", "concatenate"):
        pieces = [_written(p, names) for p in node.parts]
        return None if all(p is None for p in pieces) else "".join(GAP if p is None else p for p in pieces)
    return None


def _pruned(node: Node) -> Iterator[Node]:
    """All in it but what its buttons do."""
    left = [node]
    while left:
        yield (one := left.pop())
        left += one.parts[:1] if one.calls("buttonbox") else one.parts


def _pure(node: Node) -> bool:
    """Whether an expression only puts a value together and changes nothing."""
    for n in node.all():
        if n.kind in ("block", "apply", "unread") or n.kind == "sign" and n.said in ("=", "||=", "+=", "-=", "*=", "/=", "++", "--"):
            return False
        if n.kind == "send" and not (len(n.parts) == 2 and n.parts[1].key in ("gettext", "getselected", "getselectedindices", "get")) or n.kind == "call" and n.key not in PURE | {"get"}:
            return False
    return True


def _size(node: Node) -> int:
    """Statements in it: those in the blocks of a loop or a test count one by one."""
    return max(1, sum(len(n.parts) for n in node.all() if n.kind == "block"))


def _join(parts: list) -> object:
    size = sum(part.size if isinstance(part, Text) else len(part) if isinstance(part, str) else 100 for part in parts)
    if size > LONGEST:
        raise No("the text gets too long")
    ahead = parts[:1] if parts and isinstance(parts[0], Text) else []  # taken over whole: a script can add to one text thousands of times
    out = Text(*ahead)
    out.size = size
    for part in parts[len(ahead):]:
        for one in part if isinstance(part, Text) else [part]:
            if isinstance(one, str) and out and isinstance(out[-1], str):
                out[-1] += one
            elif not isinstance(one, str) or one:
                out.append(one)
    return "" if not out else out[0] if len(out) == 1 and isinstance(out[0], str) else out


def _count(sign: str, values: list) -> object:
    out = values[0]
    for v in values[1:]:
        if sign == "/" and not v:
            raise No("it divides by zero")
        out = out + v if sign == "+" else out - v if sign == "-" else out * v if sign == "*" else out / v
        if not (abs(out) <= 1e15):
            raise No("the number gets too large")
    if not (abs(out) <= 1e15):
        raise No("the number gets too large")
    return -out if len(values) == 1 and sign == "-" else out


def path_key(path: str) -> str:
    return re.sub(r"[\\/]+", "/", path).lower()


def file_name(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]
