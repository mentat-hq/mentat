"""Hands-off asks before a command sends data to another computer: curl, wget, httpie or nc with a body, a file or a form.

This finds the program a command starts and the addresses it names. A server on this computer doesn't count, so trying out
one's own API runs without a card. Where the address can't be told, it asks. Not seen: a script or program that sends.
"""
from __future__ import annotations

import re

from . import plaincurl
from .approvals import _SHELL_PROGS, _fill_text, _tokenize, each_command, stdin_code
from .other_agents import started

_LOCAL = re.compile(r"localhost\.?|[\w.-]+\.localhost\.?|127(\.\d+){1,3}|\[?::1\]?|0(\.0\.0\.0)?", re.I)
_SCHEME = re.compile(r"(?:[a-z][a-z0-9+.-]*)?://+|https?:/+", re.I)
_SET = re.compile(r"""(?:^|[\s;&|(])([A-Za-z_]\w*)=("[^"`]*"|'[^']*'|[^\s;&|()`"']*)(?=[\s;&|)]|$)""")
_INNER = re.compile(r"\$\(([^()`]*)\)|`([^`]*)`")  # the innermost $(...)
_READS_FILE = re.compile(r"<\s*\S|\b(?:cat|base64|xxd|od|tar|gzip|zip|env|printenv)\b")
_SOME, _FILE = "mentat_some_output", "mentat_a_file"  # stand for what a $(...) prints

# Settings that send curl or wget through another computer, or make it read a file with its options.
_PROXY = re.compile(r"(?<!\bno)_proxy=[\"'\\]*([^\s\"';&|)]*)", re.I)
_OPTIONS_FILE = re.compile(r"\b(?:CURL_HOME|XDG_CONFIG_HOME|HOME|(?:SYSTEM_)?WGETRC)=")

READ = {"curl", "wget", "http", "https", "xh", "xhs"}  # the programs whose words are read here
_CURL_TAKES = "AbcCdDeEFhHKmoPQrtTuUwxXyYz"  # short options with a value
_CURL_LONG = {"--" + x for x in (
    "abstract-unix-socket alt-svc aws-sigv4 cacert capath cert cert-type ciphers connect-timeout continue-at cookie cookie-jar create-file-mode crlfile curves delegation dns-interface "
    "dns-ipv4-addr dns-ipv6-addr dns-servers doh-url dump-header ech egd-file engine etag-compare etag-save expect100-timeout ftp-account ftp-alternative-to-user ftp-method ftp-port "
    "ftp-ssl-ccc-mode happy-eyeballs-timeout-ms haproxy-clientip header help hostpubmd5 hostpubsha256 hsts interface ip-tos ipfs-gateway keepalive-cnt keepalive-time key key-type krb libcurl "
    "limit-rate local-port login-options mail-auth mail-from mail-rcpt max-filesize max-redirs max-time netrc-file noproxy oauth2-bearer output output-dir parallel-max pass pinnedpubkey proto "
    "proto-default proto-redir proxy-cacert proxy-capath proxy-cert proxy-cert-type proxy-ciphers proxy-crlfile proxy-header proxy-key proxy-key-type proxy-pass proxy-pinnedpubkey "
    "proxy-service-name proxy-tls13-ciphers proxy-tlsauthtype proxy-tlspassword proxy-tlsuser proxy-user pubkey quote random-file range rate referer request request-target retry retry-delay "
    "retry-max-time sasl-authzid service-name sigalgs signature-algorithms socks5-gssapi-service speed-limit speed-time stderr telnet-option tftp-blksize time-cond tls-max tls13-ciphers "
    "tlsauthtype tlspassword tlsuser trace trace-ascii trace-config unix-socket url user user-agent vlan-priority write-out").split()}
_CURL_SENDS = ("--variable", "--expand", "--dat", "--form", "--json", "--up", "--url-q")  # curl also takes the start of a long option
_PROXIES = {"--proxy", "--proxy1.0", "--preproxy", "--socks4", "--socks4a", "--socks5", "--socks5-hostname"}  # what follows is an address too
_CURL_ELSEWHERE = ("--proxy", "--preproxy", "--socks", "--resolve", "--connect-to", "--conf", "--next")
_WGET_ELSEWHERE = ("--input", "--exec", "--conf")
_WGET_TAKES = "OoaPUetTwQDARIXliB"
_WGET_LONG = {"--" + x for x in (
    "accept accept-regex append-output backups base bind-address ca-certificate ca-directory certificate certificate-type ciphers compression connect-timeout crl-file cut-dirs default-page "
    "directory-prefix dns-timeout domains exclude-directories exclude-domains follow-tags hsts-file ftp-password ftp-user header http-password http-user ignore-tags include-directories level limit-rate "
    "load-cookies local-encoding max-redirect method output-document output-file password pinnedpubkey prefer-family private-key private-key-type progress proxy-password proxy-user quota random-file "
    "read-timeout referer regex-type reject reject-regex rejected-log remote-encoding report-speed restrict-file-names retry-on-http-error save-cookies secure-protocol start-pos timeout tries "
    "use-askpass user user-agent wait waitretry warc-dedup warc-file warc-header warc-max-size warc-tempdir").split()}
_WGET_SENDS = ("--post-data", "--post-file", "--body-data", "--body-file")
_HTTPIE_TAKES = {"-a", "--auth", "-A", "--auth-type", "-o", "--output", "--proxy", "-p", "--print", "-s", "--style", "--session", "--session-read-only", "--max-headers", "--bearer", "--cert-key-pass", "--http-version", "--resolve", "--interface", "--history-print", "-P", "--timeout", "--verify", "--cert", "--cert-key", "--ssl", "--ciphers", "--max-redirects", "--pretty", "--format-options", "--raw", "--boundary", "--response-charset", "--response-mime", "--default-scheme"}
_ITEM = re.compile(r"[\w-]+(?:=|:=|@|:(?!\d*(?:[/?#]|$))).*", re.S)  # to=ann@corp.example after the address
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


def host(address: str) -> str:
    """The name of the site in an address of any spelling, without a user, port or path. One with a backslash keeps it: programs disagree on where that leads."""
    if address[:6].lower() == "file:/":
        return ""
    site = re.split("[/?#]", address[m.end():] if (m := _SCHEME.match(address)) else address, maxsplit=1)[0]
    return (site if "\\" in site else re.sub(r":[^:\]]*$", "", site.rpartition("@")[2])).lower()


def local(address: str) -> bool:
    """Whether an address stays on this computer."""
    return address[:6].lower() == "file:/" or _LOCAL.fullmatch(host(address)) is not None


def places(prog: str, words: list[str]) -> list[str]:
    """The addresses that curl, wget or httpie is called with, and its proxies, in whatever spelling. `words` come after its name."""
    if prog == "curl":
        return _options(words, _CURL_TAKES, _CURL_LONG, _CURL_SENDS, "", "x", _CURL_ELSEWHERE)[2]
    if prog == "wget":
        return _options(words, _WGET_TAKES, _WGET_LONG, _WGET_SENDS, "", "", _WGET_ELSEWHERE)[2]
    first, *rest = _httpie(words)[1] or [""]
    return [first, *(w for w in rest if re.search("[./]", w) and not _ITEM.fullmatch(w))]  # an option that isn't known here can have taken the first one


def _httpie(words: list[str]) -> tuple[str, list[str]]:
    """(the method or "", the address and what follows it)."""
    found, skip = [], False
    for w in words:
        if not skip and not w.startswith("-"):
            found.append(w)
        skip = not skip and w in _HTTPIE_TAKES
    method = found.pop(0) if len(found) > 1 and re.fullmatch("[A-Za-z]+", found[0]) else ""  # any word with letters only, when another one follows
    return method, ["localhost" + w if re.match(r":(?:\d*(?:[/?#]|$))(?!//)", w) and not w.startswith("://") else w for w in found]


def _read(prog: str, words: list[str]) -> tuple[bool, str]:
    """(it sends a body, the other computer it names or "")."""
    if prog == "curl":
        return _curl(words)
    if prog == "wget":
        body, elsewhere, places = _options(words, _WGET_TAKES, _WGET_LONG, _WGET_SENDS, "", "ie", _WGET_ELSEWHERE)
        return body, "another computer" if elsewhere else _other(places)
    if prog in ("http", "https", "xh", "xhs"):
        method, found = _httpie(words)
        return method.upper() in ("POST", "PUT", "PATCH") or any(map(_HTTPIE_ITEM.match, found[1:])), "another computer" if any(w.startswith("--proxy") for w in words) else _other(found[:1])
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
                if name in _PROXIES:
                    places.append(value if eq else "".join(words[i:i + 1]))
                alone = name.startswith(("--proxy", "--socks", "--next")) and name not in _PROXIES and name not in long  # --proxy-insecure
                i += not eq and not alone and i < len(words)
            elif name.startswith(sends):
                if name == "--expand-url":
                    places.append(value if eq else "".join(words[i:i + 1]))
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
                    if letter == "x" and letter in short_elsewhere:
                        places.append(w[at:] or "".join(words[i:i + 1]))
                    i += at == len(w)  # its value is the next word
                    break
        elif w != "--" and not re.fullmatch(r"\d", w):  # the 2 of 2>&1
            places.append(w)
    return body, other, places


def _other(places: list[str]) -> str:
    """The first of these addresses that isn't this computer."""
    for place in places or ["?"]:
        if not _LOCAL.fullmatch(name := host(place)):
            return name if name not in (_SOME, _FILE) and re.fullmatch(r"[\w.-]{1,60}", name) else "another computer"
    return ""
