"""Files and changes in mentat's page, what the person types into a file there, and the way into their own editor.

What may be read is what mentat may read without asking (access.py): the project, the chat's own copy of it and the folders
the person allowed, after following links. Files with keys aren't shown, and a .env without its values. git runs here on
projects that somebody else may have written, so it starts no program that a project's own settings name. An editor is
one from the list below, started without a shell.
"""

from __future__ import annotations

import base64
import contextlib
import os
import re
import shutil
import signal
import stat
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from . import access, filesave, lineends, links, sietch
from .system import detect_os

if TYPE_CHECKING:
    from .webhost import Host

CHARTED = {".csv", ".tsv", ".parquet", ".jmp"}  # files that the Chart Builder opens
TEXT, PICTURE = 1024 * 1024, 10 * 1024 * 1024  # bytes shown of a file
MOST_FILES, MOST_CHANGES, MOST_FOLDERS = 5000, 2000, 5000
COUNTED = 20 * 1024 * 1024  # bytes of new files whose lines are counted
PATIENCE = 20  # seconds for one git command
STARTS = 2  # seconds in which an editor that can't start says so
PICTURES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))
SKIP = {"node_modules", "__pycache__", "venv", "dist", "build"}
NAMED = {"rules_file", "presets_file", "open_path"}  # with these mentat itself names a file to show
TREES = "/.mentat/worktrees/"


class Nope(Exception):
    """Why there is no answer, one sentence for the person."""


def _outside(p: Path, avoid: list[Path]) -> bool:
    return p.is_absolute() and not any(q.is_relative_to(f) for q in (p, p.resolve()) for f in avoid)


def _which(program: str, avoid: list[Path], more: Sequence = ()) -> str:
    """A program on this computer, never one from the folders in `avoid`: a project must not stand in for git or an editor."""
    path = [str(p) for p in (*os.environ.get("PATH", "").split(os.pathsep), *more) if str(p) and _outside(Path(p), avoid)]
    exe = shutil.which(program, path=os.pathsep.join(path))
    return exe if exe and _outside(Path(exe), avoid) else ""


# ---------- git ----------

class Repo:
    """git in one folder, to read. No hooks, no fsmonitor, no diff programs, no filters of the project, nothing fetched, no locks."""

    ENV = {"GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none", "GIT_TERMINAL_PROMPT": "0",
           "GIT_LITERAL_PATHSPECS": "1", "LC_ALL": "C.UTF-8"}
    DIFF = ("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--submodule=short", "--ignore-submodules=dirty", "--relative", "-M",
            "--src-prefix=a/", "--dst-prefix=b/")

    def __init__(self, folder: Path, began: str = ""):
        self.folder, self.quiet, self.git = folder, [*sietch._QUIET], _which("git", [folder])
        top = Path(os.fsdecode(self.run("rev-parse", "--show-toplevel").removesuffix(b"\n")) or "/nope")
        # its settings can say that it is about another folder
        self.there = os.path.lexists(top / ".git") and folder.is_relative_to(top.resolve()) and self._own(top.resolve())
        if not self.there:
            return
        said = self.run("config", "--show-scope", "--name-only", "-z", "--list").decode(errors="surrogateescape").split("\0")
        for scope, key in zip(said[::2], said[1::2]):
            if scope in ("local", "worktree") and key.startswith("filter.") and (name := key[7:].rpartition(".")[0]):
                if "=" in name:  # can't be turned off with -c
                    self.there = False
                self.quiet += ["-c", f"filter.{name}.clean=", "-c", f"filter.{name}.process=", "-c", f"filter.{name}.required=false"]
        self.base = (self.run("rev-parse", "--verify", "-q", "HEAD") or self.run("hash-object", "-t", "tree", "--stdin")).decode().strip()
        if re.fullmatch(r"[0-9a-f]{40,64}", began):  # mentat commits its steps in its own copy: what it changed is all since then
            self.base = self.run("merge-base", began, "HEAD").decode().strip() or self.base

    def _own(self, top: Path) -> bool:
        """Whether what git reads is this project's. A .git can name any other repository, and its files would show here.
        A copy (git worktree) and a submodule are known there by their folder, which a project can't write."""
        at, common = (Path(os.fsdecode(self.run("rev-parse", "--path-format=absolute", what).removesuffix(b"\n")) or "/nope").resolve()
                      for what in ("--git-dir", "--git-common-dir"))
        if any(not (common / part).resolve().is_relative_to(common) for part in ("objects", "refs", "HEAD", "packed-refs")):
            return False
        lent = common / "objects/info/alternates"  # another repository's files, and a name of ours that points into it
        if lent.exists() and any(not (common / "objects" / p).resolve().is_relative_to(common) for p in lent.read_text(errors="replace").splitlines() if p):
            return False
        if any(p.is_symlink() for p in (common / "refs").rglob("*")):
            return False
        if at == common:
            back = os.fsdecode(self.run("config", "--file", str(at / "config"), "core.worktree").removesuffix(b"\n"))
            return at == top / ".git" or bool(back) and (at / back).resolve() == top
        try:
            return at.parent == common / "worktrees" and Path((at / "gitdir").read_text().strip()).parent.resolve() == top
        except (OSError, ValueError):
            return False

    def run(self, *args: str, most: int = 8 * TEXT) -> bytes:
        """What it prints, `most` bytes and one. b"" when it fails."""
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **self.ENV}
        try:
            proc = subprocess.Popen([self.git or "/nope", "--no-pager", *self.quiet, *args], cwd=self.folder, env=env, start_new_session=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return b""
        late, out = threading.Event(), b""

        def end() -> None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        timer = threading.Timer(PATIENCE, lambda: (late.set(), end()))
        timer.start()
        try:
            with proc.stdout:
                out = proc.stdout.read(most + 1)
        finally:
            timer.cancel()
            if len(out) > most:
                end()
            proc.wait()
        if late.is_set():
            raise Nope(f"git took longer than {PATIENCE} seconds in this project, so mentat stopped it. Try again in a moment.")
        return out if proc.returncode == 0 or len(out) > most else b""

    def new(self) -> list[str]:
        return [p for p in _names(self.run("ls-files", "-o", "--exclude-standard", "-z")) if not p.endswith("/")]

    def files(self) -> list[str]:
        return [p for p in dict.fromkeys(_names(self.run("ls-files", "-co", "--exclude-standard", "-z")))
                if not p.endswith("/") and os.path.lexists(self.folder / p)]

    def changed(self) -> list[dict]:
        """{path, old, state, added, removed} of each file that differs from the last commit, in mentat's own copy from the one it began at.
        A new one's lines aren't counted."""
        words, rows = iter(_names(self.run(*self.DIFF, "--raw", "--numstat", "-z", self.base, "--"))), {}
        for word in words:
            if word.startswith(":"):
                how = word[word.rindex(" ") + 1]
                old = next(words, "")
                path = next(words, "") if how in "RC" else old
                rows[path] = {"path": path, "old": old, "state": {"A": "new", "C": "new", "D": "deleted", "R": "renamed"}.get(how, "edited"), "added": 0, "removed": 0}
            elif len(got := word.split("\t", 2)) == 3:
                path = got[2] or (next(words, ""), next(words, ""))[1]
                if path in rows:
                    rows[path].update({k: int(n) if n.isdigit() else 0 for k, n in zip(("added", "removed"), got)})
        for path in self.new():
            rows.setdefault(path, {"path": path, "old": "", "state": "new", "added": 0, "removed": 0})
        return sorted(rows.values(), key=lambda r: r["path"])

    def diff(self, paths: list[str]) -> str:
        return self.run(*self.DIFF, self.base, "--", *paths, most=TEXT)[:TEXT].decode(errors="replace")


def _names(out: bytes) -> list[str]:
    """Without the last one when the output was cut."""
    return [os.fsdecode(n) for n in out.split(b"\0")[:-1]]


# ---------- reading ----------

def _read(file: Path, most: int, picture: int = 0) -> bytes:
    """The start of a real file, `most` bytes and one; of a picture `picture`. `file` has no links in it, and gets none meanwhile."""
    try:
        if not stat.S_ISREG(file.lstat().st_mode):
            raise Nope("That isn't a file that can be shown.")
        with open(os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or os.readlink(f"/proc/self/fd/{f.fileno()}") != str(file):
                raise Nope("That file just changed. Try again.")
            head = f.read(16)
            return head + f.read((picture if picture and _picture(head) else most) + 1 - len(head))
    except OSError as e:
        raise Nope(f"That file can't be read ({e.strerror}). Check that it is still there and that you may open it.") from None


def _picture(data: bytes) -> str:
    return "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else next((kind for start, kind in PICTURES if data.startswith(start)), "")


def _text(data: bytes) -> str:
    if len(data) > TEXT:  # whole lines, so that no character is cut
        data = data[:data.rfind(b"\n", 0, TEXT) + 1] or data[:TEXT]
    try:
        text = lineends.decode(data)[0]
    except ValueError:
        text = data.decode(errors="replace")
    if "\0" in text:
        raise Nope("That file isn't text.")
    return lineends.plain(text)


def _hide(line: str) -> str:
    """A line of a .env without its value. It can be the middle of a value that goes over several lines, such as a key:
    what isn't plainly a name goes too, and = at the end of a key's last line isn't one."""
    name, is_one, value = line.partition("=")
    if is_one and re.fullmatch(r"\s*(export\s+)?[A-Za-z_][\w.]{0,99}\s*", name) and value.strip() != "=" and (value.strip() or "_" in name or name == name.upper()):
        return name + "=" + (access.MASK if value.strip() else value)
    return line if not line.strip() else access.MASK


def _hide_text(text: str) -> str:
    out, end = [], ""  # end: the quote that a value over several lines still waits for
    for line in text.split("\n"):
        if end:
            out.append(access.MASK)
        else:
            out.append(line if line.lstrip().startswith("#") else _hide(line))
            value = line.partition("=")[2].lstrip()
            if line.lstrip().startswith("#") or value[:1] not in ("'", '"', "`") or not value:
                continue
            end, line = value[0], value[1:]
        if end in line.replace("\\" + end, ""):
            end = ""
    return "\n".join(out)


def _hide_diff(diff: str) -> str:
    out, body = [], False
    for line in diff.split("\n"):
        if line.startswith("@@"):  # git puts a line of the file behind it
            line, body = re.sub(r"^(@@ [^@]*@@).*", r"\1", line), True
        elif body and line[:1] in ("+", "-", " "):
            line = line[0] + (_hide(line[1:]) if line.rstrip()[-1:] != "=" else access.MASK)  # a key's last line can look like a name
        out.append(line)
    return "\n".join(out)


# ---------- editors ----------

def _goto(exe: str, file: str, line: int) -> list[str]:
    return [exe, "--goto", f"{file}:{line}"] if line else [exe, file]


def _colon(exe: str, file: str, line: int) -> list[str]:
    return [exe, f"{file}:{line}" if line else file]


def _flag(exe: str, file: str, line: int) -> list[str]:
    return [exe, *(["--line", str(line)] if line else []), file]


def _windows(file: str) -> str:
    done = subprocess.run([_which("wslpath", [Path(file).parent]) or "/bin/wslpath", "-w", file], cwd="/", capture_output=True, text=True, timeout=10, check=False)
    if done.returncode or not done.stdout.strip():
        raise Nope("Windows can't reach that file.")
    return done.stdout.rstrip("\n")


# (id, name, its programs, the command). All of them only edit: none runs a script or an app that it is given.
EDITORS = (
    ("code", "VS Code", ("code",), _goto), ("codium", "VSCodium", ("codium", "vscodium"), _goto), ("cursor", "Cursor", ("cursor",), _goto),
    ("zed", "Zed", ("zed", "zeditor"), _colon), ("sublime", "Sublime Text", ("subl",), _colon),
    *((name.lower().split()[0], name, tuple(p + end for p in programs for end in ("", "-professional", "-ultimate", "-community")), _flag) for name, *programs in (
        ("IntelliJ IDEA", "idea", "intellij-idea"), ("PyCharm", "pycharm"), ("WebStorm", "webstorm"), ("PhpStorm", "phpstorm"), ("GoLand", "goland"),
        ("CLion", "clion"), ("RubyMine", "rubymine"), ("Rider", "rider"), ("RustRover", "rustrover"), ("DataGrip", "datagrip"))),
    ("gnome", "GNOME Text Editor", ("gnome-text-editor",), lambda exe, file, line: [exe, "--", file]),
    ("kate", "Kate", ("kate",), _flag),
    # Not xdg-open on the file: it runs an app entry, and shows a page in the browser. This starts the program for plain text.
    ("system", "Your system's text editor", ("gtk-launch",), lambda exe, file, line: [exe, _for_text(exe), file]),
)
WINDOWS = (  # from inside WSL
    ("sublime-windows", "Sublime Text (Windows)", ("subl.exe",), lambda exe, file, line: _colon(exe, _windows(file), line)),
    ("notepad", "Notepad", ("notepad.exe",), lambda exe, file, line: [exe, _windows(file)]),
)


def _for_text(launcher: str) -> str:
    done = subprocess.run([str(Path(launcher).with_name("xdg-mime")), "query", "default", "text/plain"], cwd="/", capture_output=True, text=True, timeout=10, check=False)
    if not re.fullmatch(r"\w[\w.-]*\.desktop", name := done.stdout.strip()):
        raise Nope("Your system names no program for text files. Pick an editor in Settings.")
    return name


def wsl_code_candidates(localappdata: Path | None, mnt: Path = Path("/mnt/c")) -> list[Path]:
    """Where Windows VS Code's WSL launcher (bin/code, a shell script) can live, best guess first.
    Used when Windows paths aren't on the WSL PATH (appendWindowsPath=false)."""
    rel = Path("Programs/Microsoft VS Code/bin/code")
    cands = [localappdata / rel] if localappdata else []
    cands += sorted(mnt.glob("Users/*/AppData/Local/Programs/Microsoft VS Code/bin/code"))
    cands.append(mnt / "Program Files/Microsoft VS Code/bin/code")
    seen, out = set(), []
    for c in cands:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _found(avoid: list[Path]) -> list[tuple]:
    """(id, name, program, the command) of the editors here."""
    home, wsl, out = Path.home(), detect_os() == "wsl", []
    more = [home / ".local/bin", home / ".local/share/JetBrains/Toolbox/scripts", "/usr/local/bin", "/usr/bin", "/snap/bin"]
    if wsl:
        more += [*(c.parent for c in wsl_code_candidates(None)), "/mnt/c/Program Files/Sublime Text", "/mnt/c/Windows/System32"]
    for key, label, programs, command in (*EDITORS, *(WINDOWS if wsl else ())):
        exe = next((e for p in programs if (e := _which(p, avoid, more))), "")
        if exe and (key != "system" or Path(exe).with_name("xdg-mime").is_file()):
            out.append((key, label, exe, command))
    return out


def editors() -> list[tuple[str, str]]:
    """(id, name) of the editors on this computer, for Settings. The first one is taken when none is set."""
    return [(key, label) for key, label, *_ in _found([])]


# ---------- the part ----------

class Files:
    KINDS = frozenset({"folders", "files", "file", "file_save", "changes", "change", "editor_open", "repo_hints", "attach_diff", "context_open"})

    def __init__(self, host: Host):
        self.host = host
        self._named: tuple[list[Path], set[str]] = ([], set())
        self.context: dict = {}  # what the agent last said about the Context page

    @property
    def named(self) -> set[str]:
        """Files that mentat itself named, also outside the project: for as long as this project is open."""
        if self._named[0] is not self.host.folders:
            self._named = (self.host.folders, set())
        return self._named[1]

    def hear(self, event: dict) -> bool:
        kind = event.get("type")
        if kind in NAMED and event.get("path"):
            self.named.add(str(event["path"]))
        elif kind == "context" and isinstance(event.get("context"), dict):
            self.context = event["context"]
        elif kind == "ready":
            self.context = {}
        return False

    @staticmethod
    def saves(m: dict) -> bool:
        """One after the other: each starts from what the one before it wrote."""
        return m["type"] == "file_save"

    def handle(self, m: dict) -> None:
        kind = m["type"]
        path = m["path"] if isinstance(m.get("path"), str) else ""
        same = {"id": m.get("id"), **({"path": path} if kind in ("folders", "file", "file_save", "change") else {})}
        try:
            if kind == "context":
                self._context(m)
            elif kind == "editor_open":
                self.open(self._find(path), m["line"] if type(m.get("line")) is int and 0 < m["line"] < 10 ** 9 else 0)
            elif kind == "file_save":
                self.host.publish({"type": kind, **same, "rev": self._save(path, m.get("text"), m.get("rev"))})
            elif kind == "attach_diff":
                self._attach()
            elif kind == "repo_hints":
                self.host.publish({"type": "repo_hints", "id": m.get("id"), "dirtyCount": sum(len(r.changed()) for _, r in self._repos(self._projects()))})
            elif kind in ("folders", "files", "file", "changes", "change"):
                if kind == "file" and Path(path).suffix.lower() in CHARTED:
                    same["chart"] = True  # also of one that holds no text, such as Parquet
                if kind == "file" and Path(path).suffix.lower() == ".mentat":
                    same["analysis"] = True
                got = {"folders": self._folders, "file": self._file, "change": self._change}[kind](path) if "path" in same else getattr(self, f"_{kind}")()
                self.host.publish({"type": kind, **same, **got})
        except filesave.Refused as e:
            self.host.publish({"type": kind, **same, "why": str(e), "changed": e.changed})
        except Nope as e:
            if kind in ("editor_open", "context", "attach_diff"):
                self.host.notice("attach_diff" if kind == "attach_diff" else "editor", "error", str(e))
            elif kind != "repo_hints":
                self.host.publish({"type": kind, **same, "why": str(e)})

    # ---------- where files are ----------

    def _projects(self) -> dict[str, Path]:
        """{name: folder} as mentat names them: "" for the only one."""
        real, root = [f.resolve() for f in self.host.folders], self.host.root().resolve()
        return {"": root} if root in real else {n: p for n, p in links.of(root).items() if p in real}

    def _now(self) -> dict[str, Path]:
        """The same, with the chat's own copy of a project in its place."""
        out = {}
        for name, folder in self._projects().items():
            own = (self.host.work / name).resolve() if self.host.work else folder
            top, is_copy, _ = own.as_posix().partition(TREES)
            out[name] = own if is_copy and folder.is_relative_to(top) and own.is_dir() else folder
        return out

    def _find(self, path: str) -> Path:
        """The real file behind a path of the page. Nope when it isn't there or mentat may not read it."""
        now, projects = self._now(), self._projects()
        places = None if self._mentats(path) else [*now.values(), *projects.values(), *access.Access(self.host.root()).read_folders()]
        tries = [Path(path)] if os.path.isabs(path) else [
            f / path[len(n) + 1 if n else 0:] for at in (now, projects) for n, f in at.items() if path and (not n or path.startswith(n + "/"))]
        for p in tries:
            try:
                real = p.resolve(strict=True)
            except (OSError, ValueError, RuntimeError):
                continue
            if places is not None and not any(real.is_relative_to(f) for f in places):
                raise Nope("That file is outside the project and the folders mentat may read.")
            return real
        raise Nope("That file isn't there.")

    def _mentats(self, path: str) -> bool:
        """A file that mentat itself named, such as your presets. In the project it is one like the others: it can be a link."""
        own = [self.host.root(), *self.host.folders, *self._now().values()]
        return path in self.named and not any(Path(os.path.normpath(path)).is_relative_to(f) for f in own)

    def _folders(self, path: str) -> dict:
        """Of any folder, for picking a project. Names only."""
        at = Path(path) if path else Path.home()
        try:
            at = at.resolve(strict=True) if at.is_absolute() else Path("/nope")
            with os.scandir(at) as rows:
                names = [r.name for r in rows if _is_folder(r)]
        except (OSError, ValueError, RuntimeError) as e:
            raise Nope(f"That folder can't be opened ({getattr(e, 'strerror', None) or e}). Pick another one.") from None
        return {"path": str(at), "up": None if at == at.parent else str(at.parent),
                "names": sorted(names, key=lambda n: (n.startswith("."), n.casefold()))[:MOST_FOLDERS]}

    def _files(self) -> dict:
        out: list[str] = []
        for name, folder in self._now().items():
            repo = Repo(folder)
            out += [f"{name}/{p}" if name else p for p in (repo.files() if repo.there else _walk(folder))]
        return {"paths": out[:MOST_FILES], "more": len(out) > MOST_FILES}

    def _look(self, path: str) -> tuple[Path, bytes, str]:
        """(the real file, its bytes, why it can't be changed or ""): every check on a path of the page is in here."""
        real, acc = self._find(path), access.Access(self.host.root())
        if acc.is_secret(real) and not self._mentats(path):
            raise Nope("That file holds keys or passwords, so it isn't shown here. Your editor can open it.")
        return real, _read(real, TEXT, PICTURE), filesave.why_not(real, self._ours())

    def _ours(self) -> list[Path]:
        """Where the person may save: the project and the chat's own copy of it."""
        return [*self._now().values(), *self._projects().values()]

    def _save(self, path: str, text, rev) -> str:
        real = self._find(path)
        place, _, was = rev.partition("-") if isinstance(rev, str) else ("", "", "")
        # The same path can mean another file by now: mentat's own copy of it, or another project with the same bytes.
        new = filesave.save(str(real), text, was if place == self._place(real) else "", self._ours())
        self.host.tell({"type": "person_saved", "path": str(real)})
        return self._rev(real, new)

    @staticmethod
    def _place(real: Path) -> str:
        return filesave.rev(os.fsencode(real))[:16]

    def _rev(self, real: Path, version: str) -> str:
        """What a change of a file starts from: which file, and which version of it."""
        return f"{self._place(real)}-{version}"

    def _file(self, path: str) -> dict:
        real, data, why = self._look(path)
        if kind := _picture(data):
            if len(data) > PICTURE:
                raise Nope("That picture is too big to show here.")
            return {"picture": f"data:image/{kind};base64,{base64.b64encode(data).decode()}"}
        text, whole, exact = _text(data), len(data) <= TEXT, lineends.exact(data)
        if access.is_env_file(real) and not access.Access(self.host.root()).env_trusted():
            text, why = _hide_text(text), "Its values are hidden, so it can't be changed here."
        elif not whole:
            why = why or "It is too long to change here."
        elif not exact:
            why = why or "Its bytes aren't clean text, so a change would damage it."
        enc = lineends.decode(data)[1][1] if whole and exact else ""
        return {"text": text, "more": not whole, "eol": lineends.kind(data), "enc": enc, "where": self._where(real), "write": not why,
                **({"locked": why} if why else {"rev": self._rev(real, filesave.rev(data))})}

    @staticmethod
    def _where(p: Path) -> str:
        """The short name of the chat's own copy that it is in, "" in the project itself."""
        return p.as_posix().partition(TREES)[2].partition("/")[0]

    # ---------- changes ----------

    def _repos(self, folders: dict[str, Path]) -> list[tuple[str, Repo]]:
        began = self.host.began_at
        got = [(name, repo) for name, folder in folders.items() if (repo := Repo(folder, began.get(name, "") if self._where(folder) else "")).there]
        if not got:
            raise Nope("This project has no git, so mentat can't tell what changed.")
        return got

    def _changes(self) -> dict:
        now, files, left = self._now(), [], COUNTED
        for name, repo in self._repos(now):
            for row in repo.changed()[:MOST_CHANGES - len(files)]:
                file = repo.folder / row["path"]
                if row["state"] == "new" and not row["old"] and left > 0:
                    try:
                        data = _read(file, TEXT)
                        left -= len(data)
                        row["added"] = 0 if len(data) > TEXT else len(lineends.split(_text(data)))
                    except Nope:
                        pass  # a link, or no text
                files.append({"path": f"{name}/{row['path']}" if name else row["path"], **{k: row[k] for k in ("state", "added", "removed")}})
        return {"files": files, "more": len(files) >= MOST_CHANGES, "where": next((w for p in now.values() if (w := self._where(p))), "")}

    def _change(self, path: str) -> dict:
        """Only of a file that is in the list of changes. A full path is taken too."""
        if os.path.isabs(path):
            path = next(((Path(name) / Path(path).relative_to(folder)).as_posix() for name, folder in self._now().items() if Path(path).is_relative_to(folder)), path)
        for name, repo in self._repos(self._now()):
            row = next((r for r in repo.changed() if path == (f"{name}/{r['path']}" if name else r["path"])), None)
            if not row:
                continue
            acc, both = access.Access(self.host.root()), [repo.folder / p for p in dict.fromkeys((row["path"], row["old"])) if p]
            if any(map(acc.is_secret, both)):
                raise Nope("That file holds keys or passwords, so it isn't shown here. Your editor can open it.")
            if row["old"]:
                diff = repo.diff([row["path"], row["old"]])
            else:
                lines = lineends.split(_text(_read(both[0], TEXT)))
                diff = "\n".join([f"--- /dev/null\n+++ b/{row['path']}\n@@ -0,0 +1,{len(lines)} @@", *("+" + ln for ln in lines), ""])
            return {"diff": _hide_diff(diff) if any(map(access.is_env_file, both)) and not acc.env_trusted() else diff}
        raise Nope("That file has no changes now.")

    def _attach(self) -> None:
        """The project's diff into the box, for the model: without files that hold keys, and without the values of its .env."""
        out, projects = [], self._projects()
        for name, repo in self._repos(projects):
            acc = access.Access(repo.folder)
            rows = [r for r in repo.changed() if r["old"] and not any(acc.is_secret(p) or access.is_env_file(p) for p in (repo.folder / r["path"], repo.folder / r["old"]))]
            if rows and (diff := repo.diff(list(dict.fromkeys(p for r in rows[:200] for p in (r["path"], r["old"])))).strip()):
                out.append((f"# {name}\n" if len(projects) > 1 else "") + acc.mask(diff))
        if out:
            self.host.publish({"type": "insert_input", "text": "Review my current git diff:\n```diff\n" + "\n\n".join(out)[:6000] + "\n```\n"})
        else:
            self.host.publish({"type": "info", "text": "No uncommitted git diff found."})

    # ---------- opening ----------

    def _context(self, m: dict) -> None:
        """A row of the Context page. The path is the agent's own; the page only says which row."""
        if not self.context:  # the agent has just started again
            self.host.send({"type": "context", "op": "get"})
            raise Nope("Open it again in a moment.")
        had, what, index, line = self.context, m.get("what"), m.get("index"), 0
        rows = {"rules": had.get("rules"), "pin": had.get("pins"), "saved": [s for s in had.get("saved") or [] if s.get("name") == m.get("name")]}.get(what) or []
        index = 0 if what == "saved" else index
        if type(index) is not int or not 0 <= index < len(rows):
            return
        row = rows[index]
        if what == "rules" and not row.get("path"):
            self.host.send({"type": "open_rules"})
            return
        if what == "pin":
            file, line = row["path"], row.get("start") or 0  # as the project names it: in the chat's own copy, if there is one
        else:
            file = Path(row["path"]) if what == "rules" else Path(had["dir"], "saved", Path(row["name"]).name)
            self.named.add(str(file))
        if self._find(str(file)).is_dir():
            raise Nope(f"That is a folder: {file}")
        self.host.publish({"type": "open_path", "path": str(file), "line": line})

    def open(self, file: Path, line: int = 0) -> None:
        """In the person's editor. `file` is one they may see: the caller has checked. Nope when that didn't work."""
        if not file.is_file():
            raise Nope("Only a file can be opened in your editor.")
        from . import settings, starter  # late: only this needs it
        found = _found([*(f.resolve() for f in self.host.folders), *self._now().values()])
        wanted = settings.load()["editor"]
        pick = next((e for e in found if e[0] == wanted), found[0] if found else None)
        if not pick:
            raise Nope("mentat found no editor on this computer. Install one, then pick it in Settings: My editor.")
        _, label, exe, command = pick
        if file.suffix == ".code-workspace" and command is _goto:
            raise Nope(f"{label} would open the projects that this file names, so mentat doesn't open it there.")
        env = starter.screen()
        if detect_os() != "wsl" and not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
            raise Nope(f"{label} needs a screen, and nobody is logged in on this computer's screen.")
        windows = exe.endswith(".exe") and os.path.isdir("/mnt/c")  # those complain about a Linux folder
        failed = Nope(f"{label} didn't open the file. You can pick another editor in Settings.")
        try:
            proc = subprocess.Popen(command(exe, str(file.absolute()), line), cwd="/mnt/c" if windows else "/", env=env, start_new_session=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, ValueError, subprocess.SubprocessError):
            raise failed from None
        with contextlib.suppress(subprocess.TimeoutExpired):  # then it runs
            if proc.wait(STARTS):
                raise failed


def _is_folder(entry: os.DirEntry) -> bool:
    try:
        return entry.is_dir()
    except OSError:  # a link that leads to itself: the others still count
        return False


def _walk(folder: Path) -> list[str]:
    """A project without git: its files, without hidden folders and those that tools fill."""
    out: list[str] = []
    for at, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        out += [os.path.relpath(os.path.join(at, f), folder) for f in sorted(files)]
        if len(out) > MOST_FILES:
            break
    return out
