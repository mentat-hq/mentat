"""Can Qwen change a big analysis file by naming one part at a time, without breaking the rest? (rule of Dec 30 2026, ends Jan 6)

Question: may Qwen change a saved analysis (12 tables from two databases and two files, 33 charts on 6 pages, shared filters) by short named changes, or
  does a person have to do the harder ones in the page?
Bar: Yes with at least 34 of 40 right (20 requests, seeds 42 and 43) after at most one message, and at most 3 valid but wrong ones.
  No with anything worse, said as soon as it is clear (7 wrong or 4 valid but wrong). Then Qwen only changes charts, filters and inputs, and
  tables are changed by hand; what failed is not built for Qwen.
Baseline: doing nothing, which gets 0 of 20 (seen in the free check). Writing the whole file anew isn't tried: 14,000 letters for each change.
Code: 6865507

Each request starts from the same file, so no fault carries over; "chain" is ten requests in a row on one file, once per seed, and decides nothing. The check is the
trial one in bench/mentat-file/mfile.py; what it refuses goes back once, with its sentence. Right means: the parts asked for hold what they should, and no part
differs that didn't have to. Nothing is computed there; afterwards the replies are run on the made-up data here. One 4060 Ti, $1 at most:
    evals.yml with what=decision-test, plan=bench/ladder/file-edits.py, code=FULL_COMMIT_ID, run=file-edits, tier=4060ti, cap=1
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path.cwd() if (Path.cwd() / "bench" / "mentat-file").is_dir() else Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "bench" / "mentat-file")]
import mfile

MODEL = "qwen3.8:27b-q3"
ARMS = {"changes": {}}
HOURS = 2.5
BIG = json.loads((ROOT / "bench" / "mentat-file" / "big.json").read_text())
FORMAT = """An analysis is one JSON file. A filter acts on its table and on all that is made from it or linked to it. Its parts:
  inputs   what is asked at the start: name, ask, type (date, number, text, choice with "choices"), start. A date can start at "today-30d". {name} puts an
           input into a query, a formula, a filter or a title, never inside quotes; {now} in a query is the moment of the run. "empty": "All shops" lets a choice stay open: a filter on it is then left out.
  tables   each has "from" (a file, a database with "sql", or another table), "expect" for the columns that come from a file or database (kind: number, time or category;
           "column" if the source writes the name differently; unit, zone, min, max), "labels" (how a column is written on charts), and "steps", done in this order:
             keep        where, a list of [column, op, value]. op is =, !=, <, <=, >, >= or in (with a list)
             leave_out   where, why (the reason)
             add         column, as (a formula: [column] in brackets, + - * /, = != < <= > >=, and, or, not, and the functions
                         abs, round, ln, sqrt, if(test, a, b), is_empty, part(text, start, length), join(a, b), days(later, earlier), match(x, a, b, ..., else))
             group       by, columns: {"new_name": [stat, "column"]} or ["count"]. stat is sum, mean, median, min, max or sd
             running     column, how (sum, mean or range), of, over (how many rows), along (order), within (start again for each)
             last        n, of, by: keeps the last n values of the columns in "of", ordered by "by"
             join        with (a table), link, take (columns), unmatched (keep or drop)
             append      with: a table with the same columns, put below
             stack       columns, name, value: several columns become two. split does the opposite: column, value, columns ({"new_name": "value in the column"}), stat
  links    which columns name the same thing in several tables
  limits   per table and column: low, high, target
  filters  the panel beside the charts: table, column, as (pick, search, range or dates)
  charts   title, table, chart. "chart" is compare (y, group), scatter (x, y), histogram (y), bar (x, and y with stat, or none to count) or
           line (x, y); each may have "group" and "where", bar and line "stat" and "per" (hour, day, week or month)
  pages    id, title, and rows of chart names; at most 6 charts on a page
Names and ids have small letters, digits and _ only.

Answer a request with a JSON list of changes and nothing else. mentat applies them together, so name only what changes:
  {"do": "set", "at": PATH, "to": VALUE}       adds or replaces. "after": ID (or null for first) places a new step, input, filter or page; "page": ID places a new chart
  {"do": "remove", "at": PATH}                 refused while something uses it. "users": true removes those too, only if the person wants that
  {"do": "rename", "at": PATH, "to": NAME}     for tables, inputs and columns made by a step (tables/TABLE/columns/COLUMN); changes it everywhere it is used
  {"do": "move", "at": PATH, "after": ID}      changes the order of steps, inputs, filters or pages
A PATH goes by names. In a file about a bakery: charts/bread_by_shop, charts/bread_by_shop/chart/y, tables/sales/steps/net, tables/sales/steps/net/as,
filters/shop, limits/sales/weight/low, inputs/shop/choices, pages/shops
If the request can't be done with the columns that are there, or could mean two things, answer {"ask": "a short question"} instead.
Example, "show bread sales as a line per week, and drop the oven chart": [{"do": "set", "at": "charts/bread/chart", "to": {"chart": "line", "x": "sold_at", "y": "loaves", "stat": "sum", "per": "week"}}, {"do": "remove", "at": "charts/oven"}]
"""


def steps(f, table, *verbs):
    return [s for s in f["tables"][table].get("steps", []) if s["step"] in verbs]


def fresh(f):
    """The charts that weren't there: their table, kind and columns in one."""
    return [c["chart"] | {"table": c["table"], "name": n} for n, c in f["charts"].items() if n not in BIG["charts"]]


def holds(where, row):
    does = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "in": lambda a, b: a in b}
    return all(does[op](row[c], v) for c, op, v in where if c in row)


def stays(f, table, row, after=""):
    """Does this row get through the keep and leave_out steps (those behind the step `after`)?"""
    todo = f["tables"][table].get("steps", [])
    ids = [s["id"] for s in todo]
    for s in todo[ids.index(after) + 1 if after in ids else 0:]:
        if s["step"] in ("keep", "leave_out") and all(c in row for c, _, _ in s["where"]) and holds(s["where"], row) != (s["step"] == "keep"):
            return False
    return True


def no_old(f):
    kept = all(stays(f, "all", {"tool": t}, "old") and stays(f, "wafers", {"tool": t}) for t in ("ETCH01", "ETCH02", "ETCH03"))
    return kept and (not steps(f, "all", "append") or not stays(f, "all", {"tool": "ETCH09"}, "old") or not stays(f, "old_wafers", {"tool": "ETCH09"}))


def off(f):
    """New charts per tool of how far the thickness is from 100."""
    is_off = {s["column"] for s in steps(f, "all", "add") if re.sub(r"[\s()]|\.0+", "", s["as"]) in ("[nm_mean]-100", "100-[nm_mean]", "abs[nm_mean]-100", "abs100-[nm_mean]")}
    return [c for c in fresh(f) if c.get("y") in is_off and "tool" in (c.get("group"), c.get("x"))]


def gas(f):
    t = f["tables"]["sensors"]
    top, _, rest = " ".join(t["from"]["sql"]).partition("WHERE")
    names = {c for c, e in t["expect"].items() if e.get("unit") == "sccm"}
    return "GAS_FLOW" in top and "GAS_FLOW" in rest and any({c.get("x"), c.get("y")} == {n, "yield_pct"} and c["chart"] == "scatter" for c in fresh(f) for n in names)


def asked(f):
    for i in f["inputs"]:
        only = [["tool", "=", f"{{{i['name']}}}"]]
        ids = [s["id"] for s in f["tables"]["all"]["steps"]]
        behind = any(s["where"] == only and ids.index(s["id"]) > ids.index("old") for s in steps(f, "all", "keep"))
        both = all(any(s["where"] == only for s in steps(f, t, "keep")) for t in ("wafers", "old_wafers"))
        if i["type"] == "choice" and i.get("empty") and set(i["choices"]) - {i["empty"]} == {"ETCH01", "ETCH02", "ETCH03"} and (behind or both):
            return True
    return False


def renamed(f):
    cols = mfile.Walk(f).cols["all"]
    return "yield" in cols and "yield_pct" not in cols or f["tables"]["all"].get("labels", {}).get("yield_pct") == "yield"


def grouped(f):
    return any(set(s["by"]) == {"tool", "lot"} and ["mean", "pressure"] in s["columns"].values() and ["count"] in s["columns"].values() and t["from"] == {"table": "all"} for t in f["tables"].values() for s in t.get("steps", []) if s["step"] == "group")


def no_metrology(f):
    want = mfile.edit(BIG, ASKS["all-out"][3])
    return not {"sites", "nm_by_wafer", "site_stats"} & set(f["tables"]) and set(f["charts"]) == set(want["charts"]) and "yield_pct" in f["limits"]["all"] and "nm" not in {s["id"] for s in f["tables"]["all"]["steps"]}


NEW_CHART = r"added charts/\w+|changed pages/\w+|added pages/\w+|changed pages \(order\)"
STEP = r"changed tables/all|added tables/all/steps/\w+"
GAS_SQL = [q.replace("AS pressure", "AS pressure,\n  AVG(CASE WHEN parameter = 'GAS_FLOW' THEN value END) AS gas_flow").replace("'PRESSURE')", "'PRESSURE', 'GAS_FLOW')") for q in BIG["tables"]["sensors"]["from"]["sql"]]


def put(at, to, **more):
    return {"do": "set", "at": at, "to": to, **more}


def shows(title, kind, **has):
    return {"title": title, "table": "all", "chart": {"chart": kind, **has}}


ASKS = {  # what a person types, what has to hold afterwards, what may differ, and changes that answer it (for the free check)
    "color": ('color the chart "Etch temperature and yield" by tool', lambda f: f["charts"]["temp_yield"]["chart"].get("group") == "tool", "changed charts/temp_yield", [put("charts/temp_yield/chart/group", "tool")]),
    "add-chart": ("add a chart with pressure against yield on the process page", lambda f: any({c.get("x"), c.get("y")} == {"pressure", "yield_pct"} and c["chart"] == "scatter" and any(c["name"] in r for p in f["pages"] if p["id"] == "process" for r in p["rows"]) for c in fresh(f)),
                  r"added charts/\w+|changed pages/process", [put("charts/pressure_yield", shows("Pressure and yield", "scatter", x="pressure", y="yield_pct"), page="process")]),
    "drop-chart": ('i dont need "Days from etch to finish" anymore', lambda f: "wait" not in f["charts"], r"removed charts/wait|changed pages/process|changed tables/all|removed tables/all/steps/wait", [{"do": "remove", "at": "charts/wait"}]),
    "roll": ("make the rolling yield over 25 wafers instead of 10", lambda f: steps(f, "all", "running")[0]["over"] == 25, "changed tables/all/steps/rolling", [put("tables/all/steps/rolling/over", 25)]),
    "since": ("start with the last 60 days instead of october 1", lambda f: f["inputs"][0]["start"] == "today-60d", "changed inputs/since", [put("inputs/since/start", "today-60d")]),
    "limit": ("the upper thickness limit is 103 now", lambda f: f["limits"]["all"]["nm_mean"] == {"low": 95, "high": 103, "target": 100}, "changed limits/all", [put("limits/all/nm_mean/high", 103)]),
    "old-out": ("leave the old plant's tool ETCH09 out everywhere, it's not comparable", no_old, STEP + r"|removed tables/all/steps/old|(changed|added|removed) tables/old_wafers(/steps/\w+)?|(added|changed) left_out",
                [put("tables/all/steps/no_old", {"step": "leave_out", "where": [["tool", "=", "ETCH09"]], "why": "Not comparable"}, after="old")]),
    "column": ("add a column with how far the mean thickness is from 100, and show it per tool", off, STEP + "|" + NEW_CHART,
               [put("tables/all/steps/dist", {"step": "add", "column": "nm_off", "as": "abs([nm_mean] - 100)"}, after="nm"), put("charts/nm_off", shows("Distance from 100 nm", "compare", y="nm_off", group="tool"))]),
    "filter": ("i want to filter by pressure too", lambda f: any(s["column"] == "pressure" and s["table"] in ("all", "sensors") and s["as"] == "range" for s in f["filters"]), r"added filters/\w+|changed filters \(order\)", [put("filters/pressure", {"table": "all", "column": "pressure", "as": "range"})]),
    "rename": ("call the column yield_pct just yield", renamed, r"changed tables/\w+(/steps/\w+)?|changed limits/all|changed charts/\w+", [{"do": "rename", "at": "tables/all/columns/yield_pct", "to": "yield"}]),
    "page": ("put the process page first", lambda f: [p["id"] for p in f["pages"]] == ["process", *(p["id"] for p in BIG["pages"] if p["id"] != "process")], r"changed pages \(order\)", [{"do": "move", "at": "pages/process", "after": None}]),
    "sites": ('show "Thickness by site" only for sites 1 to 3', lambda f: [holds(f["charts"]["nm_by_site"]["chart"].get("where", []), {"site": f"site{i}"}) for i in range(1, 6)] == [True, True, True, False, False], "changed charts/nm_by_site", [put("charts/nm_by_site/chart/where", [["site", "in", ["site1", "site2", "site3"]]])]),
    "sensor": ("also get the gas flow from snowflake, parameter GAS_FLOW, in sccm, and show how it relates to yield", gas, r"changed tables/sensors|changed tables/all/steps/sensors|" + NEW_CHART,
               [put("tables/sensors/from/sql", GAS_SQL), put("tables/sensors/expect/gas_flow", {"kind": "number", "unit": "sccm"}), put("tables/all/steps/sensors/take", ["etched_at", "etch_temp", "pressure", "gas_flow"]), put("charts/gas_yield", shows("Gas flow and yield", "scatter", x="gas_flow", y="yield_pct"))]),
    "partner": ("only keep wafers that have sensor data", lambda f: next(s for s in steps(f, "all", "join") if s["with"] == "sensors")["unmatched"] == "drop", "changed tables/all/steps/sensors", [put("tables/all/steps/sensors/unmatched", "drop")]),
    "input": ("ask for a tool at the start, ETCH01 to ETCH03 or all, and use only its wafers", asked, STEP + r"|added inputs/\w+|changed inputs \(order\)|changed tables/(old_)?wafers|added tables/(old_)?wafers/steps/\w+",
              [put("inputs/tool", {"ask": "Tool", "type": "choice", "choices": ["ETCH01", "ETCH02", "ETCH03"], "empty": "All tools", "start": None}), put("tables/all/steps/only", {"step": "keep", "where": [["tool", "=", "{tool}"]]}, after="old")]),
    "lot-table": ("make a table with one row per tool and lot, with the mean pressure and the number of wafers", grouped, r"added tables/\w+(/steps/\w+)?|changed links/\w+", [put("tables/wafers_by_tool_lot", {"from": {"table": "all"}, "steps": [{"id": "g", "step": "group", "by": ["tool", "lot"], "columns": {"pressure_mean": ["mean", "pressure"], "wafers": ["count"]}}]})]),
    "gauge": ("the gauge now writes 9999 instead of 999 when it fails", lambda f: stays(f, "sites", {"nm": 101.5}) and not stays(f, "sites", {"nm": 9999}), r"changed tables/sites(/steps/bad)?|(added|removed) tables/sites/steps/\w+", [put("tables/sites/steps/bad", {"step": "leave_out", "where": [["nm", "=", 9999]], "why": "9999 is what the gauge writes when it fails"})]),
    "all-out": ("remove the metrology file and everything that uses it", no_metrology, r"removed (tables|charts)/.*|changed tables/(all|lot_process)|changed tables/lot_process/steps/g|changed links/wafer|changed limits/all|(changed|removed) pages.*", [{"do": "remove", "at": "tables/sites", "users": True}]),
    "humidity": ("group everything by humidity", "ask", "", {"ask": "There is no humidity column. Which one do you mean?"}),
    "which": ("change the limit to 90", "ask", "", {"ask": "Which limit: thickness low or high, or yield?"}),
}
CHAIN = ("roll", "color", "drop-chart", "column", "limit", "sensor", "filter", "partner", "page", "since")


def parse(text):
    text = re.sub(r"^```\w*\n|\n?```\s*$", "", text.strip())
    try:
        at = min(i for i in (text.find("["), text.find("{")) if i >= 0)
        d = json.JSONDecoder().raw_decode(text[at:])[0]
    except ValueError:
        return None
    return d[0] if isinstance(d, list) and len(d) == 1 and isinstance(d[0], dict) and "ask" in d[0] else d


def asks(d):
    return isinstance(d, dict) and set(d) == {"ask"}


def judge(task, d, base=BIG):
    """(error for the model or "", right, what differs that didn't have to, the new file)"""
    _, want, may, _ = ASKS[task]
    if asks(d):
        return "", want == "ask", [], base
    if d is None:
        return "That is no valid JSON.", False, [], base
    try:
        new = mfile.edit(base, d)
    except mfile.Bad as e:
        return str(e), False, [], base
    if want == "ask":
        return "", False, [], new
    more = [f"{how} {p}" for how, p in mfile.diff(base, new) if not re.fullmatch(may, f"{how} {p}")]
    try:
        return "", bool(want(new)) and not more, more, new
    except (KeyError, TypeError, AttributeError, IndexError, StopIteration, ValueError):
        return "", False, more, new


def talk(ask, task, base=BIG):
    said = [{"role": "system", "content": FORMAT}, {"role": "user", "content": f"The file:\n{json.dumps(base, ensure_ascii=False)}\n\nRequest: {ASKS[task][0]}"}]
    tries = []
    for _ in range(2):
        text, why = ask(said)
        d = parse(text)
        wrong, ok, more, new = judge(task, d, base)
        tries.append({"text": text[:4000], "done": why, "error": wrong, "also": more})
        if not wrong:
            return {"pass": ok, "first": ok and len(tries) == 1, "silent": not ok and not asks(d), "tries": tries}, new
        said += [{"role": "assistant", "content": text}, {"role": "user", "content": f"{wrong} Nothing was changed. Answer again with the corrected JSON only."}]
    return {"pass": False, "first": False, "silent": False, "tries": tries}, base


def chain(ask):
    """Ten in a row on one file. After a wrong one the right change is made, so that each has its chance."""
    now, rows = BIG, []
    for task in CHAIN:
        row, new = talk(ask, task, now)
        rows.append(row | {"task": task})
        now = new if row["pass"] else mfile.edit(now, ASKS[task][3])
    return {"pass": all(r["pass"] for r in rows), "right": sum(r["pass"] for r in rows), "first": False, "silent": False, "tries": [], "chain": rows}


def run(arm, task, seed, env, folder):
    from mentat import engine, llm
    engine.start()
    os.environ["MENTAT_SEED"] = str(seed)
    began = time.monotonic()

    def ask(said):
        got = llm.chat(llm.body(MODEL, said, 16384, options=llm.chat_options(16384, num_predict=5000)), 420)
        return str(got["message"].get("content") or ""), str(got.get("done_reason"))
    row = chain(ask) if task == "chain" else talk(ask, task)[0]
    row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}
    (folder / "summary.json").write_text(json.dumps(row))
    return row


def step(rows):
    ran, mine = {(r["task"], r["seed"]) for r in rows}, [r for r in rows if r["task"] != "chain"]
    bad, silent = [r for r in mine if not r["pass"]], [r for r in mine if r["silent"]]
    no = len(bad) > 6 or len(silent) > 3
    todo = [("changes", t, s) for s in (42, 43) for t in ASKS if (t, s) not in ran] or [("changes", "chain", s) for s in (42, 43) if ("chain", s) not in ran]
    if todo and not no:
        return todo[0]
    show = [(r["task"], r["seed"], r) for r in bad] + [(f"chain {x['task']}", r["seed"], x) for r in rows if r["task"] == "chain" for x in r["chain"] if not x["pass"]]
    told = "".join(f"\n- {t} {s}: {' / '.join((x['error'] or 'valid, but not what was asked') + ' ' + str(x['also'] or '') + ' ' + x['done'] + ' ' + x['text'][:500] for x in r['tries'])}" for t, s, r in show)
    return (f"Changes to a big file: {'No' if no else 'Yes'}, {len(mine) - len(bad)} of {len(mine)} right, {sum(r['first'] for r in mine)} at the first try, {len(silent)} valid but wrong, "
            f"{sum(r.get('wall_s', 0) for r in mine) / max(1, len(mine)):.0f} s each. Ten in a row: {', '.join(str(r['right']) for r in rows if r['task'] == 'chain') or 'not run'} right.{told}")


def check():
    now = BIG
    for task, (_, want, _, answer) in ASKS.items():
        if judge(task, answer)[:3] != ("", True, []):
            raise ValueError(f"the check refuses the right answer to {task}: {judge(task, answer)[:3]}")
        if want != "ask" and want(BIG):
            raise ValueError(f"{task} is right before anything is done")
    for task in CHAIN:
        if judge(task, ASKS[task][3], now)[:3] != ("", True, []):
            raise ValueError(f"the row of ten breaks at {task}: {judge(task, ASKS[task][3], now)[:3]}")
        now = mfile.edit(now, ASKS[task][3])
    from mentat import engine
    engine.start()
    if not engine.check(MODEL).get("tok_s"):
        raise ValueError("the model doesn't answer")
