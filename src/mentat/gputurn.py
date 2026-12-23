"""llama.cpp's calls take turns with odin's other GPU jobs (docs/gpu-queue.md).

Ollama's calls pass a gate that holds them while a job has the GPU lock. llama-server has no gate in front of it, so
mentat takes the lock itself for each call. Without it a chat and a benchmark would load two models into one GPU. Only
where the lock file exists; elsewhere this does nothing.
"""
from __future__ import annotations

import contextlib
import http.client
import os
import subprocess
import time
from collections.abc import Iterator

from . import gpuqueue, llamacpp


def _free_ollama(model: str) -> None:
    """Our model isn't in memory and Ollama's may still be, idle: we hold the lock. It loads again when next asked."""
    with contextlib.suppress(OSError, ValueError, subprocess.TimeoutExpired):
        if any(m["name"] == model and m["loaded"] for m in llamacpp.models()):
            return
        out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines()[1:]:
            subprocess.run(["ollama", "stop", line.split()[0]], capture_output=True, timeout=30)


def turn(conn: http.client.HTTPConnection, model: str, call: Iterator[dict]) -> Iterator[dict]:
    """Run `call` (a streamed request) while holding the GPU lock. While another job has the GPU this yields empty
    progress, so the wait doesn't count as a silent model. Inside a job that already holds the lock it passes."""
    if not os.path.exists(gpuqueue.LOCK):
        yield from call
        return
    import fcntl  # both only where there is a lock file: native Windows has no fcntl

    from . import gpugate
    if gpugate.under_lock(os.getpid()):
        _free_ollama(model)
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
            _free_ollama(model)
            yield from call
        finally:
            os.utime(gpuqueue.LOCK)
