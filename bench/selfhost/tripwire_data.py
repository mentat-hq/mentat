"""Labeled dataset for the reviewer tripwires (#296, docs/tripwires.md). No model, no GPU: code only.

    python3 bench/selfhost/tripwire_data.py watch --logs ~/.cache/mentat/selffix ~/.local/share/mentat/sessions
    python3 bench/selfhost/tripwire_data.py diffs --github mentat-hq/mentat --limit 400
    python3 bench/selfhost/tripwire_data.py stats

Output goes to --out (default ~/.cache/mentat-bench/tripwires/). Run logs can hold tool output, so the dataset
stays on the machine; only the scripts are in the repo.

watch.jsonl  one row per watchdog window: every 15 tool calls of a real run, the fact packet code would build
             there, and a weak label from what the run did next:
               circling     no saved edit in the window, none in the next 15 calls, and none for the rest of the run
               progressing  a saved edit in the window, or one within the next 15 calls ("hard good": reading
                            before a first edit is normal and must not trip)
               unsure       everything else (an edit came, but late); left for hand labels
             Hand labels go in the row's "hand" field ("circling" / "progressing") and win over the weak label.
diffs.jsonl  one row per diff: real merged PRs (good, incl. hard goods: test edits, logging, big refactors), real
             closed self-fix attempts (broken), and code-made mutations of good diffs (wrong file, half the
             change dropped, debug print left, assertions removed). The 36 bench PR tasks
             (pr_tasks.json) and the 15 selfhost tasks are kept out.
split.json   frozen split by issue (never by row): about 40% of ROWS held out. Each new group goes, in hash order,
             to whichever side is short of 40%; a group already in split.json never moves. Score dev while writing prompts; score the
             held-out side once (tripwire_score.py --final).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import keyword
import os
import random
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
from mentat import tripwires as tw  # noqa: E402

OUT = Path.home() / ".cache" / "mentat-bench" / "tripwires"
HELDOUT_PCT = 40
_ISSUE = re.compile(r"(?:(?<![\w&])#|\bissue[-_ ]?|\bselffix-i)(\d{1,4})\b", re.I)


# ---------------------------------------------------------------- split

_SELFFIX_STEM = re.compile(r"(?:^|/)i(\d{1,4})[a-z]?(?:-[\w]+)?\.jsonl$")   # selffix/i212b.jsonl, i10-run1.jsonl


def group_of(text: str, fallback: str) -> str:
    m = _ISSUE.search(text or "") or _SELFFIX_STEM.search(text or "")
    return f"issue-{m.group(1)}" if m else "task-" + hashlib.sha1(fallback.encode()).hexdigest()[:10]


def side(group: str) -> str:
    """'heldout' or 'dev', fixed forever by the group's name."""
    return "heldout" if int(hashlib.sha256(group.encode()).hexdigest(), 16) % 100 < HELDOUT_PCT else "dev"


# ---------------------------------------------------------------- traces from logs

def _bench_task_ids() -> set[str]:
    ids = set()
    try:
        sys.path.insert(0, str(HERE))
        from tasks import TASKS  # noqa: PLC0415
        ids |= {t["id"] for t in TASKS}
    except Exception:  # noqa: BLE001 - tasks.py may need things this machine lacks; pr_tasks covers the rest
        pass
    try:
        ids |= {t["id"] for t in json.loads((HERE / "pr_tasks.json").read_text())}
    except (OSError, ValueError):
        pass
    return ids


def traces(paths: list[Path], include_bench: bool = False) -> list[dict]:
    """Every run found under the paths: worker logs, session files and bench events.jsonl. Deduplicated by the
    exact tool-call sequence (the same run is often kept in two places)."""
    bench_ids = set() if include_bench else _bench_task_ids()
    out, seen = [], set()
    files: list[Path] = []
    for p in paths:
        p = p.expanduser()
        files += [p] if p.is_file() else sorted(p.rglob("*.json")) + sorted(p.rglob("*.jsonl"))
    for f in files:
        if not include_bench and _is_bench(f):
            continue
        try:
            t = _trace(f)
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        for t in t or []:
            if len(t["steps"]) < tw.WATCH_EVERY or (t.get("bench_id") and t["bench_id"] in bench_ids):
                continue
            key = hashlib.sha1("\n".join(s.line() for s in t["steps"]).encode()).hexdigest()
            if key in seen:
                continue
            seen.add(key)
            out.append(t)
    return out


def _is_bench(f: Path) -> bool:
    """A bench run (selfhost tasks, switch screens, rentals): events.jsonl in <run>/<task>/ beside summary.json,
    or anything under mentat-bench/results. Kept out so the A/B on those tasks stays clean."""
    return "mentat-bench/results" in f.as_posix() or (f.name == "events.jsonl" and
                                                        (f.parent.parent / "summary.json").exists())


_ISSUE_TEXT: dict[str, str] = {}


def request_text(f: Path, events: list[dict], group: str) -> str:
    """The request for an events log, which doesn't carry it: a task event, a brief file beside the log, else the
    issue's title and body (gh, cached) when the path names an issue (selffix-i212)."""
    t = next((str(e.get("text") or "") for e in events if e.get("type") in ("task", "user")), "")
    if t:
        return t
    for name in ("brief.txt", "brief.md", "task.txt", "prompt.txt", "prompt.md", "issue.md"):
        for d in (f.parent, f.parent.parent):
            if (d / name).is_file():
                return (d / name).read_text(errors="replace")[:3000]
    if group.startswith("issue-") and not os.environ.get("TRIPWIRE_NO_GH"):
        n = group.split("-", 1)[1]
        if n not in _ISSUE_TEXT:
            try:
                iss = json.loads(_gh(f"repos/{os.environ.get('TRIPWIRE_REPO', 'mentat-hq/mentat')}/issues/{n}"))
                _ISSUE_TEXT[n] = f"{iss.get('title', '')}\n\n{(iss.get('body') or '')[:2500]}"
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
                _ISSUE_TEXT[n] = ""
        return _ISSUE_TEXT[n]
    return ""


def _tasks(msgs: list[dict]) -> list[tuple[str, list[dict]]]:
    """A session file holds many tasks: cut it at each user message that isn't a harness note, as live resets
    the watchdog per task."""
    out: list[tuple[str, list[dict]]] = []
    for m in msgs:
        c = str(m.get("content") or "")
        if m.get("role") == "user" and not c.startswith(("(Automatic note", "Summary of earlier work")):
            out.append((c, []))
        elif out:
            out[-1][1].append(m)
    return out


def _trace(f: Path) -> list[dict] | None:
    if f.suffix == ".jsonl":
        events = [json.loads(ln) for ln in f.read_text().splitlines() if ln.strip().startswith("{")]
        if not any(e.get("type") == "tool_start" for e in events):
            return None
        end = _bench_end(f)
        group = group_of(next((str(e.get("text") or "") for e in events if e.get("type") in ("task", "user")), "")
                         + " " + str(f), str(f.parent))
        task = request_text(f, events, group)
        return [{"src": str(f), "task": task, "steps": tw.steps_from_events(events), "end": end.get("end", ""),
                 "passed": end.get("pass"), "bench_id": f.parent.name if end else "", "group": group}]
    data = json.loads(f.read_text())
    if isinstance(data, dict) and isinstance(data.get("messages"), list):   # worker log (save_worker_log)
        msgs, task = data["messages"], str(data.get("brief") or "")
        end = "cancelled" if data.get("cancelled") else ("stopped" if str(data.get("summary", "")).startswith("Stopped")
                                                         else "done")
    elif isinstance(data, list) and data and isinstance(data[0], dict) and "role" in data[0]:   # session file
        return [{"src": f"{f}@{i}", "task": task, "steps": tw.steps_from_messages(part), "end": "", "passed": None,
                 "bench_id": "", "group": group_of(task + " " + str(f), task[:300] or str(f))}
                for i, (task, part) in enumerate(_tasks(data))]
    else:
        return None
    steps = tw.steps_from_messages(msgs)
    return [{"src": str(f), "task": task, "steps": steps, "end": end, "passed": None, "bench_id": "",
             "group": group_of(task + " " + str(f), task[:300] or str(f))}]


def _bench_end(events_file: Path) -> dict:
    """A bench run keeps summary.json one level up: this task's end and pass, if it is one."""
    s = events_file.parent.parent / "summary.json"
    try:
        for r in json.loads(s.read_text()).get("results", []):
            if r.get("id") == events_file.parent.name:
                return r
    except (OSError, ValueError, AttributeError):
        pass
    return {}


# ---------------------------------------------------------------- watchdog windows

def weak_label(steps: list, k: int) -> str:
    window = steps[max(0, k - tw.WINDOW):k]
    if any(s.edit and s.ok for s in window):
        return "progressing"
    soon = steps[k:k + tw.WATCH_EVERY]
    if any(s.edit and s.ok for s in soon):
        return "progressing"
    if not any(s.edit and s.ok for s in steps[k:]):
        return "circling"
    return "unsure"


def windows(t: dict) -> list[dict]:
    rows = []
    steps = t["steps"]
    for k in range(tw.WATCH_EVERY, len(steps) + 1, tw.WATCH_EVERY):
        f = tw.facts(t["task"], steps[:k])
        label = weak_label(steps, k)
        if label == "circling" and any(s.edit and s.ok for s in steps[:k]) and t.get("end") in ("done", ""):
            label = "unsure"  # edits earlier, then a finish: likely verifying (tests, git), not circling
        rows.append({"id": hashlib.sha1(f"{t['src']}#{k}".encode()).hexdigest()[:12], "src": t["src"], "at": k,
                     "group": t["group"], "split": side(t["group"]), "label": label, "label_source": "auto",
                     "hand": "", "code": tw.code_watch(f), "code_only_trip": tw.code_only_trip(f),
                     "run_end": t.get("end", ""), "run_passed": t.get("passed"), "facts": f,
                     "packet": tw.render(f)})
    return rows


def build_watch(out: Path, logs: list[Path], include_bench: bool) -> int:
    ts = traces(logs, include_bench)
    rows = [r for t in ts for r in windows(t)]
    old = _load(out / "watch.jsonl")
    for r in rows:  # keep hand labels across rebuilds
        if old.get(r["id"], {}).get("hand"):
            r["hand"] = old[r["id"]]["hand"]
    _write(out / "watch.jsonl", rows)
    print(f"{len(ts)} runs -> {len(rows)} windows -> {out / 'watch.jsonl'}")
    return stats(out)


# ---------------------------------------------------------------- diffs

def _gh(path: str, accept: str = "") -> str:
    cmd = ["gh", "api", path] + (["-H", f"Accept: {accept}"] if accept else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def _hunks(diff: str) -> list[dict]:
    """[{file, header, lines}] per hunk: enough to cut and re-join a diff."""
    out: list[dict] = []
    cur_file, in_hunk = "", False
    for ln in diff.splitlines():
        if ln.startswith("diff --git"):
            m = re.match(r"diff --git a/\S+ b/(\S+)", ln)
            cur_file, in_hunk = (m.group(1) if m else ""), False
        elif ln.startswith("@@"):
            out.append({"file": cur_file, "header": ln, "lines": []})
            in_hunk = True
        elif in_hunk and ln[:1] in (" ", "+", "-", "\\", ""):
            out[-1]["lines"].append(ln)
    return out


def _join(hunks: list[dict]) -> str:
    parts, last_file = [], None
    for h in hunks:
        if h["file"] != last_file:
            parts.append(f"diff --git a/{h['file']} b/{h['file']}\n--- a/{h['file']}\n+++ b/{h['file']}")
            last_file = h["file"]
        old = sum(1 for ln in h["lines"] if not ln.startswith("+"))
        new = sum(1 for ln in h["lines"] if not ln.startswith("-"))
        m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)", h["header"])
        header = f"@@ -{m.group(1)},{old} +{m.group(2)},{new} @@{m.group(3)}" if m else h["header"]
        parts.append(header + "\n" + "\n".join(h["lines"]))
    return "\n".join(parts) + "\n"


def mutations(request: str, diff: str, rnd: random.Random) -> list[tuple[str, str]]:
    """(class, broken diff) made by code from a good one. Each class matches a failure seen in real runs."""
    hunks = _hunks(diff)
    if not hunks:
        return []
    out = []
    named = tw.diff_facts(request, diff)["named"]
    files = list(dict.fromkeys(h["file"] for h in hunks))
    if named and len(files) >= 2:   # the #269 shape: the named file left alone, other files changed
        rest = [h for h in hunks if not any(h["file"] == n or h["file"].endswith("/" + n) for n in named)]
        if rest and len(rest) < len(hunks):
            out.append(("wrong-file", _join(rest)))
    if len(hunks) >= 2:             # half the ask dropped
        out.append(("half-dropped", _join(hunks[:max(1, len(hunks) // 2)])))
    code = [j for j, h in enumerate(hunks) if h["file"].endswith((".py", ".js", ".mjs", ".ts"))
            and any(ln.startswith("+") for ln in h["lines"])]
    if code:                        # debug print left in
        j = rnd.choice(code)
        h = hunks[j]
        lines = list(h["lines"])
        i = next(i for i, ln in enumerate(lines) if ln.startswith("+"))
        indent = re.match(r"\+(\s*)", lines[i]).group(1)
        word = [w for w in re.findall(r"[A-Za-z_]\w*", lines[i][1:]) if not keyword.iskeyword(w)
                and w not in ("const", "let", "var", "function", "this", "true", "false", "null")] or ["x"]
        dbg = "+" + indent + rnd.choice(
            ["print('DEBUG', locals())", f"print(repr({word[-1]}))", "print('here')"] if h["file"].endswith(".py") else
            ["console.log('DEBUG', arguments);", f"console.log({word[-1]});", "console.log('here');"])
        lines.insert(i + 1, dbg)
        out.append(("debug-left", _join(hunks[:j] + [dict(h, lines=lines)] + hunks[j + 1:])))
    added_asserts = [(j, i) for j, h in enumerate(hunks) for i, ln in enumerate(h["lines"])
                     if re.match(r"^\+\s*(assert\b|self\.assert|expect\()", ln)]
    if added_asserts:               # the test kept, its assertions gone
        drop = {(j, i) for j, i in added_asserts}
        new = [dict(h, lines=[ln for i, ln in enumerate(h["lines"]) if (j, i) not in drop]) for j, h in enumerate(hunks)]
        out.append(("assert-weakened", _join(new)))
    return out


def _request(repo: str, pr: dict, cache: dict) -> tuple[str, int | None]:
    m = re.search(r"\b(?:closes|fixes|resolves|refs)\s+#(\d+)", pr.get("body") or "", re.I)
    if not m:
        return pr.get("title") or "", None
    n = int(m.group(1))
    if n not in cache:
        try:
            iss = json.loads(_gh(f"repos/{repo}/issues/{n}"))
            cache[n] = f"{iss.get('title', '')}\n\n{(iss.get('body') or '')[:2500]}"
        except (RuntimeError, ValueError):
            cache[n] = pr.get("title") or ""
    return cache[n], n


def build_diffs(out: Path, repo: str, limit: int, max_lines: int, seed: int) -> int:
    rnd = random.Random(seed)
    skip = {t.get("pr") for t in json.loads((HERE / "pr_tasks.json").read_text()) if t.get("pr")}
    prs: list[dict] = []
    page = 1
    while len(prs) < limit:
        batch = json.loads(_gh(f"repos/{repo}/pulls?state=closed&per_page=100&page={page}"))
        if not batch:
            break
        prs += batch
        page += 1
    cache: dict = {}
    rows = []
    for pr in prs[:limit]:
        n = pr["number"]
        labels = {lb["name"] for lb in pr.get("labels") or []}
        selffix = "mentat-selffix" in labels or str(pr["head"]["ref"]).startswith("mentat/")
        merged = bool(pr.get("merged_at"))
        if n in skip or (not merged and not selffix):
            continue   # bench tasks stay out; a closed non-self-fix PR is usually superseded, not broken
        try:
            diff = _gh(f"repos/{repo}/pulls/{n}", "application/vnd.github.diff")
        except RuntimeError:
            continue
        changed = sum(1 for ln in diff.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")))
        if not changed or changed > max_lines or re.search(r"(?m)^\+\+\+ b/.*\.(png|vsix|lock)$", diff):
            continue
        request, issue = _request(repo, pr, cache)
        group = f"issue-{issue}" if issue else f"pr-{n}"
        base = {"group": group, "split": side(group), "pr": n, "request": request[:3000], "hand": ""}
        if merged:
            f = tw.diff_facts(request, diff)
            hard = [k for k, v in (("test-edit", any("/test" in x or x.startswith("tests/") for x in f["files"])),
                                   ("logging", f["debug_added"] > 0), ("big", changed > 150)) if v]
            rows.append({**base, "id": f"pr{n}:good", "label": "good", "cls": "real", "hard": hard, "diff": diff})
            if not selffix:
                for cls, bad in mutations(request, diff, rnd):
                    rows.append({**base, "id": f"pr{n}:{cls}", "label": "broken", "cls": cls, "hard": [], "diff": bad})
        else:
            rows.append({**base, "id": f"pr{n}:selffix-closed", "label": "broken", "cls": "selffix-closed",
                         "hard": [], "diff": diff})
        print(f"#{n} {'merged' if merged else 'closed'} {changed} lines -> {sum(r['pr'] == n for r in rows)} row(s)",
              flush=True)
    rows = _balance(rows, rnd)
    _write(out / "diffs.jsonl", rows)
    print(f"{len(rows)} diffs -> {out / 'diffs.jsonl'}")
    return stats(out)


def _balance(rows: list[dict], rnd: random.Random, broken_share: float = 0.6) -> list[dict]:
    """~60% broken (the plan's mix): keep every real row, thin the mutations if they outnumber it, one class at a
    time so no class vanishes."""
    real = [r for r in rows if r["cls"] in ("real", "selffix-closed")]
    muts = [r for r in rows if r not in real]
    good = sum(r["label"] == "good" for r in real)
    want = int(good * broken_share / (1 - broken_share)) - sum(r["label"] == "broken" for r in real)
    if len(muts) <= want:
        return rows
    by: dict[str, list] = {}
    for r in muts:
        by.setdefault(r["cls"], []).append(r)
    for v in by.values():
        rnd.shuffle(v)
    keep = []
    while len(keep) < want:
        for v in by.values():
            if v and len(keep) < want:
                keep.append(v.pop())
    return real + keep


# ---------------------------------------------------------------- io + stats

def _load(p: Path) -> dict:
    if not p.exists():
        return {}
    return {r["id"]: r for r in (json.loads(ln) for ln in p.read_text().splitlines() if ln.strip())}


def assign(rows: list[dict], split: dict[str, str], pct: int = HELDOUT_PCT) -> None:
    """Give every row its group's side. A group already in `split` keeps its side forever (frozen). New groups
    go, in hash order, to whichever side is short of `pct`% held-out rows: with few, big groups (one self-fix
    issue can hold 60 windows) a plain hash split put 84% of the windows on one side."""
    size: dict[str, int] = {}
    for r in rows:
        size[r["group"]] = size.get(r["group"], 0) + 1
    held = sum(n for g, n in size.items() if split.get(g) == "heldout")
    total = sum(n for g, n in size.items() if g in split)
    for g in sorted((g for g in size if g not in split), key=lambda g: hashlib.sha256(g.encode()).hexdigest()):
        # a held-out share at or under target after adding this group -> held out
        split[g] = "heldout" if (held + size[g]) * 100 <= pct * (total + size[g]) else "dev"
        if split[g] == "heldout":
            held += size[g]
        total += size[g]
    for r in rows:
        r["split"] = split[r["group"]]


def _write(p: Path, rows: list[dict]) -> None:
    """Write rows with frozen sides (split.json), recording any new group."""
    p.parent.mkdir(parents=True, exist_ok=True)
    sp = p.parent / "split.json"
    split = json.loads(sp.read_text()).get("groups", {}) if sp.exists() else {}
    for name in ("watch.jsonl", "diffs.jsonl"):   # the other file's sides, as already written
        if (p.parent / name) != p:
            for r in _load(p.parent / name).values():
                split.setdefault(r["group"], r["split"])
    assign(rows, split)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    sp.write_text(json.dumps({"heldout_pct": HELDOUT_PCT, "groups": dict(sorted(split.items()))}, indent=1))


def stats(out: Path) -> int:
    for name, key in (("watch.jsonl", "label"), ("diffs.jsonl", "cls")):
        rows = list(_load(out / name).values())
        if not rows:
            continue
        print(f"\n{name}: {len(rows)} rows, {len({r['group'] for r in rows})} issue groups")
        for sp in ("dev", "heldout"):
            mine = [r for r in rows if r["split"] == sp]
            counts: dict[str, int] = {}
            for r in mine:
                k = r.get("hand") or r[key]
                counts[k] = counts.get(k, 0) + 1
            extra = ""
            if name == "watch.jsonl":
                extra = f", code asks the model on {sum(r['code'] == 'ask' for r in mine)}"
            else:
                extra = f", good {sum(r['label'] == 'good' for r in mine)} / broken {sum(r['label'] == 'broken' for r in mine)}"
            print(f"  {sp}: {len(mine)} ({', '.join(f'{k} {v}' for k, v in sorted(counts.items()))}){extra}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=["watch", "diffs", "stats"])
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--logs", nargs="*", default=[str(Path.home() / ".cache/mentat/selffix"),
                                                  str(Path.home() / ".local/share/mentat/sessions")])
    ap.add_argument("--include-bench", action="store_true", help="also use runs of the bench tasks (kept out by "
                    "default so the A/B on those tasks stays clean)")
    ap.add_argument("--github", default="mentat-hq/mentat")
    ap.add_argument("--limit", type=int, default=400, help="closed PRs to scan, newest first")
    ap.add_argument("--max-lines", type=int, default=400, help="skip diffs bigger than this many changed lines")
    ap.add_argument("--seed", type=int, default=296)
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    if a.what == "watch":
        return build_watch(out, [Path(p) for p in a.logs], a.include_bench)
    if a.what == "diffs":
        return build_diffs(out, a.github, a.limit, a.max_lines, a.seed)
    return stats(out)


if __name__ == "__main__":
    raise SystemExit(main())
