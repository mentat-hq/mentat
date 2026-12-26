"""Can Qwen write the short description that mentat's own charts are drawn from? (rule written Dec 26 2026, before any run; ends Dec 30)

Twenty requests as people type them, each with only the usage page below and the list of columns, seeds 42 and 43. Nothing is drawn: a checker reads the
description. An invalid one gets its error message once and one more try.
- "Yes": 36 of the 40 right after at most one message, and at most 2 valid but wrong ones, which nobody would notice, not both of one request.
- "No": anything worse, said as soon as it is clear (5 wrong, 3 valid but wrong, or one request valid but wrong twice). The page or the fields change once and this test runs again; a second "No" ends
  the idea that Qwen writes descriptions, and it fills in ready-made ones instead.
How many were right at the first try is said too. One 4060 Ti, $1 at most:
    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/chart-spec.py -f code=BRANCH -f run=chart-spec -f tier=4060ti -f cap=1
"""
import datetime
import difflib
import json
import os
import re
import sys
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"page": {}}
HOURS = 2
PAGE = """Describe the chart as one JSON object. mentat computes and draws it, so never compute or invent numbers.
"chart" is one of:
  compare    a number per group, to see whether groups differ. One box per group with the fitting test. Needs y and group.
             Add x (a time or a second category) to see it over time or per batch as well. "points": true puts the readings on the boxes.
  scatter    one number against another. Needs x and y. group colors the dots.
  histogram  how the values of one number are distributed. Needs y. group splits it.
  bar        one bar per category. Needs x. Counts rows, or give y and stat. group splits the bars.
  line       a number over time, without boxes. Needs x and y. group gives one line each.
  wafer      a round map of one wafer. Needs y (a column) and style: heat, contour or bins.
Fields: "chart", "y", "x", "group", "style" as above, always column names from the list, and if needed
  "stat": mean, median, min, max, sum or count (bar and line; mean if left out)
  "per": hour, day, week or month (line and bar over time)
  "where": rows to keep, a list of [column, op, value] with op =, !=, <, <=, >, >= or in; every one has to hold; dates as 2026-01-31
Leave out what isn't needed. "Why is y low on group A" compares A with the other groups, so don't filter to A.
If a column the request needs is missing, or two columns could be meant, reply {"ask": "a short question"} instead.
Example: {"chart": "compare", "y": "width_um", "group": "line", "where": [["shift", "=", "night"]]}
Reply with the JSON object only."""
ONE_LOT = "category: L2041"
FILES = {
    "lots.csv": {"lot": "text, 960 different", "started": "time, 2026-10-05 to 2026-12-14", "tool": "category: ETCH01, ETCH02, ETCH03, ETCH04", "chamber": "category: A, B",
                 "part": "category: P1, P2, P3, P4", "batch": "category: L2041 to L2048", "thickness_nm": "number, 84.1 to 99.7", "pressure_mtorr": "number, 38.2 to 61.0",
                 "temp_c": "number, 61.3 to 68.8", "yield_sort_pct": "number, 71.2 to 97.9", "yield_final_pct": "number, 65.0 to 96.1", "result": "category: pass, fail"},
    "wafers.csv": {"lot": ONE_LOT, "wafer": "whole number, 1 to 25", "die_x": "whole number, -14 to 14", "die_y": "whole number, -11 to 11",
                   "thickness_nm": "number, 88.0 to 95.2", "bin": "whole number, 1 to 8", "result": "category: pass, fail"},
}
NEEDS = {"compare": ("y", "group"), "scatter": ("x", "y"), "histogram": ("y",), "bar": ("x",), "line": ("x", "y"), "wafer": ("y", "style")}
MAY = {"compare": ("x", "points"), "scatter": ("group",), "histogram": ("group",), "bar": ("y", "stat", "group", "per"), "line": ("group", "stat", "per"), "wafer": ("x",)}
WORDS = {"stat": ("mean", "median", "min", "max", "sum", "count"), "per": ("hour", "day", "week", "month"), "style": ("heat", "contour", "bins")}
OPS = ("=", "!=", "<", "<=", ">", ">=", "in")
TIME = ("started", None)  # over time as well, or not: both answer it


def want(chart, where=(), **fields):
    return {"chart": chart, "where": [list(w) for w in where], **fields}


ASKS = {  # file, request, the descriptions that answer it; a tuple holds the values that are fine
    "why-low": ("lots.csv", "why is thickness low on ETCH02", [want("compare", y="thickness_nm", group="tool", x=TIME)]),
    "batch-part": ("lots.csv", "boxes of thickness per batch and part, with the readings on top", [want("compare", y="thickness_nm", x="batch", group="part", points=True), want("compare", y="thickness_nm", x="part", group="batch", points=True)]),
    "over-time": ("lots.csv", "thickness over time for each tool, with the boxes", [want("compare", y="thickness_nm", x="started", group="tool")]),
    "chambers": ("lots.csv", "is there a difference in temperature between the chambers?", [want("compare", y="temp_c", group="chamber", x=TIME)]),
    "dots": ("lots.csv", "pressure vs thickness, every point, color by tool", [want("scatter", x="pressure_mtorr", y="thickness_nm", group="tool"), want("scatter", y="pressure_mtorr", x="thickness_nm", group="tool")]),
    "spread": ("lots.csv", "how is the final yield distributed", [want("histogram", y="yield_final_pct")]),
    "failed": ("lots.csv", "how many lots failed per tool", [want("bar", [("result", "=", "fail")], x="tool", stat=("count", None), y=("lot", "result", None))]),
    "median": ("lots.csv", "median thickness per part as bars", [want("bar", x="part", y="thickness_nm", stat="median")]),
    "since": ("lots.csv", "trend of final yield since december 1, one line per part", [want("line", [("started", ">=", "2026-12-01")], x="started", y="yield_final_pct", group="part", stat=("mean", None), per=("day", "week", None))]),
    "typo": ("lots.csv", "thicknes by tool but only chamber A pls", [want("compare", [("chamber", "=", "A")], y="thickness_nm", group="tool", x=TIME)]),
    "two-tools": ("lots.csv", "thickness on ETCH02 and ETCH03 only, side by side", [want("compare", [("tool", "in", ["ETCH02", "ETCH03"])], y="thickness_nm", group="tool", x=TIME)]),
    "which-yield": ("lots.csv", "what's the yield per tool", ["ask"]),
    "no-column": ("lots.csv", "show me the humidity per tool", ["ask"]),
    "value-map": ("wafers.csv", "wafer map of the thickness for wafer 7", [want("wafer", x=("die_x", None), where=[("wafer", "=", 7)], y="thickness_nm", style="heat")]),
    "bin-map": ("wafers.csv", "bin map of wafer 3", [want("wafer", x=("die_x", None), where=[("wafer", "=", 3)], y="bin", style="bins")]),
    "contour": ("wafers.csv", "contours of the thickness on wafer 12", [want("wafer", x=("die_x", None), where=[("wafer", "=", 12)], y="thickness_nm", style="contour")]),
    "drives": ("lots.csv", "does temperature drive the thickness?", [want("scatter", x="temp_c", y="thickness_nm", group=("tool", None))]),
    "weekly": ("lots.csv", "average sort yield per week", [want("line", x="started", y="yield_sort_pct", per="week", stat=("mean", None)), want("bar", x="started", y="yield_sort_pct", per="week", stat=("mean", None))]),
    "without": ("lots.csv", "histogram of pressure split by chamber, without the ETCH04 readings", [want("histogram", [("tool", "!=", "ETCH04")], y="pressure_mtorr", group="chamber")]),
    "steady": ("lots.csv", "which tool has the most spread in final yield", [want("histogram", y="yield_final_pct", group="tool"), want("compare", y="yield_final_pct", group="tool", x=TIME)]),
}


def near(word, words):
    close = difflib.get_close_matches(str(word), words, 3, 0.7)
    return f" Did you mean {close[0]}?" if len(close) == 1 else f" There are: {', '.join(words)}."


def kind(columns, name):
    """category, number or time, and a category's values where the list names them all."""
    first, _, known = columns[name].partition(": ")
    known = known.split(", ") if first == "category" and " to " not in known else []
    return {"whole number": "number", "text": "category"}.get(first.split(",")[0], first.split(",")[0]), known


def filters(where, columns):
    """What is wrong with the rows to keep."""
    if not isinstance(where, list) or not all(isinstance(w, list) and len(w) == 3 for w in where):
        return '"where" is a list of [column, op, value], for example [["shift", "=", "night"]].'
    for col, op, v in where:
        if col not in list(columns):
            return f'"where": there is no column {json.dumps(col)}.' + near(col, columns)
        if op not in OPS or (op == "in") != isinstance(v, list):
            return f'"where": {json.dumps([col, op, v])} doesn\'t work. op is one of {", ".join(OPS)}; "in" takes a list, the others one value.'
        what, known = kind(columns, col)
        for x in v if op == "in" else [v]:
            if known and x not in known:
                return f'"where": {col} never is {json.dumps(x)}.' + near(x, known)
            if what == "number" and not re.fullmatch(r"-?\d+(\.\d+)?", str(x)) or what == "time" and not re.match(r"\d{4}-\d\d-\d\d", str(x)):
                return f'"where": {col} is a {what}, {json.dumps(x)} isn\'t. Write it like {"2026-01-31" if what == "time" else "12.5"}.'
        if known and not kept(where, col, known):
            return f'"where": no row is left, every filter has to hold at once. For several values of {col} use "in".'
    return ""


def kept(where, col, known):
    """The values of a category that pass every filter on it."""
    test = {"=": lambda x, v: x == v, "!=": lambda x, v: x != v, "in": lambda x, v: x in v, "<": lambda x, v: x < v, "<=": lambda x, v: x <= v, ">": lambda x, v: x > v, ">=": lambda x, v: x >= v}
    return [x for x in known if all(test[op](x, v) for c, op, v in where if c == col)]


def problem(d, columns):
    """What is wrong with this description, said so that it can be fixed; empty if nothing is."""
    if not isinstance(d, dict):
        return "Reply with one JSON object."
    if "ask" in d:
        return "" if set(d) == {"ask"} and str(d["ask"]).strip() else 'To ask, reply only {"ask": "your question"}.'
    chart = d.get("chart")
    if not isinstance(chart, str) or chart not in NEEDS:
        return f'"chart" can\'t be {json.dumps(chart)}. It is one of: {", ".join(NEEDS)}.'
    for f in NEEDS[chart]:
        if d.get(f) is None:
            return f'"{chart}" needs "{f}"' + (f": {', '.join(WORDS[f])}." if f in WORDS else ", a column name.")
    for f, v in d.items():
        if v is None or f in ("chart", "where"):
            continue
        if not isinstance(v, str) and f != "points":
            return f'"{f}" takes one name, not {json.dumps(v)}.'
        if f not in NEEDS[chart] + MAY[chart]:
            return f'"{chart}" has no "{f}". It takes: {", ".join(NEEDS[chart] + MAY[chart])}, where.'
        if f == "points" and not isinstance(v, bool):
            return '"points" is true or false.'
        if f in WORDS and v not in WORDS[f]:
            return f'"{f}" can\'t be {json.dumps(v)}. It is one of: {", ".join(WORDS[f])}.'
        if f not in WORDS and f != "points" and v not in columns:
            return f'"{f}": there is no column {json.dumps(v)}.' + near(v, columns)
    if d.get("y") and kind(columns, d["y"])[0] != "number" and not (chart == "bar" and d.get("stat") == "count"):  # a count needs no number
        return f'"y" has to be a number, {d["y"]} is a {kind(columns, d["y"])[0]}.' + (' To count rows leave "y" out.' if chart == "bar" else "")
    return filters(d.get("where") or [], columns)


def right(d, answers, columns):
    def rows(where):  # the values kept of a category, else the filter itself; the one lot in a file is no filter
        out = []
        for c, op, v in where or []:
            known = kind(columns, c)[1]
            if columns[c] == ONE_LOT:
                continue
            if known:
                out.append((c, *kept(where, c, known)))
            else:
                day = {">": 1}.get(op, 0) if kind(columns, c)[0] == "time" and len(str(v)) == 10 else 0  # after the 30th is from the 1st on
                out.append((c, ">=" if day else "=" if op == "in" and len(v) == 1 else op, str(datetime.date.fromisoformat(str(v)) + datetime.timedelta(day)) if day else str(v[0] if op == "in" and len(v) == 1 else v)[:10]))
        return set(out)

    def fits(a):
        return all(d.get(f) in (v if isinstance(v, tuple) else (v,)) for f, v in ((f, a.get(f)) for f in ("chart", "y", "x", "group", "style", "stat", "per"))) and rows(d.get("where")) == rows(a["where"]) and d.get("points") is a.get("points", d.get("points"))
    return any("ask" in d if a == "ask" else "ask" not in d and fits(a) for a in answers)


def parse(text):
    text = re.sub(r"^```\w*\n|\n?```\s*$", "", text.strip())
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return None


def talk(ask, task):
    """One request, and one more try after an error message. ask(messages) gives the model's text."""
    file, request, answers = ASKS[task]
    columns = FILES[file]
    listed = "\n".join(f"  {k}: {v}" for k, v in columns.items())
    said, tries = [{"role": "system", "content": PAGE}, {"role": "user", "content": f"{file} has these columns:\n{listed}\n\nRequest: {request}"}], []
    for _ in range(2):
        text = ask(said)
        d = parse(text)
        wrong = problem(d, columns)
        tries.append({"text": text[:400], "error": wrong})
        if not wrong:
            ok = right(d, answers, columns)
            return {"pass": ok, "first": ok and len(tries) == 1, "silent": not ok and "ask" not in d, "tries": tries}
        said += [{"role": "assistant", "content": text}, {"role": "user", "content": f"{wrong} Reply with the corrected JSON object only."}]
    return {"pass": False, "first": False, "silent": False, "tries": tries}


def run(arm, task, seed, env, folder):
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, llm
    engine.start()
    os.environ["MENTAT_SEED"] = str(seed)
    began = time.monotonic()
    row = talk(lambda m: str(llm.chat(llm.body(MODEL, m, 8192), 300)["message"].get("content") or ""), task)
    row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}  # the ladder reads "end" after every run
    (folder / "summary.json").write_text(json.dumps(row))
    return row


def step(rows):
    ran = {(r["task"], r["seed"]) for r in rows}
    todo = [(t, s) for s in (42, 43) for t in ASKS if (t, s) not in ran]
    bad, silent = [r for r in rows if not r["pass"]], [r["task"] for r in rows if r["silent"]]
    no = len(bad) > 4 or len(silent) > 2 or len(set(silent)) < len(silent)
    if todo and not no:
        return "page", *todo[0]
    told = "".join(f"\n- {r['task']} {r['seed']}: {' / '.join((t['error'] or 'valid, but not what was asked') + ' ' + t['text'] for t in r['tries'])}" for r in bad)
    return (f"Chart descriptions: {'No' if no else 'Yes'}, {len(rows) - len(bad)} of {len(rows)} right, {sum(r['first'] for r in rows)} at the first try, "
            f"{len(silent)} valid but wrong, {sum(r.get('wall_s', 0) for r in rows) / len(rows):.0f} s each.{told}")


def check():
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine
    engine.start()
    if not engine.check(MODEL):
        raise ValueError("the model doesn't answer")
