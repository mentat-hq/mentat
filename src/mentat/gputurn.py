"""llama.cpp's calls take turns with odin's other GPU jobs (docs/gpu-queue.md).

mentat takes the GPU lock itself for each call. Without it a chat and a benchmark would load two models into one GPU.
Only where the lock file exists; elsewhere this does nothing.
"""
from __future__ import annotations

import http.client
import os
import time
from collections.abc import Iterator

from . import gpuqueue


def turn(conn: http.client.HTTPConnection, call: Iterator[dict]) -> Iterator[dict]:
    """Run `call` (a streamed request) while holding the GPU lock. While another job has the GPU this yields empty
    progress, so the wait doesn't count as a silent model. Inside a job that already holds the lock it passes."""
    if not os.path.exists(gpuqueue.LOCK):
        yield from call
        return
    import fcntl  # only where there is a lock file: native Windows has no fcntl

    if gpuqueue.under_lock(os.getpid()):
        yield from call
        return
    end = time.monotonic() + (conn.timeout or 900)
    with open(gpuqueue.LOCK, "a") as lock:  # closing it gives the turn back, also when the caller stops reading
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > end:
                    raise TimeoutError("another job still has the GPU (see `mentat gpu`)") from None
                yield {"progress": {}}
                time.sleep(0.5)
                if not conn.auto_open:  # llm.abort: the person stopped waiting
                    return
        try:
            os.utime(gpuqueue.LOCK)  # gpu-wait.sh lets a job start once this is 90 s old
            yield from call
        finally:
            os.utime(gpuqueue.LOCK)
