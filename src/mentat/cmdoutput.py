"""What a running command prints, read on a thread, so that a deadline holds even when it prints nothing.

A program that the command leaves running (`npm run dev & echo started`) keeps the output open. It is read on then, unseen: a
closed one would end that program as soon as it prints."""
from __future__ import annotations

import codecs
import collections
import io
import os
import queue
import select
import struct
import subprocess
import threading
import time

try:
    import fcntl
    import termios
except ImportError:  # Windows
    fcntl = None

QUIET, MOST = 1.0, 3.0  # seconds that a command's output may stay silent after its end, and may go on in all
AHEAD = 64  # reads of up to 64 KB that may wait for mentat, then the command waits: `yes` would fill the memory


class Output:
    def __init__(self, proc: subprocess.Popen) -> None:
        self.proc = proc
        self.read = queue.Queue()  # lists of lines, one per read: a handover per line takes a minute for a long output on a busy machine
        self.lines = collections.deque()  # taken from there
        self.rest: list[str] = []  # the pieces of a line that hasn't ended yet, like a question
        self.ended = self.heard = 0.0  # when the command was seen to have ended, and when it last printed
        self.lock, self.got, self.due = threading.Lock(), 0, 0  # bytes read, and how many had been printed at the command's end
        self.seen = 0  # `got` when next() last looked
        self.unseen = False  # nothing that comes now is shown
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        text = io.IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")("replace"), True)
        try:
            fd, there = self.proc.stdout.fileno(), select.poll() if fcntl else None
            if there:
                there.register(fd, select.POLLIN)
            while True:
                while self.read.qsize() > AHEAD and not self.unseen:
                    time.sleep(0.005)
                if there:
                    there.poll()  # so that the lock is never held while nothing comes
                data = b"" if there else os.read(fd, 65536)
                with self.lock:
                    if not (data := data or there and os.read(fd, 65536)):
                        break
                    if not self.unseen:
                        self._keep(text.decode(data))
                    self.got += len(data)  # after its lines are in, since left_open() counts them then
            with self.lock:
                if not self.unseen:
                    self._keep(text.decode(b"", True))
                    self.read.put(["".join(self.rest)] if self.rest else [])
                    self.rest = []
        except (OSError, ValueError):
            pass
        self.read.put([None])

    def _keep(self, text: str) -> None:
        first, *more = text.split("\n")
        if first:
            self.rest.append(first)
        if more:
            self.read.put(["".join(self.rest) + "\n", *(line + "\n" for line in more[:-1])])
            self.rest = more[-1:] if more[-1] else []

    def next(self) -> str | None:
        """The next line, "" when there is none yet, None at the end."""
        if not self.lines:
            try:
                self.lines.extend(self.read.get(timeout=0.25))
            except queue.Empty:
                pass
        line = self.lines.popleft() if self.lines else ""
        now, got = time.monotonic(), self.got
        if line or got != self.seen:
            self.heard, self.seen = now, got
        if not self.ended and self.proc.poll() is not None:
            self.ended, self.due = now, self._printed()
        return line

    def _printed(self) -> int:
        if not fcntl:
            return self.got
        with self.lock:
            try:
                return self.got + struct.unpack("i", fcntl.ioctl(self.proc.stdout.fileno(), termios.FIONREAD, b"\0" * 4))[0]
            except (OSError, ValueError):
                return self.got

    def left_open(self) -> bool:
        """Has the command ended, while a program that it started holds the output open?"""
        now = time.monotonic()
        if not self.unseen:
            if not self.ended or self.got < self.due or now - max(self.ended, self.heard) <= QUIET and now - self.ended <= MOST:
                return False
            with self.lock:  # what was read until now is still shown: a finished command can be far ahead of mentat
                self.unseen = True
            while not self.read.empty():
                self.lines.extend(self.read.get())
        return not self.lines

    def leave(self) -> str:
        """No more lines from here on. The text of the last one, if it hasn't ended."""
        with self.lock:
            self.unseen = True
            return "".join(self.rest)

    def still_open(self) -> bool:
        self.thread.join(timeout=0.5)
        return self.thread.is_alive()
