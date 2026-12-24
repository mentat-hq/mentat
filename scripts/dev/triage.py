#!/usr/bin/env python3
"""Dev tool: fill the Type, Priority, Effort and Agent of GitHub issues with a local model, through mentat's engine.

Not a mentat feature: it talks to GitHub (through the `gh` login on odin) and only to mentat's engine on 127.0.0.1
(llama.cpp or Ollama, whichever `mentat engine` is set to).
  triage.py            triage open issues missing a field (never touches a field that is already set)
  triage.py --check    exit 0 if there is work (also records overrides), 1 if not; no model needed
  triage.py --dry-run  say what it would set, set nothing
  triage.py --eval     ask the model about issues that are fully set, print its accuracy per field
  triage.py --via direct   ask the engine directly (default: through the headless `mentat --json` CLI, which tests it)
Runs under ~/.cache/mentat/gpu-run.sh (see docs/issue-triage.md). Logs: ~/.local/share/mentat/triage/.
"""
import argparse, json, os, re, subprocess, sys, time

REPO = ("mentat-hq", "mentat")
MODEL = os.environ.get("TRIAGE_MODEL", "")  # empty: the model mentat runs on this machine
DIR = os.path.expanduser("~/.local/share/mentat/triage")
FIELDS = ("Priority", "Effort", "Agent")
RULES = """You triage GitHub issues for mentat, a local-only coding agent for VS Code (orchestrator + worker on a 12B model).
Pick one value for each:
Type: Bug (something is broken or wrong), Feature (new capability or UX), Task (chore, docs, cleanup, benchmark, maintenance).
Priority: P1 (do first: breaks the main flow, data loss, blocks other work, or the person asked for it soon), P2 (soon: real annoyance or planned feature), P3 (whenever: polish, ideas, research).
Effort: S (under an hour, one small change), M (half a day, a few files plus tests), L (multi-day or needs design).
Agent: claude (UI or extension work, design-heavy or multi-file changes, anything needing judgement), agy (research, benchmarks, GPU runs, docs, long investigations), mentat (small well-scoped fix a 12B model can do alone).
For Effort L also give `split`: the ordered steps to break it into, in one line. Answer with JSON only."""
SCHEMA = {"type": "object", "required": ["Type", "Priority", "Effort", "Agent", "why", "split"], "properties": {
    "Type": {"enum": ["Bug", "Feature", "Task"]}, "Priority": {"enum": ["P1", "P2", "P3"]},
    "Effort": {"enum": ["S", "M", "L"]}, "Agent": {"enum": ["claude", "agy", "mentat"]},
    "why": {"type": "string", "description": "one short sentence"},
    "split": {"type": "string", "description": "only when Effort is L: 2-4 ordered steps in one line, else empty"}}}


def gh(*args, stdin=None):
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def gql(query, **variables):
    body = json.dumps({"query": query, "variables": variables})
    out = json.loads(gh("api", "graphql", "--input", "-", stdin=body))
    if out.get("errors"):
        raise RuntimeError(json.dumps(out["errors"])[:300])
    return out["data"]


def load_meta():
    d = gql("""query($o:String!,$n:String!){repository(owner:$o,name:$n){
      issueTypes(first:20){nodes{id name}}
      issueFields(first:20){nodes{... on IssueFieldSingleSelect{id name options{id name}}}}}}""", o=REPO[0], n=REPO[1])["repository"]
    types = {t["name"]: t["id"] for t in d["issueTypes"]["nodes"]}
    fields = {f["name"]: (f["id"], {o["name"]: o["id"] for o in f["options"]}) for f in d["issueFields"]["nodes"] if f}
    return types, fields


def open_issues():
    q = """query($o:String!,$n:String!,$c:String){repository(owner:$o,name:$n){issues(states:OPEN,first:50,after:$c){
      pageInfo{hasNextPage endCursor} nodes{id number title body labels(first:20){nodes{name}} issueType{name}
      issueFieldValues(first:10){nodes{... on IssueFieldSingleSelectValue{field{... on IssueFieldSingleSelect{name}} name}}}}}}}"""
    out, cur = [], None
    while True:
        d = gql(q, o=REPO[0], n=REPO[1], c=cur)["repository"]["issues"]
        for n in d["nodes"]:
            vals = {v["field"]["name"]: v["name"] for v in n["issueFieldValues"]["nodes"] if v}
            if n["issueType"]:
                vals["Type"] = n["issueType"]["name"]
            out.append({"id": n["id"], "number": n["number"], "title": n["title"], "body": n["body"] or "",
                        "labels": [l["name"] for l in n["labels"]["nodes"]], "values": vals})
        if not d["pageInfo"]["hasNextPage"]:
            return out
        cur = d["pageInfo"]["endCursor"]


def log(name, row):
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, name), "a") as f:
        f.write(json.dumps({"at": time.strftime("%F %T"), **row}) + "\n")


def state():
    try:
        return json.load(open(os.path.join(DIR, "state.json")))
    except (OSError, ValueError):
        return {}


def save_state(s):
    os.makedirs(DIR, exist_ok=True)
    json.dump(s, open(os.path.join(DIR, "state.json"), "w"), indent=1)


def record_overrides(issues, st):
    """A value the triager set that a person later changed: log it (accuracy = 1 - overrides / set) and stop tracking."""
    by = {i["number"]: i for i in issues}
    for num, mine in list(st.items()):
        cur = by.get(int(num))
        if cur is None:
            del st[num]; continue
        for field, val in list(mine.items()):
            now = cur["values"].get(field)
            if now and now != val:
                log("overrides.jsonl", {"issue": int(num), "field": field, "triager": val, "person": now})
                del mine[field]
        if not mine:
            del st[num]
    return st


def missing(issue):
    return [f for f in ("Type", *FIELDS) if f not in issue["values"]]


def check_pick(p):
    """The model's answer must name one allowed value per field (the CLI path has no JSON schema to enforce it)."""
    for f, spec in SCHEMA["properties"].items():
        if "enum" in spec and p.get(f) not in spec["enum"]:
            raise ValueError(f"bad {f}: {p.get(f)!r}")
    p.setdefault("why", ""); p.setdefault("split", "")
    return p


def ask_mentat(issue, model):
    """Ask through the headless CLI: `mentat --json` in PLAN mode on an empty folder, one task, stdin closed.
    The last `done` event's text holds the answer. CLI failures are raised so they show in the run log."""
    task = (RULES + "\nReply with one JSON object only, keys Type, Priority, Effort, Agent, why, split. Do not use tools."
            f"\n\nIssue #{issue['number']}: {issue['title']}\n\n{issue['body'][:3000]}")
    empty = os.path.join(DIR, "empty")  # a fixed path: it is part of mentat's system prompt, so runs repeat
    os.makedirs(empty, exist_ok=True)
    r = subprocess.run(["mentat", "--json", "-C", empty, *(["-m", model] if model else []), "--plan", "--incognito", "--no-checks",
                        "--temperature", "0", "--seed", "1"],
                       input=json.dumps({"type": "task", "text": task}) + "\n", capture_output=True, text=True, timeout=600)
    done = [e for e in map(_event, r.stdout.splitlines()) if e.get("type") in ("done", "error")]
    if r.returncode or not done or done[-1]["type"] == "error":
        raise RuntimeError(f"mentat rc={r.returncode}: {(done[-1].get('text') if done else r.stderr.strip())!s:.300}")
    m = re.search(r"\{.*\}", done[-1].get("text") or "", re.S)
    if not m:
        raise ValueError(f"no JSON in reply: {done[-1].get('text', '')[:200]!r}")
    return check_pick(json.loads(m.group(0)))


def _event(line):
    try:
        return json.loads(line)
    except ValueError:
        return {}


def ask(issue, model, via="mentat"):
    if via == "mentat":
        try:
            return ask_mentat(issue, model)
        except ValueError:  # a malformed answer gets one more try; CLI errors do not
            return ask_mentat(issue, model)
    try:
        return ask_direct(issue, model)
    except ValueError:  # JSON mode (llama.cpp) doesn't hold the values to the schema: one more try
        return ask_direct(issue, model)


def ask_direct(issue, model):
    prompt = f"Issue #{issue['number']}: {issue['title']}\n\n{issue['body'][:3000]}"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))  # timer runs python3
    from mentat import engine, hardware, llamacpp, llm  # the same door to a model as mentat itself, so it follows `mentat engine`
    if not llamacpp.running():
        engine.start()
    model = model or hardware.detect().model
    msgs = [{"role": "system", "content": RULES}, {"role": "user", "content": prompt}]
    # JSON mode doesn't hold the answer to SCHEMA, so check() catches bad values
    req = llm.body(model, msgs, 8192, options={"temperature": 0}, think=False, format="json")
    return check_pick(json.loads(llm.chat(req, timeout=300)["message"]["content"]))


def apply(issue, pick, todo, types, fields):
    setf = []
    for f in todo:
        if f == "Type":
            gql("mutation($i:ID!,$t:ID!){updateIssue(input:{id:$i,issueTypeId:$t}){issue{number}}}", i=issue["id"], t=types[pick["Type"]])
        else:
            setf.append({"fieldId": fields[f][0], "singleSelectOptionId": fields[f][1][pick[f]]})
    if setf:
        gql("mutation($i:ID!,$f:[IssueFieldCreateOrUpdateInput!]!){setIssueFieldValue(input:{issueId:$i,issueFields:$f}){issue{number}}}",
            i=issue["id"], f=setf)
    gh("issue", "comment", str(issue["number"]), "--repo", "/".join(REPO), "--body",
       f"Triage bot ({MODEL or 'mentat'}) set {', '.join(f'{f} {pick[f]}' for f in todo)}: {pick['why'].strip()} Change any field and the bot leaves it alone.")
    effort = pick["Effort"] if "Effort" in todo else issue["values"].get("Effort")
    if effort == "L" and pick.get("split", "").strip():
        gh("issue", "comment", str(issue["number"]), "--repo", "/".join(REPO), "--body", f"Suggested split (gauge before dispatch): {pick['split'].strip()}")
    if len(todo) == len(missing(issue)) and "needs-triage" in issue["labels"]:
        gh("issue", "edit", str(issue["number"]), "--repo", "/".join(REPO), "--remove-label", "needs-triage")


def main():
    global MODEL
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--eval", action="store_true"); ap.add_argument("--model", default=MODEL)
    ap.add_argument("--limit", type=int, default=10, help="most issues per run")
    ap.add_argument("--via", choices=("mentat", "direct"), default="mentat", help="headless mentat CLI or the engine directly")
    ap.add_argument("--all", action="store_true", help="with --dry-run: every open issue, not only those missing a field")
    ap.add_argument("--out", help="with --dry-run: also write the picks as JSON lines here")
    a = ap.parse_args()
    MODEL = a.model
    issues = open_issues()
    st = record_overrides(issues, state()); save_state(st)
    if a.eval:
        right = {f: 0 for f in ("Type", *FIELDS)}; n = 0
        for i in issues:
            if missing(i):
                continue
            p = ask(i, a.model, a.via); n += 1
            for f in right:
                right[f] += p[f] == i["values"][f]
            print(i["number"], {f: (p[f], i["values"][f]) for f in right if p[f] != i["values"][f]}, flush=True)
        print(a.model, n, "issues", {f: f"{v}/{n}" for f, v in right.items()})
        return 0
    todo = [i for i in issues if missing(i) or (a.all and a.dry_run)]
    if a.check:
        return 0 if todo else 1
    types, fields = load_meta()
    done = 0
    for i in todo[:a.limit]:
        try:
            pick = ask(i, a.model, a.via)
            miss = missing(i)
            if a.dry_run:
                print(i["number"], {f: pick[f] for f in ("Type", *FIELDS)}, "missing:", miss, pick["why"], flush=True)
                if a.out:
                    with open(a.out, "a") as f:
                        f.write(json.dumps({"issue": i["number"], "title": i["title"], "pick": pick, "current": i["values"]}) + "\n")
                continue
            apply(i, pick, miss, types, fields)
            st.setdefault(str(i["number"]), {}).update({f: pick[f] for f in miss})
            log("runs.jsonl", {"issue": i["number"], "model": a.model or "default", "set": {f: pick[f] for f in miss}, "why": pick["why"]})
            done += 1
        except Exception as e:  # one bad issue must not stop the rest
            log("runs.jsonl", {"issue": i["number"], "error": str(e)[:300]})
            print(f"#{i['number']}: {e}", file=sys.stderr)
    save_state(st)
    print(f"triaged {done} of {len(todo)} issues")
    return 0


if __name__ == "__main__":
    sys.exit(main())
