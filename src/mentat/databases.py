"""Whether a command throws away data in a database, so that Hands-off asks first: DROP, TRUNCATE, INSERT
OVERWRITE, a DELETE or UPDATE of every row, and what the same is called in tools that don't speak SQL. Reading, adding and
changing some rows never asks, nor does CREATE OR REPLACE TABLE, daily work in a warehouse, nor a database that is only a file
(sqlite3, duckdb): `rm` on it doesn't either, and the sandbox keeps it to the folders.

It reads what stands in the command, in its heredocs, and in the SQL files it names or pipes in. When the tool gets its code
from somewhere that can't be read, it asks too. A script that connects by itself isn't seen.
"""
from __future__ import annotations

import functools
import os
import re
from pathlib import Path
from typing import NamedTuple

# Each tool, its options that name a file to run, and those that give the code ("": a word without an option).
_F, _C = "-f --file", "-c --command"
_TOOLS = {name: (files.split(), codes.split(" ") if codes else []) for names, files, codes in (
    ("psql pgcli usql", _F, _C), ("cockroach trino presto", _F, "-e --execute"), ("sqlcmd osql mssql-cli", "-i --input-file", "-Q -q --query"),
    ("snow snowsql", "-f --filename", "-q --query"), ("mysql mariadb mycli mysqlsh", "", "-e --execute"), ("clickhouse-client clickhouse", "--queries-file", "-q --query"),
    ("cqlsh beeline hive", _F, "-e --execute"), ("mongosh mongo", _F, "--eval"), ("bq", "", " "), ("influx", _F, "-execute"), ("sqlite3 duckdb", "-init -f", "-c -s"),
    ("sqlplus redis-cli valkey-cli databricks dropdb mysqladmin pg_restore mongorestore mongoimport", "", "")) for name in names.split()}
_FILE_ONLY = {"sqlite3", "duckdb"}
_ELSEWHERE = re.compile(r"(?i)\battach\b|\b(?:md|motherduck|postgres(?:ql)?|mysql):")  # but these reach a real one
# Tools that delete with a word or an option of their own. They read no code.
_OWN_WAY = {"dropdb": r"^(?!--?(?:help|version)\b)\S", "mysqladmin": r"(?:^|\s)drop\s", "bq": r"^(?:-\S+\s+)*rm\s|(?:^|\s)--?replace(?:=true)?(?=\s|$)", "mongorestore": r"--drop\b", "mongoimport": r"--drop\b",
            "pg_restore": r"(?:^|\s)(?:-[1aCeOsvx]*c[1aCdeOsvx]*|--clean)(?=\s|$)", "influx": r"^(?:bucket\s+)?delete\b", "snow": r"\bstage\s+remove\b",
            "databricks": r"\b(?:tables|schemas|catalogs|volumes)\s+delete\b"}
_NO_CODE = {"dropdb", "mysqladmin", "mongorestore", "mongoimport", "pg_restore"}
_TOOL = re.compile(r"(?i)(?<![\w-])(?:" + "|".join(sorted(map(re.escape, _TOOLS), key=len, reverse=True)) + r")(?:\.exe)?(?![\w-])")

# A comment, but a text in quotes first: '--' starts none. MySQL runs what stands in /*! */.
_COMMENT = re.compile(r"""'[^']*'|"[^"]*"|--[^\n]*|/\*(?!!).*?(?:\*/|\Z)""", re.S)
_STATEMENT = re.compile(r"(?im);|^[ \t]*go[ \t]*$")
_KIND = r"(?:table|database|schema|keyspace|column|partition|tablespace|collection|measurement|series|owned|catalog|dataset|stage)"
_GONE = re.compile(r"(?i)\bdrop\s+(?:(?:external|foreign|transient|dynamic|iceberg|hybrid)\s+)?" + _KIND + r"\b(?!\s+(?:if\s+exists\s+)?(?:#|tempdb\.))"
                   r"|\balter\s+table\b.{0,300}?\bdrop\s+(?!constraint|index|key|foreign|primary|check|default|not\b|expression|identity|row|clustering|search)"
                   r"|\btruncate\s+table\b(?!\s+#)|(?:^|['\"({\n]|\b(?:begin|then|else|do)\b)\s{0,99}truncate\s+(?!table\b|on\b|[-#(])[\w\"`\[]"
                   r"|\brestore\s+database\b.{0,300}?\breplace\b"
                   r"|\bcreate\s+or\s+replace\s+(?:transient\s+)?(?:schema|database)\b|\binsert\s+overwrite\s+(?!(?:local\s+)?directory\b)(?!(?:table\s+)?\S+\s+partition\b)"
                   r"|\bflush(?:all|db)\b|\.?\bdropDatabase['\"]?\s*[(:]|\.drop\(\s*[){]|\bdrop['\"]?\s*:\s*['\"]|\.(?:deleteMany|remove|updateMany)\(\s*(?:\{\s*\})?\s*[,)]", re.S)
_DELETE = re.compile(r"(?im)\bdelete\s+(?:top\s*\([^)]*\)\s*(?:percent\s+)?)?from\s+(?![#@])[^\s;]+|^[ \t]*delete[ \t]+(?!from\b|on\b|or\b|where\b|[#@])[\w\[\"`.]+")
_START = r"\n\s*(?:select|insert|update|delete|exec|commit|begin|end|create|alter|print|if|use|set|declare|with|merge|drop|truncate|return)\b"
_NEXT = re.compile("(?i)" + _START)
# The same for an UPDATE, whose WHERE comes after values: these are read past, with their brackets, quotes and CASE ... END.
_ROWS = re.compile(r"(?i)\bdelete\s+from\s+(?![#@])[^\s;]+"
                   r"|\bupdate\s+(?:only\s+)?(?![#@]|(?:set|of|on|as|statistics)\b)[\w.:\"`\[\]$]+(?:\s+(?:as\s+)?(?!(?:set|and|or|then|to)\b)\w+)?\s+set\s+(?:(?=\()|[^\s=(]+\s*=)"
                   r"|\balter\s+table\s+\S+\s+(?:on\s+cluster\s+\S+\s+)?(?:delete|update)\b")
_STEP = re.compile(r"""(?im)'[^']*'|"[^"]*"|\(\s*(?:1\s*=\s*1|true|1)\s*\)|[();]|^[ \t]*go[ \t]*$|""" + _START + r"""(?!\s*=)|(?<![\w\[`.@#$])(?:case|end)\b""")
_SOME = re.compile(r"(?i)\b(?:where(?!\s*(?:\(\s*)?(?:1\s*=\s*1|true|1)\s*\)?\s*(?:$|returning))|using|join|limit)\b")
_READS_IN = re.compile(r"(?im)^[ \t]*(?:\\(?:ir?|include|include_relative|\.)[ \t]+|\.read[ \t]+|:r[ \t]+|!?source[ \t]+(?=\S+\.(?:sql|cql)\b)|@@?(?=\S+\.sql\b))['\"]?([^\s;'\"]+)")

_SAYS = {"echo", "printf"}
_SHOWN = {"cat", "sed", "envsubst", "head", "tail", "grep", "tr", "sort", "tee", ""} | _SAYS  # what these pass on stands in the command or its files
_LOOKS = _SHOWN - {"tee"} | {"ls", "wc", "test", "[", "gh", "chmod", "diff", "file", "stat", "for", "cd"}  # these change no file they name
_ALONE = re.compile(r"-[AtqXx1bLnSswNBrvHE]*\w")  # psql -tAc: letters that take nothing, and a last one
_ASKED_ABOUT = {"which", "type", "man", "whereis", "command"}
_VALUE = re.compile(r"\$(\w+)|\$\{(\w+)\}")
_CAT = re.compile(r"\$\(\s*(?:cat\s|<)\s*([^\s()|;&]+)\s*\)")
_HIDES = re.compile(r"[$`*?{]|\[[^\s\[]")
_STARTS_UNSEEN = re.compile(r"(?:^|;)\s*[$`]")
_MOST = 5_000_000
UNSEEN = "it runs database code that mentat can't read first"


def _same(a: str, b: str) -> bool:
    return os.path.normpath(a) == os.path.normpath(b)


class _Part(NamedTuple):
    words: list[str]  # without the files that < and > name
    fed: list[str]
    out: list[str]
    told: list[str]  # after <<<
    piped: bool

    @property
    def prog(self) -> str:
        return Path(self.words[0]).name if self.words else ""

    def changes(self, name: str) -> bool:
        """Whether it may write the file that it names among its words."""
        looks = self.prog in _LOOKS or self.prog == "git" and self.words[1:2] in (["add"], ["status"], ["diff"], ["log"], ["show"])
        if self.prog == "sed":
            looks = not any(re.match(r"-\w*i|--in-place", w) for w in self.words)
        return not looks and any(_same(w, name) for w in self.words[1:]) and not any(Path(w).name in _TOOLS for w in self.words)


class _Unseen(Exception):
    pass


def _rest(text: str, steps: list[int]) -> str:
    """What follows of the same statement, without texts in quotes, what stands in brackets, and CASE ... END."""
    out, at, opened = [], 0, []
    for m in _STEP.finditer(text):
        steps[0] += 1
        if steps[0] > 1_000_000:  # a real file of 5 MB needs 200,000
            raise _Unseen
        if not opened:
            out.append(text[at:m.start()])
        at, t = m.end(), m[0].strip().lower()
        if t[0] in "'\"":
            continue
        if t[0] == "(" and len(t) > 1:
            out.append(" 1 " if not opened else "")
        elif t in ("(", "case"):
            opened.append(t)
        elif t == "end" and opened[-1:] == ["case"]:
            opened.pop()
        elif t == ")" and "(" in opened:
            del opened[len(opened) - 1 - opened[::-1].index("("):]
        elif t in (")", ";", "go") or not opened and (t != "end" or m[0][0] == "\n"):
            return "".join(out)
    return "".join(out) + ("" if opened else text[at:])


def _in(code: str, js: bool = False) -> str:
    """The first thing in this code that throws data away, or ""."""
    if not js:
        code = _COMMENT.sub(lambda m: m[0] if m[0][0] in "'\"" else " ", code)
    for one in _STATEMENT.split(code):
        found = _GONE.search(one) or not js and next((m for m in _DELETE.finditer(one) if not _SOME.search(_NEXT.split(one[m.end():m.end() + 9999], maxsplit=1)[0])), None)
        if found:
            return _shown(one[found.start():])
    steps = [0]
    found = None if js else next((m for m in _ROWS.finditer(code) if not _SOME.search(_rest(code[m.end():m.end() + 9999], steps))), None)
    return _shown(code[found.start():]) if found else ""


def _shown(text: str) -> str:
    return text.lstrip(" \t\n.'\"({").split("\n")[0].split(";")[0][:60].rstrip(" '\")}")


@functools.lru_cache(maxsize=256)
def _file(path: str, js: bool, _changed: int, _size: int) -> tuple[str, list[str]]:
    """What the file throws away, and the files it reads in."""
    data = Path(path).read_bytes()
    text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
    return _in(text, js), _READS_IN.findall(text)


def _files(name: str, folders: list[Path]) -> list[Path]:
    """Every file this name may mean: it isn't known for sure in which folder the command runs."""
    out = []
    for d in folders:
        try:
            path = d / Path(name).expanduser()
            if re.search(r"[*?\[]", name) and not path.is_absolute():
                out += [p for p in sorted(d.glob(name))[:500] if p.is_file()]
            elif path.is_file():
                out.append(path)
        except (OSError, ValueError, RuntimeError, NotImplementedError):  # too long, a NUL, ~nobody
            pass
    return out


def destroys(command: str, folders: list[Path], _depth: int = 0) -> str:
    """Why this command needs a card, or ""."""
    bare = re.sub(r"\\\n|['\"\\]", "", command)  # p"s"ql is psql, and what $X or a wildcard starts is only known in _look
    if not (_TOOL.search(command) or _TOOL.search(bare) or _HIDES.search(bare)):
        return ""
    try:
        return _look(command, folders, _depth)
    except _Unseen:
        return UNSEEN


def _look(command: str, folders: list[Path], depth: int) -> str:
    from . import approvals as a
    heredocs = [text for text, _ in a._heredocs(command)[1]]
    parts, given = [], {}
    for text, piped in a._commands(a.stdin_code(command)):
        try:
            tokens = a._tokenize(text)
        except ValueError:
            tokens = [(w, False) for w in text.split()]
        words, fed, out, told = [], [], [], []
        for (before, op), (w, is_op) in zip([("", False), *tokens], tokens):
            if not is_op and not (op and before == "<<"):  # that one is a heredoc's mark
                (out if op and ">" in before else fed if op and before == "<" else told if op and before == "<<<" else words).append(w)
        while words and (a._ASSIGN.match(words[0]) or words[0] in a._SHELL_KEYWORDS):
            words = words[1:]
        for w in (w for w, is_op in tokens if not is_op):
            if a._ASSIGN.match(w):
                given.setdefault(w.partition("=")[0], []).append(w.partition("=")[2])
        if words[:1] == ["for"] and words[2:3] == ["in"]:
            given.setdefault(words[1], []).extend(words[3:])
        parts.append(_Part(words, fed, out, told, piped))

    def filled(text: str) -> list[str]:
        """The text with the values that the command itself gives its variables."""
        done, todo = [], [text]
        for _ in range(50):  # then what is left still holds a $
            if not todo:
                break
            t = todo.pop()
            if m := next((m for m in _VALUE.finditer(t) if (m[1] or m[2]) in given), None):
                name = m[1] or m[2]
                todo += [t[:m.start()] + re.sub(rf"\$(?:{name}\b|\{{{name}\}})", "", v) + t[m.end():] for v in given[name]]  # Q="$Q more": without itself
            else:
                done.append(t)
        return done + todo

    def source(i: int) -> tuple[list[str], list[str]]:
        """The code, and the files with code, that the pipe up to this part passes on."""
        codes, names, j = [], [], i
        while True:
            part = parts[j]
            names += part.fed
            if part.prog in _SAYS:
                codes += [" ".join(part.words[1:]), *part.words[1:]]
            else:
                names += [w for w in part.words[1:] if not w.startswith("-") and (part.prog == "cat" or _files(w, folders))]
            if not j or not part.piped:
                break
            j -= 1
        if part.prog not in _SHOWN:
            raise _Unseen
        return codes, names

    def check(codes: list[str], names: list[str], until: int, js: bool, base: tuple = (), seen: frozenset = frozenset()) -> str:
        """What this code and these files throw away. Files that an earlier part wrote are looked at there."""
        for text in (t for c in codes for t in filled(c)):
            names = [*names, *_CAT.findall(text), *_READS_IN.findall(text)]
            if _STARTS_UNSEEN.search(_CAT.sub(" ", text)):
                raise _Unseen
            if found := _in(text, js):
                return found
        for name in (n for x in names for n in filled(x)):
            if re.search(r"[$`]", name):
                raise _Unseen
            known = _files(name, [*folders, *base])
            for k, part in enumerate(parts[:until]):
                if any(_same(name, o) for o in part.out):  # the text of a heredoc is looked at with the heredocs
                    if found := check(*source(k), k, js):
                        return found
                    known = known or [Path()]
                elif part.changes(name):
                    raise _Unseen
            if not known or len(base) > 9:
                raise _Unseen
            for path in known:
                try:
                    if path.is_file() and path.resolve() not in seen:
                        stat = path.stat()
                        if stat.st_size > _MOST:
                            raise _Unseen
                        found, more = _file(str(path), js, stat.st_mtime_ns, stat.st_size)
                        if found or more and (found := check([], more, until, js, (*base, path.parent), seen | {path.resolve()})):
                            return found
                except OSError:
                    raise _Unseen from None
        return ""

    for i, part in enumerate(parts):
        words = part.words
        if part.prog in a._PLAIN_PROGRAMS or part.prog in _ASKED_ABOUT:
            continue
        named = [Path(w).name.lower().removesuffix(".exe") for w in words]
        tools = [n for n in named if n in _TOOLS]
        if not tools:  # P=psql; $P -c ...
            for at, full in ((n, f.split()) for n, w in enumerate(words) if "$" in w and not re.search(r"\s", w) for f in filled(w)):
                if tools := [n for w in full if (n := Path(w).name.lower().removesuffix(".exe")) in _TOOLS]:
                    words = [*words[:at], *full, *words[at + 1:]]
                    named = [Path(w).name.lower().removesuffix(".exe") for w in words]
                    break
        if not tools and words and _HIDES.search(words[0]) and (found := _in(" ".join(words[1:]))):  # it can be any program
            return f"it may delete data in a database: {found}"
        if not tools:  # bash -c 'psql ...'
            if why := next((y for w in words[1:] if depth < 3 and re.search(r"\s", w) and (y := destroys(w, folders, depth + 1))), ""):
                return why
            continue
        args = words[named.index(tools[0]) + 1:]
        line = " ".join(args)
        if set(tools) <= _FILE_ONLY:
            sql = [p for w in [*part.fed, *re.split(r"\s+", line)] if w.endswith(".sql") for p in _files(w, folders) if p.stat().st_size <= _MOST]
            if not _ELSEWHERE.search(" ".join([line, *part.told, *heredocs, *(p.read_text("utf-8", "replace") for p in sql)])):
                continue
        if tool := next((t for t in tools if t in _OWN_WAY and re.search(_OWN_WAY[t], line)), ""):
            return f"it deletes data in a database, with {tool}"
        if set(tools) <= _NO_CODE:
            continue
        file_flags, code_flags = ({f for t in tools for f in _TOOLS[t][n]} for n in (0, 1))
        codes, names, plain, option = list(part.told), list(part.fed), [], ""
        for w in args:
            if option:
                (names if option in file_flags else codes).append(w)
                option = ""
                continue
            long, eq, value = w.partition("=")
            short = f"-{w[-1:]}" if _ALONE.fullmatch(w) else w  # -tAc: the last one takes the next word
            if eq and long in file_flags | code_flags:
                (names if long in file_flags else codes).append(value)
            elif len(w) > 2 and "influx" not in tools and w[:2] in file_flags | code_flags and w not in file_flags | code_flags:  # -e'drop ...', -fx.sql
                (names if w[:2] in file_flags else codes).append(w[2:])
            elif w in file_flags | code_flags or short in file_flags | code_flags:
                option = w if w in file_flags | code_flags else short
            elif "" in code_flags and "query" in plain and not w.startswith("-"):  # bq query CODE
                codes.append(w)
            else:
                plain.append(w)
        if option:  # xargs psql -f
            raise _Unseen
        js = any(t.startswith("mongo") for t in tools)
        if js:
            names += [w for w in plain if w.endswith(".js")]
        if "sqlplus" in tools:
            names += [w[1:] for w in plain if w.startswith("@")]
        if part.piped and i and not codes and not names and "-x" not in plain:  # redis-cli -x: only a value
            more = source(i - 1)
            codes, names = [*codes, *more[0]], [*names, *more[1]]
        found = next(filter(None, (_in(w, js) for w in [line, *plain, *heredocs])), "") or check([*codes, *(h for h in heredocs if _READS_IN.search(h))], names, i, js)
        if found:
            every = re.match(r"(?i)(?:alter\s+table\s+\S+\s+(?:on\s+cluster\s+\S+\s+)?)?update", found)
            return f"it {'changes every row of a database table' if every else 'deletes data in a database'}: {found}"
    return ""
