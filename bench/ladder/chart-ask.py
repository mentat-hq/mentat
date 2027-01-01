"""Can Qwen change the chart on the screen from one sentence, without thinking first? (rule of Jan 1 2027, before any run; ends January 8)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/chart-ask.py -f code=FULL_COMMIT_ID -f run=chart-ask -f tier=4060ti -f cap=1

Question: in the Chart Builder a sentence such as "by part instead" goes to Qwen with the chart on the screen (src/mentat/chartask.py). Does the right chart come back?
Bar: 42 of 46 right after at most one message, and at most 2 valid but wrong ones, which nobody would be told about, not both of one request.
Baseline: a new chart from a sentence, 40 of 40 at the first try with the same page (chart-spec.py, evals run 52343987769), with thinking. Changing one has no score yet.
Code: main at eacedd9f and this branch's chartask.py. The page, the check, the message after a mistake and the call are mentat's own: each request goes
through chartask.told() on a real file, so what the builder refuses counts as not right.

Twenty-three requests as people type them, one on an empty screen and two on a long table, seeds 42 and 43 first, 44 and 45 in the second run. Nothing is drawn: a checker reads the description.
Fable read this plan before the run.
- "Yes": the box stays under the chart, and goes on with the Chart Builder.
- "No", said as soon as it is clear (5 wrong, 3 valid but wrong, or one request valid but wrong twice): the text for Qwen changes once, or it may think, and this runs once
  more with other seeds. After a second "No" the box is deleted.
First run (Jan 1 2027, evals run 53164997019, f93fa1b4, $0.03): No, stopped at 27 of 30 right with 3 valid but wrong. Another type of chart lost its group, "by chamber"
became a split, and "sort yield" was read as a verb. The text for Qwen changed once, and seeds 44 and 45 decide for good; requests, answers and bar stay as they were.
How long an answer takes is said too; over 10 s on this card in the middle would be a reason to look at it before the builder is switched on.
"""
import csv
import datetime
import importlib.util
import json
import os
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))  # a rented card runs a copy of this file from elsewhere, in the repo's folder
from mentat import chartask  # noqa: E402
from mentat.erg import data  # noqa: E402

_s = importlib.util.spec_from_file_location("chart_spec", "bench/ladder/chart-spec.py")
OLD = importlib.util.module_from_spec(_s)
_s.loader.exec_module(OLD)
OLD.FIELDS = (*OLD.FIELDS, "split", "by")
want = OLD.want
MODEL = "qwen3.8:27b-q3"
ARMS = {"ask": {}}
HOURS = 2
TOOLS = {"chart": "compare", "y": "thickness_nm", "group": "tool"}
LINE = {"chart": "line", "x": "started", "y": "yield_final_pct", "group": "part"}
LONG = {"chart": "compare", "y": "value", "group": "tool", "where": [["parameter", "=", "thickness_nm"]]}
STEP = ("hour", "day", "week", "month", None)
A = ("chamber", "=", "A")
PICKED = ["started", "within", [[f"2026-{m:02}-03", f"2026-{m:02}-{d:02}"] for m, d in ((10, 20), (11, 11), (12, 9))]]  # as picked by hand


def thick(where=(), **more):
    return want("compare", where, **{"y": "thickness_nm", "group": "tool"} | more)


def long(what, **more):
    return want("compare", [("parameter", "=", what)], **{"y": "value", "group": "tool"} | more)


ASKS = {  # the chart on the screen, what is asked (and after a question of Qwen's the answer), the charts that are right
    "group": (TOOLS, "by part instead", [thick(group="part")]),
    "only": (TOOLS, "only chamber A", [thick([A])]),
    "y": (TOOLS, "pressure instead of thickness", [thick(y="pressure_mtorr")]),
    "split": (TOOLS, "one chart per chamber", [thick(split="chamber")]),
    "month": (TOOLS, "one chart per month", [thick(split="started", by="month")]),
    "time": (TOOLS, "show it over time", [thick(x="started", per=STEP), want("line", x="started", y="thickness_nm", group="tool", per=STEP, stat=("mean", None))]),
    "histogram": (TOOLS, "as a histogram pls", [want("histogram", y="thickness_nm", group="tool")]),
    "unfilter": ({**TOOLS, "where": [[*A]]}, "all chambers again", [thick(), thick([("chamber", "in", ["A", "B"])])]),
    "without": ({**TOOLS, "where": [[*A]]}, "drop etch04", [thick([A, ("tool", "!=", "ETCH04")])]),
    "unsplit": ({**TOOLS, "split": "part"}, "back to one chart", [thick()]),
    "week": (LINE, "weekly", [want("line", x="started", y="yield_final_pct", group="part", per="week", stat=("mean", None))]),
    "two": (TOOLS, "pressure vs temperature", [want("scatter", x=x, y=y, group=("tool", None)) for x, y in (("pressure_mtorr", "temp_c"), ("temp_c", "pressure_mtorr"))]),
    "which": (TOOLS, "yield instead", ["ask"]),
    "answer": (TOOLS, ("yield instead", {"ask": "Which yield do you mean?", "columns": ["yield_sort_pct", "yield_final_pct"]}, "the final one"), [thick(y="yield_final_pct")]),
    "why": (TOOLS, "what causes the thin ones?", [want("why")]),
    "since": ({**LINE, "where": [[*A]]}, "only since december 1", [want("line", [A, ("started", ">=", "2026-12-01")], x="started", y="yield_final_pct", group="part", per=STEP, stat=("mean", None))]),
    "missing": (TOOLS, "humidity per tool", ["ask"]),
    "control": (TOOLS, "make it a control chart", [want("control", x="started", y="thickness_nm", group=("tool", None), per=STEP)]),
    "swap": ({**TOOLS, "split": "part"}, "swap tool and part", [thick(group="part", split="tool")]),
    "by-hand": ({**TOOLS, "where": [PICKED]}, "by chamber", [thick([PICKED], group="chamber")]),
    "empty": (None, "sort yield by part", [want("compare", y="yield_sort_pct", group="part")]),
    "long-y": (LONG, "pressure instead", [long("pressure_mtorr")]),
    "long-split": (LONG, "one chart per chamber", [long("thickness_nm", split="chamber")]),
}
FILES = {}


def files():
    """lots.csv as in chart-spec.py, with readings, and the same as a long table."""
    if not FILES:
        r, at, folder = random.Random(5), datetime.datetime(2026, 10, 5, 6, 10, tzinfo=datetime.UTC), Path(tempfile.mkdtemp(prefix="chart-ask-"))
        rows = []
        for i in range(960):
            at += datetime.timedelta(minutes=r.uniform(60, 152))
            rows.append({"lot": f"L{30000 + i}", "started": f"{at:%Y-%m-%d %H:%M}", "tool": f"ETCH0{r.randint(1, 4)}", "chamber": r.choice("AB"), "part": f"P{r.randint(1, 4)}", "batch": f"L204{1 + i // 120}",
                         "thickness_nm": f"{r.gauss(92, 2):.1f}", "pressure_mtorr": f"{r.gauss(50, 3):.1f}", "temp_c": f"{r.gauss(65, 1):.1f}", "yield_sort_pct": f"{min(99, r.gauss(90, 3)):.1f}",
                         "yield_final_pct": f"{min(99, r.gauss(87, 4)):.1f}", "result": "fail" if r.random() < 0.08 else "pass"})
        measured = ("thickness_nm", "pressure_mtorr", "temp_c", "yield_final_pct")
        readings = [{k: row[k] for k in ("lot", "started", "tool", "chamber", "part")} | {"parameter": p, "value": row[p]} for row in rows for p in measured]
        for name, some in (("lots.csv", rows), ("readings.csv", readings)):
            with (folder / name).open("w", newline="") as f:
                w = csv.DictWriter(f, some[0])
                w.writeheader()
                w.writerows(some)
            FILES[name] = folder / name
    return FILES


def talk(ask, task):
    """One request through the builder's own way. ask(messages) gives the model's text."""
    screen, said, answers = ASKS[task]
    path, tries = files()["readings.csv" if task.startswith("long") else "lots.csv"], []
    turns = [said] if isinstance(said, str) else [t if isinstance(t, str) else json.dumps(t) for t in said]

    def heard(messages):
        text = ask(messages)
        tries.append({"text": text[:400], "error": messages[-1]["content"] if tries else ""})
        return text
    got = chartask.told(path, {"now": screen, "talk": [{"text": t} for t in turns]}, None, lambda: False, heard)
    d = got.get("what") or ({"chart": "why"} if got.get("why") == chartask.WHY else {"ask": got["ask"]} if "ask" in got else None)
    ok = d is not None and OLD.right(d, answers, data.table(path).columns)
    return {"pass": ok, "first": ok and len(tries) == 1, "silent": not ok and "what" in got, "tries": tries}


def run(arm, task, seed, env, folder):
    from mentat import engine
    engine.start()
    os.environ["MENTAT_SEED"] = str(seed)
    began = time.monotonic()
    row = talk(lambda m: chartask.reply(MODEL, m, lambda: False), task)
    row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}
    (folder / "summary.json").write_text(json.dumps(row))
    return row


def step(rows):
    ran = {(r["task"], r["seed"]) for r in rows}
    todo = [(t, s) for s in (44, 45) for t in ASKS if (t, s) not in ran]
    bad, silent = [r for r in rows if not r["pass"]], [r["task"] for r in rows if r["silent"]]
    no = len(bad) > 4 or len(silent) > 2 or len(set(silent)) < len(silent)
    if todo and not no:
        return "ask", *todo[0]
    told = "".join(f"\n- {r['task']} {r['seed']}: " + " / ".join((t["error"] + " " + t["text"]).strip() for t in r["tries"]) for r in bad)
    return (f"Changing a chart: {'No' if no else 'Yes'}, {len(rows) - len(bad)} of {len(rows)} right, {sum(r['first'] for r in rows)} at the first try, "
            f"{len(silent)} valid but wrong, {statistics.median(r.get('wall_s', 0) for r in rows):.1f} s in the middle, {max(r.get('wall_s', 0) for r in rows):.0f} s at most.{told}")


def check():
    """The files are read as they are meant, and the model replies."""
    from mentat import engine
    table = data.table(files()["readings.csv"])
    if not (table.tall and table.tall.sure and table.tall.parameter == "parameter"):
        raise ValueError("readings.csv isn't read as a long table")
    engine.start()
    if not engine.check(MODEL):
        raise ValueError("the model doesn't answer")
