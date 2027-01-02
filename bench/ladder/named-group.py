"""Does "why is thickness low on ETCH02" get a comparison of the tools instead of a search for causes? (rule written Jan 2 2027, before any run; ends January 6 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/named-group.py -f code=FULL_COMMIT_ID -f run=named-group -f tier=4060ti -f cap=1

Question: when a request names the group that is off, does Qwen compare it with the others once the page says so, and does it still search when no group is named?
Bar: all four. "why is thickness low on ETCH02" is right with at least 6 of 8 seeds. Of 8 other requests that name a group, with 2 seeds each, at least 13 of 16 are right, and no fewer than before.
     Of 35 requests that the change isn't about, with 2 seeds each, none gets worse: one that is newly wrong runs on 8 more seeds with both pages, and is worse if the new one has at least 3 fewer right.
     Of 9 whole chats at least 8 are right, and no fewer than before.
Baseline: mentat before the change, made on the card by taking the lines in UNDO out. It had "why is thickness low on ETCH02" right in 2 of 14 (evals run 53254824020), always a "why" otherwise.
Code: b9d2075 and this branch's change to erg/spec.py and erg/tool.py; the full id is given when the run starts

Why it matters: the search names the strongest cause in the whole file. If ETCH02 isn't low at all and another step is, its answer never mentions ETCH02, and nobody learns that
the question was wrong. If ETCH02 is low, the comparison says by how much, and no more.
Descriptions: each with the page and a list of columns, an invalid one gets its message once and one more try (chart-spec.py). The old page is tried with the named groups, and wherever the new one is wrong.
It gets today's error message, which favours it. Chats: the whole of mentat on made-up files, both versions in turn. Three of the six that name a group name one that isn't off.
A chat is right when its answer holds the first line of mentat's own comparison by that column (or of its search, in the three that name no group off, one of them the data score's own question on a practice file).
"No" as soon as one of the four can't be reached. Then there is one more try, with a new wording or with Fable's design ("why" takes the named column as "group", and mentat itself puts the comparison
before the search), on other seeds; after a second "No" the change is deleted.
"Yes": it stays, once the chats are read. What it can't say: a chat that holds the right line can still add a wrong sentence, which only reading shows. Two seeds answer nearly alike.
The descriptions see the page alone, as in the plans before; the chat tool's own example (LAST in tool.py) and the new error message are tried by the chats only. Fable read this plan before the run.
"""
import datetime
import json
import os
import random
import runpy
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))  # a rented card runs a copy of this file from elsewhere, in the repo's folder
HEAT, CONTROL = (runpy.run_path(str(Path.cwd() / f"bench/ladder/{name}.py")) for name in ("heatmap-asks", "control-charts"))
OLD, spec, want = HEAT["OLD"], HEAT["spec"], HEAT["want"]
MODEL = "qwen3.8:27b-q3"
ARMS = {"before": {}, "now": {}}
HOURS = 3
FIRST = 42
SHAKY, MANY, ENOUGH, NAMED_ENOUGH, CHATS_ENOUGH = "why-low", 8, 6, 13, 8
SEEDS = (FIRST, FIRST + 1)
AGAIN, FEWER = range(FIRST + 2, FIRST + 10), 3
BEFORE = Path.home() / "src-before"
UNDO = (
    ("erg/spec.py", " only. If the request says that one group is off (\"why is y low on A\"), take compare instead.\n             \"Only A\" is a filter: stay with why and put A in \"where\".\n", " only, so don't name a suspect.\n"),
    ("erg/spec.py", 'Example for "why is the width low on line 3": {"chart": "compare", "y": "width_um", "group": "line"}\n', ""),
    ("erg/spec.py", """ + (' Leave "group" out to search everything. Only if the request says that one group is off, take "compare".' if (chart, f) == ("why", "group") else "")""", ""),
    ("erg/tool.py", ' For "why is X low on A": {"chart": "compare", "y": "X", "group": "the column that holds A"}.', ""),
)
FILES = CONTROL["FILES"] | HEAT["FILES"]


def compare(y, group, where=()):
    """Alone or within another column, over any time."""
    return [want("compare", where, y=y, group=group, x=(None, "started", "found_at", "measured_at", "measured", "part", "chamber", "tool", "batch", "shift", "press", "machine", "site", "defect", "line"), per=(None, "hour", "day", "week", "month"))]


NAMED = {  # a group that is said to be off
    "thicker": ("lots.csv", "why does ETCH04 run thicker than it should", compare("thickness_nm", "tool")),
    "chamber": ("lots.csv", "pressure is high on chamber B, why?", compare("pressure_mtorr", "chamber")),
    "on-tool": ("lots.csv", "whats wrong with ETCH01, its final yield is much lower than on the others", compare("yield_final_pct", "tool")),
    "batch": ("lots.csv", "temperature too high in batch L2045. why", compare("temp_c", "batch")),
    "deep": ("defects.csv", "why do we get such deep defects on press P07", compare("depth_um", "press")),
    "night": ("defects.csv", "yield drops on the night shift, what's the reason?", compare("yield_pct", "shift")),
    "shafts": ("parts.csv", "M2 makes shafts that are too thick, any idea why?", compare("diameter_mm", "machine")),
    "cvd": ("sites.csv", "why are the CVD3 readings so low", compare("thickness_nm", "tool")),
}
SEARCH = {  # no group is off by name: a column, or the rows to look at
    "only-night": ("defects.csv", "only look at the night shift: why is the yield bad?", [want("why", [("shift", "=", "night")], y="yield_pct")]),
    "only-part": ("lots.csv", "for part P2 only, what is related to the sort yield?", [want("why", [("part", "=", "P2")], y="yield_sort_pct")]),
    "could-be": ("lots.csv", "what causes the low thickness? could be the tool, the part or the chamber", [want("why", y="thickness_nm")]),
    "no-idea": ("lots.csv", "something makes the final yield go bad and I have no idea what", [want("why", y="yield_final_pct")]),
    "which": ("lots.csv", "what step, tool or setting is behind the low pressure", [want("why", y="pressure_mtorr")]),
    "drift": ("parts.csv", "diameter is getting worse, whats behind it", [want("why", y="diameter_mm")]),
}
REST = SEARCH | {t: a for t, a in HEAT["ASKS"].items() if t != SHAKY}
ASKS = HEAT["ASKS"] | NAMED | SEARCH
OLD["talk"].__globals__.update(ASKS=ASKS, FILES=FILES)


def undo(name, text):
    for file, now, was in UNDO:
        if file == name:
            if text.count(now) != 1:
                raise ValueError(f"{name} doesn't hold what the change added: {now[:40]}")
            text = text.replace(now, was)
    return text


def page(arm):
    if arm == "now":
        return spec.PAGE
    text = undo("erg/spec.py", (Path.cwd() / "src/mentat/erg/spec.py").read_text())
    return text.split('PAGE = """', 1)[1].split('"""', 1)[0]


# ---- whole chats

def made(seed, n, step, columns):
    """n rows in order of time. `columns` maps a name to its values, or to (mean, spread, {value of a column: shift})."""
    r, at = random.Random(seed), datetime.datetime(2026, 10, 5, 6, tzinfo=datetime.UTC)
    for i in range(n):
        at += datetime.timedelta(hours=r.uniform(0.5 * step, 1.5 * step))
        row = {"id": f"N{3000 + i}", "started": f"{at:%Y-%m-%d %H:%M}"}
        for name, c in columns.items():
            row[name] = r.choice(c) if isinstance(c, list) else f"{r.gauss(c[0], c[1]) + sum(by for value, by in c[2].items() if value in row.values()):.3f}"
        yield row


def lots(seed, thickness, pressure):
    return list(made(seed, 480, 3, {"deposition": ["CVD1", "CVD2", "CVD3"], "tool": ["ETCH01", "ETCH02", "ETCH03", "ETCH04"], "chamber": ["A", "B"],
                                    "thickness_nm": (90, 2, thickness), "pressure_mtorr": (50, 3, pressure)}))


def parts(seed, diameter, finish):
    return list(made(seed, 400, 2, {"bar_stock": ["S1", "S2", "S3"], "machine": ["M1", "M2", "M3", "M4"], "shift": ["day", "late", "night"],
                                    "diameter_mm": (12, 0.02, diameter), "roughness_um": (0.8, 0.1, finish)}))


CHATS = {  # file, rows, message, chart, the measurement, its group
    "chat-low": ("lots.csv", lots(5, {"CVD2": -3, "ETCH02": -1.5}, {}), "why is thickness_nm low on ETCH02? its in lots.csv", "compare", "thickness_nm", "tool"),
    "chat-not-low": ("lots.csv", lots(20, {"CVD2": -3}, {}), "lots.csv: why does ETCH02 run so low on thickness_nm", "compare", "thickness_nm", "tool"),
    "chat-thick": ("parts.csv", parts(7, {"S3": 0.03, "M2": 0.015}, {}), "M2 makes the parts too thick (diameter_mm in parts.csv), any idea why?", "compare", "diameter_mm", "machine"),
    "chat-search": ("lots.csv", lots(8, {"ETCH03": -2}, {}), "why is thickness_nm going bad in lots.csv?", "why", "thickness_nm", None),
    "chat-night": ("parts.csv", parts(9, {}, {"S1": 0.15}), "roughness_um is way too high on the night shift, whats the reason? see parts.csv", "compare", "roughness_um", "shift"),
    "chat-chamber": ("lots.csv", lots(10, {}, {"B": 1.5, "CVD1": 3}), "whats wrong with chamber B in lots.csv, pressure_mtorr is too high there", "compare", "pressure_mtorr", "chamber"),
    "chat-clean": ("lots.csv", lots(11, {}, {}), "why is the thickness_nm on CVD3 higher than it should be? file is lots.csv", "compare", "thickness_nm", "deposition"),
    "chat-machine": ("tablets.csv", CONTROL["plan"]("data-demo").make(1000)[0], "tablets.csv: some batches are too soft (hardness_n). why is this going bad? which one machine makes its tablets softer than the others, whenever they were made?", "why", "hardness_n", None),
    "chat-behind": ("parts.csv", parts(12, {"M4": 0.03}, {}), "what is behind the bad diameter_mm in parts.csv", "why", "diameter_mm", None),
}


def heads(task, folder):
    """The first line of every answer that fits: a comparison alone, and within each time or other column."""
    from mentat.erg import chart, duck
    file, rows, _, kind, y, group = CHATS[task]
    within = [{}] if kind == "why" else [{}, *({"x": "started"} | p for p in ({}, *({"per": p} for p in ("day", "week", "month")))), *({"x": c} for c, v in rows[0].items() if c not in ("id", "started", group) and not v[:1].isdigit())]
    out = []
    for more in within:
        try:
            out.append(chart.answer(folder / file, {"chart": kind, "y": y} | ({"group": group} if group else {}) | more, folder.parent / "duck-home").head)
        except duck.DataError:  # too few groups share an hour
            continue
    return out


def chat(arm, task, seed, env, folder):
    d, work, began = CONTROL["plan"]("data-demo"), Path.home() / "named-work" / f"{task}-{seed}", time.monotonic()  # Qwen is told this path, so it doesn't name the arm
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    CONTROL["write"](work / CHATS[task][0], CHATS[task][1])
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    right = heads(task, work)
    d.ASKS, d.LIMIT = (CHATS[task][2],), 420
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(BEFORE if arm == "before" else Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    text, flat = said[-1] if said and end == "done" else "", CONTROL["flat"]
    ok = any(flat(h) in flat(text) for h in right)
    shutil.move(work, folder / "work")
    (folder / "answers.md").write_text(f"# {arm} {task}: {end}, {'right' if ok else 'wrong'}\n\n## {CHATS[task][2]}\n\n{text}\n\n### Last text from Qwen\n\n{wrote[-1] if wrote else ''}\n")
    return {"end": "done" if end in ("gave up", "timeout") else end, "pass": ok, "asked": asked, "tries": [{"text": text[:300], "error": "" if end == "done" else end}], "wall_s": round(time.monotonic() - began)}


def run(arm, task, seed, env, folder):
    if task in CHATS:
        row = chat(arm, task, seed, env, folder)
    else:
        from mentat import engine, llm
        engine.start()
        os.environ["MENTAT_SEED"] = str(seed)
        OLD["talk"].__globals__["PAGE"] = page(arm) + "Reply with the JSON object only."
        began = time.monotonic()
        row = OLD["talk"](lambda m: str(llm.chat(llm.body(MODEL, m, 8192), 300)["message"].get("content") or ""), task)
        row |= {"end": "done", "wall_s": round(time.monotonic() - began, 1)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    did = {(r["arm"], r["task"], r["seed"]): r["pass"] for r in rows}
    groups = {"shaky": [(SHAKY, FIRST + i) for i in range(MANY)], "named": [(t, s) for s in SEEDS for t in NAMED], "rest": [(t, s) for s in SEEDS for t in REST], "chats": [(t, FIRST) for t in CHATS]}
    won = {(a, g): sum(did.get((a, *k), False) for k in keys) for g, keys in groups.items() for a in ARMS}
    lost = {(a, g): sum(not did.get((a, *k), True) for k in keys) for g, keys in groups.items() for a in ARMS}
    flips = dict.fromkeys(t for t, s in groups["rest"] if not did.get(("now", t, s), True) and did.get(("before", t, s)))
    groups["again"] = [(t, s) for t in flips for s in AGAIN]
    newly = [t for t in flips if all((a, t, s) in did for a in ARMS for s in AGAIN) and sum(did["before", t, s] - did["now", t, s] for s in AGAIN) >= FEWER]
    for a in ARMS:
        won[a, "again"] = sum(did.get((a, *k), False) for k in groups["again"])
        lost[a, "again"] = sum(not did.get((a, *k), True) for k in groups["again"])
    fewer = {g: won["before", g] > len(groups[g]) - lost["now", g] for g in ("named", "chats")}  # even if all that is left were right
    no = [why for why, so in ((SHAKY, lost["now", "shaky"] > MANY - ENOUGH), ("named groups", lost["now", "named"] > len(groups["named"]) - NAMED_ENOUGH or fewer["named"]),
                              ("chats", lost["now", "chats"] > len(CHATS) - CHATS_ENOUGH or fewer["chats"]), (f"newly wrong: {', '.join(newly)}", bool(newly))) if so]
    if not no:
        for g in ("shaky", "named", "rest", "again", "chats"):
            keys = groups[g]
            for i, k in enumerate(keys):
                arms = ("now",) if g in ("shaky", "rest") else sorted(ARMS, reverse=bool(i % 2))
                for a in (*arms, *(("before",) if g == "rest" and did.get(("now", *k)) is False else ())):
                    if (a, *k) not in did:
                        return a, *k
    count = "; ".join(f"{g} " + ", ".join(f"{a} {won[a, g]} of {won[a, g] + lost[a, g]}" for a in ARMS if won[a, g] + lost[a, g]) for g in groups)
    told = "".join(f"\n- {r['arm']} {r['task']} {r['seed']}: {' / '.join((x['error'] or 'valid') + ' ' + x['text'] for x in r['tries'])}" for r in rows if not r["pass"])
    return f"Named groups: {'No, ' + '; '.join(no) if no else 'Yes, once the chats are read'}. {count}; newly wrong: {', '.join(newly) or 'none'}.{told}"


def check():
    """Every chat has its answer, the old version can be made, and the model replies."""
    shutil.rmtree(BEFORE, ignore_errors=True)
    shutil.copytree("src", BEFORE)
    for name in {file for file, *_ in UNDO}:
        f = BEFORE / "mentat" / name
        f.write_text(undo(name, f.read_text()))
    subprocess.run([sys.executable, "-c", "from mentat.erg import spec, tool; assert 'low on A' not in tool.LAST + spec.PAGE"], env={**os.environ, "PYTHONPATH": str(BEFORE)}, check=True)
    d = CONTROL["plan"]("data-demo")
    subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(d.VENV)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(d.VENV / "bin/python"), "pandas", "matplotlib", "scipy", "statsmodels"], check=True)
    subprocess.run([str(d.VENV / "bin/python"), "-c", "import pandas, matplotlib.pyplot, scipy.stats, statsmodels.api"], check=True)  # slow only once
    ready(d.VENV / "chats")
    OLD["check"]()


def ready(folder):
    """The files hold what their messages need: the comparison sees a group that is off, and none of them sees one that isn't."""
    def one(task):
        file, rows, _, _, _, group = CHATS[task]
        (folder / task).mkdir(parents=True, exist_ok=True)
        CONTROL["write"](folder / task / file, rows)
        found = heads(task, folder / task)
        flat = ["can't be told apart" in h for h in found]
        if not found or group and (not all(flat) if task in ("chat-not-low", "chat-night", "chat-clean") else flat[0]):
            raise ValueError(f"{task}: {found}")
    with ThreadPoolExecutor(4) as some:
        list(some.map(one, CHATS))
