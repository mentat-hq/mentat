"""One change to a mentat file (analysis.py), or several that belong together: set, remove, rename or move one named part. docs/mentat-file.md shows them.

A path goes by names, such as `charts/yield/chart/y` or `tables/lots/steps/bad`, so a change can't move what it doesn't name. A list of changes is
checked once, at its end: all of it holds or none. Removing what is still used is refused with what uses it, because only a person can want that gone too."""
from __future__ import annotations

import copy

from .analysis import CHARTS_A_PAGE, NAME, PARTS, Bad, Walk, format_of, plain, rekey, shape
from .formula import near

FIXED = ("mentat", "id", "version", "came_from")
_TAKES = {"set": ("to", "after", "page"), "remove": ("users",), "rename": ("to",), "move": ("after",)}
_NEEDS = {"set": ("to",), "rename": ("to",), "move": ("after",)}


def change(f: dict, wanted: object) -> dict:
    """The file with the change, or with all in a list of them. `f` stays as it is. Bad says what doesn't fit, and then nothing was changed."""
    changes = wanted if isinstance(wanted, list) else [wanted]
    if not 1 <= len(changes) <= 20:
        raise Bad("", "A list holds 1 to 20 changes.")
    for e in changes:
        _looks_right(e)
    shape(f)
    out = _all(f, changes)
    try:
        Walk(out)
        return out
    except Bad:
        gone = [e["at"] for e in changes if e["do"] == "remove" and not e.get("users")]
        if not gone or len(changes) > 1 and not _fits(f, [e for e in changes if e["at"] not in gone or e["do"] != "remove"]):
            raise
        users, idle, _ = _broken(out, gone)
    without = f"Without {' and '.join(gone)}"
    if users:
        raise Bad("", f'{without} this no longer works: {_few(users)}. Change that first, or add "users": true to remove it too.')
    raise Bad("", f'{without} nothing uses {_few(idle)} any more. Add "users": true to remove that too.')


def _few(paths: list[str]) -> str:
    return ", ".join(paths[:12]) + (f" and {len(paths) - 12} more" if len(paths) > 12 else "")


def _looks_right(e: object) -> None:
    plain(e, secrets_too=False)  # shape() looks for those, once each text is in its place
    if not isinstance(e, dict) or not isinstance(e.get("do"), str) or e["do"] not in _TAKES:
        raise Bad("", 'A change is an object, and its "do" is set, remove, rename or move.')
    takes = ("do", "at", *_TAKES[e["do"]])
    if odd := [k for k in e if k not in takes]:
        raise Bad("", f'{e["do"]} has no "{odd[0][:40]}". It takes: {", ".join(takes)}.')
    if missing := [k for k in ("at", *_NEEDS.get(e["do"], ())) if k not in e]:
        raise Bad("", f'{e["do"]} needs "{missing[0]}".')
    if not isinstance(e["at"], str) or not all(e["at"].split("/")):
        raise Bad("", '"at" is a path of names, such as charts/yield/title.')
    if not isinstance(e.get("users", False), bool) or not isinstance(e.get("page", ""), str) or not isinstance(e.get("after"), (str, type(None))):
        raise Bad("", '"users" is true or false, "page" and "after" are names. "after": null puts a thing first.')
    head = e["at"].split("/")[0]
    if head in FIXED or head not in PARTS:
        raise Bad("", f"{e['at']} can't be changed. The parts are: {', '.join(p for p in PARTS if p not in FIXED)}.")


def _all(f: dict, changes: list[dict]) -> dict:
    f, before = copy.deepcopy(f), None
    changes = copy.deepcopy(changes)
    for i, e in enumerate(changes):
        parts = e["at"].split("/")
        if e["do"] == "set":
            _set(f, parts, e, [_rows(c) for c in changes[i + 1:] if c["do"] == "set"])
        elif e["do"] == "move":
            box, at = _find(f, parts)
            if not isinstance(box, list):
                raise Bad("", "Only inputs, steps, filters and pages have an order.")
            item = box.pop(at)
            box.insert(_place(box, _goes_by(parts[:-1]), e["after"]), item)
        elif e["do"] == "rename":
            before = _rename(f, parts, e["to"], before)
        elif e.get("users"):
            _first(f, e)
            _drop(f, parts)
            shape(f)
            f = _broken(f, [e["at"]])[2]
        else:
            _drop(f, parts)
        before = before if e["do"] == "rename" else None
        shape(f)  # so that the next one finds its way
    f["mentat"] = max(f["mentat"], format_of(f))
    return f


def _fits(f: dict, changes: list[dict]) -> bool:
    try:
        Walk(_all(f, changes))
        return True
    except Bad:
        return False


def _first(f: dict, e: dict, before: Walk | None = None) -> Walk:
    """Some changes need to know what uses what, and a file that a list has changed halfway can't say that. Names that change together, such as those on
    both sides of an append, go by what stood `before` the first of them."""
    try:
        return Walk(f)
    except Bad as why:
        if before:
            return before
        raise Bad("", f"To {e['do']} {e['at']} the file has to be right before it, so put this change first in the list or send it by itself. {why}") from None


def _broken(f: dict, gone: list[str]) -> tuple[list[str], list[str], dict]:
    """What stops working after `gone` went, what nothing uses any more, and the file without both. Found by asking the check again and again."""
    f, users, idle = copy.deepcopy(f), [], []
    while True:
        try:
            Walk(f)
            return users, idle, f
        except Bad as e:
            field = any(len(g.split("/")) > 4 or len(g.split("/")) == 3 and not g.startswith("limits/") for g in gone)  # charts/x/title: nothing goes by that
            if field or not e.at or any(g == e.at or g.startswith(f"{e.at}/") for g in gone):
                raise  # the place itself is wrong now, and nothing else uses it
            if len(users) + len(idle) >= 100:
                raise Bad("", f"More than 100 things use {' and '.join(gone)}. Remove those first.") from None
            (idle if e.idle else users).append(e.at)
            _drop(f, e.at.split("/"))  # one thing less each time, so this ends
            shape(f)


# ---- places ----
def _goes_by(parts: list[str]) -> str:
    """What the things in the list at this path go by, or nothing if it is another list."""
    if len(parts) == 1:
        return {"inputs": "name", "filters": "id", "pages": "id"}.get(parts[0], "")
    return "id" if len(parts) == 3 and parts[0] == "tables" and parts[2] == "steps" else ""


def _find(f: dict, parts: list[str], make: bool = False) -> tuple[dict | list, str | int | None]:
    """The box that holds the thing at a path, and its key or place there. With `make` it may be new: None is its place in a list."""
    box: object = f
    for i, p in enumerate(parts):
        here, last = "/".join(parts[:i + 1]), i == len(parts) - 1
        if isinstance(box, list):
            if not (by := _goes_by(parts[:i])):
                raise Bad("", f"{'/'.join(parts[:i])} is a list. Set all of it.")
            at = next((j for j, x in enumerate(box) if x[by] == p), None)
            if at is None and not (make and last):
                raise Bad("", f"There is no {here}.{near(p, [x[by] for x in box])}")
        elif isinstance(box, dict):
            at = p
            if p not in box and not (make and last):
                if not make or not (i == 0 or parts[0] == "tables" and i == 2 and p in ("steps", "labels") or parts[0] == "limits" and i == 1):
                    raise Bad("", f"There is no {here}.{near(p, box)}")
                box[p] = [] if _goes_by(parts[:i + 1]) else {}
        else:
            raise Bad("", f"{'/'.join(parts[:i])} has no parts.")
        if last:
            return box, at
        box = box[at]
    raise Bad("", "The path is empty.")


def _place(box: list, by: str, after: str | None) -> int:
    if after is None:
        return 0
    if after not in (names := [x[by] for x in box]):
        raise Bad("", f'"after": there is no {after} there.{near(after, names)}')
    return names.index(after) + 1


# ---- the four changes ----
def _set(f: dict, parts: list[str], e: dict, pages: list) -> None:
    at, to = e["at"], e["to"]
    if len(parts) > 2 and _goes_by(parts[:-2]) == parts[-1]:
        raise Bad("", f"{at}: this name stays. Inputs can be renamed, for the others add a new one and remove this.")
    box, k = _find(f, parts, make=True)
    fresh = k is None or isinstance(box, dict) and k not in box
    if "after" in e and not (isinstance(box, list) and fresh):
        raise Bad("", '"after" is for a new input, step, filter or page. To change the order use move.')
    if "page" in e and not (parts[0] == "charts" and len(parts) == 2 and fresh):
        raise Bad("", '"page" is for a new chart. To put a chart elsewhere set the rows of both pages.')
    if isinstance(box, dict):
        box[k] = to
        if parts[0] == "charts" and len(parts) == 2 and fresh:
            if "page" in e or not _holds([*pages, [p["rows"] for p in f.get("pages", [])]], parts[1]):  # the list may lay out its page itself
                _on_a_page(f, parts[1], e.get("page"))
        return
    by = _goes_by(parts[:-1])
    if not isinstance(to, dict) or to.get(by, parts[-1]) != parts[-1]:
        raise Bad("", f'{at}: "to" is an object, and its {by} is {parts[-1]}.')
    item = {by: parts[-1], **to}
    if fresh:
        box.insert(_place(box, by, e["after"]) if "after" in e else len(box), item)
    else:
        box[k] = item


def _holds(what: object, name: str) -> bool:
    return what == name or isinstance(what, list) and any(_holds(x, name) for x in what)


def _rows(e: dict) -> object:
    """The rows of a page that a change sets, or a part of them."""
    head, *parts = e["at"].split("/")
    if head != "pages" or len(parts) > 1 and parts[1] != "rows":
        return None
    if not parts:
        return [p.get("rows") for p in e["to"] if isinstance(p, dict)] if isinstance(e["to"], list) else None
    return e["to"] if len(parts) > 1 else e["to"].get("rows") if isinstance(e["to"], dict) else None


def _on_a_page(f: dict, chart: str, page: str | None) -> None:
    """A new chart goes on the page that was named, or on the last one."""
    pages = f.get("pages", [])
    if not pages and page is None:
        return
    found = next((p for p in pages if p["id"] == page), None) if page is not None else pages[-1]
    if not found:
        raise Bad("", f"There is no page {page}.{near(page, [p['id'] for p in pages])}")
    rows = found["rows"]
    if sum(map(len, rows)) >= CHARTS_A_PAGE:
        raise Bad("", f'The page {found["id"]} is full, {CHARTS_A_PAGE} charts at most. Name another with "page", or add one.')
    if rows and len(rows[-1]) < 3:
        rows[-1].append(chart)
    else:
        rows.append([chart])


def _drop(f: dict, parts: list[str]) -> None:
    """Takes a thing out, and what only says something about it: a chart's place on a page, a table's limits and its part in a link."""
    box, at = _find(f, parts)
    del box[at]
    if len(parts) == 2 and parts[0] == "charts":
        for p in f.get("pages", []):
            p["rows"] = [row for row in ([c for c in row if c != at] for row in p["rows"]) if row]
    links, limits = f.get("links", {}), f.get("limits", {})
    if len(parts) == 2 and parts[0] == "tables":
        limits.pop(at, None)
        for one in links.values():
            one["columns"].pop(at, None)
    for n in [n for n, one in links.items() if not one.get("columns", True)]:
        del links[n]
    for t in [t for t, by in limits.items() if not by]:
        del limits[t]


def _rename(f: dict, parts: list[str], to: object, before: Walk | None) -> Walk:
    e = {"do": "rename", "at": "/".join(parts)}
    if not isinstance(to, str) or not NAME.fullmatch(to):
        raise Bad("", 'A new name has small letters, digits and _ only. What people read is a title or a label, which "set" changes.')
    w = _first(f, e, before)
    if len(parts) == 4 and parts[0] == "tables" and parts[2] == "columns":
        cols = w.cols.get(parts[1], {})
        if parts[3] not in cols:
            raise Bad("", f"{parts[1]} has no column {parts[3]} at its end.{near(parts[3], cols)}")
        what, (table, step, name) = "column", cols[parts[3]]
        if not step:
            raise Bad("", f"{name} comes from the source of {table}. To show it under another name set tables/{parts[1]}/labels/{name}.")
        s = next((s for s in f["tables"].get(table, {}).get("steps", []) if s["id"] == step), {})
        box = s.get("columns", {}) if s.get("step") in ("group", "split") else s
        k = name if box is not s else next((k for k in ("column", "name", "value") if s.get(k) == name), None)
        if k not in box:  # another change of the list renamed it, or its table
            raise Bad("", f"{parts[1]} has no column {name} any more.")
        if box is s:
            s[k] = to
        elif to in box:
            raise Bad("", f"There is already a column {to}.")
        else:
            rekey(box, name, to)
        which: object = (table, step, name)
    elif len(parts) == 2 and parts[0] in ("tables", "inputs"):
        box, at = _find(f, parts)
        what, which = parts[0][:-1], parts[1]
        if to in (w.cols if what == "table" else w.inputs):
            raise Bad("", f"There is already {'a table' if what == 'table' else 'an input'} {to}.")
        if isinstance(box, dict):
            rekey(box, which, to)
        else:
            box[at]["name"] = to
    else:
        raise Bad("", "Only tables, inputs and columns that a step made can be renamed, the last as tables/TABLE/columns/COLUMN. A chart or page has a title, a column a label.")
    for _, used, write in w.refs:
        if used == (what, which):
            write(to)
    return w
