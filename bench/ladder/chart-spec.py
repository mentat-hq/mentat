"""Can Qwen write the short description that mentat's charts are computed from, now that it can also ask "why" and map a wafer? (rule of Dec 30 2026, written before any run with it; ends Jan 6)

Question: does Qwen still write chart descriptions right once the page it reads also has wafer maps, and does it write those for maps right?
Bar: "Yes" with all 40 of the older ones and at least 9 of the 10 maps right after at most one message, "No" with anything less
Baseline: 40 of 40 at the first try on Dec 28 (evals run 52343987769), with a page that had no wafer maps
Code: 0122487, the commit of main it was written on

Five asks for maps join the twenty from then. The page, the check and its messages are mentat's own (src/mentat/erg/spec.py).

Twenty-five requests as people type them, each with only that page and the list of columns, seeds 42 and 43. Nothing is computed: a checker reads the
description. An invalid one gets its error message once and one more try.
- "Yes": all 40 of the older ones right after at most one message, and at least 9 of the 10 maps. Then wafer maps stay, and this plan is done.
- "No": anything worse, said as soon as it is clear. Then the kind "wafer" is deleted. There is no second run.
How many were right at the first try is said too. One 4060 Ti, $1 at most:
    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/chart-spec.py -f code=FULL_COMMIT_ID -f run=chart-spec -f tier=4060ti -f cap=1
"""
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))  # a rented card runs a copy of this file, from the checkout
from mentat.erg import spec  # noqa: E402
from mentat.erg.columns import Column  # noqa: E402

MODEL = "qwen3.8:27b-q3"
ARMS = {"page": {}}
HOURS = 2
PAGE = spec.PAGE + "Reply with the JSON object only."


def number(low, high):
    return Column("number", False, 900, 0, low, high, None)


def whole(low, high):
    return Column("number", True, high - low + 1, 0, str(low), str(high), [str(i) for i in range(low, high + 1)])


def category(*values):
    return Column("category", False, len(values), 0, values[0], values[-1], list(values))


FILES = {
    "lots.csv": {"lot": Column("text", False, 960, 0, "", "", None), "started": Column("time", False, 960, 0, "2026-10-05 06:10", "2026-12-14 21:40", None),
                 "tool": category("ETCH01", "ETCH02", "ETCH03", "ETCH04"), "chamber": category("A", "B"), "part": category("P1", "P2", "P3", "P4"),
                 "batch": category(*(f"L204{i}" for i in range(1, 9))), "thickness_nm": number("84.1", "99.7"), "pressure_mtorr": number("38.2", "61.0"),
                 "temp_c": number("61.3", "68.8"), "yield_sort_pct": number("71.2", "97.9"), "yield_final_pct": number("65.0", "96.1"), "result": category("fail", "pass")},
    "wafers.csv": {"lot": category("L2041"), "wafer": whole(1, 25), "die_x": whole(-14, 14), "die_y": whole(-11, 11), "thickness_nm": number("84.1", "99.7"),
                   "leak_na": number("0.4", "18.2"), "result": category("fail", "pass")},
    "bins.csv": {"lot": category("L2041"), "wafer": whole(1, 25), "die_x": whole(-14, 14), "die_y": whole(-11, 11), "bin": whole(1, 8)},
}
FIELDS = ("chart", "y", "x", "group", "stat", "per", "unit", "dates", "value", "pass")


def want(chart, where=(), **fields):
    return {"chart": chart, "where": [list(w) for w in where], **fields}


def groups(where=(), **fields):
    """A comparison, over time as well or not: both answer it."""
    return want("compare", where, **fields, x=("started", None), per=("hour", "day", "week", "month", None))


def wafer(number, value, good=None):
    """The map of one wafer. Swapped axes would mirror it; naming the file's only lot does no harm."""
    return [want("wafer", [("wafer", "=", number), *lot], x="die_x", y="die_y", value=value, **{"pass": good}) for lot in ((), [("lot", "=", "L2041")])]


ASKS = {  # file, request, the descriptions that answer it; a tuple holds the values that are fine
    "why-bad": ("lots.csv", "why is the thickness going bad?", [want("why", y="thickness_nm")]),
    "why-low": ("lots.csv", "why is thickness low on ETCH02", [groups(y="thickness_nm", group="tool")]),
    "related": ("lots.csv", "what is related to the final yield", [want("why", y="yield_final_pct")]),
    "behind": ("lots.csv", "whats behind the pressure problems? only look at lots since december 1", [want("why", [("started", ">=", "2026-12-01")], y="pressure_mtorr")]),
    "vague": ("lots.csv", "the numbers look off, why is this happening?", ["ask", want("why")]),  # without y mentat asks which one
    "within": ("lots.csv", "compare thickness between the parts, within each batch", [want("compare", y="thickness_nm", x="batch", group="part")]),
    "chambers": ("lots.csv", "is there a difference in temperature between the chambers?", [groups(y="temp_c", group="chamber")]),
    "dots": ("lots.csv", "pressure vs thickness, every point, color by tool", [want("scatter", x="pressure_mtorr", y="thickness_nm", group="tool"), want("scatter", y="pressure_mtorr", x="thickness_nm", group="tool")]),
    "spread": ("lots.csv", "how is the final yield distributed", [want("histogram", y="yield_final_pct")]),
    "failed": ("lots.csv", "how many lots failed per tool", [want("bar", [("result", "=", "fail")], x="tool", stat=("count", None), y=("lot", "result", None))]),
    "median": ("lots.csv", "median thickness per part as bars", [want("bar", x="part", y="thickness_nm", stat="median")]),
    "since": ("lots.csv", "trend of final yield since december 1, one line per part", [want("line", [("started", ">=", "2026-12-01")], x="started", y="yield_final_pct", group="part", stat=("mean", None), per=("day", "week", None))]),
    "typo": ("lots.csv", "thicknes by tool but only chamber A pls", [groups([("chamber", "=", "A")], y="thickness_nm", group="tool")]),
    "two-tools": ("lots.csv", "thickness on ETCH02 and ETCH03 only, side by side", [groups([("tool", "in", ["ETCH02", "ETCH03"])], y="thickness_nm", group="tool")]),
    "which-yield": ("lots.csv", "what's the yield per tool", ["ask"]),
    "no-column": ("lots.csv", "show me the humidity per tool", ["ask"]),
    "drives": ("lots.csv", "does temperature drive the thickness?", [want("scatter", x="temp_c", y="thickness_nm", group=("tool", None))]),
    "weekly": ("lots.csv", "average sort yield per week", [want("line", x="started", y="yield_sort_pct", per="week", stat=("mean", None)), want("bar", x="started", y="yield_sort_pct", per="week", stat=("mean", None))]),
    "without": ("lots.csv", "histogram of pressure split by chamber, without the ETCH04 readings", [want("histogram", [("tool", "!=", "ETCH04")], y="pressure_mtorr", group="chamber")]),
    "steady": ("lots.csv", "which tool has the most spread in final yield", [want("histogram", y="yield_final_pct", group="tool"), groups(y="yield_final_pct", group="tool")]),
    "map-fails": ("wafers.csv", "where on wafer 3 do the dies fail?", wafer(3, "result", (None, "pass"))),
    "map-value": ("wafers.csv", "wafer map of the thickness for wafer 7", wafer(7, "thickness_nm")),
    "map-bin": ("bins.csv", "bin map of wafer 12, bin 1 is good", wafer(12, "bin", (1, "1"))),
    "map-edge": ("wafers.csv", "is the leakage on wafer 5 worse at the edge than in the middle?", wafer(5, "leak_na")),
    "map-scratch": ("wafers.csv", "any scratch or ring on wafer 21?", wafer(21, "result", (None, "pass"))),
}
MAPS = [t for t in ASKS if t.startswith("map-")]


def problem(d, columns):
    """What is wrong with this description, as mentat says it; empty if nothing is."""
    return "" if isinstance(d, dict) and isinstance(d.get("ask"), str) and d["ask"].strip() else spec.problem(d, columns)


def right(d, answers, columns):
    def rows(where):  # the values kept of a category, else the filter itself
        out = []
        for c, op, v in where or []:
            if columns[c].kind == "category":
                out.append((c, *(x for x in columns[c].values if spec._passes(where, c, x, columns[c]))))
            else:
                day = {">": 1}.get(op, 0) if columns[c].kind == "time" and len(str(v)) == 10 else 0  # after the 30th is from the 1st on
                out.append((c, ">=" if day else "=" if op == "in" and len(v) == 1 else op, str(datetime.date.fromisoformat(str(v)) + datetime.timedelta(day)) if day else str(v[0] if op == "in" and len(v) == 1 else v)[:10]))
        return set(out)

    def fits(a):
        return all(d.get(f) in (v if isinstance(v, tuple) else (v,)) for f, v in ((f, a.get(f)) for f in FIELDS)) and rows(d.get("where")) == rows(a["where"])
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
    said, tries = [{"role": "system", "content": PAGE}, {"role": "user", "content": f"{file} has these columns:\n{spec.listed(columns)}\n\nRequest: {request}"}], []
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
    todo = [(t, s) for s in (42, 43) for t in [*MAPS, *(t for t in ASKS if t not in MAPS)] if (t, s) not in ran]
    bad, silent = [r for r in rows if not r["pass"]], [r["task"] for r in rows if r["silent"]]
    maps = sum(r["task"] in MAPS for r in bad)
    no = maps > 1 or len(bad) > maps
    if todo and not no:
        return "page", *todo[0]
    told = "".join(f"\n- {r['task']} {r['seed']}: {' / '.join((t['error'] or 'valid, but not what was asked') + ' ' + t['text'] for t in r['tries'])}" for r in bad)
    return (f"Chart descriptions: {'No' if no else 'Yes'}, {len(rows) - len(bad)} of {len(rows)} right, {sum(r['first'] for r in rows)} at the first try, "
            f"{len(silent)} valid but wrong, {sum(r.get('wall_s', 0) for r in rows) / len(rows):.0f} s each.{told}")


def check():
    from mentat import engine
    engine.start()
    if not engine.check(MODEL):
        raise ValueError("the model doesn't answer")
