"""Does Qwen pick a heatmap when one is asked for, and does everything else stay as it was? (rule written Jan 2 2027, before any run; ends January 6 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/heatmap-asks.py -f code=FULL_COMMIT_ID -f run=heatmap-asks -f tier=4060ti -f cap=1

Question: with the line "heatmap" on the page that Qwen reads about charts, are heatmaps described right, and does no other request change its kind of chart?
Bar: all three. Of 6 requests for a heatmap at least 5 are right, each with both seeds. Of 4 requests that only sound like one, all 4 stay another chart with a valid description, with both seeds.
     Of chart-spec.py's 20 requests none that the old page answered right gets a wrong one, with both seeds.
Baseline: the same page without the heatmap (UNDO below takes it out), on the same card and seeds, each request right before its run with the new page.
Code: 535a52b6 and the heatmap on top of it, the full id is given when the run starts

An invalid description gets mentat's message once and one more try, as in chart-spec.py, whose requests, checker and seeds 42 and 43 this takes (that plan's own seeds, not the data score's).
"No" as soon as one of the three can't be reached any more. Then the line gets one new wording and this runs once again; after a second "No" the line leaves the page, and the
heatmap stays in the Chart Builder alone. "Yes": the line stays.
What it can't say: two seeds answer nearly alike, so these are 30 requests and not 60, and none of them comes from a real chat.
"""
import json
import runpy
import time
from pathlib import Path

OLD = runpy.run_path(str(Path.cwd() / "bench/ladder/chart-spec.py"))  # the plan runs on the card as a file alone, with the code as its folder
spec, number, category, want = OLD["spec"], OLD["number"], OLD["category"], OLD["want"]
MODEL = "qwen3.8:27b-q3"
ARMS = {"before": {}, "now": {}}
HOURS = 2
SEEDS = (42, 43)
UNDO = (("  heatmap    two categories against each other as colored cells, such as a confusion matrix. Needs x (across) and group (down). Counts rows, or give y and stat.\n", ""),
        ("(bar, heatmap and line;", "(bar and line;"), ("(line, bar, heatmap and control over time)", "(line, bar and control over time)"))
Column = spec.Column
FILES = OLD["FILES"] | {
    "predictions.csv": {"image": Column("text", False, 890, 0, "", "", None), "actual": category("center", "edge ring", "local", "none", "scratch"),
                        "predicted": category("center", "edge ring", "local", "none", "scratch"), "confidence": number("0.31", "0.99"), "line": category("A", "B")},
    "defects.csv": {"found_at": Column("time", False, 2400, 0, "2026-09-01 00:10", "2026-11-28 23:50", None), "press": category(*(f"P{i:02}" for i in range(1, 13))),
                    "shift": category("day", "evening", "night"), "defect": category("burr", "crack", "dent", "scratch", "stain"), "depth_um": number("1.2", "48.0"), "yield_pct": number("71.0", "98.5")},
}


def either(a, b, **more):
    """Two columns on the two sides of a heatmap, whichever way round."""
    return [want("heatmap", x=a, group=b, **more), want("heatmap", x=b, group=a, **more)]


ANY = (None, "image", "actual", "predicted", "line", "found_at", "press", "shift", "defect")
COUNT = {"stat": ("count", None), "y": ANY}  # a count of rows may name a column
NEW = {  # for a heatmap
    "matrix": ("predictions.csv", "confusion matrix of predicted vs actual", either("actual", "predicted", **COUNT)),
    "mix-up": ("predictions.csv", "which classes does the model mix up with each other?", either("actual", "predicted", **COUNT)),
    "weeks": ("defects.csv", "heatmap of the yield by press and week", [want("heatmap", x="found_at", group="press", y="yield_pct", per="week", stat=("mean", None))]),
    "how-often": ("defects.csv", "heat map, how often does each defect come up on each press", either("defect", "press", **COUNT)),
    "colored": ("defects.csv", "mean depth for every combination of shift and defect, as a colored table", either("shift", "defect", y="depth_um", stat=("mean", None))),
    "tools-down": ("lots.csv", "heatmap of median thickness, tools down the side and parts across", [want("heatmap", x="part", group="tool", y="thickness_nm", stat="median")]),
}
NEAR = {  # that only sound like one
    "per-week": ("defects.csv", "yield per press per week", [want(c, x="found_at", group="press", y="yield_pct", per="week", stat=("mean", None)) for c in ("line", "bar")]),
    "differ": ("defects.csv", "do the presses differ in depth?", [want("compare", y="depth_um", group="press", x=("found_at", "shift", "defect", None), per=("hour", "day", "week", "month", None))]),
    "by-shift": ("defects.csv", "how many of each defect, split by shift", [want("bar", x="defect", group="shift", stat=("count", None))]),
    "why": ("defects.csv", "why is the yield so low?", [want("why", y="yield_pct")]),
}
ASKS = {**OLD["ASKS"], **NEW, **NEAR}
OLD["talk"].__globals__.update(ASKS=ASKS, FILES=FILES)


def pages():
    now = before = spec.PAGE
    for new, old in UNDO:
        if before.count(new) != 1:
            raise ValueError(f"the page has changed: {new[:40]}")
        before = before.replace(new, old)
    return {"before": before, "now": now}


def run(arm, task, seed, env, folder):
    import os

    from mentat import engine, llm
    engine.start()
    os.environ["MENTAT_SEED"] = str(seed)
    OLD["talk"].__globals__["PAGE"] = pages()[arm] + "Reply with the JSON object only."
    began = time.monotonic()
    row = OLD["talk"](lambda m: str(llm.chat(llm.body(MODEL, m, 8192), 300)["message"].get("content") or ""), task)
    if task in NEAR:
        row["pass"] = not row["tries"][-1]["error"] and "heatmap" not in row["tries"][-1]["text"]
    row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}
    (folder / "summary.json").write_text(json.dumps(row))
    return row


def step(rows):
    did = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    missed = {name: sorted({t for (a, t, _), r in did.items() if a == "now" and t in some and not r["pass"]}) for name, some in (("heatmaps", NEW), ("near", NEAR))}
    worse = sorted({t for (a, t, s), r in did.items() if a == "now" and t in OLD["ASKS"] and (b := did.get(("before", t, s))) and b["pass"] and not r["pass"]})
    no = len(missed["heatmaps"]) > 1 or missed["near"] or worse
    if not no:
        for s in SEEDS:
            for t in [*NEW, *NEAR, *OLD["ASKS"]]:
                for a in ("before", "now") if t in OLD["ASKS"] else ("now",):
                    if (a, t, s) not in did:
                        return a, t, s
    old = {a: [r["pass"] for (arm, t, _), r in did.items() if arm == a and t in OLD["ASKS"]] for a in ARMS}
    told = "".join(f"\n- {a} {t} {s}: {' / '.join((x['error'] or 'valid') + ' ' + x['text'] for x in r['tries'])}" for (a, t, s), r in did.items() if not r["pass"])
    return (f"Heatmap on Qwen's page: {'No' if no else 'Yes'}. Requests for a heatmap missed: {', '.join(missed['heatmaps']) or 'none'} (of {len(NEW)}); near misses lost: {', '.join(missed['near']) or 'none'} "
            f"(of {len(NEAR)}); old requests worse: {', '.join(worse) or 'none'}; old requests right: before {sum(old['before'])} of {len(old['before'])}, now {sum(old['now'])} of {len(old['now'])}.{told}")


def check():
    pages()
    OLD["check"]()
