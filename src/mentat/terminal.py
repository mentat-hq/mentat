"""The terminal in mentat's page: the person's own shell in the project's folder, inside the sandbox (sietch.py).

`Program` runs anything on a terminal of its own there. It takes what to run and whom to tell, so that another part of mentat can
show a program's output too. `Terminal` is the page's shell: it opens only when the page asks, one at a time, and with it ends all
that it started. The agent runs in another process, so nothing of this reaches the model, the chat or the logs."""
from __future__ import annotations

import array
import codecs
import contextlib
import fcntl
import os
import pwd
import queue
import re
import secrets
import select
import shlex
import socket
import struct
import subprocess
import sys
import termios
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from . import approvals, ghcard, ownterminal, pushing, settings, sietch, sites, suggest, typedgit
from .system import detect_os
from .workspace import command_env

KEPT = 256 * 1024  # characters of output: kept for a page that loads again, and at most this many that the page hasn't drawn yet
TYPED = 64 * 1024  # characters in one message
WAITING = 1 << 20  # bytes that a program hasn't read yet
ALONE = 60  # seconds without a page, then the shell ends
SHELLS = ("bash", "zsh", "fish")
TIOCGSID = 0x5429  # who leads the session of a terminal, here also through its other end. Python doesn't name it
_held: list[bool] = []  # Sietch was tried in this process, and nothing got out

# Runs in the sandbox, makes the terminal there and hands its other end out. A terminal made outside has no name in there.
_INNER = """
import array, fcntl, os, shutil, socket, sys, tempfile, termios
m, s = os.openpty()
fcntl.ioctl(m, termios.TIOCSWINSZ, bytes.fromhex(sys.argv[2]))
door = socket.socket(fileno=int(sys.argv[1]))
door.sendmsg([b'x'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [m]))])
door.close(); os.close(m); os.setsid(); fcntl.ioctl(s, termios.TIOCSCTTY, 0)
for n in (0, 1, 2): os.dup2(s, n)
if s > 2: os.close(s)
words, name = sys.argv[4:], os.path.basename(sys.argv[4])
def move(var, to):
    if var in os.environ: os.environ['MENTAT_' + var] = os.environ[var]
    os.environ[var] = to
if sys.argv[3]:
    at = tempfile.mkdtemp(prefix='shell-')
    if name == 'bash' or name == 'zsh':
        with open(os.path.join(at, '.zshenv' if name == 'zsh' else 'rc'), 'w') as f: f.write(sys.argv[3])
        words = [w.replace('{rc}', os.path.join(at, 'rc')) for w in words]
    if name == 'zsh': move('ZDOTDIR', at)
    if name == 'fish':  # it wants to write beside its settings, so it gets a copy, among links to all others
        for var, usual in (('XDG_CONFIG_HOME', '~/.config'), ('XDG_DATA_HOME', '~/.local/share')):
            old, new = os.environ.get(var) or os.path.expanduser(usual), os.path.join(at, var)
            os.mkdir(new)
            for x in os.listdir(old) if os.path.isdir(old) else ():
                if x != 'fish': os.symlink(os.path.join(old, x), os.path.join(new, x))
            try: shutil.copytree(os.path.join(old, 'fish'), os.path.join(new, 'fish'))
            except (OSError, shutil.Error): os.makedirs(os.path.join(new, 'fish'), exist_ok=True)
            move(var, new)
os.execvp(words[0], words)
"""

# Marks around the prompt and each command (OSC 133), so that the page knows where one begins and how it ended. They come after the
# person's own settings, which stay as they are. A shell or a prompt that sends such marks itself keeps its own.
_BASH = r"""
if [ "$1" = login ]; then
    shift; [ -r /etc/profile ] && . /etc/profile
    for f in ~/.bash_profile ~/.bash_login ~/.profile; do [ -r "$f" ] && { . "$f"; break; }; done; unset f
else
    [ -r /etc/bash.bashrc ] && . /etc/bash.bashrc
    [ -r ~/.bashrc ] && . ~/.bashrc
fi
__mentat_ended() { local s=$?; [[ ${PS0-}${PS1-} == *'133;D'* ]] || printf '\e]133;D;%s\a' "$s"; return "$s"; }
__mentat_prompt() {
    local s=$?
    if [[ -o emacs && -z ${BLE_VERSION-} ]]; then __mentat_own=';mentat'; else __mentat_own=; fi  # whether the page may suggest: Escape is a key of vi's
    [[ ${PS1-} == *'133;'* ]] || PS1='\[\e]133;A${__mentat_own-}\a\]'"${PS1-}"'\[\e]133;B\a\]'
    [[ ${PS0-} == *'133;'* ]] || PS0="${PS0-}"'\e]133;C\a'
    return "$s"
}
bind -v >/dev/null 2>&1  # reads ~/.inputrc now, so that the first prompt knows of vi too
[[ -z ${MENTAT_GUARD-} || $PATH == "$MENTAT_GUARD":* ]] || PATH=$MENTAT_GUARD:$PATH  # its git first, also when the settings above name other places
if [[ $(declare -p PROMPT_COMMAND 2>/dev/null) == 'declare -a'* ]]; then PROMPT_COMMAND=(__mentat_ended "${PROMPT_COMMAND[@]}" __mentat_prompt)
else PROMPT_COMMAND=$'__mentat_ended\n'"${PROMPT_COMMAND-}"$'\n__mentat_prompt'; fi 2>/dev/null
"""
_ZSH = r"""
if [[ -n ${MENTAT_ZDOTDIR+x} ]]; then export ZDOTDIR=$MENTAT_ZDOTDIR; unset MENTAT_ZDOTDIR; else unset ZDOTDIR; fi
[[ -r ${ZDOTDIR:-$HOME}/.zshenv ]] && . ${ZDOTDIR:-$HOME}/.zshenv
__mentat_ended() { local s=$?; [[ $PS1 == *'133;D'* ]] || print -n "\e]133;D;$s\a"; return $s }
__mentat_prompt() { local s=$?; [[ $PS1 == *'133;'* ]] || PS1=$'%{\e]133;A\a%}'$PS1$'%{\e]133;B\a%}'; return $s }
__mentat_first() {
    [[ -z ${MENTAT_GUARD-} || $PATH == $MENTAT_GUARD:* ]] || PATH=$MENTAT_GUARD:$PATH
    precmd_functions=(__mentat_ended ${precmd_functions:#__mentat_first} __mentat_prompt)
    preexec_functions+=(__mentat_starts); __mentat_prompt
}
__mentat_starts() { print -n "\e]133;C\a" }
precmd_functions+=(__mentat_first)
"""
_FISH = r"""
for v in XDG_CONFIG_HOME XDG_DATA_HOME
    set -l old MENTAT_$v
    if set -q $old; set -gx $v $$old; set -e $old; else; set -e $v; end
end
set -q MENTAT_GUARD; and test "$PATH[1]" != "$MENTAT_GUARD"; and set -gx PATH $MENTAT_GUARD $PATH
if test (string split . $version)[1] -lt 4
    function __mentat_starts --on-event fish_preexec; printf '\e]133;C\a'; end
    function __mentat_ended --on-event fish_postexec; printf '\e]133;D;%s\a' $status; end
    functions -q fish_prompt; and functions -c fish_prompt __mentat_own_prompt
    function fish_prompt; printf '\e]133;A\a'; __mentat_own_prompt; printf '\e]133;B\a'; end
end
"""


def shell(login: bool = False) -> tuple[list[str], str]:
    """The account's own shell as the person's terminal starts it, and what `_INNER` lays ready for it."""
    at = pwd.getpwuid(os.getuid()).pw_shell
    name = os.path.basename(at)
    if name not in SHELLS or not os.access(at, os.X_OK):
        at, name = "/bin/bash", "bash"
    if name == "bash":
        return [at, "--rcfile", "{rc}", "-i", *(["-s", "login"] if login else [])], _BASH
    return ([at, "-i", *(["-l"] if login else [])], _ZSH) if name == "zsh" else ([at, "-i", *(["-l"] if login else []), "-C", _FISH], "-")


def _name(pid: str) -> str:
    return "".join(c for c in Path(f"/proc/{pid}/comm").read_text(errors="replace") if c.isprintable())[:40] or "a program"


def _parent(pid: str) -> str:
    return Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")[2].split()[1]


def _size(rows: int, cols: int) -> bytes:
    return struct.pack("HHHH", rows, cols, 0, 0)


class Program:
    """`words` on a terminal in the sandbox, in the first of `folders`, which it may change. `text` gets the output, `ended` a reason
    or "" once nothing of it runs. Both are called on its own thread. `seen` says how much was drawn: it waits for that.
    One at a time in each process of mentat: its end takes along all that runs in this process's sandbox."""

    def __init__(self, name: str, words: list[str], folders: list[Path], text: Callable[[str], None], ended: Callable[[str], None],
                 rows: int = 24, cols: int = 80, first: str = "", stays: Callable[[], str] = str, env: dict[str, str] | None = None):
        self.env = env or {}
        self.name, self.words, self.folders, self.first = name, words, folders, first
        self._text, self._ended, self._stays = text, ended, stays
        self._size, self._why = (rows, cols), ""
        self.fd, self.proc = -1, None
        self.sent = self._drawn = 0
        self._more = threading.Condition()
        self._keys: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        self._waiting, self._over, self._stopped = 0, False, False
        self._settled: set[str] | None = None
        self.thread = threading.Thread(target=self._run, daemon=True, name=f"mentat {name}")  # start() begins it

    # ---------- its life ----------

    def _run(self) -> None:
        why, had, watch = "", None, None
        try:
            had = sietch.repositories(self.folders)
            self._start(had)
            if self._stopped:
                return  # asked while it started
            threading.Thread(target=self._write, daemon=True).start()
            watch = threading.Thread(target=self._watch, daemon=True)
            watch.start()
            self._read()
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
            why = "" if watch or self._stopped else str(e)
        finally:
            self._keys.put(None)
            self.end()  # what it left running too, and only then its repositories are looked after
            if watch:
                watch.join(5)
            with self._more:
                self._over = True
                fd, self.fd = self.fd, -1
            if fd >= 0:
                os.close(fd)
            said = ""
            if had is not None:
                with contextlib.suppress(OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    said = sietch.settle(self.folders, had)
            self._ended(self._why or said or why)

    def _start(self, had: set) -> None:
        if why := sietch.missing() or ("" if _held else sietch.failing()):
            raise OSError(why)
        _held.append(True)
        ours, theirs = socket.socketpair()
        with ours, theirs:
            env = {**command_env(), "TERM": "xterm-256color", "COLORTERM": "truecolor", "TERM_PROGRAM": "mentat", **self.env}
            inner = [os.path.realpath(sys.executable), "-ISc", _INNER, str(theirs.fileno()), _size(*self._size).hex(), self.first, *self.words]
            argv = approvals.sandbox_argv("exec " + shlex.join(inner), self.folders, self.folders[0], env=env, scratch=True)
            if not argv or sietch.ROOM.proc is None or sietch.ROOM.proc.poll() is not None:  # never without its own list of programs
                raise OSError("The sandbox didn't start. Try a new shell. If it stays, run mentat doctor in a terminal of your own")
            if self._stopped:
                return
            sietch.tell(self.folders, had)
            self.proc = subprocess.Popen(argv, cwd=self.folders[0], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                         pass_fds=(theirs.fileno(),), start_new_session=True)
            theirs.close()
            ours.settimeout(20)
            _, more, *_ = ours.recvmsg(1, socket.CMSG_LEN(4), socket.MSG_CMSG_CLOEXEC)
            if not more:
                raise OSError((self.proc.stderr.read(300) if self.proc.stderr else b"").decode(errors="replace").strip() or "The shell didn't start and gave no reason. Try a new shell. If it stays, run mentat doctor in a terminal of your own")
            self.fd = array.array("i", more[0][2])[0]

    def _watch(self) -> None:
        """The program itself can end while something that it started still holds the terminal."""
        while self.proc and self.proc.poll() is None:
            if why := self._stays():
                self.end(why)
            time.sleep(0.2)
        self.end()

    def end(self, why: str = "") -> None:
        with self._more:
            if self._over:
                return  # the sandbox can be the next one's by now
            self._why, self._stopped = self._why or why, True
            sietch.ROOM.end()
            self._drawn = self.sent + (1 << 60)
            self._more.notify_all()

    # ---------- what goes in and out ----------

    def _read(self) -> None:
        decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        while True:
            with self._more:
                self._more.wait_for(lambda: self.sent - self._drawn < KEPT)
            select.select([self.fd], [], [])
            data = b""
            with contextlib.suppress(OSError):  # all its ends are closed
                while len(data) < 65536 and select.select([self.fd], [], [], 0.002 if data else 0)[0] and (more := os.read(self.fd, 65536)):
                    data += more
            if not data:
                return
            if text := decode(data):
                self.sent += len(text)
                self._text(text)

    def seen(self, n: int) -> None:
        with self._more:
            if self._drawn < n <= self.sent:
                self._drawn = n
                self._more.notify_all()

    def type(self, text: str) -> bool:
        data = text.encode(errors="replace")
        with self._more:
            if self._waiting + len(data) > WAITING:
                return False
            self._waiting += len(data)
        self._keys.put(data)
        return True

    def _write(self) -> None:
        """On a thread of its own: a program that doesn't read holds it up."""
        with contextlib.suppress(OSError, ValueError):
            while (data := self._keys.get()) is not None:
                with self._more:
                    self._waiting -= len(data)
                while data and self.fd >= 0:
                    if select.select([], [self.fd], [], 1)[1]:
                        data = data[os.write(self.fd, data[:1024]):]

    def resize(self, rows: int, cols: int) -> None:
        with self._more, contextlib.suppress(OSError):
            if self.fd >= 0:
                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, _size(rows, cols))

    # ---------- what is going on ----------

    @property
    def ending(self) -> bool:
        return self._stopped

    def settled(self) -> None:
        """What runs by now came with the person's settings, like ssh-agent. Only the first call counts."""
        if self._settled is None:
            self._settled = set(self._inside())

    def others(self) -> list[str]:
        """The names of what runs in the sandbox besides `words` itself, also in the background."""
        return list(dict.fromkeys(name for p, name in self._inside().items() if p not in (self._settled or ())))

    def _inside(self) -> dict[str, str]:
        names, room = {}, sietch.ROOM
        with self._more, contextlib.suppress(OSError):
            inside = os.readlink(f"/proc/{room.pid}/ns/pid") if self.fd >= 0 else ""
            own, up = {room.pid}, self._shell() if inside else 0
            while up > 1 and up not in own:  # the shell and what the sandbox started it with, whatever their names
                own.add(up)
                up = int(_parent(str(up)))
            for p in filter(str.isdigit, os.listdir("/proc") if inside else ()):
                with contextlib.suppress(OSError):
                    if int(p) not in own and os.readlink(f"/proc/{p}/ns/pid") == inside:
                        names[p] = _name(p)
        return names

    def _shell(self) -> int:
        """The process that leads the terminal."""
        return struct.unpack("i", fcntl.ioctl(self.fd, TIOCGSID, bytes(4)))[0]

    def front(self) -> int:
        """The process group that has the keyboard, 0 for none."""
        with self._more, contextlib.suppress(OSError):
            return os.tcgetpgrp(self.fd) if self.fd >= 0 else 0
        return 0

    def folder(self) -> tuple[Path, Path] | tuple[()]:
        """Where the shell is, and which of its folders that is in. () for elsewhere."""
        with self._more, contextlib.suppress(OSError):
            at = Path(f"/proc/{self._shell()}/cwd").readlink() if self.fd >= 0 else Path()
            return next(((at, top) for f in self.folders if at.is_relative_to(top := f.resolve())), ())
        return ()

    def hides(self) -> bool:
        """Whether it reads a line without showing it, as for a password."""
        with self._more, contextlib.suppress(OSError, termios.error):
            if self.fd >= 0:
                flags = termios.tcgetattr(self.fd)[3]
                return bool(flags & termios.ICANON) and not flags & termios.ECHO
        return False


class Terminal:
    """The page's part. Its messages are answered in the order in which they come, not by the host's threads."""

    KINDS = {"term_open", "term_keys", "term_size", "term_seen", "term_close", "term_ask", "term_push"}

    def __init__(self, host):
        self.host = host
        self.lock = threading.RLock()
        self.shell: Program | None = None
        self._kept: deque[str] = deque()
        self._typed = self._much = self._turn = 0
        self._left: Program | None = None  # of the project before: nothing of it is shown any more
        self._next: tuple[int, int] | None = None  # asked for while the last one still ends
        self._hides = False
        self._line = ""  # the last one that the page asked about
        self._last_shown = 0.0
        self._gits: dict[Path, tuple] = {}  # the projects with a place to push to, as they were before the shell
        self._push: tuple[str, pushing.Push, queue.SimpleQueue | None] | None = None  # what the page asks the person about, the question's own number, and where a typed push waits
        self._entered, self._keys = False, 0  # Enter was the last key, and no typed push has asked since. How often keys came
        self._looking = self._sending = False
        self._door: typedgit.Door | None = None  # where a typed `git fetch` asks

    def take(self, m: dict) -> None:
        kind = m["type"]
        with self.lock:
            now = self.shell
            if kind == "term_open":
                self._open(_number(m, "rows", 2, 500), _number(m, "cols", 2, 500))
            elif not now or m.get("turn") != self._turn:  # written for a shell or a tab before
                return
            elif now.ending:  # its keys were meant for it, not for the next one
                self._next = None if kind == "term_close" else self._next
            elif kind == "term_keys" and isinstance(m.get("text"), str) and len(m["text"]) <= TYPED:
                if (n := _number(m, "n", 1, 1 << 53)) and n > self._typed:  # the same one twice types once
                    self._typed = n
                    now.settled()
                    self._entered = m["text"][-1:] in ("\r", "\n") or self._entered and m["text"].startswith("\x1b")  # xterm's own answers
                    self._keys += not m["text"].startswith("\x1b")
                    if not now.type(m["text"]):
                        self.host.notice("term", "warn", "What runs in the terminal doesn't read what you type right now, so that was lost. Wait a moment, or open a new shell.")
            elif kind == "term_size" and (rows := _number(m, "rows", 2, 500)) and (cols := _number(m, "cols", 2, 500)):
                now.resize(rows, cols)
            elif kind == "term_seen" and (n := _number(m, "n", 1, 1 << 53)):
                now.seen(n)
            elif kind == "term_ask" and isinstance(line := m.get("line"), str) and len(line) <= 500:
                self._line = line
                self.host._jobs.submit(self._suggest, now, line)
            elif kind == "term_push" and self._gits and not self._looking:
                sends, asked = self._sending, self._withdraw(m.get("yes"))
                if sends:
                    self._note(now, "A push is under way.")
                elif m.get("yes") is None:
                    self._looking = True
                    self.host._jobs.submit(self._look, now)
                elif asked and m["yes"] == asked[0] and not asked[2]:
                    self._sending = True
                    self.host._jobs.submit(self._send, now, asked[1], self._gits.get(asked[1].at, ()))
                elif not asked and m["yes"]:
                    self._note(now, "Nothing sent: nobody waits for that question any more.")
            elif kind == "term_close":
                runs, _ = self._running()
                if runs and m.get("sure") is not True:
                    self.host.publish({"type": "term_runs", "text": runs})
                else:
                    now.end()

    def _open(self, rows: int, cols: int) -> None:
        if self.shell and self.shell.ending:
            self._next = (rows, cols)
            return
        if self.shell:
            return self.show()
        host = self.host
        why = ("Open a project first." if host.empty else "Wait for the update first." if "update" in host.engine.work else
               "mentat is ending." if host.closed else "" if rows and cols and host.shown() else "No page shows it.")
        if why:
            return host.publish({"type": "term", "on": False, "why": why})
        words, first = shell(login=detect_os() == "wsl")
        self._kept.clear()
        self._typed, self._much, self._hides, self._last_shown = 0, 0, False, time.monotonic()
        self._withdraw()
        self._entered, self._gits = False, {f: was for f in host.folders if (was := pushing.mark(f)) and sites.remotes(f)}
        self._door, env = None, {}
        with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):  # without it git works as far as the sandbox lets it
            self._door = typedgit.Door(list(host.folders), self._typed_push, self._typed_gh) if self._gits else None
        if self._door:
            env = {"MENTAT_DOOR": self._door.at, "MENTAT_GUARD": str(approvals._GUARD), "MENTAT_PYTHON": os.path.realpath(sys.executable)}
        self.shell = mine = Program("terminal", words, list(host.folders), lambda t: self._out(mine, t), lambda w: self._over(mine, w), rows, cols, first, self._alone, env)
        self.show()
        mine.thread.start()

    def _withdraw(self, yes: object = "") -> tuple | None:
        """Takes the question back, and answers a typed push that waits for it."""
        asked, self._push = self._push, None
        if asked and asked[2]:
            self._sending = yes == asked[0]
            asked[2].put(self._sending)
        return asked

    def _ask(self, push: pushing.Push | ghcard.Card, waits: queue.SimpleQueue | None = None) -> None:
        self._push = secrets.token_hex(8), push, waits
        what = {"type": "term_gh", **push.shows} if isinstance(push, ghcard.Card) else {"type": "term_push", "text": push.text, "calm": push.calm}
        self.host.publish({**what, "id": self._push[0]})

    def _typed_yes(self, what: str, group: int, waited: Callable[[], bool], look: Callable[[], pushing.Push | ghcard.Card]) -> pushing.Push | ghcard.Card:
        """The person's yes to a command that was typed (typedgit.py), ValueError without one. After it `_sending` is set. One question for each Enter, so that
        no script can ask again and again, only for what has this terminal's keyboard, and not once the person types on: the question would take the keys."""
        with self.lock:
            if self._looking or self._sending or self._push:
                raise ValueError("a push is under way or asked about" if what == "git push" else "something else is under way or asked about")
            if not self._entered or not self.shell or self.shell.ending or not group or self.shell.front() != group:
                raise ValueError(f"this isn't a {'push' if what == 'git push' else 'command'} that you just typed: type {what} by itself")
            self._entered, self._looking, keys, answer = False, True, self._keys, queue.SimpleQueue()
        push, yes, asked = None, None, False
        try:
            push = look()
        finally:
            with self.lock:
                self._looking = False
                if asked := bool(push) and keys == self._keys:
                    self._ask(push, answer)
        if not asked:
            raise ValueError(f"you typed on, so it didn't ask. Type {what} again")
        while yes is None:
            with contextlib.suppress(queue.Empty):
                yes = answer.get(timeout=0.2)
            if yes is None and not waited():
                with self.lock:
                    if self._push and self._push[2] is answer:
                        self._withdraw()
        if not yes:
            raise ValueError("not pushed" if what == "git push" else "nothing sent")
        return push

    def _typed_push(self, at: Path, group: int, waited: Callable[[], bool]) -> str:
        """`git push`, typed: the button's question."""
        if not (was := self._gits.get(at, ())):
            raise typedgit.Refused(pushing.OWN)
        try:
            push = self._typed_yes("git push", group, waited, lambda: pushing.look(at, was))
        except pushing.NoSite as e:
            raise typedgit.Refused(str(e)) from None
        said = "Not pushed: something went wrong in mentat."
        try:
            said = pushing.send(push, was)
        except ValueError as e:
            said = _why("Not pushed", e)
            raise
        finally:
            self._sending = False
            if not waited():
                self.host.notice("push", "info" if said.startswith("Pushed") else "warn", said)
        return said

    def _typed_gh(self, group: int, waited: Callable[[], bool], look: Callable[[], ghcard.Card], run: Callable[[list[str]], int]) -> int:
        """A `gh` command that changes GitHub. It runs as the card shows it, whatever the terminal says meanwhile."""
        card = self._typed_yes("it", group, waited, look)
        try:
            return run(card.words)
        finally:
            self._sending = False

    def _look(self, of: Program) -> None:
        """What a push from the project that the shell is in would send: the page asks the person."""
        try:
            top = (of.folder() or (of.folders[0].resolve(),) * 2)[1]
            at = next((f for f in of.folders if f.resolve() == top), top)
            push = pushing.look(at, self._gits.get(at, ()))
            with self.lock:
                if of is self.shell and of is not self._left:
                    self._ask(push)
        except Exception as e:  # noqa: BLE001 - the person waits for a word
            self._note(of, _why("Nothing pushed", e))
        finally:
            self._looking = False

    def _send(self, of: Program, push: pushing.Push, was: tuple) -> None:
        self._note(of, f"Pushing to {push.place}...")
        said, went = "", False
        try:
            said, went = pushing.send(push, was), True
        except Exception as e:  # noqa: BLE001 - as above
            said = _why("Not pushed", e)
        finally:
            self._sending = False
        if not self._note(of, said):
            self.host.notice("push", "info" if went else "warn", said)

    def _note(self, of: Program, text: str) -> bool:
        with self.lock:
            if here := of is self.shell and of is not self._left:
                self.host.publish({"type": "term_note", "text": text})
        return here

    def _suggest(self, of: Program, line: str) -> None:
        """What could come next, on a thread of its own: it reads files."""
        if line != self._line or of is not self.shell or of.hides() or not settings.load()["suggest"]:
            return
        rows = suggest.rows(line, *of.folder())
        with self.lock:
            if line == self._line and of is self.shell and of is not self._left:
                self.host.publish({"type": "term_rows", "line": line, "rows": rows})

    def show(self) -> None:
        """To a page that has just loaded, or asks again: the shell with its last output."""
        with self.lock:
            if (now := self.shell) and now is not self._left:
                if self._push and self._push[2]:
                    self._withdraw()  # a page that has just loaded doesn't show the question
                text = "".join(self._kept)
                if len(text) >= KEPT:
                    text = text[text.find("\n") + 1:]
                now.seen(now.sent)
                self._typed, self._turn = 0, self._turn + 1
                self.host.publish({"type": "term", "on": True, "turn": self._turn, "folder": re.sub(f"^{re.escape(str(Path.home()))}(?=/|$)", "~", str(now.folders[0])), "shell": os.path.basename(now.words[0]), "text": text, "n": now.sent, "hides": self._hides, "own": ownterminal.there(), "push": bool(self._gits)})

    def _out(self, of: Program, text: str) -> None:
        with self.lock:
            if of is not self.shell or of is self._left:
                return
            self._kept.append(text)
            self._much += len(text)
            if "\x1b]133;A" in text:  # a prompt. Without such a mark the first key says it
                of.settled()
            while self._much - len(self._kept[0]) >= KEPT:
                self._much -= len(self._kept.popleft())
            self._hides = of.hides()
            self.host.publish({"type": "term_out", "text": text, "n": of.sent, "hides": self._hides})

    def _over(self, of: Program, why: str) -> None:
        with self.lock:
            if of is self.shell:
                self.shell, again, self._next = None, self._next, None
                if self._door:
                    threading.Thread(target=self._door.close, daemon=True).start()  # it can have big copies to take away
                if again:
                    return self._open(*again)
                self.host.publish({"type": "term", "on": False, "why": "" if of is self._left else why})

    def _alone(self) -> str:
        now = time.monotonic()
        if self.host.shown():
            self._last_shown = now
        return "mentat's window was closed." if now - self._last_shown > ALONE else ""

    def _running(self) -> tuple[str, str]:
        """What closing would end, as a sentence, and how to call it after that."""
        names = now.others() if (now := self.shell) else []
        one = len(names) == 1
        return (f"{', '.join(names[:3])}{' and more' if names[3:] else ''} still {'runs' if one else 'run'} in the terminal.", "it" if one else "them") if names else ("", "")

    def busy(self) -> str:
        """Why the project can't change now, nor an update start."""
        if self._sending:
            return "A push is under way."
        runs, them = self._running()
        return f"{runs} End {them} first." if runs else ""

    def leave(self) -> None:
        """Another project is open now."""
        with self.lock:
            self._next = None
            if (now := self.shell) and now.folders != list(self.host.folders):
                self._left = now
                now.end()

    def end(self, why: str = "", wait: float = 0) -> None:
        with self.lock:  # not between a shell and its start
            now = self.shell
        if now:
            now.end(why)
            now.thread.join(wait)


def _why(what: str, e: Exception) -> str:
    return f"{what}: {e if isinstance(e, ValueError) else 'something went wrong in mentat'}."


def _number(m: dict, name: str, least: int, most: int) -> int:
    n = m.get(name)
    return n if type(n) is int and least <= n <= most else 0
