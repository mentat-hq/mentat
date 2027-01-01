"""Many charts of one file at once: what they all ask at the same moment goes to one DuckDB, for each start of it costs more than most questions."""
from __future__ import annotations

import contextvars
import threading
from collections.abc import Callable
from pathlib import Path

from . import duck

ROOM = 1_000_000  # bytes of questions for one start, as Linux takes about 2 MB
MARK = "mentat mark"  # a table with this column ends the answers to one question


def run(jobs: list[Callable[[], object]], stopped: Callable[[], bool] = lambda: False) -> list:
    """What each job returns, or the DataError that ended it. Their duck.query() calls wait for each other."""
    done: list = [None] * len(jobs)
    change, left = threading.Condition(), len(jobs)
    waiting: dict[int, tuple[list[str], list[Path]]] = {}
    answers: dict[int, object] = {}
    broken: list[BaseException] = []  # this run is over: whoever still asks is told so

    def one(n: int, job: Callable[[], object]) -> None:
        nonlocal left

        def ask(sql: str | list[str], files: list[Path]) -> list[list[dict]]:
            with change:
                waiting[n] = [sql] if isinstance(sql, str) else list(sql), files
                change.notify_all()
                change.wait_for(lambda: n in answers or broken)
                if broken:
                    raise duck.DataError("the run has ended")
                got = answers.pop(n)
            if isinstance(got, Exception):
                raise got
            return got
        duck.INSTEAD.set(ask)
        try:
            done[n] = job()
        except BaseException as e:  # noqa: BLE001 - told to the caller
            done[n] = e
        finally:
            with change:
                left -= 1
                change.notify_all()
    for n, job in enumerate(jobs):
        threading.Thread(target=contextvars.Context().run, args=(one, n, job), daemon=True).start()
    try:
        while True:
            with change:
                change.wait_for(lambda: len(waiting) == left)
                if not left:
                    break
                asked = dict(waiting)
                waiting.clear()
            for some in _parts(asked):
                got = _answered(some, stopped)
                with change:
                    answers.update(got)
                    change.notify_all()
    except BaseException as e:
        with change:
            broken.append(e)
            change.notify_all()
        raise
    if odd := next((d for d in done if isinstance(d, BaseException) and not isinstance(d, duck.DataError)), None):
        raise odd
    if stopped():
        raise duck.DataError("stopped")
    return done


def _parts(asked: dict) -> list[dict]:
    parts, size = [{}], 0
    for n, (sql, files) in asked.items():
        its = sum(len(s.encode()) for s in sql)
        if parts[-1] and size + its > ROOM:
            parts.append({})
            size = 0
        parts[-1][n] = sql, files
        size += its
    return parts


def _answered(asked: dict, stopped: Callable[[], bool]) -> dict[int, object]:
    """One that fails ends the whole run, so then each is asked by itself."""
    files = list(dict.fromkeys(f for _, its in asked.values() for f in its))
    try:
        tables = duck.query([part for sql, _ in asked.values() for part in (*sql, f"SELECT 1 AS {duck.name(MARK)};")], files, stopped=stopped)
    except duck.DataError as e:
        if stopped() or len(asked) == 1:
            return dict.fromkeys(asked, e)
        return {n: got for n, one in asked.items() for got in _answered({n: one}, stopped).values()}
    answers, its = [], []
    for table in tables:
        if table and MARK in table[0]:
            answers.append(its)
            its = []
        else:
            its.append(table)
    return dict(zip(asked, answers))
