"""Learn from the gap: one proposed rule for .mentat/rules.md per task mentat failed and Claude (or agy) solved.

    python3 bench/selfhost/gap_rules.py RESULTS_DIR [--claude CLAUDE_RESULTS_DIR] [--writer claude|ollama:MODEL]
    python3 bench/selfhost/gap_rules.py RESULTS_DIR --apply        # also append the rules that fit the budget

The solved attempt is the Claude run's diff for that task (when it passed), else, for a task made from a PR
(from_prs.py), the merged PR itself. For each failed task the script puts both attempts side by side
(category, tool steps, repeated reads, files touched, final words, failing check) and asks the writer for ONE
general rule that would have closed the gap, or NONE when an existing rule already covers it.

Output: RESULTS_DIR/proposed-rules.md (evidence + rule per task). With --apply the rules are appended to
.mentat/rules.md only while the file stays under 3000 characters (mentat reads no further); the rest are
listed as "over budget". Either way a person or agent reviews the rules in the PR before merge.
A local writer (ollama:...) talks to 127.0.0.1 only; run it through ~/.cache/mentat/gpu-run.sh.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RULES = REPO / ".mentat" / "rules.md"
BUDGET = 3000
sys.path.insert(0, str(HERE))
from tasks import ALL_TASKS, PR_TASKS  # noqa: E402

TASKS = {t["id"]: t for t in ALL_TASKS + PR_TASKS}

ASK = """You improve the rules file of mentat, a coding agent that runs a small local model (gemma4:12b).
On a benchmark task the small model FAILED and a stronger agent SOLVED it. Compare the two attempts and
find the one habit that made the difference.

Write ONE rule for the small model that would have closed this gap on this task and on similar tasks:
- imperative, plain words, at most 200 characters, about behaviour (how to work), not about this task's
  files or code;
- a rule the small model can follow by itself, e.g. "Before editing, run the failing test once and read
  its error";
- if an existing rule already says it, answer NONE and name that rule's number.

Existing rules:
{rules}

TASK PROMPT:
{prompt}

SMALL MODEL (failed: {category}):
{mentat}

STRONGER AGENT ({who}, solved):
{solved}

Answer with JSON only: {{"rule": "...", "covered_by": null, "gap": "one sentence: what the small model did wrong"}}
or {{"rule": "NONE", "covered_by": 6, "gap": "..."}}"""


def _events(path: Path) -> list[dict]:
    out = []
    if path.is_file():
        for ln in path.read_text(errors="replace").splitlines():
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                pass
    return out


def mentat_story(r: dict, tdir: Path) -> str:
    ev = _events(tdir / "events.jsonl")
    steps = [f"{e['t']:.0f}s {e.get('name')}: {str(e.get('detail', ''))[:90]}" for e in ev if e.get("type") == "tool_start"]
    reads = collections.Counter(str(e.get("detail", "")).split(" ")[0] for e in ev
                                if e.get("type") == "tool_start" and e.get("name") in ("read_file", "outline"))
    again = {k: v for k, v in reads.items() if v > 1}
    shown = steps if len(steps) <= 40 else steps[:25] + [f"... {len(steps) - 35} more ..."] + steps[-10:]
    check = (tdir / "check.log").read_text(errors="replace")[-1200:] if (tdir / "check.log").is_file() else ""
    diff = (tdir / "diff.patch").read_text(errors="replace")[:2500] if (tdir / "diff.patch").is_file() else ""
    return "\n".join([
        f"end={r.get('end')} wall={r.get('wall_s')}s tool_calls={r.get('tool_calls')} invalid={r.get('invalid_tool_calls')} "
        f"stalls={r.get('stalls')} asks={r.get('asks')} changed={r.get('changed')} overreach={r.get('overreach')}",
        "files read more than once: " + (", ".join(f"{k} x{v}" for k, v in again.items()) or "none"),
        "steps:", *shown,
        "final words: " + str(r.get("final", ""))[:500],
        "diff (start):", diff or "(none)",
        "failing check (end):", check,
    ])


def solved_story(task: dict, claude_dir: Path | None) -> tuple[str, str] | None:
    """(who, story) of an attempt that passed, or None."""
    if claude_dir and (claude_dir / "summary.json").is_file():
        for r in json.loads((claude_dir / "summary.json").read_text())["results"]:
            if r["id"] == task["id"] and r.get("pass"):
                d = claude_dir / task["id"]
                tools = []
                for e in _events(d / "events.jsonl"):
                    for c in ((e.get("message") or {}).get("content") or []) if e.get("type") == "assistant" else []:
                        if isinstance(c, dict) and c.get("type") == "tool_use":
                            tools.append(f"{c.get('name')}: {json.dumps(c.get('input'))[:90]}")
                diff = (d / "diff.patch").read_text(errors="replace")[:2500] if (d / "diff.patch").is_file() else ""
                return "Claude", "\n".join([f"wall={r.get('wall_s')}s tool_calls={r.get('tool_calls')}", "steps:",
                                            *tools[:40], "diff (start):", diff])
    if task.get("reference_commit"):
        diff = subprocess.run(["git", "diff", task.get("base", "") or f"{task['reference_commit']}^",
                               task["reference_commit"], "--", *task.get("scope", [])],
                              cwd=REPO, capture_output=True, text=True).stdout[:3000]
        who = {"agy": "agy (Antigravity)"}.get(task.get("author", ""), "Claude") + " in the merged PR"
        return who, "the merged fix (diff, start):\n" + diff
    return None


def write(prompt: str, writer: str) -> dict:
    if writer.startswith("ollama:"):
        body = json.dumps({"model": writer.split(":", 1)[1], "stream": False, "format": "json",
                           "messages": [{"role": "user", "content": prompt}], "options": {"temperature": 0.2}})
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat", body.encode(), {"Content-Type": "application/json"})
        text = json.loads(urllib.request.urlopen(req, timeout=900).read())["message"]["content"]
    else:
        text = subprocess.run(["claude", "-p", prompt, "--output-format", "text"], capture_output=True, text=True,
                              timeout=600).stdout
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {"rule": "NONE", "gap": text[:300]}
    except json.JSONDecodeError:
        return {"rule": "NONE", "gap": text[:300]}


def append_rules(rules: list[tuple[str, str]]) -> tuple[list[str], list[str]]:
    """Append (rule, tag) items that fit in BUDGET. Returns (added, over_budget)."""
    text = RULES.read_text()
    n = max([int(x) for x in re.findall(r"^(\d+)\. ", text, re.M)] or [0])
    added, over = [], []
    for rule, tag in rules:
        if rule.lower() in text.lower():
            continue
        item = f"{n + 1}. {rule.strip()} [{tag}]\n"
        if len(text) + len(item) > BUDGET:
            over.append(rule)
            continue
        text, n = text.rstrip("\n") + "\n" + item, n + 1
        added.append(item.strip())
    RULES.write_text(text)
    return added, over


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="a mentat run folder (summary.json + one folder per task)")
    ap.add_argument("--claude", help="a Claude run folder on the same tasks (optional for PR tasks)")
    ap.add_argument("--writer", default="claude", help="claude (default) or ollama:MODEL")
    ap.add_argument("--apply", action="store_true", help="append the proposed rules that fit the 3000-char budget")
    a = ap.parse_args()
    res = Path(a.results)
    rules_text = RULES.read_text()
    out, new = [f"# Proposed rules from {res.name}\n", f"Writer: {a.writer}. Review each before merge.\n"], []
    for r in json.loads((res / "summary.json").read_text())["results"]:
        task = TASKS.get(r["id"])
        if r.get("pass") or not task:
            continue
        solved = solved_story(task, Path(a.claude) if a.claude else None)
        if not solved:
            out.append(f"## {r['id']}\nNo solved attempt to compare (run Claude on it, or use a PR task).\n")
            continue
        who, story = solved
        ans = write(ASK.format(rules=rules_text, prompt=task["prompt"], category=r.get("category", "fail"),
                               mentat=mentat_story(r, res / r["id"]), who=who, solved=story), a.writer)
        rule = str(ans.get("rule", "NONE")).strip()
        out.append(f"## {r['id']} ({r.get('category')}, vs {who})\n- gap: {ans.get('gap', '')}\n"
                   + (f"- covered by rule {ans.get('covered_by')}\n" if rule.upper() == "NONE" else f"- rule: {rule}\n"))
        if rule.upper() != "NONE" and len(rule) <= 240:
            new.append((rule, f"bench {r['id']}"))
        print(out[-1], flush=True)
    if a.apply and new:
        added, over = append_rules(new)
        out.append("\n## Applied\n" + "\n".join(f"- {x}" for x in added or ["none"]))
        if over:
            out.append("\n## Over the 3000-character budget (merge or drop an older rule first)\n"
                       + "\n".join(f"- {x}" for x in over))
    (res / "proposed-rules.md").write_text("\n".join(out) + "\n")
    print(f"wrote {res / 'proposed-rules.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
