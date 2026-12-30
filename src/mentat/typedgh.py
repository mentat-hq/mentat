"""`gh`, typed in the page's terminal, for what only reads (the rest asks first: ghcard.py). The shell there is in the sandbox and has no sign-in, so the wrapper `guard/gh` asks at
the same door as git (typedgit.py), and gh runs outside: in an empty folder of mentat's own, with a `git` that only fails, and only for the
repository that the project's remote named before the shell started.

Any program in the sandbox can ask. So `fenced` lets nothing through that names another repository, prints the sign-in or starts a program."""
from __future__ import annotations

import codecs
import contextlib
import os
import re
import select
import signal
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from . import pushing, signin
from .workspace import command_env

SECONDS = 1800
_MEMORY, _CPU = 2 << 30, 120  # --jq is a program of the one who asks: it could take all there is
_OURS = re.compile(r"(GH_(?!TOKEN$|ENTERPRISE_TOKEN$|CONFIG_DIR$)|GIT_|GLAMOUR_|CLICOLOR|LESS|LV$|(PAGER|BROWSER|DEBUG|EDITOR|VISUAL|CODESPACES)$)\w*")
_AGAIN = "\x1b[0;0H"  # gh starts its screen again with this, as for `gh run watch`
_ESCAPES = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|[\]PX^_].*?(\x07|\x1b\\|$)|[ -/]*[0-~])|[^\n\t\f -~\u00a0-\U0010ffff]", re.DOTALL)
# What a search may filter by. Not repo, org, user and their like: GitHub adds up the places that a search names
_FILTERS = {"is", "state", "type", "in", "label", "author", "assignee", "mentions", "commenter", "involves", "milestone", "head", "base", "draft", "review", "reviewed-by",
            "review-requested", "status", "reason", "no", "linked", "sort", "created", "updated", "closed", "merged", "comments", "reactions", "interactions", "sha"}

_PART = re.compile(r'"[^":()\\]*"|-?[a-z-]+:("[^"()\\]*"|[^\s":()\\]([^\s":()\\]|(?<=\d):(?=\d))*)|[^\s":()\\]+')


class No(ValueError):
    """What the person reads in the place of an answer."""


def _split(words: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """The options with their values, and the other words, as `signin._plain` reads them."""
    options, names, letters, i = [], [], signin._BARE_LETTERS.get(" ".join(words[:2]), ""), 2
    while i < len(words):
        name, is_, value = words[i].partition("=")
        if not name.startswith("-") or name == "-":
            names.append(words[i])
        elif is_ or (name[2:] in signin._BARE if name.startswith("--") else name[1:] in letters):
            options.append((name, value))
        else:
            i += 1
            options.append((name, words[i] if i < len(words) else ""))
        i += 1
    return options, names


def _search(text: str) -> bool:
    """Whether a search stays in the repository that gh puts beside it. GitHub adds up the places that a search names, an OR or a bracket could
    lead out of gh's own, and an open quote could swallow the repository: so only plain words, quoted ones, and the filters above."""
    return all(_PART.fullmatch(x) and x.upper() not in ("OR", "NOT", "AND") and ((m := re.match(r"-?([a-z-]+):", x)) is None or m[1] in _FILTERS) for x in re.findall(r'(?:"[^"]*"|[^ "]|")+', text))


def fenced(words: list[str], place: str, access: object, branch: str = "") -> list[str]:
    """gh's words for this repository alone. `No` for all others."""
    words, i = list(words), 0
    while i < len(words):  # the repository goes before or after the command
        name, is_, value = words[i].partition("=")
        if name not in ("-R", "--repo"):
            i += 1
            continue
        value = value if is_ else next(iter(words[i + 1:i + 2]), "")
        if (value if value.count("/") > 1 else "github.com/" + value).lower() != place.lower():
            raise No(f"here gh works only for {place}. For others use your own terminal")
        del words[i:i + (1 if is_ else 2)]
    own = f"this gh command has no sign-in here: {pushing.OWN}"
    if len(words) < 2 or words[1] not in signin._LOOKS or words[1] not in signin._GH.get(words[0], ()):
        raise No(own)
    if words[:2] == ["repo", "view"]:
        names = _split(words)[1]
        if len(names) > 1 or names and (names[0] if names[0].count("/") > 1 else "github.com/" + names[0]).lower() not in (place.lower(), "https://" + place.lower()):
            raise No(f"here gh works only for {place}. For others use your own terminal")
        words = [w for w in words if w not in names]
    here = re.compile("https://" + re.escape(place) + r"/(?:pull|issues|actions/runs)/(\d+)(?:[/?#].*)?", re.I)
    words = [m[1] if (m := here.fullmatch(w)) else w for w in words]
    options, names = _split(words)
    if words[0] == "pr" and words[1] in ("view", "checks", "diff") and not names and branch:
        words = [*words, branch]
        options, names = _split(words)
    if any("://" in w or re.match(r"\s*https?:", w, re.I) for w in words):  # gh takes an address with one slash too
        raise No(f"here gh works only for {place}. For others use your own terminal")
    if not signin._plain(["gh", *words], Path("/"), access):
        raise No(own)
    if any(name in ("-F", "--body-file", "-w", "--web") for name, _ in options):
        raise No(own)
    if words[0] == "run" and not all(re.fullmatch(r"\d+", x, re.ASCII) for x in (*names, *(v for k, v in options if k in ("-j", "--job")))):
        raise No("this takes a run by its number")  # gh puts it into the address as it is, also with ../ in it
    for name, value in options:
        if name in ("-S", "--search") and not _search(value) or name not in ("-S", "--search", "-q", "--jq", "-t") and re.search(r'["()\\]|[^\S ]|[^ -~\u00a0-\U0010ffff]', value):  # gh puts quotes around a value only for some of these signs
            raise No(f"a search has to stay in this repository. For this one {pushing.OWN}")
    return words if words[0] == "repo" else [*words, "-R", place]


def _env(own: Path, columns: int, host: str) -> dict[str, str]:
    env = {k: v for k, v in command_env().items() if not _OURS.fullmatch(k)}
    if os.environ.get("GH_HOST", "").lower() != host.lower():  # gh would send these to whatever host the remote names
        env = {k: v for k, v in env.items() if k not in ("GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")}
    more = {"GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "GH_NO_UPDATE_NOTIFIER": "1", "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1", "GH_SPINNER_DISABLED": "1", "NO_COLOR": "1",
            "GIT_TERMINAL_PROMPT": "0", "XDG_CACHE_HOME": str(own / "cache"), "XDG_STATE_HOME": str(own / "state")}
    if columns:
        more["GH_FORCE_TTY"] = str(columns)
    return env | more


def run(words: list[str], place: str, zones: list[Path], within: str, asks: socket.socket, tell: Callable[..., None], columns: int = 0) -> int:
    """`within`: mentat's folder that no program of the sandbox can write to. `columns`: of the terminal that gh writes for. Then its text comes without control
    characters, and else byte for byte, as for a patch. It ends with the one who asks."""
    with tempfile.TemporaryDirectory(dir=within, prefix="gh-", ignore_cleanup_errors=True) as top:
        own = Path(top)
        for name in ("bin", "empty"):
            (own / name).mkdir()
        (own / "bin/git").write_text("#!/bin/sh\necho 'fatal: not a git repository' >&2\nexit 1\n")
        (own / "bin/git").chmod(0o755)
        path = signin._path(zones)
        env = _env(own, columns, place.partition("/")[0]) | {"PATH": f"{own / 'bin'}{os.pathsep}{path}"}
        if words[0] == "repo":
            words = [*words, place]
        try:
            proc = subprocess.Popen(["gh", *words], cwd=own / "empty", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        except FileNotFoundError:
            raise No("gh isn't on this computer") from None
        with contextlib.suppress(OSError, ValueError, ImportError, AttributeError):  # only Linux has it
            import resource
            resource.prlimit(proc.pid, resource.RLIMIT_DATA, (_MEMORY, _MEMORY)), resource.prlimit(proc.pid, resource.RLIMIT_CPU, (_CPU, _CPU))
        read = {f: (name, codecs.getincrementaldecoder("utf-8")("surrogateescape")) for f, name in ((proc.stdout, "out"), (proc.stderr, "err"))}
        cut = {"out": "", "err": ""}
        until = time.monotonic() + SECONDS
        try:
            while read:
                ready = select.select([*read, asks], [], [], 5)[0]
                if asks in ready:
                    raise OSError("nobody waits for it")
                if time.monotonic() > until:
                    raise No(f"it took longer than {SECONDS // 60} minutes")
                for f in ready:
                    data = os.read(f.fileno(), 16384)
                    name, decoder = read[f]
                    text = cut[name] + decoder.decode(data, not data)
                    if columns:
                        cut[name] = m[0] if data and (m := re.search(r"\x1b[^a-zA-Z\x1b]{0,20}$", text)) else ""  # a sign that the next piece ends
                        text = _ESCAPES.sub("", text[:len(text) - len(cut[name])].replace("\f", "").replace(_AGAIN, "\f"))
                    if text:
                        tell(asks, **{name: text})
                    if not data:
                        del read[f]
            return proc.wait(10)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            proc.stdout.close(), proc.stderr.close()
