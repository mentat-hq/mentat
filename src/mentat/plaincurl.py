"""Whether a command may send to a trusted site without a card (sites.py): only as a plain `curl`, with every word understood.

curl and the shell have many ways to send something else, or somewhere else, than a command seems to say. So this doesn't look for
those: it knows a short list of options and characters, and anything else asks as before. The curl has to come first in the
command, so that nothing before it can change its folder, its settings or its proxy.
"""
from __future__ import annotations

import re
import threading

from . import sites
from .sietch import secret_name

_VAR = re.compile(r"\$(?:\w+|\{\w+\})")
_BARE = re.compile(r"[\w@%+=:,./-]")
_URL = re.compile(r"https?://(?:[\w.-]+|\[[\da-fA-F:]+\])(?::\d+)?(?:/[\w.~%+=,:@/?&;-]*)?")
_HIDDEN_PATH = re.compile(r"\.\.|%2[ef]|%5c", re.I)  # another way to write .. or /
_FLAGS = set("sSfivkGI46N")  # one letter each, with no value
_LETTERS = {"d": "data", "F": "form", "T": "upload-file", "H": "header", "X": "request", "u": "user", "o": "output", "w": "write-out",
            "m": "max-time", "A": "user-agent", "b": "cookie", "e": "referer"}
_LONG_FLAGS = set("silent show-error fail fail-with-body include verbose insecure get head compressed no-buffer http1.1 http2 ipv4 ipv6".split())
_TEXT = {"user", "output", "write-out", "max-time", "connect-timeout", "retry", "retry-delay", "user-agent", "referer", "url"}
_CHECKED = {"data-raw", "form-string", "data", "data-ascii", "data-binary", "data-urlencode", "json", "form", "upload-file", "header", "request", "cookie"}
_SIGNS_IN = re.compile(r"(?:authorization|[\w-]*(?:token|key|auth)):", re.I)
_FORM_FILE = re.compile(r"[\w.-]+=[@<]([\w ./-]+)(?:;(?:type=[\w/.+-]+|filename=[\w.-]+))*")
_FORM_TEXT = re.compile(r"[\w.-]+=(?![@<(\"])[^;]*")

trying = threading.local()  # .site: count this one as trusted too. .seen: the sites that weren't (sites.on_card)


def rest(access, command: str) -> str:
    """The command without the plain curls at its start that only send to trusted sites. Those need no card."""
    while (first := _words(command)) and _fine(access, first[0]):
        command = command[first[1]:]
    return command


def _words(command: str) -> tuple[list[tuple[str, bool]], int] | None:
    """The first program's words as the shell gives them, each with whether a variable is in it, and where the next one starts.
    None when it has something that isn't read here."""
    words, word, var, i, n, skip = [], None, False, 0, len(command), False

    def end():
        nonlocal word, var, skip
        if word is not None and not skip:
            words.append((word, var))
        skip = skip and word is None
        word, var = None, False
    while i < n:
        c = command[i]
        if c in " \t":
            end()
        elif command.startswith("\\\n", i):
            i += 1
        elif c in ";|&\n":
            if skip and word is None or command.startswith("&>", i):
                return None
            end()
            return words, re.compile(r"[;|&\n]*").match(command, i).end()
        elif c == ">":  # its output goes to a file. The write is the sandbox's to judge
            m = re.compile(r">>?(?:&[12](?=[\s;|&]|$))?").match(command, i)
            if word in ("1", "2") and command[i - 2:i - 1].isspace():
                word = None
            elif word is not None:
                return None
            if skip:
                return None
            skip, i = "&" not in m[0], m.end() - 1
        elif c == "'":
            if (close := command.find("'", i + 1)) < 0:
                return None
            word, i = (word or "") + command[i + 1:close], close
        elif c == '"':
            word, i = word or "", i + 1
            while i < n and command[i] != '"':
                if command[i] == "\\" and command[i + 1:i + 2] in ('"', "\\", "$", "`"):
                    word, i = word + command[i + 1], i + 2
                elif command[i] == "$" and (m := _VAR.match(command, i)):
                    word, var, i = word + m[0], True, m.end()
                elif command[i] in "$`\\":
                    return None
                else:
                    word, i = word + command[i], i + 1
            if i >= n:
                return None
        elif _BARE.match(c) or c == "?" and re.match(r"https?://", word or ""):
            word = (word or "") + c
        else:
            return None
        i += 1
    if skip and word is None:
        return None
    end()
    return words, n


def _fine(access, words: list[tuple[str, bool]]) -> bool:
    if not words or words[0] != ("curl", False):
        return False
    places, i = [], 1
    while i < len(words):
        (w, var), i = words[i], i + 1
        if not w.startswith("-"):
            opt, value = "url", w
        else:
            if w.startswith("--"):
                opt, eq, value = w[2:].partition("=")
                if opt in _LONG_FLAGS and not eq:
                    continue
            else:
                at = next((n for n, c in enumerate(w) if n and c not in _FLAGS), 0)
                if not at:
                    if w == "-":
                        return False
                    continue
                opt, value = _LETTERS.get(w[at], ""), w[at + 1:]
                eq = value
            if opt not in _TEXT and opt not in _CHECKED or var and not eq:
                return False
            if not eq:
                if i >= len(words):
                    return False
                (value, var), i = words[i], i + 1
        if var and not (opt == "user" or opt == "header" and _SIGNS_IN.match(value)):
            return False  # what a variable holds can be anything
        if opt == "url":
            places.append(value)
        elif opt in _CHECKED and not _value(access, opt, value):
            return False
    return bool(places) and all([_place(access, p) for p in places])


def _place(access, address: str) -> bool:
    if not _URL.fullmatch(address) or _HIDDEN_PATH.search(address):
        return False
    if sites.trusts(access, address) or sites.covers(getattr(trying, "site", ""), address):
        return True
    if (seen := getattr(trying, "seen", None)) is not None:
        seen.append(address)
    return False


def _value(access, opt: str, value: str) -> bool:
    if opt == "request":
        return value.upper() in ("GET", "HEAD", "POST", "PUT", "PATCH")
    if opt == "header":
        return re.match(r"[\w-]+:", value) is not None
    if opt == "cookie":
        return "=" in value
    if opt in ("data-raw", "form-string"):
        return _no_secret(access, value)
    if opt == "upload-file":
        return _own_file(access, value)
    if opt == "form":
        if m := _FORM_FILE.fullmatch(value):
            return _own_file(access, m[1])
        return _FORM_TEXT.fullmatch(value) is not None and _no_secret(access, value)
    at = re.match(r"[^=@]*@(.*)", value, re.S) if opt == "data-urlencode" else re.match(r"@(.*)", value, re.S)
    return _own_file(access, at[1]) if at else _no_secret(access, value)


def _no_secret(access, text: str) -> bool:
    return not any(v in text for v in access.secret_values())


def _own_file(access, name: str) -> bool:
    """A file of the project without passwords, also when mentat works in a copy of the project."""
    if not re.fullmatch(r"[\w ./-]+", name) or name == "-":
        return False
    found = False
    for root in dict.fromkeys([access.root, *access.folders]):
        try:
            if not (root / name).exists() and not (root / name).is_symlink():
                continue
            p = (root / name).resolve()
            if not p.is_file() or access.where(p) != "project" or access.is_secret(p) or secret_name(p.name):
                return False
            if p.stat().st_size > 5_000_000 or not _no_secret(access, p.read_text(errors="replace")):
                return False
        except (OSError, RuntimeError, ValueError):
            return False
        found = True
    return found
