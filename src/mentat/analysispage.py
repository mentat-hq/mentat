"""A saved analysis (NAME.mentat) on mentat's page: what it asks and holds, and a run of it with its charts, by the same code as `mentat run`.

Opening one reads only what is small or kept from an earlier run (run.Run's `most`). Large files and databases are read when the person presses Run, which is the
only message with `asked`. Before a query goes to a database, the page shows it with the server and who signs in, and the person says yes to it once
(`_form`). Only the click there, the message's `sign`, opens Snowflake's page. The first sign-in to a SQL Server still takes a terminal."""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

from . import chartfilter, chartpage, starter
from .erg import analysis, data, duck, fetched, pick, record, run, runfile, script, snowflake, sqlfetch
from .erg.address import SNOWFLAKE, Address

SMALL = 50_000_000  # bytes of a data file that is read without a click
A_PAGE = 6  # charts, where the file names no pages
LINES, LETTERS = 5_000, 200_000  # of a script that the page can show
OFTEN = 0.2  # seconds between two words on how far a run is
LOOK = 20  # seconds that a look without a click may take: then it waits for Run
_runs: dict[str, tuple[threading.Event, bool]] = {}  # the newest run of each file, and whether the person asked for it. The event set, it ends
_turns: dict[str, threading.Lock] = {}  # one run of a file at a time
_shown: dict[str, tuple[str, str, str, bool]] = {}  # the forms that wait for a yes, by their mark: the file, the database, SignIns.mark and whether it signs in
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
    """analysis_open {id, path}, and analysis_run {id, path, given, picks, charts, asked, look, sign}. `given`: the inputs that the person changed, as text. `picks`: the rows they want of each query
    (erg/pick.py). `charts`: those to draw. `look`: only which columns the queries have. `sign`: a list of SignIns.yes, and for a script its `mark`, the key of the text that was shown."""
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
            return chartpage._file(agent, conductor, str(Path(path).parent / name), folders=True)
        except PermissionError as e:
            raise duck.DataError(str(e)) from None
    return find


def opened(agent, conductor, path: str) -> dict:
    """What the file is, without its data. `missing`: a data file that isn't there."""
    file, missing = chartpage._file(agent, conductor, path), ""
    f, files = analysis.read(file), [file]
    for name in dict.fromkeys(n for t in f["tables"].values() for n in (t["from"].get("file"), t["from"].get("script"), *t["from"].get("reads", [])) if n):
        try:
            files.append(chartpage._file(agent, conductor, str(Path(path).parent / name), folders=True))
        except PermissionError:
            pass  # it is there: a run says why mentat doesn't read it
        except duck.DataError:
            missing = missing or name
    empty = {n: [] for n in _untyped(f)}
    values, names = run.filled_in({**f, "inputs": [i for i in f.get("inputs", []) if i["name"] not in empty]}) | empty, list(f["charts"])
    pages = [{"title": p["title"], "rows": p["rows"]} for p in f.get("pages", [])] or [{"title": str(i // A_PAGE + 1), "rows": [names[k:k + 2] for k in range(i, min(i + A_PAGE, len(names)), 2)]} for i in range(0, len(names), A_PAGE)]
    who = _signs(file, f, lambda text: None, None)
    return {"name": f["name"], "pages": pages, "forms": [_form(who, f, file, n, agent.ws._data_copies(), _terminal(n, file) if n not in who.kept and not n.startswith(f"{SNOWFLAKE}/") else "")["sign"] for n in who.asks], "charts": {n: c["title"] for n, c in f["charts"].items()}, "left_out": f.get("left_out", []), "open": f.get("open", []), "missing": missing,
            "stamp": " ".join(f"{s.st_mtime_ns} {s.st_size} {s.st_ino}" for s in (x.stat() for x in files)),
            "inputs": [{"name": i["name"], "ask": i["ask"], "type": i["type"], "value": _typed(i, values[i["name"]]), "choices": [*([i["empty"]] if "empty" in i else []), *map(str, i["choices"])] if "choices" in i else []} for i in f.get("inputs", [])]}


def _untyped(f: dict) -> list[str]:
    """The lists that the file leaves for the person to fill in."""
    return [i["name"] for i in f.get("inputs", []) if i["type"] == "list" and not i["start"]]


def _typed(i: dict, v: object) -> str:
    """An input's value as it stands in its box."""
    return i["empty"] if v is None else ", ".join(v) if isinstance(v, list) else str(v)


def _kept_login(address: Address):
    """Who read this database before, from what mentat keeps on this computer. It asks no server and no password store."""
    who = runfile._kept().get(address.name)
    if not who or not (who.get("user") or who.get("account")):
        raise data.Wait
    return snowflake.Login(**who) if address.kind == SNOWFLAKE else sqlfetch.Login(**who)


def _signs(path: Path, f: dict, say, yes: object) -> runfile.SignIns:
    """As in a scheduled `mentat run`: nobody is asked anything on the way. `yes`: what the person just clicked, each with the mark of a form that was shown."""
    who = runfile.SignIns(path, f, {}, False, say)
    _phrases.extend(who.phrases)
    who.phrases = list(_phrases)
    who.window = True
    for one in yes if isinstance(yes, list) else []:
        at, name, mark, signs = _shown.get(one.get("mark"), ("", "", "", False)) if isinstance(one, dict) and isinstance(one.get("mark"), str) else ("", "", "", False)
        if at == str(path) and name in who.asks and who.mark(name) == mark:
            who.yes[name] = {k: one[k] for k in ("way", "user", "key_file") if isinstance(one.get(k), str)} if signs else {}
    return who


def _page(who: runfile.SignIns):
    """Opens Snowflake's page to sign in, once for each database, and only if its button was just pressed."""
    opened = set()

    def page(url: str) -> None:
        if who.yes.get(who.now, {}).get("way") != "person" or who.now in opened:
            raise snowflake.PageNeeded(f"Snowflake wants you to sign in to {who.now}.")
        opened.add(who.now)
        who.paged = who.now
        try:
            starter.open_link(url)
        except (ValueError, OSError):  # its advice is to copy a link that isn't on the page
            raise ValueError("no browser opens here. A key file works, and so does `mentat run` in a terminal") from None
    return page


_BLANK = {"\u034f", "\u115f", "\u1160", "\u2800", "\u3164", "\uffa0", *map(chr, range(0xFE00, 0xFE10)), *map(chr, range(0xE0100, 0xE01F0))}  # they count as printable and show nothing


def _plain(line: str) -> str:
    """Without signs that hide or turn around what stands there, and without room that pushes it out of sight."""
    said = "".join(c if c.isprintable() and c not in _BLANK else " " for c in line)
    words = " ".join(said.split())
    return words and " " * min(len(said) - len(said.lstrip()), 24) + words


def _query(f: dict, n: str, home: Path | None) -> dict:
    """What is known of one query before it goes out. `whole`: the word that keeps a filter from going around it. `columns`: none before somebody signed in. Each has its name there, what it is,
    the name that a filter takes for it, whether the file needs it, and the values that a run saw which didn't filter it, with when that was."""
    t = f["tables"][n]
    text, expect = "\n".join(t["from"]["sql"]), t["expect"]
    seen = fetched.known(home, t["from"]["database"], text)
    mine = {pick.source(e.get("column", c), seen.get("columns", {})): (c, e["kind"]) for c, e in expect.items()}
    return {"table": n, "whole": fetched.whole(t["from"]["database"], text),
            "columns": [{"name": c, "kind": mine.get(c, ("", kind))[1], "as": mine.get(c, (c,))[0], "needed": c in mine, "values": seen["values"].get(c)} for c, kind in seen.get("columns", {}).items()]}


def _form(who: runfile.SignIns, f: dict, file: Path, name: str, home: Path | None, why: str = "", over: bool = False) -> dict:
    """What the person sees before a query goes to a database. `over`: nobody is signed in there, or not any more. Its `mark` counts for one run."""
    kind, server, database = name.split("/", 2)
    sql = {n: [line for raw in text.splitlines() if (line := _plain(raw))] for n, text in who.sql[name].items()}
    kept, yes, mark = who.kept.get(name, {}), who.yes.get(name, {}), secrets.token_hex(16)
    signs = over or not kept
    _shown[mark] = str(file), name, who.mark(name), signs
    for old in [*_shown][:-100]:
        _shown.pop(old, None)
    return {"sign": {"database": name, "mark": mark, "server": f"{server}.snowflakecomputing.com" if kind == SNOWFLAKE else server, "holds": database, "file": file.name,
                     "sql": [{"name": n if len(sql) > 1 else "", "lines": lines, **_query(f, n, home)} for n, lines in sql.items()], "commands": kind == SNOWFLAKE, "signs": signs,
                     "user": yes.get("user") or kept.get("user") or kept.get("account") or "", "key_file": yes.get("key_file") or kept.get("key_file") or "", "why": why}}


def _script(s: script.Script, file: Path) -> dict:
    """What the person sees before a script runs for the first time: all of the text that would run. Signs that hide or turn a part of it stand there by their number."""
    plain = lambda line: "".join(c if c == "\t" or c.isprintable() and c not in _BLANK else f"<U+{ord(c):04X}>" for c in line)
    cells = s.cells()
    if sum(len(code) for _, code in cells) > LETTERS or sum(code.count("\n") for _, code in cells) > LINES:
        return {"why": f"{plain(s.name)} is too long to show here. Look at it in an editor, then run `mentat run {file.name}` in a terminal once. Then it runs here too."}
    return {"script": {"name": plain(s.name), "reads": [*map(plain, s.reads), *(f"table {n}" for n in s.tables)], "mark": s.key,
                       "code": [{"name": name.capitalize() if s.name.endswith(".ipynb") else "", "lines": [*map(plain, code.removesuffix("\n").split("\n"))]} for name, code in cells]}}


def _unseen(who: runfile.SignIns) -> str:
    """The first database that needs the person before anything is asked."""
    return next((n for n in who.asks if (snow := n.startswith(f"{SNOWFLAKE}/")) and n not in who.kept and not who.yes.get(n, {}).get("way") or (snow or n in who.kept) and not who.agreed(n)), "")


def _lacks(who: runfile.SignIns, ways: fetched.Ways, f: dict, file: Path, home: Path | None, why: str, out: run.Result | None) -> dict:
    """The form again, if a sign-in to Snowflake is what the run lacked."""
    for name in (n for n, yes in who.yes.items() if yes.get("way") and n in who.read and not who.read[n].get("connected")):
        tables = [f"tables/{n}" for n in who.sql[name]]
        if said := next((out.wrong[t].removeprefix(f"{t}: ") for t in tables if out and t in out.wrong), why):
            return _form(who, f, file, name, home, said, True)
    return next((_form(who, f, file, n, home, "", True) for n in sorted(ways.waits) if n.startswith(f"{SNOWFLAKE}/") and who.read.get(n, {}).get("sign_in") != "key file"), {})


def _new(ui, who: runfile.SignIns, told: dict[str, str]):
    """Says at once who just signed in, also if the run ends right after: on Snowflake's page it can be somebody else than the person thought, and it stays."""
    def connected(address: Address, login, account: str) -> None:
        who.connected(address, login, account)
        if who.yes.get(address.name, {}).get("way") and address.name not in told:
            told[address.name] = f"Signed in to {_database(address.name)} as {login.user or account}"
            ui.emit({"type": "analysis_far", "path": "", "signed": told[address.name]})
    return connected


def _terminal(name: str, file: Path) -> str:
    return f"mentat has never signed in to {name}. If you trust that server, run `mentat run {file.name}` in a terminal once. Then it runs here too."


def ran(ui, agent, conductor, msg: dict, over: threading.Event) -> dict:
    path, asked, home, began = str(msg["path"]), msg.get("asked") is True, agent.ws._data_copies(), record.now()
    looks = asked and msg.get("look") is True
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
    who = _signs(file, f, lambda text: far("", text), msg.get("sign") if asked else None)
    if not asked and any(n not in given for n in _untyped(f)):
        raise data.Wait
    if looks:  # which columns a query has doesn't depend on a list that is still empty
        given = {n: "-" for n in _untyped(f)} | given
    picks = _picks(f, msg.get("picks"), home)
    run.filled_in(f, given)  # what is typed wrong is said before anybody signs in
    if asked and (name := next((n for n in who.asks if not n.startswith(f"{SNOWFLAKE}/") and n not in who.kept), "")):
        return {"why": _terminal(name, file)}
    marks = [one.get("mark") for one in msg["sign"] if isinstance(one, dict)] if isinstance(msg.get("sign"), list) else []
    beside = run.Run(file.parent, home, find=_finder(agent, conductor, path))
    while asked and (first := script.unasked(beside, f)):
        if first.key not in marks:
            return _script(first, file)
        script.allow(first, runfile._save)
    if asked and (name := _unseen(who)):
        return _form(who, f, file, name, home)
    if not looks:  # a click for the columns is no yes to the rows
        who.agree()
    for mark in [m for m, (at, name, *_) in list(_shown.items()) if at == str(file) and name in who.yes]:
        _shown.pop(mark, None)
    new: dict[str, str] = {}
    ways = fetched.Ways(who.sign_in, _page(who), lambda text: far("", text) if "rows" not in text else None, asked, who.signed, who.accept, _new(ui, who, new), who.asking, who.script, far=rows) if asked else fetched.Ways(_kept_login)
    out, why, started = None, "", True
    try:
        its = run.Run(file.parent, home, over.is_set, lambda text: far("", text), ways, _finder(agent, conductor, path), None if asked else SMALL)
        if looks:
            its.look(f, given)
            who = _signs(file, f, lambda text: None, None)  # now it knows who signed in
            return {"looked": [_form(who, f, file, n, home)["sign"] for n in who.asks]}
        out = its.go(f, given, None if asked else charts, picks=picks)
    except runfile.Unknown:
        why = _terminal(who.now, file)
    except (duck.DataError, runfile.ReadError, OSError) as e:
        why = str(e)
    except analysis.Bad as e:  # nothing could start, as with a wrong input
        started = False
        if not looks:
            raise
        why = str(e).removeprefix(f"{e.at}: ")
    finally:
        if started and asked and not looks and not agent.ws.ghost:
            waits = {n: d | ({"waits": True} if n in ways.waits else {}) for n, d in who.read.items()}
            _recorded(file, f, began, out, "It was stopped." if over.is_set() else why, given, picks, waits)
    if form := _lacks(who, ways, f, file, home, why, out):
        return form
    if out is None:
        return {"why": why}
    drawn, wrong = {}, {n: out.wrong[f"charts/{n}"] for n in charts if f"charts/{n}" in out.wrong}
    for n in charts:
        if n in out.charts and not over.is_set():
            try:
                with chartpage.ONE:
                    drawn[n] = _painted(f, n, out, home, over, " and ".join(_sources(f, out, [n])))
            except duck.DataError as e:
                wrong[n] = str(e)
    sources = _sources(f, out, [*drawn] or charts)
    used = [out.tables[t] for t in dict.fromkeys(f["charts"][n]["table"] for n in drawn)]
    return {"charts": drawn, "wrong": wrong, "titles": out.titles, "values": {i["name"]: _typed(i, out.values[i["name"]]) for i in f.get("inputs", [])}, "empty": out.empty, "said": [*new.values()] + [f"{n}: {s}" for n, some in out.said.items() for s in some],
            "from": " and ".join(sources), "rows": used[0].rows if len(used) == 1 else None, "read": min([t for t in sources.values() if t], default=time.time())}


def _picks(f: dict, said: object, home: Path | None) -> dict[str, list]:
    """The page's filters, if they have the form of some and fit what is known of their columns: nothing goes out for one that can't work."""
    texts = lambda v: isinstance(v, str) or isinstance(v, list) and all(isinstance(x, str) for x in v)
    if not isinstance(said, dict) or not said:
        return {}
    if not all(n in f["tables"] and isinstance(of, list) and all(isinstance(p, list) and len(p) == 3 and isinstance(p[0], str) and p[1] in pick.OPS and texts(p[2]) for p in of) for n, of in said.items()):
        raise analysis.Bad("", "These filters can't be read.")
    picks = pick.dated(f, said, lambda v: run._ago(v, run.this_day(f), ""))
    for n, of in picks.items():
        t = f["tables"][n]
        pick.check(n, of, {c: e["kind"] for c, e in t.get("expect", {}).items()} | ({c["as"]: c["kind"] for c in _query(f, n, home)["columns"]} if "database" in t["from"] else {}))
    return picks


def _sources(f: dict, out: run.Result, charts: list[str]) -> dict[str, float]:
    """The files and databases that these charts come from, and when each was read: of several reads the oldest."""
    found: dict[str, float] = {}
    under = {t for n in charts for t in run._from(f, f["charts"][n]["table"])}
    for n, t in f["tables"].items():
        if n in under and "table" not in t["from"] and n in out.tables:
            name, read = t["from"].get("file") or t["from"].get("script") or _database(t["from"]["database"]), out.tables[n].read
            found[name] = min(found.get(name) or read, read or found.get(name, 0))
    return found


def _recorded(file: Path, f: dict, began, out, why: str, given: dict, picks: dict, databases: dict) -> None:
    try:
        record.write(file, f, began, out=out, why=why, asked=given, picks=picks, databases=databases)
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
