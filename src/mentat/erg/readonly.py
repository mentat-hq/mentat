"""Whether a query for SQL Server is one SELECT and nothing else, before it goes out.

This is the first of three checks. The connection also rolls everything back, and mentat says when a sign-in could change tables."""
from __future__ import annotations

import re

# One piece of a query at a time, from left to right, as the server takes it apart. Comments in comments need counting, so they aren't here.
_PIECE = re.compile(r"""(?s)(?P<closed>'(?:[^']|'')*'|"(?:[^"]|"")*"|\[(?:[^\]]|\]\])*\])|(?P<space>\s+|--[^\r\n]*)|(?P<word>[A-Za-z_@#][A-Za-z0-9_@#$]*)"""
                    r"""|(?P<number>0[xX][0-9a-fA-F]*|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d*)?)|(?P<mark>.)""")
_ODD = re.compile("[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029]")  # who knows where the server ends a line
# SQL Server keeps these words for itself, so no column can be called that without brackets
_CHANGES = {
    "into", "add", "insert", "update", "delete", "merge", "truncate", "drop", "create", "alter", "exec", "execute", "grant", "revoke", "deny",
    "backup", "restore", "bulk", "dbcc", "kill", "shutdown", "reconfigure", "use", "set", "declare", "begin", "commit", "rollback", "save", "if",
    "while", "goto", "print", "raiserror", "waitfor", "checkpoint", "revert", "setuser", "readtext", "writetext", "updatetext", "open", "close",
    "deallocate", "return", "dump", "load", "openrowset", "openquery", "opendatasource"}
_HARMLESS = {("merge", "join"), ("merge", "union"), ("use", "hint")}


class ReadError(RuntimeError):
    """What went wrong, in words for the person."""


def _words(sql: str) -> list[str]:
    """The query's words and marks, without texts, [names], comments and numbers, of which only a sign stays."""
    out, i = [], 0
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
            out.append(m[0].lower() if m["word"] or m["mark"] else "?")
        i = m.end()
    return out


def one(sql: str) -> str:
    """The query, if it is one SELECT and nothing else."""
    sql = sql.strip().lstrip(";").rstrip("; \t\r\n")
    words = _words(sql)
    if next((w for w in words if w != "("), "") not in ("select", "with"):
        raise ReadError("mentat only reads: the query has to start with SELECT or WITH.")
    depth, selects = 0, int(words[0] == "(")
    for before, word, after in zip(["", *words], words, [*words[1:], ""], strict=False):
        if word in _CHANGES and (word, after) not in _HARMLESS or (word, after) in (("next", "value"), ("end", "conversation")):
            raise ReadError(f"mentat only reads, and {word.upper()} can do more than that. Take it out, or put a name like that in [brackets].")
        depth += (word == "(") - (word == ")")
        selects += word == "select" and depth == 0 and before not in ("union", "all", "except", "intersect")
        if word == ";" or selects > 1 or depth < 0:
            raise ReadError("That is more than one query. Take one at a time.")
    return sql
