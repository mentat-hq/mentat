#!/usr/bin/env python3
"""Local ML-style experiment tracker over mentat bench runs (JSONL + DuckDB compatible).

Source of truth: ~/.cache/mentat-bench/experiments.jsonl (queryable via DuckDB bench/analysis/views.sql).

Usage:
    python3 scripts/exp.py sync                      # backfill/update experiments.jsonl from results/
    python3 scripts/exp.py list [--suite heldout]    # leaderboard of experiments
    python3 scripts/exp.py compare <patA> <patB>     # paired task-by-task flip table + metric deltas
    python3 scripts/exp.py html [--out FILE]         # generate self-contained offline HTML dashboard
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import math
import os
import re
import statistics
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MILESTONES = REPO_ROOT / "bench" / "milestones.jsonl"


def bench_dir() -> Path:
    env = os.environ.get("MENTAT_BENCH_DIR", "").strip()
    if env:
        return Path(env)
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "mentat-bench"


def default_results_dir() -> Path:
    return bench_dir() / "results"


def default_registry_path() -> Path:
    return bench_dir() / "experiments.jsonl"


def _infer_suite(meta: dict, results: list[dict]) -> str:
    if meta.get("suite") in ("heldout", "repo", "laptop"):
        return str(meta["suite"])
    if "fits_8gb_mb" in meta or "mb_peak" in meta or "ollama_mb_peak" in meta:
        return "laptop"
    ids = [str(r.get("id") or "") for r in results]
    if any(tid.startswith("pr") and tid[2:].isdigit() for tid in ids):
        return "heldout"
    return "repo"


def _switch_is_on(val: object) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "on", "yes")


def _median(vals: list[float]) -> float:
    return round(float(statistics.median(vals)), 1) if vals else 0.0


def _discover_run_groups(results_dir: Path) -> list[tuple[list[Path], Path | None]]:
    """Return ([summary_paths], vast_json_path_or_None) for every run directory."""
    if not results_dir.is_dir():
        return []
    groups: list[tuple[list[Path], Path | None]] = []
    for run_dir in sorted(results_dir.iterdir()):
        if not run_dir.is_dir():
            continue
        vj = run_dir / "vast.json"
        vast_path = vj if vj.is_file() else None
        root_sum = run_dir / "summary.json"
        if root_sum.is_file():
            groups.append(([root_sum], vast_path))
            continue
        cells = sorted(run_dir.glob("*/summary.json"))
        if cells:
            groups.append((cells, vast_path))
    return groups


def _read_vast_meta(vast_path: Path | None) -> dict:
    if not vast_path or not vast_path.is_file():
        return {}
    try:
        return json.loads(vast_path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _vast_total_cost(vast_meta: dict) -> float:
    for key in ("cost", "cost_so_far", "cost_estimate"):
        val = vast_meta.get(key)
        if val:
            return float(val)
    return 0.0


def build_record(summary_path: Path, results_dir: Path, vast_meta: dict | None = None,
                 cost_usd: float = 0.0) -> tuple[dict, float] | None:
    """Return (record, total_wall_s) or None if summary has no completed tasks."""
    try:
        meta = json.loads(summary_path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    raw_results = [r for r in (meta.get("results") or []) if r.get("end") != "stopped_zero"]
    if not raw_results:
        return None
    vast_meta = vast_meta or {}

    rel_dir = summary_path.parent.relative_to(results_dir).as_posix()
    n = len(raw_results)
    passed = sum(1 for r in raw_results if r.get("pass"))
    pod = sum(1 for r in raw_results if r.get("pass_on_disk", r.get("pass")))
    timeouts = sum(1 for r in raw_results if r.get("end") in ("timeout", "hang"))
    walls = [float(r.get("wall_s") or 0) for r in raw_results]
    pass_walls = [float(r.get("wall_s") or 0) for r in raw_results if r.get("pass")]
    tools = [float(r.get("tool_calls") or 0) for r in raw_results]

    edit_fails: list[float] = []
    switches: set[str] = set()
    for r in raw_results:
        for tr in (r.get("traces") or []):
            if tr.get("role") in ("worker", "agent"):
                edit_fails.append(float(tr.get("edit_failures") or 0))
                for k, v in (tr.get("switches") or {}).items():
                    if _switch_is_on(v):
                        switches.add(k[7:] if k.startswith("MENTAT_") else k)
    if not switches and isinstance(meta.get("switches"), dict):
        switches = {
            (k[7:] if k.startswith("MENTAT_") else k)
            for k, v in meta["switches"].items()
            if _switch_is_on(v)
        }

    offer = vast_meta.get("offer") or {}
    tasks_list = [
        {
            "id": str(r.get("id") or ""),
            "pass": bool(r.get("pass")),
            "pass_on_disk": bool(r.get("pass_on_disk", r.get("pass"))),
            "wall_s": round(float(r.get("wall_s") or 0), 1),
            "tool_calls": int(r.get("tool_calls") or 0),
            "end": str(r.get("end") or ""),
            "category": str(r.get("category") or ""),
        }
        for r in raw_results if r.get("id")
    ]

    rec = {
        "exp_id": rel_dir,
        "ts": str(meta.get("finished") or meta.get("started") or vast_meta.get("when") or ""),
        "commit": str(meta.get("commit") or meta.get("harness") or vast_meta.get("commit") or "")[:12],
        "suite": _infer_suite(meta, raw_results),
        "agent": str(meta.get("agent") or "mentat"),
        # llama.cpp scores are their own series (bench/selfhost/engine_facts.py); older summaries are Ollama
        "engine": str((meta.get("engine") or {}).get("name") if isinstance(meta.get("engine"), dict)
                      else meta.get("engine") or "ollama"),
        "model": str(meta.get("model") or vast_meta.get("model") or ""),
        "conductor": str(meta.get("conductor") or ""),
        "reviewer": str(meta.get("reviewer") or ""),
        "switches": sorted(switches),
        "gpu": str(offer.get("gpu_name") or ""),
        "tier": str(vast_meta.get("tier") or ""),
        "plan": str(vast_meta.get("plan") or ""),
        "cost_usd": round(cost_usd, 3),
        "n_tasks": n,
        "passed": passed,
        "pass_rate": round(100.0 * passed / n, 1),
        "pass_on_disk": pod,
        "pass_on_disk_rate": round(100.0 * pod / n, 1),
        "timeouts": timeouts,
        "median_wall_s": _median(pass_walls or walls),
        "median_tools": _median(tools),
        "median_edit_fails": _median(edit_fails),
        "result_dir": str(summary_path.parent),
        "tasks": tasks_list,
    }
    return rec, sum(walls)


def sync_registry(results_dir: Path | None = None, registry: Path | None = None) -> list[dict]:
    rdir = results_dir or default_results_dir()
    reg = registry or default_registry_path()
    by_id: dict[str, dict] = {}
    if reg.is_file():
        for ln in reg.read_text(errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                row = json.loads(ln)
                if row.get("exp_id"):
                    by_id[row["exp_id"]] = row
            except json.JSONDecodeError:
                continue
    for summary_paths, vast_path in _discover_run_groups(rdir):
        vast_meta = _read_vast_meta(vast_path)
        total_cost = _vast_total_cost(vast_meta)
        built: list[tuple[dict, float]] = []
        for sp in summary_paths:
            res = build_record(sp, rdir, vast_meta)
            if res is not None:
                built.append(res)
        if not built:
            continue
        if total_cost > 0:
            total_wall = sum(w for _, w in built)
            if total_wall > 0:
                for rec, w in built:
                    rec["cost_usd"] = round(total_cost * (w / total_wall), 3)
            else:
                total_n = sum(r["n_tasks"] for r, _ in built) or len(built)
                for rec, _ in built:
                    rec["cost_usd"] = round(total_cost * (rec["n_tasks"] / total_n), 3)
        for rec, _ in built:
            by_id[rec["exp_id"]] = rec
    rows = sorted(by_id.values(), key=lambda r: (r.get("ts") or "", r.get("exp_id") or ""))
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    return rows


def load_registry(registry: Path | None = None) -> list[dict]:
    reg = registry or default_registry_path()
    if not reg.is_file():
        return []
    rows: list[dict] = []
    for ln in reg.read_text(errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            rows.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return rows


def render_list(rows: list[dict], suite: str = "", sort_by: str = "ts", limit: int = 30) -> str:
    if suite:
        rows = [r for r in rows if r.get("suite") == suite]
    if not rows:
        return "(no experiments found; run `python3 scripts/exp.py sync`)"
    if sort_by == "pass":
        rows = sorted(rows, key=lambda r: (-float(r.get("pass_rate") or 0), float(r.get("median_wall_s") or 0)))
    elif sort_by == "wall":
        rows = sorted(rows, key=lambda r: (float(r.get("median_wall_s") or 9e9), -float(r.get("pass_rate") or 0)))
    else:
        rows = sorted(rows, key=lambda r: (r.get("ts") or "", r.get("exp_id") or ""), reverse=True)
    shown = rows[:limit]
    hdr = f"{'exp_id':<38} {'suite':<7} {'model':<14} {'pass':>9} {'disk':>5} {'wall':>6} {'tools':>5} {'cost':>6}  switches"
    lines = [hdr, "-" * len(hdr)]
    for r in shown:
        p = f"{r.get('passed', 0)}/{r.get('n_tasks', 0)} ({r.get('pass_rate', 0):4.1f}%)"
        sw = ",".join(r.get("switches") or [])[:28]
        lines.append(
            f"{str(r.get('exp_id') or '')[:38]:<38} "
            f"{str(r.get('suite') or '')[:7]:<7} "
            f"{str(r.get('model') or '')[:14]:<14} "
            f"{p:>9} "
            f"{int(r.get('pass_on_disk') or 0):>5} "
            f"{float(r.get('median_wall_s') or 0):>5.0f}s "
            f"{float(r.get('median_tools') or 0):>5.0f} "
            f"${float(r.get('cost_usd') or 0):>5.2f}  {sw}"
        )
    return "\n".join(lines)


def _agg_group(rows: list[dict]) -> dict:
    tasks: dict[str, list[dict]] = {}
    for r in rows:
        raw_tasks = r.get("tasks") or []
        if isinstance(raw_tasks, dict):
            for tid, td in raw_tasks.items():
                tasks.setdefault(tid, []).append(td)
        else:
            for td in raw_tasks:
                tid = str(td.get("id") or "")
                if tid:
                    tasks.setdefault(tid, []).append(td)
    n = sum(r.get("n_tasks", 0) for r in rows)
    passed = sum(r.get("passed", 0) for r in rows)
    pod = sum(r.get("pass_on_disk", 0) for r in rows)
    walls = [float(r.get("median_wall_s") or 0) for r in rows if r.get("median_wall_s")]
    tools = [float(r.get("median_tools") or 0) for r in rows if r.get("median_tools")]
    efails = [float(r.get("median_edit_fails") or 0) for r in rows]
    return {
        "runs": len(rows), "n": n, "passed": passed,
        "pass_rate": round(100.0 * passed / n, 1) if n else 0.0,
        "pod": pod, "pod_rate": round(100.0 * pod / n, 1) if n else 0.0,
        "wall_s": _median(walls), "tools": _median(tools), "edit_fails": _median(efails),
        "tasks": tasks,
    }


def render_compare(rows: list[dict], pat_a: str, pat_b: str) -> str:
    ga_rows = [r for r in rows if pat_a in str(r.get("exp_id") or "")]
    gb_rows = [r for r in rows if pat_b in str(r.get("exp_id") or "")]
    if not ga_rows or not gb_rows:
        return f"Need matches for both patterns: {pat_a!r} ({len(ga_rows)}), {pat_b!r} ({len(gb_rows)})"
    engines = {str(r.get("engine") or "ollama") for r in ga_rows + gb_rows}
    if len(engines) > 1:
        return f"Refusing to compare across engines ({', '.join(sorted(engines))}): each engine is its own series"
    a, b = _agg_group(ga_rows), _agg_group(gb_rows)
    set_a, set_b = set(a["tasks"]), set(b["tasks"])
    common = sorted(set_a & set_b)
    only_a, only_b = len(set_a - set_b), len(set_b - set_a)
    lines = [
        f"Compare A={pat_a} ({a['runs']} cell(s)) vs B={pat_b} ({b['runs']} cell(s))",
        f"  pass:         {a['passed']}/{a['n']} ({a['pass_rate']}%) -> {b['passed']}/{b['n']} ({b['pass_rate']}%)  "
        f"[{b['pass_rate'] - a['pass_rate']:+.1f} pp]",
        f"  pass_on_disk: {a['pod']}/{a['n']} ({a['pod_rate']}%) -> {b['pod']}/{b['n']} ({b['pod_rate']}%)  "
        f"[{b['pod_rate'] - a['pod_rate']:+.1f} pp]",
        f"  median wall:  {a['wall_s']}s -> {b['wall_s']}s  [{b['wall_s'] - a['wall_s']:+.1f}s]",
        f"  median tools: {a['tools']} -> {b['tools']}  [{b['tools'] - a['tools']:+.1f}]",
    ]
    if only_a or only_b:
        lines.append(f"  paired tasks: {len(common)} (unpaired: A-only={only_a}, B-only={only_b})")
    lines += [
        "",
        f"  {'task':<24} {'A':>7} {'B':>7}  delta",
        "  " + "-" * 48,
    ]
    equal_counts = all(len(a["tasks"][t]) == len(b["tasks"][t]) for t in common)
    net_flips = 0
    net_rate = 0.0
    for tid in common:
        la, lb = a["tasks"][tid], b["tasks"][tid]
        pa, pb = sum(1 for x in la if x["pass"]), sum(1 for x in lb if x["pass"])
        ra, rb = pa / len(la), pb / len(lb)
        dr = rb - ra
        net_rate += dr
        if equal_counts:
            delta = pb - pa
            net_flips += delta
            mark = f"WIN (+{delta})" if delta > 0 else (f"LOSS ({delta})" if delta < 0 else "tie")
        else:
            pp = round(dr * 100.0)
            mark = f"WIN (+{pp}pp)" if pp > 0 else (f"LOSS ({pp}pp)" if pp < 0 else "tie")
        lines.append(f"  {tid:<24} {pa}/{len(la):<5} {pb}/{len(lb):<5}  {mark}")
    if equal_counts:
        lines.append(f"\n  Net task flips (B - A): {net_flips:+d}")
    else:
        lines.append(f"\n  Net paired delta (B - A): {net_rate:+.2f} task-eq")
    lines.append(_render_mcnemar(ga_rows, gb_rows))
    return "\n".join(lines)


_SEED_RX = re.compile(r"(?:^|[-/_])s(\d+)(?=$|[-/_])")


def _seed_of(exp_id: str) -> str:
    found = _SEED_RX.findall(exp_id or "")
    return found[-1] if found else ""


def _task_passes(row: dict) -> list[tuple[str, bool]]:
    raw = row.get("tasks") or []
    items = raw.items() if isinstance(raw, dict) else ((str(t.get("id") or ""), t) for t in raw)
    return [(tid, bool(td.get("pass"))) for tid, td in items if tid]


def paired_flips(ga_rows: list[dict], gb_rows: list[dict]) -> tuple[int, int, int, str]:
    """Pair task runs of A and B and count discordant pairs: (B-only passes, A-only passes, pairs, how).

    Runs pair by (task, seed) when both sides carry the same seed in their exp_id (s42 ...); otherwise the
    i-th run of a task in A pairs with its i-th run in B (exp_id order)."""
    def keyed(rows: list[dict]) -> dict[tuple[str, str], bool]:
        out: dict[tuple[str, str], bool] = {}
        for r in rows:
            seed = _seed_of(str(r.get("exp_id") or ""))
            for tid, ok in _task_passes(r):
                out.setdefault((tid, seed), ok)
        return out

    ka, kb = keyed(ga_rows), keyed(gb_rows)
    common = [k for k in ka if k in kb and k[1]]
    if common:
        pairs = [(ka[k], kb[k]) for k in common]
        how = "seed-paired"
    else:
        def runs(rows: list[dict]) -> dict[str, list[bool]]:
            out: dict[str, list[bool]] = {}
            for r in sorted(rows, key=lambda r: str(r.get("exp_id") or "")):
                for tid, ok in _task_passes(r):
                    out.setdefault(tid, []).append(ok)
            return out
        ra, rb = runs(ga_rows), runs(gb_rows)
        pairs = [p for tid in ra if tid in rb for p in zip(ra[tid], rb[tid])]
        how = "index-paired, seeds differ"
    b_only = sum(1 for a, b in pairs if b and not a)
    a_only = sum(1 for a, b in pairs if a and not b)
    return b_only, a_only, len(pairs), how


def mcnemar_p(b_only: int, a_only: int) -> float:
    """Exact two-sided McNemar p-value (binomial test on the discordant pairs)."""
    n = b_only + a_only
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(b_only, a_only) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def _render_mcnemar(ga_rows: list[dict], gb_rows: list[dict]) -> str:
    b_only, a_only, n, how = paired_flips(ga_rows, gb_rows)
    if not n:
        return "  Paired flips: no paired task runs"
    p = mcnemar_p(b_only, a_only)
    verdict = "significant at 0.05" if p < 0.05 else "not significant at 0.05"
    return (f"  Paired flips ({how}, {n} pairs): fail→pass {b_only}, pass→fail {a_only}, "
            f"McNemar exact p={p:.3f} ({verdict})")


def render_html(rows: list[dict]) -> str:
    sorted_rows = sorted(rows, key=lambda r: (r.get("ts") or "", r.get("exp_id") or ""), reverse=True)
    trs = []
    for r in sorted_rows:
        esc = html_mod.escape
        sw = ", ".join(r.get("switches") or []) or "-"
        trs.append(
            f"<tr><td>{esc(str(r.get('ts') or ''))}</td>"
            f"<td><code>{esc(str(r.get('exp_id') or ''))}</code></td>"
            f"<td>{esc(str(r.get('suite') or ''))}</td>"
            f"<td><code>{esc(str(r.get('commit') or ''))}</code></td>"
            f"<td>{esc(str(r.get('model') or ''))}</td>"
            f"<td>{r.get('passed', 0)}/{r.get('n_tasks', 0)} ({r.get('pass_rate', 0)}%)</td>"
            f"<td>{r.get('pass_on_disk', 0)}/{r.get('n_tasks', 0)}</td>"
            f"<td>{r.get('median_wall_s', 0)}s</td>"
            f"<td>{r.get('median_tools', 0)}</td>"
            f"<td>${r.get('cost_usd', 0):.2f}</td>"
            f"<td>{esc(sw)}</td></tr>"
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>mentat experiments</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#111;color:#eee;padding:24px}"
        "table{border-collapse:collapse;width:100%;font-size:13px}"
        "th,td{border:1px solid #333;padding:6px 8px;text-align:left}"
        "th{background:#1d1d1d}tr:nth-child(even){background:#171717}code{color:#e0b060}</style></head>"
        f"<body><h1>mentat experiments ({len(sorted_rows)} runs)</h1>"
        "<table><thead><tr><th>ts</th><th>exp_id</th><th>suite</th><th>commit</th><th>model</th>"
        "<th>pass</th><th>on_disk</th><th>wall</th><th>tools</th><th>cost</th><th>switches</th></tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table></body></html>\n"
    )


def _build_version_for_commit(commit: str, repo_root: Path = REPO_ROOT) -> str:
    pkg = repo_root / "vscode-extension" / "package.json"
    major_minor = "0.2"
    if pkg.is_file():
        try:
            parts = str(json.loads(pkg.read_text()).get("version") or "0.2.0").split(".")
            if len(parts) >= 2:
                major_minor = f"{parts[0]}.{parts[1]}"
        except (OSError, json.JSONDecodeError):
            pass
    if commit:
        r = subprocess.run(["git", "rev-list", "--count", commit], cwd=repo_root, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip().isdigit():
            return f"{major_minor}.{r.stdout.strip()}"
    return f"{major_minor}.0"


def promote_milestone(rows: list[dict], pattern: str, milestone: str, *, suite_ver: str = "v1",
                      milestones_path: Path = DEFAULT_MILESTONES, min_seeds: int = 3,
                      repo_root: Path = REPO_ROOT) -> dict:
    """Aggregate confirmed >=min_seeds runs matching `pattern` and append/update one row in bench/milestones.jsonl."""
    matched = [r for r in rows if pattern in str(r.get("exp_id") or "")]
    if len(matched) < min_seeds:
        raise ValueError(f"Pattern {pattern!r} matched {len(matched)} cell(s); need >= {min_seeds} seeds to promote")
    agg = _agg_group(matched)
    sample = sorted(matched, key=lambda r: (r.get("ts") or "", r.get("exp_id") or ""))[-1]
    commit = str(sample.get("commit") or "")
    agent = str(sample.get("agent") or "mentat")
    model = str(sample.get("model") or "")
    reviewer = str(sample.get("reviewer") or "off")
    suite = str(sample.get("suite") or "heldout")
    ts = str(sample.get("ts") or "")[:10]

    existing: list[dict] = []
    if milestones_path.is_file():
        for ln in milestones_path.read_text(errors="replace").splitlines():
            if ln.strip():
                try:
                    existing.append(json.loads(ln))
                except json.JSONDecodeError:
                    continue

    # Compute delta vs previous row for same (suite_ver, agent, model)
    prev = next((
        e for e in reversed(existing)
        if e.get("suite_ver") == suite_ver and e.get("agent") == agent and e.get("model") == model
        and not (e.get("milestone") == milestone and e.get("commit") == commit)
    ), None)
    net_flips = round(agg["pass_rate"] - float(prev["pass_rate"]), 1) if prev else 0.0

    row = {
        "ts": ts,
        "milestone": milestone,
        "version": _build_version_for_commit(commit, repo_root=repo_root),
        "commit": commit,
        "suite": suite,
        "suite_ver": suite_ver,
        "agent": agent,
        "model": model,
        "reviewer": reviewer,
        "seeds": agg["runs"],
        "n_tasks": agg["n"],
        "passed": agg["passed"],
        "pass_rate": agg["pass_rate"],
        "median_wall_s": agg["wall_s"],
        "median_tools": agg["tools"],
        "delta_pp_vs_prev": net_flips,
    }
    replaced = False
    for i, e in enumerate(existing):
        if e.get("milestone") == milestone and e.get("commit") == commit and e.get("model") == model:
            existing[i] = row
            replaced = True
            break
    if not replaced:
        existing.append(row)
    milestones_path.parent.mkdir(parents=True, exist_ok=True)
    milestones_path.write_text("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in existing))
    return row


def render_milestone_md(row: dict) -> str:
    delta = f"{row['delta_pp_vs_prev']:+.1f} pp" if row.get("delta_pp_vs_prev") else "baseline"
    return (
        "| Milestone | Version | Model | Held-out Pass | Wall / Tools | Delta |\n"
        "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
        f"| {row['milestone']} | `{row['version']}` (`{row['commit']}`) | `{row['model']}` "
        f"| **{row['passed']}/{row['n_tasks']} ({row['pass_rate']}%, {row['seeds']} seeds)** "
        f"| {row['median_wall_s']}s / {row['median_tools']} tools | {delta} |"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Local ML experiment tracker for mentat bench runs.")
    ap.add_argument("--results", type=Path, default=None, help="results dir (default: ~/.cache/mentat-bench/results)")
    ap.add_argument("--registry", type=Path, default=None, help="experiments.jsonl path")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync", help="backfill/update experiments.jsonl from results/")
    ls = sub.add_parser("list", help="print experiment leaderboard")
    ls.add_argument("--suite", default="", choices=("", "repo", "heldout", "laptop"))
    ls.add_argument("--sort", default="ts", choices=("ts", "pass", "wall"))
    ls.add_argument("--limit", type=int, default=30)
    cp = sub.add_parser("compare", help="paired task-by-task comparison of two experiment patterns")
    cp.add_argument("a", help="substring/prefix matching baseline experiment(s)")
    cp.add_argument("b", help="substring/prefix matching candidate experiment(s)")
    ht = sub.add_parser("html", help="generate self-contained local HTML dashboard")
    ht.add_argument("--out", type=Path, default=None)
    pr = sub.add_parser("promote", help="append a confirmed >=3-seed milestone row to bench/milestones.jsonl")
    pr.add_argument("pattern", help="substring matching confirmed experiment cells")
    pr.add_argument("--milestone", required=True, help="milestone label, e.g. M0, M1")
    pr.add_argument("--suite-ver", default="v1")
    pr.add_argument("--min-seeds", type=int, default=3)
    pr.add_argument("--milestones", type=Path, default=DEFAULT_MILESTONES)
    pr.add_argument("--markdown", action="store_true", help="also print Markdown summary row")
    args = ap.parse_args(argv)
    if args.cmd == "sync":
        rows = sync_registry(args.results, args.registry)
        print(f"Synced {len(rows)} experiment(s) to {args.registry or default_registry_path()}")
        return 0
    rows = load_registry(args.registry)
    if not rows:
        rows = sync_registry(args.results, args.registry)
    if args.cmd == "list":
        print(render_list(rows, suite=args.suite, sort_by=args.sort, limit=args.limit))
    elif args.cmd == "compare":
        print(render_compare(rows, args.a, args.b))
    elif args.cmd == "html":
        out = args.out or (bench_dir() / "experiments.html")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_html(rows))
        print(f"Wrote {out} ({len(rows)} experiments)")
    elif args.cmd == "promote":
        row = promote_milestone(rows, args.pattern, args.milestone, suite_ver=args.suite_ver,
                                milestones_path=args.milestones, min_seeds=args.min_seeds)
        print(f"Promoted {row['milestone']} ({row['version']}) -> {args.milestones}")
        if args.markdown:
            print("\n" + render_milestone_md(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
