"""A data file as a table on mentat's page: what stands over its columns, and its cells some rows at a time. Only what is in view is ever read, so 15 million
rows open as fast as a hundred. One DuckDB stays open on the file that was looked at last, and ends when nobody has scrolled for a while."""
from __future__ import annotations

import threading
from pathlib import Path

from . import chartpage, tablebars
from .erg import data, duck

ROWS, COLUMNS, BARRED = 1000, 200, 24  # of one answer, at most
LONG = 200  # letters of a cell
IDLE = 180  # seconds


def _stamp(path: Path) -> str:
    return " ".join(map(str, chartpage.stamp(path)))  # as text: the page rounds a number that long


class Shown:
    """The file that the page looks at."""
    def __init__(self, path: Path, home: Path | None):
        self.stamp = _stamp(path)
        self.table = data.table(path, home)
        self.path, self.names = path, list(self.table.columns)
        self.cells: duck.Kept | None = None
        self.counts: duck.Kept | None = None  # of its own: counting 15 million rows takes seconds, and rows never wait for that
        self.bars: dict[int, dict | None] = {}
        self.over = False  # another file, or another version of it, is looked at

    def _kept(self, one: duck.Kept | None) -> duck.Kept:
        if self.over:
            raise duck.DataError("Another table was opened.")
        if one and not one.ended():
            return one
        if one:
            one.close()
        mended = [f"raw{i}" for i in range(len(self.table.mended))]
        return duck.Kept(self.table.files, [f"CREATE TEMP VIEW t({','.join([*(f'c{i}' for i in range(len(self.names))), 'n', *mended])}) AS SELECT * FROM {self.table.as_is};"])

    def barred(self, columns: list[int]) -> dict[int, dict | None]:
        new = {i: self.table.columns[self.names[i]] for i in columns if i not in self.bars}
        if new:
            one = self.counts = self._kept(self.counts)
            if self.over:  # meanwhile
                one.close()
            self.bars |= tablebars.bars(one.ask, new, self.table.rows)
        return {i: self.bars[i] for i in columns}

    def part(self, first: int, last: int, columns: list[int]) -> dict:
        """The rows from `first` up to `last`, from 0, each a list of cells as text. `void`: what the file has in a cell that counts as empty, such as -999, as [row, place, text]."""
        self.cells = self._kept(self.cells)
        raw = {self.names.index(c): i for i, c in enumerate(self.table.mended)}
        cell = lambda c: f"left({c}::VARCHAR,{LONG})"
        void = [cell(f"CASE WHEN c{i} IS NULL THEN raw{raw[i]} END") if i in raw else "NULL" for i in columns]
        rows = self.cells.ask(f"SELECT [{','.join(cell(f'c{i}') for i in columns)}] v" + (f",[{','.join(void)}] w" if raw.keys() & {*columns} else "")
                              + f" FROM t WHERE n BETWEEN {first} AND {last - 1} ORDER BY n")[0]
        return {"rows": [r["v"] for r in rows], "void": [[i, k, x] for i, r in enumerate(rows) for k, x in enumerate(r.get("w") or []) if x is not None]}

    def close(self) -> None:
        for one in (self.cells, self.counts):
            if one:
                one.close()
        self.cells = self.counts = None


_shown: Shown | None = None
_one, _bars = threading.Lock(), threading.Lock()
_idle: threading.Timer | None = None


def _rest() -> None:
    with _one:
        if _shown:
            _shown.close()


def start(ui, agent, conductor, msg: dict) -> None:
    threading.Thread(target=message, args=(ui, agent, conductor, msg), daemon=True).start()


def message(ui, agent, conductor, msg: dict) -> None:
    """The page's table_open {id, path, was} and table_rows {id, path, was, from, to, columns}. `was`: the stamp of the version it shows. Of another one it gets no rows but `changed`.
    And table_bars {id, path, was, columns}."""
    kind = msg.get("type")
    said: dict = {}
    try:
        said = {"table_open": _opened, "table_bars": _barred}.get(kind, _rows)(agent, conductor, msg)
    except (duck.DataError, PermissionError) as e:
        said["why"] = str(e)
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said["why"] = f"This table couldn't be read ({type(e).__name__})."
    ui.emit({**({"type": "table_shown"} if kind == "table_open" else {"type": "table_counts"} if kind == "table_bars" else {"type": "table_part"}), "id": msg.get("id"), **said})


def _look(path: Path, home: Path | None) -> Shown:
    """Under the lock."""
    global _shown, _idle
    if not _shown or _shown.path != path or _shown.stamp != _stamp(path):
        if _shown:
            _shown.over = True
            _shown.close()
        _shown = None
        _shown = Shown(path, home)
    if _idle:
        _idle.cancel()
    _idle = threading.Timer(IDLE, _rest)
    _idle.daemon = True
    _idle.start()
    return _shown


def _opened(agent, conductor, msg: dict) -> dict:
    path, home = chartpage._file(agent, conductor, str(msg.get("path") or "")), agent.ws._data_copies()
    if msg.get("was") == _stamp(path):
        return {"same": True}
    with chartpage.ONE:  # the first look at a file reads all of it
        data.table(path, home)
    with _one:
        now = _look(path, home)
    kind = {"number": "number", "time": "time"}
    return {"stamp": now.stamp, "rows": now.table.rows, "notes": now.table.notes,
            "columns": [{"name": name, "kind": kind.get(c.kind, "words"), "low": c.low, "high": c.high, "different": c.different, "empty": c.empty, "listed": c.values is not None} for name, c in now.table.columns.items()]}


def _rows(agent, conductor, msg: dict) -> dict:
    path = chartpage._file(agent, conductor, str(msg.get("path") or ""))
    first, last, columns = msg.get("from"), msg.get("to"), msg.get("columns")
    if type(first) is not int or type(last) is not int or not 0 <= first < last <= first + ROWS or not isinstance(columns, list) or not 0 < len(columns) <= COLUMNS:
        raise duck.DataError("These rows can't be read.")
    if msg.get("was") != _stamp(path):
        return {"changed": True}
    with _one:
        now = _look(path, agent.ws._data_copies())
        if msg.get("was") != now.stamp:
            return {"changed": True}
        if not all(type(c) is int and 0 <= c < len(now.names) for c in columns):
            raise duck.DataError("These columns aren't there.")
        return now.part(first, last, columns)


def _barred(agent, conductor, msg: dict) -> dict:
    path, columns = chartpage._file(agent, conductor, str(msg.get("path") or "")), msg.get("columns")
    if msg.get("was") != _stamp(path):
        return {"changed": True}
    with _bars:  # one after the other, and beside the rows
        with _one:
            now = _look(path, agent.ws._data_copies())
        if msg["was"] != now.stamp:
            return {"changed": True}
        if not isinstance(columns, list) or not 0 < len(columns) <= BARRED or not all(type(c) is int and 0 <= c < len(now.names) for c in columns):
            raise duck.DataError("These columns aren't there.")
        return {"bars": [[i, b] for i, b in now.barred(columns).items()]}
