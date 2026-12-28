"""Hands-off asks before a command sends data to another computer: curl, wget, httpie or nc with a body, a file or a form.

This finds the program a command starts and the addresses it names. A server on this computer doesn't count, so trying out
one's own API runs without a card. Where the address can't be told, it asks. Not seen: a script or program that sends.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from . import plaincurl
from .approvals import _SHELL_PROGS, _fill_text, _tokenize, each_command, stdin_code
from .other_agents import started

_LOCAL = re.compile(r"localhost\.?|.+\.localhost|127(\.\d+){3}|::1|0\.0\.0\.0", re.I)
_SET = re.compile(r"""(?:^|[\s;&|(])([A-Za-z_]\w*)=("[^"`]*"|'[^']*'|[^\s;&|()`"']*)(?=[\s;&|)]|$)""")
_INNER = re.compile(r"\$\(([^()`]*)\)|`([^`]*)`")  # the innermost $(...)
_READS_FILE = re.compile(r"<\s*\S|\b(?:cat|base64|xxd|od|tar|gzip|zip|env|printenv)\b")
_SOME, _FILE = "mentat_some_output", "mentat_a_file"  # stand for what a $(...) prints

# Settings that send curl or wget through another computer, or make it read a file with its options.
_PROXY = re.compile(r"(?<!\bno)_proxy=[\"'\\]*([^\s\"';&|)]*)", re.I)
_OPTIONS_FILE = re.compile(r"\b(?:CURL_HOME|XDG_CONFIG_HOME|HOME|(?:SYSTEM_)?WGETRC)=")

_CURL_TAKES = "AbcCdDeEFhHKmoPQrtTuUwxXyYz"  # short options with a value
_CURL_LONG = {"--" + x for x in (
    "url output request header user user-agent referer cookie max-time connect-timeout retry retry-delay retry-max-time write-out "
    "cacert capath cert cert-type key key-type pass range limit-rate max-redirs dump-header output-dir proto proto-default proto-redir tls-max tls13-ciphers aws-sigv4 request-target local-port dns-servers keepalive-time cookie-jar interface oauth2-bearer "
    "unix-socket max-filesize speed-limit speed-time ciphers trace trace-ascii stderr noproxy").split()}
_CURL_SENDS = ("--variable", "--expand", "--dat", "--form", "--json", "--up", "--url-q")  # curl also takes the start of a long option
_CURL_ELSEWHERE = ("--proxy", "--preproxy", "--socks", "--resolve", "--connect-to", "--conf", "--next")
_WGET_ELSEWHERE = ("--input", "--exec", "--conf")
_WGET_TAKES = "OoaPUetTwQDARIXliB"
_WGET_LONG = {"--" + x for x in "header user password user-agent output-document output-file directory-prefix timeout tries method referer".split()}
_WGET_SENDS = ("--post-data", "--post-file", "--body-data", "--body-file")
_HTTPIE_TAKES = {"-a", "--auth", "-A", "--auth-type", "-o", "--output", "--proxy", "-p", "--print", "-s", "--style", "--session", "--timeout", "--verify"}
_HTTPIE_ITEM = re.compile(r"[^=:@/]*(?::=|=@|=(?!=)|@)")


def sends_to(ui, command: str) -> str:
    """The other computer that this command sends data to, or "". A trusted site doesn't count (plaincurl.py)."""
    if getattr(ui, "access", None) is not None:
        command = plaincurl.rest(ui.access, command)
    # Each $(...) is looked at by itself. In the command around it one word stands for it, so that
    # `V=$(curl -s URL | cut -d x)` isn't a curl with cut's words.
    text, found = re.sub(r"\$\(\([^()]*\)\)", "1", stdin_code(command)), []

    def inner(m: re.Match) -> str:
        found.append(m[1] or m[2] or "")
        return _FILE if _FILE in found[-1] or _READS_FILE.search(found[-1]) else _SOME
    for _ in range(20):
        text, n = _INNER.subn(inner, text)
        if not n:
            break
    texts = [*found, text]
    known: dict[str, set[str]] = {}
    for name, value in _SET.findall("\n".join(texts)):  # API=http://localhost:8000; curl -d x $API/items
        known.setdefault(name, set()).add(value.strip("'\""))

    def value(m: re.Match) -> str:
        said = known.get(m[1] or m[2], ())
        return m[0] if len(said) != 1 or _FILE in (one := next(iter(said))) or _SOME in one else one
    full = []
    for part in texts:
        for _ in range(3):  # HOST=localhost; API=$HOST:80
            part = re.sub(r"\$(?:\{(\w+)\}|(\w+))", value, part)
        full.append(_fill_text(ui, part) if getattr(ui, "access", None) is not None else part)
    everything = "\n".join(full)
    proxied = any(_other([p]) for p in _PROXY.findall(everything) if p)
    options = _OPTIONS_FILE.search(everything) is not None

    def hit(prog: str, words: list[str]) -> str:
        if prog in _SHELL_PROGS or prog == "eval":
            return next(filter(None, map(_connects, words)), "")
        if options and prog in ("curl", "wget"):
            return "another computer"
        return _sends(prog, words, proxied)
    for part in full:
        if host := _connects(part) or started(part, hit=hit):
            return host
    return ""


def _connects(text: str) -> str:
    """The other computer that a redirect goes to: bash takes the file /dev/tcp/HOST/PORT for a connection."""
    for one, _ in each_command(text):
        try:
            tokens = _tokenize(one)
        except ValueError:
            tokens = [(w, w in "<>") for w in one.replace(">", " > ").replace("<", " < ").split()]
        for (before, to_file), (w, op) in zip(tokens, tokens[1:]):
            if to_file and set(before) & set("<>") and not op and (m := re.match(r"/dev/(?:tcp|udp)/([^/]*)", w)) and not _LOCAL.fullmatch(m[1]):
                return _other([m[1]]) or "another computer"
    return ""


def _sends(prog: str, words: list[str], proxied: bool = False) -> str:
    body, where = _read(prog, words)
    if proxied and prog in ("curl", "wget", "http", "https", "xh", "xhs"):
        where = where or "another computer"
    return where if body or any(_FILE in w for w in words) else ""  # $(cat file) in an address or a header sends it too


def _read(prog: str, words: list[str]) -> tuple[bool, str]:
    """(it sends a body, the other computer it names or "")."""
    if prog == "curl":
        return _curl(words)
    if prog == "wget":
        body, elsewhere, places = _options(words, _WGET_TAKES, _WGET_LONG, _WGET_SENDS, "", "ie", _WGET_ELSEWHERE)
        return body, "another computer" if elsewhere else _other(places)
    if prog in ("http", "https", "xh", "xhs"):
        places, skip = [], False
        for w in words:
            if not skip and not w.startswith("-"):
                places.append(w)
            skip = w in _HTTPIE_TAKES
        method = places.pop(0) if places and places[0].upper() in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS") else ""
        url = "localhost" if places and re.match(r":(\d|/|$)", places[0]) else places[0] if places else ""
        return method.upper() in ("POST", "PUT", "PATCH") or any(map(_HTTPIE_ITEM.match, places[1:])), "another computer" if any(w.startswith("--proxy") for w in words) else _other([url])
    if prog in ("nc", "ncat", "netcat"):
        scans = any(re.fullmatch(r"-[a-zA-Z]*[zl][a-zA-Z]*", w) for w in words)  # looks for open ports, or listens
        return not scans, _other(_options(words, "wpsqixX", (), ("--exec",))[2][:1])
    return False, ""


def _curl(words: list[str]) -> tuple[bool, str]:
    body, elsewhere, places = _options(words, _CURL_TAKES, _CURL_LONG, _CURL_SENDS, "dFT", "xK", _CURL_ELSEWHERE)
    return body or "K" in elsewhere or any(re.fullmatch(r"@.+|(-\w*H|--header=)@.*", w, re.S) for w in words), "another computer" if elsewhere else _other(places)


def _options(words, takes, long, sends, short_sends="", short_elsewhere="", elsewhere=()) -> tuple[bool, str, list[str]]:
    """(a body is sent, letters of options that send it somewhere else than the address says, the addresses)."""
    body, other, places, i = False, "", [], 0
    while i < len(words):
        w, i = words[i], i + 1
        if w.startswith("--") and len(w) > 2:
            name, eq, value = w.partition("=")
            if name.startswith(tuple(elsewhere)) and elsewhere:
                other += "K" if name.startswith("--conf") else "x"
                # --proxy=x and --proxy-insecure take no next word
                i += not eq and name != "--next" and i < len(words) and not words[i].startswith("-")
            elif name.startswith(sends):
                body, i = True, i + (not eq and not name.startswith("--form-e"))  # --form-escape has no value
            elif name in long and not eq:
                value, i = words[i] if i < len(words) else "", i + 1
            if name == "--url":
                places.append(value)
        elif w.startswith("-") and len(w) > 1 and w != "--":
            for at, letter in enumerate(w[1:], 2):
                body |= letter in short_sends or letter == "$"  # $X can hold any option
                other += letter if letter in short_elsewhere else ""
                if letter == "$":
                    other += "x"
                    break
                if letter in takes:
                    i += at == len(w)  # its value is the next word
                    break
        elif w != "--" and not re.fullmatch(r"\d", w):  # the 2 of 2>&1
            places.append(w)
    return body, other, places


def _other(places: list[str]) -> str:
    """The first of these addresses that isn't this computer."""
    for place in places or ["?"]:
        try:
            host = urlsplit(place if "://" in place else "//" + place).hostname or ""
        except ValueError:
            host = ""
        if not _LOCAL.fullmatch(host):
            return host if host not in (_SOME, _FILE) and re.fullmatch(r"[\w.-]{1,60}", host) else "another computer"
    return ""
