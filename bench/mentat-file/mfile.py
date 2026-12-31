"""Trial of the mentat file (not mentat code): check a file without its data, change one named thing at a time, compare two versions."""
import copy
import difflib
import hashlib
import json
import re
import zoneinfo

TOP = {"mentat", "id", "version", "name", "menu", "came_from", "inputs", "tables", "links", "limits", "filters", "charts", "pages", "zone", "left_out", "open"}
LISTS = {"inputs": "name", "steps": "id", "filters": "id", "pages": "id"}  # these have an order; the rest are found by name
STEPS = {"keep": (("where",), ("why",)), "leave_out": (("where", "why"), ()), "add": (("column", "as"), ()), "group": (("by", "columns"), ()),
         "running": (("column", "how", "of", "along", "within"), ("over",)), "last": (("n", "of", "by"), ()), "join": (("with", "link", "take", "unmatched"), ()),
         "append": (("with",), ()), "stack": (("columns", "name", "value"), ()), "split": (("column", "value", "columns", "stat"), ()),
         "matched": (("with", "link"), ())}  # the last isn't for files: a filter that comes over a link
STATS = ("count", "sum", "mean", "median", "min", "max", "sd")
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
KEPT_NAMES = {"now", "today"}
MARK = re.compile(r"\{([^{}]*)\}")
COLUMN = re.compile(r"\[((?:[^\]]|\]\])+)\]")
FUNCTIONS = {"part", "join", "days", "abs", "round", "if", "is_empty", "ln", "sqrt", "match", "and", "or", "not"}
CHART = {"compare": (("y", "group"), ("x", "per", "unit")), "scatter": (("x", "y"), ("group",)), "histogram": (("y",), ("group",)), "bar": (("x",), ("y", "stat", "group", "per")),
         "line": (("x", "y"), ("group", "stat", "per")), "why": (("y",), ())}  # spec.py's NEEDS and MAY
OPS = ("=", "!=", "<", "<=", ">", ">=", "in")

class Bad(Exception):
    """In one sentence, so that a person or a model can mend it."""

def near(word, words):
    words = sorted(map(str, words)); c = difflib.get_close_matches(str(word), words, 1, 0.6)
    return f" Did you mean {c[0]}?" if c else f" There are: {', '.join(words[:30])}." if words else " There are none."

def keys(d, need, may, what):
    if not isinstance(d, dict): raise Bad(f"{what} has to be an object, not {json.dumps(d)[:60]}.")
    if x := sorted(set(d) - set(need) - set(may)): raise Bad(f'{what} has no "{x[0]}". It takes: {", ".join([*need, *may])}.')
    if x := [k for k in need if k not in d]: raise Bad(f'{what} needs "{x[0]}".')

def rekey(d, old):
    def go(new):
        items = [(new if k == old else k, v) for k, v in d.items()]; d.clear(); d.update(items)
    return go

class Walk:
    """Every name that the file uses, and what it stands for. `cols`: table -> column -> where it was made. `refs`: (who uses it, what, how to rename it)."""
    def __init__(self, f):
        self.f, self.cols, self.refs, self.order, self.about = f, {}, [], [], {}
        keys(f, ("mentat", "id", "version", "name", "tables", "charts"), TOP, "The file")
        if f["mentat"] != 1: raise Bad("Made by a newer mentat.")
        for part, key in LISTS.items():
            if part != "steps": self.unique(f.get(part, []), key, part)
        for part in ("tables", "charts", "links"):
            for n in f.get(part, {}):
                if not NAME.fullmatch(n): raise Bad(f"{part}/{n}: a name has small letters, digits and _ only.")
        if "zone" in f: self.known(f["zone"], "zone")
        self.inputs = {i["name"]: i for i in f.get("inputs", [])}
        for i in self.inputs.values():
            if i["name"] in KEPT_NAMES: raise Bad(f"inputs/{i['name']}: this name has its own meaning.")
            keys(i, ("name", "ask", "type", "start"), ("choices", "empty"), f"inputs/{i['name']}")
            if i["type"] not in ("date", "number", "text", "choice") or (i["type"] == "choice") != ("choices" in i): raise Bad(f"inputs/{i['name']}: type is date, number, text or choice, and only choice has choices.")
        left = dict(f["tables"])
        while left:
            name = next((n for n, t in left.items() if not self.needs(t) & set(left)), None)
            if name is None: raise Bad(f"Tables wait for each other: {', '.join(left)}.")
            self.table(name, left.pop(name)); self.order.append(name)
        self.rest()

    def known(self, zone, who):
        try: zoneinfo.ZoneInfo(zone)
        except (OSError, ValueError, TypeError, KeyError): raise Bad(f"{who}: there is no zone {json.dumps(zone)}. Write one like America/New_York.") from None

    def number(self, who, c, about):
        if about[0] in ("category", "time"): raise Bad(f"{who}: this needs a number, and {c} is a {about[0]}.")

    def alike(self, who, a, na, b, nb):
        """Two columns that are put below or held against each other: a number is no text, and a time without a zone isn't one with."""
        x, y = self.about[a], self.about[b]
        if "" not in (x[0], y[0]) and x[0] != y[0]: raise Bad(f"{who}: {na} is a {x[0]} and {nb} a {y[0]}.")
        if x[1] != y[1]: raise Bad(f"{who}: one of {na} and {nb} has a zone and the other has none.")

    def unique(self, items, key, part):
        names = [i.get(key) for i in items]
        for n in names:
            if not isinstance(n, str) or not NAME.fullmatch(n): raise Bad(f'Everything in {part} needs "{key}", a short name with small letters, digits and _ only, not {json.dumps(n)}.')
            if names.count(n) > 1: raise Bad(f"{part}/{n} is there twice.")

    def needs(self, t):
        other = {t["from"].get("table")} if isinstance(t.get("from"), dict) else set()
        return (other | {s.get("with") for s in t.get("steps", []) if isinstance(s, dict)}) - {None}

    def column(self, who, table, cols, box, at):
        name = box[at]
        if not isinstance(name, str) or name not in cols: raise Bad(f"{who}: {table} has no column {json.dumps(name)}.{near(name, cols)}")
        self.refs.append((who, ("column", cols[name]), lambda new, box=box, at=at: box.__setitem__(at, new))); return cols[name]

    def marks(self, who, box, at):
        for n in MARK.findall(box[at]):
            if n == "now" and who.startswith("tables/") and who.count("/") == 1: continue   # when the run began, the same for every database
            if n not in self.inputs: raise Bad(f"{who}: there is no input {n}.{near(n, self.inputs)}")
            self.refs.append((who, ("input", n), lambda new, n=n: box.__setitem__(at, box[at].replace(f"{{{n}}}", f"{{{new}}}"))))

    def where(self, who, table, cols, rows):
        if not isinstance(rows, list) or not all(isinstance(w, list) and len(w) == 3 and w[1] in OPS and (w[1] == "in") == isinstance(w[2], list) for w in rows): raise Bad(f'{who}: "where" is a list of [column, op, value]; op is one of {", ".join(OPS)}; "in" takes a list.')
        for w in rows:
            self.column(who, table, cols, w, 0)
            if isinstance(w[2], str): self.marks(who, w, 2)

    def formula(self, who, table, cols, box, at):
        text = box[at]
        if not isinstance(text, str): raise Bad(f"{who}: a formula is a text.")
        for m in COLUMN.findall(text):
            if m not in cols: raise Bad(f"{who}: {table} has no column {m}.{near(m, cols)}")
            self.refs.append((who, ("column", cols[m]), lambda new, m=m: box.__setitem__(at, box[at].replace(f"[{m}]", f"[{new}]"))))
        self.marks(who, box, at)
        pairs = re.findall(r"days\s*\(\s*\[([^\]]+)\]\s*,\s*\[([^\]]+)\]\s*\)", text)
        if len(pairs) != len(re.findall(r"\bdays\s*\(", text)): raise Bad(f"{who}: days takes two columns, days([later], [earlier]).")
        for a, b in pairs:
            (ka, za), (kb, zb) = self.about[cols[a]], self.about[cols[b]]
            if not {ka, kb} <= {"time", ""}: raise Bad(f"{who}: days needs two times.")
            if za != zb: raise Bad(f'{who}: {a if zb else b} has no zone and {b if zb else a} has one, so the time between them could be hours off. Say in "expect" which zone {a if zb else b} is in.')
        plain = MARK.sub("0", COLUMN.sub("0", re.sub(r"'(?:[^']|'')*'", "0", text)))
        if x := [w for w in re.findall(r"[A-Za-z_]\w*", plain) if w not in FUNCTIONS]: raise Bad(f"{who}: a formula can't hold {x[0]}. Columns stand in [brackets], functions are {', '.join(sorted(FUNCTIONS))}.")
        if x := re.search(r"[^\s\w.,()+\-*/<>=!]", plain): raise Bad(f"{who}: a formula can't hold {x[0]}.")

    def new(self, who, cols, name, origin, about=("number", "")):
        if not isinstance(name, str) or not NAME.fullmatch(name): raise Bad(f"{who}: {json.dumps(name)} can't be a column's name. It has small letters, digits and _ only; what a chart shows goes in labels.")
        if name in cols: raise Bad(f"{who}: there is already a column {name}.")
        cols[name] = origin; self.about[origin] = about

    def table(self, name, t):
        me = f"tables/{name}"; keys(t, ("from",), ("expect", "steps", "labels"), me); src = t["from"]
        if not isinstance(src, dict) or len({"file", "database", "table"} & set(src)) != 1: raise Bad(f'{me}: "from" has a file, a database with sql, or a table.')
        if "table" in src:
            keys(src, ("table",), (), me); self.other(me, src, "table"); cols = dict(self.cols[src["table"]])
            if "expect" in t: raise Bad(f'{me}: "expect" is only for a file or a database.')
        else:
            keys(src, ("file",) if "file" in src else ("database", "sql"), (), me)
            if not t.get("expect"): raise Bad(f'{me} needs "expect", with every column that is used later.')
            if "sql" in src:
                if not isinstance(src["sql"], list): raise Bad(f'{me}: "sql" is a list of lines.')
                for i in range(len(src["sql"])): self.marks(me, src["sql"], i)
                if any(MARK.search(q) for q in re.findall(r"'(?:[^']|'')*'", "\n".join(src["sql"]))): raise Bad(f"{me}: an input can't stand inside quotes in the query.")
            cols = {}
            for c, e in t["expect"].items():
                keys(e, ("kind",), ("column", "unit", "min", "max", "zone"), f"{me}/expect/{c}")
                if e["kind"] not in ("number", "time", "category"): raise Bad(f"{me}/expect/{c}: kind is number, time or category.")
                if e.get("zone") and "zone" not in self.f: raise Bad(f'{me}/expect/{c} has a zone, so the file needs "zone": the one that times are shown in.')
                if e.get("zone", "offset") != "offset": self.known(e["zone"], f"{me}/expect/{c}")
                self.new(me, cols, c, (name, "source", c), (e["kind"], "zone" if e.get("zone") else ""))
        self.unique(t.get("steps", []), "id", f"{me}/steps")
        for s in t.get("steps", []):
            who, verb = f"{me}/steps/{s['id']}", s.get("step")
            if verb not in STEPS: raise Bad(f"{who}: there is no step {json.dumps(verb)}. There are: {', '.join(STEPS)}.")
            keys(s, ("id", "step", *STEPS[verb][0]), STEPS[verb][1], who)
            made = lambda c, s=s: (name, s["id"], c)
            many = lambda box, who=who, cols=cols: [self.column(who, name, cols, box, i) for i in range(len(box))]
            if verb in ("keep", "leave_out"): self.where(who, name, cols, s["where"])
            elif verb == "add": self.formula(who, name, cols, s, "as"); self.new(who, cols, s["column"], made(s["column"]), ("category" if re.match(r"\s*(part|join|match)\(", s["as"]) else "" if s["as"].strip().startswith("if(") else "number", ""))
            elif verb == "group":
                many(s["by"]); out = {c: cols[c] for c in s["by"]}
                for c, how in s["columns"].items():
                    if not isinstance(how, list) or not how or how[0] not in STATS or len(how) != (1 if how[0] == "count" else 2): raise Bad(f'{who}: {c} is ["count"] or [stat, column], stat one of {", ".join(STATS)}.')
                    was = self.about[self.column(who, name, cols, how, 1)] if len(how) == 2 else ("number", "")
                    if how[0] in ("sum", "mean", "median", "sd"): self.number(who, how[1], was)
                    self.new(who, out, c, made(c), was if how[0] in ("min", "max") else ("number", ""))
                cols = out
            elif verb == "running":
                if s["how"] not in ("sum", "mean", "range") or s["how"] != "sum" and not isinstance(s.get("over"), int): raise Bad(f'{who}: how is sum, mean or range, and mean and range need "over", a whole number.')
                self.number(who, s["of"], self.about[self.column(who, name, cols, s, "of")]); many(s["along"]); many(s["within"]); self.new(who, cols, s["column"], made(s["column"]))
            elif verb == "last":
                many(s["of"]); self.column(who, name, cols, s, "by")
                if isinstance(s["n"], str): self.marks(who, s, "n")
            elif verb == "join":
                self.other(who, s, "with"); link = self.link(who, s, "link")
                for one, has in ((name, cols), (s["with"], self.cols[s["with"]])):
                    if one not in link: raise Bad(f"{who}: links/{s['link']} doesn't name {one}.")
                    for i in range(len(link[one])): self.column(who, one, has, link[one], i)
                if len(link[name]) != len(link[s["with"]]): raise Bad(f"links/{s['link']}: {name} and {s['with']} need equally many columns.")
                if s["unmatched"] not in ("keep", "drop"): raise Bad(f"{who}: unmatched is keep or drop.")
                for a, b in zip(link[name], link[s["with"]]): self.alike(who, cols[a], a, self.cols[s["with"]][b], b)
                for i, c in enumerate(list(s["take"])):
                    was = self.column(who, s["with"], self.cols[s["with"]], s["take"], i); self.new(who, cols, c, was, self.about[was])
            elif verb == "matched": self.other(who, s, "with"); self.link(who, s, "link")
            elif verb == "append":
                self.other(who, s, "with")
                if x := set(cols) ^ set(self.cols[s["with"]]): raise Bad(f"{who}: {name} and {s['with']} need the same columns, {min(x)} is only in one.")
                for c in cols: self.alike(who, cols[c], c, self.cols[s["with"]][c], c)
            elif verb == "stack":
                was = {self.about[x] for x in many(s["columns"])}
                if len(was) != 1: raise Bad(f"{who}: the stacked columns have to be of one kind.")
                for c in s["columns"]: del cols[c]
                self.new(who, cols, s["name"], made(s["name"]), ("category", "")); self.new(who, cols, s["value"], made(s["value"]), *was)
            elif verb == "split":
                self.column(who, name, cols, s, "column"); self.column(who, name, cols, s, "value"); del cols[s["column"]], cols[s["value"]]
                for v in s["columns"]: self.new(who, cols, v, made(v))
        for c in list(t.get("labels", {})):
            if c not in cols: raise Bad(f"{me}/labels/{c}: there is no such column.{near(c, cols)}")
            self.refs.append((f"{me}/labels/{c}", ("column", cols[c]), rekey(t["labels"], c)))
        self.cols[name] = cols

    def other(self, who, box, at):
        if box[at] not in self.cols: raise Bad(f"{who}: there is no table {box[at]}.{near(box[at], self.f['tables'])}")
        self.refs.append((who, ("table", box[at]), lambda new: box.__setitem__(at, new)))

    def link(self, who, box, at):
        links = self.f.get("links", {})
        if box[at] not in links: raise Bad(f"{who}: there is no link {box[at]}.{near(box[at], links)}")
        self.refs.append((who, ("link", box[at]), lambda new: box.__setitem__(at, new))); return links[box[at]]["columns"]

    def rest(self):
        f = self.f
        for n, one in f.get("links", {}).items():
            keys(one, ("columns",), ("ignore",), f"links/{n}"); by = one["columns"]
            if not set(one.get("ignore", [])) <= {"case", "spaces", "zeros"}: raise Bad(f"links/{n}: ignore holds case, spaces or zeros.")
            for t in list(by):
                if t not in self.cols: raise Bad(f"links/{n}: there is no table {t}.{near(t, self.cols)}")
                self.refs.append((f"links/{n}", ("table", t), rekey(by, t)))
                for i, c in enumerate(list(by[t])):
                    who = f"links/{n}/columns/{t}"
                    if c not in self.cols[t]: raise Bad(f"{who}: {t} has no column {json.dumps(c)} at its end. A link's columns have to last through all steps, so put the group in a table of its own.")
                    self.column(who, t, self.cols[t], by[t], i)
        for t, by in f.get("limits", {}).items():
            if t not in self.cols: raise Bad(f"limits/{t}: there is no such table.{near(t, self.cols)}")
            self.refs.append((f"limits/{t}", ("table", t), rekey(f["limits"], t)))
            for c in list(by):
                keys(by[c], (), ("low", "high", "target"), f"limits/{t}/{c}")
                if c not in self.cols[t]: raise Bad(f"limits/{t}/{c}: {t} has no column {c}.{near(c, self.cols[t])}")
                self.refs.append((f"limits/{t}/{c}", ("column", self.cols[t][c]), rekey(by, c)))
        for s in f.get("filters", []):
            who = f"filters/{s['id']}"; keys(s, ("id", "table", "column", "as"), ("start",), who); self.other(who, s, "table"); self.column(who, s["table"], self.cols[s["table"]], s, "column")
            if s["as"] not in ("pick", "search", "range", "dates"): raise Bad(f"{who}: as is pick, search, range or dates.")
        for n, c in f["charts"].items():
            who = f"charts/{n}"; keys(c, ("title", "table", "chart"), (), who); self.other(who, c, "table"); self.marks(who, c, "title")
            d, cols = c["chart"], self.cols[c["table"]]
            if not isinstance(d, dict) or d.get("chart") not in CHART: raise Bad(f'{who}: "chart" is one of {", ".join(CHART)}.')
            keys(d, ("chart", *CHART[d["chart"]][0]), (*CHART[d["chart"]][1], "where"), who)
            for k in ("x", "y", "group"):
                if k in d: self.column(who, c["table"], cols, d, k)
            if d.get("stat", "mean") not in STATS or d.get("per", "day") not in ("hour", "day", "week", "month"): raise Bad(f"{who}: stat is one of {', '.join(STATS)}; per is hour, day, week or month.")
            self.where(who, c["table"], cols, d.get("where", []))
        seen = []
        for p in f.get("pages", []):
            keys(p, ("id", "title", "rows"), (), f"pages/{p['id']}")
            for row in p["rows"]:
                for i, n in enumerate(row):
                    if n not in f["charts"]: raise Bad(f"pages/{p['id']}: there is no chart {n}.{near(n, f['charts'])}")
                    if n in seen: raise Bad(f"pages/{p['id']}: {n} is placed twice.")
                    seen.append(n); self.refs.append((f"pages/{p['id']}", ("chart", n), lambda new, row=row, i=i: row.__setitem__(i, new)))
            if sum(map(len, p["rows"])) > 6: raise Bad(f"pages/{p['id']}: at most 6 charts on a page.")
        if x := [n for n in f["charts"] if f.get("pages") and n not in seen]: raise Bad(f"charts/{x[0]} is on no page.")
        if len(f.get("pages", [])) > 6: raise Bad("At most 6 pages.")
        used = {k[1] for _, k, _ in self.refs if k[0] == "input"}
        if x := set(self.inputs) - used: raise Bad(f"inputs/{min(x)} is asked but used nowhere.")

# ---- one change ----
def find(f, path, make=False):
    """The box that holds the thing at the path, and its key or place in it."""
    box, parts = f, path.split("/")
    for i, p in enumerate(parts):
        last = i == len(parts) - 1
        if isinstance(box, list):
            by = LISTS.get(parts[i - 1])
            at = next((j for j, x in enumerate(box) if by and x.get(by) == p), None)
            if at is None:
                if last and make: return box, None
                raise Bad(f"There is no {'/'.join(parts[:i + 1])}.{near(p, [x.get(by) for x in box] if by else [])}")
        else:
            if not isinstance(box, dict): raise Bad(f"{'/'.join(parts[:i])} has no parts.")
            at = p
            if p not in box:
                if last and make: return box, p
                if make and i == 0 and p in TOP: box[p] = [] if p in LISTS else {}
                elif make and p in ("steps", "labels") or make and parts[0] == "limits" and i == 1: box[p] = [] if p == "steps" else {}
                else: raise Bad(f"There is no {'/'.join(parts[:i + 1])}.{near(p, box)}")
        if last: return box, at
        box = box[at]

def tidy(f):
    for p in f.get("pages", []): p["rows"] = [r for r in p["rows"] if r]
    for n in [n for n, by in f.get("limits", {}).items() if not by]: del f["limits"][n]
    for n in [n for n, one in f.get("links", {}).items() if not one["columns"]]: del f["links"][n]
    return f

def drop(f, paths, gone=()):
    """Take things out, and what only pointed at a chart: its place on a page."""
    f = copy.deepcopy(f)
    for p in paths:
        box, at = find(f, p)
        del box[at]
        head, *rest = p.split("/")
        if head == "charts" and len(rest) == 1:
            for page in f.get("pages", []): page["rows"] = [[c for c in r if c != rest[0]] for r in page["rows"]]
        if head == "tables" and len(rest) == 1:
            for one in f.get("links", {}).values(): one["columns"].pop(rest[0], None)
            f.get("limits", {}).pop(rest[0], None)
    return tidy(f)

def users(f, path):
    """Everything that stops working when this goes, found by taking it away and asking the check again."""
    out, now = [], drop(f, [path])
    for _ in range(200):
        try: Walk(now); return out, now
        except Bad as e:
            who = re.match(r"(tables/\w+/(?:steps|labels)/\w+|limits/\w+/\w+|links/\w+/columns/\w+|(?:tables|charts|filters|limits|links|inputs)/\w+)", str(e))
            if not who: raise
            who = who[1]
            out.append(who); now = drop(now, [who])
    raise Bad("Too much hangs on this.")

def edit(f, e):
    """A new file with one change, or with several that belong together (a list), or Bad. Nothing is half done: the file is checked once, at the end."""
    try: return tidy(whole(f, e))
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as x: raise Bad(f"That has the wrong shape ({type(x).__name__}: {x}).") from None

def whole(f, e):
    if isinstance(e, list):
        if not 1 <= len(e) <= 20: raise Bad("A list holds 1 to 20 changes.")
        for one in e: f = change(f, one)
    else: f = change(f, e)
    Walk(f); return f

def change(f, e):
    if not isinstance(e, dict) or e.get("do") not in ("set", "remove", "rename", "move"): raise Bad('"do" is set, remove, rename or move.')
    keys(e, ("do", "at", *{"set": ("to",), "remove": (), "rename": ("to",), "move": ("after",)}[e["do"]]), {"set": ("after", "page"), "remove": ("users",), "rename": (), "move": ()}[e["do"]], "The change")
    new, at, parts = copy.deepcopy(f), e["at"], str(e["at"]).split("/")
    if parts[0] in ("mentat", "id", "version", "came_from") or parts[0] not in TOP: raise Bad(f"{at} can't be changed. Parts are: inputs, tables, links, limits, filters, charts, pages, name.")
    if e["do"] == "set" and len(parts) > 2 and LISTS.get(parts[-3]) == parts[-1]: raise Bad(f"{at}: this name stays. Add a new one and remove the old.")
    if e["do"] == "set":
        box, k = find(new, at, True)
        if isinstance(box, list):
            by = LISTS[parts[-2]]; item = {by: parts[-1], **e["to"]} if isinstance(e["to"], dict) else e["to"]
            if not isinstance(item, dict) or item[by] != parts[-1]: raise Bad(f"{at}: to change its name use rename.")
            if k is not None: box[k] = item
            else: box.insert(place(box, by, e["after"]) if "after" in e else len(box), item)
        else:
            fresh = k not in box; box[k] = e["to"]
            if parts[0] == "charts" and len(parts) == 2 and fresh and new.get("pages"):
                page = next((p for p in new["pages"] if p["id"] == e.get("page", new["pages"][-1]["id"])), None)
                if not page: raise Bad(f"There is no page {e['page']}.{near(e['page'], [p['name'] for p in new['pages']])}")
                if sum(map(len, page["rows"])) > 5: raise Bad(f"The page {page['id']} is full, 6 charts at most. Say another with \"page\", or add one.")
                (page["rows"].append([parts[1]]) if not page["rows"] or len(page["rows"][-1]) > 2 else page["rows"][-1].append(parts[1]))
    elif e["do"] == "remove":
        out, without = users(new, at)
        if out and not e.get("users"): raise Bad(f"{at} is still used by {', '.join(out)}. Change those first, or add \"users\": true to remove them too.")
        new = without
    elif e["do"] == "rename":
        rename(new, parts, e["to"])
    else:
        box, k = find(new, at)
        if not isinstance(box, list): raise Bad("Only inputs, steps, filters and pages have an order.")
        item, by = box.pop(k), LISTS[parts[-2]]; box.insert(place(box, by, e["after"]), item)
    return new

def place(box, by, after):
    if after is None: return 0
    at = next((i for i, x in enumerate(box) if x.get(by) == after), None)
    if at is None: raise Bad(f"after: there is no {after}.{near(after, [x.get(by) for x in box])}")
    return at + 1

def rename(f, parts, to):
    w = Walk(f)
    if len(parts) == 4 and parts[0] == "tables" and parts[2] == "columns":
        t, c = parts[1], parts[3]
        if c not in w.cols.get(t, {}): raise Bad(f"{t} has no column {c}.{near(c, w.cols.get(t, {}))}")
        made = w.cols[t][c]
        if made[1] == "source": raise Bad(f"{c} comes from the source. To show it under another name set tables/{t}/labels/{c}.")
        what, s = ("column", made), next(s for s in f["tables"][made[0]]["steps"] if s["id"] == made[1])
        for r in [r for r in w.refs if r[1] == what]: r[2](to)
        if s["step"] in ("group", "split"): s["columns"] = {to if k == made[2] else k: v for k, v in s["columns"].items()}
        else: s[next(k for k in ("column", "name", "value") if s.get(k) == made[2])] = to
        return
    kind = {"tables": "table", "inputs": "input"}.get(parts[0])
    if len(parts) != 2 or not kind: raise Bad("Only tables, columns made by a step, and inputs can be renamed. A chart or page has a title to set, a column a label.")
    box, k = find(f, "/".join(parts))
    for r in [r for r in w.refs if r[1] == (kind, parts[1])]: r[2](to)
    if isinstance(box, list): box[k]["name"] = to
    elif to in box: raise Bad(f"There is already a {to}.")
    else: items = [(to if n == k else n, v) for n, v in box.items()]; box.clear(); box.update(items)

# ---- versions ----
def flat(f):
    out = {}
    for part, v in f.items():
        if part in ("tables", "charts", "links", "limits"):
            for n, x in v.items():
                if part == "tables":
                    out[f"tables/{n}"] = {k: y for k, y in x.items() if k != "steps"} | {"order": [s["id"] for s in x.get("steps", [])]}
                    out |= {f"tables/{n}/steps/{s['id']}": s for s in x.get("steps", [])}
                else: out[f"{part}/{n}"] = x
        elif part in LISTS: out |= {f"{part}/{x[LISTS[part]]}": x for x in v} | {f"{part} (order)": [x[LISTS[part]] for x in v]}
        else: out[part] = v
    return out
def diff(a, b):
    a, b = flat(a), flat(b)
    return [("added" if k not in a else "removed" if k not in b else "changed", k) for k in [*a, *(k for k in b if k not in a)] if a.get(k) != b.get(k)]
def digest(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
def meaning(f):
    """What decides the numbers: no titles, labels, places on a page or order of the filters."""
    but = lambda box, x: {n: {k: v for k, v in one.items() if k != x} for n, one in box.items()}
    return digest({k: v for k, v in f.items() if k not in ("id", "version", "name", "menu", "pages")} | {"charts": but(f["charts"], "title"), "tables": but(f["tables"], "labels"), "filters": sorted(f.get("filters", []), key=lambda s: s["id"])})
def table_hashes(f, values):
    """One per table: over its own part, what it is made from, and the inputs that it uses. The same hash: nothing to load or compute again."""
    w, out = Walk(f), {}
    for n in w.order:
        t = {k: v for k, v in f["tables"][n].items() if k != "labels"}; asked = {k[1]: values.get(k[1]) for who, k, _ in w.refs if k[0] == "input" and (who == f"tables/{n}" or who.startswith(f"tables/{n}/"))}
        links = {s["link"]: {x: f["links"][s["link"]]["columns"][x] for x in (n, s["with"])} | {"ignore": f["links"][s["link"]].get("ignore", [])} for s in t.get("steps", []) if s["step"] in ("join", "matched")}
        out[n] = digest([t, asked, links, f.get("zone"), [out[x] for x in sorted(w.needs(t))]])
    return out
