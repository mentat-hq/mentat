"""What mentat may read and write outside the project, secrets, .env/direnv and value masking.

Rules (agreed with the person, Dec 2026):
- Inside the project: free to read; edits follow the Ask/Edit/Auto mode.
- Extra readable folders (e.g. a sibling ETL repo): read freely. Kept in ~/.config/mentat/access.json
  ("read_folders"), added from the panel or by answering "always" once.
- Anywhere else: reading asks once ("once" / "always allow this folder" / "no").
- Writes outside the project always ask, in every mode.
- Credentials (~/.ssh, cloud CLIs, keys, .netrc...): ask every time, never remembered.
- .env / .envrc: reading asks once per project, and every time outside it. Values from .env files and direnv are masked
  (KEY=••••) in everything the model sees, so they never land in chat history, files or commits,
  unless the person turns on "trust this project" (shows real values).
- Commands run with the project's direnv environment when direnv is installed and allowed.
"""

from __future__ import annotations

import contextlib
import fnmatch
import functools
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
from collections.abc import Iterable, Iterator
from pathlib import Path
from urllib.parse import unquote

from . import envrc as envrc_files, links
from .cmdrules import covers, started
from .startopts import starts_program

MASK = "••••"
_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
_SECRET_DIRS = (".ssh", ".aws", ".gnupg", ".azure", ".kube", ".config/gcloud", ".docker", ".password-store",
                ".config/gh", ".config/vastai", ".oci",
                ".config/mentat", ".local/share/mentat/undo")  # the last two: mentat's own settings and approvals, and what files once held
_SECRET_FILES = (".netrc", ".git-credentials", ".pgpass", ".npmrc", ".pypirc")
_SECRET_NAMES = re.compile(r"^(id_(rsa|dsa|ecdsa|ed25519)(_sk)?|.*\.(pem|key|p12|pfx|kdbx|keystore|jks))$", re.I)
_ENV_SAFE_SUFFIXES = (".example", ".sample", ".template", ".dist", ".defaults")


def is_env_file(p: Path) -> bool:
    n = p.name.lower()  # some disks and programs take .ENV for .env
    if n == ".envrc" or n == ".env":
        return True
    return n.startswith(".env.") and not n.endswith(_ENV_SAFE_SUFFIXES)


_AT_FILE = re.compile(r"@|(?<==)<")  # curl's -d @file, -F name=@file, -F name=<file
_FILE_URL = re.compile(r"\b(?:file|open):(?://[^/\s]*(?=/))?([^\s?#;,]+)", re.I)
_WEB_URL = re.compile(r"(?<!@)(?<!=<)\b(?!file:)[a-z][\w+.-]{0,20}://[^\s;,]*", re.I)
_GLOB_SCHEME = re.compile(r"^[\w\[\]{}-]*[\[{][\w\[\]{}-]*://")  # curl reads fil{e}:// and fi[l-l]e:// as file://
# These take a word with an @ in it as plain text, never as the name of a file to open.
_AT_IS_TEXT = {"grep", "egrep", "fgrep", "rg", "sed", "echo", "printf", "find", "ls", "cat"}


def at_opens_file(prog: str, sub: str, word: str) -> bool:
    """False when `@x` in this argument is only text. `sub` is what follows the program: other git commands run others."""
    return word.startswith("-") or not (prog in _AT_IS_TEXT or (prog == "git" and sub in ("commit", "grep", "log", "tag")))


def file_args(word: str, at: bool = True) -> list[str]:
    """The files that a program opens itself when a word names them its own way: @file, name=@file, name@file,
    name=<file (each maybe quoted, or a list: @a,b;type=x), unless not `at`, and file: URLs."""
    text = _WEB_URL.sub("", _GLOB_SCHEME.sub("file://", word))
    out = [unquote(m.group(1)) for m in _FILE_URL.finditer(text)]
    marks = [m.end() for m in _AT_FILE.finditer(text)] if at else []
    if len(marks) > 50:  # a long list of addresses: each part once
        out += re.split(r"[@<;,]", text)
        marks = []
    for i in marks:
        out += [text[i:], *re.split(r"[;,]", text[i:])]
    out = [x.strip(" '\"\\") for x in out]
    return [x for x in dict.fromkeys(out) if x and not re.match(r"~\d*(?:$|[.^~:])", x)]  # git's @~1


CHANGING = threading.RLock()  # around reading, changing and saving access.json: the panel can change it while a command runs


def _alone(f):
    @functools.wraps(f)
    def g(*args, **kwargs):
        with CHANGING:
            return f(*args, **kwargs)
    return g


@contextlib.contextmanager
def one_writer(lock: Path):
    """One writer at a time: reading, changing and writing back must not lose what a second window saves."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "a") as f:
        try:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        except ImportError:  # native Windows; closing the file lets go
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        yield


def write_json(path: Path, data: dict) -> None:
    """In one step: a menu or a second mentat reading now must not see half a file and take it for empty."""
    path.parent.mkdir(parents=True, exist_ok=True)
    real = path.resolve()
    new = real.with_name(f"{real.name}.{os.getpid()}.{threading.get_ident()}.new")
    new.write_text(json.dumps(data, indent=2))
    os.replace(new, real)


def _under(p: Path, folder: Path) -> bool:
    return p == folder or folder in p.parents


# Folders Hands-off mode may never be given as a whole: deleting one of these loses everything under it.
_SYSTEM_DIRS = {"/", "/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib64", "/opt", "/proc", "/root", "/run",
                "/sbin", "/srv", "/sys", "/usr", "/var", "/mnt", "/media", "/snap", "/Users", "/System",
                "/Library", "/Applications", "/private"}


def hands_off_folder_refusal(folder: str | Path, home: Path | None = None) -> str:
    """Why this folder can't be a Hands-off folder ('' when it can): never the home folder, a folder that
    contains it, or a whole system folder."""
    try:
        p = Path(folder).expanduser().resolve()
        is_folder = p.is_dir()
    except (OSError, RuntimeError):
        return "not a valid path"
    h = (home or Path.home()).resolve()
    if p == h or p in h.parents:
        return "it is your home folder or contains it"
    if str(p) in _SYSTEM_DIRS or len(p.parts) < 2:
        return "it is a whole system folder"
    return "" if is_folder else "not a folder"


def hands_off_folders(root: Path, saved: list[str] | None = None, home: Path | None = None) -> list[dict]:
    """The folders the Hands-off menu offers, in the terminal and on the page: {path, kind, why, on}, ticked ones first.
    Only a git project starts ticked, since deletes elsewhere can't be undone, and none in a folder of links: commands there
    still run in the person's own checkouts. `saved` (the last pick) wins over that."""
    home, out = (home or Path.home()).resolve(), {}
    picked = [str(Path(x).expanduser().resolve()) for x in saved or [] if not hands_off_folder_refusal(x, home)]
    for folder, kind, why, on in [
            *((p, "git", "This project. Git keeps what's committed", not links.of(root)) if (p / ".git").exists() else
              (p, "folder", "This project. No git, no undo", False) for p in links.projects(root)),
            (home / "Downloads", "download", "Deletes here can't be undone", False),
            *((x, "folder", "Picked last time", True) for x in picked)]:
        if not hands_off_folder_refusal(folder, home) and str(path := Path(folder).resolve()) not in out:
            out[str(path)] = {"path": str(path), "kind": kind, "why": why, "on": str(path) in picked if picked else on}
    return sorted(out.values(), key=lambda f: not f["on"])


class Access:
    def __init__(self, root: Path, home: Path | None = None, extra_read: list[str] | None = None):
        self.root = root.resolve()
        self.home = (home or Path.home()).resolve()
        self.store = self.home / ".config" / "mentat" / "access.json"
        self.extra_read = [Path(x).expanduser().resolve() for x in (extra_read or []) if x]
        self.session_ok: set[Path] = set()
        self.named_ok: set[Path] = set()
        self.trees: list[Path] = []   # in a folder of links: the chat's own one, and its worktrees
        self.runs_in: Path | None = None  # the folder of the command being judged: a worktree's files can differ from root's
        self._secrets: list[str] | None = None
        self.env_seen: set[Path] = set()  # .env files elsewhere that the person let mentat read: masked too
        self._direnv: dict[str, str] | None = None
        self._direnv_key: tuple | None = None
        self._direnv_ok = 0

    # ---------- persisted settings ----------

    @property
    def allowed_commands(self) -> list[str]:
        """Commands that run without asking in every project, as the file has them now: any window may change them."""
        return [x for x in self._load().get("allowed_commands", []) if isinstance(x, str)]

    def _load(self) -> dict:
        try:
            data = json.loads(self.store.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save(self, data: dict) -> None:
        try:
            write_json(self.store, data)
        except OSError:
            pass

    @_alone
    def _add(self, key: str, value: str) -> None:
        data = self._load()
        items = [x for x in data.get(key, []) if isinstance(x, str)]
        if value not in items:
            items.append(value)
        data[key] = items
        self._save(data)

    @_alone
    def _remove(self, key: str, value: str) -> None:
        data = self._load()
        data[key] = [x for x in data.get(key, []) if x != value]
        self._save(data)

    @_alone
    def hands_off_picked(self, folders: list[str] | None = None) -> list[str]:
        """The Hands-off folders picked last time in this project; `folders` saves a new pick."""
        data = self._load()
        old = data.pop("worm_folders", None)  # what the key was called until Dec 2026
        every = {k: v for d in (old, data.get("hands_off_folders")) if isinstance(d, dict) for k, v in d.items()}
        if folders is not None:
            every[str(self.root)] = folders
            self._save({**data, "hands_off_folders": every})
        mine = every.get(str(self.root))
        return [x for x in mine if isinstance(x, str)] if isinstance(mine, list) else []

    # ---------- remembered command approvals (per project) ----------

    def command_rules(self) -> list[dict]:
        """[{"kind": "exact"|"prefix", "rule": str}] remembered for this project."""
        rules = self._load().get("command_rules", {}).get(str(self.root), [])
        return [r for r in rules if isinstance(r, dict) and r.get("kind") in ("exact", "prefix")
                and isinstance(r.get("rule"), str) and r["rule"]
                and not r["rule"].startswith("mcp:")]  # a yes to an MCP tool, from when mentat had them, is no command

    @_alone
    def add_command_rule(self, kind: str, rule: str) -> None:
        data = self._load()
        allp = data.get("command_rules") if isinstance(data.get("command_rules"), dict) else {}
        cur = [r for r in allp.get(str(self.root), []) if isinstance(r, dict)]
        rule = rule.strip()
        if kind == "prefix":
            # Prune unchained exact rules that this prefix covers. Prefix rules never cover each other: `make` is not `make deploy`.
            cur = [r for r in cur if not (
                r.get("kind") == "exact" and (r.get("rule") == rule or str(r.get("rule", "")).startswith(rule + " "))
                and covers(rule, str(r.get("rule", "")))
                and not any(op in str(r.get("rule", "")) for op in ("|", "&&", "||", ";", "\n"))
            )]
        if {"kind": kind, "rule": rule} not in cur:
            cur.append({"kind": kind, "rule": rule})
        allp[str(self.root)] = cur
        data["command_rules"] = allp
        self._save(data)

    @_alone
    def remove_command_rule(self, kind: str, rule: str) -> bool:
        data = self._load()
        allp = data.get("command_rules") if isinstance(data.get("command_rules"), dict) else {}
        cur = [r for r in allp.get(str(self.root), []) if isinstance(r, dict)]
        new = [r for r in cur if not (r.get("kind") == kind and r.get("rule") == rule)]
        allp[str(self.root)] = new
        data["command_rules"] = allp
        self._save(data)
        return len(new) < len(cur)

    @_alone
    def remove_global_command(self, rule: str) -> bool:
        had = rule in self.allowed_commands
        self._remove("allowed_commands", rule)
        return had

    def command_touches_secrets(self, command: str) -> bool:
        """Any path-like word (or a word inside a quoted remote command) that is credentials or .env."""
        return any(self.is_secret(p) or is_env_file(p) for p in self._named(command))

    def saw_envs(self, command: str) -> None:
        """Before a command runs: the values of a .env that it names, also after a `cd`, are masked in what it prints. The project's top ones always are."""
        command, folders = os.path.expandvars(command), [self.root]
        for m in re.finditer(r"""\bcd\s+(?:-\S*\s+)*(?:'([^']+)'|"([^"]+)"|([^\s;&|()'"]+))""", command):
            to = Path(os.path.expanduser(m[1] or m[2] or m[3]))
            folders += [self.root / to, folders[-1] / to]
        for p in self._named(command, dict.fromkeys(folders)):
            if is_env_file(p) and p.parent != self.root:
                self.saw_env(p)

    def _named(self, command: str, after_cd: Iterable[Path] = ()) -> Iterator[Path]:
        words = dict.fromkeys(re.findall(r"[^\s'\"=<>|;&()`,]+", command))
        for r in dict.fromkeys(r for w in words for r in [w, *self.path_readings(w)]):
            if not ("/" in r or r.startswith("~") or "." in r):
                continue
            for base in after_cd or [self.root]:
                try:
                    yield (base / Path(r).expanduser()).resolve()
                except (OSError, ValueError, RuntimeError):
                    continue

    def read_folders(self) -> list[Path]:
        saved = [Path(x).expanduser().resolve() for x in self._load().get("read_folders", []) if isinstance(x, str)]
        return list(dict.fromkeys(self.extra_read + saved))

    def _too_much(self, folder: Path) -> bool:
        """The home folder or one around it: it would open every file of yours at once, to commands in Sietch too."""
        return _under(self.home.resolve(), folder)

    def add_read_folder(self, folder: str) -> str:
        p = Path(folder).expanduser().resolve()
        if not p.is_dir():
            return f"not a folder: {p}"
        if self._too_much(p):
            return f"{p} is too much: pick a folder inside your home folder"
        self._add("read_folders", str(p))
        return f"mentat can now read {p}"

    def env_allowed(self) -> bool:
        return str(self.root) in self._load().get("env_read_projects", [])

    def env_trusted(self) -> bool:
        return str(self.root) in self._load().get("env_trusted_projects", [])

    def set_env_trusted(self, on: bool) -> str:
        (self._add if on else self._remove)("env_trusted_projects", str(self.root))
        self._secrets = None
        return ("Trusted: .env and direnv values are shown to the model in this project."
                if on else "Not trusted: .env and direnv values are masked in this project.")

    # ---------- classification ----------

    def is_secret(self, p: Path) -> bool:
        if any(_under(p, self.home / d) for d in _SECRET_DIRS):
            return True
        if p.parent == self.home and p.name.lower() in _SECRET_FILES:
            return True
        return bool(_SECRET_NAMES.match(p.name))

    @property
    def folders(self) -> list[Path]:
        """The project's real folders: root, or in a folder of links the folders they lead to, without root. And the
        chat's own folder of links, and a worktree outside its project: one in a subfolder has it at the top of its repository."""
        own = links.projects(self.root)
        return own + [t for t in self.trees if not any(_under(t, f) for f in own)]

    def where(self, p: Path) -> str:
        if _under(p, self.root) or any(_under(p, f) for f in self.folders):
            return "project"
        if any(_under(p, f) for f in self.read_folders()):
            return "extra"
        return "outside"

    def check(self, p: Path, ui, write: bool = False) -> None:
        """Raise PermissionError when the person says no. Asks according to the rules above."""
        p = p.resolve()
        place = self.where(p)
        from . import approvals, sietch
        named = place != "project" and not write and not is_env_file(p) and not p.is_dir() and sietch.secret_name(p.name) and not approvals.in_hands_off(ui, p)
        if named and p in self.named_ok and not self.is_secret(p):
            return
        if self.is_secret(p) or named:  # as for a command
            if not ui.approve_access(str(p), "credentials", ["once"]) == "once":
                raise PermissionError(f"the person did not allow access to {p} (credentials)")
            if named:
                self.named_ok.add(p)
            return
        if is_env_file(p) and not write and not (place == "project" and self.env_allowed()):
            ans = ui.approve_access(str(p), "env", ["once", "always"] if place == "project" else ["once"])
            if ans == "always":
                self._add("env_read_projects", str(self.root))
            elif ans != "once":
                raise PermissionError(f"the person did not allow reading {p.name}")
            if place != "project":
                return self.saw_env(p)
        if place == "project":
            return
        if write:
            # Outside the project: approve_edit always asks (Workspace forces it); nothing more here.
            return
        if any(sietch.opens(f, p, self.home) for f in (*self.read_folders(), *self.session_ok)):
            return
        folder = p if p.is_dir() or sietch.asks(p, self.home) else p.parent
        ans = ui.approve_access(str(p), "outside", ["once", "always"])
        if ans == "always" and not self._too_much(folder):
            self._add("read_folders", str(folder))
        elif ans in ("once", "always"):
            self.session_ok.add(p)
        else:
            raise PermissionError(f"the person did not allow reading {p} (outside the project)")

    def saw_env(self, p: Path) -> None:
        if p not in self.env_seen:
            self.env_seen.add(p)
            self._secrets = None

    # ---------- shell commands ----------

    def command_paths_ok(self, command: str, attached: bool = True, zones: list[Path] | None = None) -> bool:
        """For auto-run read commands: every path-like argument must be in the project or an extra
        folder, and not a credential or .env file. Otherwise the command needs approval. `attached` also
        reads paths stuck to an option or a NAME= (off for ssh and docker, whose paths are elsewhere).
        `zones` are more folders that count as inside (Hands-off's)."""
        try:
            words = shlex.split(command)
        except ValueError:
            return False
        if attached and leaves_by_wildcard(command):
            return False
        for w in words[1:]:
            if w.count("=") > 50:
                return False
            if attached:
                vals = self.path_readings(w, at_opens_file(words[0], words[1], w))
            else:
                vals = w.split("=", 1)[1:] if w.startswith("-") else [w]
            if not all(self._path_ok(v, zones) for v in vals):
                return False
        return True

    def _path_ok(self, val: str, zones: list[Path] | None = None) -> bool:
        """False when `val` reads as a path that leaves the allowed folders, or that can't be resolved (~+)."""
        try:
            if not val or not ("/" in val or val.startswith(("~", ".")) or (self.root / val).exists()):
                return True
            p = links.real(self.root / Path(val).expanduser())
        except (OSError, RuntimeError, ValueError):  # links in a circle
            return False
        if self.is_secret(p) or is_env_file(p):
            return False
        return self.where(p) != "outside" or any(_under(p, z) for z in zones or [])

    def path_readings(self, w: str, at: bool = True) -> list[str]:
        """Every part of an argument that a program may take as a path: the word, what follows each `=`, the
        value attached to a short option (-C../x, or -xf/tmp/a after bundled letters), and file_args."""
        out = [] if w.startswith("-") else [w]
        if w.startswith("-") and not w.startswith("--") and w not in ("-d/", "-t/", "-F/"):  # cut, sort, awk
            out.append(w[2:])
            if m := _ATTACHED_PATH.match(w):
                rest = w[m.end():]
                # -Isrc/a and -Sfoo/bar aren't a path starting at the slash; -xf/tmp/a is.
                if rest[0] == "." or (_real_root_path(rest) and (
                        not (self.root / w[2:].split("/")[0]).exists() or Path(rest).exists())):
                    out.append(rest)
            if "." in w:  # -sT.env
                out.append(w[w.index("."):])
        parts = w.split("=")
        out += ["=".join(parts[i:]) for i in range(1, len(parts))]
        out += file_args(w, at)
        return out + [re.sub(r"[{}]", "", x) for x in out if "{" in x]  # curl's -T '{file}'

    def code_paths_ok(self, text: str, shell: bool = False, zones: list[Path] | None = None,
                      strict: bool = True) -> bool:
        """The same check for each path-like piece of a word that a program may run as code. An absolute piece
        counts when its top folder exists, so a regex like /foo/ isn't read as a path. Not `strict`: a $NAME that
        can't be read passes, since the command runs in the sandbox."""
        if strict and _ENV_PATH.search(text):
            return False
        for piece in re.findall(r"[^\s'\"(){}\[\];|&<>,=`]+", text):
            if piece == "/dev/null" or not ("/" in piece or piece.startswith(("~", ".."))):
                continue
            if piece.startswith("/") and not (_real_root_path(piece) if piece.strip("/") else shell):
                continue
            if not self._path_ok(piece, zones):
                return False
        return True

    def direnv_env(self) -> dict[str, str] | None:
        """The project's direnv environment (cached until .envrc changes), or None."""
        exe = shutil.which("direnv")
        envrc = next((d / ".envrc" for d in [self.root, *self.root.parents] if (d / ".envrc").is_file()), None)
        if not exe or not envrc:
            return None
        key, before = (str(envrc), envrc.stat().st_mtime), self._direnv_ok
        self._direnv_ok = envrc_files.allowed(envrc)
        if key != self._direnv_key or self._direnv_ok and self._direnv_ok != before:  # a new yes can be for a changed script
            self._direnv_key, self._direnv, self._secrets = key, None, None
            try:
                out = subprocess.run([exe, "exec", str(self.root), "env", "-0"], capture_output=True,
                                     timeout=20, cwd=self.root)
                if out.returncode == 0:
                    pairs = [x.split("=", 1) for x in out.stdout.decode(errors="replace").split("\0") if "=" in x]
                    self._direnv = {k: v for k, v in pairs}
            except (OSError, subprocess.TimeoutExpired):
                self._direnv = None
        return self._direnv

    def own_vars(self) -> frozenset[str]:
        """The variables that the project's own .envrc sets. One in a folder above can hold the person's keys for everything."""
        env = self.direnv_env()
        at = Path(self._direnv_key[0]).parent if env else self.root
        if not env or at != self.root and not (at / ".git").exists():
            return frozenset()
        return frozenset(k for k, v in env.items() if os.environ.get(k) != v)

    # ---------- masking ----------

    def secret_values(self) -> list[str]:
        if self._secrets is not None:
            return self._secrets
        from . import sietch
        vals: set[str] = set()
        deeper = [f for p in self.folders for f in sietch.secrets_in(p) or ()]
        for f in dict.fromkeys([*sorted(self.root.glob(".[eE][nN][vV]*")), *deeper, *sorted(self.env_seen)]):
            if not f.is_file() or not is_env_file(f):
                continue
            try:
                for line in f.read_text(errors="replace").splitlines():
                    m = _ENV_LINE.match(line)
                    if m:
                        v = m.group(2).strip().strip("'\"")
                        if len(v) >= 4 and not v.startswith("$"):
                            vals.add(v)
            except OSError:
                continue
        env = self.direnv_env()
        if env:
            for k, v in env.items():
                if os.environ.get(k) != v and len(v) >= 4 and k not in ("PWD", "OLDPWD", "SHLVL", "_") \
                        and not k.startswith("DIRENV_"):
                    vals.add(v)
        self._secrets = sorted(vals, key=len, reverse=True)
        return self._secrets

    def mask(self, text: str, path: Path | None = None) -> str:
        """Hide .env/direnv values from what the model sees, unless the project is trusted."""
        if not text or self.env_trusted():
            return text
        if path is not None and is_env_file(path):
            text = "\n".join(_mask_env_line(ln) for ln in text.split("\n"))
        for v in self.secret_values():
            if v in text:
                text = text.replace(v, MASK)
        return text


def _mask_env_line(line: str) -> str:
    # read_file adds "    12 " line numbers, search "12:" or "file:12:"; keep them
    m = re.match(r"^((?:[^\s=]*:)?\s*\d+[\s:])?(\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*\s*=\s*)(.+)$", line)
    if not m or not m.group(3).strip():
        return line
    return (m.group(1) or "") + m.group(2) + MASK


# ---------- auto-run safety ----------

# Short options with a path attached (-C../x, -xf/tmp/a): the option letters before a possible path.
_ATTACHED_PATH = re.compile(r"^-[^/=\s]+?(?=/|\.{1,2}(?:/|$))")
# $HOME, ${HOME} or $(...)/x inside code (awk's $NF and $NR are fields)
_ENV_PATH = re.compile(r"\$(?:(?!N[FR]\b)[A-Z]|\{[A-Z]|\((?!N[FR]\b)[^)]*\)/)")


def _real_root_path(p: str) -> bool:
    """An absolute path whose top folder exists here, or can't be told (a wildcard or a variable)."""
    top = p.lstrip("/").split("/")[0]
    try:
        return any(c in top for c in "*?$\\") or Path("/", top).exists()
    except (OSError, ValueError):
        return True

def shell_match(name: str, pattern: str) -> bool:
    """Whether a shell can take the wildcard for this name. Shells differ on [^x], and Python doesn't know [[:alpha:]]."""
    if re.search(r"\[[:.=]", pattern):
        pattern = re.sub(r"\[.*\]", "*", pattern)
    return fnmatch.fnmatchcase(name, pattern) or "[^" in pattern and fnmatch.fnmatchcase(name, pattern.replace("[^", "[!"))


def leaves_by_wildcard(command: str) -> bool:
    """A wildcard outside quotes that the shell can turn into `..`, such as .*/x."""
    for raw in _RAW_WORD.findall(command) if "." in command else ():
        word = _ANY_QUOTED.sub(lambda m: re.sub(r"[*?\[]", "_", m[0][1:] if m[0][0] == "\\" else m[0][1:-1]), raw)
        if not re.match(r"--(?:ex|in)clude", word) and any(x[:1] == "." and x != ".." and shell_match("..", x) for x in re.split(r"[/=]", word)):
            return True
    return False


_FIND_DANGER = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
_GIT_BRANCH_DANGER = {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-f", "--force",
                      "-u", "--set-upstream-to", "--unset-upstream", "--edit-description", "-t", "--track",
                      "--no-track", "--create-reflog"}
_GIT_TAG_DANGER = {"-d", "--delete", "-f", "--force", "-a", "--annotate", "-s", "--sign", "-u", "--local-user",
                   "-m", "--message", "-F", "--file", "-e", "--edit", "--create-reflog"}
_GIT_LISTING = {"-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}


def _git_listing_only(rest: list[str], danger: set[str]) -> bool:
    flags = [x.split("=")[0] for x in rest if x.startswith("-")]
    if any(f in danger or (f.startswith("-") and not f.startswith("--") and len(f) > 2 and
                           any(("-" + ch) in danger for ch in f[1:])) for f in flags):
        return False  # also catches combined short flags like -fd
    positional = [x for x in rest if not x.startswith("-")]
    return not positional or any(f in _GIT_LISTING for f in flags)


# A host or user for ssh, which can paste it into a line for the shell here: no space, no variable, and [...] only as an IPv6 address.
_SSH_JUMP = r"(?:\w|\[[0-9A-Fa-f:.]+\])(?:[\w.@:,/-]|\[[0-9A-Fa-f:.]+\])*"
_SSH_HOST = re.compile(r"(?!-)(?:[\w.@:,/-]|\[[0-9A-Fa-f:.]+\]|\$\w|\$\{\w+\})+")
# Its options that only say how to connect. ProxyCommand, LocalCommand, Include, a library or a config file can start programs here.
_SSH_PLAIN = re.compile(r"(?i)\s*(?:(?:BatchMode|Compression|Connect(?:ionAttempts|Timeout)|ExitOnForwardFailure|ForwardAgent|IdentitiesOnly|LogLevel|PasswordAuthentication"
                        r"|Port|PreferredAuthentications|ProxyJump|RequestTTY|ServerAlive(?:CountMax|Interval)|StrictHostKeyChecking|TCPKeepAlive|User)(?:\s+|\s*=\s*)"
                        + _SSH_JUMP + r"|UserKnownHostsFile(?:\s+|\s*=\s*)/dev/null)\s*")
_STARTS_HERE = {
    "docker": ("--config",), "kubectl": ("--kubeconfig", "--kuberc", "--enable-exec", "--enable-alpha-plugins", "--enable-helm", "--helm-command"),
    "podman": ("--cdi-spec-dir", "--config", "--conmon", "--connection", "--hooks-dir", "--init-path", "--module", "--network-cmd-path", "--runtime", "--storage-opt", "--url")}
_RAW_WORD = re.compile(r"(?:\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"|[^\s'\"\\])+", re.S)
_ANY_QUOTED = re.compile(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)

def _may_be_option(raw: str) -> bool:
    """A word, as written, that the shell can turn into an option: by a file's name (*), {a,b}, $IFS or $'...'."""
    if re.search(r"\$(?:\{?IFS|['\"])", _ANY_QUOTED.sub(lambda m: "" if m[0][0] == "'" else m[0], raw)) or re.search(r"\$['\"]", raw):
        return True
    bare = _ANY_QUOTED.sub(lambda m: "\0" * len(m[0]), raw)
    at = re.search(r"[*?\[{]" if re.search(r",|\.\.", bare) else r"[*?\[]", bare)
    before = re.sub(r"['\"\\]|\$\w+|\$\{[^{}]*\}|\$[@*#?!-]", "", raw[:at.start()]) if at else ""  # a variable can be empty
    return bool(at) and (not before or before.startswith("-"))

def starts_here(command: str) -> bool:
    """An ssh, docker, podman or kubectl command whose options can start a program on this computer, outside the sandbox."""
    try:
        raw = _RAW_WORD.findall(command)
        w = [" ".join(shlex.split(x)) for x in raw]
    except ValueError:
        return True
    prog = w[0] if w else ""
    if prog in _STARTS_HERE:
        end = w.index("--") if prog == "kubectl" and "--" in w else len(w)
        if prog == "docker":  # its own options stand before the subcommand. What comes later can belong to a program in there
            end = next((i for i in range(1, len(w)) if not w[i].startswith("-") and not w[i - 1].startswith("-")), end)
        return (any(map(_may_be_option, raw[1:])) or any(x.split("=")[0] in _STARTS_HERE[prog] for x in w[1:end])
                or prog == "kubectl" and any(x.startswith(("--exec-", "--auth-provider")) or x.startswith("set") and "config" in w[1:i] for i, x in enumerate(w)))
    if prog != "ssh":
        return False
    i, host = 1, False
    while i < len(w):
        if host and not w[i].startswith("-"):
            return _may_be_option(raw[i])  # what follows runs on the other computer
        if _may_be_option(raw[i]):
            return True
        if w[i] == "--" or not w[i].startswith("-"):
            i += w[i] == "--"
            if host or i >= len(w) or not _SSH_HOST.fullmatch(w[i]) or re.sub(r"\$\w+|\$\{\w+\}", "", w[i]).startswith("-") or _may_be_option(raw[i]):
                return not host and i < len(w)
            host, i = True, i + 1
            continue
        at = next((k for k, c in enumerate(w[i]) if k and c in "BbcDEeFIiJLlmOoPpQRSWw"), 0)
        own = bool(at) and at == len(w[i]) - 1
        value = w[i][at + 1:] or " ".join(w[i + 1:i + 2])
        if "$" in w[i] or "`" in w[i] or own and any(map(_may_be_option, raw[i + 1:i + 2])):
            return True
        if at and (w[i][at] in "EFIS" or w[i][at] == "o" and not _SSH_PLAIN.fullmatch(value) or w[i][at] in "Jl" and not re.fullmatch(_SSH_JUMP, value)):
            return True
        i += 2 if own else 1
    return False

def option_by_wildcard(command: str, words: list[str]) -> bool:
    """`tar -cf a.tar *` takes a file named --checkpoint-action=exec=x as an option."""
    return started(words)[:1] != [] and started(words)[0].rpartition("/")[2] in ("tar", "rsync", "zip", "sort") and any(_may_be_option(x) for x in _RAW_WORD.findall(command)[1:] if not re.match(r"--(?:ex|in)clude=[\w*.'\"/-]*$", x))

def auto_run_ok(command: str) -> bool:
    """Extra argument checks for allowlisted prefixes that can still change things."""
    try:
        w = shlex.split(command)
    except ValueError:
        return False
    if not w or starts_here(command) or starts_program(w) or option_by_wildcard(command, w):
        return False
    if w[0] == "cd" and all(x.startswith("-") for x in w[1:]):
        return False  # home, or the folder before: the next command would run there
    if w[0] == "find" and any(x in _FIND_DANGER for x in w):
        return False
    if w[0] == "rg" and any(x.split("=")[0] in ("--pre", "--hostname-bin") for x in w):
        return False  # runs a program on every file
    if w[:2] == ["git", "branch"]:
        return _git_listing_only(w[2:], _GIT_BRANCH_DANGER)
    if w[:2] == ["git", "tag"]:
        return _git_listing_only(w[2:], _GIT_TAG_DANGER)
    if w[:2] == ["git", "remote"] and w[2:3] and w[2].startswith("-"):
        return next((x for x in w[2:] if not x.startswith("-")), "show") in ("show", "get-url")
    return True
