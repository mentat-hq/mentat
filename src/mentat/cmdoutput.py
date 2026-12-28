"""What a running command prints, read on a thread, so that a deadline holds even when it prints nothing.

A program that the command leaves running (`npm run dev & echo started`) keeps the output open. It is read on then, unseen: a
closed one would end that program as soon as it prints."""
from __future__ import annotations

import codecs
import fcntl
import io
import os
import queue
import select
import struct
import subprocess
import termios
import threading
import time

QUIET, MOST = 1.0, 3.0  # seconds that a command's output may stay silent after its end, and may go on in all


class Output:
    def __init__(self, proc: subprocess.Popen) -> None:
        self.proc, self.lines = proc, queue.Queue()
        self.seen = ""
        self.rest = ""  # a line that hasn't ended yet, like a question
        self.ended = self.heard = 0.0  # when the command was seen to have ended, and when it last printed
        self.unseen = False
        self.lock, self.got, self.due = threading.Lock(), 0, 0  # bytes read, and how many had been printed at the command's end
        self.last: int | None = None  # so many lines still to show
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        text = io.IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")("replace"), True)
        try:
            fd, there = self.proc.stdout.fileno(), select.poll()
            there.register(fd, select.POLLIN)
            while True:
                there.poll()  # so that the lock is never held while nothing comes
                with self.lock:
                    if not (data := os.read(fd, 65536)):
                        break
                    if self.unseen:
                        self.rest = ""
                        continue
                    *whole, self.rest = (self.rest + text.decode(data)).split("\n")
                    for line in whole:
                        self.lines.put(line + "\n")
                    self.got += len(data)  # after its lines are in, since left_open() counts them then
            if last := self.rest + text.decode(b"", True):
                self.rest = ""
                self.lines.put(last)
        except (OSError, ValueError):
            pass
        self.lines.put(None)

    def next(self) -> str | None:
        """The next line, "" when there is none yet, None at the end."""
        try:
            line = self.lines.get(timeout=0.25)
        except queue.Empty:
            line = ""
        now, rest = time.monotonic(), self.rest
        if line or rest != self.seen:
            self.heard, self.seen = now, rest
        if not self.ended and self.proc.poll() is not None:
            self.ended, self.due = now, self._printed()
        return line

    def _printed(self) -> int:
        with self.lock:
            try:
                return self.got + struct.unpack("i", fcntl.ioctl(self.proc.stdout.fileno(), termios.FIONREAD, b"\0" * 4))[0]
            except (OSError, ValueError):
                return self.got

    def left_open(self) -> bool:
        """Has the command ended, while a program that it started holds the output open?"""
        now = time.monotonic()
        if not self.ended or self.got < self.due or now - max(self.ended, self.heard) <= QUIET and now - self.ended <= MOST:
            return False
        if self.last is None:  # what was read until now is still shown: a finished command can be far ahead of mentat
            self.last = self.lines.qsize()
        self.last -= 1
        return self.last < 0

    def leave(self) -> str:
        """No more lines from here on. The text of the last one, if it hasn't ended."""
        self.unseen, rest = True, self.rest
        return rest

    def still_open(self) -> bool:
        self.thread.join(timeout=0.5)
        return self.thread.is_alive()
