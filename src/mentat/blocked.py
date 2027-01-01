"""The sites that the sandbox kept a run's commands from: a line each under its answer, where the person can trust one.

The panel and the terminal name a line by its number, never by its site: what gets trusted is what the network cut
itself saw (netgate.py), not a text that came from somewhere else. A number means one site for as long as mentat runs,
and the panel's has a word of this process in it, so an old line can't stand for a new site after a restart."""
from __future__ import annotations

import re
import secrets
import threading

from . import netgate, sites

MOST = 3      # lines under an answer; the rest is a number
_LONG = 64    # a longer name is hard to read, and its end says whose site it is
_KEEP = 60    # lines that still work
OFF, CHECK = "trusting is off", "check the name before you add it"
# Anyone can get a name that ends in these.
_ANYONE = re.compile(r"(.+\.)?(github\.io|githubusercontent\.com|gitlab\.io|amazonaws\.com|cloudfront\.net|windows\.net|azurewebsites\.net|googleapis\.com|appspot\.com|run\.app|"
                     r"web\.app|firebaseapp\.com|herokuapp\.com|vercel\.app|netlify\.app|pages\.dev|workers\.dev|r2\.dev|fly\.dev|onrender\.com|ngrok(-free)?\.(app|dev|io)|"
                     r"trycloudflare\.com|loca\.lt|pipedream\.net|requestcatcher\.com|oast\.\w+|interact\.sh|sslip\.io|nip\.io)")


class Blocked:
    def __init__(self) -> None:
        self.lock = threading.Lock()  # never held while a file is read or git runs
        self.word = secrets.token_hex(4)
        self.now: dict[str, None] = {}  # blocked in this run, in a command that failed
        self.lines: dict[int, str] = {}  # number -> site
        self.last: tuple[list[int], int] = [], 0  # the last answer's lines, and how many sites more there were
        self.added: set[str] = set()  # trusted from a line, so the line can take it back
        self.timer: threading.Timer | None = None


def of(ui) -> Blocked:
    return ui.__dict__.setdefault("blocked_sites", Blocked())


def add(ui, names: list[str]) -> None:
    b = of(ui)
    with b.lock:
        b.now.update(dict.fromkeys(names))


def _why(name: str) -> str:
    """Why this site can't be trusted from a line, in a few words. "": it can."""
    try:
        host, _, names = sites.read(name)
        ip = sites._ip(host)
        if host in sites.SHARED and len(names) < sites.SHARED[host]:
            return "name a repository"
        sites.check(name)
    except ValueError:
        return "can't be trusted"
    return CHECK if len(name) > _LONG or "xn--" in host or ip and ip.is_global or _ANYONE.fullmatch(host) else ""


def _rows(ui, numbers: list[int]) -> list[dict]:
    b, trusted, on, rows = of(ui), sites.trusted(ui.access), sites.allowed(ui.access) > 0, []
    for n in numbers:
        if name := b.lines.get(n):
            host, port, _ = sites.read(name)
            yes = netgate.allowed(host, port or 443, trusted)
            rows.append({"id": f"{b.word}-{n}", "site": name, "trusted": yes, "undo": yes and name in b.added, "why": "" if yes else _why(name) or ("" if on else OFF)})
    return rows


def _take(ui) -> list[int]:
    """This run's sites become lines."""
    b = of(ui)
    with b.lock:
        names, b.now = list(b.now), {}
        if not names:
            return []
        first = max(b.lines, default=0) + 1
        new = dict(enumerate(names[:MOST], first))
        b.lines = dict(list({**b.lines, **new}.items())[-_KEEP:])
        b.last = list(new), max(0, len(names) - MOST)
        return b.last[0]


def _later(ui) -> None:
    """The switch turns itself off: then the lines say so."""
    b, left = of(ui), sites.allowed(ui.access)
    if b.timer:
        b.timer.cancel()
    b.timer = None
    if left and b.lines:
        b.timer = threading.Timer(left + 1, again, (ui,))
        b.timer.daemon = True
        b.timer.start()


def ends(ui, event: dict) -> dict:
    """An event on its way to the panel: the one that ends a run gets its lines."""
    if event.get("type") == "error":
        of(ui).now = {}  # not under a later answer
    if event.get("type") not in ("done", "cancelled") or event.get("idle") or event.get("reacted"):
        return event
    try:
        if numbers := _take(ui):
            event = {**event, "blocked": {"sites": _rows(ui, numbers), "more": of(ui).last[1]}}
            _later(ui)
    except Exception:
        pass  # the end of the run matters more
    return event


def again(ui) -> None:
    """What can be trusted may have changed: the lines as they are now."""
    try:
        if rows := _rows(ui, list(of(ui).lines)):
            ui.emit({"type": "blocked", "sites": rows})
            _later(ui)
    except Exception:
        pass  # they are asked for again at the next press


def message(ui, access, msg: dict) -> None:
    """The person pressed a line's button, or changed the sites in Settings. Never raises: this runs where the agent reads
    every message of the panel."""
    if msg.get("type") == "sites":
        sites.message(ui, access, msg)
        return again(ui)
    try:
        b, at = of(ui), str(msg.get("id"))[:40]
        n = int(at.removeprefix(b.word + "-")) if re.fullmatch(rf"{b.word}-\d{{1,9}}", at) else 0
        if n not in b.lines:  # from before a restart
            ui.emit({"type": "blocked", "sites": [{"id": at, "trusted": False, "undo": False, "why": CHECK}]})
            return
        press(ui, n, msg.get("act"))
    except Exception:
        pass  # the line says how it stands
    again(ui)


def press(ui, n: int, act) -> str:
    """Trust the site of a line in this project, or take that back. Returns the site. ValueError says why not."""
    b = of(ui)
    name = b.lines.get(n)
    if not name or act not in ("trust", "undo"):
        raise ValueError("there is no such line")
    if act == "undo" and name not in b.added:
        raise ValueError("it wasn't trusted here")
    if act == "trust" and (why := _why(name)):
        raise ValueError(why)
    done = sites.change(ui.access, name, act == "trust", only=True)
    (b.added.add if act == "trust" else b.added.discard)(name)
    return done


def typed(ui, text: str) -> str:
    """/trust: the last answer's blocked sites, by number. `on` and `off` are the switch, a site's name works too."""
    _take(ui)  # a terminal without lines under its answers
    try:
        if text.lower() in ("on", "off"):
            sites.allow(ui.access, text.lower() == "on")
            return "you can trust sites for 10 minutes" if text.lower() == "on" else "trusting new sites is off"
        if re.fullmatch(r"\d{1,9}", text):
            return f"trusted in this project: {press(ui, int(text), 'trust')}"
        if text:
            return f"trusted in this project: {sites.change(ui.access, text, True, only=True)}"
    except (ValueError, OSError) as e:
        return f"not trusted: {sites.typed_why(e) or 'it could not be saved'}"
    numbers, more = of(ui).last
    return lines({"sites": _rows(ui, numbers), "more": more}) or "no site was blocked"


def lines(shown: dict) -> str:
    out = []
    for x in shown["sites"]:
        n = x["id"].rpartition("-")[2]
        out.append(f"{n}. " + (f"Trusted {x['site']}" if x["trusted"] else f"Blocked {x['site']} · {x['why'] or f'/trust {n}'}"))
    return "\n".join([*out, *([f"and {shown['more']} more"] if shown["more"] else []),
                      *(["Trust sites for 10 minutes: /trust on"] if any(x["why"] == OFF for x in shown["sites"]) else []),
                      *(["Once you have checked a name, trust it with /trust and the whole name"] if any(x["why"] == CHECK for x in shown["sites"]) else [])])
