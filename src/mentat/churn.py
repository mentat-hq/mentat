"""No-progress and scope guards for a small model that keeps looking instead of acting (ScopeGuard: #311, at the end).

SearchGuard (#159): a worker ran 62 shell greps in 15 minutes, many the same pattern
(`grep -n "_MULTIWORD" src/mentat/agent.py` x5, `grep -r "Always" .` x4), and the loop guard never fired
because each call's arguments differed a little. Here a search is keyed by what it looks for, whatever the
tool (search, find_symbol, or grep/rg/git grep/find through run_command), and counted since the last edit.

RereadGuard (#160): after old tool output is masked to save context, a worker re-read the same lines over
and over (agent.py 2880-2885 x2, 2880-2882, 2880-2884, 2870-2890 ...) until the 200-step cap. Here every
read is remembered by file content, a masked read keeps a short skeleton of what it showed, and the third
read of the same, unchanged lines gets that skeleton instead of the text.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
from pathlib import Path

# ---------------------------------------------------------------- searches

_GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}
# grep/rg options that take a value, so the value isn't mistaken for the pattern or a path
_VALUE_OPTS = {"-A", "-B", "-C", "-m", "-g", "-t", "-T", "-f", "--include", "--exclude", "--exclude-dir",
               "--glob", "--type", "--max-count", "--context", "--after-context", "--before-context"}


def _norm(pattern: str) -> str:
    """What a search looks for, without regex noise: `_MULTIWORD\\s*=\\s*\\[` and `_MULTIWORD` are one search."""
    words = re.findall(r"[A-Za-z0-9_]+", re.sub(r"\\[a-zA-Z]", " ", pattern or ""))
    words = [w for w in words if not (len(w) == 1 and not w.isalpha())]
    return " ".join(words).lower()


def shell_search(command: str) -> tuple[str, str] | None:
    """(pattern, where) of a plain grep/rg/git grep/find -name command, or None if it isn't one."""
    try:
        toks = shlex.split(command or "")
    except ValueError:
        return None
    if not toks:
        return None
    if toks[0] == "git" and len(toks) > 1 and toks[1] == "grep":
        toks = ["grep", *toks[2:]]
    if toks[0] == "find":
        for i, t in enumerate(toks[:-1]):
            if t in ("-name", "-iname", "-path", "-ipath"):
                where = toks[1] if len(toks) > 1 and not toks[1].startswith("-") else "."
                return toks[i + 1], where
        return None
    if toks[0] not in _GREPS:
        return None
    pattern, rest, skip = None, [], False
    for i, t in enumerate(toks[1:], 1):
        if skip:
            skip = False
            continue
        if t in ("-e", "--regexp") and i + 1 < len(toks) and pattern is None:
            pattern, skip = toks[i + 1], True
            continue
        if t.startswith("--regexp=") and pattern is None:
            pattern = t.split("=", 1)[1]
            continue
        if t in _VALUE_OPTS:
            skip = True
            continue
        if t.startswith("-") and t != "-":
            continue
        if pattern is None:
            pattern = t
        else:
            rest.append(t)
    return (pattern, " ".join(rest) or ".") if pattern is not None else None


def _where(path: str) -> str:
    p = (path or ".").strip().rstrip("/") or "."
    return "." if p in (".", "./") else p.removeprefix("./")


def search_key(name: str, args: dict) -> str:
    """'' for a call that isn't a search; else what it searches for and where, the same for every way of
    asking (`grep -rn X .`, `rg X`, search(pattern='X\\s*=') are one search). '?' for a search with no pattern."""
    if name in ("search", "find_symbol"):
        pat = str(args.get("pattern") or args.get("name") or args.get("symbol") or "")
        where = str(args.get("path") or args.get("glob") or ".")
    elif name == "run_command":
        found = shell_search(str(args.get("command") or ""))
        if found is None:
            return ""
        pat, where = found
    else:
        return ""
    what = _norm(pat)
    return f"{what} in {_where(where)}" if what else "?"


SEARCH_REPEAT = ("(Automatic note from mentat, not the person.) You already searched for {what} twice since "
                 "your last edit (first at step {step}). Searching again won't find anything new. Use the lines "
                 "it found: read_file one of them with start/end, then edit. Here is what it found:\n{found}")
SEARCH_BUDGET = ("(Automatic note from mentat, not the person.) That is {n} searches since your last edit, and "
                 "nothing has changed. Stop searching. From what you've found, pick the most likely place, "
                 "read_file it with start/end, and make the edit. If you really can't tell where it is, call "
                 "ask_user with what you looked for.")
SHELL_HINT = "(tip: the search tool does this in one call: search(pattern, path))\n"


class SearchGuard:
    """Counts searches since the last edit. A search for the same thing a third time isn't run: it gets the
    first result back with a note. After BUDGET searches with no edit: a nudge; after 2x BUDGET: stop."""

    BUDGET = 20
    REPEAT = 3

    def __init__(self) -> None:
        self.edits = -1
        self.count = 0
        self.seen: dict[str, tuple[int, str, int]] = {}   # key -> (first step, first result, times)
        self.nudged = False

    def _reset(self, edits: int) -> None:
        if edits != self.edits:
            self.edits, self.count, self.seen, self.nudged = edits, 0, {}, False

    def check(self, name: str, args: dict, edits: int) -> str:
        """A canned reply instead of running a repeated search, or ''."""
        self._reset(edits)
        key = search_key(name, args)
        if not key or key == "?" or key not in self.seen:
            return ""
        step, found, times = self.seen[key]
        if times + 1 < self.REPEAT:
            return ""
        self.seen[key] = (step, found, times + 1)
        self.count += 1
        lines = (found or "(no matches)").splitlines()
        found = "\n".join(lines[:15]) + (f"\n... ({len(lines) - 15} more lines)" if len(lines) > 15 else "")
        return SEARCH_REPEAT.format(what=key, step=step, found=found)

    def record(self, name: str, args: dict, result: str, edits: int, step: int) -> str:
        """After a search ran. Returns text to put before its result (a tip), or ''."""
        self._reset(edits)
        key = search_key(name, args)
        if not key:
            return ""
        self.count += 1
        first = self.seen.get(key)
        self.seen[key] = (first[0], first[1], first[2] + 1) if first else (step, result, 1)
        return SHELL_HINT if (name == "run_command" and self.count >= 3) else ""

    def verdict(self) -> str:
        """'' when fine, 'nudge' at BUDGET searches since the last edit, 'stop' at 2x BUDGET."""
        if self.count >= 2 * self.BUDGET and self.nudged:
            return "stop"
        if self.count >= self.BUDGET and not self.nudged:
            self.nudged = True
            return "nudge"
        return ""

    def note(self) -> str:
        return SEARCH_BUDGET.format(n=self.count)


# ---------------------------------------------------------------- re-reads

_DEF_RX = re.compile(r"^\s*(\d+)\s(\s*)(?:async\s+def|def|class|function|export\s+function|const\s+\w+\s*=\s*"
                     r"(?:async\s*)?\(|[A-Z_][A-Z0-9_]{2,}\s*=)\s*([\w.]*)")


def skeleton(result: str, limit: int = 8) -> str:
    """A one-line memory of a read_file result: its line span and the definitions in it."""
    nums, defs = [], []
    for ln in (result or "").splitlines():
        m = re.match(r"^\s*(\d+)\s", ln)
        if m:
            nums.append(int(m.group(1)))
        d = _DEF_RX.match(ln)
        if d and len(defs) < limit:
            parts = ln.strip().split(None, 1)
            defs.append(f"{d.group(1)}: {parts[1].strip()[:60] if len(parts) > 1 else ''}")
    if not nums:
        return ""
    span = f"lines {nums[0]}-{nums[-1]}"
    return span + (" with " + "; ".join(defs) if defs else "")


REREAD_NOTE = ("NOT READ: you've already read {path} lines {a}-{b} {n} times and the file hasn't changed since. "
               "Re-reading won't tell you anything new. What you read: {what}.\nMake the edit now (replace_lines "
               "takes these line numbers), or read a part you haven't read yet. If you really need this text once "
               "more, ask for exactly the same lines again.")


TRIMMED_NOTE = ("NOT READ: you read {path} lines {a}-{b} before, the file hasn't changed since, and that output was "
                "removed to save space. What it held: {what}.\nUse that. If you need the exact text to edit it, ask "
                "for exactly the same lines again and you'll get them.")


class ReadBudget:
    """Stops the page-through-the-whole-file loop: a 12B model reads a 3,000-line file 300 lines at a time,
    the pages fill the context, compaction forgets them, and it starts again from line 1, forever.
    Small explicit ranges are always allowed; open-ended paging stops after PAGE_LIMIT lines per file,
    and open-ended reads (without `end`) stop after OPEN_LIMIT calls per file even if trim() masks them."""

    PAGE_LIMIT = 900
    SMALL = 150
    OPEN_LIMIT = 2

    def __init__(self) -> None:
        self.seen: dict[str, int] = {}
        self.open_reads: dict[str, int] = {}
        self._last: tuple[str, int] | None = None
        self.by_msg: list[tuple[dict, tuple[str, int]]] = []

    def check(self, args: dict) -> str:
        path = str(args.get("path") or "")
        try:
            start = int(args.get("start") or 1)
            end = int(args["end"]) if args.get("end") is not None else None
        except (TypeError, ValueError):
            return ""
        if end is not None and end - start <= self.SMALL:
            return ""
        if end is None and self.open_reads.get(path, 0) >= self.OPEN_LIMIT:
            return (f"NOT READ: you've already made {self.open_reads[path]} open-ended reads of {path} without an end "
                    "line; the file is longer than one read shows. Use "
                    f"search(pattern, path='{path}') or outline(path='{path}') to find what you need, then "
                    f"read_file with start and end at most {self.SMALL} lines apart.")
        if self.seen.get(path, 0) < self.PAGE_LIMIT:
            return ""
        return (f"NOT READ: you've already paged through {self.seen[path]} lines of {path} in this task. The whole "
                "file won't fit in your memory, so reading on just makes you forget the start. Use "
                f"outline(path='{path}') to see its functions with line numbers, or search(pattern, path='{path}') to find the exact function or text you need, then read_file with "
                f"start and end at most {self.SMALL} lines apart, and make the edit.")

    def record(self, args: dict, result: str) -> None:
        path = str(args.get("path") or "")
        n = sum(1 for ln in (result or "").splitlines() if re.match(r"^\s*\d+ ", ln))
        if path and n > 0:
            self.seen[path] = self.seen.get(path, 0) + n
            if args.get("end") is None:
                self.open_reads[path] = self.open_reads.get(path, 0) + 1
            self._last = (path, n)
        else:
            self._last = None

    def bind(self, msg: dict) -> None:
        """Tie the read just recorded to the tool message that carries its output."""
        if self._last is not None:
            self.by_msg.append((msg, self._last))
            self._last = None

    def masked(self, msg: dict) -> None:
        """trim() removed this message's output: evict its lines from the paging budget."""
        for i, (m, (path, n)) in enumerate(self.by_msg):
            if m is msg:
                del self.by_msg[i]
                left = self.seen.get(path, 0) - n
                if left > 0:
                    self.seen[path] = left
                else:
                    self.seen.pop(path, None)
                return

    def forget_messages(self) -> None:
        """Compaction dropped messages: clear bindings but keep `seen` so post-compaction re-paging stays capped."""
        self.by_msg.clear()
        self._last = None

    def edited(self, path) -> None:
        key = str(path or "")
        self.seen.pop(key, None)
        self.open_reads.pop(key, None)
        self.by_msg = [(m, info) for m, info in self.by_msg if info[0] != key]
        if self._last is not None and self._last[0] == key:
            self._last = None


class RereadGuard:
    """Remembers every read_file range per file, by file content. The third read of lines already read twice,
    with the file unchanged, gets a note with what they held. Asking again right away goes through, so a
    model whose copy was masked can still get the text it needs for an exact edit."""

    LIMIT = 2          # reads of the same lines allowed before the note
    COVER = 0.8        # this much of a new range already read LIMIT times counts as a re-read

    def __init__(self, trimmed: str = "off", trip=None) -> None:
        self.files: dict[str, dict] = {}   # path -> {hash, reads: [(a, b, skeleton)]}
        self.pointed: dict[str, tuple[int, int]] = {}
        # #382 TRIMMED_REREAD (off|shadow|on): lines whose output trim() removed count as read LIMIT times.
        self.trimmed, self.trip = trimmed, trip
        self.kind = "reread"                        # which note the last check() gave: reread or trimmed_reread
        self._last: tuple[str, int, int, str] | None = None   # the read just recorded, until bind() ties it to a message
        self.by_msg: list[tuple[dict, tuple[str, int, int, str]]] = []   # (tool message, (path, a, b, file hash))
        self.masked_reads: dict[str, list[tuple[int, int]]] = {}   # path -> removed ranges (cleared on change)
        self._masked_skeletons: dict[str, list[tuple[int, int, str]]] = {}   # path -> (a, b, skeleton) evicted by trim()
        self.shadow_hit: dict | None = None   # shadow: args of the read check() would have answered, until it runs

    @staticmethod
    def _hash(p: Path | None) -> str:
        try:
            return hashlib.sha256(p.read_bytes()).hexdigest() if p is not None else ""
        except OSError:
            return ""

    @staticmethod
    def _range(args: dict) -> tuple[int, int] | None:
        try:
            a = int(args.get("start") or 1)
            b = int(args["end"]) if args.get("end") is not None else None
        except (TypeError, ValueError):
            return None
        return (a, b) if b is not None and b >= a else None   # open-ended paging is ReadBudget's job

    def _rec(self, path: str, p: Path | None) -> dict:
        h = self._hash(p)
        rec = self.files.get(path)
        if rec is None or rec["hash"] != h:
            rec = self.files[path] = {"hash": h, "reads": []}
            self.masked_reads.pop(path, None)   # new content: old removals don't apply
            self._masked_skeletons.pop(path, None)
        return rec

    def check(self, args: dict, p: Path | None) -> str:
        path, r = str(args.get("path") or ""), self._range(args)
        if r is None or not path:
            return ""
        a, b = r
        if self.pointed.pop(path, None) == r:
            return ""   # asked again right after the note: let it through
        rec = self._rec(path, p)
        if not rec["hash"]:
            return ""
        masked = self.masked_reads.get(path, []) if self.trimmed != "off" else []
        if masked and sum(1 for n in range(a, b + 1) if any(x <= n <= y for x, y in masked)) >= self.COVER * (b - a + 1):
            if self.trimmed == "shadow":
                self.shadow_hit = args
            else:
                sources = rec["reads"] + self._masked_skeletons.get(path, [])
                what = "; ".join(dict.fromkeys(s for x, y, s in sources if s and x <= b and a <= y)) or "see above"
                self.pointed[path], self.kind = r, "trimmed_reread"
                return TRIMMED_NOTE.format(path=path, a=a, b=b, what=what[:600])
        self.kind = "reread"
        covered = sum(1 for n in range(a, b + 1)
                      if sum(1 for x, y, _ in rec["reads"] if x <= n <= y) >= self.LIMIT)
        if covered < self.COVER * (b - a + 1):
            return ""
        times = max(sum(1 for x, y, _ in rec["reads"] if x <= n <= y) for n in range(a, b + 1))
        what = "; ".join(dict.fromkeys(s for x, y, s in rec["reads"] if s and x <= b and a <= y)) or "see above"
        self.pointed[path] = r
        return REREAD_NOTE.format(path=path, a=a, b=b, n=times, what=what[:600])

    def record(self, args: dict, p: Path | None, result: str) -> None:
        path, r = str(args.get("path") or ""), self._range(args)
        if r is None or not path or not result or result.startswith(("error", "NOT ", "UNCHANGED", "Already")):
            return
        self.pointed.pop(path, None)
        rec = self._rec(path, p)
        rec["reads"].append((r[0], r[1], skeleton(result)))
        self._last = (path, r[0], r[1], rec["hash"])
        if self.masked_reads.get(path):   # these lines are in view again: no longer "removed"
            left: list[tuple[int, int]] = []
            for x, y in self.masked_reads[path]:
                left += [(lo, hi) for lo, hi in ((x, min(y, r[0] - 1)), (max(x, r[1] + 1), y)) if lo <= hi]
            self.masked_reads[path] = left

    def went_through(self, args: dict) -> bool:
        """This tool call ran (no guard answered it). In shadow mode, count the trimmed re-read now. Always True."""
        if self.shadow_hit is not None and self.shadow_hit is args and self.trip:
            self.trip("trimmed_reread_shadow")
        self.shadow_hit = None
        return True

    def bind(self, msg: dict) -> None:
        """Tie the read just recorded to the tool message that carries its output."""
        if self._last is not None:
            self.by_msg.append((msg, self._last))
            self._last = None

    def masked(self, msg: dict) -> None:
        """trim() removed this message's output: evict its range from in-context reads and record it as masked."""
        for i, (m, (path, a, b, h)) in enumerate(self.by_msg):
            if m is msg:
                del self.by_msg[i]
                rec = self.files.get(path)
                if rec is not None and rec["hash"] == h:   # an older version's output says nothing about now
                    for j, (x, y, skel) in enumerate(rec["reads"]):
                        if x == a and y == b:
                            del rec["reads"][j]
                            if skel:
                                self._masked_skeletons.setdefault(path, []).append((a, b, skel))
                            break
                    self.masked_reads.setdefault(path, []).append((a, b))
                return

    def forget_messages(self) -> None:
        """The messages are gone (compaction): what was read stays known, which message held it does not."""
        self.by_msg.clear()
        self._last = None


_NAMED_PATH = re.compile(r"(?<![\w./-])((?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]{1,6})(?![\w/])")
SCOPE_NOTE = ("(Automatic note from mentat, not the person.) The request names {named}, and this edit is to {path}, "
              "which it doesn't name. If {path} isn't needed for what was asked, undo this edit. Don't copy hidden "
              "tests or change unrelated files to make a check pass.")


class ScopeGuard:
    """#311: a worker asked to change bench/selfhost/tasks.py edited plan.py, copied the hidden test into tests/
    and deleted checks from 5 other tasks, and nothing said so. When the request names files, the first edit to
    each file it doesn't name gets one note. A request that names no files gets none."""

    def __init__(self, task: str) -> None:
        self.named = sorted({m.group(1).lstrip("./") for m in _NAMED_PATH.finditer(task or "")})
        self.warned: set[str] = set()

    def check(self, path: str) -> str:
        p = str(path or "").strip().lstrip("./")
        if not self.named or not p or p in self.warned or any(p == n or p.endswith("/" + n) or n.endswith("/" + p)
                                                              for n in self.named):
            return ""
        self.warned.add(p)
        return SCOPE_NOTE.format(named=", ".join(self.named[:4]), path=p)

WHITESPACE_NOTE = ("(Automatic note from mentat, not the person.) Your git diff is whitespace-only (no semantic "
                   "change). Inspect `git diff` and verify you actually made the intended edit.")


def whitespace_only_diff(root: Path) -> bool:
    """True when a git repo has unstaged edits that vanish under `git diff -w` (#63)."""
    if not (root / ".git").exists():
        return False
    try:
        raw = subprocess.run(["git", "diff"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        if not raw:
            return False
        nowsp = subprocess.run(["git", "diff", "-w"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        return not nowsp
    except (OSError, subprocess.TimeoutExpired):
        return False


class LoopGuard:
    """Spots a stuck model: the same tool call with the same arguments AND the same result, 3 times,
    with no file edit in between (so re-running tests after a fix or re-reading after an edit is fine).
    Also catches A,B,A,B,A,B cycles. Tracks nudges per tool name (cleared on edit) while preserving
    already-nudged exact call/result hashes across edits so repeating the same no-op loop stops."""

    WINDOW = 12
    LIMIT = 3

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []   # (key, edits counter when it ran)
        self._nudged_tools: set[str] = set()
        self._nudged_keys: dict[str, str] = {}   # exact (name, args, result) hash -> tool name
        self._last_edits: int | None = None
        self.what = ""
        self._names: dict[str, str] = {}

    @property
    def nudged(self) -> bool:
        return bool(self._nudged_tools)

    @nudged.setter
    def nudged(self, val: bool) -> None:
        if not val:
            self._nudged_tools.clear()
            self._nudged_keys.clear()
        elif not self._nudged_tools:
            self._nudged_tools.add("*")

    def record(self, name: str, args: dict, result: str, edits: int) -> None:
        key = hashlib.sha256(json.dumps([name, args, result], sort_keys=True, default=str).encode()).hexdigest()
        self._names[key] = name
        self.calls.append((key, edits))
        del self.calls[:-self.WINDOW]

    def check(self) -> str:
        """'' when fine, 'nudge' the first time a tool looks stuck, 'stop' if it is still stuck after a nudge."""
        if not self.calls:
            return ""
        edits_now = self.calls[-1][1]
        if self._last_edits is None or edits_now < self._last_edits:
            self._last_edits = edits_now
        elif edits_now > self._last_edits:
            self._nudged_tools.clear()
            self._last_edits = edits_now
        recent = [k for k, e in self.calls if e == edits_now]  # only calls since the last file edit
        counts: dict[str, int] = {}
        for k in recent:
            counts[k] = counts.get(k, 0) + 1
        for nkey, tool in self._nudged_keys.items():
            if counts.get(nkey, 0) >= 2:
                self.what = f"`{tool}`"
                return "stop"  # still doing the exact same thing after being told it doesn't help
        worst = max(counts, key=lambda k: counts[k])
        if counts[worst] < self.LIMIT:
            return ""
        tool = self._names.get(worst, "a tool")
        self.what = f"`{tool}`"
        if tool in self._nudged_tools or "*" in self._nudged_tools:
            return "stop"
        self._nudged_tools.add(tool)
        self._nudged_keys[worst] = tool
        self.calls = []  # start counting afresh after the nudge
        return "nudge"


# ---------------------------------------------------------------- FAT32 disk-image guard (#632)

_FAT_TYPES = frozenset({"vfat", "msdos", "exfat"})
_FAT_PREFIXES = frozenset({"sudo", "env", "nohup", "nice", "command"})
_SUDO_VAL_OPTS = frozenset({"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U"})
_FALLOCATE_VAL_OPTS = frozenset({"-l", "--length", "-o", "--offset"})
_TRUNCATE_VAL_OPTS = frozenset({"-s", "--size", "-r", "--reference"})
_QEMU_CREATE_VAL_OPTS = frozenset({"-f", "-b", "-F", "-o", "--backing-format", "--object", "--image-opts"})
FAT_TARGET_NOTE = (
    "NOT RUN: {dir} is FAT (no sparse files, 4 GB file limit), so this would hang until timeout. "
    "Use qemu-img create -f qcow2 on an ext4 location, or reformat the target as ext4 if the person allowed it."
)


def _shell_segments(command: str) -> list[list[str]]:
    try:
        lex = shlex.shlex(command or "", posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return [(command or "").split()]
    segs, cur = [], []
    for t in toks:
        if t in ("&&", "||", ";", "|", "&", "|&"):
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    return segs


def _skip_prefixes(toks: list[str]) -> list[str]:
    i = 0
    while i < len(toks):
        t = toks[i]
        if "=" in t and not t.startswith("-"):
            i += 1
        elif t == "sudo":
            i += 1
            while i < len(toks) and toks[i].startswith("-"):
                i += 2 if toks[i] in _SUDO_VAL_OPTS else 1
        elif t == "timeout":
            i += 1
            while i < len(toks) and toks[i].startswith("-"):
                i += 2 if toks[i] in ("-k", "-s", "--kill-after", "--signal") else 1
            if i < len(toks):
                i += 1
        elif t in _FAT_PREFIXES:
            i += 1
        else:
            break
    return toks[i:]


def _positionals(args: list[str], val_opts: frozenset[str], limit: int | None = None) -> list[str]:
    out, i, end_opts = [], 0, False
    while i < len(args):
        t = args[i]
        if not end_opts and t == "--":
            end_opts = True
            i += 1
            continue
        if not end_opts and t.startswith("-") and t != "-":
            i += 2 if t in val_opts else 1
            continue
        out.append(t)
        if limit is not None and len(out) >= limit:
            break
        i += 1
    return out


def _fat_paths(command: str, root: Path | None) -> list[Path]:
    paths: list[Path] = []
    cwd = root
    for seg in _shell_segments(command):
        toks = _skip_prefixes(seg)
        if not toks:
            continue
        if toks[0] == "cd" and len(toks) > 1:
            dest = Path(os.path.expanduser(toks[1]))
            cwd = dest if (dest.is_absolute() or cwd is None) else cwd / dest
            continue
        cmd = os.path.basename(toks[0])
        args = toks[1:]
        targets: list[str] = []
        if cmd == "fallocate":
            targets = _positionals(args, _FALLOCATE_VAL_OPTS)
        elif cmd == "truncate":
            before_dd = args[:args.index("--")] if "--" in args else args
            has_size = any(
                t in ("-s", "--size") or t.startswith("--size=") or (t.startswith("-s") and len(t) > 2)
                for t in before_dd
            )
            if has_size:
                targets = _positionals(args, _TRUNCATE_VAL_OPTS)
        elif cmd == "qemu-img":
            sub_pos = _positionals(args, frozenset(), limit=1)
            if sub_pos == ["create"]:
                targets = _positionals(args[args.index("create") + 1:], _QEMU_CREATE_VAL_OPTS, limit=1)
        elif cmd == "dd":
            targets = [t[3:] for t in args if t.startswith("of=") and t[3:]]
        for raw in targets:
            p = Path(os.path.expanduser(raw))
            if not p.is_absolute() and cwd is not None:
                p = cwd / p
            paths.append(p)
    return paths


def _fs_type(directory: Path) -> str:
    try:
        proc = subprocess.run(["stat", "-f", "-c", "%T", str(directory)],
                              capture_output=True, text=True, timeout=3)
        return proc.stdout.strip().lower() if proc.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def fat_target_note(command: str, root: Path | None = None, fstype_fn=None) -> str:
    """Return FAT_TARGET_NOTE if command writes a disk image onto FAT (vfat/msdos/exfat), else ''."""
    if not any(w in (command or "") for w in ("fallocate", "truncate", "qemu-img", "dd")):
        return ""
    fn = fstype_fn or _fs_type
    for p in _fat_paths(command, root):
        if fstype_fn is None:
            d = p if p.is_dir() else p.parent
            while not d.exists() and d != d.parent:
                d = d.parent
        else:
            d = p.parent
        if fn(d) in _FAT_TYPES:
            return FAT_TARGET_NOTE.format(dir=d)
    return ""


# ---------------------------------------------------------------- repeated build failure (#633)

BUILD_REPEAT_NOTE = (
    "This build fails the same way on this host. Before patching the toolchain, "
    "check for a prebuilt image or release, or ask the person."
)


class BuildRepeatGuard:
    """Appends BUILD_REPEAT_NOTE once per task when the same run_command exits non-zero
    with the same last non-empty output line twice."""

    def __init__(self) -> None:
        self.seen: set[tuple[str, str]] = set()
        self.fired = False

    def check(self, command: str, result: str) -> str:
        if self.fired:
            return ""
        lines = (result or "").splitlines()
        if not lines:
            return ""
        m = re.match(r"^exit code (-?\d+)\b", lines[0])
        if not m or int(m.group(1)) == 0:
            return ""
        body = [ln.strip() for ln in lines[1:] if ln.strip()]
        if not body:
            return ""
        key = ((command or "").strip(), body[-1])
        if key in self.seen:
            self.fired = True
            return BUILD_REPEAT_NOTE
        self.seen.add(key)
        return ""
