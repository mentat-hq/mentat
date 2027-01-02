"""`mentat convert MENU.jsl` in the terminal: a JMP script as mentat files, one for each button if it is a menu (jslfile.py).

What only a person knows is asked, once for a server that several scripts name, or taken from --answer. Where an answer is missing there is no file,
and whatever a file lacks of its script is told. A mentat file that is already there stays, unless --replace says otherwise."""
from __future__ import annotations

import functools
import re
import shlex
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import analysis, data, duck, fetched, jmp, jslcount, odbc
from .jslbase import Library, file_name, path_key
from .jslfile import Made, _fits, convert_menu
from .readonly import ReadError
from .winsql import clean

MOST_BYTES = 4_000_000  # of a script
KINDS = {"number": "number", "text": "category", "category": "category", "time": "time", "date": "time"}
_SAID = {"number": "number", "category": "text", "time": "time"}


@dataclass
class Question:
    name: str  # as --answer takes it
    ask: str
    entry: str = ""  # the script or button that it is about, "" for one that counts for all
    key: str = ""  # a table, a column, a server or a script
    what: str = "database"  # or file, column, script
    start: str = ""  # what Enter means

    def __post_init__(self):
        self.name = clean(self.name)

    @property
    def same(self) -> str:
        """The question without the button that it is about: the next one is offered the same answer."""
        return re.sub(r" \([^()]*\)$", "", self.ask)


@dataclass
class _Answers:
    shared: dict[str, str] = field(default_factory=dict)
    own: dict[str, tuple[dict[str, str], dict[str, str]]] = field(default_factory=dict)  # by script or button: of its tables, of its columns
    before: dict[str, str] = field(default_factory=dict)  # by question, for the next one that is the same


def script(path: Path) -> str:
    """The text of a .jsl file. JMP writes UTF-8, older ones what Windows used."""
    if not path.is_file():
        raise OSError(f"There is no file {path}.")
    with path.open("rb") as f:
        data = f.read(MOST_BYTES + 1)
    if len(data) > MOST_BYTES:
        raise OSError(f"{path} is too large for a script.")
    try:
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n")


def _beside(folder: Path, path: str) -> tuple[Path | None, bool]:
    """The script that a button starts, if it lies in the menu's folder or in one below, whatever its capitals. And whether that is where the button says."""
    anywhere = bool(re.match(r"[A-Za-z]:|[\\/$~]", path))  # a path of somebody's computer
    for second, parts in enumerate((re.split(r"[\\/]+", path), [file_name(path)])):
        at = folder
        for part in parts:
            if part in ("", "."):
                continue
            if part == ".." or not at.is_dir():
                break
            if not (at := next((p for p in sorted(at.iterdir(), key=lambda p: p.name != part) if p.name.lower() == part.lower()), at / part)).exists():
                break
        else:
            if at.is_file() and at.resolve().is_relative_to(folder.resolve()):
                return at, anywhere or not second
    return None, True


@functools.cache
def _behind(dsn: str, database: str, kind: str) -> str:
    """Where Windows says that an ODBC source leads, to be offered as the answer. Nothing outside of WSL."""
    try:
        said = odbc.look_up(dsn).place(database)
        return said if said.startswith(kind) else ""
    except (ReadError, OSError):
        return ""


def _held(path: Path) -> list[str] | None:
    """The scripts that a .jmp file keeps."""
    try:
        held = jmp.scripts(path)
        return held if sum(map(len, held)) <= MOST_BYTES else [""]
    except (OSError, duck.DataError) as e:
        print(clean(str(e)), file=sys.stderr)
        return None


def _columns(places: list[Path], file: str) -> list[str] | None:
    """The names of the columns in a data file as `mentat run` finds them, which reads the same copy afterwards."""
    path = next((p for folder in places if file and (p := folder / file).is_file()), None)
    try:
        return list(data.table(path, say=lambda said: print(clean(said), file=sys.stderr)).columns) if path else None
    except (OSError, duck.DataError):
        return None


def _questions(out: dict[str, Made], answers: _Answers) -> list[Question]:
    found, seen, held = [], set(), {}
    for entry, made in out.items():
        tables, columns = answers.own.get(entry, ({}, {}))
        about = f" ({made.name})" if len(out) > 1 and made.name else ""
        for key, said in made.needs.items():
            if key not in made.shared:
                found.append(Question(f"{entry}/{key}", said + about, entry, key, "database" if key in made.found.sources else "file"))
            elif key not in seen:
                seen.add(key)
                found.append(Question(key, said, key=key, start=_behind(*made.behind[key]) if key in made.behind and key not in answers.shared else ""))
        for column, (kind, ts) in made.unsure.items():
            if column not in columns:
                found.append(Question(f"{entry}/column {column}", f"What does the column {column} of {', '.join(ts)} hold: number, text or time?{about}", entry, column, "column", _SAID[kind]))
        for t, table in (made.file or {"tables": {}})["tables"].items():  # two scripts, each with a data.csv of its own: only one can lie beside the files
            name, path = table["from"].get("file", "").lower(), re.sub(r"[\\/]+", "/", made.found.paths.get(t, "")).lower()
            if not name or not path or t in tables:
                continue
            other, where = held.setdefault(name, (entry, path))
            if where != path:
                found.append(Question(f"{entry}/{t}", f"{other} and {entry} each read a {table['from']['file']}, from different folders ({where} and {path}), and both would now read the same one. "
                                      f"What will the file for {t} be called here? If it is the same file, give the same name.{about}", entry, t, "file"))
    return found


def _take(q: Question, said: str, answers: _Answers) -> str:
    """Keeps an answer, or says why it can't be one. What a server's name should look like is told by the next reading."""
    if q.what == "column" and said.lower() not in KINDS:
        return "Say number, text or time."
    if q.what == "file" and not _fits(said := file_name(said)):
        return "Give the name of a data file, such as lots.csv."
    if not q.entry:
        answers.shared[q.key] = said
        return ""
    tables, columns = answers.own.setdefault(q.entry, ({}, {}))
    if q.what == "column":
        columns[q.key] = KINDS[said.lower()]
    else:
        tables[q.key] = said
    return ""


class _Talk:
    """Where an answer comes from: --answer first, then the person, who can leave one out."""

    def __init__(self, given: list[str], asks: bool):
        self.given, self.asks, self.used, self.passed = given, asks, set(), set()

    def answer(self, q: Question, before: dict[str, str]) -> str:
        for i, word in enumerate(self.given):
            if i not in self.used and word.lower().startswith(f"{q.name.lower()}=") and (said := word[len(q.name) + 1:].strip()):
                self.used.add(i)
                return said
        if not self.asks or q.name in self.passed:
            return ""
        start = before.get(q.same) or q.start
        print(f"\n{clean(q.ask)}", file=sys.stderr)
        try:
            print(f"[{clean(start)}] " if start else "(Enter leaves it out) ", end="", file=sys.stderr, flush=True)  # input() would write it to stdout, which can be a file
            said = input().strip() or start
        except EOFError:
            said, self.asks = "", False
            print(file=sys.stderr)
        if not said:
            self.passed.add(q.name)
        return said


def _read(start: Path, folder: Path, talk: _Talk) -> tuple[dict[str, Made], list[str], list[Question]]:
    """All scripts of the menu with every answer there is, and the questions that stay open."""
    texts: Library
    texts, gone, moved, answers = {start.name: script(start)}, set(), [], _Answers()
    look = functools.cache(functools.partial(_columns, [folder, start.parent]))
    while True:
        out, said = convert_menu(start.name, texts, answers.shared, own=answers.own, look=look)
        there, new, left = {name.lower() for name in texts}, False, []
        wanted = [(b["file"], b.get("path", b["file"]), f"the button {b['name']} starts") for made in out.values() for b in made.found.menu if "file" in b]
        wanted += [(file, path, f"{next((t for t in texts if t.lower() == by), by)} includes") for made in out.values() for path, (file, by) in made.found.includes.items()]
        tables = {path_key(path): (path, file.lower()) for made in out.values() for path, file in made.found.looks.items()}
        for at, (path, name) in tables.items():
            if at in there or at in gone:
                continue
            here, exact = _beside(start.parent, path)
            if [n for _, n in tables.values()].count(name) > 1 and not (start.parent / path).is_file():
                here = None  # two of one name from other folders: which of them lies here isn't sure
            if here and exact and (held := _held(here)) is not None:  # one that isn't there isn't asked for: only its data may matter
                texts[at], new = held, True
                there.add(at)
            elif here:
                gone.add(at)
        for file, said_path, by in wanted:
            held = file.lower().endswith(".jmp")
            at = path_key(said_path) if held else file.lower()
            if at in there or at in gone:
                continue
            (path, exact), q = _beside(start.parent, said_path), Question(file, f"Where is {file}, which {by}? Its path:", key=file, what="script")
            if not exact:
                moved.append(f"{by[0].upper()}{by[1:]} {said_path}, and there is none in the menu's folder. {file} beside the menu was read in its place.")
            while not path and (answer := talk.answer(q, {})):
                path = Path(answer).expanduser()
                if not path.is_file():
                    print(f"There is no file {clean(answer)}.", file=sys.stderr)
                    path = None
            try:
                text = (_held(path) if held else script(path)) if path else ""
                path = path if text is not None else None
            except OSError as e:
                moved.append(str(e))
                path = None
            if path:
                texts[at if held else file], new = text, True
                there.add(at)
            else:
                gone.add(at)
        if new:
            continue
        for q in _questions(out, answers):
            while answer := talk.answer(q, answers.before):
                if not (no := _take(q, answer, answers)):
                    new, answers.before[q.same] = True, answer
                    break
                print(no, file=sys.stderr)
            else:
                left.append(q)
        if not new:
            return out, moved + said, left + [Question(file, "", what="script") for file in dict.fromkeys(file for file, path, _ in wanted if gone & {file.lower(), path_key(path)})]


def _same(f: dict) -> dict:
    return {k: v for k, v in f.items() if k not in ("id", "version")}


def _write(folder: Path, f: dict, taken: set[str], replace: bool) -> tuple[Path, str, bool]:
    """Where the file is now, what to say of it, and whether it is the new one. One of the same script and name is an earlier try; any other one's name isn't touched."""
    word = re.sub(r"[\W_]+", "-", f["name"].lower()).strip("-")[:60].rstrip("-") or "analysis"
    n = 1
    while True:
        path, n = folder / (f"{word}.mentat" if n == 1 else f"{word}-{n}.mentat"), n + 1
        if path.name in taken:
            continue
        if not path.exists() and not path.is_symlink():
            said = ""
            break
        try:
            old = analysis.read(path)
        except (OSError, analysis.Bad):
            continue
        if old.get("came_from", {}).get("file") != f["came_from"]["file"] or (old["name"], old.get("menu")) != (f["name"], f.get("menu")):
            continue
        if _same(old) == _same(f):
            taken.add(path.name)
            return path, "was there already, the same", True
        if not replace:
            taken.add(path.name)
            return path, "is there already and differs, so it was left as it is. --replace writes the new one over it", False
        before = path.with_name(f"{path.name}.old")
        shutil.copyfile(path, before)
        f, said = {**f, "id": old["id"], "version": old["version"] + 1}, f"replaced the one that was there, which is now {before.name}"
        break
    analysis.write(path, f)
    taken.add(path.name)
    return path, said, True


def command(args) -> int:
    """0 if all of the script stands in files that can run, 1 if something is missing, 2 if there is no file."""
    start = Path(args.file).expanduser()
    folder = Path(args.to).expanduser() if args.to else start.parent
    talk = _Talk(args.answer, sys.stdin.isatty() and sys.stderr.isatty())
    try:
        if start.suffix.lower() != ".jsl":
            raise OSError("Give a JMP script, a file that ends in .jsl.")
        if not folder.is_dir():
            raise OSError(f"There is no folder {folder}.")
        try:
            found = _read(start, folder, talk)
        except KeyboardInterrupt:
            print("\nStopped. Nothing was written.", file=sys.stderr)
            return 2
        return _tell(*found, folder, talk, args.replace)
    except (OSError, analysis.Bad) as e:
        print(clean(str(e)), file=sys.stderr)
        return 2


def _tell(out: dict[str, Made], said: list[str], left: list[Question], folder: Path, talk: _Talk, replace: bool) -> int:
    open_ = {q.entry for q in left} - {""}  # a file with one of these would be in the way of the next try
    written, ready, taken, title, whole = {}, [], set(), "", not said and not left
    for entry, made in out.items():
        only = made.found.menu and made.left_out == ["The script only starts others"]
        if only and not made.open:
            continue
        f = made.file if entry not in open_ else None
        if made.menu != title:
            title = made.menu
            print(f"\n{clean(title)}")
        if f:
            path, how, new = _write(folder, f, taken, replace)
            written[path], whole = f, whole and new
            bases = [t["from"]["database"] for t in f["tables"].values() if "database" in t["from"]]
            if new and not made.open and all(b.partition("/")[0] in fetched.KINDS for b in bases):
                ready.append(path)
            print(f"  {clean(made.name)}: {clean(str(path))}" + (f" ({how})" if how else ""))
            if steps := jslcount.count(made.found, f):
                print(f"    {clean(str(steps))}")
        elif made.found.menu:
            print(f"  {clean(entry)}, the menu itself")
        else:
            whole = False
            print(f"  {clean(made.name)}: no file" + (", since a question below is open" if made.needs or entry in open_ else ""))
        for word, lines in (("Left out", made.left_out), ("To settle before it runs", made.open if f else [])):
            for line in lines:
                if line != "The script only starts others":
                    print(f"    {word}: {clean(line)}")
        whole = whole and not made.open
        for file in dict.fromkeys(t["from"]["file"] for t in (f or {"tables": {}})["tables"].values() if "file" in t["from"]):
            if not (folder / file).exists():
                print(f"    Put {file} into {clean(str(folder))}, where it looks for it." + (" Then convert again: a script On Open in it would count too." if file.lower().endswith(".jmp") else
                                                                                                    " Then convert again: its columns may settle the question." if any("Which of the joined tables holds" in line for line in made.open) else ""))
    for line in said:
        print(f"\n{clean(line)}")
    if names := [q for q in left if q.name]:
        print("\nTo answer what is open, run the same command again with:")
        for name, q in {q.name: q for q in names}.items():
            print(f"  --answer {shlex.quote(name + '=' + (q.start if q.what == 'database' and q.start else 'PATH' if q.what == 'script' else 'number|text|time' if q.what == 'column' else 'ANSWER'))}" + (f"   {clean(q.ask)}" if q.ask else ""))
    if odd := [word for i, word in enumerate(talk.given) if i not in talk.used]:
        whole = False
        print(f"\nNothing asked for {', '.join(clean(word.partition('=')[0]) for word in odd)}.")
    if hidden := [e for entry, made in out.items() for e in [entry.partition(": ")[0]] * made.found.hidden + made.found.hidden_in]:
        print(f"\nA password stood in {clean(', '.join(dict.fromkeys(hidden)))}. It isn't in the new files. Whoever has the script can read it, so have it changed.")
    bases = {t["from"]["database"] for f in written.values() for t in f["tables"].values() if "database" in t["from"]}
    if none := sorted(b for b in bases if b.partition("/")[0] not in fetched.KINDS):
        whole = False
        print(f"\nmentat can't run these on {', '.join(none)} yet, only on Snowflake, SQL Server and data files.")
    if ready:
        print(f"\nNext: mentat run {shlex.quote(str(ready[0]))}\nTo list them: mentat run {shlex.quote(str(folder))}")
    return 2 if not written else 0 if whole else 1
