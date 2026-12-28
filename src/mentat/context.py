"""The Context pane's store: what the model gets with every message, per folder, shared by the panel and the CLI.

One folder per project, next to the chat sessions:
  ~/.local/share/mentat/context/<sha256(path)[:16]>/context.json   pins and notes
  ~/.local/share/mentat/context/<sha256(path)[:16]>/saved/         saved items (screenshots, reports, plans, diffs)

Instructions are not stored here: they stay in .mentat/rules.md and ~/.config/mentat/rules.md, which the
system prompt already carries. The pane only shows them.

A worker in its own worktree uses the project's store (its pins read the worktree's files), so what it saves
reaches the person and later chats.

Sized for small windows (gemma4:12b, 32k): pins and notes are sent compactly and the whole block is capped
(BUDGET tokens). A big pinned file goes in as an outline (names and lines), not its text. Saved items go in
by name only; the model reads one with read_saved when it needs it.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import os
import re
import stat
import threading
import time
from pathlib import Path

from . import access
from . import bigfile
from . import lineends
from . import links
from . import outline as outline_mod
from . import sietch
from . import worktree as worktree_mod

BUDGET = 3000            # tokens for the whole block (about 10% of a 32k window)
INLINE_MAX = 600         # a pinned file up to this many tokens goes in whole; bigger ones as an outline
RANGE_MAX = 900          # tokens for a pinned line range
FOLDER_MAX = 60          # files listed for a pinned folder
NOTES_MAX = 40
NOTE_CHARS = 300
SAVED_LISTED = 12        # newest saved items named in the block
SAVED_MAX_BYTES = 8 * 1024 * 1024
KINDS = ("screenshot", "report", "plan", "diff", "file")
_SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "dist", "build"}
_TEXT_EXT = {".png": "screenshot", ".jpg": "screenshot", ".jpeg": "screenshot", ".webp": "screenshot", ".gif": "screenshot",
             ".diff": "diff", ".patch": "diff"}


def tokens(text: str) -> int:
    """Rough token count (4 characters a token), the same estimate the usage ring starts from."""
    return (len(text) + 3) // 4


def key(root: Path) -> str:
    return hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:16]


def base_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "mentat" / "context"


def store_dir(root: Path) -> Path:
    return base_dir() / key(root)


def _now() -> int:
    return int(time.time())


@functools.lru_cache(maxsize=32)   # each prompt asks again, and lines far down take seconds to find
def _big_pin(p: Path, size: int, which: tuple, start: int | None, end: int | None) -> tuple[str, str]:
    if not start:
        return "outline", f"{bigfile.says(size)}, too big to load whole: search it, or read_file a range."
    got, _, cut = bigfile.lines(p, int(start), int(end or start), room=RANGE_MAX * 4)
    more = cut or len(got) < int(end or start) - int(start) + 1
    return "lines", "\n".join(f"{i}: {line}" for i, line in enumerate(got, int(start))) + ("\n..." if got and more else "")


def _files(folder: Path) -> str:
    files = []
    for dp, dns, fns in os.walk(folder):
        dns[:] = sorted(d for d in dns if d not in _SKIP and not d.startswith("."))
        for f in sorted(fns):
            files.append((Path(dp) / f).relative_to(folder).as_posix())
            if len(files) >= FOLDER_MAX:
                break
        if len(files) >= FOLDER_MAX:
            files.append("...")
            break
    return ", ".join(files)


class Store:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.project = worktree_mod.project_of(self.root)
        self.dir = store_dir(self.project)
        self.file = self.dir / "context.json"
        self.saved_dir = self.dir / "saved"

    # ------------------------------------------------------------------ raw data
    def load(self) -> dict:
        try:
            data = json.loads(self.file.read_text())
            if not isinstance(data, dict):
                raise ValueError
        except (OSError, ValueError):
            data = {}
        data.setdefault("pins", [])
        data.setdefault("notes", [])
        data.setdefault("saved", [])
        data["root"] = str(self.project)
        return data

    def _write(self, data: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")  # a worker may write at the same time
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(self.file)

    # ------------------------------------------------------------------ pins
    def _rel(self, path: str) -> str:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = self.root / p
        p = links.back(self.root, p.resolve())
        try:
            return p.relative_to(self.root).as_posix() or "."
        except ValueError:
            raise ValueError(f"{path} is outside the project folder") from None

    def pin(self, path: str, start: int | None = None, end: int | None = None) -> dict:
        rel = self._rel(path)
        full = self.root / rel
        if not full.exists():
            raise ValueError(f"{path} does not exist")
        item = {"path": rel, "kind": "folder" if full.is_dir() else ("lines" if start else "file"), "at": _now()}
        if start and not full.is_dir():
            s = max(1, int(start))
            e = max(s, int(end or s))
            item.update(start=s, end=e)
        data = self.load()
        same = lambda p: p.get("path") == item["path"] and p.get("start") == item.get("start") and p.get("end") == item.get("end")
        data["pins"] = [p for p in data["pins"] if not same(p)] + [item]
        self._write(data)
        return item

    def unpin(self, index: int) -> bool:
        data = self.load()
        if not 0 <= index < len(data["pins"]):
            return False
        data["pins"].pop(index)
        self._write(data)
        return True

    # ------------------------------------------------------------------ notes
    def add_note(self, text: str, by: str = "you") -> dict:
        text = " ".join(str(text or "").split())[:NOTE_CHARS]
        if not text:
            raise ValueError("empty note")
        data = self.load()
        data["notes"] = [n for n in data["notes"] if n.get("text") != text]
        item = {"text": text, "by": "mentat" if by == "mentat" else "you", "at": _now()}
        data["notes"].insert(0, item)
        del data["notes"][NOTES_MAX:]
        self._write(data)
        return item

    def remove_note(self, index: int) -> bool:
        data = self.load()
        if not 0 <= index < len(data["notes"]):
            return False
        data["notes"].pop(index)
        self._write(data)
        return True

    # ------------------------------------------------------------------ saved items
    def _safe_name(self, name: str, ext: str) -> str:
        stem = re.sub(r"[^\w.\- ]+", "-", str(name or "").strip()).strip(" .-")[:80] or "item"
        if not Path(stem).suffix and ext:
            stem += ext
        out, n = stem, 2
        while (self.saved_dir / out).exists():
            p = Path(stem)
            out = f"{p.stem}-{n}{p.suffix}"
            n += 1
        return out

    def save_item(self, name: str, content: bytes | str, kind: str = "", by: str = "you", title: str = "") -> dict:
        raw = content.encode() if isinstance(content, str) else bytes(content)
        if len(raw) > SAVED_MAX_BYTES:
            raise ValueError("too big to save (8 MB max)")
        ext = Path(str(name)).suffix.lower()
        kind = kind if kind in KINDS else _TEXT_EXT.get(ext, "report" if ext in ("", ".md", ".txt") else "file")
        self.saved_dir.mkdir(parents=True, exist_ok=True)
        fname = self._safe_name(name, ".diff" if kind == "diff" else ".md" if kind in ("report", "plan") else "")
        (self.saved_dir / fname).write_bytes(raw)
        item = {"name": fname, "title": " ".join(str(title or "").split())[:120], "kind": kind,
                "by": "mentat" if by == "mentat" else "you", "at": _now(), "bytes": len(raw)}
        data = self.load()
        data["saved"] = [s for s in data["saved"] if s.get("name") != fname]
        data["saved"].insert(0, item)
        self._write(data)
        return item

    def saved_path(self, name: str) -> Path | None:
        name = Path(str(name or "")).name
        for s in self.load()["saved"]:
            if s.get("name") == name or (s.get("title") and s.get("title") == name):
                p = self.saved_dir / s["name"]
                return p if p.is_file() else None
        return None

    def remove_saved(self, name: str) -> bool:
        data = self.load()
        keep = [s for s in data["saved"] if s.get("name") != name]
        if len(keep) == len(data["saved"]):
            return False
        try:
            (self.saved_dir / Path(name).name).unlink()
        except OSError:
            pass
        data["saved"] = keep
        self._write(data)
        return True

    def read_saved(self, name: str, limit: int = 12000) -> str:
        p = self.saved_path(name)
        if p is None:
            have = ", ".join(s["name"] for s in self.load()["saved"][:SAVED_LISTED]) or "nothing saved yet"
            return f"error: no saved item {name!r}. Saved: {have}"
        if p.suffix.lower() in _TEXT_EXT and _TEXT_EXT[p.suffix.lower()] == "screenshot":
            return f"{p.name} is an image ({p.stat().st_size // 1024} KB) at {p}. It can't be read as text."
        text = p.read_text(errors="replace")
        return text if len(text) <= limit else text[:limit] + f"\n... ({len(text) - limit} more characters)"

    # ------------------------------------------------------------------ what the model sees
    @contextlib.contextmanager
    def _ours(self, full: Path):
        """The pinned file or folder, opened: a path to it that a link put in its place later can't change. OSError when it
        isn't the project's any more, or a link leads to a file with passwords or keys: nothing is sent that nobody pinned."""
        fd = os.open(full, os.O_RDONLY | os.O_NONBLOCK)
        try:
            real = Path(os.path.realpath(f"/dev/fd/{fd}")) if Path("/proc/self/fd").exists() else full.resolve()
            homes = [f.resolve() for root in (self.root, self.project) for f in (root, *links.of(root).values())]
            named = full.parent.resolve() / full.name
            if not (stat.S_ISREG(mode := os.fstat(fd).st_mode) or stat.S_ISDIR(mode)) or not any(h == real or h in real.parents for h in homes) or real != named and (
                    sietch.secret_name(real.name) or access.Access(self.root).is_secret(real)):
                raise PermissionError(full)
            yield Path(f"/dev/fd/{fd}") if Path("/proc/self/fd").exists() else full
        finally:
            os.close(fd)

    def _pin_text(self, pin: dict) -> tuple[str, str]:
        """(how it is sent, text) for one pin: 'whole', 'outline', 'lines', 'list' or 'missing'."""
        full = self.root / pin.get("path", "")
        try:
            if not full.exists():
                full = self.project / pin.get("path", "")  # an untracked file isn't copied into a worktree
            with self._ours(full) as at:
                if pin.get("kind") == "folder":
                    return "list", _files(at)
                st = at.stat()
                if st.st_size > bigfile.LIMIT:
                    return _big_pin(at, st.st_size, (st.st_dev, st.st_ino, st.st_mtime_ns), pin.get("start"), pin.get("end"))
                text = at.read_text(errors="replace")
        except (OSError, RuntimeError):   # RuntimeError: a link to itself
            return "missing", "(missing)"
        lines = lineends.split(text)
        if pin.get("start"):
            s, e = int(pin["start"]), int(pin.get("end") or pin["start"])
            body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, min(e, len(lines)) + 1))
            if tokens(body) > RANGE_MAX:
                body = body[: RANGE_MAX * 4] + "\n..."
            return "lines", body
        if tokens(text) <= INLINE_MAX:
            return "whole", text
        try:
            syms, regions = outline_mod.symbols(full.name, text)
        except (ValueError, SyntaxError, RecursionError):
            syms, regions = [], []
        names = [f"{s.name}:{s.start}" + (f"-{s.end}" if s.end else "") for s in sorted(syms + regions, key=lambda s: s.start) if not s.note]
        return "outline", f"{len(lines)} lines. " + (", ".join(names[:80]) or "(no symbols)")

    def summary(self) -> dict:
        """Everything the pane shows, with what each item costs the model."""
        data = self.load()
        pins = []
        for p in data["pins"]:
            how, text = self._pin_text(p)
            pins.append({**p, "how": how, "tokens": tokens(text) if how != "missing" else 0})
        notes = [{**n, "tokens": tokens(n.get("text", "")) + 1} for n in data["notes"]]
        block = self.model_block(data=data)
        return {"root": str(self.root), "dir": str(self.dir), "pins": pins, "notes": notes, "saved": data["saved"],
                "tokens": tokens(block), "budget": BUDGET}

    def model_block(self, budget: int = BUDGET, data: dict | None = None) -> str:
        """The Context block for the system prompt, at most `budget` tokens. Empty when nothing is stored."""
        data = data or self.load()
        if not (data["pins"] or data["notes"] or data["saved"]):
            return ""
        out = ["\nContext the person keeps for this folder (Context pane):"]
        left = budget * 4 - len(out[0])

        def add(line: str) -> bool:
            nonlocal left
            if len(line) + 1 > left:
                return False
            out.append(line)
            left -= len(line) + 1
            return True

        if data["notes"]:
            add("Notes:")
            for n in data["notes"]:
                if not add(f"- {n['text']}"):
                    break
        for p in data["pins"]:
            how, text = self._pin_text(p)
            where = p["path"] + (f" {p['start']}-{p.get('end', p['start'])}" if p.get("start") else "")
            head = {"whole": f"Pinned file {where}:", "outline": f"Pinned file {where} (outline; read_file the range you need):",
                    "lines": f"Pinned lines {where}:", "list": f"Pinned folder {where}:", "missing": f"Pinned {where}: missing"}[how]
            if how == "missing":
                add(head)
                continue
            if not add(head + "\n" + text):
                # Over budget: fall back to the outline / a mention, never cut a file mid-line silently.
                if not add(f"Pinned {where} (not shown: context budget full; read it if needed)"):
                    break
        if data["saved"]:
            names = ", ".join(f"{s['name']} ({s['kind']})" for s in data["saved"][:SAVED_LISTED])
            more = f", +{len(data['saved']) - SAVED_LISTED} more" if len(data["saved"]) > SAVED_LISTED else ""
            add(f"Saved items (read_saved(name) to open one): {names}{more}")
        return "\n".join(out)


def model_block(root: Path) -> str:
    try:
        return Store(root).model_block()
    except OSError:
        return ""
