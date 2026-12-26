"""Whether a command throws away data in a database, so that Hands-off asks first: DROP, TRUNCATE, a DELETE without WHERE, and
what the same is called in tools that don't speak SQL. Reading, adding and changing rows never asks.

It reads what stands in the command, in its heredocs, and in the SQL files it names or pipes in. When the tool gets its SQL
from somewhere that can't be read, it asks too. A script that connects by itself isn't seen.
"""
from __future__ import annotations

import re
from pathlib import Path

# Each tool, and its options that name a file to run.
_TOOLS = {"psql": ("-f", "--file"), "pgcli": (), "usql": ("-f", "--file"), "sqlcmd": ("-i", "--input-file"), "osql": ("-i",), "mssql-cli": ("-i",), "bcp": (),
          "snow": ("-f", "--filename"), "snowsql": ("-f", "--filename"), "mysql": (), "mariadb": (), "mycli": (), "mysqladmin": (), "sqlite3": ("-init",),
          "duckdb": ("-f", "-init"), "clickhouse-client": ("--queries-file",), "clickhouse": ("--queries-file",), "cqlsh": ("-f", "--file"), "bq": (), "sqlplus": (),
          "trino": ("-f", "--file"), "presto": ("-f", "--file"), "beeline": ("-f",), "hive": ("-f",), "databricks": (), "cockroach": ("-f", "--file"),
          "mongosh": ("-f", "--file"), "mongo": (), "redis-cli": (), "valkey-cli": (), "influx": ("-f", "--file"), "dropdb": (), "pg_restore": (), "mongorestore": ()}
_TOOL = re.compile(r"(?i)(?<![\w-])(?:" + "|".join(sorted(map(re.escape, _TOOLS), key=len, reverse=True)) + r")(?:\.exe)?(?![\w-])")
_GIVES = re.compile(r"-(?:c|e|Q)|--(?:command|execute|query|eval|sql)")  # the next word is the code
# A comment, but a text in quotes first: '--' starts none. MySQL runs what stands in /*! */.
_COMMENT = re.compile(r"""'[^']*'|"[^"]*"|--[^\n]*|/\*(?!!).*?(?:\*/|\Z)""", re.S)
_KIND = r"(?:table|database|schema|keyspace|column|partition|tablespace|collection|measurement|materialized\s+view|catalog|dataset|stage)"
_GONE = re.compile(r"(?i)\bdrop\s+(?:(?:external|foreign|transient|dynamic|iceberg|hybrid)\s+)?" + _KIND + r"\b(?!\s+(?:if\s+exists\s+)?(?:#|tempdb\.))"
                   r"|\balter\s+table\b[^;]{0,300}?\bdrop\s+(?!constraint|index|key|foreign|primary|check|default|not\b|expression|identity|row|clustering|search)"
                   r"|\btruncate\s+table\b(?!\s+#)|(?:^|[;'\"({]|\n|\b(?:begin|then|else|do)\b)\s{0,99}truncate\s+(?![-#(])[\w\"`\[]"
                   r"|\bflush(?:all|db)\b|\.dropDatabase\(|\.drop\(\s*[){]|\.(?:deleteMany|remove)\(\s*(?:\{\s*\})?\s*[,)]")
_DELETE = re.compile(r"(?i)\bdelete\s+(?:top\s*\([^)]*\)\s*(?:percent\s+)?)?from\s+(?!#)[^\s;]+|^\s*delete\s+(?!from\b|#|@)[\w\[\"`.]+")
_NEXT = re.compile(r"(?i)\n\s*(?:go|select|insert|update|delete|exec|commit|begin|end|create|alter|print)\b")
_SOME = re.compile(r"(?i)\b(?:where(?!\s*\(?\s*(?:1\s*=\s*1|true)\s*\)?\s*$)|using|join|limit)\b")
_READS_IN = re.compile(r"(?im)^\s*(?:\\ir?|\\\.|\.read|:r|source|!source|@@?)\s*['\"]?([^\s;'\"]+)")
_SHOWN = {"cat", "echo", "printf", "sed", "envsubst", "head", "tail", "grep", "tr", "sort", "tee", ""}  # what these pass on stands in the command or its files
_VALUE = re.compile(r"\$(\w+)|\$\{(\w+)\}|\$\(\s*(?:cat|<)\s*([^\s()|;&]+)\s*\)|\$\(.*\)|`.*`", re.S)
# Tools that delete with a word or an option of their own.
_OWN_WAY = {"dropdb": "", "mysqladmin": r"(?:^|\s)drop\s", "bq": r"(?:^|\s)rm\s", "pg_restore": r"(?:^|\s)(?:-c|--clean)(?:\s|$)", "mongorestore": r"--drop\b"}
_MOST = 10_000_000
UNSEEN = "it runs SQL on a database that mentat can't read first"


def _in(code: str) -> str:
    """The first thing in this code that throws data away, or ""."""
    code = _COMMENT.sub(lambda m: m[0] if m[0][0] in "'\"" else " ", code)
    if m := _GONE.search(code):
        return m[0]
    for one in code.split(";"):
        for m in _DELETE.finditer(one):
            if not _SOME.search(_NEXT.split(one[m.end():m.end() + 9999], maxsplit=1)[0]):
                return m[0]
    return ""


def destroys(command: str, folders: list[Path], _depth: int = 0) -> str:
    """Why this command needs a card, or ""."""
    if not _TOOL.search(command):
        return ""
    from . import approvals as a
    heredocs = [text for text, _ in a._heredocs(command)[1]]
    parts = []  # the words, the files that < names, and whether a pipe feeds it
    for text, piped in a._commands(a.stdin_code(command)):
        try:
            tokens = a._tokenize(text)
        except ValueError:
            tokens = [(w, False) for w in text.split()]
        fed = [w for (o, op), (w, more) in zip(tokens, tokens[1:]) if op and o == "<" and not more]
        parts.append(([w for w, op in tokens if not op], fed, piped))
    given = {name: value for words, _, _ in parts for w in words for name, eq, value in [w.partition("=")] if eq and name.isidentifier()}

    def read(name: str, deep: int = 0) -> str | None:
        """The code in this file and in those it reads in. None: it can't be read."""
        for path in (d / Path(name).expanduser() for d in folders):
            try:
                if path.is_file() and path.stat().st_size <= _MOST:
                    text = path.read_text("utf-16" if path.read_bytes()[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
                    more = [read(n, deep + 1) for n in _READS_IN.findall(text)] if deep < 3 else []
                    return None if None in more else "\n".join([text, *(m for m in more if m)])
            except (OSError, ValueError):
                pass
        return None

    for i, (words, fed, piped) in enumerate(parts):
        while words and (a._ASSIGN.match(words[0]) or words[0] in a._SHELL_KEYWORDS):
            words = words[1:]
        prog = Path(words[0]).name if words else ""
        if prog in a._PLAIN_PROGRAMS:
            continue
        named = [Path(w).name.lower().removesuffix(".exe") for w in words]
        tools = [n for n in named if n in _TOOLS]
        if not tools:  # bash -c 'psql ...'
            if why := next((y for w in words[1:] if _depth < 3 and re.search(r"\s", w) and (y := destroys(w, folders, _depth + 1))), ""):
                return why
            continue
        args, flags = words[named.index(tools[0]) + 1:], [f for t in tools for f in _TOOLS[t]]
        line = " ".join(args)
        if tool := next((t for t in tools if t in _OWN_WAY and re.search(_OWN_WAY[t], line)), ""):
            return f"it deletes data in a database, with {tool}"
        codes, names = [line, *args, *heredocs], [*fed, *(n for c in args for n in _READS_IN.findall(c))]
        for before, w in zip(["", *args], args):
            option, eq, value = w.partition("=") if w.startswith("--") else (before, "", w)
            if re.match(r"-\w.", w):  # -e'drop ...', -fx.sql
                option, value = w[:2], w[2:]
            codes.append(value)
            if m := _VALUE.fullmatch(value):
                if m[3]:
                    names.append(m[3])
                elif (known := given.get(m[1] or m[2] or "")) and "$" not in known and "`" not in known:
                    codes.append(known)
                elif _GIVES.fullmatch(option) or re.search(r"(?i)sql|query|stmt", m[1] or m[2] or ""):
                    return UNSEEN
            elif option in flags or re.search(r"(?i)^[^\s]+\.(?:sql|js|cql)$", value):
                names.append(value.lstrip("@"))
        j = i
        while j and parts[j][2]:  # what is piped in
            j -= 1
            codes += [" ".join(parts[j][0]), *parts[j][0]]
            names += [*parts[j][1], *(w for w in parts[j][0][1:] if any((d / w).is_file() for d in folders))]
        if piped and (Path(parts[j][0][0]).name if parts[j][0] else "") not in _SHOWN:
            return UNSEEN
        for name in names:
            code = read(name)
            if code is None and not heredocs:  # one of them may be what writes that file
                return UNSEEN
            codes.append(code or "")
        if found := next(filter(None, map(_in, codes)), ""):
            return f"it deletes data in a database: {' '.join(found.split())[:60]}"
    return ""
