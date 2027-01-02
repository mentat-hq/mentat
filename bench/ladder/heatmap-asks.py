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

First run (Jan 2 2027, evals run 53249601218, e88ef7c5): "No", and it used up the one new wording. All 6 heatmaps and all 4 near misses were right with both seeds, and one old request
got worse: "why is thickness low on ETCH02" (why-low) was wrong with both pages on seed 42, and on seed 43 right with the old page and wrong with the new one.
Second and last run, changed after that result and before this run, on Fable's advice: the new wording is one line, and the rest of the page is word for word the old one. why-low
alone is counted over 20 seeds (42 to 61) with both pages, and the new page is worse when it gets at least 5 fewer right. With a request that is right half of the time on both pages,
the old rule said "No" in 44 of 100 runs by chance, this one in 8. Everything else stays as above, and a second "No" ends it.

What it can't say: a loss on why-low of less than about 30 points passes unseen in half of the runs. Two seeds answer nearly alike, so these are 30 requests and not 60, and none of them comes from a real chat.
"""
import json
import runpy
import time
from pathlib import Path

OLD = runpy.run_path(str(Path.cwd() / "bench/ladder/chart-spec.py"))  # the plan runs on the card as a file alone, with the code as its folder
spec, number, category, want = OLD["spec"], OLD["number"], OLD["category"], OLD["want"]
MODEL = "qwen3.8:27b-q3"
ARMS = {"before": {}, "now": {}}
HOURS = 3
SEEDS = (42, 43)
SHAKY, MORE, FEWER = "why-low", range(42, 62), 5  # right or wrong by chance with the old page too, see the second run above
UNDO = (("  heatmap    a colored cell for each pair of two categories, such as a confusion matrix. Needs x (across) and group (down). Counts rows, or give y and stat. A time on x takes per.\n", ""),
        # what named-group.py added later, so that "before" stays the page of that day
        (" only. If the request says that one group is off (\"why is y low on A\"), take compare instead.\n             \"Only A\" is a filter: stay with why and put A in \"where\".\n", " only, so don't name a suspect.\n"),
        ('Example for "why is the width low on line 3": {"chart": "compare", "y": "width_um", "group": "line"}\n', ""))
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
    worse = sorted({t for (a, t, s), r in did.items() if a == "now" and t in OLD["ASKS"] and t != SHAKY and (b := did.get(("before", t, s))) and b["pass"] and not r["pass"]})
    shaky = {a: [r["pass"] for (arm, t, _), r in did.items() if arm == a and t == SHAKY] for a in ARMS}
    left = {a: len(MORE) - len(shaky[a]) for a in ARMS}
    fewer = sum(shaky["before"]) - sum(shaky["now"])
    if fewer - left["now"] >= FEWER:  # also if every seed that is left went the new page's way
        worse.append(SHAKY)
    no = len(missed["heatmaps"]) > 1 or missed["near"] or worse
    if not no:
        for s in SEEDS:
            for t in [*NEW, *NEAR, *(t for t in OLD["ASKS"] if t != SHAKY)]:
                for a in ("before", "now") if t in OLD["ASKS"] else ("now",):
                    if (a, t, s) not in did:
                        return a, t, s
        if fewer + left["before"] >= FEWER:  # else no seed that is left can make it worse
            for s in MORE:
                for a in ("before", "now"):
                    if (a, SHAKY, s) not in did:
                        return a, SHAKY, s
    old = {a: [r["pass"] for (arm, t, _), r in did.items() if arm == a and t in OLD["ASKS"]] for a in ARMS}
    told = "".join(f"\n- {a} {t} {s}: {' / '.join((x['error'] or 'valid') + ' ' + x['text'] for x in r['tries'])}" for (a, t, s), r in did.items() if not r["pass"])
    return (f"Heatmap on Qwen's page: {'No' if no else 'Yes'}. Requests for a heatmap missed: {', '.join(missed['heatmaps']) or 'none'} (of {len(NEW)}); near misses lost: {', '.join(missed['near']) or 'none'} "
            f"(of {len(NEAR)}); old requests worse: {', '.join(worse) or 'none'}; old requests right: before {sum(old['before'])} of {len(old['before'])}, now {sum(old['now'])} of {len(old['now'])}; {SHAKY} alone: before {sum(shaky['before'])} of {len(shaky['before'])}, now {sum(shaky['now'])} of {len(shaky['now'])}.{told}")


def check():
    pages()
    OLD["check"]()
