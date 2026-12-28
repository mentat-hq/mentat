"""Whether a command may send to a trusted site without a card (sites.py): only as a plain `curl`, with every word understood.

curl and the shell have many ways to send something else, or somewhere else, than a command seems to say. So this doesn't look for
those: it knows a short list of options and characters, and anything else asks as before. The curl has to come first in the
command, so that nothing before it can change its folder, its settings or its proxy.
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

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
_SECRET = re.compile(r"\.?kubeconfig.*|.+\.(tfstate|tfvars|jks|ovpn)(\..+)?|.*(service[-_]?account|client[-_]?secret|credentials?|secrets?)\b.*", re.I)
_NOT_ALONE = re.compile(r"(?<![\\&])&&(?!&)|(?<!\\)>&[12](?=[\s;|&]|$)")  # any other & may start something beside it
_READER = r"\s*(?:jq|head|tail|grep|wc|cat)(?=[ \n;]|$)(?:[^;|&<>`$()\n\\'\"]|'[^'\n]*'|\"[^\"`$\\\n]*\")*"
_READERS = re.compile(rf"{_READER}(?:\|{_READER})*(?:[;\n]|&&|$)")
_MOVES = ("CURL_HOME", "HOME", "XDG_CONFIG_HOME", "LD_PRELOAD", "PATH", "SSLKEYLOGFILE")  # and *_proxy: where curl gets its settings
_FORM_TEXT = re.compile(r"[\w.-]+=(?![@<(\"])[^;]*")

trying = threading.local()  # .site: count this one as trusted too. .seen: the sites that weren't (sites.on_card)


def rest(access, command: str) -> str:
    """The command without the plain curls at its start that only send to trusted sites. Those need no card."""
    start = command
    while (first := _words(command)) and _fine(access, first[0], _beside(command, first[1])):
        command = command[first[1]:]
    return start if command != start and _moved(access) else command


def _beside(command: str, end: int) -> str:
    """What runs at the same time as the program that ends here: "|" what reads its answer, "&" anything, "" nothing or one that only reads."""
    sign, then = re.search(r"[;|&\n]*\Z", command[:end])[0], command[end:]
    if "&" in _NOT_ALONE.sub("", sign + then if re.match(r"&&|\|", sign) else sign):  # `a && b &` puts both there
        return "&"
    return "|" if re.match(r"\|(?!\|)", sign) and not _READERS.match(then) else ""


def _moved(access) -> bool:
    """The project's direnv settings, which a file the model can write may change, would send curl somewhere else."""
    env = access.direnv_env() or {}
    return any(env[k] != os.environ.get(k) for k in env if k in _MOVES or k.lower().endswith("_proxy"))


def _words(command: str) -> tuple[list[tuple[str, bool]], int] | None:
    """The first program's words as the shell gives them, each with whether a variable is in it, and where the next one starts.
    None when it has something that isn't read here."""
    words, word, var, i, n, skip, bad = [], None, False, 0, len(command), False, False

    def end():
        nonlocal word, var, skip, bad
        bad |= skip and re.match("/dev/(tcp|udp)/", word or "") is not None  # to bash that is another computer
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
            return None if bad else (words, re.compile(r"[;|&\n]*").match(command, i).end())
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
    return None if bad else (words, n)


def _fine(access, words: list[tuple[str, bool]], beside: str = "") -> bool:
    if not words or words[0] != ("curl", False) or beside == "&":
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
        elif opt in _CHECKED and (beside and _names_file(opt, value) or not _value(access, opt, value)):
            return False
    return bool(places) and all([_place(access, p) for p in places])


def _names_file(opt: str, value: str) -> bool:
    return opt == "upload-file" or opt == "form" and _FORM_FILE.fullmatch(value) is not None or opt in ("data", "data-ascii", "data-binary", "json") and value.startswith("@") or opt == "data-urlencode" and re.match(r"[^=@]*@", value) is not None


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
        return re.match(r"(?!host:)[\w-]+:[^\r\n]*\Z", value, re.I) is not None  # Host names another site on the same computer
    if opt == "cookie":
        return "=" in value
    if opt in ("data-raw", "form-string"):
        return _no_secret(access, value)
    if opt == "upload-file":
        return _own_file(access, value)
    if opt == "form":
        if m := _FORM_FILE.fullmatch(value):
            return m[1] == m[1].strip() and _own_file(access, m[1])  # curl leaves out the blanks around a name
        return _FORM_TEXT.fullmatch(value) is not None and _no_secret(access, value)
    at = re.match(r"[^=@]*@(.*)", value, re.S) if opt == "data-urlencode" else re.match(r"@(.*)", value, re.S)
    return _own_file(access, at[1]) if at else _no_secret(access, value)


def _no_secret(access, text: str) -> bool:
    return not any(v in text for v in access.secret_values())


def _own_file(access, name: str) -> bool:
    """A file of the project without passwords, in the folder where the command will run."""
    if not re.fullmatch(r"[\w ./-]+", name) or name == "-":
        return False
    root = access.runs_in or access.root
    try:
        p = (root / name).resolve()
        home = root.resolve() if p.is_relative_to(root.resolve()) else access.root
        if not p.is_file() or access.where(p) != "project" or access.is_secret(p) or secret_name(p.name) or _SECRET.fullmatch(p.name):
            return False
        if any(x.startswith(".") and x not in (".", "..") for x in (*p.relative_to(home).parts, *Path(name).parts)):
            return False  # .git/config, .aws/credentials: a tool's own folder
        return p.stat().st_size <= 5_000_000 and _no_secret(access, p.read_text(errors="replace"))
    except (OSError, RuntimeError, ValueError):
        return False
