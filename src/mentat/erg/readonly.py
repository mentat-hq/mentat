"""Whether a query for SQL Server is one SELECT and nothing else, before it goes out.

This is the first of three checks. The connection also rolls everything back, and mentat says when a sign-in could change tables.

A SELECT can still do more than read: by a function that opens files or runs a program, by a name on another server, or by a lock that
stops others from writing. So functions pass only if they are listed here, and a list of forbidden ones doesn't have to be complete."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator

# One piece of a query at a time, from left to right, as the server takes it apart. Comments in comments need counting, so they aren't here.
_PIECE = re.compile(r"""(?s)(?P<closed>'(?:[^']|'')*'|"(?:[^"]|"")*"|\[(?:[^\]]|\]\])*\])|(?P<space>\s+|--[^\r\n]*)|(?P<word>(?:[A-Za-z_@#]|[^\x00-\x7f\s])(?:[A-Za-z0-9_@#$]|[^\x00-\x7f\s])*)"""
                    r"""|(?P<number>0[xX][0-9a-fA-F]*|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]*)?)|(?P<mark>.)""")
_AMOUNTS = (r"^[0-9$]*", r"^(?:0x[0-9a-f]*|[0-9]+e[0-9]*)")  # what the server takes off the beginning as a number
_ODD = re.compile("[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f\u200b\u2028\u2029]")  # who knows where the server ends a line or a word
# SQL Server keeps these words for itself, so no column can be called that without brackets
_CHANGES = {
    "into", "add", "insert", "update", "delete", "merge", "truncate", "drop", "create", "alter", "exec", "execute", "grant", "revoke", "deny",
    "backup", "restore", "bulk", "dbcc", "kill", "shutdown", "reconfigure", "use", "set", "declare", "begin", "commit", "rollback", "save", "if",
    "while", "goto", "print", "raiserror", "waitfor", "checkpoint", "revert", "setuser", "readtext", "writetext", "updatetext", "open", "close",
    "deallocate", "return", "dump", "load", "openrowset", "openquery", "opendatasource",
    "updlock", "xlock", "tablock", "tablockx", "holdlock", "serializable", "repeatableread"}  # and these hints keep others from writing
_HARMLESS = {("merge", "join"), ("merge", "union"), ("use", "hint")}
# Words of the language that a parenthesis may follow
_LANGUAGE = set("""all and any apply as between by case contained cube distinct else escape except exists first for from group grouping having hint in inner intersect join
    index like next not offset on option or order over path percent pivot raw rollup root select sets some system system_time tablesample then top union unpivot using values when
    where with within
    bigint binary bit char character date datetime datetime2 datetimeoffset dec decimal float int integer money nchar numeric nvarchar real smalldatetime
    smallint smallmoney sysname time tinyint uniqueidentifier varbinary varchar""".split())
# Functions that come with SQL Server and only compute, or say something about the database that this sign-in may see anyway
_READS = set("""approx_count_distinct approx_percentile_cont approx_percentile_disc avg checksum_agg count count_big grouping_id max min stdev stdevp string_agg sum var varp
    cume_dist dense_rank first_value lag last_value lead ntile percent_rank percentile_cont percentile_disc rank row_number
    cast convert parse try_cast try_convert try_parse
    choose coalesce greatest iif isnull least nullif
    abs acos asin atan atn2 ceiling cos cot degrees exp floor log log10 pi power radians rand round sign sin sqrt square tan
    bit_count get_bit left_shift right_shift set_bit
    current_timezone current_timezone_id date_bucket dateadd datediff datediff_big datefromparts datename datepart datetime2fromparts datetimefromparts
    datetimeoffsetfromparts datetrunc day eomonth getdate getutcdate isdate month smalldatetimefromparts switchoffset sysdatetime sysdatetimeoffset
    sysutcdatetime timefromparts todatetimeoffset year
    ascii charindex concat concat_ws difference format left len lower ltrim patindex quotename replace replicate reverse right rtrim soundex space str
    string_escape string_split stuff substring translate trim unicode upper
    isjson json_array json_arrayagg json_modify json_object json_objectagg json_path_exists json_query json_value openjson
    binary_checksum checksum compress datalength decompress hashbytes isnumeric newid
    generate_series contains containstable freetext freetexttable
    col_length col_name columnproperty databasepropertyex db_id db_name has_perms_by_name index_col indexproperty is_member is_rolemember is_srvrolemember
    object_id object_name object_schema_name objectproperty objectpropertyex original_login schema_id schema_name serverproperty suser_name suser_sname
    type_id type_name typeproperty user_id user_name app_name host_name parsename""".split())
_NAME = re.compile(r"(?:[a-z_@#]|[^\x00-\x7f]).*|\[\]")


class ReadError(RuntimeError):
    """What went wrong, in words for the person."""


def pieces(sql: str) -> Iterator[tuple[int, int, str]]:
    """The query's words and marks, without comments, and where each begins and ends. A sign stays for each text and number, and [] for each name in brackets or quotes."""
    i = 0
    if _ODD.search(sql):
        raise ReadError("The query holds an invisible character that mentat can't read. Type it again instead of pasting it.")
    while i < len(sql):
        if sql.startswith("/*", i):
            depth = 0
            for m in re.compile(r"/\*|\*/").finditer(sql, i):
                depth += 1 if m[0] == "/*" else -1
                if not depth:
                    break
            if depth:
                raise ReadError("A comment in the query isn't closed.")
            i = m.end()
            continue
        m = _PIECE.match(sql, i)
        if m["mark"] and m["mark"] in "'\"[":
            raise ReadError("A quote or bracket in the query isn't closed.")
        if not m["space"]:
            yield i, m.end(), m[0].lower() if m["word"] or m["mark"] else "[]" if m[0][0] in '["' else "?"
        i = m.end()


def _calls(words: list[str]) -> None:
    """Refuses every function that isn't known to only read, and names on another server."""
    opened, closes = [], {}  # where a parenthesis closes, and where that one was opened
    for i, word in enumerate(words):
        if word == "(":
            opened.append(i)
        elif word == ")":
            closes[i] = opened.pop()
    ends, dots = {start: end for end, start in closes.items()}, 0
    for i, word in enumerate(words):
        before, after = words[i - 1] if i else "", words[i + 1] if i + 1 < len(words) else ""
        name = bool(_NAME.fullmatch(word))
        dots = dots + 1 if word == "." else 0 if before != "." else dots
        if dots > 2:
            raise ReadError("A name with four parts can lead to another server. Use at most three, database.schema.table. For its columns give the table a short name with AS.")
        if after != "(" or not name:
            continue
        if words[i + 2:i + 4] == ["nolock", ")"]:
            if word != "with":
                raise ReadError("Write WITH before (NOLOCK).")
        elif before == ".":
            if words[i - 2] == ")" and word in ("value", "query"):  # (SELECT ... FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)')
                continue
            raise ReadError(f"mentat only reads, and it can't tell what {word.upper() if word != '[]' else 'a function'} with a dot before its name does. Take it out of the query.")
        listed = word in _LANGUAGE or word in _READS
        table = before == "as" or i - 1 in closes and words[closes[i - 1] - 1] != "top"  # AS t (a, b), and (SELECT ...) t (a, b)
        if not listed and not table and words[ends[i + 1] + 1:ends[i + 1] + 3] != ["as", "("]:  # WITH t (a, b) AS (SELECT ...)
            raise ReadError("mentat only reads, and it doesn't know the function " + (f"{word.upper()}. " if word != "[]" else "in brackets or quotes. ") + "Take it out of the query.")


def databases(sql: str, found: list[tuple[int, int, str]]) -> set[str]:
    """Every name that could be a database: the first of three, as in FAB.dbo.LOTS, or of two with .. between. It can also be the schema of a column, as in
    dbo.LOTS.NM. `sql` and `found`: the query from one() and its pieces()."""
    named, words = set(), [word for *_, word in found]
    for i, word in enumerate(words):
        if (word == "[]" or _NAME.fullmatch(word)) and words[i + 1:i + 2] == ["."] and (not i or words[i - 1] != ".") and "." in words[i + 2:i + 4]:
            name = sql[slice(*found[i][:2])]
            named.add(name[1:-1].replace(name[-1] * 2, name[-1]) if word == "[]" else name)
    return named


def one(sql: str) -> str:
    """The query, if it is one SELECT and nothing else."""
    sql = sql.strip().lstrip(";").rstrip("; \t\r\n")
    words = [word for *_, word in pieces(sql)]
    if next((w for w in words if w != "("), "") not in ("select", "with"):
        raise ReadError("mentat only reads: the query has to start with SELECT or WITH.")
    depth, selects = 0, int(words[0] == "(")
    plain = [w if w.isascii() else re.sub(r"[^\x00-\x7f]", "", w) for w in words]  # the server passes over many odd characters inside its own words
    for before, word, after in zip(["", *plain], plain, [*plain[1:], ""], strict=False):
        if word in _CHANGES and (word, after) not in _HARMLESS or (word, after) in (("next", "value"), ("end", "conversation")):
            raise ReadError(f"mentat only reads, and {word.upper()} can do more than that. Take it out, or put a name like that in [brackets].")
        depth += (word == "(") - (word == ")")
        selects += word == "select" and depth == 0 and before not in ("union", "all", "except", "intersect")
        if word == ";" or selects > 1 or depth < 0:
            raise ReadError("That is more than one query. Take one at a time.")
    for word in (w for w in words if not w.isascii()):  # the server can end one sooner: at the sign of a currency, which begins an amount, or a letter it doesn't know
        if odd := next((c for c in word if not c.isascii() and unicodedata.category(c)[0] not in "LMN"), ""):
            raise ReadError(f"mentat can't tell what {odd} does in the query. Take it out, or put a name like that in [brackets].")
        if bad := next((w for run in re.split(r"[^\x00-\x7f]+", word) for w in (re.sub(rx, "", run) for rx in _AMOUNTS) if w in _CHANGES), ""):
            raise ReadError(f"mentat only reads, and {bad.upper()} can do more than that. Take it out, or put a name like that in [brackets].")
    if depth:
        raise ReadError("A parenthesis in the query isn't closed.")
    _calls(words)
    return sql
