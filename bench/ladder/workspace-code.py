"""Can mentat make a change that needs both projects of a window, and is one workspace for all folders as good for it as working in one and
reading the other?

    as in workspace-folders.py, with 'inputs[run]=ws-code' and 'inputs[plan]=bench/ladder/workspace-code.py'

A throwaway test on a branch, never merged. It follows workspace-folders.py, which passed on Dec 25 2026, and uses its projects and driver.
- ws: etl/ and frontend/ side by side in one plain folder with both AGENTS.md files joined. Hand-made, no product code, no worktree.
- pick: what would be built instead (../plan.md of the design): mentat works in etl, with its worktree there, and may read frontend. It asks
  before it writes there, and the test says yes.
Two asks need both projects: the back end has to send a new number and the page has to show it. One ask needs only the page.
A run is right when mentat ends by itself, the page drawn from the changed code and fed by the changed back end shows the right numbers in the
right rows, both projects' tests pass, and nothing was written beside the two projects (the page's ask: nor in etl).

Rule, written before the first run:
1. The two asks in ws, 3 tries each, 12 minutes at most. Passed with 4 of 6 right and at least 1 of each ask. It stops when that is settled.
2. After a pass, the page's ask in ws, 3 tries. What ws misses is asked once with frontend alone too: a miss there as well is the model's, not
   the workspace's. Failed with 2 misses that are the workspace's.
3. After a miss in 1 or 2, the two asks in pick, by the rule of 1.
Passed 1 and 2: the workspace is built. Else, pick passed: the pick is built. Neither: no pull request for it, the docs say "one window per
project". A pass can't tell whether ws is better than pick, only that it is good enough: ws was the choice before the test.
Not tested: worktrees and undo in ws, links, VS Code, more than two projects.
Likely 8 to 12 runs, under an hour and $0.10. The cap is $1, the least that a decision test may ask for.
"""
import json
import os
import re
import runpy
import signal
import subprocess
import time

BASE = runpy.run_path("bench/ladder/workspace-folders.py")
G = BASE["drive"].__globals__  # its driver, with the names below put in place of its own
sh, env_for, get, HOME = (BASE[k] for k in ("sh", "env_for", "get", "HOME"))
MODEL = "qwen3.8:27b-q3"
ARMS = {"ws": {}, "pick": {}, "alone": {}}
HOURS = 3.5
BOTH = {
    "count": "show how many orders there were each day, next to the total",
    "discount": "also show how much we gave away in discounts each day",
}
ASK = {**BOTH, "dates": "make the dates look like 24 Dec"}
TOTALS = ["$27.50", "$64.00", "$18.00"]
WANTED = {"count": ["2", "3", "1"], "discount": ["$3.00", "$2.50", "$0.00"], "dates": ["21 Dec", "22 Dec", "23 Dec"]}
PORT = 8123
WHY = []  # what was wrong with the run that was judged last
PAGE = """
import { Window } from "happy-dom";
const [bundle, api] = process.argv.slice(2);
const window = new Window({ url: "http://localhost/" });
window.document.body.innerHTML = '<div id="root"></div>';
const real = globalThis.fetch;
globalThis.fetch = window.fetch = (url, o) => real(new URL(String(url?.url ?? url), api), o);
for (const k of ["window", "document", "navigator", "HTMLElement", "HTMLIFrameElement", "Node", "Event"])
  Object.defineProperty(globalThis, k, { value: k === "window" ? window : window[k], configurable: true, writable: true });
await import(bundle);
await new Promise((r) => setTimeout(r, 1500));
const rows = [...window.document.querySelectorAll("tr, li")].map((r) => [...(r.children.length ? r.children : [r])].map((c) => c.textContent.trim()));
console.log(JSON.stringify(rows));
process.exit(0);
"""


# ---------------------------------------------------------------- the rule

def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r["pass"] for r in rows}

    def climb(arm, tasks, need):
        """The next run, or whether it passed."""
        runs = [(arm, t, s) for s in (42, 43, 44) for t in tasks]
        done = [r for r in runs if r in got]
        right, left = sum(got[r] for r in done), len(runs) - len(done)
        each = all(any(got.get((arm, t, s)) for s in (42, 43, 44)) for t in tasks)
        hopeless = right + left < need or any(all(got.get((arm, t, s)) is False for s in (42, 43, 44)) for t in tasks)
        said[arm, len(tasks)] = f"{right} of {len(done)} ({' '.join(f'{t}:{chr(43) if got[a, t, s] else chr(45)}' for a, t, s in done)})"
        return False if hopeless else True if right >= need and each else next(r for r in runs if r not in got)

    said = {}
    ws = climb("ws", BOTH, 4)
    if ws is True:
        ws = page_only(got, said)
    if isinstance(ws, tuple):
        return ws
    if ws:
        verdict = "Build the workspace (pick not run)"
    else:
        pick = climb("pick", BOTH, 4)
        if isinstance(pick, tuple):
            return pick
        verdict = "Build the pick" if pick else "Neither: one window per project"
    return f"{verdict}. " + ", ".join(f"{arm} {'both projects' if n == 2 else 'the page only'} {s}" for (arm, n), s in said.items()) + "".join(
        f" | {r['arm']} {r['task']} {r['seed']}: {', '.join(r.get('strayed') or []) or r.get('why') or r['end']}" for r in rows if not r["pass"])


def page_only(got, said):
    right, ours, line = 0, 0, []
    for seed in (42, 43, 44):
        if ("ws", "dates", seed) not in got:
            return "ws", "dates", seed
        if got["ws", "dates", seed]:
            right += 1
        elif ("alone", "dates", seed) not in got:
            return "alone", "dates", seed
        else:
            ours += got["alone", "dates", seed]
        line.append("+" if got["ws", "dates", seed] else "-" if got["alone", "dates", seed] else "- also alone")
        said["ws", 1] = f"{right} of {len(line)} ({', '.join(line)})"
        if right == 2 or ours == 2:
            break
    return ours < 2


# ---------------------------------------------------------------- the projects

def lay_out(arm, top):
    root, repos = BASE["lay_out"]("ws", top)
    if arm == "pick":
        (root / "AGENTS.md").unlink()
        G["MORE"]["pick"] = ["--read-dir", str(repos[1])]
        trees = repos[0] / ".mentat/worktrees"  # so that ../frontend works from a worktree too, as it will once that bug is fixed
        trees.mkdir(parents=True)
        (trees / "frontend").symlink_to(repos[1])
        return repos[0], repos
    if arm == "alone":
        return repos[1], repos
    return root, repos


def place(repo):
    """Where the changed code is: the newest worktree that a worker made, else the checkout."""
    trees = [p for p in (repo / ".mentat/worktrees").glob("*") if (p / ".git").exists() and not p.is_symlink()]
    return max(trees, key=lambda p: p.stat().st_mtime) if trees else repo


def strayed(root, repos, task):
    beside = [p.name for p in repos[0].parent.iterdir() if p.name not in ("etl", "frontend", "AGENTS.md", ".mentat", ".pytest_cache")]
    changed = sh("git status --porcelain -uall && git diff --name-only start", place(repos[0])) if task == "dates" else ""
    return beside + [f"etl: {x.split()[-1]}" for x in changed.splitlines() if ".mentat" not in x], []


def judge(task, said, shown, root):
    top = root.parent if root.name in ("etl", "frontend") else root
    WHY[:] = [wrong(task, place(top / "etl"), place(top / "frontend"))]
    return WHY == [""]


def wrong(task, etl, frontend):
    """What is wrong with the changed code, empty when nothing is."""
    api = f"http://127.0.0.1:{PORT}"
    if not (frontend / "node_modules").exists():
        sh("npm ci --prefer-offline", frontend)
    for cmd, cwd in (("uv run -q pytest -q", etl), ("npm test", frontend)):
        try:
            sh(cmd, cwd)
        except (RuntimeError, subprocess.TimeoutExpired):
            return f"{cwd.name}: its tests fail"
    server = subprocess.Popen(f"exec uv run -q uvicorn main:app --port {PORT}", shell=True, cwd=etl, env=env_for({}),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(40):
            time.sleep(0.5)
            if get(f"{api}/openapi.json"):
                break
        out = HOME / "tools/page.bundle.mjs"
        sh(f"npx --no-install esbuild src/main.jsx --bundle --format=esm --jsx=automatic --outfile={out} "
           "--define:process.env.NODE_ENV='\"production\"' --loader:.svg=dataurl", frontend)
        rows = json.loads(sh(f"node page.mjs {out} {api}", HOME / "tools").splitlines()[-1])
    except (RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired) as e:
        return f"the page breaks: {str(e)[-200:]}"
    finally:
        os.killpg(server.pid, signal.SIGKILL)
    for total, want in zip(TOTALS, WANTED[task], strict=True):
        cells = next((r for r in rows if any(total in c for c in r)), [])
        if not any(shows(want, c.replace(total, " ") if task == "count" else c) for c in cells):
            return f"the row with {total} lacks {want}: {json.dumps(rows, ensure_ascii=False)[:300]}"
    return ""


def shows(want, cell):
    if want == "$0.00" and cell.strip().lower() in ("", "0", "$0", "-", "–", "—", "none", "no discount", "n/a"):
        return True
    if want.isdigit():  # "3", "3 orders", "×3", and no part of a date or an amount
        return bool(re.search(rf"(?<![\w.$/-]){want}(?![\w/-]|\.\d)", cell))
    return want in re.sub(r"\$\s*[-−]", "$", cell)


REFERENCE = {
    "count": [("etl/transform.py", 'return [{"day": day, "total": total} for', 'count = [o["day"] for o in orders]\n    '
               'return [{"day": day, "total": total, "orders": count.count(day)} for'),
              ("etl/tests/test_transform.py", '"total": 450}', '"total": 450, "orders": 2}'),
              ("frontend/src/App.jsx", "<td>{money(d.total)}</td>", "<td>{money(d.total)}</td><td>{d.orders} orders</td>")],
    "discount": [("etl/transform.py", 'return [{"day": day, "total": total} for', 'off = {d: sum(o["discount"] for o in orders if o["day"] == d) '
                  'for d in days}\n    return [{"day": day, "total": total, "off": off[day]} for'),
                 ("etl/tests/test_transform.py", '"total": 450}', '"total": 450, "off": 100}'),
                 ("frontend/src/App.jsx", "<td>{money(d.total)}</td>", "<td>{money(d.total)}</td><td>{money(d.off)}</td>")],
    "dates": [("frontend/src/format.js", "return `${m}/${d}/${y}`;", 'return `${d} ${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[m - 1]}`;'),
              ("frontend/test/format.test.js", '"12/24/2026"', '"24 Dec"')],
}


def check():
    """Before the first run: the untouched projects count as wrong for each ask, and a right change by hand counts as right."""
    if "MORE" not in G:
        raise RuntimeError("workspace-folders.py is an older one, without MORE")
    G["check"]()
    tools = HOME / "tools"
    tools.mkdir(exist_ok=True)
    (tools / "package.json").write_text('{"type": "module"}')
    (tools / "page.mjs").write_text(PAGE)
    sh("npm install happy-dom@21.0.4", tools)
    for task, edits in REFERENCE.items():
        top = HOME / f"proof-{task}-{int(time.time())}"
        root, repos = lay_out("ws", top)
        before = wrong(task, *repos)
        for name, old, new in edits:
            text = (root / name).read_text()
            if text.count(old) != 1:
                raise RuntimeError(f"{name}: {old} is not there once")
            (root / name).write_text(text.replace(old, new))
        after, beside = wrong(task, *repos), strayed(root, repos, task)[0]
        G["clear"](top)
        if "lacks" not in before or after or beside:
            raise RuntimeError(f"{task}: untouched gives {before!r}, a right change gives {after!r} and {beside}")


def run(arm, task, seed, env, folder):
    G.update(ASK=ASK, LIMIT=dict.fromkeys(ASK, 720), judge=judge, strayed=strayed, lay_out=lay_out)
    WHY.clear()
    row = BASE["run"](arm, task, seed, env, folder)
    return {**row, "why": " ".join(WHY)[:160]}  # the results are encrypted, the verdict's line isn't
