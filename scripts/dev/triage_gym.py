#!/usr/bin/env python3
"""Dev tool: score the issue triager on a frozen set, so every triage change is measured the same way (#403).

  triage_gym.py                    run every set, 3 runs each, print the report
  triage_gym.py --set ado --runs 1 one set, one run
  triage_gym.py --freeze           (re)build the frozen sets, then exit
  triage_gym.py --mentat "uv run python -m mentat"   the CLI to test (default: mentat)

Sets (frozen once in ~/.cache/mentat/triage-gym/, outside the repo and the prompts, so they can't leak):
  ado     the 36 fake "Jotter" work items in Azure DevOps reshdesu/mentat-triage-test, scored against
          ~/.cache/mentat/ado-seed/answer-key.json (area, priority, kind). Only title and description are sent.
  github  mentat's own issues (open and closed) whose Type, Priority, Effort and Agent were all set by hand
          (issues the triage bot set a field on are left out).
Every question goes through the headless `mentat --json` CLI at a fixed temperature and seed. An answer that
can't be parsed or names a value outside the field's list counts as a miss.

Report per field: accuracy with a 95% Wilson interval, the majority-class baseline, off-by-one accuracy for
ordinal fields, a confusion matrix, parse failures, the spread of accuracy between runs, and accuracy and coverage
on the items where every run agreed. Results: ~/.local/share/mentat/triage/gym/<time>.json.
Talks to GitHub through `gh`, to Azure DevOps with the token in ~/.config/mentat/ado-token (never printed),
and to Ollama only through mentat.
"""
import argparse, base64, collections, html, json, math, os, re, shlex, subprocess, sys, time, urllib.request

HOME = os.path.expanduser("~")
SETS = os.path.join(HOME, ".cache/mentat/triage-gym")
OUT = os.path.join(HOME, ".local/share/mentat/triage/gym")
ADO_KEY = os.path.join(HOME, ".cache/mentat/ado-seed/answer-key.json")
ADO_TOKEN = os.path.join(HOME, ".config/mentat/ado-token")
ADO_ORG, ADO_PROJECT = "https://dev.azure.com/reshdesu", "mentat-triage-test"
BOT_LOG = os.path.join(HOME, ".local/share/mentat/triage/runs.jsonl")
REPO = "mentat-hq/mentat"

GITHUB = {
    "fields": {"Type": ["Bug", "Feature", "Task"], "Priority": ["P1", "P2", "P3"], "Effort": ["S", "M", "L"],
               "Agent": ["claude", "agy", "mentat"]},
    "ordinal": ["Priority", "Effort"],
    "rules": """You triage GitHub issues for mentat, a local-only coding agent for VS Code (orchestrator + worker on a 12B model).
Pick one value for each:
Type: Bug (something is broken or wrong), Feature (new capability or UX), Task (chore, docs, cleanup, benchmark, maintenance).
Priority: P1 (do first: breaks the main flow, data loss, blocks other work, or the person asked for it soon), P2 (soon: real annoyance or planned feature), P3 (whenever: polish, ideas, research).
Effort: S (under an hour, one small change), M (half a day, a few files plus tests), L (multi-day or needs design).
Agent: claude (UI or extension work, design-heavy or multi-file changes, anything needing judgement), agy (research, benchmarks, GPU runs, docs, long investigations), mentat (small well-scoped fix a 12B model can do alone).""",
}
ADO = {
    "fields": {"area": ["Frontend", "Backend", "Sync", "Auth", "Docs"], "priority": ["1", "2", "3", "4"],
               "kind": ["bug", "feature", "chore", "docs"]},
    "ordinal": ["priority"],
    "rules": """You triage Azure DevOps work items for Jotter, a notes app with a web/mobile frontend, a backend API, offline sync and accounts.
Pick one value for each:
area: Frontend (UI, editor, themes, accessibility), Backend (API, database, server jobs), Sync (offline mode, conflicts, syncing between devices), Auth (accounts, sign-in, passwords, sessions), Docs (documentation, help pages).
priority: 1 (critical: data loss, security, nobody can work), 2 (high: a main flow is broken or an important feature), 3 (medium: annoying but has a workaround, normal chores), 4 (low: polish, nice to have).
kind: bug (something is broken), feature (new capability), chore (maintenance, CI, refactors, tooling), docs (documentation only).""",
}


# Prompt v2 (#403 plan step 5): one question per field, with definitions, made-up examples (never items from
# a gym set, so nothing leaks) and an "unsure" way out. "unsure" counts as a miss in accuracy, and lowers coverage.
FIELD_PROMPTS = {
    "Type": """Classify this GitHub issue for mentat (a local coding agent for VS Code) as exactly one Type.
Bug: something that exists behaves wrongly: a crash, a wrong result, a race, a broken layout, a regression, a test or CI check that fails.
Feature: a new capability or a visible change to how mentat looks or behaves for its user (new setting, new panel, new command, a UX redesign).
Task: work that changes no user-facing behaviour: refactors, cleanup, tooling, CI or hooks, dependencies, docs, benchmarks, evals, experiments, measurements, budgets.
Examples (made up):
- "Approve button does nothing after a reload" -> Bug
- "Worker times out on big repos, run stops" -> Bug
- "Let people pin a chat to the top" -> Feature
- "Show the model's speed in the status bar" -> Feature
- "Move the git helpers out of agent.py" -> Task
- "Compare qwen and gemma on the bench set" -> Task
- "Add a lint step to CI" -> Task
If the issue really fits none, answer unsure.""",
    "Priority": """Give this GitHub issue for mentat (a local coding agent for VS Code) exactly one Priority.
P1: do first: the main flow is broken for users, data loss, security, or it blocks other planned work.
P2: soon: a real annoyance with a workaround, or a planned feature.
P3: whenever: polish, ideas, research, nice to have.
Examples (made up):
- "Every edit is lost when the panel reloads" -> P1
- "Sidebar flickers when a run starts" -> P2
- "Try a softer colour for the rail" -> P3
If you can't tell, answer unsure.""",
    "Effort": """Estimate the Effort of this GitHub issue for mentat (a local coding agent for VS Code) as exactly one value.
S: under an hour: one small change in one file.
M: about half a day: a few files plus tests.
L: several days, or it needs design first or splits into several PRs.
Examples (made up):
- "Typo in the settings label" -> S
- "Add a retry to the model download, with a test" -> M
- "Redesign the approvals flow end to end" -> L
If you can't tell, answer unsure.""",
}


# ---------- frozen sets ----------

def gql(query, **variables):
    out = json.loads(subprocess.run(["gh", "api", "graphql", "--input", "-"], capture_output=True, text=True, check=True,
                                    input=json.dumps({"query": query, "variables": variables})).stdout)
    if out.get("errors"):
        raise RuntimeError(json.dumps(out["errors"])[:300])
    return out["data"]


def build_github():
    bot = set()
    if os.path.exists(BOT_LOG):
        for line in open(BOT_LOG):
            row = json.loads(line)
            if row.get("set"):
                bot.add(row["issue"])
    q = """query($o:String!,$n:String!,$c:String){repository(owner:$o,name:$n){issues(first:50,after:$c,states:[OPEN,CLOSED]){
      pageInfo{hasNextPage endCursor} nodes{number title body issueType{name}
      issueFieldValues(first:10){nodes{... on IssueFieldSingleSelectValue{field{... on IssueFieldSingleSelect{name}} name}}}}}}}"""
    items, cur = [], None
    while True:
        d = gql(q, o=REPO.split("/")[0], n=REPO.split("/")[1], c=cur)["repository"]["issues"]
        for n in d["nodes"]:
            truth = {v["field"]["name"]: v["name"] for v in n["issueFieldValues"]["nodes"] if v}
            if n["issueType"]:
                truth["Type"] = n["issueType"]["name"]
            truth = {f: truth.get(f) for f in GITHUB["fields"]}
            if all(truth[f] in GITHUB["fields"][f] for f in truth) and n["number"] not in bot:
                body = re.sub(r"\n\s*Type: \w+ · Priority: .*", "", n["body"] or "")  # the filer's own answer line
                items.append({"id": n["number"], "title": n["title"], "body": body[:3000], "truth": truth})
        if not d["pageInfo"]["hasNextPage"]:
            return items
        cur = d["pageInfo"]["endCursor"]


def build_ado():
    key = json.load(open(ADO_KEY))
    auth = "Basic " + base64.b64encode((":" + open(ADO_TOKEN).read().strip()).encode()).decode()
    ids = ",".join(key)
    url = f"{ADO_ORG}/{ADO_PROJECT}/_apis/wit/workitems?ids={ids}&fields=System.Title,System.Description&api-version=7.1"
    data = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": auth}), timeout=60))
    items = []
    for w in data["value"]:
        k = key[str(w["id"])]
        desc = html.unescape(re.sub(r"<[^>]+>", " ", w["fields"].get("System.Description") or "")).strip()
        kind = next((t for t in k.get("tags", []) if t in ADO["fields"]["kind"]), None)
        truth = {"area": k.get("area"), "priority": str(k["priority"]) if k.get("priority") else None, "kind": kind}
        items.append({"id": w["id"], "title": w["fields"]["System.Title"], "body": desc, "work_item_type": k["type"],
                      "truth": truth})
    return items


def frozen(name, refresh=False):
    path = os.path.join(SETS, f"{name}.json")
    if refresh or not os.path.exists(path):
        items = build_github() if name == "github" else build_ado()
        os.makedirs(SETS, exist_ok=True)
        json.dump({"frozen_at": time.strftime("%F %T"), "items": items}, open(path, "w"), indent=1)
    return json.load(open(path))


# ---------- asking ----------

def ask_v2(item, spec, mentat, model, temperature, seed, fields):
    """One CLI question per field. Returns (pick, error); a failed field is None in the pick."""
    pick, errs = {f: None for f in spec["fields"]}, []
    for f in fields:
        values = spec["fields"][f] + ["unsure"]
        one = {"fields": {f: values}, "rules": FIELD_PROMPTS[f]}
        p, err = ask(item, one, mentat, model, temperature, seed)
        if err:
            errs.append(f"{f}: {err}")
        else:
            pick[f] = p[f]
    return pick, ("; ".join(errs) or None)


def ask(item, spec, mentat, model, temperature, seed):
    """One answer through the headless CLI. Returns (pick or None, error or None)."""
    keys = ", ".join(spec["fields"])
    head = f"Work item ({item['work_item_type']})" if "work_item_type" in item else f"Issue #{item['id']}"
    task = (spec["rules"] + f"\nReply with one JSON object only, keys {keys}, why (one short sentence). Do not use tools."
            f"\n\n{head}: {item['title']}\n\n{item['body']}")
    cmd = [*mentat, "--json", *(["-m", model] if model else []), "--plan", "--incognito", "--no-checks",
           "--temperature", str(temperature), "--seed", str(seed)]
    # the folder's path is in mentat's system prompt, so it must be the same every run (a temp name made runs
    # differ by up to 6 points at temperature 0); it stays empty, and PLAN mode can't write to it
    empty = os.path.join(SETS, "empty")
    os.makedirs(empty, exist_ok=True)
    try:
        r = subprocess.run([*cmd, "-C", empty], input=json.dumps({"type": "task", "text": task}) + "\n",
                           capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    ev = []
    for line in r.stdout.splitlines():
        try:
            ev.append(json.loads(line))
        except ValueError:
            pass
    done = [e for e in ev if e.get("type") in ("done", "error")]
    if r.returncode or not done or done[-1]["type"] == "error":
        return None, f"cli rc={r.returncode}: {(done[-1].get('text') if done else r.stderr.strip()[-200:])}"
    text = done[-1].get("text") or ""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None, f"no JSON: {text[:120]!r}"
    try:
        raw = json.loads(m.group(0))
    except ValueError as e:
        return None, f"bad JSON: {e}"
    pick = {f: (str(raw.get(f)) if raw.get(f) is not None else None) for f in spec["fields"]}
    return pick, None


# ---------- scoring ----------

def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    k = min(k, n)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def score(items, runs, spec):
    """runs: list (one per run) of {item id: pick or None}. Unanswered and out-of-list values count as misses."""
    rep = {}
    for f, values in spec["fields"].items():
        scored = [i for i in items if i["truth"].get(f) is not None]
        n = len(scored)
        per_run, off1 = [], []
        conf = collections.defaultdict(collections.Counter)
        for run in runs:
            ok = near = 0
            for i in scored:
                p = (run.get(i["id"]) or {}).get(f)
                t = i["truth"][f]
                conf[t][p if p in values else "(miss)"] += 1
                ok += p == t
                if f in spec["ordinal"] and p in values:
                    near += abs(values.index(p) - values.index(t)) <= 1
            per_run.append(ok)
            off1.append(near)
        total, k = n * len(runs), sum(per_run)
        major, mcount = collections.Counter(i["truth"][f] for i in scored).most_common(1)[0] if n else (None, 0)
        agree = [i for i in scored if len({json.dumps((r.get(i["id"]) or {}).get(f)) for r in runs}) == 1
                 and (runs[0].get(i["id"]) or {}).get(f) in values]
        agree_ok = sum((runs[0].get(i["id"]) or {}).get(f) == i["truth"][f] for i in agree)
        rep[f] = {
            # the interval counts items, not item x run, so repeated runs don't fake a narrower interval
            "n": n, "accuracy": round(k / total, 3) if total else 0, "wilson95": wilson(k / len(runs), n),
            "per_run": [round(x / n, 3) if n else 0 for x in per_run],
            "spread_points": round(100 * (max(per_run) - min(per_run)) / n, 1) if n else 0,
            "majority": {"class": major, "accuracy": round(mcount / n, 3) if n else 0},
            "off_by_one": round(sum(off1) / total, 3) if (total and f in spec["ordinal"]) else None,
            "all_runs_agree": {"coverage": round(len(agree) / n, 3) if n else 0,
                               "accuracy": round(agree_ok / len(agree), 3) if agree else None,
                               "wilson95": wilson(agree_ok, len(agree))},
            "confusion": {t: dict(c) for t, c in conf.items()},
            "unscored": len(items) - n,
        }
    return rep


def show(name, rep, fails, nitems, nruns):
    print(f"\n== {name}: {nitems} items x {nruns} runs, {fails} unanswered (counted as misses)")
    for f, r in rep.items():
        lo, hi = r["wilson95"]
        ag = r["all_runs_agree"]
        print(f"  {f:<9} {r['accuracy']:.0%} [{lo:.0%}-{hi:.0%}]  majority {r['majority']['class']} {r['majority']['accuracy']:.0%}"
              + (f"  off-by-one {r['off_by_one']:.0%}" if r["off_by_one"] is not None else "")
              + f"  runs {' '.join(f'{x:.0%}' for x in r['per_run'])} (spread {r['spread_points']} pts)"
              + f"  all-agree: {ag['coverage']:.0%} covered, "
              + (f"{ag['accuracy']:.0%} right" if ag["accuracy"] is not None else "none")
              + (f"  ({r['unscored']} with no key)" if r["unscored"] else ""))
        vals = sorted({v for c in r["confusion"].values() for v in c})
        print("      key\\got " + " ".join(f"{v:>8}" for v in vals))
        for t, c in sorted(r["confusion"].items()):
            print(f"      {t:<8} " + " ".join(f"{c.get(v, 0):>8}" for v in vals))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=("ado", "github"), action="append", help="default: both")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default=os.environ.get("TRIAGE_MODEL", ""), help="default: the model mentat runs on this machine")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mentat", default="mentat", help="command that runs the mentat CLI under test")
    ap.add_argument("--limit", type=int, default=0, help="only the first N items of each set (smoke test)")
    ap.add_argument("--freeze", action="store_true", help="rebuild the frozen sets and exit")
    ap.add_argument("--prompt", choices=("v1", "v2"), default="v1", help="v2: one question per field, with unsure")
    ap.add_argument("--fields", help="v2: comma-separated fields to ask (default: those with a v2 prompt)")
    a = ap.parse_args()
    names = a.set or ["ado", "github"]
    if a.freeze:
        for n in names:
            print(n, len(frozen(n, refresh=True)["items"]), "items frozen in", SETS)
        return 0
    mentat = shlex.split(a.mentat)
    result = {"at": time.strftime("%F %T"), "prompt": a.prompt, "model": a.model or "default", "temperature": a.temperature, "seed": a.seed,
              "runs": a.runs, "mentat": a.mentat, "sets": {}}
    for name in names:
        spec = ADO if name == "ado" else GITHUB
        fs = frozen(name)
        items = fs["items"][:a.limit] if a.limit else fs["items"]
        runs, errors = [], []
        for r in range(a.runs):
            got = {}
            for i in items:
                if a.prompt == "v2":
                    fields = [f for f in (a.fields.split(",") if a.fields else spec["fields"]) if f in FIELD_PROMPTS]
                    pick, err = ask_v2(i, spec, mentat, a.model, a.temperature, a.seed, fields)
                else:
                    pick, err = ask(i, spec, mentat, a.model, a.temperature, a.seed)
                got[i["id"]] = pick
                if err:
                    errors.append({"run": r, "item": i["id"], "error": err[:300]})
                print(f"{name} run {r + 1}/{a.runs} #{i['id']}: {pick if pick else err}", file=sys.stderr, flush=True)
            runs.append(got)
        rep = score(items, runs, spec)
        show(name, rep, len(errors), len(items), a.runs)
        result["sets"][name] = {"frozen_at": fs["frozen_at"], "items": len(items), "fields": rep, "errors": errors,
                                "picks": [{str(k): v for k, v in run.items()} for run in runs]}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, time.strftime("%Y%m%d-%H%M%S") + ".json")
    json.dump(result, open(path, "w"), indent=1)
    print("\nsaved", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
