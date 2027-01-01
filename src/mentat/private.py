"""What must not go into a search, an address or a public post: figures and email addresses copied from the data a chat has
read, card numbers, and keys (secretscan.py).

No rule can tell a revenue from a version number. So a number counts only when this chat has seen it in data, compared by its
digits: 48,271,350 is also 48.27135 million. A rounded one isn't found, nor what a script sends. Kept in memory for the chat only."""
from __future__ import annotations

import itertools
import re
import threading
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import unquote_plus

from . import secretscan, sites, uploads
from .approvals import _SHELL_PROGS, _tokenize, each_command
from .guard import ghwords

_BEFORE = r"(?<![\w.,])(?<![A-Za-z]-)(?<!\d[:/-])[-+]?[$€£¥]?"  # no version, date, time, or name with a number such as ORA-00942
_AFTER = r"(?=[A-Za-z%µ°€$£]{0,3}(?![\w%])(?![.:/-]\d))"
_PLAIN = re.compile(_BEFORE + r"(\d+(?:\.\d+)?(?:[eE][-+]?\d{1,3})?)" + _AFTER)
_CELL = re.compile(_BEFORE.replace(".,]", ".]") + r"(\d+(?:\.\d+)?(?:[eE][-+]?\d{1,3})?)" + _AFTER)  # a comma before it is a table's
_GROUPS = [(re.compile(_BEFORE + r"(\d{1,3}(?:" + g + r"\d{3}){1,6}(?:" + p + r"\d+)?)(?!" + g + r"?\d)" + _AFTER), g, p)
           for g, p in ((",", r"\."), (r"\.", ","), (r"['’\u00a0\u202f ]", r"[.,]"))]
_COMMA = re.compile(_BEFORE + r"(\d+,\d+)(?![,.]\d)" + _AFTER)  # 93,47
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}")
_NOBODY = re.compile(r"(?i)git@|.*no-?reply|.*@(example\.|users\.noreply|localhost)")
_CARD = re.compile(r"(?<![\d.-])(?:\d[ -]?){12,18}\d(?![\d.-])")
_FILES = r"\.(?:csv|tsv|jsonl?|ndjson|txt|sql|xml|dat|xlsx?|parquet|jmp|db|sqlite3?|duckdb)"
_DATA = re.compile(r"(?i).+" + _FILES)
_READS = re.compile(r"(?i)\S" + _FILES + r"\b|(?:^|[\s;&|(])(?:sqlite3|psql|duckdb|mysql|jq|Rscript|node|(?:uv run )?python[\d.]*)\s+(?!-m\s+(?:pytest|unittest|pip|venv)|-V|--version)")
_NO_DATA = re.compile(r"(?i)((dev|test|docs?)[-_])?(requirements|constraints)([-_.](dev|test|docs?|base|prod|lock))?\.txt|(CMakeLists|robots)\.txt|(package(-lock)?|composer|[jt]sconfig(\.\w+)?|(\w+\.)?config|manifest|settings|launch|tasks)\.jsonc?|licen[cs]es?(\.txt)?|pom\.xml")
_VERSION = re.compile(r"(?i)\b(python|node|npm|java|jdk|go|rust|ruby|php|perl|gcc|clang|cmake|cuda|ubuntu|debian|fedora|postgres\w*|mysql|sqlite|redis|numpy|pandas|scipy|torch|pytorch|django|react|vue|angular|typescript|docker|kubernetes|linux|kernel|version|v)[ =@+]*v?\d+(\.\d+){1,5}(?![\d.]*\s?(?:%|[KMGT]i?B\b))")
_CODE = re.compile(r"(?i)\b(error|errno|code|status|sqlstate|port|line|pid|exit)\b(\W{0,3})\d+\b")  # what a search is for
_FETCH = {"curl", "wget", "http", "https", "xh", "xhs", "lynx", "w3m", "links", "aria2c"}
_FINDS = {"ddgr", "googler", "surfraw"}  # search programs, with no address in the command
_POSTS = {"issue": {"create", "comment", "edit", "close"}, "pr": {"create", "comment", "edit", "review", "close", "merge"}, "release": {"create", "edit", "upload"},
          "discussion": {"create", "comment"}, "gist": {"create", "edit"}}
_BEFORE_IT = {"env", "timeout", "nice", "time", "command", "do", "then", "else", "!", "sudo", "xargs", "nohup", "exec"}
_KNOWN = re.compile("|".join(map(re.escape, sorted(_FETCH | _FINDS | set(_SHELL_PROGS) | {"gh"}))) + r"|(?:python|node|ruby|perl|php)[\d.]*|uv|Rscript|deno|bun")
_CALLS = re.compile(r"urlopen|requests\.|httpx|fetch\(|http\.client|urllib")
_ADDRESS = re.compile(r"(?i)https?://[^\s'\"`<>|\\)]+")
_LOOKS = re.compile(r"(?i)[a-z][a-z0-9+.-]*://\S+|(?!-)(?:[a-z0-9-]+\.)+[a-z]{2,24}\.?(?::\d+)?(?:[/?#].*)?|(?:\d+\.\d+\.\d+\.\d+|\[[\da-f:.]+\])(?::\d+)?(?:[/?#].*)?")  # like an address
_USER = re.compile(r"(?i)^((?:https?://)?)[^/?#]*@")  # name@ or name:password@ before a site
_LATER = re.compile(r"[$`]|\{\}|^\d{1,5}$")  # the shell or xargs puts the site there, or it is the value of an option that isn't known here
_NAMED_FILE = re.compile(r"(?i)[^/?]+\.(?:html?|txt|json|csv|tgz|gz|zip|png|pdf|md|py|sh|log|xml|whl|out|tmp)")
_ISSUE = re.compile(r"(?<!\w)(?:[\w.-]{1,100}/[\w.-]{1,100})?#\d{1,6}\b|https?://github\.com/[\w.-]+/[\w.-]+/(?:issues|pull|discussions)/\d+\b")
_PRINTS = re.compile(r"\b(?:cat|tac|nl|head|tail|sed|awk|grep|cut|sort|uniq|jq)\s([^;&|]*)")  # commands whose output is part of a file
DATA_FILE = "\0a data file"  # one that goes out whole
_LEAST, _MOST = 3, 200_000  # digits that count, numbers kept
_FULL = .2  # so many of all whole numbers with these many digits: then one of them says nothing


def _value(text: str) -> tuple[str, bool]:
    """(the digits that count: 0.0420 -> 42, 48,200,000 -> 482; whether it has a part after the point). "" says nothing by itself."""
    try:
        plain = format(Decimal(text), "f")
    except InvalidOperation:
        return "", False
    point = "." in plain and bool(plain.partition(".")[2].strip("0"))
    out = plain.replace(".", "").strip("0")
    if not _LEAST <= len(out) <= 25 or not point and (re.fullmatch(r"(19|20)\d\d|[1-5]\d\d|80\d\d|(\d)\2+|1234\d*", plain) or not int(out) & int(out) - 1):
        return "", point  # a year, an HTTP answer, a usual port, 1234, 4096
    return out, point


def _numbers(text: str, table: bool) -> Iterator[tuple[str, bool]]:
    """Every number, in each way that people write one. In a `table` a comma can also stand between two."""
    rest = text
    for rx, group, _ in _GROUPS:
        for m in rx.finditer(rest):
            yield _value(re.sub(group, "", m[1]).replace(",", "."))
        if not table:
            rest = rx.sub(" ", rest)
    for m in _COMMA.finditer(rest):
        if not table or ";" in text[max(0, m.start() - 200):m.end() + 200]:
            yield _value(m[1].replace(",", "."))
    for m in (_CELL if table else _PLAIN).finditer(rest):
        yield _value(m[1])


def _card(text: str) -> bool:
    for m in _CARD.finditer(text):
        n = [int(c) for c in m[0] if c.isdigit()]
        if n[0] in (2, 3, 4, 5, 6) and len(set(n)) > 1 and sum(d if i % 2 == 0 else sum(divmod(2 * d, 10)) for i, d in enumerate(reversed(n))) % 10 == 0:
            return True
    return False


class Seen:
    """The figures and addresses that this chat has read, each with the name of its source."""

    def __init__(self) -> None:
        self.lock, self.numbers, self.emails, self.sizes = threading.Lock(), {}, {}, {}
        self.whole: set[str] = set()
        self.points: set[str] = set()  # seen with a part after the point, as most measured values are

    def add(self, text: str, source: str) -> None:
        text = text[:1_000_000]  # more than a model reads at once
        numbers = list(_numbers(text, True))
        with self.lock:
            for d, point in numbers:
                if d and point:
                    self.points.add(d)
                if d and d not in self.numbers:
                    if len(self.numbers) >= _MOST:  # the oldest go
                        self.points.discard(old := next(iter(self.numbers)))
                        self.numbers.pop(old)
                        if old in self.whole:
                            self.whole.remove(old)
                            self.sizes[len(old)] -= 1
                    self.numbers[d] = source
                    if not point:
                        self.whole.add(d)
                        self.sizes[len(d)] = self.sizes.get(len(d), 0) + 1
            for m in itertools.islice(_EMAIL.finditer(text), _MOST):
                if not _NOBODY.match(m[0]):
                    self.emails.setdefault(m[0].lower(), source)

    def found(self, text: str, post: bool = False) -> str:
        """Why this text must not go out, without the value, or "". In a `post` the number of an issue isn't a figure."""
        for line in text.splitlines():
            if hit := secretscan.scan_line(line, marks=False):
                return f"it holds a key or password ({hit[0]})"
        if _card(text):
            return "it holds a card number"
        text = _VERSION.sub(" ", _ISSUE.sub(" ", text) if post else text)
        with self.lock:
            for d, point in _numbers(text, False):
                if d in self.numbers and (point and d in self.points or self.sizes.get(len(d), 0) <= _FULL * 9 * 10 ** (len(d) - 1)):
                    return f"it holds a figure from {self.numbers[d]}"
            for m in _EMAIL.finditer(text):
                if m[0].lower() in self.emails:
                    return f"it holds an email address from {self.emails[m[0].lower()]}"
        return ""


def read(seen: Seen, path: Path, text: str) -> None:
    """A file that the chat reads. Code and notes aren't data: their numbers are in every search about them."""
    if _DATA.fullmatch(path.name) and not _NO_DATA.fullmatch(path.name):
        seen.add(text, path.name)


def printed(seen: Seen, command: str, text: str) -> None:
    """What a command printed that reads data: it names a data file, asks a database or runs a script."""
    if _READS.search(re.sub(r"[^\s;&|'\"/]+", lambda m: "" if _NO_DATA.fullmatch(m[0]) else m[0], command)):
        seen.add(_CODE.sub(r"\1\2", text), "this chat's data")


def _given(command: str) -> list[str]:
    """What the command puts in its variables or prints: Q=...; curl "$SITE?q=$Q"."""
    found = re.findall(r"(?:^|[\s;&|(])[A-Za-z_]\w*=(\"[^\"]*\"|'[^']*'|[^\s;&|]+)|\bfor\s+\w+\s+in\s+([^;\n]+)|\b(?:echo|printf)\s+([^;&|\n]+)", command)
    return [x.strip("'\"") for g in found for x in g if x]


def _post(access, words: list[str], command: str, root: Path) -> tuple[str, str] | None:
    """(the text that a gh command would post, the repository) when the person doesn't trust it. A gist is on nobody's list."""
    rest, options = ghwords.read(words[1:])
    api = rest[:1] == ["api"] and ghwords.values(options, "-f", "-F", "--field", "--raw-field", "--input")
    if not api and (len(rest) < 2 or rest[1] not in _POSTS.get(rest[0], ())):
        return None
    if api:
        named = ["/".join(m.groups()) if (m := re.search(r"repos/([\w.-]+)/([\w.-]+)", " ".join(rest))) else "the rest of GitHub"]
    else:  # the last -R counts, and an address in the place of a number before that
        named = (ghwords.values(options, "-R", "--repo") or [r.strip("'\"") for r in re.findall(r"\bGH_REPO=([^\s;&|]+)", command)])[-1:] + [re.sub("(?i)^http:", "https:", w) for w in rest[2:] if re.match("(?i)https?://", w)]
    where = [r if "://" in r else "https://" + (r if r.count("/") > 1 else "github.com/" + r) for r in named] or ["https://" + r for r in sites.remotes(access.root)]
    if rest[0] == "gist":
        where = ["https://" + "gist.github.com"]
    site = next((re.sub(r"^\w+://", "", w)[:80] for w in where if " " in w or rest[0] == "gist" or not sites.trusts(access, w, git=True)), "")
    if not site:
        return None
    text = ghwords.values(options, *(f"-{c}" for c in "tbncmdfF"), "--title", "--body", "--notes", "--comment", "--message", "--desc", "--field", "--raw-field", "--subject")
    text += [w for w in words[1:] if not re.fullmatch(r"\d+|https:/{2}\S+|/?repos/\S+", w)]  # not which issue it is
    piped = any(w in ("-", "/dev/stdin") or w.endswith("=@-") for w in words)
    text += [command.partition("<<")[2], *(_given(command) if "$" in "".join(text) or piped else [])]
    files = ghwords.values(options, "-F", "--field", "--body-file", "--notes-file", "--input", *(("-a", "--add") if rest[0] == "gist" else ())) + re.findall(r"[\w./~-]+", " ".join(re.findall(r"\$\(([^()]*)\)", " ".join(text))))
    files += rest[2:] if rest[0] in ("gist", "release") else []
    if piped:
        files += re.findall(r"(?<!<)<(?![<(])\s*([^\s;&|]+)", command) + " ".join(_PRINTS.findall(command)).split()
    files = [f.strip("'\"").partition("#")[0].rpartition("=")[2].lstrip("@") for f in files]
    if any(re.search(r"(?i)\.(csv|tsv|xlsx?|parquet|jmp|db|sqlite3?|duckdb)$", f) for f in files):
        return DATA_FILE, site
    folders = [root, *(root / d.strip("'\"") for d in re.findall(r"\bcd\s+([^\s;&|]+)", command))]
    for name in files:
        for f in {d / Path(name).expanduser() for d in folders}:
            try:
                text += [f.read_text(errors="replace")[:1_000_000]] if f.is_file() else []
            except (OSError, ValueError, RuntimeError):
                pass
    return "\n".join(text), site


def _looks(word: str) -> bool:
    """Whether a word looks like an address, where nothing says that it is one."""
    word = word if word.startswith("-") else _USER.sub(r"\1", word)
    return _LOOKS.fullmatch(word) is not None and not _NAMED_FILE.fullmatch(word)


def _unredirected(text: str, words: list[str]) -> list[str]:
    """These last words of a command without the files that it reads from and writes to: `> out.txt`."""
    try:
        tokens = _tokenize(text)
    except ValueError:
        return words
    files = [bool(i and tokens[i - 1][1] and set(tokens[i - 1][0]) & set("<>")) for i, (_, op) in enumerate(tokens) if not op]
    return [w for w, file in zip(words, files[len(files) - len(words):]) if not file]


def _away(access, command: str, depth: int = 0, root: Path | None = None) -> list[tuple[str, str, bool]]:
    """(the words that go out, the site, whether it is a post) for each part of the command that goes to a site the person doesn't trust."""
    out = []
    for text, _ in each_command(command):
        try:
            words = [w for w, op in _tokenize(text) if not op]
        except ValueError:
            words = text.split()
        runner = bool({"sudo", "xargs", "env", "timeout", "nice"} & set(words[:3]))
        while words and (re.match(r"\w+=", words[0]) or words[0] in _BEFORE_IT or re.fullmatch(r"\d+[smh]?|-\S+", words[0])):
            words = words[1:]
        if runner and (at := next((i for i, w in enumerate(words) if _KNOWN.fullmatch(Path(w).name)), 0)):
            words = words[at:]  # sudo -u bob curl, xargs -I {} curl
        prog = Path(words[0]).name if words else ""
        places = []
        if prog in _FETCH:
            given = _given(command) if "$" in text or "xargs" in text else []
            run = _unredirected(text, words)[1:]
            named = uploads.places(prog, run) if prog in uploads.READ else []
            places = [w for w in named if w and not _LATER.search(uploads.host(w))] + [w for w in run if _ADDRESS.match(w)] + [w for w in [*given, *([] if prog in uploads.READ else [w for before, w in zip(["", *run], run) if before not in ("-o", "-O", "-H", "-A", "-e")])] if _looks(w)]
            words = [*words, *given]
        elif prog in _FINDS and len(words) > 1:
            out.append((" ".join(words), "a search site", False))
        elif prog == "gh" and access:
            out += [(*p, True)] if (p := _post(access, words, command, root or access.root)) else []
        elif prog in _SHELL_PROGS and depth < 3 and (at := next((i for i, w in enumerate(words[:-1]) if re.fullmatch(r"-[A-Za-z]*c", w)), 0)):
            out += _away(access, words[at + 1], depth + 1, root)
        elif prog == "eval" and depth < 3:
            out += _away(access, " ".join(words[1:]), depth + 1, root)
        elif re.match(r"python|node|ruby|perl|php|uv$|Rscript|deno|bun", prog) and _CALLS.search(command):
            places = _ADDRESS.findall(command)
        for p in places:
            if not uploads.local(p) and not (access and sites.trusts(access, p if "://" in p else ("https://" if prog in ("https", "xhs") else "http://") + p)):  # as they read a bare name
                out.append((" ".join(words), uploads.host(p)[:80], False))
    return out


def stops(seen: Seen, access, command: str, before: int = 0, root: Path | None = None) -> str:
    """Why this command must not run as it is, for the model: it would take something private to a site that the person
    doesn't trust. "" when it is fine. `before`: how often this chat was stopped already. `root`: where the command runs."""
    for text, site, post in _away(access, command, 0, root):
        if why := "it posts a whole data file" if text == DATA_FILE else seen.found(text, post) or seen.found(unquote_plus(text), post):
            site = "that address" if seen.found(site) else site
            return (f"error: [fix-arg] NOT RUN: {why}, and {site} is not on the person's list of trusted sites. Nothing was sent. " + (
                "Take it out of the text, or ask the person." if post else
                "Leave every figure out, or use a made-up one." if before < 2 else
                "Stop searching for this. Answer without it, or ask the person: they can run it themselves or trust the site."))
    return ""
