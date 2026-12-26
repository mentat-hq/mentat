"""llama.cpp's calls take turns with the computer's other GPU jobs (docs/gpu-queue.md).

mentat takes the GPU lock itself for each call. Without it a chat and a benchmark would load two models into one GPU.
Only where the lock file exists; elsewhere this does nothing.
"""
from __future__ import annotations

import contextlib
import http.client
import os
import threading
import time
from collections.abc import Iterator
from typing import IO

from . import gpuqueue, hardware


def turn(conn: http.client.HTTPConnection, call: Iterator[dict]) -> Iterator[dict]:
    """Run `call` (a streamed request) while holding the GPU lock. While another job has the GPU this yields empty
    progress, so the wait doesn't count as a silent model. Inside a job that already holds the lock it passes."""
    if not os.path.exists(gpuqueue.LOCK):
        yield from call
        return
    if gpuqueue.under_lock(os.getpid()):
        yield from call
        return
    end = time.monotonic() + (conn.timeout or 900)
    while not _enter():
        if time.monotonic() > end:
            raise TimeoutError("another job still has the GPU (see `mentat gpu`)")
        yield {"progress": {}}
        time.sleep(0.5)
        if not conn.auto_open:  # llm.abort: the person stopped waiting
            return
    try:
        yield from call
    finally:  # also when the caller stops reading
        _leave()


_mine: list[IO] = []  # the lock file, open once and listed for each call of this mentat that uses it now
_guard = threading.Lock()


def _enter() -> bool:
    """Take the lock, or join in while another call of this mentat holds it: with a second slot the conductor's call runs
    beside the worker's."""
    import fcntl  # only where there is a lock file: native Windows has no fcntl

    with _guard:
        if _mine:
            if hardware.conductor_ctx():
                _mine.append(_mine[0])
            return bool(hardware.conductor_ctx())
        lock = open(gpuqueue.LOCK, "a")  # noqa: SIM115 - _leave closes it, which gives the turn back
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException as e:
            lock.close()
            if isinstance(e, BlockingIOError):
                return False
            raise
        _mine.append(lock)
        _stamp()
    return True


def _leave() -> None:
    with _guard:
        lock = _mine.pop()
        _stamp()
        if not _mine:
            lock.close()


def _stamp() -> None:
    with contextlib.suppress(OSError):  # the file can be gone; the lock must be given back all the same
        os.utime(gpuqueue.LOCK)  # gpu-wait.sh lets a job start once this is 90 s old
