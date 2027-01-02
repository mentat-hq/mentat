"""A saved analysis (NAME.mentat) on mentat's page: what it asks and holds, and a run of it with its charts, by the same code as `mentat run`.

Opening one reads only what is small or kept from an earlier run (run.Run's `most`). Large files and databases are read when the person presses Run, which is the
only message with `asked`. Nobody can sign in to a new database here: a run signs in only where the person already did, in a terminal."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import chartfilter, chartpage
from .erg import analysis, data, duck, fetched, record, run, runfile, snowflake, sqlfetch
from .erg.address import SNOWFLAKE, Address

SMALL = 50_000_000  # bytes of a data file that is read without a click
A_PAGE = 6  # charts, where the file names no pages
OFTEN = 0.2  # seconds between two words on how far a run is
LOOK = 20  # seconds that a look without a click may take: then it waits for Run
_runs: dict[str, tuple[threading.Event, bool]] = {}  # the newest run of each file, and whether the person asked for it. The event set, it ends
_turns: dict[str, threading.Lock] = {}  # one run of a file at a time
_phrases: list = []  # passwords of key files from mentat's variables: the first SignIns takes them out of there


def start(ui, agent, conductor, msg: dict) -> None:
    """Where the messages are read, in their order. The work is done in a thread."""
    kind, path = msg.get("type"), str(msg.get("path") or "")
    over = threading.Event()
    if kind in ("analysis_run", "analysis_stop"):
        asked, old = msg.get("asked") is True, _runs.get(path)
        if kind == "analysis_run" and old and old[1] and not asked:  # a look from another window, or after a reload, ends no run
            ui.emit({"type": "analysis_ran", "id": msg.get("id"), "waits": True})
            return
        if old:
            old[0].set()
            del _runs[path]
        if kind == "analysis_stop":
            return
        _runs[path] = over, asked
        if not asked:
            ends = threading.Timer(LOOK, over.set)
            ends.daemon = True
            ends.start()
    threading.Thread(target=message, args=(ui, agent, conductor, msg, over), daemon=True).start()


def message(ui, agent, conductor, msg: dict, over: threading.Event) -> None:
    """analysis_open {id, path}, and analysis_run {id, path, given, charts, asked}. `given`: the inputs that the person changed, as text. `charts`: those to draw."""
    kind, said = msg.get("type"), {}
    try:
        if kind == "analysis_open":
            said = opened(agent, conductor, str(msg["path"]))
        else:
            with _turns.setdefault(str(msg["path"]), threading.Lock()):
                said = {} if over.is_set() else ran(ui, agent, conductor, msg, over)
    except data.Wait:
        said = {"waits": True}
    except analysis.Bad as e:  # a box of the page has its question for a name, not its place in the file
        said = {"why": str(e).removeprefix(f"{e.at}: ") if e.at.startswith("inputs/") else str(e)}
    except (duck.DataError, runfile.ReadError, runfile.Unknown, OSError) as e:
        said = {"why": str(e)}
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said = {"why": f"This analysis couldn't run ({type(e).__name__})."}
    if over.is_set():
        said = {"stopped": True}
    if (now := _runs.get(str(msg.get("path") or ""))) and now[0] is over:
        del _runs[str(msg["path"])]
    ui.emit({"type": "analysis_opened" if kind == "analysis_open" else "analysis_ran", "id": msg.get("id"), **said})


def _finder(agent, conductor, path: str):
    """Where a data file beside the analysis is, if mentat may read it without a question: a link can lead anywhere."""
    def find(name: str) -> Path:
        try:
            return chartpage._file(agent, conductor, str(Path(path).parent / name))
        except PermissionError as e:
            raise duck.DataError(str(e)) from None
    return find


def opened(agent, conductor, path: str) -> dict:
    """What the file is, without its data. `missing`: a data file that isn't there."""
    file, missing, find = chartpage._file(agent, conductor, path), "", _finder(agent, conductor, path)
    f, files = analysis.read(file), [file]
    for name in dict.fromkeys(t["from"]["file"] for t in f["tables"].values() if "file" in t["from"]):
        try:
            files.append(find(name))
        except duck.DataError:
            missing = missing or name
    values, names = run.filled_in(f), list(f["charts"])
    pages = [{"title": p["title"], "rows": p["rows"]} for p in f.get("pages", [])] or [{"title": str(i // A_PAGE + 1), "rows": [names[k:k + 2] for k in range(i, min(i + A_PAGE, len(names)), 2)]} for i in range(0, len(names), A_PAGE)]
    return {"name": f["name"], "pages": pages, "charts": {n: c["title"] for n, c in f["charts"].items()}, "left_out": f.get("left_out", []), "open": f.get("open", []), "missing": missing,
            "stamp": " ".join(f"{s.st_mtime_ns} {s.st_size} {s.st_ino}" for s in (x.stat() for x in files)),
            "inputs": [{"name": i["name"], "ask": i["ask"], "type": i["type"], "value": _typed(i, values[i["name"]]), "choices": [*([i["empty"]] if "empty" in i else []), *map(str, i["choices"])] if "choices" in i else []} for i in f.get("inputs", [])]}


def _typed(i: dict, v: object) -> str:
    """An input's value as it stands in its box."""
    return i["empty"] if v is None else ", ".join(v) if isinstance(v, list) else str(v)


def _kept_login(address: Address):
    """Who read this database before, from what mentat keeps on this computer. It asks no server and no password store."""
    who = runfile._kept().get(address.name)
    if not who or not (who.get("user") or who.get("account")):
        raise data.Wait
    return snowflake.Login(**who) if address.kind == SNOWFLAKE else sqlfetch.Login(**who)


def _signs(path: Path, f: dict, say) -> runfile.SignIns:
    """As in a scheduled `mentat run`: nobody can be asked anything."""
    who = runfile.SignIns(path, f, {}, False, say)
    _phrases.extend(who.phrases)
    who.phrases = list(_phrases)
    who.window = True
    return who


def ran(ui, agent, conductor, msg: dict, over: threading.Event) -> dict:
    path, asked, home, began = str(msg["path"]), msg.get("asked") is True, agent.ws._data_copies(), record.now()
    file, last = chartpage._file(agent, conductor, path), [0.0]
    f = analysis.read(file)

    def far(big: str, line: str) -> None:
        if not over.is_set() and time.monotonic() - last[0] >= OFTEN:
            last[0] = time.monotonic()
            ui.emit({"type": "analysis_far", "path": path, "big": big, "line": line})

    def rows(n: int, of: int | None) -> None:
        unit, by = ("million ", 1e6) if (of or n) >= 1e6 else ("", 1)
        some = lambda x: f"{x / by:,.1f}".removesuffix(".0") if unit else f"{x:,}"
        far(f"{min(99, 100 * n // of)}%" if of else f"{some(n)} {unit}".strip(), f"{some(n)} of {some(of)} {unit}rows" if of else "rows so far")
    given = msg.get("given") if isinstance(msg.get("given"), dict) else {}
    none = {i["name"]: i["empty"] for i in f.get("inputs", []) if "empty" in i}
    given = {k: none[k] if k in none and not str(v).strip() else v for k, v in given.items()}
    given = runfile._inputs(f, [f"{k}={v}" for k, v in given.items() if isinstance(v, str)])
    charts = [n for n in msg.get("charts") or [] if n in f["charts"]]
    who = _signs(file, f, lambda text: far("", text))
    ways = fetched.Ways(who.sign_in, None, lambda text: far("", text) if "rows" not in text else None, asked, who.signed, who.accept, who.connected, who.asking, far=rows) if asked else fetched.Ways(_kept_login)
    out, why, started = None, "", True
    try:
        out = run.Run(file.parent, home, over.is_set, lambda text: far("", text), ways, _finder(agent, conductor, path), None if asked else SMALL).go(f, given, None if asked else charts)
    except runfile.Unknown:
        why = f"mentat has never signed in to {who.now}. If you trust that server, run `mentat run {file.name}` in a terminal once. Then it runs here too."
    except (duck.DataError, runfile.ReadError, OSError) as e:
        why = str(e)
    except analysis.Bad:  # nothing could start, as with a wrong input
        started = False
        raise
    finally:
        if started and asked and not agent.ws.ghost:
            waits = {n: d | ({"waits": True} if n in ways.waits else {}) for n, d in who.read.items()}
            _recorded(file, f, began, out, "It was stopped." if over.is_set() else why, given, waits)
    if out is None:
        return {"why": why}
    sources = _sources(f, out)
    drawn, wrong = {}, {n: out.wrong[f"charts/{n}"] for n in charts if f"charts/{n}" in out.wrong}
    for n in charts:
        if n in out.charts and not over.is_set():
            try:
                with chartpage.ONE:
                    drawn[n] = _painted(f, n, out, home, over, " and ".join(sources))
            except duck.DataError as e:
                wrong[n] = str(e)
    used = [out.tables[t] for t in dict.fromkeys(f["charts"][n]["table"] for n in drawn)]
    return {"charts": drawn, "wrong": wrong, "titles": out.titles, "values": {i["name"]: _typed(i, out.values[i["name"]]) for i in f.get("inputs", [])}, "said": [f"{n}: {s}" for n, some in out.said.items() for s in some],
            "from": " and ".join(sources), "rows": used[0].rows if len(used) == 1 else None, "read": min([t for t in sources.values() if t], default=time.time())}


def _sources(f: dict, out: run.Result) -> dict:
    """The files and databases that were read, and when."""
    return {t["from"].get("file") or _database(t["from"]["database"]): out.tables[n].read for n, t in f["tables"].items() if "table" not in t["from"] and n in out.tables}


def _recorded(file: Path, f: dict, began, out, why: str, given: dict, databases: dict) -> None:
    try:
        record.write(file, f, began, out=out, why=why, asked=given, databases=databases)
    except OSError:
        pass  # the result is worth more


def _database(name: str) -> str:
    kind, host, which = name.split("/", 2)
    return f"{which} on {'Snowflake' if kind == SNOWFLAKE else host}"


def _painted(f: dict, n: str, out: run.Result, home: Path | None, over: threading.Event, source: str) -> dict:
    """The numbers of one chart, as for a chart of an answer. What the page can't draw comes as the terminal's text."""
    what, table, found = out.what[n], out.tables[f["charts"][n]["table"]], out.charts[n]
    limits = [s for s in found.more if s.startswith(("Limits of ", "Spec limits of "))]
    if what.get("chart") not in chartpage.DRAWS:
        return {"title": found.head, "text": found.text()}
    said = (chartfilter._numbers if what.get("split") else lambda p, w, t, h, s, per: chartpage.numbers(p, w, h, s, per, table=t))(table.files[0], what, table, home, over.is_set, None)
    said["about"] = " ".join([said.get("about", ""), *limits]).strip()
    if said.get("inside"):
        said["inside"]["file"] = source
    return json.loads(json.dumps(said, default=str))
