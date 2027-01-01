"""A sentence under a chart in the Chart Builder: Qwen says which chart the person means, and the page puts it on the same places as a hand would.
Or it asks back. Nothing here reaches the chat, and no number comes from the model: its reply is only a description that erg checks."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from . import chartpage, chartsplit, hardware, llm, longtable
from .erg import columns, data, duck, spec, tall, tool

MORE = """
You change the chart that the person has on the screen. They say what they want in a few words, and your reply replaces the chart:
take the description that is on the screen and change only what they ask for, its fields and its filters stay otherwise.
A request for another type of chart changes "chart" only: "y", "group", "split" and the filters stay where the new type can have them.
Here a chart can also have "split": a column, for one small chart per value of it, side by side. With a date as split also "by": week, month or year.
Add "split" only for "one chart per ...", "a chart for each ..." or a second category beside the group. One on the screen stays until they ask otherwise.
"By" or "per" a category without that, as in "by part", takes the place of the one on the screen ("group", on a bar chart "x").
Each column has one place only. "x" of "compare" is a time here.
Every word that is part of a column's name counts, also one that could be a verb: "open hours per shop" is "open_hours", not "total_hours". If two columns still fit, ask.
A filter whose value is "(kept 1)" was set by hand: copy it as it is, or leave it out if it should go.
"why" can't be drawn here. For such a request reply {"chart": "why"} and nothing else.
With "ask" also give "columns": up to four column names that could be the answer, if it is a column.
Reply with the JSON object only."""
WHY = "A search for causes belongs in the chat: ask mentat there"
ELSE = ("within", "phase", "fixed")  # of a control chart, and not in the builder
LONG = 12  # a list of values that the model would have to copy
BUSY = "mentat is at work in the chat, ask here once it's done"
ROOM = 8000  # characters of columns: with the page and the chart they fit the small slot beside the chat's
NAMES = 60  # parameters of a long table that are named
TURNS = 4  # of a question and its answers


def listed(table: data.Table, room: int = ROOM) -> str:
    """The columns as the model reads them, and the parameters of a long table."""
    said = spec.listed(table.columns, room)
    if table.tall and table.tall.sure:
        said += f"\n{tall.says(table.tall)}"
        if (of := table.columns[table.tall.parameter]).values is None:
            some = [str(p) if of.kind != "number" else f"{p:.0f}" for p, *_ in longtable.parameters(table).values()]
            said += f" Some of them: {', '.join(some[:NAMES])}." if some else ""
    return said


def kept(now: object) -> tuple[object, list[list]]:
    """The chart on the screen with a mark in place of what only a hand writes, and of long lists: a model that copies them may lose some. And what the marks stand for."""
    where, held = now.get("where") if isinstance(now, dict) else None, []
    if not isinstance(where, list):
        return now, held
    said = []
    for w in where:
        if isinstance(w, list) and len(w) == 3 and (w[1] in spec.HAND or isinstance(w[2], list) and len(w[2]) > LONG):
            held.append(w)
            w = [w[0], w[1], f"(kept {len(held)})"]
        said.append(w)
    return now | {"where": said}, held


def back(d: object, held: list[list]) -> object:
    """The model's reply with the real filters behind the marks."""
    if not isinstance(d, dict) or not isinstance(d.get("where"), list):
        return d
    of = {f"(kept {i + 1})": w for i, w in enumerate(held)}
    return d | {"where": [of[w[2]] if isinstance(w, list) and len(w) == 3 and isinstance(w[2], str) and w[2] in of and of[w[2]][0] == w[0] else w for w in d["where"]]}


def asked(name: str, columns_: str, now: object, talk: list[dict]) -> list[dict]:
    """What the model is sent. `now`: the description on the screen, or the places that are filled if they make no chart yet. `talk`: the person's sentence, and after a question of the
    model's both in turn."""
    shown = f"On the screen: {json.dumps(now, ensure_ascii=False)}" if isinstance(now, dict) and now else "On the screen: nothing yet."
    first = {"role": "user", "content": f"{name} has these columns:\n{columns_}\n\n{shown}\n\nRequest: {talk[0]['content']}"}
    return [{"role": "system", "content": spec.PAGE + MORE}, first, *talk[1:]]


def problem(d: object, cols: dict[str, columns.Column], rows: int, long: tall.Tall | None = None) -> str:
    """What is wrong with the model's reply, for its second try."""
    if not isinstance(d, dict):
        return "Reply with one JSON object."
    if isinstance(d.get("ask"), str) and d["ask"].strip() or d.get("chart") == "why":
        return ""
    if extra := next((f for f, v in d.items() if v is not None and f not in chartpage.BUILDS | {"stat", *ELSE}), ""):
        return f'"{extra}" can\'t be used here. Leave it out.'
    places = [d[f] for f in ("y", "x", "group", "split") if isinstance(d.get(f), str)]
    if twice := next((c for c in places if places.count(c) > 1), ""):
        return f"{twice} stands on two places, each column has one."
    if d.get("chart") == "compare" and isinstance(d.get("x"), str) and d["x"] in cols and cols[d["x"]].kind != "time":
        return f'"x" of "compare" is a time here, {d["x"]} isn\'t. For one chart per value of it use "split".'
    if d.get("chart") == "control" and d.get("group") and d.get("split"):
        return 'A control chart here has "group" or "split", not both.'
    if split := d.get("split"):
        if not isinstance(split, str) or split not in cols:
            return f'"split": there is no column {json.dumps(split)}.'
        if wrong := chartsplit.no(split, cols[split], rows):
            return f'"split": {split} can\'t be split by: {wrong}.'
        if long and split == long.parameter:
            long = None  # one chart for each, so they aren't mixed
        if (by := d.get("by")) is not None and str(by) not in (able := chartsplit.units(cols[split]) if cols[split].kind == "time" else {}):
            return f'"by" can\'t be {json.dumps(by)}' + (f", it is one of: {', '.join(able)}." if able else ": leave it out, it is only for a date as split.")
    return spec.problem({k: v for k, v in d.items() if k not in ("split", "by", "sort", *ELSE)}, cols, long)


def message(ui, agent, conductor, msg: dict, stopped: Callable[[], bool]) -> None:
    """The page's chart_ask {id, path, now, talk}. A newer one ends one that still runs, also one without a word: that only stops it."""
    said: dict = {"dropped": True}

    def chat(messages: list[dict]) -> str:
        if agent.busy if conductor is None else conductor.live:
            raise duck.DataError(BUSY)
        return reply(agent.model, messages, stopped)
    try:
        if msg.get("talk"):
            p = chartpage._file(agent, conductor, str(msg.get("path") or ""))
            said = told(p, msg, agent.ws._data_copies(), stopped, chat)
    except (duck.DataError, PermissionError) as e:
        said = {"why": str(e)}
    except Exception as e:  # noqa: BLE001  (the page would wait for good)
        said = {"why": f"mentat's model didn't answer ({type(e).__name__})"}
    ui.emit({"type": "chart_asked", "id": msg.get("id"), **({"dropped": True} if stopped() else said)})


def told(path: Path, msg: dict, home: Path | None, stopped: Callable[[], bool], chat: Callable[[list[dict]], str]) -> dict:
    """`what`: the new chart's description. Or `ask` and `columns`, a question with what could be the answer, or `why` not."""
    talk = [{"role": "assistant" if i % 2 else "user", "content": str(t.get("text") or "")[:1000]} for i, t in enumerate(msg.get("talk") or []) if isinstance(t, dict)]
    now, held = kept(msg.get("now"))
    if not talk or (size := len(json.dumps(now))) > ROOM // 2:
        return {"why": "This chart has too many filters to change it with words"} if talk else {"why": "Nothing was asked"}
    with chartpage.ONE:
        table = data.table(path, home, stopped)
        names = listed(table, ROOM - size)
    said = asked(path.name, names, now, [talk[0], *talk[1:][-TURNS:]])  # a question and its answers in pairs
    for _ in range(2):
        text = chat(said)
        d = back(tool.described(text[text.find("{"):text.rfind("}") + 1]), held)
        if not (wrong := problem(d, table.columns, table.rows, table.tall)):
            with chartpage.ONE:
                return found(d, table)
        said += [{"role": "assistant", "content": text}, {"role": "user", "content": f"{wrong} Reply with the corrected JSON object only."}]
    return {"why": "mentat couldn't make a chart of that. Try it with the names of the columns"}


def found(d: dict, table: data.Table) -> dict:
    if d.get("chart") == "why":
        return {"why": WHY}
    if d.get("ask"):
        some = [c for c in d.get("columns") or [] if isinstance(c, str) and (c in table.columns or c in longtable.parameters(table))] if isinstance(d.get("columns"), list) else []
        return {"ask": " ".join(d["ask"].split())[:200], "columns": list(dict.fromkeys(some))[:4]}
    what = {k: v for k, v in d.items() if v is not None and v != [] and k != "sort"}
    if any(f in what for f in ELSE):
        return {"why": "Subgroups, phases and typed limits belong in the chat: ask mentat there"}
    if (stat := what.pop("stat", "mean")) == "count" and what["chart"] == "bar":
        what.pop("y", None)
    elif stat != "mean":
        return {"why": f"This draws means, for the {stat} ask mentat in the chat"}
    name = longtable.taken(table, what)[2]
    if not longtable.opens(table, what, name):
        return {"why": f"The builder draws one {table.tall.parameter} at a time"}
    return {"what": what, **longtable.says(table, what, name)}


def reply(model: str, messages: list[dict], stopped: Callable[[], bool]) -> str:
    """Without thinking, for a hand waits at the chart. Beside the chat's own place in the engine, if the computer has room for two: then that stays warm."""
    opts, slot = llm.chat_options(hardware.max_ctx(llm.DEFAULT_NUM_CTX)), {}
    if small := hardware.conductor_ctx():
        opts, slot = opts | {"num_ctx": small}, {"slot": 1}
    payload = llm.body(model, messages, opts["num_ctx"], options=opts | {"num_predict": 600}, think=False, **slot)
    return str(llm.chat_streamed(payload, hardware.wait(120), stopped=stopped)["message"].get("content") or "")
