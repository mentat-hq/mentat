"""The trusted sites: where a command may send without asking. Saved in access.json, under `sites` for every project and
under `project_sites` for one. Only the person adds one. The project's own git remotes are taken over once, for git and gh alone, under
`project_remotes`.

A site is `host`, `host:port`, or one repository, `host/owner/repo`: on a host that many share, and for each remote that was
taken over, because anyone may have a place on that host too. This computer is always fine, so it is no site.

Adding one is hard on purpose: it only works for ten minutes after the person allowed it (`allow`).
"""
from __future__ import annotations

import ipaddress
import math
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import links, settings
from .access import CHANGING

# Anyone can have a repository there, so the host alone says nothing. The number of names that make one place.
SHARED = {"github.com": 2, "gitlab.com": 2, "bitbucket.org": 2, "codeberg.org": 2, "dev.azure.com": 2, "huggingface.co": 2}
# One address there takes data for anyone: a repository's issues, a chat, a paste. No part of its name says whose it is.
_OPEN = re.compile(r"(api|gist|uploads|raw)\.github\.com|gist\.githubusercontent\.com|api\.bitbucket\.org|(hooks\.)?slack\.com|(\w+\.)?discord(app)?\.com|"
                   r"api\.telegram\.org|webhook\.site|pastebin\.com|paste\.rs|transfer\.sh|0x0\.st|file\.io|requestbin\.com|httpbin\.org|"
                   r"s3([.-][\w-]+)*\.amazonaws\.com|storage\.googleapis\.com|(www|docs|drive|script)\.google(apis)?\.com")
# First names there that are no owner: a part of the site that takes data for everyone.
_NO_OWNER = {"api", "login", "logout", "site", "sites", "orgs", "users", "groups", "explore", "settings", "account", "oauth", "apps", "search", "dashboard",
             "marketplace", "topics", "sessions", "user", "projects", "-", "datasets", "spaces", "models", "papers", "docs", "join", "new", "graphql", "v1", "v2", "snippets", "gists", "uploads"}
_HOST = re.compile(r"(?=.{1,253}$)(?!-)[a-z0-9_-]{1,63}(\.(?!-)[a-z0-9_-]{1,63})*")
_NAME = re.compile(r"[\w.+ -]+")
_USUAL = {"http": 80, "https": 443, "ssh": 22, "git+ssh": 22, "git": 9418}
_KEYS = ("100.100.100.200", "fd00:ec2::254", "fd00:ec2::23", "fd20:ce::254")  # a cloud computer gives out its keys there, and on link-local addresses
_V4_IN_V6 = (b"\x00" * 12, b"\x00" * 8 + b"\xff\xff\x00\x00", b"\x00\x64\xff\x9b" + b"\x00" * 8)  # IPv4-compatible, translated, NAT64

NO_ADDRESS, NO_SITE = "it has characters that no address has", "it isn't a site's name"
LIKE = "A site looks like harbor.corp:8443 or github.com/owner/repo"
NOT_SAVED = "it couldn't be saved: check that you may change ~/.config/mentat/access.json"



def typed_why(e: Exception) -> str:
    """Why not, for the person who typed the site. Never for the model: it isn't to try other spellings."""
    return f"{e}. {LIKE}" if str(e) in (NO_ADDRESS, NO_SITE) else str(e)


def read(text: str) -> tuple[str, int | None, list[str]]:
    """(host, port, the names after it) of a site or an address, also git's `git@host:owner/repo`. ValueError when it is none."""
    text = text.strip()
    if any(ord(c) < 33 and c != " " for c in text) or "\\" in text:
        raise ValueError(NO_ADDRESS)
    if ip := _ip(text):
        return str(ip), None, []
    if m := re.fullmatch(r"(?:[\w.-]+@)?([\w.-]+):(?!//)(?!-?\d+(?:/|$))(.+)", text):
        host, port, path = m[1], 22, m[2]
    else:
        try:
            url = urlsplit(text if "://" in text else "//" + text)
            host, port, path = url.hostname or "", _USUAL.get(url.scheme) if url.port is None else url.port, url.path
            if port == 0:
                raise ValueError
        except ValueError:
            raise ValueError(NO_SITE) from None
    host = host.lower().rstrip(".")
    names = [unquote(x) for x in path.split("/") if x]
    if host == "ssh.dev.azure.com" and names[:1] == ["v3"]:
        host, names = "dev.azure.com", names[1:]
    ip = _ip(host)
    if ".." in names or "." in names or not (_HOST.fullmatch(host) or ip):
        raise ValueError(NO_SITE)
    return str(ip) if ip else host, port, names


def _ip(host: str):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _plain_ip(ip):
    """The address without a zone id, or the IPv4 address carried inside an IPv6 form."""
    ip = ipaddress.ip_address(str(ip).partition("%")[0])
    if ip.version == 6:
        if v4 := ip.ipv4_mapped or ip.sixtofour:
            return v4
        if ip.packed[:12] in _V4_IN_V6 and not (ip.is_loopback or ip.is_unspecified):
            return ipaddress.IPv4Address(ip.packed[12:])
    return ip


def check(text: str) -> str:
    """The site as it is saved. ValueError with the reason when it can't be one."""
    host, port, names = read(text)
    ip = _ip(host)
    plain = _plain_ip(ip) if ip else None
    if host == "localhost" or host.endswith(".localhost") or plain and (plain.is_loopback or plain.is_unspecified):
        raise ValueError("this computer needs no trust")
    if plain and (plain.is_link_local or str(plain) in _KEYS) or host == "metadata.google.internal":
        raise ValueError("a cloud computer gives out its keys there")
    if not ip and re.fullmatch(r"(?:(?:\d+|0x[\da-f]*)(?:\.|$))+", host):
        raise ValueError(NO_SITE)
    if _OPEN.fullmatch(host):
        raise ValueError(f"anyone can receive data at {host}, so it asks each time")
    if n := SHARED.get(host):
        if len(names) < n or not all(_NAME.fullmatch(x) and x == x.strip() for x in _repo(names[:n])):
            raise ValueError(f"many people use {host}: name the repository, such as {host}/owner/repo")
        if names[0].lower() in _NO_OWNER or names[1].startswith("_"):
            raise ValueError(f"{host}/{names[0]}/{names[1]} is no repository")
        return "/".join([host, *(x.lower() for x in _repo(names[:n]))])
    shown = f"[{host}]" if ip and ip.version == 6 else host
    return shown if port in (None, 443) else f"{shown}:{port}"


_ALLOWED = 600  # seconds
OFF = "trusting new sites is off. Turn it on in Settings under Security, or with mentat sietch trust on"


def allowed(access) -> int:
    """For how many more seconds a site can be added. A time further ahead than `allow` sets it was written by something else."""
    until = access._load().get("trust_until")
    left = until - time.time() if isinstance(until, float) else 0
    return min(math.ceil(left), _ALLOWED) if 0 < left <= _ALLOWED + 5 else 0  # the clock may be set back a little


def allow(access, on: bool) -> None:
    """The person lets sites be added, for every project, or ends that."""
    settings.may_change()
    with CHANGING:
        access._save({**access._load(), "trust_until": time.time() + _ALLOWED if on else 0.0})
    if bool(allowed(access)) != on:
        raise ValueError(NOT_SAVED)


def _repo(names: list[str]) -> list[str]:
    return [*names[:-1], names[-1].removesuffix(".git")]


def covers(site: str, address: str) -> bool:
    """Whether this address is on the site. A site without a port covers https and ssh, not http, which anyone on the way can read."""
    try:
        want, want_port, within = read(site)
        addr = address.strip()
        full = addr if "://" in addr else "https://" + addr
        host, port, names = read(full)
        scheme = urlsplit(full).scheme
    except ValueError:
        return False
    if scheme == "http" and port in (22, 443):  # `check` adds the 22 of an ssh address by itself
        return False
    if host != want or not (port == want_port if want_port is not None else scheme == "https" and port == 443 or scheme in ("ssh", "git+ssh") and port in (22, 443)):
        return False
    if host in SHARED:
        try:
            return check(address) == site
        except ValueError:
            return False
    return len(names) >= len(within) and (not within or _repo(names[:len(within)]) == within)  # other servers can tell X from x


def _remote(address: str) -> str:
    """Only this repository. With ssh the web's port isn't known: the usual one."""
    host, port, names = read(address)
    ssh = address.startswith(("ssh:", "git+ssh:")) or "://" not in address
    site = check((f"[{host}]" if ":" in host else host) if ssh and host not in SHARED else address)
    if host in SHARED:
        return site
    names = _repo(names) if len(names) > 1 else []
    if not names or not all(_NAME.fullmatch(x) and x == x.strip() for x in names):
        raise ValueError("it names no repository")
    return "/".join([site, *names])


def remotes(root: Path) -> list[str]:
    """The repositories of the project's git remotes, as sites. With several projects open, of each."""
    if several := links.of(root):
        return list(dict.fromkeys(s for p in several.values() for s in remotes(p)))
    try:
        r = subprocess.run(["git", "-C", str(root), "config", "--local", "--get-regexp", r"^remote\..*\.(push)?url$"], capture_output=True,
                           text=True, errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in r.stdout.splitlines():
        address = line.partition(" ")[2]
        try:
            if "::" not in address and ("://" in address or ":" in address) and not address.startswith("file:"):
                out.append(_remote(address))
        except ValueError:
            pass
    return list(dict.fromkeys(out))


def trusted(access) -> list[str]:
    """The sites for this project: everyone's and its own."""
    data = access._load()
    mine, taken = _lists(data, str(access.root))
    return list(dict.fromkeys([*_names(data.get("sites")), *taken, *mine]))


def named(access) -> list[str]:
    """Without the remotes that were taken over: nobody read those before they were on the list."""
    data = access._load()
    return list(dict.fromkeys([*_names(data.get("sites")), *_lists(data, str(access.root))[0]]))


def _lists(data: dict, root: str) -> tuple[list[str], list[str]]:
    """This project's sites that the person added, and its remotes. A list from before they were apart: a whole repository was a remote."""
    mine, taken = _names(_by_project(data).get(root)), _by_project(data, "project_remotes").get(root)
    return (mine, _names(taken)) if taken is not None else ([x for x in mine if "/" not in x], [x for x in mine if "/" in x])


def _by_project(data: dict, key: str = "project_sites") -> dict:
    return data[key] if isinstance(data.get(key), dict) else {}


def _names(x) -> list[str]:
    return [y for y in x if isinstance(y, str)] if isinstance(x, list) else []


def trusts(access, address: str, git: bool = False) -> bool:
    """`git`: for git and gh, which may use the project's remotes too."""
    return any(covers(s, address) for s in (trusted if git else named)(access))


def on_card(ui, command: str) -> str:
    """The site that an approval card can offer to trust: only when that alone lets this very command run. The answer comes
    from the command, never from the panel."""
    from . import approvals, plaincurl
    trying, seen = plaincurl.trying, []
    trying.seen = seen
    try:
        plaincurl.rest(ui.access, command)
        found = {check(x) for x in seen}
        if len(found) != 1:
            return ""
        trying.site = found.pop()
        return "" if approvals.hands_off_asks(ui, command) else trying.site
    except (AttributeError, ValueError):
        return ""
    finally:
        trying.seen, trying.site = None, ""


def status(access, own: list[str]) -> dict:
    """What Settings shows: both lists, and whether there is a sandbox."""
    from . import sietch
    data, why = access._load(), sietch.missing()
    mine, taken = _lists(data, str(access.root)) if str(access.root) in _by_project(data) else ([], own)
    return {"type": "sites", "project": [{"site": x, "remote": x in own} for x in dict.fromkeys([*taken, *mine])],
            "every": [{"site": x, "remote": False} for x in _names(data.get("sites"))], "sandbox": why if len(why) <= 80 else why.partition(". ")[0], "open": allowed(access)}  # one line there


def message(ui, access, msg: dict) -> None:
    """The panel asks for the lists, or the person changed one there: `names` to add or remove, or whether sites can be added
    (`act` allow, `on`), and `id` to know the answer by.
    Never raises: this runs where the agent reads every message of the panel."""
    refused, own = [], remotes(access.root)
    if msg.get("act") == "allow":
        try:
            allow(access, msg.get("on") is True)
        except (OSError, ValueError):
            pass  # the answer says how it stands
    names = msg.get("names") if msg.get("act") in ("add", "remove") and isinstance(msg.get("names"), list) else []
    for name in names[:200]:
        try:
            if not isinstance(name, str) or len(name) > 300:
                raise ValueError("it is too long")
            change(access, name, msg["act"] == "add", not msg.get("every"), only=True, own=own)
        except Exception as e:
            refused.append({"site": str(name)[:60], "why": str(e) if isinstance(e, ValueError) else NOT_SAVED})
    try:
        ui.emit({**status(access, own), "refused": refused, "id": msg.get("id")})
    except Exception:
        ui.emit({"type": "sites", "project": [], "every": [], "sandbox": "mentat can't tell. Run: mentat doctor", "open": 0, "refused": refused, "id": msg.get("id")})


def record(access) -> list[str]:
    """Take over the git remotes, the first time Hands-off starts in this project. Never again after that: a command can
    write a remote. Returns the new ones."""
    if str(access.root) in _by_project(access._load()):
        return []
    found = remotes(access.root)
    with CHANGING:
        data = access._load()
        every = _by_project(data)
        if str(access.root) in every:
            return []
        every[str(access.root)] = []
        access._save({**data, "project_sites": every, "project_remotes": {**_by_project(data, "project_remotes"), str(access.root): found}})
    return found


def change(access, text: str, add: bool, project: bool = True, only: bool = False, own: list[str] | None = None) -> str:
    """Add a site or take it away (`only`: from that list, not from both). Returns it as saved. ValueError says why not."""
    settings.may_change()
    own = remotes(access.root) if own is None else own
    with CHANGING:
        if add and not allowed(access):
            raise ValueError(OFF)
        data, root = access._load(), str(access.root)
        every = _by_project(data)
        mine, taken = _lists(data, root) if root in every else ([], own)
        lists = {True: mine, False: _names(data.get("sites"))}
        was = mine, taken
        there = not add and any(text in x for x in (*lists.values(), taken))
        site = text if there or add and text in own else check(text)  # one saved before can be no site by today's rules
        if add:
            lists[project] = list(dict.fromkeys([*lists[project], site]))
        elif not any(site in x for x in (*lists.values(), taken)):
            raise ValueError("it isn't on the list")
        else:
            lists = {k: [x for x in v if x != site or only and k != project] for k, v in lists.items()}
            taken = [x for x in taken if x != site or only and not project]
        remotes_of = _by_project(data, "project_remotes")
        if root in every or (lists[True], taken) != was or add and project:  # else its remotes are still taken over when Hands-off starts
            every[root], remotes_of = lists[True], {**remotes_of, root: taken}
        access._save({**data, "sites": lists[False], "project_sites": every, "project_remotes": remotes_of})
    if (site in named(access)) < add:
        raise ValueError(NOT_SAVED)
    return site
